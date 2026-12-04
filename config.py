from pathlib import Path
from urllib.parse import quote
import os

from dotenv import load_dotenv


# =========================================================
# BASE
# =========================================================

BASE_DIR = Path(__file__).resolve().parent

load_dotenv(BASE_DIR / ".env")


# =========================================================
# PROJECT
# =========================================================

PROJECT_NAME = "Smart Barrier Gate AI"
VERSION = "1.1.0-best4"


# =========================================================
# MODEL
# =========================================================

# best4 classes:
# - forklift
# - trolley / troli
# - object
#
# Loaded / empty tidak lagi berasal langsung dari class model.
# Status tersebut diturunkan oleh best4_adapter.py berdasarkan relasi spasial
# antara kendaraan dan object, lalu dikembalikan ke format output legacy.
_model_path_value = os.getenv("BARRIER_GATE_MODEL_PATH")
if _model_path_value is None and os.getenv("JETSON_USE_TENSORRT") == "1":
    if (BASE_DIR / "models/best4.engine").is_file():
        _model_path_value = "models/best4.engine"
if _model_path_value is None:
    _model_path_value = "models/best4.onnx"

_model_path = Path(_model_path_value).expanduser()
MODEL_PATH = _model_path if _model_path.is_absolute() else BASE_DIR / _model_path

# Global YOLO threshold. Detection di bawah nilai ini tidak dikeluarkan model.
CONFIDENCE = 0.35
IMAGE_SIZE = 416 #640

# =========================================================
# BEST4 RAW CLASS FILTER + SPATIAL ASSOCIATION
# =========================================================

MIN_CONF_VEHICLE = 0.35
MIN_CONF_OBJECT = 0.35

# Area pencarian muatan relatif terhadap bounding box forklift/trolley.
# Nilai ini sengaja sedikit diperluas karena bbox object/cargo dapat berada
# di atas atau sedikit di depan bbox kendaraan.
LOAD_ASSOCIATION_EXPAND_X = 0.25
LOAD_ASSOCIATION_EXPAND_TOP = 0.35
LOAD_ASSOCIATION_EXPAND_BOTTOM = 0.15

# Minimum intersection terhadap luas bbox object jika center object tidak
# masuk ke expanded vehicle box.
LOAD_ASSOCIATION_MIN_OBJECT_OVERLAP = 0.10

# =========================================================
# LEGACY OUTPUT CONFIDENCE FILTER
# =========================================================
# Setelah best4_adapter mengubah kelas menjadi forklift_loaded,
# forklift_empty, troli_loaded, troli_empty, threshold lama tetap digunakan.

MIN_CONF_EMPTY = 0.55
MIN_CONF_LOADED = 0.60


# =========================================================
# CAMERA SOURCE
# =========================================================

# Pilihan:
# "webcam"
# "rtsp"
# "video"

CAMERA_MODE = "rtsp"

# RTSP backend: "ffmpeg" (default) or "gstreamer" (Jetson hardware decode).
RTSP_CAPTURE_BACKEND = os.getenv(
    "RTSP_CAPTURE_BACKEND",
    "ffmpeg",
).strip().lower()
RTSP_GSTREAMER_CODEC = os.getenv(
    "RTSP_GSTREAMER_CODEC",
    "h264",
).strip().lower()
RTSP_GSTREAMER_LATENCY_MS = max(
    0,
    int(os.getenv("RTSP_GSTREAMER_LATENCY_MS", "100")),
)

if RTSP_CAPTURE_BACKEND not in {"ffmpeg", "gstreamer"}:
    raise RuntimeError(
        "RTSP_CAPTURE_BACKEND harus bernilai 'ffmpeg' atau 'gstreamer'."
    )

if RTSP_GSTREAMER_CODEC not in {"h264", "h265"}:
    raise RuntimeError(
        "RTSP_GSTREAMER_CODEC harus bernilai 'h264' atau 'h265'."
    )


# =========================================================
# WEBCAM
# =========================================================

WEBCAM_INDEX = 0


# =========================================================
# VIDEO RECORDING
# =========================================================

VIDEO_PATH = BASE_DIR / "videos" / "record_cctv.mp4"


# =========================================================
# CCTV / RTSP
# =========================================================

CCTV_IP = os.getenv("CCTV_IP")
CCTV_USERNAME = os.getenv("CCTV_USERNAME")
CCTV_PASSWORD = os.getenv("CCTV_PASSWORD")

