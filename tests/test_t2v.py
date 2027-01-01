import httpx
import pytest
from fastapi.testclient import TestClient

from t2v import cluster, jobs, registry, settings
from t2v.client import VideoClient
from t2v.web import app as web

HF_ID = "Wan-AI/Wan2.2-TI2V-5B-Diffusers"


def fake_server(final_status="completed"):
    def handle(request):
        path = request.url.path
        if path == "/v1/models":
            return httpx.Response(200, json={"data": [{"id": HF_ID}]})
        if path == "/v1/videos":
            assert request.headers["content-type"].startswith("multipart/form-data")
            return httpx.Response(200, json={"id": "video-1", "status": "queued"})
        if path == "/v1/videos/video-1":
            return httpx.Response(200, json={"id": "video-1", "status": final_status})
        if path == "/v1/videos/video-1/content":
            return httpx.Response(200, content=b"mp4-bytes")
        return httpx.Response(404)

    return VideoClient(transport=httpx.MockTransport(handle))


@pytest.fixture(autouse=True)
def outputs(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "OUTPUT_DIR", tmp_path)
    return tmp_path


def test_frame_count_is_4k_plus_1():
    assert registry.frames_for(5, 24) == 121
    assert registry.frames_for(5, 16) == 81
    assert all(registry.frames_for(s, 24) % 4 == 1 for s in range(1, 11))


def test_every_model_builds_a_task_and_a_request():
    for model in registry.load()["models"].values():
        assert model["default_gpu"] in model["gpus"]
        for gpu in model["gpus"]:
            task = cluster.build_task(model, gpu, 60)
            assert "--host 127.0.0.1" in task["run"]
            assert "ports" not in task["resources"]
            assert task["resources"]["autostop"] == {"idle_minutes": 60, "down": True, "wait_for": "none"}
        for preset in model["presets"]:
            assert registry.request_fields(model, "a fox", preset)["prompt"] == "a fox"


def test_ltx_rules():
    _, model = registry.get_model("ltx25")
    assert registry.request_fields(model, "a fox", seconds=5)["num_frames"] == "121"
    assert all((int(registry.request_fields(model, "a fox", seconds=s)["num_frames"]) - 1) % 8 == 0
               for s in range(1, 11))
    with pytest.raises(ValueError):
        registry.request_fields(model, "a fox", negative_prompt="blurry")


@pytest.mark.parametrize("kwargs", [{"prompt": " "}, {"preset": "nope"}, {"seconds": 60}])
def test_bad_requests_are_rejected(kwargs):
    _, model = registry.get_model()
    with pytest.raises(ValueError):
        registry.request_fields(model, **{"prompt": "a fox", **kwargs})


def test_instance_check():
    good = cluster.check_instance("NVIDIA GeForce RTX 5090", "595.91", 0.6, "RTX5090", 1.0)
    assert good == []
    bad = cluster.check_instance("NVIDIA GeForce RTX 3060", "550.1", 2.0, "RTX5090", 1.0)
    assert len(bad) == 3


def test_generate_saves_video_and_record(outputs):
    client = fake_server()
    job = jobs.wait(client, jobs.submit(client, "a fox"), poll_seconds=0)
    assert job["status"] == "completed"
    assert (outputs / f"{job['id']}.mp4").read_bytes() == b"mp4-bytes"
    assert jobs.load(job["id"])["request"]["prompt"] == "a fox"


def test_failed_generation_is_recorded():
    client = fake_server("failed")
    job = jobs.wait(client, jobs.submit(client, "a fox"), poll_seconds=0)
    assert job["status"] == "failed" and job["error"]


def test_web_api(monkeypatch):
    monkeypatch.setattr(web, "client", fake_server())
    monkeypatch.setattr(jobs, "POLL_SECONDS", 0)
    with TestClient(web.app, base_url="http://localhost") as api:
        assert api.get("/").status_code == 200
        assert api.get("/api/status").json() == {"ready": True, "model": HF_ID}
        assert api.post("/api/jobs", json={"prompt": ""}).status_code == 400
        assert api.post("/api/jobs", json={"prompt": "a fox"}).status_code == 200
        assert len(api.get("/api/jobs").json()) == 1
        assert api.get("/api/videos/not..valid").status_code == 400
        assert api.get("/api/status", headers={"host": "evil.example"}).status_code == 400
