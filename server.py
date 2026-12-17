#!/usr/bin/env python3
"""
Phone Stick — penerima di laptop.

HP membuka halaman stik dari server ini lewat WiFi yang sama, lalu mengirim
input lewat WebSocket. Input diterjemahkan jadi gamepad virtual Xbox 360
(vgamepad + ViGEmBus di Windows), atau keyboard cadangan, atau mode
simulasi/log untuk mencoba tanpa driver.

Hanya memakai standard library Python. vgamepad dan qrcode opsional.
"""

import argparse
import base64
import hashlib
import json
import os
import secrets
import socket
import struct
import sys
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

ROOT = Path(__file__).resolve().parent
STICK_HTML = ROOT / "stick.html"

# ---------------------------------------------------------------------------
# Pemetaan layout -> tombol kanonis (nama Xbox). Halaman HP mengirim id
# tombol sesuai layout yang dipilih; server yang menerjemahkan, jadi
# pemetaan cukup ditulis dan dites di satu tempat ini.
# ---------------------------------------------------------------------------

LAYOUT_MAP = {
    "ps": {
        "triangle": "y", "circle": "b", "cross": "a", "square": "x",
        "l1": "lb", "l2": "lt", "r1": "rb", "r2": "rt",
        "share": "back", "options": "start", "l3": "ls", "r3": "rs",
        "dpad_up": "dpad_up", "dpad_down": "dpad_down",
        "dpad_left": "dpad_left", "dpad_right": "dpad_right",
    },
    "xbox": {
        "y": "y", "b": "b", "a": "a", "x": "x",
        "lb": "lb", "lt": "lt", "rb": "rb", "rt": "rt",
        "back": "back", "start": "start", "ls": "ls", "rs": "rs",
        "dpad_up": "dpad_up", "dpad_down": "dpad_down",
        "dpad_left": "dpad_left", "dpad_right": "dpad_right",
    },
    # Fighting ala Tekken: full 1 2 / 3 4 (1=square 2=triangle 3=cross
    # 4=circle). Bahu/trigger disiapkan buat tombol samping kalau nanti
    # dipasang; alias lama dipertahankan biar halaman versi lama tetap jalan.
    "fighting": {
        "f1": "x", "f2": "y", "f3": "a", "f4": "b",
        "l1": "lb", "r1": "rb", "l2": "lt", "r2": "rt",
        "lp": "x", "mp": "y", "hp": "rb", "ppp": "lb",
        "lk": "a", "mk": "b", "hk": "rt", "kkk": "lt",
        "back": "back", "start": "start",
        "dpad_up": "dpad_up", "dpad_down": "dpad_down",
        "dpad_left": "dpad_left", "dpad_right": "dpad_right",
    },
}

CANONICAL_BUTTONS = [
    "a", "b", "x", "y", "lb", "rb", "lt", "rt", "back", "start", "ls", "rs",
    "dpad_up", "dpad_down", "dpad_left", "dpad_right",
]
AXES = ["lx", "ly", "rx", "ry", "lt", "rt"]


def empty_state():
    return {
        "buttons": {name: False for name in CANONICAL_BUTTONS},
        "axes": {name: 0.0 for name in AXES},
    }


def clamp(value, low=-1.0, high=1.0):
    try:
        value = float(value)
    except (TypeError, ValueError):
        return 0.0
    return max(low, min(high, value))


def normalize_state(layout, raw_buttons, raw_axes):
    """Terjemahkan input mentah satu layout jadi state kanonis."""
    mapping = LAYOUT_MAP.get(layout, LAYOUT_MAP["ps"])
    state = empty_state()
    for ui_id, pressed in (raw_buttons or {}).items():
        canonical = mapping.get(ui_id)
        if canonical and pressed:
            state["buttons"][canonical] = True
    axes = raw_axes or {}
    for name in ("lx", "ly", "rx", "ry"):
        state["axes"][name] = clamp(axes.get(name, 0.0))
    for name in ("lt", "rt"):
        state["axes"][name] = clamp(axes.get(name, 0.0), 0.0, 1.0)
    # Trigger yang ditekan sebagai tombol ikut mengisi sumbunya penuh.
    if state["buttons"]["lt"]:
        state["axes"]["lt"] = max(state["axes"]["lt"], 1.0)
    if state["buttons"]["rt"]:
        state["axes"]["rt"] = max(state["axes"]["rt"], 1.0)
    return state


# ---------------------------------------------------------------------------
# Backend keluaran
# ---------------------------------------------------------------------------

