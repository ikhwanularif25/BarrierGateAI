"""Dual CCTV view shared by main.py and functional_test.py."""
import threading
import time

import cv2

from config import (
    CAMERAS, PLANTS, CAMERA_STALE_SECONDS, MODEL_PATH, CONFIDENCE, IMAGE_SIZE,
    WINDOW_NAME, FULLSCREEN, DISPLAY_LOCAL_UI, MIN_CONF_VEHICLE, MIN_CONF_OBJECT,
    WEB_UI_ENABLED, WEB_UI_HOST, WEB_UI_PORT, WEB_UI_USERNAME, WEB_UI_PASSWORD,
    WEB_UI_FPS, WEB_UI_JPEG_QUALITY, WEB_UI_WIDTH,
    NODE_RED_PLANT2_ENABLED, NODE_RED_PLANT2_URL, NODE_RED_TIMEOUT,
    LOAD_ASSOCIATION_EXPAND_X, LOAD_ASSOCIATION_EXPAND_TOP,
    LOAD_ASSOCIATION_EXPAND_BOTTOM, LOAD_ASSOCIATION_MIN_OBJECT_OVERLAP,
    DISPLAY_TARGET_FPS, DETECTION_MAX_AGE_SECONDS,
    RTSP_CAPTURE_BACKEND, RTSP_GSTREAMER_CODEC, RTSP_GSTREAMER_LATENCY_MS,
)
from best4_adapter import adapt_best4_detections
from camera import open_rtsp_capture
from ui import DualCameraUI


class StreamReader:
    """Each stream opens/reconnects independently; capture owned by its worker."""
    def __init__(self, settings):
        self.settings = settings
        self.lock = threading.Lock()
        self.stop = threading.Event()
        self.latest = None
        self.connected = False
        self.sequence = 0
        self.thread = threading.Thread(target=self._run, daemon=True)

    def start(self):
        if not self.settings.get("enabled", True):
            return
        self.thread.start()

    def _run(self):
        while not self.stop.is_set():
            cap = None
            try:
                cap = open_rtsp_capture(
                    self.settings['url'],
                    backend=RTSP_CAPTURE_BACKEND,
                    codec=RTSP_GSTREAMER_CODEC,
                    latency_ms=RTSP_GSTREAMER_LATENCY_MS,
                )
                if not cap.isOpened() and RTSP_CAPTURE_BACKEND == "gstreamer":
                    print(
                        f"CCTV {self.settings['plant']} {self.settings['role']}: "
                        "GStreamer gagal dibuka; "
                        "periksa OpenCV GStreamer dan plugin NVIDIA Jetson."
                    )
                if RTSP_CAPTURE_BACKEND == "ffmpeg":
                    cap.set(cv2.CAP_PROP_BUFFERSIZE, 1)
                while not self.stop.is_set() and cap.isOpened():
                    ok, frame = cap.read()
                    if not ok:
                        break
                    with self.lock:
                        self.sequence += 1
                        self.latest = (frame, time.perf_counter(), self.sequence)
                        self.connected = True
            except cv2.error:
                print(
                    f"CCTV {self.settings['plant']} {self.settings['role']}: "
                    "koneksi gagal, mencoba ulang"
                )
            finally:
                with self.lock:
                    self.connected = False
                if cap is not None:
                    cap.release()
            self.stop.wait(1.0)

    def read(self):
        with self.lock:
            if not self.connected or self.latest is None:
                return None
            frame, timestamp, sequence = self.latest
            if time.perf_counter() - timestamp > CAMERA_STALE_SECONDS:
                return None
            # Captured arrays are replaced, not mutated; the renderer copies before drawing.
            return frame, timestamp, sequence

    def close(self):
        self.stop.set()
        if self.thread.ident is not None:
            self.thread.join(timeout=3)


def convert_result(result, detector):
    detections = []
    for box in result.boxes:
        class_id = int(box.cls[0])
        x1, y1, x2, y2 = box.xyxy[0].cpu().numpy().astype(int)
        detections.append(dict(class_id=class_id, name=str(detector.model.names[class_id]),
                               confidence=float(box.conf[0]), x1=int(x1), y1=int(y1),
                               x2=int(x2), y2=int(y2)))
    return detections


