import cv2
import numpy as np

from best4_adapter import adapt_best4_detections
from config import (
    MIN_CONF_VEHICLE,
    MIN_CONF_OBJECT,
    LOAD_ASSOCIATION_EXPAND_X,
    LOAD_ASSOCIATION_EXPAND_TOP,
    LOAD_ASSOCIATION_EXPAND_BOTTOM,
    LOAD_ASSOCIATION_MIN_OBJECT_OVERLAP,
    CAMERA_ROIS,
    CAMERA_ROI_STYLES,
)


class BarrierGateUI:

    def __init__(
        self,
        width=1920,
        height=1080,
        top_height=90,
        bottom_height=60,
        max_distance=5.0
    ):
        self.width = width
        self.height = height
        self.top_height = top_height
        self.bottom_height = bottom_height
        self.max_distance = max_distance

        self.bg_black = (0, 0, 0)
        self.header_gray = (115, 115, 115)
        self.white = (245, 245, 245)
        self.black = (0, 0, 0)
        self.yellow = (0, 230, 255)
        self.green = (80, 190, 80)
        self.red = (40, 40, 255)
        self.gray = (170, 170, 170)
        self.pink = (180, 105, 255)

    def put_text(
        self,
        image,
        text,
        position,
        scale=0.7,
        color=(255, 255, 255),
        thickness=2
    ):
        cv2.putText(
            image,
            text,
            position,
            cv2.FONT_HERSHEY_SIMPLEX,
            scale,
            color,
            thickness,
            cv2.LINE_AA
        )

    def put_center_text(
        self,
        image,
        text,
        x1,
        y1,
        x2,
        y2,
        scale=1.0,
        color=(255, 255, 255),
        thickness=2
    ):
        text_size = cv2.getTextSize(
            text,
            cv2.FONT_HERSHEY_SIMPLEX,
            scale,
            thickness
        )[0]

        text_x = x1 + ((x2 - x1) - text_size[0]) // 2
        text_y = y1 + ((y2 - y1) + text_size[1]) // 2

        self.put_text(
            image,
            text,
            (text_x, text_y),
            scale=scale,
            color=color,
            thickness=thickness
        )

    def draw_header(
        self,
        canvas,
        fps,
        inference_ms,
        gate_logic
    ):
        cv2.rectangle(
            canvas,
            (0, 0),
            (self.width, self.top_height),
            self.header_gray,
            -1
        )

        self.put_text(
            canvas,
            "AI POWERED SMART BARRIER GATE",
            (145, 58),
            scale=1.35,
            color=self.yellow,
            thickness=3
        )

        status_x = int(self.width * 0.49)

        self.put_text(
            canvas,
            "OUT ZONE",
            (status_x, 28),
            scale=0.70,
            color=self.yellow,
            thickness=2
        )

        self.put_text(
            canvas,
            gate_logic["line1"],
            (status_x, 52),
            scale=0.65,
            color=gate_logic["line1_color"],
            thickness=2
        )

        self.put_text(
            canvas,
            gate_logic["line2"],
            (status_x, 76),
            scale=0.65,
            color=gate_logic["line2_color"],
            thickness=2
        )

        info_x = self.width - 190

        self.put_text(
            canvas,
            f"MAX DISTANCE {self.max_distance:.1f} M",
            (info_x, 24),
            scale=0.62,
            color=self.yellow,
            thickness=2
        )

        self.put_text(
            canvas,
            f"YOLO {inference_ms:.0f}MS",
            (info_x, 50),
            scale=0.62,
            color=self.yellow,
            thickness=2
        )

        self.put_text(
            canvas,
            f"FPS {fps:.1f}",
            (info_x, 76),
            scale=0.62,
            color=self.yellow,
            thickness=2
        )

    def get_roi_polygon(self, frame_w, frame_h):
        return np.array(
            [
                (int(frame_w * 0.33), int(frame_h * 0.50)),
                (int(frame_w * 0.63), int(frame_h * 0.24)),
                (int(frame_w * 0.90), int(frame_h * 0.58)),
                (int(frame_w * 0.57), int(frame_h * 1.03)),
            ],
            dtype=np.int32
        )

    def draw_roi_polygon(self, frame, pts, color=None, thickness=6):
        cv2.polylines(
            frame,
            [pts],
            isClosed=True,
            color=self.pink if color is None else color,
            thickness=thickness
        )

    def is_detection_inside_roi(
        self,
        x1,
        y1,
        x2,
        y2,
        roi_pts
    ):
        center_x = int((x1 + x2) / 2)
        center_y = int((y1 + y2) / 2)

        if roi_pts is None:
            return False, center_x, center_y

        result = cv2.pointPolygonTest(
            roi_pts,
            (center_x, center_y),
            False
        )

        return result >= 0, center_x, center_y

    def get_gate_logic(
        self,
        roi_objects,
        validated=False
    ):
        if not roi_objects:
            return {
                "line1": "-",
                "line2": "-",
                "line1_color": self.red,
                "line2_color": self.red,
                "gate_state": "standby"
            }

        loaded_name = None
        empty_name = None

        for obj in roi_objects:
            name = obj["name"]
            if name in ["forklift_loaded", "troli_loaded"]:
                loaded_name = name
                break

        for obj in roi_objects:
            name = obj["name"]
            if name in ["forklift_empty", "troli_empty"]:
                empty_name = name
                break

        if loaded_name is not None:
            if loaded_name == "forklift_loaded":
                line1 = "FORKLIFT TERDETEKSI (ADA MUATAN)"
            else:
                line1 = "TROLI TERDETEKSI (ADA MUATAN)"

            if validated:
                return {
                    "line1": line1,
                    "line2": "VALIDATE OK",
                    "line1_color": self.green,
                    "line2_color": self.green,
                    "gate_state": "open"
                }

            return {
                "line1": line1,
                "line2": "LAKUKAN VALIDATE UNTUK MEMBUKA PORTAL",
                "line1_color": self.green,
                "line2_color": self.red,
                "gate_state": "lock"
            }

        if empty_name is not None:
            if empty_name == "forklift_empty":
                line1 = "FORKLIFT TERDETEKSI (TIDAK ADA MUATAN)"
            else:
                line1 = "TROLI TERDETEKSI (TIDAK ADA MUATAN)"

            return {
                "line1": line1,
                "line2": "EMPTY | MENUNGGU KEPUTUSAN NODE-RED",
                "line1_color": self.yellow,
                "line2_color": self.yellow,
                "gate_state": "countdown"
            }

        return {
            "line1": "-",
            "line2": "-",
            "line1_color": self.red,
            "line2_color": self.red,
            "gate_state": "standby"
        }

    def get_gate_bar_style(self, gate_state):
        if gate_state == "open":
            return self.green, "OPEN"

        if gate_state == "lock":
            return self.red, "LOCK"

        if gate_state == "countdown":
            return self.yellow, "EMPTY | MENUNGGU NODE-RED"

        return self.gray, "STANDBY"

    def draw_bottom_gate_status(self, canvas, gate_logic):
        bar_y1 = self.height - self.bottom_height
        bar_y2 = self.height

        color, text = self.get_gate_bar_style(
            gate_logic["gate_state"]
        )

        cv2.rectangle(
            canvas,
            (0, bar_y1),
            (self.width, bar_y2),
            color,
            -1
        )

        self.put_center_text(
            canvas,
            text,
            0,
            bar_y1,
            self.width,
            bar_y2,
            scale=1.0,
            color=self.black,
            thickness=2
        )

    def _raw_detection_color(self, name, inside_roi):
        """Raw model detections remain visible both inside and outside ROI."""
        if not inside_roi:
            return self.gray

        if name == "forklift":
            return self.green

        if name in {"trolley", "troli"}:
            return self.yellow

        if name == "object":
            return self.white

        return self.white

    def draw_raw_detections(
        self,
        frame,
        detections,
        roi_pts
    ):
        """
        Draw every raw best4 model detection.

        IMPORTANT:
        ROI only changes visual emphasis. Detections outside ROI are still
        displayed so the operator can see the complete model reading.
        """
        for obj in detections:
            x1 = int(obj["x1"])
            y1 = int(obj["y1"])
            x2 = int(obj["x2"])
            y2 = int(obj["y2"])

            name = str(obj.get("name", "")).strip().lower()
            conf = float(obj.get("confidence", 0.0))

            inside_roi, cx, cy = self.is_detection_inside_roi(
                x1,
                y1,
                x2,
                y2,
                roi_pts
            )

            color = self._raw_detection_color(name, inside_roi)
            thickness = 3 if inside_roi else 1

            cv2.rectangle(
                frame,
                (x1, y1),
                (x2, y2),
                color,
                thickness
            )

            roi_flag = "ROI" if inside_roi else "OUT"
            label = f"{name} {conf:.2f} [{roi_flag}]"

            self.put_text(
                frame,
                label,
                (x1, max(18, y1 - 8)),
                scale=0.50,
                color=color,
                thickness=2 if inside_roi else 1
            )

            cv2.circle(
                frame,
                (cx, cy),
                5 if inside_roi else 3,
                color,
                -1
            )

        return frame

    def get_roi_objects(
        self,
        detections,
        roi_pts
    ):
        """Return only decision detections whose center point is inside ROI."""
        roi_objects = []

        for obj in detections:
            inside_roi, _, _ = self.is_detection_inside_roi(
                int(obj["x1"]),
                int(obj["y1"]),
                int(obj["x2"]),
                int(obj["y2"]),
                roi_pts
            )

            if inside_roi:
                roi_objects.append(obj)

        return roi_objects

    def _scale_detections(self, detections, scale_x, scale_y):
        scaled = []

        for obj in detections:
            item = dict(obj)
            item["x1"] = int(obj["x1"] * scale_x)
            item["y1"] = int(obj["y1"] * scale_y)
            item["x2"] = int(obj["x2"] * scale_x)
            item["y2"] = int(obj["y2"] * scale_y)
            scaled.append(item)

        return scaled

    def render(
        self,
        frame,
        detections,
        fps,
        inference_ms,
        validate_left=False,
        validate_right=False,
        decision_detections=None
    ):
        """
        `detections` is the raw best4 model output and is ALWAYS displayed.

        `decision_detections` is the legacy loaded/empty result used only for
        gate state. Only decision detections whose center point is inside the
        pink ROI can influence the gate.

        For main.py compatibility, when decision_detections is omitted the
        raw detections are adapted here automatically.
        """
        if decision_detections is None:
            decision_detections = adapt_best4_detections(
                detections,
                min_vehicle_conf=MIN_CONF_VEHICLE,
                min_object_conf=MIN_CONF_OBJECT,
                expand_x=LOAD_ASSOCIATION_EXPAND_X,
                expand_top=LOAD_ASSOCIATION_EXPAND_TOP,
                expand_bottom=LOAD_ASSOCIATION_EXPAND_BOTTOM,
                min_object_overlap=LOAD_ASSOCIATION_MIN_OBJECT_OVERLAP,
            )

        canvas = np.zeros(
            (self.height, self.width, 3),
            dtype=np.uint8
        )
        canvas[:] = self.bg_black

        cam_y1 = self.top_height
        cam_y2 = self.height - self.bottom_height
        cam_h = cam_y2 - cam_y1
        cam_w = self.width

        display_frame = cv2.resize(
            frame,
            (cam_w, cam_h),
            interpolation=cv2.INTER_LINEAR
        )

        original_h, original_w = frame.shape[:2]
        scale_x = cam_w / original_w
        scale_y = cam_h / original_h

        scaled_raw = self._scale_detections(
            detections,
            scale_x,
            scale_y
        )

        scaled_decisions = self._scale_detections(
            decision_detections,
            scale_x,
            scale_y
        )

        roi_pts = self.get_roi_polygon(cam_w, cam_h)

        # Display every raw best4 reading, including detections outside ROI.
        display_frame = self.draw_raw_detections(
            display_frame,
            scaled_raw,
            roi_pts
        )

        self.draw_roi_polygon(
            display_frame,
            roi_pts
        )

        # Gate state is determined ONLY by legacy decisions inside ROI.
        roi_objects = self.get_roi_objects(
            scaled_decisions,
            roi_pts
        )

        gate_logic = self.get_gate_logic(
            roi_objects,
            validated=validate_right
        )

        canvas[cam_y1:cam_y2, 0:self.width] = display_frame

        self.draw_header(
            canvas,
            fps,
            inference_ms,
            gate_logic
        )

        self.draw_bottom_gate_status(
            canvas,
            gate_logic
        )

        return canvas


