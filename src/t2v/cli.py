"""Command line: t2v check | up | status | logs | generate | down."""

import argparse
import subprocess
import sys
import time

from t2v import cluster, jobs, registry
from t2v.client import VideoClient


def _connect(client: VideoClient, attempts: int = 5) -> str | None:
    for _ in range(attempts):
        model = cluster.ensure_server(client)
        if model:
            return model
        time.sleep(2)
    return None


def main() -> None:
    parser = argparse.ArgumentParser(prog="t2v", description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)

    up = commands.add_parser("up", help="rent a Vast.ai GPU and start the model server")
    up.add_argument("--model", help="name from config/models.yaml")
    up.add_argument("--gpu", help="GPU profile, e.g. 24gb or 32gb")
    up.add_argument("--region", help="SkyPilot region name, e.g. ', US, NA'; only its continent limits the search")

    commands.add_parser("check", help="verify the Vast.ai key")
    commands.add_parser("status", help="is the server ready?")
    commands.add_parser("logs", help="follow the server log")
    commands.add_parser("down", help="destroy the instance")

    generate = commands.add_parser("generate", help="make one video")
    generate.add_argument("prompt")
    generate.add_argument("--preset", default="draft", help="draft or full")
    generate.add_argument("--seconds", type=float, default=3)
    generate.add_argument("--seed", type=int)
    generate.add_argument("--negative-prompt", default="")

    args = parser.parse_args()
    client = VideoClient()
    try:
        if args.command in ("check", "status", "logs"):
            cluster.write_vast_key()
        if args.command == "check":
            subprocess.run(["sky", "check", "vast"], check=True)
        elif args.command == "up":
            _, model = registry.get_model(args.model)
            cluster.up(model, args.gpu or model["default_gpu"], args.region)
            print("The model is now downloading and loading. Check with: t2v status")
        elif args.command == "down":
            cluster.down()
        elif args.command == "logs":
            cluster.logs()
        elif args.command == "status":
            model = _connect(client)
            print(f"ready: {model}" if model else "not ready (no instance, or the model is still loading)")
            subprocess.run(["sky", "status", "--refresh"])
        elif args.command == "generate":
            _connect(client)
            job = jobs.submit(client, args.prompt, args.preset, args.seconds, args.seed, args.negative_prompt)
            print(f"Generating {job['id']} ...")
            job = jobs.wait(client, job)
            if job["status"] != "completed":
                sys.exit(f"Failed: {job['error']}")
            print(f"Saved outputs/{job['id']}.mp4")
    except (ValueError, RuntimeError) as exc:
        sys.exit(f"Error: {exc}")
    except subprocess.CalledProcessError as exc:
        sys.exit(f"Error: command failed with exit code {exc.returncode}")
    finally:
        cluster.close_tunnel()


if __name__ == "__main__":
    main()