def decision_detections(raw):
    return adapt_best4_detections(
        raw, min_vehicle_conf=MIN_CONF_VEHICLE, min_object_conf=MIN_CONF_OBJECT,
        expand_x=LOAD_ASSOCIATION_EXPAND_X, expand_top=LOAD_ASSOCIATION_EXPAND_TOP,
        expand_bottom=LOAD_ASSOCIATION_EXPAND_BOTTOM,
        min_object_overlap=LOAD_ASSOCIATION_MIN_OBJECT_OVERLAP,
    )


class InferenceWorker:
    """One model, one worker; fair turns for both cameras, latest frames only."""
    def __init__(self, detector, readers, functional_test=False):
        self.detector = detector
        self.readers = readers
        self.functional_test = functional_test
        self.stop = threading.Event()
        self.lock = threading.Lock()
        self.results = [None] * len(readers)
        self.thread = threading.Thread(target=self._run, name="DualCameraAI", daemon=True)

    def start(self):
        self.thread.start()

    def snapshot(self):
        # Published frames/detections are immutable; renderer copies before drawing.
        with self.lock:
            return list(self.results)

    def _run(self):
        last_ids = [None] * len(self.readers)
        previous = [None] * len(self.readers)
        rates = [0.0] * len(self.readers)
        last_errors = [0.0] * len(self.readers)
        for_filter = None
        if self.functional_test:
            from functional_test import filter_detection_confidence
            for_filter = filter_detection_confidence
        while not self.stop.is_set():
            processed = False
            for index, reader in enumerate(self.readers):
                if self.stop.is_set():
                    break
                sample = reader.read()
                if sample is None:
                    with self.lock:
                        self.results[index] = None
                    last_ids[index] = None
                    previous[index] = None
                    rates[index] = 0.0
                    continue
                frame, timestamp, sequence = sample
                if sequence == last_ids[index]:
                    continue
                last_ids[index] = sequence
                processed = True
                try:
                    result = self.detector.detect(frame)
                    raw = convert_result(result, self.detector)
                    decisions = decision_detections(raw)
                    if for_filter:
                        decisions = for_filter(decisions)
                    now = time.perf_counter()
                    if previous[index] is not None:
                        rate = 1.0 / max(0.001, now - previous[index])
                        rates[index] = rate if not rates[index] else .8 * rates[index] + .2 * rate
                    previous[index] = now
                    item = dict(frame=frame, timestamp=timestamp, sequence=sequence,
                                detections=raw, decisions=decisions, ai_fps=rates[index])
                    with self.lock:
                        self.results[index] = item
                except Exception as exc:
                    # Failed inference is unknown, never an empty/clear ROI.
                    with self.lock:
                        self.results[index] = None
                    now = time.perf_counter()
                    if now - last_errors[index] >= 1:
                        camera = CAMERAS[index]
                        print(
                            f"CCTV {camera['plant']} {camera['role']}: "
                            f"inferensi gagal ({type(exc).__name__})"
                        )
                        last_errors[index] = now
            if not processed:
                self.stop.wait(.005)

    def close(self):
        self.stop.set()
        if self.thread.ident is not None:
            self.thread.join(timeout=3)


def build_views(readers, results, now):
    """Display current video and bound overlays to a recent successful AI result."""
    views = []
    for index, reader in enumerate(readers):
        camera = CAMERAS[index]
        view = dict(ip=camera['ip'], plant=camera['plant'], role=camera['role'],
                    side=camera['side'], enabled=camera.get('enabled', True),
                    online=False, frame=None, detections=[],
                    decisions=[], inference_ready=False, ai_fps=0.0)
        sample = reader.read()
        if sample is not None:
            frame, timestamp, sequence = sample
            view.update(online=True, frame=frame, timestamp=timestamp, sequence=sequence)
            result = results[index]
            if (result is not None
                    and 0 <= now - result['timestamp'] <= DETECTION_MAX_AGE_SECONDS
                    and result['frame'].shape == frame.shape):
                view.update(detections=result['detections'], decisions=result['decisions'],
                            inference_ready=True, ai_fps=result['ai_fps'])
        views.append(view)
    return views


