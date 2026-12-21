# Docker setup (development only)

One Linux container serves the React UI and FastAPI on the same local port. The native Tauri shell and its signed approval controls require the Windows desktop app.

> **Do not use this Docker setup with real or sensitive documents, real provider credentials, or production workloads.** Linux Docker has no access to the Windows DPAPI-protected keyring or Windows Credential Manager used by the supported Windows app. The container uses an explicitly enabled development file key and in-memory provider credential store. Provider egress is explicitly disabled.

> **Sending stays off in Docker.** v1.1 makes external sending a user-controlled switch in **Settings**, but turning it on requires the native Windows confirmation box and a signed challenge from the desktop shell. A Linux container has neither, so this compose file sets `AEGIS_EGRESS_USER_CONTROLLED=false` and `AEGIS_EXTERNAL_EGRESS_ENABLED=false`. The gateway stays dormant and cannot be enabled from the browser UI. Use the Windows desktop app to send.

## Requirements

- Docker Desktop with Docker Compose v2
- This repository checked out locally

## Start

From the repository root:

```sh
docker compose -p aegis up -d --build --wait
```

Open http://127.0.0.1:8765/ and enter the local token from the command below. Run it in the project folder and keep its output private.

```sh
docker compose -p aegis exec -T aegis-backend cat /data/secrets/dev_token.txt
```

The browser holds the token in memory. Reloading the page disconnects you. Retrieve a fresh token after restarting the container.

The UI and API are published only on the host loopback interface at `http://127.0.0.1:8765`. To use another **local** port, create a `.env` file at the repository root containing, for example:

```dotenv
AEGIS_PORT=8766
```

Then visit `http://127.0.0.1:8766/api/docs` for the development API docs. The container still listens on port 8765. Do not change the Compose port binding to `0.0.0.0` or expose it to an untrusted network.

Check health:

```sh
curl http://127.0.0.1:8765/api/v1/health
```

On PowerShell:

```powershell
Invoke-RestMethod http://127.0.0.1:8765/api/v1/health
```

The API requires an authentication token for all routes except health. In development mode the container writes a plaintext token inside its persistent data volume at `/data/secrets/dev_token.txt`. Send it as `X-AEGIS-Token` when calling authenticated API routes. The development token is intentionally not served through an API endpoint. Treat it as a secret; do not put it in source control, logs, URLs, or screenshots.

## Optional frontend development with hot reload

For live frontend changes, run Vite separately with Node.js on the host. Start the backend first, then from another terminal:

```sh
cd frontend
npm ci
```

Set the frontend API base and token in the same terminal before starting Vite:

```sh
# macOS/Linux
export VITE_API_BASE=http://127.0.0.1:8765/api/v1
export VITE_AEGIS_TOKEN="$(docker compose -p aegis exec -T aegis-backend sh -lc 'cat /data/secrets/dev_token.txt')"
npm run dev -- --host 127.0.0.1
```

```powershell
# Windows PowerShell
$env:VITE_API_BASE = "http://127.0.0.1:8765/api/v1"
$env:VITE_AEGIS_TOKEN = (docker compose -p aegis exec -T aegis-backend sh -lc 'cat /data/secrets/dev_token.txt').Trim()
npm run dev -- --host 127.0.0.1
```

Open the Vite URL printed in the terminal. The frontend in a regular browser needs the dev token; do not use this approach with real data. Tauri is not run inside this container.

## Data and cleanup

SQLite metadata, encrypted blobs, and development keys live in the named Docker volume `aegis-docker-data`. The volume persists across container rebuilds and `docker compose -p aegis down`.

Stop the service but preserve data:

```sh
docker compose -p aegis down
```

Stop it and permanently delete the database, blobs, and development keys:

```sh
docker compose -p aegis down --volumes
```

The second command is destructive and cannot be undone. The Docker volume is not a backup; back up only synthetic development data you can afford to lose.

## Embedding model

Semantic search is unavailable until a local embedding model is provisioned. AEGIS does not download model weights implicitly. Docker does not bundle model weights. Provisioning should be an explicit, reviewed operation; do not add automatic downloads or mount a personal model cache without reviewing the implications. Core API, document parsing, chunking, and privacy features do not require the embedding model.

## Troubleshooting

- **Docker can't start / port is busy:** set `AEGIS_PORT` in the root `.env` file (for example `8766`) and retry.
- **Health says database/keyring failed:** inspect container logs with `docker compose -p aegis logs --tail=100 aegis-backend`. Do not delete the volume if you need its data.
- **Authentication fails:** retrieve the current development token from the container volume and use it in `X-AEGIS-Token`.
- **Reset to a clean development install:** stop AEGIS, then run `docker compose -p aegis down --volumes`. This deletes all state and keys in the Docker volume.

## Security boundary and limitations

- This is an **opt-in development-only** configuration and intentionally opts into the non-Windows development key fallback. The file key is stored with the database in the volume; it does not provide DPAPI-equivalent protection.
- Provider credentials are held in memory only in the container and are lost when it restarts. Provider egress remains disabled; this setup is not intended to send requests to an external AI provider.
- Ports are bound to `127.0.0.1` on the host. This limits network exposure but does not make the development key or data safe from other processes/users with Docker access.
- The Docker image has no GPU setup and does not include model weights. Resource-heavy embedding workloads may need additional image/platform work.
- Do not pass API keys or other secrets as Docker build arguments, image layers, Compose files, or committed `.env` contents.

For supported Windows development, installation, security controls, and packaging, see [docs/DEPLOYMENT.md](docs/DEPLOYMENT.md). For product limitations and threat boundaries, see [docs/KNOWN_LIMITATIONS.md](docs/KNOWN_LIMITATIONS.md).