CCTV_PORT = int(
    os.getenv("CCTV_PORT", "554")
)

CAMERA_NUMBER = int(
    os.getenv("CAMERA_NUMBER", "14")
)

STREAM_NUMBER = os.getenv(
    "STREAM_NUMBER",
    "02"
)


# =========================================================
# VALIDATE ENV
# =========================================================

if CAMERA_MODE == "rtsp":

    required_env = {
        "CCTV_IP": CCTV_IP,
        "CCTV_USERNAME": CCTV_USERNAME,
        "CCTV_PASSWORD": CCTV_PASSWORD,
    }

    missing = [
        key
        for key, value in required_env.items()
        if not value
    ]

    if missing:
        raise RuntimeError(
            "Environment variable belum diisi: "
            + ", ".join(missing)
        )


# =========================================================
# RTSP URL
# =========================================================

# Password harus URL encoded.
# Contoh @ menjadi %40 secara otomatis.

CCTV_USERNAME_ENCODED = quote(
    CCTV_USERNAME or "",
    safe=""
)

CCTV_PASSWORD_ENCODED = quote(
    CCTV_PASSWORD or "",
    safe=""
)

# Camera 14:
# 1401 = main stream
# 1402 = sub stream

CCTV_CHANNEL = (
    f"{CAMERA_NUMBER}"
    f"{STREAM_NUMBER}"
)

RTSP_URL = (
    f"rtsp://"
    f"{CCTV_USERNAME_ENCODED}:"
    f"{CCTV_PASSWORD_ENCODED}"
    f"@{CCTV_IP}:"
    f"{CCTV_PORT}"
    f"/Streaming/Channels/"
    f"{CCTV_CHANNEL}"
)


# =========================================================
# DISPLAY
# =========================================================

WINDOW_NAME = (
    f"{PROJECT_NAME} - "
    f"Cam{CAMERA_NUMBER:03d}"
)

