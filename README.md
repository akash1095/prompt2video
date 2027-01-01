# prompt2video

Type a prompt on your computer, render it with an open model on a rented Vast.ai GPU, and get the MP4 saved locally.

```
Your PC (Docker)                              Vast.ai GPU
 web UI :7860  --- SkyPilot: rent/destroy --->  vLLM-Omni + Wan 2.2
 outputs/*.mp4 <--------- SSH tunnel ---------  :8091 (not public)
```

## Setup (once)

1. Install Docker Desktop and start it.
2. Create a Vast.ai account, add credit, and create an API key.
3. Copy `.env.example` to `.env` and paste the key into `VAST_API_KEY`.
4. Build and start: `docker compose up -d --build`
5. Check the Vast connection: `docker compose exec app t2v check` (expect `Vast: enabled`)

SkyPilot runs inside the container, so you need neither WSL setup nor a local Python install.

## Use

```bash
docker compose exec app t2v up          # rent a GPU (shows the price, asks to confirm)
docker compose exec app t2v status      # repeat until "ready"
```

Open http://localhost:7860, type a prompt, and click Generate. Videos are saved in `outputs/`, each with a `.json` file holding its prompt and settings.

```bash
docker compose exec app t2v generate "a paper boat on a rainy street" --preset full --seconds 5
docker compose exec app t2v logs        # server log (model download, errors)
docker compose exec app t2v down        # destroy the instance and stop paying
```

Other choices: `t2v up --model wan22-14b`, `t2v up --gpu 24gb`, `t2v up --region ", US, NA"` (SkyPilot region name; only the continent, here North America, limits the search).
To change model or GPU, run `t2v down`, then `t2v up` with the new options.

Catalog prices on 2027-01-01, which change often:

| Command | GPU | About |
|---|---|---|
| `t2v up` | RTX 5090 32 GB | $0.44/h |
| `t2v up --gpu 24gb` | RTX 4090 24 GB | $0.40/h |
| `t2v up --model wan22-14b` | RTX PRO 6000 96 GB | $0.93/h |

## Cost and safety

- **Run `t2v down` when you finish.** Billing continues while the instance exists.
- The instance destroys itself `T2V_MAX_MINUTES` after launch (default 120), even mid-render.
- An instance with the wrong GPU, an old driver, or a price over `T2V_MAX_PRICE` (default $1.50/h) is destroyed right after launch. That check happens after renting, so a rejected machine can cost a few cents.
- After your first `up` and `down`, confirm on https://cloud.vast.ai/instances/ that nothing is left.
- SkyPilot copies your Vast API key to the rented machine so it can destroy itself. `config/sky.yaml` limits rentals to datacenter hosts. Use a key you can revoke.
- The web UI has no login and listens on this computer only.
- Do not run `docker compose down -v` while an instance is running: it deletes SkyPilot's record of it.

## Models

Defined in `config/models.yaml`.

| Name | Hugging Face model | Notes |
|---|---|---|
| `wan22-5b` (default) | Wan-AI/Wan2.2-TI2V-5B-Diffusers | 720p, 24 fps, no audio |
| `wan22-14b` | Wan-AI/Wan2.2-T2V-A14B-Diffusers | Better quality, 720p, 16 fps, no audio; needs a 96 GB GPU (RTX PRO 6000) |
| `ltx25` | Lightricks/LTX-2.5-Diffusers | Distilled, 960x544, 24 fps, with audio; needs a 96 GB GPU and `HF_TOKEN`; no negative prompt; not yet tested |

To add a model, copy a block and set its `hf_id`, GPU flags and presets. It must be in vLLM-Omni's supported list. Models with other frame rules or request fields (for example, audio) may also need code changes.

Upstream measured about 9 minutes for a 5-second 720p clip with 50 steps on a 32 GB RTX PRO 4500. Use the draft preset to test prompts.

## Layout

| Path | Purpose |
|---|---|
| `src/t2v/cluster.py` | SkyPilot task, rental checks, SSH tunnel |
| `src/t2v/client.py` | vLLM-Omni Videos API |
| `src/t2v/jobs.py` | Job records and downloads |
| `src/t2v/web/` | Web UI |
| `config/` | Models and SkyPilot settings |

Tests (no GPU or Vast account needed): `docker compose run --rm --no-deps app pytest`
