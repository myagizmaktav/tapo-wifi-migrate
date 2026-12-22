"""Offline tests against a fake camera; no network or account needed."""
import base64
import json
import sys
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import padding, rsa

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import migrate

PRIVATE = rsa.generate_private_key(65537, 2048)
PEM = PRIVATE.public_key().public_bytes(
    serialization.Encoding.PEM, serialization.PublicFormat.SubjectPublicKeyInfo
).decode()


class FakeTransport:
    def __init__(self, connect_code=0, drop_first=False, lose_reply=False):
        self.connect_code = connect_code
        self.drop_first = drop_first
        self.lose_reply = lose_reply
        self.calls, self.connect, self.resets = [], None, 0

    async def reset(self):
        self.resets += 1

    async def send(self, raw):
        if self.drop_first:
            self.drop_first = False
            raise RuntimeError("401 session expired")
        call = json.loads(raw)["params"]["requests"][0]
        self.calls.append(call["method"])
        if call["method"] == "scanApList":
            aps = [dict(ssid="NewWifi", bssid="x", auth=3, encryption=2, rssi=r) for r in (1, 3)]
            inner = {"error_code": 0, "result": {"onboarding": {"scan": {"ap_list": aps, "public_key": PEM}}}}
        else:
            self.connect = call["params"]["onboarding"]["connect"]
            if self.lose_reply:
                raise OSError("connection lost")
            inner = {"error_code": self.connect_code}
        return {"error_code": 0, "result": {"responses": [inner]}}


class MoveTest(unittest.IsolatedAsyncioTestCase):
    async def move(self, transport, ssid="NewWifi", gone=True, **kw):
        dev = SimpleNamespace(alias="test", model="C000", update=AsyncMock(),
                              disconnect=AsyncMock(), protocol=SimpleNamespace(_transport=transport))
        with patch.object(migrate.Discover, "discover_single", AsyncMock(return_value=dev)), \
             patch.object(migrate, "wait_until_gone", AsyncMock(return_value=gone)), \
             patch.object(migrate.asyncio, "sleep", AsyncMock()):
            return await migrate.move("192.0.2.10", None, ssid, "example-pass", **kw)

    async def test_moves_and_encrypts_password(self):
        t = FakeTransport()
        self.assertTrue(await self.move(t))
        self.assertEqual(t.connect["rssi"], 3)
        self.assertEqual(t.connect["unique_key"], 1)
        self.assertEqual(PRIVATE.decrypt(base64.b64decode(t.connect["password"]),
                                         padding.PKCS1v15()), b"example-pass")
        self.assertEqual(t.calls, ["scanApList", "connectAp"])

    async def test_rejected_connect_is_an_error(self):
        with self.assertRaises(RuntimeError):
            await self.move(FakeTransport(connect_code=-40209))

    async def test_expired_session_is_retried(self):
        t = FakeTransport(drop_first=True)
        self.assertTrue(await self.move(t))
        self.assertEqual(t.resets, 1)

    async def test_lost_reply_depends_on_camera_leaving(self):
        self.assertTrue(await self.move(FakeTransport(lose_reply=True)))
        self.assertFalse(await self.move(FakeTransport(lose_reply=True), gone=False))

    async def test_unknown_network_and_scan_only_do_not_connect(self):
        t = FakeTransport()
        self.assertFalse(await self.move(t, ssid="Other"))
        self.assertTrue(await self.move(t, scan_only=True))
        self.assertIsNone(t.connect)


if __name__ == "__main__":
    unittest.main()
