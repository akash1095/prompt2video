"""Submit prompts and save finished videos to outputs/.

Each job has a JSON record next to its video: prompt, settings and status.
"""

import json
import re
import threading
import time
import uuid
from datetime import datetime
from pathlib import Path

import httpx

from t2v import registry, settings
from t2v.client import VideoClient

POLL_SECONDS = 5
MAX_ERRORS = 24  # about two minutes of lost connection
ACTIVE = ("queued", "in_progress")

_lock = threading.Lock()


def _path(job_id: str, suffix: str) -> Path:
    if not re.fullmatch(r"[0-9a-f-]+", job_id):
        raise ValueError("Invalid job id")
    return settings.OUTPUT_DIR / f"{job_id}{suffix}"


def save(job: dict) -> None:
    with _lock:
        settings.OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
        _path(job["id"], ".json").write_text(json.dumps(job, indent=2), encoding="utf-8")


def load(job_id: str) -> dict:
    with _lock:
        return json.loads(_path(job_id, ".json").read_text(encoding="utf-8"))


def all_jobs() -> list[dict]:
    with _lock:
        records = [json.loads(p.read_text(encoding="utf-8")) for p in settings.OUTPUT_DIR.glob("*.json")]
    return sorted(records, key=lambda job: job["id"], reverse=True)


def video_path(job_id: str) -> Path:
    return _path(job_id, ".mp4")


def submit(client: VideoClient, prompt: str, preset: str = "draft", seconds: float = 3,
           seed: int | None = None, negative_prompt: str = "") -> dict:
    hf_id = client.served_model()
    if hf_id is None:
        raise RuntimeError("Model server is not reachable. Run 't2v up', then wait until 't2v status' says ready.")
    name, model = registry.find_by_hf_id(hf_id)
    fields = registry.request_fields(model, prompt, preset, seconds, seed, negative_prompt)
    job = {
        "id": f"{datetime.now():%Y%m%d-%H%M%S}-{uuid.uuid4().hex[:6]}",
        "server_id": client.submit(fields),
        "model": name,
        "preset": preset,
        "request": fields,
        "status": "queued",
        "error": None,
    }
    save(job)
    return job


def wait(client: VideoClient, job: dict, poll_seconds: float = POLL_SECONDS) -> dict:
    """Poll until the job finishes, then download the video."""
    errors = 0
    while job["status"] in ACTIVE:
        try:
            remote = client.status(job["server_id"])
            if remote["status"] == "completed":
                client.download(job["server_id"], video_path(job["id"]))
                job["status"] = "completed"
            elif remote["status"] == "failed":
                job.update(status="failed", error=str(remote.get("error") or "Generation failed on the server"))
            else:
                job["status"] = remote["status"]
            errors = 0
        except (httpx.HTTPError, KeyError, OSError) as exc:
            errors += 1
            if errors >= MAX_ERRORS:
                job.update(status="failed", error=f"Lost the server: {exc}")
        save(job)
        if job["status"] in ACTIVE:
            time.sleep(poll_seconds)
    return job