class DualCameraUI(BarrierGateUI):
    """Plant-separated camera panels with ROI checks in native frame coordinates."""

    def get_roi_polygon(self, frame_w, frame_h, side="right", plant="plant1"):
        points = CAMERA_ROIS[plant][side]
        if points is None:
            return None
        return np.array([(int(frame_w * x), int(frame_h * y))
                         for x, y in points], dtype=np.int32)

    def draw_dashed_roi_polygon(self, frame, pts, color, outline_color, thickness):
        if pts is None:
            return

        dash_length = max(6, int(frame.shape[1] * 0.012))
        gap_length = max(4, int(frame.shape[1] * 0.008))
        cycle_length = dash_length + gap_length

        for start, end in zip(pts, np.roll(pts, -1, axis=0)):
            delta = end.astype(np.float32) - start.astype(np.float32)
            edge_length = float(np.linalg.norm(delta))
            if edge_length == 0:
                continue
            direction = delta / edge_length
            for offset in range(0, int(edge_length), cycle_length):
                dash_start = start + direction * offset
                dash_end = start + direction * min(offset + dash_length, edge_length)
                p1 = tuple(np.rint(dash_start).astype(int))
                p2 = tuple(np.rint(dash_end).astype(int))
                cv2.line(frame, p1, p2, outline_color, thickness + 2, cv2.LINE_AA)
                cv2.line(frame, p1, p2, color, thickness, cv2.LINE_AA)

    def fit_text(self, image, text, x, y, width, scale=0.65, color=(235, 235, 235)):
        size = cv2.getTextSize(text, cv2.FONT_HERSHEY_SIMPLEX, scale, 1)[0][0]
        scale *= min(1.0, width / max(1, size))
        self.put_text(image, text, (x, y), scale=scale, color=color, thickness=1)

    def render_dual(self, views, validated=(), fps=0.0):
        canvas = np.full((self.height, self.width, 3), (22, 18, 15), np.uint8)
        margin = max(12, self.width // 100)
        header = max(54, self.height // 14)
        footer = max(28, self.height // 24)
        # self.fit_text(canvas, "SMART BARRIER GATE  /  DUAL CCTV", margin, header // 2,
        #               self.width - 2 * margin, scale=0.9, color=self.yellow)
        self.fit_text(canvas, f"{len(views)} CAMERA   |   DISPLAY {fps:.1f} FPS", margin, header - 10,
                      self.width - 2 * margin, scale=0.45)
        plant_ids = list(dict.fromkeys(view.get("plant", "plant1") for view in views))
        plant_gap = max(8, self.height // 90)
        group_height = max(1, (self.height - header - footer - 2 * margin
                               - plant_gap * (len(plant_ids) - 1)) // max(1, len(plant_ids)))
        panel_w = (self.width - 3 * margin) // 2
        panel_gap = margin
        group_header = max(22, self.height // 32)
        panel_h = max(1, group_height - group_header)

        for plant_index, plant in enumerate(plant_ids):
            group_y = header + plant_index * (group_height + plant_gap)
            self.fit_text(canvas, plant.replace("plant", "PLANT ").upper(),
                          margin, group_y + group_header - 5, self.width - 2 * margin,
                          scale=0.55, color=self.yellow)
            plant_views = [(index, view) for index, view in enumerate(views)
                           if view.get("plant", "plant1") == plant]
            for tile_index, (index, view) in enumerate(plant_views):
                row, column = divmod(tile_index, 2)
                x = margin + column * (panel_w + panel_gap)
                y = group_y + group_header + row * (panel_h + panel_gap)
                panel = canvas[y:y + panel_h, x:x + panel_w]
                panel[:] = (36, 30, 25)
                pad = max(8, panel_w // 55)
                label_h, status_h = 50, 48
                enabled = view.get("enabled", True)
                online = enabled and view.get("online", False) and view.get("frame") is not None
                ready = online and view.get("inference_ready", True)
                camera_role = view.get("role", "MASUK")
                camera_ip = view.get("ip", "-")
                self.fit_text(panel, f"{camera_role}  |  {camera_ip}", pad, 21,
                              panel_w - 2 * pad, scale=0.58)
                state = (
                    "LIVE" if online else
                    "NONAKTIF" if not enabled else
                    "OFFLINE / MENGHUBUNGKAN ULANG"
                )
                count = len(view.get("detections", [])) if ready else "-"
                detail = f"{state}   |   AI {view.get('ai_fps', 0):.1f} FPS   |   DET {count}"
                self.fit_text(panel, detail, pad, 42, panel_w - 2 * pad,
                              scale=0.4,
                              color=self.green if online else self.gray if not enabled else self.red)

                image_h = max(1, panel_h - label_h - status_h)
                image_w = panel_w - pad * 2
                image_area = panel[label_h:label_h + image_h, pad:pad + image_w]
                image_area[:] = (12, 12, 12)
                roi = None
                if online:
                    frame = view["frame"].copy()
                    fh, fw = frame.shape[:2]
                    side = view.get("side", "left" if camera_role == "MASUK" else "right")
                    roi = self.get_roi_polygon(fw, fh, side, plant)
                    self.draw_raw_detections(frame, view.get("detections", []), roi)
                    self.draw_dashed_roi_polygon(
                        frame, roi, **CAMERA_ROI_STYLES[side]
                    )
                    factor = min(image_w / fw, image_h / fh)
                    dw, dh = max(1, int(fw * factor)), max(1, int(fh * factor))
                    dx, dy = (image_w - dw) // 2, (image_h - dh) // 2
                    image_area[dy:dy + dh, dx:dx + dw] = cv2.resize(frame, (dw, dh))
                    if roi is None:
                        self.put_center_text(image_area, "ROI BELUM DISET", 0, 0,
                                             image_w, image_h, scale=0.65,
                                             color=self.yellow, thickness=2)

                if not online and not enabled:
                    self.put_center_text(image_area, "KAMERA BELUM DIAKTIFKAN", 0, 0,
                                         image_w, image_h, scale=min(0.65, image_w / 560),
                                         color=self.gray, thickness=1)
                elif not online:
                    self.put_center_text(image_area, "KAMERA TIDAK TERHUBUNG", 0, 0,
                                         image_w, image_h, scale=min(0.65, image_w / 560),
                                         color=self.gray, thickness=1)

                if not enabled:
                    bar_color, bar_text = self.gray, "NONAKTIF"
                    line1, line2 = "Kamera belum dipasang/diaktifkan", "Set CCTV_PLANT2_ENABLED=1 saat siap"
                elif not online:
                    bar_color, bar_text = self.red, "OFFLINE"
                    line1, line2 = "Menunggu stream CCTV", "Periksa koneksi kamera"
                elif roi is None:
                    bar_color, bar_text = self.gray, "ROI BELUM DISET"
                    line1, line2 = "Deteksi belum dipakai untuk gate", "Atur ROI setelah kamera terpasang"
                elif not ready:
                    bar_color, bar_text = self.gray, "MENUNGGU AI"
                    line1, line2 = "Video aktif", "Menunggu hasil deteksi terbaru"
                else:
                    decisions = view.get("decisions", [])
                    gate = self.get_gate_logic(
                        self.get_roi_objects(decisions, roi),
                        validated[index] if index < len(validated) else False,
                    )
                    bar_color, bar_text = self.get_gate_bar_style(gate["gate_state"])
                    line1, line2 = gate["line1"], gate["line2"]

                sy = panel_h - status_h
                cv2.rectangle(panel, (pad, sy + 2), (panel_w - pad, sy + 21), bar_color, -1)
                self.fit_text(panel, bar_text, pad + 6, sy + 16, panel_w - 2 * pad - 12,
                              scale=0.42, color=self.black)
                self.fit_text(panel, line1, pad, sy + 34, panel_w - 2 * pad, scale=0.43)
                self.fit_text(panel, line2, pad, sy + 46, panel_w - 2 * pad, scale=0.38)

        self.fit_text(
            canvas,
            "1/2: VALIDATE PLANT 1   3/4: VALIDATE PLANT 2   R: RESET   F: FULLSCREEN   Q / ESC: KELUAR",
            margin, self.height - 10, self.width - 2 * margin, scale=0.42,
        )
        return canvas
