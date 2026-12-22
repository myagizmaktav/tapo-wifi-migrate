#!/usr/bin/env python3
"""Move TP-Link Tapo cameras to another Wi-Fi network without a factory reset.

Settings come from the environment (see .env.example). Missing passwords are
prompted for; they are never accepted as command-line arguments.
"""
import argparse
import asyncio
import base64
import getpass
import json
import os
import re
import sys
from urllib.parse import unquote

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import padding
from kasa import Credentials, Discover
from kasa.exceptions import AuthenticationError, _RetryableError
from kasa.smartcam import SmartCamDevice


def find(obj, pred):
    """Depth-first search for the first value whose (key, value) matches."""
    if isinstance(obj, dict):
        for k, v in obj.items():
            if pred(k, v):
                return v
            if (r := find(v, pred)) is not None:
                return r
    elif isinstance(obj, list):
        for v in obj:
            if (r := find(v, pred)) is not None:
                return r
    return None


def load_key(raw):
    """Load an RSA public key given as (possibly URL-encoded) PEM or base64 DER."""
    der = re.sub(r"-----[^-]+-----|\s", "", unquote(raw))
    return serialization.load_der_public_key(base64.b64decode(der))


def request(method, inner):
    """Build an onboarding call inside the multipleRequest envelope."""
    call = {"method": method, "params": {"onboarding": inner}}
    return {"method": "multipleRequest", "params": {"requests": [call]}}


def unwrap(response):
    """Return the inner response, or raise if the camera reported an error."""
    if code := response.get("error_code", 0):
        raise RuntimeError(f"camera returned error_code {code}")
    responses = (response.get("result") or {}).get("responses") or [response]
    if code := responses[0].get("error_code", 0):
        raise RuntimeError(f"camera returned error_code {code}")
    return responses[0]


async def send_retry(transport, req, tries=4):
    """Send a request; on a dropped session, reset so the next try re-handshakes."""
    for i in range(tries):
        try:
            return await asyncio.wait_for(transport.send(json.dumps(req)), 15)
        except AuthenticationError:
            raise  # Do not retry bad credentials: the camera may lock us out.
        except Exception as e:
            msg = str(e).lower()
            retryable = isinstance(e, (_RetryableError, TimeoutError)) or any(
                s in msg for s in ("401", "500", "disconnect", "timeout", "timed out")
            )
            if not retryable or i == tries - 1:
                raise
            print(f"  retrying after {type(e).__name__}")
            await transport.reset()
            await asyncio.sleep(1.5 * (i + 1))


async def tcp_up(host, port=443, timeout=2):
    try:
        _, writer = await asyncio.wait_for(asyncio.open_connection(host, port), timeout)
        writer.close()
        return True
    except (OSError, TimeoutError):
        return False


async def wait_until_gone(host, polls=12, interval=3):
    """True once the camera has left its old address (two failed checks in a row)."""
    down = 0
    for _ in range(polls):
        await asyncio.sleep(interval)
        down = 0 if await tcp_up(host, timeout=1) else down + 1
        if down >= 2:
            return True
    return False


async def move(host, creds, ssid, wifi_password, scan_only=False):
    """Move one camera. Returns True if it left the old address (or scan was OK)."""
    print(f"=== {host} -> {ssid} ===")
    dev = await Discover.discover_single(host, credentials=creds, timeout=10)
    if dev is None:
        raise RuntimeError("no Tapo device answered at this address")
    try:
        await dev.update()
        print(f"  camera: {dev.alias} ({dev.model})")
        transport = dev.protocol._transport

        # Scan only once: a second scan can expire the session (401).
        scan = unwrap(await send_retry(transport, request("scanApList", {"scan": {}})))
        aps = find(scan, lambda k, v: k == "ap_list" and isinstance(v, list)) or []
        key = find(
            scan,
            lambda k, v: re.fullmatch(r"public_?key", k, re.I)
            and isinstance(v, str)
            and bool(v),
        )
        hits = [a for a in aps if a.get("ssid") == ssid]
        if not hits:
            print(f"  ERROR: camera sees {len(aps)} networks, but not the target")
            return False
        ap = max(hits, key=lambda a: int(a.get("rssi", -100)))
        print(f"  target network visible, rssi {ap.get('rssi')}")
        if scan_only:
            return True

        # The Wi-Fi password is encrypted with the camera's own public key.
        public_key = load_key(key or SmartCamDevice.STATIC_PUBLIC_KEY_B64)
        connect = {k: ap[k] for k in ("auth", "bssid", "encryption", "rssi", "ssid")}
        connect["password"] = base64.b64encode(
            public_key.encrypt(wifi_password.encode(), padding.PKCS1v15())
        ).decode()
        if key:
            connect["unique_key"] = 1

        # The camera may switch networks before it can answer, so a lost reply
        # is not a failure. An explicit error_code is.
        try:
            reply = await send_retry(transport, request("connectAp", {"connect": connect}))
        except AuthenticationError:
            raise
        except Exception as e:
            print(f"  no reply to connectAp ({type(e).__name__}); checking anyway")
        else:
            unwrap(reply)
            print("  connectAp accepted")

        if await wait_until_gone(host):
            print("  camera left its old address")
            return True
        print("  WARNING: camera still answers at its old address")
        return False
    finally:
        try:
            await dev.disconnect()
        except Exception:
            pass


def setting(name, prompt, secret=False):
    value = os.environ.get(name)
    if not value:
        value = getpass.getpass(prompt) if secret else input(prompt).strip()
    if not value:
        sys.exit(f"{name} is required")
    return value


async def run(hosts, creds, ssid, wifi_password, scan_only):
    failed = []
    for host in hosts:
        if not await tcp_up(host):
            print(f"=== {host}: unreachable, skipped ===")
            failed.append(host)
            continue
        try:
            if not await move(host, creds, ssid, wifi_password, scan_only):
                failed.append(host)
        except AuthenticationError:
            print("  ERROR: login rejected; stopping to avoid a lockout")
            return 1
        except Exception as e:
            print(f"  ERROR: {type(e).__name__}: {e}")
            failed.append(host)
    print(f"Done: {len(hosts) - len(failed)} ok, {len(failed)} not ok")
    return 1 if failed else 0


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("hosts", nargs="*", help="camera IPs (default: TAPO_HOSTS)")
    ap.add_argument("--scan-only", action="store_true",
                    help="only check that each camera sees the target network")
    ap.add_argument("--yes", action="store_true", help="do not ask for confirmation")
    args = ap.parse_args()

    hosts = args.hosts or [
        h.strip() for h in os.environ.get("TAPO_HOSTS", "").split(",") if h.strip()
    ]
    if not hosts:
        ap.error("give camera IPs as arguments or in TAPO_HOSTS")
    creds = Credentials(
        setting("TAPO_EMAIL", "Tapo account email: "),
        setting("TAPO_PASSWORD", "Tapo account password: ", secret=True),
    )
    ssid = setting("TAPO_TARGET_SSID", "Target Wi-Fi name: ")
    wifi_password = ""
    if not args.scan_only:
        wifi_password = setting("TAPO_WIFI_PASSWORD", "Target Wi-Fi password: ", secret=True)
        if not args.yes:
            print(f"About to move {len(hosts)} camera(s) to {ssid!r}: {', '.join(hosts)}")
            if input("Continue? [y/N] ").strip().lower() != "y":
                sys.exit("Cancelled")
    sys.exit(asyncio.run(run(hosts, creds, ssid, wifi_password, args.scan_only)))


if __name__ == "__main__":
    main()
