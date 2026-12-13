# Demo — run the platform in one command

This page is for a reviewer who wants to see N3XORA-Sahel running before reading
the architecture documents. It starts the minimum set of services, waits for the
API to answer, creates a demo account through the public API, and prints the URL
to open.

## Requirements

- Docker Engine 24+ with the Compose v2 plugin (`docker compose version`)
- `curl`, `make`
- ~4 GB of free RAM and ~3 GB of disk for the API image

No API key, no external scientific binary and no `.env` file are required: the
demo reads `.env.demo`, which is committed on purpose with throw-away values.

## One command

```bash
make demo
```

What it does:

1. creates the shared `storage/` directories with permissions the container user
   (UID 1000) can write to;
2. builds the API image **without** AMRFinderPlus, and starts `api`, `db`,
   `redis` and `nginx` (the other services of `docker-compose.yml` are behind the
   `full` profile and stay down);
3. waits for `http://localhost:8080/api/v1/health`;
4. runs `backend/scripts/demo_seed.py`, which only talks to the public HTTP API:
   it registers `demo@nexora.test`, logs in, checks that the reference data from
   `infra/postgres/init.sql` is visible (30 validated ligands, research profiles),
   creates one demo research study, and validates the token on `/api/v1/auth/me`;
5. prints the entry points and the demo credentials.

Then open:

| What | URL |
| --- | --- |
| Front end + API (nginx) | http://localhost:8080 |
| Swagger / OpenAPI | http://localhost:8080/docs |
| Health | http://localhost:8080/api/v1/health |

Demo credentials: `demo@nexora.test` / `demo-password-change-me`.

## What the demo proves, and what it does not

The demo proves that the stack builds, that the API applies its schema on
startup, that PostgreSQL is reachable, and that the public endpoints answer
through nginx. It is a smoke test, not a scientific validation: **no docking
score, no HSA analysis and no LC-MS/MS annotation is computed**. Any number you
see in the interface is reference data shipped with the repository, not a new
result.

## Other commands

```bash
make demo-logs    # follow logs
make demo-seed    # replay the idempotent preparation pass
make demo-down    # stop, keep the PostgreSQL volume
make demo-reset   # stop and delete the volume (next run re-applies init.sql)
```

## Without `make`

```bash
mkdir -p storage/{uploads,results,temp,african_libs,lcmsms,offline_packages,reference/amrfinder}
chmod -R 0777 storage
docker compose --env-file .env.demo -f docker-compose.yml -f docker-compose.demo.yml up -d --build
docker compose --env-file .env.demo -f docker-compose.yml -f docker-compose.demo.yml \
  --profile demo run --rm demo-seed
```

## Full stack

To also start the Celery workers, the outbox/scientific-workflow dispatchers and
Flower:

```bash
docker compose --profile full up -d --build
```

`make demo` is not a deployment recipe: `DEBUG` is on, credentials are public,
worker queues are not running, and the API build skips the optional scientific
binaries.
