# Jetson Orin Nano Super

Jetson video decoding and TensorRT inference are enabled by `run_jetson.sh`
when the local `models/best4.engine` is present. The engine is generated from
`models/best4.onnx`, so the matching `.pt` checkpoint is not required.

## Run on this JetPack 7.2.2 device

The Jetson already has the NVIDIA H.265 GStreamer plugins and a system OpenCV
build with GStreamer support. The project's virtual environment has a separate
OpenCV wheel without GStreamer, so launch the app with:

```bash
./run_jetson.sh
```

The launcher prioritizes JetPack's TensorRT 11.4 libraries and OpenCV/NumPy,
keeps the project's other virtual-environment packages, and defaults RTSP
capture to the Jetson H.265 hardware decoder. If `models/best4.engine` exists,
it is selected unless `BARRIER_GATE_MODEL_PATH` is explicitly set in `.env` or
the environment. Override
`RTSP_GSTREAMER_CODEC=h264` if the cameras use H.264.
The current ONNX Runtime installation exposes only CPU and Azure providers, so
ONNX inference still uses CPU; the TensorRT engine uses the GPU.

## Install platform-compatible dependencies

Use the PyTorch, torchvision, TensorRT, and OpenCV packages compatible with the
JetPack release installed on the device. OpenCV must include GStreamer support
to use the hardware-decoded RTSP pipeline below. Avoid replacing a JetPack
OpenCV/TensorRT installation with generic desktop wheels.

## TensorRT inference

`models/best4.engine` was built on this device from `models/best4.onnx` with
TensorRT 11.4.1 and a fixed 1x3x416x416 input profile. It is an FP32/TF32
engine, not FP16. Engine files are specific to their TensorRT/runtime
environment; rebuild it on the target device if it is missing or incompatible.
Do not substitute a different checkpoint such as `models/best.pt` unless its
classes and weights are verified to match `models/best4.onnx`.

If you obtain the exact training checkpoint used to produce `models/best4.onnx`,
export it on this Jetson:

```bash
yolo export model=/path/to/the-matching-best4.pt format=engine imgsz=416 half=True device=0
cp /path/to/the-matching-best4.engine models/best4.engine
```

The engine must match the checkpoint, input size, class names, and
JetPack/TensorRT environment.

To select a model explicitly, set this value in the local, git-ignored `.env`
file. This also overrides automatic engine selection:

```env
BARRIER_GATE_MODEL_PATH=models/best4.engine
```

`BARRIER_GATE_MODEL_PATH` accepts an absolute path or a path relative to the
project directory. GStreamer mode uses `nvv4l2decoder` and returns BGR frames to
Python; it accelerates video decoding but does not provide zero-copy inference.

If `BARRIER_GATE_MODEL_PATH` is omitted, `./run_jetson.sh` selects
`models/best4.engine` when available (set `JETSON_USE_TENSORRT=0` to disable
automatic selection); otherwise the application uses `models/best4.onnx`. The
regular `python main.py` path still uses FFmpeg unless `RTSP_CAPTURE_BACKEND`
is configured; `./run_jetson.sh` selects GStreamer.

## Validate on device

Run the normal entry point and confirm the startup output lists the expected
model classes. Check that both CCTV panels remain live and that AI FPS is
updated for each camera. Compare FPS and thermal behavior with the same camera
stream and image size before/after enabling TensorRT; performance depends on
the JetPack version, model, stream resolution, and power mode.
