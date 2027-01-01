"""Model registry loaded from config/models.yaml."""

from pathlib import Path

import yaml

from t2v import settings

MAX_SECONDS = 10


def load(path: Path | None = None) -> dict:
    with open(path or settings.MODELS_FILE, encoding="utf-8") as f:
        return yaml.safe_load(f)


def get_model(name: str | None = None, path: Path | None = None) -> tuple[str, dict]:
    config = load(path)
    name = name or config["default_model"]
    if name not in config["models"]:
        raise ValueError(f"Unknown model '{name}'. Available: {', '.join(config['models'])}")
    return name, config["models"][name]


def find_by_hf_id(hf_id: str, path: Path | None = None) -> tuple[str, dict]:
    for name, model in load(path)["models"].items():
        if model["hf_id"] == hf_id:
            return name, model
    raise ValueError(f"The server is running '{hf_id}', which is not in models.yaml")


def frames_for(seconds: float, fps: int) -> int:
    """Wan-style video VAEs need a frame count of the form 4k+1."""
    return round(seconds * fps / 4) * 4 + 1


def request_fields(model: dict, prompt: str, preset: str = "draft", seconds: float = 3,
                   seed: int | None = None, negative_prompt: str = "") -> dict[str, str]:
    """Form fields for POST /v1/videos."""
    if not prompt.strip():
        raise ValueError("Prompt is empty")
    if preset not in model["presets"]:
        raise ValueError(f"Unknown preset '{preset}'. Available: {', '.join(model['presets'])}")
    if not 1 <= seconds <= MAX_SECONDS:
        raise ValueError(f"Seconds must be between 1 and {MAX_SECONDS}")
    fields = dict(model["presets"][preset])
    fields.update(prompt=prompt.strip(), fps=model["fps"], num_frames=frames_for(seconds, model["fps"]))
    if seed is not None:
        fields["seed"] = seed
    if negative_prompt.strip():
        fields["negative_prompt"] = negative_prompt.strip()
    return {key: str(value) for key, value in fields.items()}
