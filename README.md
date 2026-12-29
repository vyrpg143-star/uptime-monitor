# Uptime Monitor

[![CI/CD](https://github.com/vyrpg143-star/uptime-monitor/actions/workflows/ci.yml/badge.svg)](https://github.com/vyrpg143-star/uptime-monitor/actions/workflows/ci.yml)

Add a website address, and this app checks it every minute and shows whether it is up, how fast it
responds, and its uptime over the last 24 hours.

It is a small app built to practise the DevOps work around it: containers, automated testing,
security scanning and image publishing.

![Dashboard showing two websites up and one down](docs/dashboard.jpg)

## Contents

- [Tools used](#tools-used)
- [How it works](#how-it-works)
- [Run it](#run-it)
- [Settings](#settings)
- [Web addresses and API](#web-addresses-and-api)
- [Run it on AWS](#run-it-on-aws)
- [Pipeline](#pipeline)
- [Run the tests](#run-the-tests)
- [Project files](#project-files)
- [Troubleshooting](#troubleshooting)
- [Known limits](#known-limits)
- [Related projects](#related-projects)

More detail: [Architecture](docs/architecture.md) · [Pipeline](docs/pipeline.md) · [AWS](deploy/README.md)

## Tools used

| Area | Tool |
|---|---|
| App | Python 3.12, Flask, Gunicorn, SQLAlchemy |
| Database | MySQL 8.4 |
| Containers | Docker, Docker Compose |
| CI/CD | GitHub Actions |
| AWS (optional) | Terraform, ECS Fargate, RDS MySQL, ECR |
| Image storage | GitHub Container Registry |
| Quality and security | pytest, Ruff, Grype (through Anchore's scan action) |

## How it works

```mermaid
flowchart LR
    User -->|port 8000| Web[web: Flask]
    Web --> DB[(MySQL)]
    Checker[checker: Python worker] --> DB
    Checker -->|every 60 seconds| Sites[Websites]
```

| Container | Job |
|---|---|
| `db` | MySQL, with its data in a named volume |
| `init-db` | Creates the tables once, then exits |
| `web` | Dashboard and JSON API |
| `checker` | Checks every website and saves the result |

[Architecture](docs/architecture.md) explains the start-up order, the tables and the reasons behind
each choice.

## Run it

You need [Docker Desktop](https://www.docker.com/products/docker-desktop/) and Git.

1. Get the code:

   ```
   git clone https://github.com/vyrpg143-star/uptime-monitor.git
   cd uptime-monitor
   ```

2. Copy the settings file, then open `.env` and change `DB_PASSWORD`:

   ```
   cp .env.example .env
   ```

3. Start everything. The first run takes longer because it downloads MySQL.

   ```
   docker compose up --build -d
   ```

4. Open <http://localhost:8000> and add a website. Its first result appears within a minute or so.

| Command | What it does |
|---|---|
| `docker compose ps` | Shows the containers and their health |
| `docker compose logs -f checker` | Follows the checks as they happen |
| `docker compose restart web` | Restarts only the website |
| `docker compose down` | Stops the app and keeps the data |
| `docker compose down -v` | Stops the app and **deletes the data** |

## Settings

These go in `.env`, which Git ignores so the password is never published.

| Name | Default | Meaning |
|---|---|---|
| `DB_PASSWORD` | none, required | Password for the app's MySQL user |
| `WEB_PORT` | `8000` | Port on your computer |
| `CHECK_INTERVAL_SECONDS` | `60` | Wait between rounds of checks |

## Web addresses and API

| Address | Purpose |
|---|---|
| `GET /` | Dashboard |
| `POST /monitors` | Adds a website (form fields `name` and `url`) |
| `POST /monitors/<id>/delete` | Deletes a website and its results |
| `GET /api/monitors` | Current status of every website, as JSON |
| `GET /healthz` | Is the web process running? |
| `GET /readyz` | Can it also reach MySQL? Returns 503 if not |

Example from `/api/monitors`:

```json
[
  {
    "id": 1,
    "name": "GitHub",
    "url": "https://github.com",
    "status": "up",
    "status_code": 200,
    "response_ms": 482,
    "uptime_24h": 100.0,
    "error": null,
    "checked_at": "2026-12-27T16:32:46Z"
  }
]
```

`status` is `pending` until the first check finishes.

## Run it on AWS

Optional, and it **costs about $2 per day** while it runs. [deploy/](deploy/README.md) has the
Terraform files, the steps, and how to remove everything.

## Pipeline

```mermaid
flowchart LR
    Push --> Test[Lint, unit tests, Terraform checks] --> Build[Build image] --> Run[Run with MySQL]
    Run --> Restart[Restart and check data] --> Scan[Security scan] --> Publish[Publish image]
```

It runs on every push to `main` and every pull request. If a step fails, the steps after it do not
run, so a broken or unsafe image is not published. Pull requests are tested but never published.
[Pipeline](docs/pipeline.md) covers each step.

The published image is `ghcr.io/vyrpg143-star/uptime-monitor`.

## Run the tests

You need Python 3.12. The tests use a temporary SQLite database, so Docker is not needed.

```
pip install -r requirements-dev.txt
ruff check .
pytest
```

## Project files

```text
├── app/
│   ├── web.py               Dashboard and API
│   ├── checker.py           Background worker
│   ├── db.py                Tables and database connection
│   ├── init_db.py           Creates the tables
│   ├── templates/, static/  Page and styling
├── tests/test_app.py        Automated tests
├── deploy/                  Terraform files for AWS
├── docs/                    Architecture and pipeline notes
├── .github/workflows/ci.yml Pipeline
├── Dockerfile               How the image is built
├── docker-compose.yml       How the containers run together
└── .env.example             Settings to copy
```

## Troubleshooting

| Problem | What to do |
|---|---|
| `Copy .env.example to .env and set DB_PASSWORD` | The `.env` file is missing or has no password. Do step 2 above. |
| `port is already allocated` | Another program uses port 8000. Set `WEB_PORT=8080` in `.env` and start again. |
| `Access denied for user 'uptime'` | MySQL keeps the password from its first start. Put the old one back, or run `docker compose down -v` to start again, which **deletes the data**. |
| A website stays on Pending | Read `docker compose logs checker`. |
| A website is Down but opens in a browser | Some websites block automated requests. The HTTP code on the dashboard, often 403, shows this. |

## Known limits

- There is no login, so the port is only open to your own computer.
- Websites are checked one after another. This suits a few dozen, not thousands.
- Run only one `checker`, otherwise every website is checked twice.
- Results older than 7 days are deleted.

## Related projects

| Project | What it shows |
|---|---|
| [AWS FinOps Auditor](https://github.com/vyrpg143-star/aws-finops-auditor) | Python automation on AWS: finds resources that cost money for nothing |
| [EKS Platform](https://github.com/vyrpg143-star/eks-platform) | Terraform, Kubernetes and keyless deployment from GitHub Actions |
