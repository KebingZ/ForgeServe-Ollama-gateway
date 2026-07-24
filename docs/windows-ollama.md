# Windows + Ollama runbook

This runbook targets a Windows 11 laptop with 8 GB RAM, Docker Desktop using WSL 2, and an
external drive for model storage.

## Recommended model

Use `qwen3:1.7b` first. It is small enough for an 8 GB machine while providing materially better
multilingual, instruction-following, coding, and reasoning behaviour than sub-billion-parameter
fallbacks.

If Windows starts paging heavily, responses repeatedly time out, or Docker containers are killed,
use the fallback:

```powershell
ollama pull qwen3.5:0.8b
```

Then change both model IDs in `.env` from `qwen3:1.7b` to `qwen3.5:0.8b` and recreate the API
container.

## Store models on an external drive

The examples assume the external drive has the stable drive letter `E:` and uses NTFS.

1. Quit Ollama from the Windows system tray.
2. Create the model directory:

   ```powershell
   New-Item -ItemType Directory -Force -Path "E:\OllamaModels"
   ```

3. Set the user environment variable:

   ```powershell
   [Environment]::SetEnvironmentVariable(
       "OLLAMA_MODELS",
       "E:\OllamaModels",
       "User"
   )
   ```

4. Close all PowerShell windows, relaunch Ollama, and open a new PowerShell window.
5. Verify and download:

   ```powershell
   $env:OLLAMA_MODELS
   ollama pull qwen3:1.7b
   ollama list
   ```

Do not disconnect the drive while Ollama is running. An external SSD over USB 3 or USB-C is
strongly preferred to a mechanical disk.

## Verify Ollama before ForgeServe

```powershell
ollama run qwen3:1.7b "Reply with exactly: model ready"
Invoke-RestMethod http://localhost:11434/api/tags
```

The model name returned by `/api/tags` must exactly match the `ACTIVE_MODEL_ID` in `.env`.

## Start the essential ForgeServe services

From the repository root:

```powershell
Copy-Item .env.ollama.example .env
docker compose up --build -d postgres redis
docker compose run --rm api alembic upgrade head
docker compose run --rm api python scripts/seed_database.py
docker compose up --build -d postgres redis api frontend
```

Keep the API key printed by the seed command. Paste it into the web console at
<http://localhost:8080>.

Prometheus and Grafana are placed behind the `monitoring` Compose profile to preserve memory. Start
them only when capturing monitoring evidence:

```powershell
docker compose --profile monitoring up -d
```

## Validate the complete path

```powershell
docker compose ps
docker compose exec api python -c "import urllib.request; print(urllib.request.urlopen('http://host.docker.internal:11434/api/tags').read().decode())"
Invoke-RestMethod http://localhost:8000/health/ready
```

Expected readiness components are `postgres`, `redis`, and `model`, all with status `healthy`.

## Apply configuration changes

Environment file changes require the API container to be recreated:

```powershell
docker compose up -d --force-recreate api
docker compose logs --tail=100 api
```

Frontend source changes require its image to be rebuilt:

```powershell
docker compose up -d --build frontend
```

## Common failures

### Model is unavailable

Confirm the exact model tag:

```powershell
ollama list
```

`qwen3:1.7b` and `qwen3:latest` are different identifiers.

### API container cannot reach Ollama

Confirm Ollama works on Windows first:

```powershell
Invoke-RestMethod http://localhost:11434/api/tags
```

Then test Docker-to-host networking:

```powershell
docker compose exec api python -c "import urllib.request; print(urllib.request.urlopen('http://host.docker.internal:11434/api/tags').status)"
```

### Inference times out

Keep `INFERENCE_MAX_CONCURRENCY=1` on an 8 GB machine. Close memory-heavy applications, stop the
monitoring profile, and use `qwen3.5:0.8b` if necessary.

### C drive fills again

The `OLLAMA_MODELS` variable only moves model weights. Docker images and its WSL virtual disk still
use Docker Desktop's configured disk location. Do not delete named PostgreSQL or Redis volumes
unless their data has been backed up.
