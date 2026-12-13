# Demo — run the platform in one command

This page is for a reviewer who wants to see N3XORA-Sahel running before reading
the architecture documents. It starts the minimum set of services, waits for the
API to answer, creates a demo account through the public API, and prints the URL
to open.

## Requirements

- Docker Engine 24+ and Docker Compose v2.24.4+ (`!override` support) (`docker compose version`)
- `curl`, `make`
- ~4 GB of free RAM and ~3 GB of disk for the API image

No provider API key or external scientific binary is required. The first run
creates `.env.demo.local` with random PostgreSQL, JWT, Flower and demo-user
credentials (file mode 0600, ignored by Git). `.env.demo` contains only public,
non-sensitive defaults.

## One command

```bash
make demo
```

What it does:

1. generates private local secrets and creates isolated `storage-demo/` directories;
   the normal development `storage/` is never mounted into the demo project;
2. builds the API image **without** AMRFinderPlus, and starts `api`, `db`,
   `redis` and `nginx` (the other services of `docker-compose.yml` are behind the
   `full` profile and stay down);
3. waits for `http://localhost:8080/api/v1/health`;
4. runs `backend/scripts/demo_seed.py`, which only talks to the public HTTP API:
   it registers `demo@nexora.test`, logs in, checks that the reference data from
   `infra/postgres/init.sql` is visible (30 validated ligands, research profiles),
   creates one demo research study, and validates the token on `/api/v1/auth/me`;
5. prints the entry points. The generated account password remains in
   `.env.demo.local` and is never printed into terminal or CI logs.

Then open:

| What | URL |
| --- | --- |
| Front end + API (nginx) | http://localhost:8080 |
| Swagger / OpenAPI | http://localhost:8080/docs |
| Health | http://localhost:8080/api/v1/health |

Demo account: `demo@nexora.test`. Read `DEMO_USER_PASSWORD` from your local
`.env.demo.local` file when logging in; do not share that file.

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
make demo-reset   # stop and delete only the isolated demo PostgreSQL volume
```

## Without `make`

```bash
python backend/scripts/prepare_demo_env.py
install -d -m 0770 storage-demo/{uploads,results,temp,african_libs,lcmsms,offline_packages,reference/amrfinder}
docker compose --project-name nexora-demo --env-file .env.demo --env-file .env.demo.local \
  -f docker-compose.yml -f docker-compose.demo.yml up -d --build
docker compose --project-name nexora-demo --env-file .env.demo --env-file .env.demo.local \
  -f docker-compose.yml -f docker-compose.demo.yml --profile demo run --rm demo-seed
```

## Full stack

To also start the Celery workers, the outbox/scientific-workflow dispatchers and
Flower:

```bash
docker compose --profile full up -d --build
```

`make demo` is not a deployment recipe: `DEBUG` is on, credentials are local
throw-away values, worker queues are not running, and the API build skips optional
scientific binaries. Never copy either demo env file into a production deployment.
