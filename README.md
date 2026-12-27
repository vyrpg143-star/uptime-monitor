# Uptime Monitor

Add a website address, and this app checks it every minute and shows whether it is up, how fast it
responds, and its uptime over the last 24 hours.

It is a small app built to practise the DevOps work around it: containers, automated testing and
image publishing.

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

## Run it

You need [Docker Desktop](https://www.docker.com/products/docker-desktop/).

1. Copy `.env.example` to `.env` and change `DB_PASSWORD`.
2. Run `docker compose up --build -d`
3. Open <http://localhost:8000>

| Command | What it does |
|---|---|
| `docker compose ps` | Shows the containers and their health |
| `docker compose logs -f checker` | Follows the checks as they happen |
| `docker compose down` | Stops the app and keeps the data |
| `docker compose down -v` | Stops the app and **deletes the data** |

## Pipeline

[GitHub Actions](.github/workflows/ci.yml) runs on every push to `main` and every pull request:

1. Lint and unit tests
2. Build the image, start it with MySQL, and check a real website from start to finish
3. Restart the containers and confirm the data is still there
4. Scan the image, and stop if it has a critical vulnerability that has a fix
5. Publish the image to GitHub Container Registry (pushes to `main` only)

## Design choices

- **Separate web and checker containers:** a slow website cannot slow down the dashboard.
- **Health checks:** the app starts only after MySQL is ready to accept connections.
- **Two health addresses:** `/healthz` means the process is running; `/readyz` means it can also reach MySQL.
- **Security:** containers do not run as root, the password stays in `.env`, and the checker refuses
  private network addresses.

## Known limits

- There is no login, so the port is only open to your own computer.
- Websites are checked one after another. This suits a few dozen, not thousands.
- Run only one `checker`, otherwise every website is checked twice.

## Run the tests

```
pip install -r requirements-dev.txt
pytest
```
