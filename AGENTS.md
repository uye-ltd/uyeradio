# uyeradio

Internet radio: a FastAPI server, a React client, and Liquidsoap with Icecast.

- Check Git status before editing and preserve existing changes. Keep secrets and local `.env` files untracked.

## Where to find instructions

Before editing, read every guide that applies.

- Work in `client/` → [Frontend](client/AGENTS.md).
- Work in `server/`, including tests → [Backend](server/AGENTS.md).
- Work on `stream/`, `channels/`, the track webhook, or stream URLs → [Streaming contract](docs/agents/streaming.md).
- Work on messages exchanged with uyecast → [Message contracts](docs/contracts/README.md), a copy.
- Work on `scripts/`, `compose.yaml`, local services, or CI → [Local development](docs/agents/local-dev.md).
- Change production settings, images, ports, volumes, or edge routes → [Deployment](docs/deployment.md), in the same change.

## Local verification

- FastAPI listens on port 8020, Vite on 8021, the client container on 8022, the local Postgres on 5434. Ports 8000–8002, 8010–8012, 5433, and 8780 belong to other projects; never bind them.
- Before reporting a change complete, confirm HTTP 200 on `:8020/live` and `:8021/`.

## Commits

Commit messages follow Conventional Commits. After each significant, verified change, send a one-line English message and pause for the user to continue. Leave commit creation, amendments, and pushing to the user unless asked.