# Posisi fisik CCTV. Kredensial/channel lama menjadi default kedua kamera.
DUAL_CAMERA_ENABLED = os.getenv("DUAL_CAMERA_ENABLED", "1").lower() not in {"0", "false", "no"}
CAMERA_STALE_SECONDS = 2.0
# Koordinat ROI relatif terhadap gambar kamera, bukan panel/letterbox.
# Poligon Plant 1 mengikuti batas area jalan yang ditandai garis putus-putus.
# ROI Plant 2 sengaja belum diaktifkan sampai kamera terpasang dan dikalibrasi.
# Urutan titik: kiri-atas, kanan-atas, kanan-bawah, kiri-bawah.
CAMERA_ROIS = {
    "plant1": {
        "left": ((0.452, 0.424), (0.758, 0.424), (0.850, 0.995), (0.406, 0.995)),
        "right": ((0.319, 0.342), (0.621, 0.311), (0.663, 0.995), (0.326, 0.995)),
    },
    "plant2": {"left": None, "right": None},
}
CAMERA_ROI_STYLES = {
    "left": {"color": (0, 0, 0), "outline_color": (0, 215, 255), "thickness": 2},
    "right": {"color": (0, 0, 0), "outline_color": (0, 215, 255), "thickness": 2},
}
# Video dan inferensi memiliki laju terpisah; tidak mengantre frame AI lama.
DISPLAY_TARGET_FPS = max(1, min(60, int(os.getenv("DISPLAY_TARGET_FPS", "30"))))
DETECTION_MAX_AGE_SECONDS = 1.0
ONNX_CPU_THREADS = max(1, int(os.getenv("ONNX_CPU_THREADS", str(min(8, max(1, (os.cpu_count() or 2) // 2))))))

WEB_UI_ENABLED = os.getenv("WEB_UI_ENABLED", "0").strip().lower() in {"1", "true", "yes"}
WEB_UI_HOST = os.getenv("WEB_UI_HOST", "0.0.0.0").strip()
WEB_UI_PORT = int(os.getenv("WEB_UI_PORT", "8080"))
WEB_UI_USERNAME = os.getenv("WEB_UI_USERNAME", "")
WEB_UI_PASSWORD = os.getenv("WEB_UI_PASSWORD", "")
WEB_UI_FPS = max(1, min(30, int(os.getenv("WEB_UI_FPS", "10"))))
WEB_UI_JPEG_QUALITY = max(40, min(95, int(os.getenv("WEB_UI_JPEG_QUALITY", "70"))))
WEB_UI_WIDTH = max(320, int(os.getenv("WEB_UI_WIDTH", "960")))
DISPLAY_LOCAL_UI = os.getenv("DISPLAY_LOCAL_UI", "1").strip().lower() not in {"0", "false", "no"}

if not 1 <= WEB_UI_PORT <= 65535:
    raise RuntimeError("WEB_UI_PORT harus berada di antara 1 dan 65535.")

if bool(WEB_UI_USERNAME) != bool(WEB_UI_PASSWORD):
    raise RuntimeError(
        "WEB_UI_USERNAME dan WEB_UI_PASSWORD harus diisi bersama-sama."
    )

if WEB_UI_ENABLED and WEB_UI_USERNAME and len(WEB_UI_PASSWORD) < 12:
    raise RuntimeError(
        "WEB_UI_PASSWORD harus minimal 12 karakter saat Basic Auth digunakan."
    )


def camera_settings(plant, role, side, default_ip, legacy_side=None):
    prefix = f"CCTV_{plant.upper()}_{role.upper()}_"
    legacy_prefix = f"CCTV_{legacy_side.upper()}_" if legacy_side else ""

    def setting(name, default):
        value = os.getenv(prefix + name)
        if value is None and legacy_prefix:
            value = os.getenv(legacy_prefix + name)
        return default if value is None else value

    default_enabled = "1" if plant == "plant1" else os.getenv("CCTV_PLANT2_ENABLED", "0")
    ip = setting("IP", default_ip)
    username = setting("USERNAME", CCTV_USERNAME or "")
    password = setting("PASSWORD", CCTV_PASSWORD or "")
    port = int(setting("PORT", str(CCTV_PORT)))
    number = int(setting("CAMERA_NUMBER", str(CAMERA_NUMBER)))
    stream = setting("STREAM_NUMBER", STREAM_NUMBER)
    enabled_value = str(setting("ENABLED", default_enabled)).strip().lower()
    return {
        "plant": plant,
        "role": role,
        "side": side,
        "ip": ip,
        "enabled": enabled_value not in {"0", "false", "no", "off"},
        "url": (f"rtsp://{quote(username, safe='')}:{quote(password, safe='')}"
                f"@{ip}:{port}/Streaming/Channels/{number}{stream}"),
    }


CAMERAS = (
    camera_settings("plant1", "MASUK", "left", "192.168.6.101", "LEFT"),
    camera_settings("plant1", "KELUAR", "right", "192.168.6.100", "RIGHT"),
    camera_settings("plant2", "MASUK", "left", "192.168.6.102"),
    camera_settings("plant2", "KELUAR", "right", "192.168.6.103"),
)

PLANTS = ("plant1", "plant2")

FULLSCREEN = True

DISPLAY_WIDTH = 1920
DISPLAY_HEIGHT = 1080

TOP_BAR_HEIGHT = 100
BOTTOM_PANEL_HEIGHT = 70

MAX_DISTANCE = 5.0

# =========================================================

# NODE-RED

# =========================================================

NODE_RED_ENABLED = os.getenv("NODE_RED_ENABLED", "1").strip().lower() in {
    "1", "true", "yes", "on",
}
NODE_RED_URL = os.getenv(
    "NODE_RED_URL",
    "http://192.168.5.2:1880/barrier-gate/detection",
).strip()
NODE_RED_TIMEOUT = float(os.getenv("NODE_RED_TIMEOUT", "3.0"))

if NODE_RED_ENABLED and not NODE_RED_URL:
    raise RuntimeError("NODE_RED_URL wajib diisi saat integrasi Node-RED aktif.")

NODE_RED_PLANT2_ENABLED = os.getenv(
    "NODE_RED_PLANT2_ENABLED", "0"
).strip().lower() in {"1", "true", "yes", "on"}
NODE_RED_PLANT2_URL = os.getenv("NODE_RED_PLANT2_URL", "").strip()

if NODE_RED_PLANT2_ENABLED and not NODE_RED_PLANT2_URL:
    raise RuntimeError(
        "NODE_RED_PLANT2_URL wajib diisi saat NODE_RED_PLANT2_ENABLED aktif."
    )
