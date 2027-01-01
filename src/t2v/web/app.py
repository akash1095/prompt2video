"""Local web UI: prompt box and video gallery."""

import threading
from contextlib import asynccontextmanager
from pathlib import Path

import httpx
from fastapi import FastAPI, HTTPException
from fastapi.middleware.trustedhost import TrustedHostMiddleware
from fastapi.responses import FileResponse
from pydantic import BaseModel

from t2v import cluster, jobs, registry
from t2v.client import VideoClient

client = VideoClient()


def _follow(job: dict) -> None:
    threading.Thread(target=jobs.wait, args=(client, job), daemon=True).start()


@asynccontextmanager
async def lifespan(_: FastAPI):
    for job in jobs.all_jobs():  # resume jobs interrupted by a restart
        if job["status"] in jobs.ACTIVE:
            _follow(job)
    yield
    cluster.close_tunnel()


app = FastAPI(title="prompt2video", lifespan=lifespan)
# Rejects requests addressed to other host names (DNS rebinding).
app.add_middleware(TrustedHostMiddleware, allowed_hosts=["localhost", "127.0.0.1"])


class GenerateRequest(BaseModel):
    prompt: str
    preset: str = "draft"
    seconds: float = 3
    seed: int | None = None
    negative_prompt: str = ""


@app.get("/")
def index() -> FileResponse:
    return FileResponse(Path(__file__).with_name("index.html"))


@app.get("/api/status")
def status() -> dict:
    hf_id = cluster.ensure_server(client)
    return {"ready": hf_id is not None, "model": hf_id}


@app.get("/api/jobs")
def list_jobs() -> list[dict]:
    return jobs.all_jobs()


@app.post("/api/jobs")
def create_job(request: GenerateRequest) -> dict:
    try:
        job = jobs.submit(client, **request.model_dump())
    except (ValueError, registry.yaml.YAMLError) as exc:
        raise HTTPException(400, str(exc)) from exc
    except (RuntimeError, httpx.HTTPError) as exc:
        raise HTTPException(503, str(exc)) from exc
    _follow(dict(job))
    return job


@app.get("/api/videos/{job_id}")
def video(job_id: str) -> FileResponse:
    try:
        path = jobs.video_path(job_id)
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc
    if not path.is_file():
        raise HTTPException(404, "No video yet")
    return FileResponse(path, media_type="video/mp4")