class PlantGateEvents:
    """Share the Node-RED sender and event logger for one plant."""
    def __init__(self, detector, ui, plant="plant1", log_snapshots=False):
        import functional_test as ft
        self.ft, self.ui = ft, ui
        self.plant = plant
        camera_suffix = "_P2" if plant == "plant2" else ""
        self.camera_name = f"CAM{ft.CAMERA_NUMBER:03d}{camera_suffix}"
        names = detector.model.names
        if isinstance(names, dict):
            names = names.values()
        self.presence_supported = bool({ft.normalize_class_name(n) for n in names} & ft.PRESENCE_CLASSES)
        self.sender = None
        self.logger = (
            ft.FunctionalTestLogger(
                snapshot_dir=ft.FUNCTION_TEST_SNAPSHOT_DIR,
                cooldown_seconds=ft.FUNCTION_TEST_COOLDOWN,
                camera_name=self.camera_name,
            )
            if log_snapshots else None
        )
        sender_enabled = ft.NODE_RED_ENABLED if plant == "plant1" else NODE_RED_PLANT2_ENABLED
        sender_url = ft.NODE_RED_URL if plant == "plant1" else NODE_RED_PLANT2_URL
        if sender_enabled:
            self.sender = ft.NodeRedSender(url=sender_url, timeout=NODE_RED_TIMEOUT)
            print(f"[NODE-RED] {plant.upper()} aktif -> {sender_url}")
        else:
            print(f"[NODE-RED] {plant.upper()} nonaktif")
        self.last_sent = None

    def process(self, view, display):
        ft = self.ft
        if time.perf_counter() - view['timestamp'] > ft.MAX_PRESENCE_FRAME_AGE_SECONDS:
            return
        frame, raw = view['frame'], view['detections']
        if self.sender and self.presence_supported:
            self.sender.send_presence(camera=self.camera_name,
                                      has_vehicle=ft.get_vehicle_presence(self.ui, frame, raw))
        qualified = ft.get_ui2_qualified_detections(self.ui, frame, view['decisions'])
        now = time.monotonic()
        if self.sender and (self.last_sent is None or now - self.last_sent >= ft.NODE_RED_DETECTION_INTERVAL):
            sent = False
            for obj in qualified:
                payload = ft.build_node_red_payload(obj)
                if payload is not None and self.sender.send(payload):
                    sent = True
            if sent:
                self.last_sent = now
        if self.logger:
            self.logger.process(snapshot_frame=display, qualified_detections=qualified,
                                source="FUNCTIONAL_TEST_UI2", zone="OUT")

    def close(self):
        if self.sender:
            self.sender.close()