class SimBackend:
    """Mode simulasi: mencatat perubahan input, tidak menyentuh sistem."""

    name = "simulasi (log saja, tanpa gamepad/keyboard)"

    def __init__(self, verbose=True):
        self.verbose = verbose
        self.last_state = empty_state()
        self.history = []

    def apply(self, state):
        self.history.append(json.loads(json.dumps(state)))
        if self.verbose:
            prev = self.last_state["buttons"]
            for name, pressed in state["buttons"].items():
                if pressed != prev[name]:
                    print(f"  tombol {name}: {'TEKAN' if pressed else 'lepas'}")
            axes = state["axes"]
            if any(abs(axes[k]) > 0.01 for k in AXES):
                print("  sumbu " + " ".join(f"{k}={axes[k]:+.2f}" for k in AXES))
        self.last_state = state

    def reset(self):
        self.apply(empty_state())


# Pemetaan keyboard cadangan: tombol kanonis -> nama tombol keyboard.
KEYBOARD_MAP = {
    "a": "j", "b": "k", "x": "u", "y": "i",
    "lb": "q", "rb": "e", "lt": "1", "rt": "3",
    "back": "tab", "start": "enter", "ls": "shift", "rs": "ctrl",
    "dpad_up": "up", "dpad_down": "down",
    "dpad_left": "left", "dpad_right": "right",
}
# Analog jadi tombol arah bila melewati ambang ini.
STICK_KEYS = {
    "lx-": "a", "lx+": "d", "ly-": "w", "ly+": "s",
    "rx-": "f", "rx+": "h", "ry-": "t", "ry+": "g",
}
STICK_THRESHOLD = 0.45


def keyboard_keys_for(state):
    keys = {KEYBOARD_MAP[name] for name, pressed in state["buttons"].items()
            if pressed and name in KEYBOARD_MAP}
    axes = state["axes"]
    for axis in ("lx", "ly", "rx", "ry"):
        if axes[axis] <= -STICK_THRESHOLD:
            keys.add(STICK_KEYS[axis + "-"])
        elif axes[axis] >= STICK_THRESHOLD:
            keys.add(STICK_KEYS[axis + "+"])
    return keys


VK_CODES = {
    "tab": 0x09, "enter": 0x0D, "shift": 0x10, "ctrl": 0x11,
    "left": 0x25, "up": 0x26, "right": 0x27, "down": 0x28,
    "1": 0x31, "3": 0x33,
    **{chr(c): c - 32 for c in range(ord("a"), ord("z") + 1)},
}


class KeyboardBackend:
    """Mode cadangan: input jadi penekanan keyboard Windows (SendInput
    lewat keybd_event). Berguna sebelum ViGEmBus dipasang; game yang
    hanya menerima gamepad tidak akan merespons mode ini."""

    name = "keyboard cadangan (Windows)"

    def __init__(self):
        if sys.platform != "win32":
            raise RuntimeError("mode keyboard hanya untuk Windows")
        import ctypes
        self._user32 = ctypes.windll.user32
        self._held = set()
        self.last_state = empty_state()

    def _send(self, key, down):
        vk = VK_CODES.get(key)
        if vk:
            self._user32.keybd_event(vk, 0, 0 if down else 0x0002, 0)

    def apply(self, state):
        wanted = keyboard_keys_for(state)
        for key in wanted - self._held:
            self._send(key, True)
        for key in self._held - wanted:
            self._send(key, False)
        self._held = wanted
        self.last_state = state

    def reset(self):
        self.apply(empty_state())


class GamepadBackend:
    """Gamepad virtual Xbox 360 lewat vgamepad + ViGEmBus (Windows)."""

    name = "gamepad virtual Xbox 360 (vgamepad + ViGEmBus)"

    BUTTONS = {
        "a": "XUSB_GAMEPAD_A", "b": "XUSB_GAMEPAD_B",
        "x": "XUSB_GAMEPAD_X", "y": "XUSB_GAMEPAD_Y",
        "lb": "XUSB_GAMEPAD_LEFT_SHOULDER",
        "rb": "XUSB_GAMEPAD_RIGHT_SHOULDER",
        "back": "XUSB_GAMEPAD_BACK", "start": "XUSB_GAMEPAD_START",
        "ls": "XUSB_GAMEPAD_LEFT_THUMB", "rs": "XUSB_GAMEPAD_RIGHT_THUMB",
        "dpad_up": "XUSB_GAMEPAD_DPAD_UP",
        "dpad_down": "XUSB_GAMEPAD_DPAD_DOWN",
        "dpad_left": "XUSB_GAMEPAD_DPAD_LEFT",
        "dpad_right": "XUSB_GAMEPAD_DPAD_RIGHT",
    }

    def __init__(self):
        import vgamepad as vg  # opsional, hanya di Windows penerima
        self._vg = vg
        self._pad = vg.VX360Gamepad()
        self.last_state = empty_state()

    def apply(self, state):
        vg, pad = self._vg, self._pad
        for name, attr in self.BUTTONS.items():
            button = getattr(vg.XUSB_BUTTON, attr)
            if state["buttons"][name]:
                pad.press_button(button)
            else:
                pad.release_button(button)
        axes = state["axes"]
        # Sumbu Y dari HP positif ke bawah; gamepad positif ke atas.
        pad.left_joystick_float(axes["lx"], -axes["ly"])
        pad.right_joystick_float(axes["rx"], -axes["ry"])
        pad.left_trigger_float(axes["lt"])
        pad.right_trigger_float(axes["rt"])
        pad.update()
        self.last_state = state

    def reset(self):
        self.apply(empty_state())


