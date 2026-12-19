"""Minimal WebSocket client (RFC 6455, text frames only) for the gNB's remote-control metrics feed.

OCUDU does not write JSON metrics to a file. With `remote_control: {enabled: true, enable_metrics_subscription: true}`
(default port 8001) and `metrics: {enable_json: true}`, it pushes one JSON text message per report to every client that sent
`{"cmd": "metrics_subscribe"}`. Standard library only, so the homelab tools need no extra packages.
"""

import base64
import hashlib
import json
import os
import socket
import struct
import threading

GUID = b"258EAFA5-E914-47DA-95CA-C5AB0DC85B11"


def _recv_exact(sock: socket.socket, n: int) -> bytes:
    buf = b""
    while len(buf) < n:
        chunk = sock.recv(n - len(buf))
        if not chunk:
            raise ConnectionError("closed")
        buf += chunk
    return buf


def encode_frame(opcode: int, payload: bytes, mask: bool = True) -> bytes:
    head = bytes([0x80 | opcode])
    n = len(payload)
    mbit = 0x80 if mask else 0
    if n < 126:
        head += bytes([mbit | n])
    elif n < 65536:
        head += bytes([mbit | 126]) + struct.pack(">H", n)
    else:
        head += bytes([mbit | 127]) + struct.pack(">Q", n)
    if not mask:
        return head + payload
    key = os.urandom(4)
    return head + key + bytes(b ^ key[i % 4] for i, b in enumerate(payload))


def read_frame(sock: socket.socket, max_bytes: int = 64 * 1024 * 1024) -> tuple[bool, int, bytes]:
    """Returns (fin, opcode, payload) of one frame."""
    b0, b1 = _recv_exact(sock, 2)
    n = b1 & 0x7F
    if n == 126:
        n = struct.unpack(">H", _recv_exact(sock, 2))[0]
    elif n == 127:
        n = struct.unpack(">Q", _recv_exact(sock, 8))[0]
    if n > max_bytes:
        raise ValueError("frame too large")
    key = _recv_exact(sock, 4) if b1 & 0x80 else b""
    data = _recv_exact(sock, n) if n else b""
    if key:
        data = bytes(b ^ key[i % 4] for i, b in enumerate(data))
    return bool(b0 & 0x80), b0 & 0x0F, data


def handshake(sock: socket.socket, host: str, port: int, path: str = "/") -> None:
    key = base64.b64encode(os.urandom(16)).decode()
    sock.sendall((f"GET {path} HTTP/1.1\r\nHost: {host}:{port}\r\nUpgrade: websocket\r\nConnection: Upgrade\r\n"
                  f"Sec-WebSocket-Key: {key}\r\nSec-WebSocket-Version: 13\r\n\r\n").encode())
    resp = b""
    while b"\r\n\r\n" not in resp:
        chunk = sock.recv(1024)
        if not chunk:
            raise ConnectionError("closed during handshake")
        resp += chunk
        if len(resp) > 16384:
            raise ConnectionError("bad handshake")
    head, _, rest = resp.partition(b"\r\n\r\n")
    if b" 101 " not in head.split(b"\r\n")[0]:
        raise ConnectionError("server refused the WebSocket upgrade: " + head.split(b"\r\n")[0].decode("latin1"))
    accept = base64.b64encode(hashlib.sha1(key.encode() + GUID).digest())
    if accept.lower() not in head.lower():
        raise ConnectionError("bad Sec-WebSocket-Accept")
    if rest:
        raise ConnectionError("unexpected data after handshake")  # the server speaks only after our command


class MetricsFeed:
    """Subscribes to the gNB metrics and hands each JSON message (as text) to `callback`. Reconnects until stopped."""

    def __init__(self, host: str, port: int, callback, retry_s: float = 2.0, on_state=None):
        self.host, self.port, self.callback, self.retry_s = host, port, callback, retry_s
        self.on_state = on_state or (lambda state: None)
        self._stop = threading.Event()
        self._sock: socket.socket | None = None
        self._thread: threading.Thread | None = None

    def run_once(self) -> None:
        """One connection: subscribe and deliver messages until it drops. Raises on any problem."""
        sock = socket.create_connection((self.host, self.port), timeout=5)
        self._sock = sock
        try:
            handshake(sock, self.host, self.port)
            sock.sendall(encode_frame(0x1, json.dumps({"cmd": "metrics_subscribe"}).encode()))
            sock.settimeout(30)
            self.on_state("connected")
            msg = b""
            while not self._stop.is_set():
                try:
                    fin, op, data = read_frame(sock)
                except socket.timeout:
                    continue  # the server pings every few seconds; a quiet gNB just has nothing to report
                if op == 0x8:
                    return
                if op == 0x9:
                    sock.sendall(encode_frame(0xA, data))
                elif op in (0x1, 0x0):
                    msg += data
                    if fin:
                        self.callback(msg.decode("utf-8", "replace"))
                        msg = b""
        finally:
            sock.close()

    def start(self):
        def run():
            while not self._stop.is_set():
                try:
                    self.run_once()
                    self.on_state("closed by the gNB")
                except (OSError, ValueError, ConnectionError) as e:
                    self.on_state(f"not connected ({e})")
                self._stop.wait(self.retry_s)
        self._thread = threading.Thread(target=run, daemon=True)
        self._thread.start()

    def stop(self):
        self._stop.set()
        if self._sock:
            try:
                self._sock.close()
            except OSError:
                pass