class SharedGateEvents(PlantGateEvents):
    """Combine the two cameras of one plant without mixing other plants."""
    def __init__(self, detector, ui, plant, log_snapshots=False):
        super().__init__(detector, ui, plant, log_snapshots=log_snapshots)
        self.camera_indices = [i for i, camera in enumerate(CAMERAS)
                               if camera["plant"] == plant]
        self.roi_configured = all(
            self.ui.get_roi_polygon(1, 1, CAMERAS[index]["side"], plant) is not None
            for index in self.camera_indices
        )
        self.last_logged_sequences = [None] * len(CAMERAS)
        self.last_reason = None
        self.last_reason_at = 0.0
        if not self.roi_configured:
            print(f"[{plant.upper()}] event dikunci sampai ROI kamera dikonfigurasi")

    def process(self, results, display):
        if not self.roi_configured:
            return

        ft = self.ft
        now = time.perf_counter()
        sources = []
        for index in self.camera_indices:
            result = results[index]
            if result is None or not 0 <= now - result['timestamp'] <= DETECTION_MAX_AGE_SECONDS:
                sources.append(None)
                continue
            frame = result['frame']
            camera = CAMERAS[index]
            roi = self.ui.get_roi_polygon(
                frame.shape[1], frame.shape[0], camera['side'], self.plant
            )
            raw = result['detections']
            vehicles = [obj for obj in raw
                        if ft.normalize_class_name(obj.get('name', '')) in ft.PRESENCE_CLASSES]
            present = bool(self.ui.get_roi_objects(vehicles, roi))
            # Check loaded evidence before the higher message thresholds too.
            # A weak loaded reading must not let an EMPTY on the other side bypass it.
            derived = self.ui.get_roi_objects(decision_detections(raw), roi)
            qualified = self.ui.get_roi_objects(ft.filter_detection_confidence(result['decisions']), roi)
            sources.append(dict(index=index, result=result, present=present,
                                loaded=any(o['name'].endswith('_loaded') for o in derived),
                                qualified=qualified))

        all_fresh = all(s is not None for s in sources)
        present = any(s and s['present'] for s in sources)
        loaded = any(s and s['loaded'] for s in sources)
        if self.sender and self.presence_supported:
            if present:
                self.sender.send_presence(camera=self.camera_name, has_vehicle=True)
            elif all_fresh:
                self.sender.send_presence(camera=self.camera_name, has_vehicle=False)
            # Unknown/stale camera is never reported as a clear gate area.

        candidates = [(s, obj) for s in sources if s for obj in s['qualified']]
        if loaded:
            candidates = [(s, obj) for s, obj in candidates if obj['name'].endswith('_loaded')]
        elif not all_fresh:
            candidates = [(s, obj) for s, obj in candidates if not obj['name'].endswith('_empty')]

        selected = max(candidates, key=lambda item: item[1]['confidence'], default=None)
        due = self.last_sent is None or time.monotonic() - self.last_sent >= ft.NODE_RED_DETECTION_INTERVAL
        if selected and due and self.sender:
            source, obj = selected
            payload = ft.build_node_red_payload(obj)
            if payload is not None:
                index = source['index']
                role = CAMERAS[index]['role']
                if self.plant == "plant1":
                    camera_name = f"{self.camera_name}_IN" if role == "MASUK" else self.camera_name
                else:
                    camera_name = f"{self.camera_name}_{role}"
                payload.update(camera=camera_name,
                               plant=self.plant,
                               zone='IN' if role == 'MASUK' else 'OUT',
                               camera_side=CAMERAS[index]['side'],
                               camera_role=role, camera_ip=CAMERAS[index]['ip'])
                if self.sender.send(payload):
                    self.last_sent = time.monotonic()

        # Log detections with the same ROI/source that was used to qualify them.
        for source in sources:
            if source is None:
                continue
            index, result = source['index'], source['result']
            if result['sequence'] != self.last_logged_sequences[index]:
                role = CAMERAS[index]['role']
                if self.logger:
                    self.logger.process(snapshot_frame=display, qualified_detections=source['qualified'],
                                        source=f'FUNCTIONAL_TEST_UI2_{self.plant.upper()}',
                                        zone='IN' if role == 'MASUK' else 'OUT')
                self.last_logged_sequences[index] = result['sequence']

        if self.sender is None:
            reason = 'NODE-RED NONAKTIF'
        elif not self.presence_supported:
            reason = 'MODEL TIDAK MENDUKUNG KELAS KENDARAAN'
        elif loaded:
            reason = 'LOADED DI ROI | validasi Odoo diperlukan'
        elif not all_fresh:
            reason = f'MENUNGGU KAMERA {self.plant.upper()} | EMPTY/CLEAR ditahan'
        elif selected:
            reason = (f"EMPTY {self.plant.upper()} "
                      f"{CAMERAS[selected[0]['index']]['role']} | memenuhi syarat Node-RED")
        elif present:
            reason = f'KENDARAAN DI ROI {self.plant.upper()} | keputusan belum lolos confidence'
        else:
            reason = f'ROI {self.plant.upper()} KOSONG'
        if reason != self.last_reason or now - self.last_reason_at >= 5:
            print('[SHARED GATE]', reason)
            self.last_reason, self.last_reason_at = reason, now


