"""Authenticated MJPEG server for read-only remote monitoring."""
import base64
import binascii
import hmac
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlsplit

import cv2


_PAGE = b"""<!doctype html>
<html lang="id">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>Smart Barrier Gate AI</title>
  <style>
    html, body { margin: 0; min-height: 100%; background: #101316; color: #eee;
      font: 16px system-ui, sans-serif; }
    main { max-width: 1600px; margin: auto; padding: 16px; }
    h1 { color: #ffe000; font-size: 1.2rem; font-weight: 500; }
    img { display: block; width: 100%; height: auto; background: #000; }
  </style>
</head>
<body><main>
  <h1>SMART BARRIER GATE / DUAL CCTV</h1>
  <img src="/stream.mjpg" alt="Live CCTV dashboard">
</main></body>
</html>"""


class BrowserStreamServer:
    """Serve the latest rendered dashboard without running inference per client."""

    def __init__(self, host, port, username, password, fps=10, quality=70, max_width=960):
        self.username = username
        self.password = password
        self.min_frame_interval = 1.0 / fps
        self.quality = quality
        self.max_width = max_width
        self._condition = threading.Condition()
        self._latest_jpeg = None
        self._sequence = 0
        self._closed = False
        self._last_encoded_at = 0.0
        self._pending_frame = None
        self._server_started = False
        self._encoder_started = False
        owner = self

        class Handler(BaseHTTPRequestHandler):
            protocol_version = "HTTP/1.0"

            def log_message(self, format_string, *args):
                return

            def _authorized(self):
                if not owner.username and not owner.password:
                    return True

                header = self.headers.get("Authorization", "")
                scheme, separator, encoded = header.partition(" ")
                if not separator or scheme.lower() != "basic":
                    return False
                try:
                    decoded = base64.b64decode(encoded, validate=True).decode("utf-8")
                    username, password = decoded.split(":", 1)
                except (binascii.Error, UnicodeDecodeError, ValueError):
                    return False
                return (
                    hmac.compare_digest(username.encode("utf-8"), owner.username.encode("utf-8"))
                    and hmac.compare_digest(password.encode("utf-8"), owner.password.encode("utf-8"))
                )

            def _send_headers(self, content_type):
                self.send_header("Content-Type", content_type)
                self.send_header("Cache-Control", "no-store, no-cache, must-revalidate")
                self.send_header("X-Content-Type-Options", "nosniff")

            def do_GET(self):
                if not self._authorized():
                    self.send_response(401)
                    self.send_header("WWW-Authenticate", 'Basic realm="BarrierGateAI", charset="UTF-8"')
                    self.send_header("Cache-Control", "no-store")
                    self.end_headers()
                    return

                path = urlsplit(self.path).path
                if path == "/":
                    self.send_response(200)
                    self._send_headers("text/html; charset=utf-8")
                    self.send_header("Content-Security-Policy", "default-src 'none'; img-src 'self'; style-src 'unsafe-inline'")
                    self.end_headers()
                    self.wfile.write(_PAGE)
                    return

                if path != "/stream.mjpg":
                    self.send_error(404)
                    return

                self.send_response(200)
                self._send_headers("multipart/x-mixed-replace; boundary=frame")
                self.end_headers()
                sequence = 0
                try:
                    while True:
                        with owner._condition:
                            owner._condition.wait_for(
                                lambda: owner._sequence > sequence or owner._closed,
                                timeout=2.0,
                            )
                            if owner._closed:
                                return
                            if owner._sequence <= sequence:
                                continue
                            sequence = owner._sequence
                            jpeg = owner._latest_jpeg

                        if jpeg is None:
                            continue
                        self.wfile.write(
                            b"--frame\r\n"
                            b"Content-Type: image/jpeg\r\n"
                            + f"Content-Length: {len(jpeg)}\r\n\r\n".encode("ascii")
                            + jpeg
                            + b"\r\n"
                        )
                        self.wfile.flush()
                except (BrokenPipeError, ConnectionAbortedError, ConnectionResetError):
                    return

        self._server = ThreadingHTTPServer((host, port), Handler)
        self._server.daemon_threads = True
        self._thread = threading.Thread(
            target=self._server.serve_forever,
            name="BrowserMJPEG",
            daemon=True,
        )
        self._encoder_thread = threading.Thread(
            target=self._encode_loop,
            name="BrowserJPEGEncoder",
            daemon=True,
        )

    def start(self):
        self._encoder_thread.start()
        self._encoder_started = True
        self._thread.start()
        self._server_started = True

    def publish(self, frame):
        with self._condition:
            if self._closed:
                return
            self._pending_frame = frame
            self._condition.notify_all()

    def _encode_loop(self):
        while True:
            with self._condition:
                self._condition.wait_for(
                    lambda: self._pending_frame is not None or self._closed
                )
                if self._closed:
                    return

                delay = self.min_frame_interval - (time.monotonic() - self._last_encoded_at)
                if delay > 0:
                    self._condition.wait(timeout=delay)
                    continue

                frame = self._pending_frame
                self._pending_frame = None

            try:
                frame_height, frame_width = frame.shape[:2]
                if frame_width > self.max_width:
                    target_height = max(1, round(frame_height * self.max_width / frame_width))
                    frame = cv2.resize(
                        frame,
                        (self.max_width, target_height),
                        interpolation=cv2.INTER_AREA,
                    )
                encoded, buffer = cv2.imencode(
                    ".jpg",
                    frame,
                    [cv2.IMWRITE_JPEG_QUALITY, self.quality],
                )
            except cv2.error as exc:
                print(f"Web UI JPEG encode gagal: {exc}")
                continue
            if not encoded:
                print("Web UI JPEG encode gagal: OpenCV tidak menghasilkan frame.")
                continue

            with self._condition:
                if self._closed:
                    return
                self._latest_jpeg = buffer.tobytes()
                self._sequence += 1
                self._last_encoded_at = time.monotonic()
                self._condition.notify_all()

    def close(self):
        with self._condition:
            if self._closed:
                return
            self._closed = True
            self._pending_frame = None
            self._condition.notify_all()
        if self._server_started:
            self._server.shutdown()
        self._server.server_close()
        if self._server_started and self._thread.is_alive():
            self._thread.join(timeout=2)
        if self._encoder_started and self._encoder_thread.is_alive():
            self._encoder_thread.join(timeout=2)
