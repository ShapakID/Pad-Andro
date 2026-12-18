#!/usr/bin/env python3
"""Tes penerima Phone Stick dalam mode simulasi.

Jalankan dari folder phone-stick:  python3 -m unittest discover -s tests -v
"""

import base64
import json
import os
import socket
import struct
import sys
import threading
import unittest
import urllib.error
import urllib.request

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import server as stick  # noqa: E402

TOKEN = "token-uji"


def http_get(port, path):
    try:
        with urllib.request.urlopen(
                f"http://127.0.0.1:{port}{path}", timeout=5) as resp:
            return resp.status, resp.read().decode()
    except urllib.error.HTTPError as exc:
        return exc.code, exc.read().decode()


class WsClient:
    """Klien WebSocket mentah secukupnya untuk tes."""

    def __init__(self, port, token):
        self.sock = socket.create_connection(("127.0.0.1", port), timeout=5)
        key = base64.b64encode(os.urandom(16)).decode()
        request = (
            f"GET /ws?token={token} HTTP/1.1\r\n"
            f"Host: 127.0.0.1:{port}\r\n"
            "Upgrade: websocket\r\nConnection: Upgrade\r\n"
            f"Sec-WebSocket-Key: {key}\r\nSec-WebSocket-Version: 13\r\n\r\n"
        )
        self.sock.sendall(request.encode())
        response = b""
        while b"\r\n\r\n" not in response:
            chunk = self.sock.recv(4096)
            if not chunk:
                break
            response += chunk
        self.status_line = response.split(b"\r\n", 1)[0].decode()
        self.leftover = response.split(b"\r\n\r\n", 1)[1] \
            if b"\r\n\r\n" in response else b""

    def send(self, obj):
        payload = json.dumps(obj).encode()
        mask = os.urandom(4)
        header = bytearray([0x81])
        if len(payload) < 126:
            header.append(0x80 | len(payload))
        else:
            header.append(0x80 | 126)
            header += struct.pack(">H", len(payload))
        masked = bytes(b ^ mask[i % 4] for i, b in enumerate(payload))
        self.sock.sendall(bytes(header) + mask + masked)

    def recv_json(self):
        buf = self.leftover
        self.leftover = b""

        def read(count):
            nonlocal buf
            while len(buf) < count:
                chunk = self.sock.recv(4096)
                if not chunk:
                    raise ConnectionError("server menutup koneksi")
                buf += chunk
            out, buf = buf[:count], buf[count:]
            return out

        first, second = read(2)
        length = second & 0x7F
        if length == 126:
            length = struct.unpack(">H", read(2))[0]
        elif length == 127:
            length = struct.unpack(">Q", read(8))[0]
        payload = read(length) if length else b""
        self.leftover = buf
        return json.loads(payload.decode())

    def close(self):
        try:
            self.sock.close()
        except OSError:
            pass


class PhoneStickTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.backend = stick.SimBackend(verbose=False)
        cls.server = stick.make_server("127.0.0.1", 0, TOKEN, cls.backend)
        cls.port = cls.server.server_address[1]
        cls.thread = threading.Thread(target=cls.server.serve_forever,
                                      daemon=True)
        cls.thread.start()

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()

    def setUp(self):
        # Tunggu reset dari tes sebelumnya selesai supaya tidak mengotori
        # riwayat tes ini.
        for _ in range(100):
            if self.server.active_client is None:
                break
            threading.Event().wait(0.02)
        threading.Event().wait(0.05)
        self.backend.history.clear()
        self.backend.last_state = stick.empty_state()

    def connect(self):
        client = WsClient(self.port, TOKEN)
        self.assertIn("101", client.status_line)
        welcome = client.recv_json()
        self.assertEqual(welcome["type"], "welcome")
        self.addCleanup(client.close)
        return client

    def last(self):
        self.assertTrue(self.backend.history, "backend belum menerima state")
        return self.backend.history[-1]

    def wait_history(self, count=1):
        for _ in range(100):
            if len(self.backend.history) >= count:
                return
            threading.Event().wait(0.02)
        self.fail("state tidak sampai ke backend")

    # -- keamanan & halaman -------------------------------------------------
    def test_token_salah_ditolak(self):
        status, _ = http_get(self.port, "/?token=salah")
        self.assertEqual(status, 403)
        client = WsClient(self.port, "salah")
        self.assertIn("403", client.status_line)
        client.close()

    def test_halaman_stik_dan_health(self):
        status, body = http_get(self.port, f"/?token={TOKEN}")
        self.assertEqual(status, 200)
        for label in ("PlayStation", "Xbox", "Fighting"):
            self.assertIn(label, body)
        status, body = http_get(self.port, "/health")
        self.assertEqual(status, 200)
        self.assertIn("simulasi", json.loads(body)["mode"])

    def test_versi_ui_sama_dengan_manifest(self):
        # Penanda versi di stick.html harus sama dengan versionName
        # Android, biar yang tampil di HP tidak bohong soal update.
        import re
        root = os.path.join(os.path.dirname(__file__), "..")
        with open(os.path.join(root, "stick.html")) as fh:
            html = fh.read()
        with open(os.path.join(root, "android", "AndroidManifest.xml")) as fh:
            manifest = fh.read()
        versi_html = re.search(r'APP_VERSION = "([^"]+)"', html).group(1)
        versi_manifest = re.search(
            r'android:versionName="([^"]+)"', manifest).group(1)
        self.assertEqual(versi_html, versi_manifest)
        self.assertIn('id="version-badge"', html)

    def test_mode_atur_custom_ui(self):
        # Mode atur ala PPSSPP: tombol Atur, editbar, simpan kustomisasi
        # per layout di localStorage, dan input game mati saat mengedit.
        root = os.path.join(os.path.dirname(__file__), "..")
        with open(os.path.join(root, "stick.html")) as fh:
            html = fh.read()
        for marker in ('id="edit-btn"', 'id="editbar"', 'id="sel-size"',
                       'id="sel-opacity"', 'id="edit-reset"',
                       "phone-stick-custom-v1", "makeEditable",
                       "if (!editMode) press", "if (editMode) return"):
            self.assertIn(marker, html)

    def test_hp_kedua_ditolak(self):
        first = self.connect()
        second = WsClient(self.port, TOKEN)
        self.assertIn("409", second.status_line)
        second.close()
        first.close()
        # Setelah HP pertama putus, slot bebas lagi.
        for _ in range(100):
            if self.server.active_client is None:
                break
            threading.Event().wait(0.02)
        third = self.connect()
        third.close()

    # -- pemetaan layout ------------------------------------------------------
    def test_layout_ps(self):
        client = self.connect()
        client.send({"type": "state", "layout": "ps",
                     "buttons": {"triangle": True, "cross": True,
                                 "l1": True, "r2": True, "options": True,
                                 "dpad_up": True, "dpad_right": True},
                     "axes": {"lx": 0.5, "ly": -1, "rx": 0, "ry": 0}})
        self.wait_history()
        state = self.last()
        for name in ("y", "a", "lb", "rt", "start", "dpad_up", "dpad_right"):
            self.assertTrue(state["buttons"][name], name)
        self.assertFalse(state["buttons"]["b"])
        self.assertAlmostEqual(state["axes"]["lx"], 0.5)
        self.assertAlmostEqual(state["axes"]["ly"], -1.0)
        self.assertAlmostEqual(state["axes"]["rt"], 1.0)  # R2 penuh
        client.close()

    def test_layout_xbox_dan_lepas(self):
        client = self.connect()
        client.send({"type": "state", "layout": "xbox",
                     "buttons": {"a": True, "rb": True, "ls": True},
                     "axes": {"rx": -0.25, "ry": 0.75, "lt": 0.4}})
        self.wait_history()
        state = self.last()
        self.assertTrue(state["buttons"]["a"])
        self.assertTrue(state["buttons"]["rb"])
        self.assertTrue(state["buttons"]["ls"])
        self.assertAlmostEqual(state["axes"]["lt"], 0.4)
        # Lepas semua: state berikutnya bersih.
        client.send({"type": "state", "layout": "xbox",
                     "buttons": {}, "axes": {}})
        self.wait_history(2)
        state = self.last()
        self.assertFalse(any(state["buttons"].values()))
        self.assertTrue(all(v == 0 for v in state["axes"].values()))
        client.close()

    def test_layout_fighting(self):
        client = self.connect()
        client.send({"type": "state", "layout": "fighting",
                     "buttons": {"f1": True, "f4": True, "r1": True,
                                 "l2": True, "dpad_left": True},
                     "axes": {}})
        self.wait_history()
        state = self.last()
        # 1=square/X, 4=circle/B, R1=RB, L2=LT.
        for name in ("x", "b", "rb", "lt", "dpad_left"):
            self.assertTrue(state["buttons"][name], name)
        client.close()

    def test_ganti_layout_tanpa_putus_dan_reset(self):
        client = self.connect()
        client.send({"type": "state", "layout": "ps",
                     "buttons": {"cross": True}, "axes": {"lx": 1}})
        self.wait_history()
        self.assertTrue(self.last()["buttons"]["a"])
        client.send({"type": "layout", "layout": "fighting"})
        ack = client.recv_json()
        self.assertEqual(ack, {"type": "layout_ok", "layout": "fighting"})
        self.wait_history(2)  # reset saat ganti layout
        state = self.last()
        self.assertFalse(any(state["buttons"].values()))
        self.assertEqual(state["axes"]["lx"], 0)
        # Koneksi yang sama masih bisa kirim input layout baru.
        client.send({"type": "state", "layout": "fighting",
                     "buttons": {"f3": True}, "axes": {}})
        self.wait_history(3)
        self.assertTrue(self.last()["buttons"]["a"])  # 3 = cross/A
        client.close()

    def test_tap_sangat_singkat_press_dan_release_terkirim(self):
        # Tap 20ms: press harus diterapkan server, lalu release juga,
        # tanpa ditelan throttle/latch di jalur mana pun.
        import time
        client = self.connect()
        mulai = time.monotonic()
        client.send({"type": "state", "layout": "fighting",
                     "buttons": {"f1": True}, "axes": {}})
        time.sleep(0.02)
        client.send({"type": "state", "layout": "fighting",
                     "buttons": {}, "axes": {}})
        self.wait_history(2)
        self.assertTrue(self.backend.history[0]["buttons"]["x"])   # 1 = X
        self.assertFalse(self.backend.history[1]["buttons"]["x"])
        self.assertLess(time.monotonic() - mulai, 1.0)
        client.close()

    def test_halaman_dengar_touchstart_bukan_pointer_saja(self):
        # Regresi tap harus ditekan lama di WebView: halaman wajib
        # mendengar touchstart/touchend (event sentuh paling awal),
        # bukan pointerdown saja.
        root = os.path.join(os.path.dirname(__file__), "..")
        with open(os.path.join(root, "stick.html")) as fh:
            html = fh.read()
        for ev in ("touchstart", "touchend", "pointerdown"):
            self.assertIn(ev, html)
        self.assertIn("touch-action: none", html)

    def test_ping_pong(self):
        client = self.connect()
        client.send({"type": "ping", "t": 12345})
        self.assertEqual(client.recv_json(), {"type": "pong", "t": 12345})
        client.close()

    # -- pemetaan keyboard cadangan (murni, tanpa Windows) -------------------
    def test_keyboard_mapping(self):
        state = stick.normalize_state(
            "ps", {"cross": True, "dpad_up": True},
            {"lx": 1, "ly": -1, "rx": 0, "ry": 0})
        keys = stick.keyboard_keys_for(state)
        self.assertEqual(keys, {"j", "up", "d", "w"})


if __name__ == "__main__":
    unittest.main()
