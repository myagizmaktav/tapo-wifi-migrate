#!/usr/bin/env python3
"""List Tapo/Kasa devices on the current network (read-only).

Use it before a move to find camera IPs, and after it to verify the new ones.
"""
import asyncio

from kasa import Credentials, Discover

from migrate import setting


async def main(creds):
    devices = await Discover.discover(credentials=creds, discovery_timeout=10)
    print(f"{len(devices)} device(s) found")
    for host, dev in sorted(devices.items()):
        try:
            await dev.update()
            rssi = dev.features.get("rssi")
            print(f"{host}\t{dev.model}\t{dev.alias}\trssi={rssi.value if rssi else '?'}")
        except Exception as e:
            print(f"{host}\tERROR {type(e).__name__}")
        finally:
            await dev.disconnect()


if __name__ == "__main__":
    asyncio.run(main(Credentials(
        setting("TAPO_EMAIL", "Tapo account email: "),
        setting("TAPO_PASSWORD", "Tapo account password: ", secret=True),
    )))