def make_backend(mode):
    """mode: auto | gamepad | keyboard | sim. Mengembalikan backend aktif."""
    if mode == "sim":
        return SimBackend()
    if mode == "keyboard":
        return KeyboardBackend()
    if mode == "gamepad":
        return GamepadBackend()
    # auto: gamepad dulu, lalu keyboard, terakhir simulasi.
    errors = []
    for factory in (GamepadBackend, KeyboardBackend):
        try:
            return factory()
        except Exception as exc:  # driver/library belum ada, coba berikutnya
            errors.append(f"{factory.__name__}: {exc}")
    print("Gamepad virtual dan keyboard tidak tersedia, pakai simulasi.")
    for error in errors:
        print(f"  - {error}")
    return SimBackend()


# ---------------------------------------------------------------------------
# WebSocket minimal (RFC 6455) di atas standard library
# ---------------------------------------------------------------------------

WS_GUID = "258EAFA5-E914-47DA-95CA-C5AB0DC85B11"


def ws_accept_key(client_key):
    digest = hashlib.sha1((client_key + WS_GUID).encode()).digest()
    return base64.b64encode(digest).decode()


def ws_send(sock, payload, opcode=0x1):
    if isinstance(payload, str):
        payload = payload.encode()
    header = bytearray([0x80 | opcode])
    length = len(payload)
    if length < 126:
        header.append(length)
    elif length < 65536:
        header.append(126)
        header += struct.pack(">H", length)
    else:
        header.append(127)
        header += struct.pack(">Q", length)
    sock.sendall(bytes(header) + payload)


def _recv_exact(sock, count):
    data = b""
    while len(data) < count:
        chunk = sock.recv(count - len(data))
        if not chunk:
            raise ConnectionError("koneksi tertutup")
        data += chunk
    return data


def ws_recv(sock):
    """Baca satu pesan utuh. Mengembalikan (opcode, payload bytes)."""
    payload = b""
    opcode = None
    while True:
        first, second = _recv_exact(sock, 2)
        fin = first & 0x80
        frame_opcode = first & 0x0F
        masked = second & 0x80
        length = second & 0x7F
        if length == 126:
            length = struct.unpack(">H", _recv_exact(sock, 2))[0]
        elif length == 127:
            length = struct.unpack(">Q", _recv_exact(sock, 8))[0]
        mask = _recv_exact(sock, 4) if masked else None
        data = _recv_exact(sock, length) if length else b""
        if mask:
            data = bytes(b ^ mask[i % 4] for i, b in enumerate(data))
        if frame_opcode == 0x9:  # ping -> pong, lanjut baca
            ws_send(sock, data, opcode=0xA)
            continue
        if frame_opcode == 0x8:  # close
            return 0x8, data
        if opcode is None:
            opcode = frame_opcode
        payload += data
        if fin:
            return opcode, payload


# ---------------------------------------------------------------------------
# Server HTTP + WebSocket
# ---------------------------------------------------------------------------

