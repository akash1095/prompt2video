"""Paths and environment settings."""

import os
from pathlib import Path

ROOT = Path(os.environ.get("T2V_ROOT") or Path(__file__).resolve().parents[2])
MODELS_FILE = ROOT / "config" / "models.yaml"
OUTPUT_DIR = ROOT / "outputs"

CLUSTER = "t2v"
PORT = 8091
SERVER_URL = f"http://127.0.0.1:{PORT}"
SERVER_IMAGE = "docker:vllm/vllm-omni:v0.36.0"
MIN_DRIVER = 580  # the server image is built for CUDA 13


def max_price() -> float:
    return float(os.environ.get("T2V_MAX_PRICE") or 1.5)


def max_minutes() -> int:
    return int(os.environ.get("T2V_MAX_MINUTES") or 120)
