import time
import uuid
from datetime import datetime
from pathlib import Path

import cv2

from config import MIN_CONF_EMPTY, MIN_CONF_LOADED


class FunctionalTestLogger:
    """Local snapshot logger for functional test Barrier Gate AI.

    Logger TIDAK menentukan ROI/gate rule sendiri.
    Caller wajib mengirim hanya detection yang sudah lolos rule UI2.

    - Snapshot disimpan lokal.
    - Cooldown per zone + class mencegah spam satu objek setiap frame.
    - Confidence threshold per status dibaca dari config.py.
    """

    TRACKED_CLASSES = {
        "forklift_loaded",
        "forklift_empty",
        "troli_loaded",
        "troli_empty",
    }

    def __init__(
        self,
        snapshot_dir,
        cooldown_seconds=10.0,
        camera_name="CAM",
        jpeg_quality=85,
    ):
        self.snapshot_dir = Path(snapshot_dir)
        self.snapshot_dir.mkdir(parents=True, exist_ok=True)

        self.cooldown_seconds = float(cooldown_seconds)
        self.camera_name = camera_name
        self.jpeg_quality = int(jpeg_quality)
        self.last_event = {}

        print(
            "Functional test thresholds: "
            f"EMPTY>={MIN_CONF_EMPTY:.2f}, "
            f"LOADED>={MIN_CONF_LOADED:.2f}"
        )
        print("Functional test snapshots: local only")

    def _normalize_name(self, name):
        return str(name).replace("empety", "empty").strip().lower()

    def _passes_confidence(self, class_name, confidence):
        if class_name.endswith("_loaded"):
            return confidence >= MIN_CONF_LOADED

        if class_name.endswith("_empty"):
            return confidence >= MIN_CONF_EMPTY

        return False

    def _can_log(self, zone, class_name):
        key = f"{zone}:{class_name}"
        now = time.monotonic()
        previous = self.last_event.get(key, 0.0)

        if now - previous < self.cooldown_seconds:
            return False

        return True

    def process(
        self,
        snapshot_frame,
        qualified_detections,
        source="FUNCTIONAL_TEST_UI2",
        zone="OUT",
    ):
        """Log hanya detection yang SUDAH lolos rule UI2 dan confidence filter.

        `snapshot_frame` adalah canvas UI2 final agar gambar yang disimpan
        identik dengan tampilan operator.
        """
        if snapshot_frame is None or not qualified_detections:
            return 0

        logged = 0

        for obj in qualified_detections:
            class_name = self._normalize_name(obj.get("name", ""))

            if class_name not in self.TRACKED_CLASSES:
                continue

            confidence = float(obj.get("confidence", 0.0))

            if not self._passes_confidence(class_name, confidence):
                print(
                    f"[FUNCTION TEST] confidence rejected | {class_name} | "
                    f"conf={confidence:.2f}"
                )
                continue

            if not self._can_log(zone, class_name):
                continue

            event_id = uuid.uuid4().hex[:12]
            timestamp = datetime.now()

            filename = (
                f"{timestamp.strftime('%Y%m%d_%H%M%S_%f')[:-3]}_"
                f"{self.camera_name}_{zone}_{class_name}_{event_id}.jpg"
            )
            image_path = self.snapshot_dir / filename

            # Simpan canvas UI2 apa adanya. Tidak menggambar overlay baru.
            saved = cv2.imwrite(
                str(image_path),
                snapshot_frame,
                [cv2.IMWRITE_JPEG_QUALITY, self.jpeg_quality],
            )
            if not saved:
                raise OSError(f"Gagal menyimpan snapshot: {image_path}")
            self.last_event[f"{zone}:{class_name}"] = time.monotonic()
            logged += 1
            print(
                f"[FUNCTION TEST] snapshot saved | {source} | {zone} | "
                f"{class_name} | conf={confidence:.2f} | {filename}"
            )

        return logged