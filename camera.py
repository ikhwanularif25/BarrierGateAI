import cv2
import threading
import time


def build_rtsp_gstreamer_pipeline(source, codec="h264", latency_ms=100, timeout_ms=2000):
    if codec not in {"h264", "h265"}:
        raise ValueError(f"Unsupported GStreamer RTSP codec: {codec}")

    depay = "rtph264depay" if codec == "h264" else "rtph265depay"
    parser = "h264parse" if codec == "h264" else "h265parse"
    return (
        f'rtspsrc location="{source}" protocols=tcp '
        f"latency={latency_ms} tcp-timeout={timeout_ms * 1000} ! "
        f"{depay} ! {parser} ! nvv4l2decoder ! nvvidconv ! "
        "video/x-raw,format=BGRx ! videoconvert ! "
        "video/x-raw,format=BGR ! "
        "appsink max-buffers=1 drop=true sync=false"
    )


def open_rtsp_capture(
    source,
    backend="ffmpeg",
    codec="h264",
    latency_ms=100,
    timeout_ms=2000,
):
    """Open RTSP through FFmpeg or a Jetson GStreamer/NVIDIA decode pipeline."""
    if backend == "ffmpeg":
        return cv2.VideoCapture(
            source,
            cv2.CAP_FFMPEG,
            [
                cv2.CAP_PROP_OPEN_TIMEOUT_MSEC,
                timeout_ms,
                cv2.CAP_PROP_READ_TIMEOUT_MSEC,
                timeout_ms,
            ],
        )

    if backend != "gstreamer":
        raise ValueError(f"Unsupported RTSP capture backend: {backend}")
    pipeline = build_rtsp_gstreamer_pipeline(
        source,
        codec=codec,
        latency_ms=latency_ms,
        timeout_ms=timeout_ms,
    )
    return cv2.VideoCapture(pipeline, cv2.CAP_GSTREAMER)


class LatestFrameCamera:
    """
    Camera reader untuk realtime AI.

    Thread kamera terus membaca RTSP.
    Frame lama tidak diantrikan untuk inference.
    Program AI hanya mengambil frame terbaru.
    """

    def __init__(
        self,
        source,
        backend=cv2.CAP_FFMPEG,
        reconnect=True,
        reconnect_delay=1.0,
        gstreamer_codec="h264",
        gstreamer_latency_ms=100,
    ):
        self.source = source
        self.backend = backend
        self.gstreamer_codec = gstreamer_codec
        self.gstreamer_latency_ms = gstreamer_latency_ms

        self.reconnect = reconnect
        self.reconnect_delay = reconnect_delay

        self.cap = None

        self.frame = None
        self.frame_timestamp = None
        self.frame_id = 0

        self.running = False
        self.connected = False

        self.lock = threading.Lock()
        self.thread = None

    # =========================================================
    # OPEN CAMERA
    # =========================================================

    def _open(self):

        if self.cap is not None:
            self.cap.release()

        print("Connecting camera...")

        if isinstance(self.backend, str):
            self.cap = open_rtsp_capture(
                self.source,
                backend=self.backend,
                codec=self.gstreamer_codec,
                latency_ms=self.gstreamer_latency_ms,
            )
        else:
            self.cap = cv2.VideoCapture(self.source, self.backend)

        if self.backend != "gstreamer":
            self.cap.set(cv2.CAP_PROP_BUFFERSIZE, 1)

        self.connected = self.cap.isOpened()

        if self.connected:
            print("Camera stream opened.")
        else:
            print("Camera stream failed.")

        return self.connected

    # =========================================================
    # START
    # =========================================================

    def start(self):

        if self.running:
            return self

        self.running = True

        self._open()

        self.thread = threading.Thread(
            target=self._reader_loop,
            daemon=True
        )

        self.thread.start()

        return self

    # =========================================================
    # CAMERA THREAD
    # =========================================================

    def _reader_loop(self):

        while self.running:

            if (
                self.cap is None
                or not self.cap.isOpened()
            ):

                self.connected = False

                if not self.reconnect:
                    break

                time.sleep(
                    self.reconnect_delay
                )

                self._open()

                continue

            ret, frame = self.cap.read()

            if not ret:

                self.connected = False

                print(
                    "RTSP frame gagal dibaca. "
                    "Mencoba reconnect..."
                )

                self.cap.release()

                if self.reconnect:

                    time.sleep(
                        self.reconnect_delay
                    )

                    self._open()

                    continue

                break

            # =================================================
            # ONLY KEEP LATEST FRAME
            # =================================================

            with self.lock:

                self.frame = frame

                self.frame_timestamp = (
                    time.perf_counter()
                )

                self.frame_id += 1

            self.connected = True

    # =========================================================
    # READ LATEST FRAME
    # =========================================================

    def read(self):

        with self.lock:

            if self.frame is None:

                return (
                    False,
                    None,
                    None,
                    None
                )

            # Each capture replaces this array; consumers only read it or render copies.
            return (
                True,
                self.frame,
                self.frame_timestamp,
                self.frame_id
            )

    # =========================================================
    # STATUS
    # =========================================================

    def isOpened(self):

        return (
            self.connected
            or self.frame is not None
        )

    # =========================================================
    # RELEASE
    # =========================================================

    def release(self):

        print(
            "Closing camera..."
        )

        self.running = False

        if self.cap is not None:
            self.cap.release()

        if self.thread is not None:
            self.thread.join(
                timeout=2
            )

        self.connected = False