def run_dual_camera(functional_test=False):
    from detector import Detector
    from main import get_screen_resolution
    width, height = get_screen_resolution()
    ui = DualCameraUI(width=width, height=height)
    detector = Detector(model_path=MODEL_PATH, confidence=CONFIDENCE, image_size=IMAGE_SIZE)
    readers = [StreamReader(settings) for settings in CAMERAS]
    views = [
        dict(ip=c['ip'], plant=c['plant'], role=c['role'], side=c['side'],
             enabled=c.get('enabled', True), online=False, frame=None,
             detections=[], decisions=[])
        for c in CAMERAS
    ]
    worker = InferenceWorker(detector, readers, functional_test)
    validated = [False] * len(CAMERAS)
    events = []
    browser_server = None
    fps, fps_frames, fps_since = 0.0, 0, time.perf_counter()
    try:
        if WEB_UI_ENABLED:
            from browser_stream import BrowserStreamServer
            browser_server = BrowserStreamServer(
                WEB_UI_HOST,
                WEB_UI_PORT,
                WEB_UI_USERNAME,
                WEB_UI_PASSWORD,
                fps=WEB_UI_FPS,
                quality=WEB_UI_JPEG_QUALITY,
                max_width=WEB_UI_WIDTH,
            )
            browser_server.start()
            print(
                f"Browser UI aktif di port {WEB_UI_PORT}; "
                f"akses http://IP_JETSON:{WEB_UI_PORT}/ dari jaringan LAN."
            )
        events = [
            SharedGateEvents(
                detector, ui, plant, log_snapshots=functional_test
            )
            for plant in PLANTS
        ]
        if DISPLAY_LOCAL_UI:
            cv2.namedWindow(WINDOW_NAME, cv2.WINDOW_NORMAL)
            cv2.imshow(WINDOW_NAME, ui.render_dual(views))
            cv2.waitKey(1)
            if FULLSCREEN:
                cv2.setWindowProperty(WINDOW_NAME, cv2.WND_PROP_FULLSCREEN, cv2.WINDOW_FULLSCREEN)
            else:
                cv2.resizeWindow(WINDOW_NAME, width, height)
        for reader in readers:
            reader.start()
        worker.start()
        while True:
            loop_start = time.perf_counter()
            results = worker.snapshot()
            now = time.perf_counter()
            views = build_views(readers, results, now)
            for index, view in enumerate(views):
                if (not view['online'] or not view['inference_ready']
                        or ui.get_roi_polygon(1, 1, view['side'], view['plant']) is None):
                    validated[index] = False
            fps_frames += 1
            if now - fps_since >= 1.0:
                fps = fps_frames / (now - fps_since)
                fps_frames, fps_since = 0, now
            display = ui.render_dual(views, validated, fps)
            # Use each exact inferred frame and each side's own ROI.
            # Do not pass cached AI results for disconnected/stale streams.
            event_results = [result if view['online'] and view['inference_ready'] else None
                             for result, view in zip(results, views)]
            for plant_events in events:
                plant_events.process(event_results, display)
            if browser_server is not None:
                browser_server.publish(display)
            if DISPLAY_LOCAL_UI:
                cv2.imshow(WINDOW_NAME, display)
                remaining_ms = int(
                    (1.0 / DISPLAY_TARGET_FPS - (time.perf_counter() - loop_start)) * 1000
                )
                key = cv2.waitKey(max(1, remaining_ms)) & 0xFF
                if (key in (ord('q'), 27)
                        or cv2.getWindowProperty(WINDOW_NAME, cv2.WND_PROP_VISIBLE) < 1):
                    break
                if ord('1') <= key <= ord('4'):
                    index = key - ord('1')
                    if (views[index]['online'] and views[index]['inference_ready']
                            and ui.get_roi_polygon(1, 1, views[index]['side'],
                                                   views[index]['plant']) is not None):
                        validated[index] = not validated[index]
                elif key == ord('r'):
                    validated[:] = [False] * len(validated)
                elif key == ord('f'):
                    cv2.setWindowProperty(
                        WINDOW_NAME, cv2.WND_PROP_FULLSCREEN, cv2.WINDOW_FULLSCREEN
                    )
    except KeyboardInterrupt:
        pass
    finally:
        worker.close()
        for reader in readers:
            if reader.thread.ident is not None:
                reader.close()
        for plant_events in events:
            plant_events.close()
        if browser_server is not None:
            browser_server.close()
        if DISPLAY_LOCAL_UI:
            cv2.destroyAllWindows()
