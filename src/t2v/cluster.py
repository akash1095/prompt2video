"""Rent, check and destroy the Vast.ai instance through SkyPilot."""

import os
import re
import shlex
import subprocess
import tempfile
from pathlib import Path

import yaml

from t2v import settings
from t2v.client import VideoClient

_tunnel: subprocess.Popen | None = None


def write_vast_key() -> None:
    """SkyPilot reads the Vast key from a file; create it from VAST_API_KEY."""
    key = os.environ.get("VAST_API_KEY", "").strip()
    if not key:
        raise RuntimeError("VAST_API_KEY is not set. Add it to .env and restart the container.")
    path = Path("~/.config/vastai/vast_api_key").expanduser()
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(key, encoding="utf-8")
    path.chmod(0o600)


def build_task(model: dict, gpu: str, max_minutes: int) -> dict:
    """SkyPilot task that runs the model server on one GPU."""
    if gpu not in model["gpus"]:
        raise ValueError(f"No '{gpu}' profile. Available: {', '.join(model['gpus'])}")
    profile = model["gpus"][gpu]
    serve = shlex.join([
        "vllm", "serve", model["hf_id"], "--omni",
        "--host", "127.0.0.1", "--port", str(settings.PORT),
        "--init-timeout", "1800", "--stage-init-timeout", "1800",
        *map(str, profile["serve_args"]),
    ])
    # SSH sessions may not inherit the image's environment, so restore it.
    run = "\n".join([
        'export PATH="$PATH:/usr/local/bin"',
        "CUDNN=/opt/vllm-omni-cudnn/nvidia/cudnn/lib",
        'if [ -f "$CUDNN/libcudnn.so.9" ]; then',
        '  export LD_PRELOAD="$CUDNN/libcudnn.so.9" LD_LIBRARY_PATH="$CUDNN:$LD_LIBRARY_PATH"',
        "fi",
        f"exec {serve}",
    ])
    return {
        "name": settings.CLUSTER,
        "resources": {
            "infra": "vast",
            "accelerators": f"{profile['accelerator']}:1",
            "image_id": settings.SERVER_IMAGE,
            "disk_size": model["disk_gb"],
            "memory": f"{model['memory_gb']}+",
            # wait_for none: a fixed lifetime. The server job never goes idle.
            "autostop": {"idle_minutes": max_minutes, "down": True, "wait_for": "none"},
        },
        "run": run,
    }


def check_instance(gpu_name: str, driver: str, price: float, wanted: str, limit: float) -> list[str]:
    """Reasons to reject the rented machine."""
    def normalise(text: str) -> str:
        return re.sub(r"[^A-Z0-9]", "", text.upper())

    problems = []
    if normalise(wanted) not in normalise(gpu_name):
        problems.append(f"wrong GPU: got {gpu_name}, asked for {wanted}")
    if int(driver.split(".")[0]) < settings.MIN_DRIVER:
        problems.append(f"NVIDIA driver {driver} is older than {settings.MIN_DRIVER}")
    if price > limit:
        problems.append(f"price ${price:.2f}/h is over the ${limit:.2f}/h limit")
    return problems


def instance_price() -> float:
    from vastai_sdk import VastAI  # only needed with a real Vast account

    prices = [
        float(i["dph_total"]) for i in VastAI().show_instances()
        if str(i.get("label") or "").startswith(f"{settings.CLUSTER}-")
    ]
    if not prices:
        raise RuntimeError("Could not find the instance in your Vast account")
    return sum(prices)


def up(model: dict, gpu: str, region: str | None = None) -> None:
    if model.get("gated") and not os.environ.get("HF_TOKEN"):
        raise RuntimeError("This model is gated. Set HF_TOKEN in .env, then run 'docker compose up -d'.")
    write_vast_key()
    task = build_task(model, gpu, settings.max_minutes())
    if region:
        task["resources"]["infra"] = f"vast/{region}"

    command = ["sky", "launch", "-c", settings.CLUSTER, "--detach-run"]
    if os.environ.get("HF_TOKEN"):
        task["secrets"] = {"HF_TOKEN": None}
        command += ["--secret", "HF_TOKEN"]

    with tempfile.TemporaryDirectory() as directory:
        path = Path(directory) / "task.yaml"
        path.write_text(yaml.safe_dump(task, sort_keys=False), encoding="utf-8")
        accepted = False
        try:
            # SkyPilot shows the price and asks for confirmation before renting.
            subprocess.run([*command, str(path)], check=True)
            query = "nvidia-smi --query-gpu=name,driver_version --format=csv,noheader"
            output = subprocess.run(
                ["ssh", settings.CLUSTER, query], check=True, capture_output=True, text=True
            ).stdout.strip()
            gpu_name, driver = (part.strip() for part in output.splitlines()[0].split(","))
            price = instance_price()
            profile = model["gpus"][gpu]
            wanted = profile.get("smi_name", profile["accelerator"])
            problems = check_instance(gpu_name, driver, price, wanted, settings.max_price())
            if problems:
                raise RuntimeError("Rejected the instance: " + "; ".join(problems))
            accepted = True
            print(f"\nRented {gpu_name} at ${price:.2f}/h (driver {driver}).")
        finally:
            if not accepted:
                print("\nLaunch did not complete. Destroying any instance that was created...")
                down()


def down() -> None:
    write_vast_key()
    close_tunnel()
    result = subprocess.run(["sky", "down", "-y", settings.CLUSTER])
    if result.returncode != 0:
        print("WARNING: 'sky down' failed. Check https://cloud.vast.ai/instances/ and destroy leftovers by hand.")


def logs() -> None:
    subprocess.run(["sky", "logs", settings.CLUSTER])


def ensure_server(client: VideoClient) -> str | None:
    """Open the SSH tunnel if needed. Returns the served model id, or None."""
    global _tunnel
    model = client.served_model()
    if model or (_tunnel and _tunnel.poll() is None):
        return model
    _tunnel = subprocess.Popen(
        ["ssh", "-o", "BatchMode=yes", "-o", "ExitOnForwardFailure=yes", "-o", "ConnectTimeout=10",
         "-o", "ServerAliveInterval=30", "-N",
         "-L", f"{settings.PORT}:127.0.0.1:{settings.PORT}", settings.CLUSTER],
        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
    )
    return None


def close_tunnel() -> None:
    global _tunnel
    if _tunnel and _tunnel.poll() is None:
        _tunnel.terminate()
    _tunnel = None
