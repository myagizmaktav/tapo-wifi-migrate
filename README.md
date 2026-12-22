# tapo-wifi-migrate

Move TP-Link Tapo cameras to a different Wi-Fi network over their local API,
without pressing the reset button or setting them up again.

[Türkçe](README.tr.md)

The method was used on C310 (firmware 1.9.2) and C320WS (firmware 1.6.6).
Other models and firmware versions may behave differently. This is an
unofficial project, not affiliated with TP-Link. Use it only on cameras you own.

## Before you start

- Python 3.11 or newer.
- Your computer is on the **same network as the cameras**.
- The old and new networks are both running, and the new one is in range.
- **Third-Party Compatibility** is enabled in the Tapo app.
- You know the Tapo account email and password.
- You can reach the cameras physically. If the new Wi-Fi password is wrong, a
  camera may go offline and need a manual reset.

## Install

```bash
git clone https://github.com/myagizmaktav/tapo-wifi-migrate.git
cd tapo-wifi-migrate
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
```

## Use

1. Create your settings file and edit it. Git ignores `.env`.

   ```bash
   cp .env.example .env
   chmod 600 .env
   ```

2. Load the settings into your shell:

   ```bash
   set -a; source .env; set +a
   ```

3. Find the camera IPs, then put them in `TAPO_HOSTS` and load `.env` again:

   ```bash
   .venv/bin/python list_devices.py
   ```

4. Check that the cameras can see the new network. This changes nothing:

   ```bash
   .venv/bin/python migrate.py --scan-only
   ```

5. Move **one** camera first:

   ```bash
   .venv/bin/python migrate.py 192.0.2.10
   ```

6. Connect your computer to the new network and run `list_devices.py` again.
   The camera should appear with a new IP. Leaving the old address alone does
   not prove that it joined the new network.

7. Return to the old network and move the rest:

   ```bash
   .venv/bin/python migrate.py
   ```

Without `.env`, the scripts prompt for account and Wi-Fi details. `--yes`
skips the confirmation.

## How it works

1. `python-kasa` logs in to the camera on HTTPS port 443.
2. `scanApList` returns the networks the camera sees and its RSA public key.
3. The Wi-Fi password is encrypted with that key (RSA PKCS#1 v1.5) and sent
   with `connectAp`.
4. The camera leaves the old network and gets a new address by DHCP.

## Troubleshooting

| Problem | What to do |
|---|---|
| Login rejected | Check the account details and Third-Party Compatibility. Avoid repeated attempts; the camera may lock logins for a while. |
| `401` / session expired | The script reconnects and retries. If it persists, wait and run it again. |
| Target network not seen | Check the exact name, the range, and that the 2.4 GHz band is on. |
| Camera not listed after the move | Wait a minute, check the router's client list, and turn off client/AP isolation. |
| IP changes later | Add a DHCP reservation on the router. |

The script uses `python-kasa` internals, so its version is pinned.

## Privacy

Do not commit `.env`. Script output contains camera names and local IPs, so
remove them before posting it in an issue.

## Tests

```bash
.venv/bin/python -m unittest discover -s tests
```
