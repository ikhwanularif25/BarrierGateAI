#!/bin/sh
set -eu

cd "$(dirname "$0")"

trt_libdir="/usr/lib/aarch64-linux-gnu"
export PYTHONPATH="/usr/lib/python3/dist-packages:/usr/lib/python3.12/dist-packages${PYTHONPATH:+:$PYTHONPATH}"
export LD_LIBRARY_PATH="${trt_libdir}${LD_LIBRARY_PATH:+:$LD_LIBRARY_PATH}"
if [ -f "${trt_libdir}/libnvinfer.so.11" ] && [ -f "${trt_libdir}/libnvinfer_plugin.so.11" ]; then
    export LD_PRELOAD="${trt_libdir}/libnvinfer.so.11:${trt_libdir}/libnvinfer_plugin.so.11${LD_PRELOAD:+:$LD_PRELOAD}"
fi
export RTSP_CAPTURE_BACKEND="${RTSP_CAPTURE_BACKEND:-gstreamer}"
export RTSP_GSTREAMER_CODEC="${RTSP_GSTREAMER_CODEC:-h265}"
export RTSP_GSTREAMER_LATENCY_MS="${RTSP_GSTREAMER_LATENCY_MS:-100}"
export JETSON_USE_TENSORRT="${JETSON_USE_TENSORRT:-1}"

exec .venv/bin/python main.py
