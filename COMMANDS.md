# Command reference

Run these in PowerShell from the project folder, unless a section says otherwise.

> **Money rule:** a Vast instance bills until it is destroyed. Finish every session with
> `docker compose exec app t2v down`, then check https://cloud.vast.ai/instances/

> **Known problem (Jan 2027): you may not get the machine you asked for.** In a test,
> Vast's SDK ignored the search filters (GPU, region, datacenter only). After `t2v up`,
> always check the GPU, country, price and disk on the Vast page.

## 1. Start the local app

```powershell
docker compose up -d --build     # build and start (first time, or after Dockerfile/pyproject changes)
docker compose up -d             # start, or reload after editing .env
docker compose restart app       # reload after editing Python code
docker compose ps                # is the container running?
docker compose exec app t2v check   # Vast key works? expect "Vast: enabled"
```

Do **not** run `docker compose down -v` while an instance is running. It deletes the
record of the instance.

## 2. Rent a GPU (costs money)

`up` shows the price and asks you to confirm. Prices are from the catalog on
2027-01-01 and change often.

```powershell
docker compose exec app t2v up                          # Wan 2.2 5B, RTX 5090, about $0.44/h
docker compose exec app t2v up --gpu 24gb               # RTX 4090, about $0.40/h
docker compose exec app t2v up --model wan22-14b        # RTX PRO 6000, about $0.93/h
docker compose exec app t2v up --model ltx25            # LTX-2.5 with audio, RTX PRO 6000

# Region must be SkyPilot's full name, not "US". Only the continent is used in the search.
docker compose exec app t2v up --model ltx25 --region "British Columbia, CA, NA"
```

To change model or GPU, run `t2v down` first.

## 3. Check progress

```powershell
docker compose exec app t2v status   # "ready" when the model is loaded
docker compose exec app t2v logs     # download progress and errors (Ctrl+C to stop watching)
docker compose exec app sky status   # cluster state and auto-destroy timer
```

`status` only says "not ready", even if the server crashed. Use `logs` to find out why.

## 4. Make videos

Web page: http://localhost:7860

```powershell
docker compose exec app t2v generate "a paper boat on a rainy street" --preset draft --seconds 3 --seed 42
docker compose exec app t2v generate "ocean waves on black rocks at sunset" --preset full --seconds 5
```

Videos are saved in `outputs/`, each with a `.json` record. `ltx25` does not accept a
negative prompt.

## 5. Stop paying

```powershell
docker compose exec app t2v down     # destroy the instance
```

Then confirm at https://cloud.vast.ai/instances/ that nothing is left. Destroy leftovers
there by hand.

## 6. Inside the instance (SSH)

```powershell
docker compose exec app ssh t2v                                   # log in ("exit" leaves; billing continues)
docker compose exec app ssh t2v "nvidia-smi; free -h; df -h /"    # one-off check
```

After logging in (Linux):

```bash
nvidia-smi                          # GPU use and memory
nvidia-smi -l 2                     # refresh every 2 s (Ctrl+C to stop)
top                                 # CPU and processes (q to quit)
free -h                             # RAM
df -h /                             # free disk space
du -sh ~/.cache/huggingface         # size of downloaded models
du -sh /path/to/folder/* | sort -h  # size of each item, largest last
du -s -BG /path/to/folder           # size in GB, rounded up
```

## 7. Hugging Face access (for `ltx25`)

1. Accept the terms at https://huggingface.co/Lightricks/LTX-2.5-Diffusers
2. Create a **Read** token at https://huggingface.co/settings/tokens
3. Put it in `.env` as `HF_TOKEN=...`, then run `docker compose up -d`

Test it (expect `200`; `403` means no access):

```powershell
docker compose exec app python -c "import os,httpx; print(httpx.head('https://huggingface.co/Lightricks/LTX-2.5-Diffusers/resolve/main/model_index.json', headers={'Authorization':'Bearer '+os.environ['HF_TOKEN']}, follow_redirects=True).status_code)"
```

## 8. Local Python (editor support and tests only)

Renting does not work from Windows. Use Docker for all `t2v` GPU commands.

```powershell
py -3.14 -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -e ".[dev]"
pytest
```

In VS Code: `Ctrl+Shift+P`, **Python: Select Interpreter**, pick `.venv`.

Tests inside Docker:

```powershell
docker compose run --rm --no-deps app pytest
```

Folder size on Windows:

```powershell
"{0:N2} GB" -f ((Get-ChildItem .\outputs -Recurse -File -Force | Measure-Object Length -Sum).Sum / 1GB)
```

## 9. Security

- Never commit `.env`.
- SkyPilot copies your Vast API key to the rented machine, and `HF_TOKEN` is sent to it too.
- If a machine was not one you trust, delete both keys and create new ones.
