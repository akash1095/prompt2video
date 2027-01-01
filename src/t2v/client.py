"""Client for the vLLM-Omni Videos API."""

from pathlib import Path

import httpx

from t2v import settings


class VideoClient:
    def __init__(self, base_url: str = settings.SERVER_URL, transport: httpx.BaseTransport | None = None):
        # trust_env=False: never route the local tunnel through a proxy.
        self.http = httpx.Client(base_url=base_url, transport=transport, timeout=60, trust_env=False)

    def served_model(self) -> str | None:
        """Hugging Face id of the running model, or None if the server is unreachable."""
        try:
            response = self.http.get("/v1/models", timeout=5)
            response.raise_for_status()
            return response.json()["data"][0]["id"]
        except (httpx.HTTPError, KeyError, IndexError, ValueError):
            return None

    def submit(self, fields: dict[str, str]) -> str:
        # (None, value) sends multipart/form-data fields without a file.
        response = self.http.post("/v1/videos", files={k: (None, v) for k, v in fields.items()})
        response.raise_for_status()
        return response.json()["id"]

    def status(self, video_id: str) -> dict:
        response = self.http.get(f"/v1/videos/{video_id}")
        response.raise_for_status()
        return response.json()

    def download(self, video_id: str, destination: Path) -> None:
        destination.parent.mkdir(parents=True, exist_ok=True)
        partial = destination.with_suffix(".part")
        with self.http.stream("GET", f"/v1/videos/{video_id}/content", timeout=600) as response:
            response.raise_for_status()
            with open(partial, "wb") as f:
                for chunk in response.iter_bytes():
                    f.write(chunk)
        partial.replace(destination)