def make_handler(server):
    class Handler(BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"

        def log_message(self, fmt, *args):
            pass  # terminal penerima biar bersih

        def _token_ok(self, query):
            given = parse_qs(query).get("token", [""])[0]
            return secrets.compare_digest(given, server.token)

        def _reply(self, code, body, content_type="text/plain; charset=utf-8"):
            data = body.encode() if isinstance(body, str) else body
            self.send_response(code)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(data)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(data)

        def do_GET(self):
            parsed = urlparse(self.path)
            if parsed.path == "/":
                if not self._token_ok(parsed.query):
                    self._reply(403, "Token salah. Scan ulang QR dari laptop.")
                    return
                html = STICK_HTML.read_text(encoding="utf-8")
                self._reply(200, html, "text/html; charset=utf-8")
            elif parsed.path == "/ws":
                self._handle_ws(parsed.query)
            elif parsed.path == "/health":
                self._reply(200, json.dumps({
                    "ok": True,
                    "mode": server.backend.name,
                    "hp_terhubung": server.active_client is not None,
                }), "application/json")
            else:
                self._reply(404, "Tidak ada halaman itu.")

        def _handle_ws(self, query):
            if not self._token_ok(query):
                self._reply(403, "Token salah.")
                return
            key = self.headers.get("Sec-WebSocket-Key")
            if not key:
                self._reply(400, "Bukan permintaan WebSocket.")
                return
            with server.client_lock:
                if server.active_client is not None:
                    self._reply(409, "Sudah ada HP yang terhubung. "
                                     "Putuskan dulu HP itu.")
                    return
                server.active_client = self.client_address
            try:
                self.send_response(101, "Switching Protocols")
                self.send_header("Upgrade", "websocket")
                self.send_header("Connection", "Upgrade")
                self.send_header("Sec-WebSocket-Accept", ws_accept_key(key))
                self.end_headers()
                self.close_connection = True
                try:
                    self.connection.setsockopt(
                        socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
                except OSError:
                    pass
                print(f"HP terhubung dari {self.client_address[0]}", flush=True)
                ws_send(self.connection, json.dumps({
                    "type": "welcome", "mode": server.backend.name,
                }))
                self._ws_loop()
            except (ConnectionError, OSError):
                pass
            finally:
                with server.client_lock:
                    server.active_client = None
                server.backend.reset()  # jangan sampai tombol nyangkut
                print("HP terputus, input direset.", flush=True)

        def _ws_loop(self):
            layout = "ps"
            while True:
                opcode, payload = ws_recv(self.connection)
                if opcode == 0x8:
                    return
                if opcode != 0x1:
                    continue
                try:
                    message = json.loads(payload.decode("utf-8"))
                except (ValueError, UnicodeDecodeError):
                    continue
                kind = message.get("type")
                if kind == "ping":
                    ws_send(self.connection, json.dumps(
                        {"type": "pong", "t": message.get("t")}))
                elif kind == "layout":
                    new_layout = message.get("layout")
                    if new_layout in LAYOUT_MAP:
                        layout = new_layout
                        server.backend.reset()
                        ws_send(self.connection, json.dumps(
                            {"type": "layout_ok", "layout": layout}))
                        print(f"Layout diganti ke {layout}", flush=True)
                elif kind == "state":
                    msg_layout = message.get("layout", layout)
                    if msg_layout in LAYOUT_MAP:
                        layout = msg_layout
                    state = normalize_state(
                        layout, message.get("buttons"), message.get("axes"))
                    server.backend.apply(state)

    return Handler


def make_server(host, port, token, backend):
    server = ThreadingHTTPServer((host, port), None)
    server.token = token
    server.backend = backend
    server.active_client = None
    server.client_lock = threading.Lock()
    server.RequestHandlerClass = make_handler(server)
    return server


def local_ip():
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        sock.connect(("8.8.8.8", 80))  # tidak mengirim apa-apa, cuma pilih rute
        return sock.getsockname()[0]
    except OSError:
        return "127.0.0.1"
    finally:
        sock.close()


def print_qr(url):
    try:
        import qrcode
    except ImportError:
        print("(QR tidak ditampilkan karena library qrcode belum terpasang; "
              "ketik alamat di atas di browser HP, atau pip install qrcode.)")
        return
    qr = qrcode.QRCode(border=1)
    qr.add_data(url)
    qr.make()
    qr.print_ascii(invert=True)


def main(argv=None):
    parser = argparse.ArgumentParser(
        description="Phone Stick: HP jadi stik game laptop lewat WiFi.")
    parser.add_argument("--port", type=int, default=8765)
    parser.add_argument("--host", default="0.0.0.0",
                        help="alamat dengar (default semua antarmuka lokal)")
    parser.add_argument("--mode", choices=["auto", "gamepad", "keyboard", "sim"],
                        default="auto")
    parser.add_argument("--token", default=None,
                        help="token sesi (default acak tiap jalan)")
    args = parser.parse_args(argv)

    backend = make_backend(args.mode)
    token = args.token or secrets.token_urlsafe(9)
    server = make_server(args.host, args.port, token, backend)
    ip = local_ip()
    url = f"http://{ip}:{args.port}/?token={token}"

    print("Phone Stick penerima jalan.")
    print(f"Mode aktif : {backend.name}")
    print(f"Alamat HP  : {url}")
    print("HP dan laptop harus di WiFi yang sama. Scan QR ini dari HP:")
    print_qr(url)
    print("Ctrl+C untuk berhenti.")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nBerhenti.")
    finally:
        backend.reset()
        server.server_close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
