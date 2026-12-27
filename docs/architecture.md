# Architecture

## Start-up order

Containers start at different speeds, and the app fails if it starts before MySQL is ready. Docker
Compose enforces this order:

```mermaid
flowchart LR
    DB[db is healthy] --> Init[init-db creates tables and exits] --> Web[web starts]
    Init --> Checker[checker starts]
```

- `db` counts as healthy only when the app's own user can run a query over the network. MySQL runs a
  temporary server during its first start, and a simpler check could pass too early.
- `init-db` is a separate container so that `web` and `checker` do not both try to create the tables.

## What happens in one check

1. `checker` reads the list of websites from MySQL.
2. It looks up the website's address and refuses anything on a private network.
3. It sends one request and waits up to 10 seconds for the connection and for each reply.
4. A status code below 400 is saved as up. Anything else, including no reply, is saved as down.
5. After every website is checked, it deletes results older than 7 days and waits for the next round.

If a round fails, for example because MySQL is restarting, the error is logged and the next round
tries again.

## Tables

| Table | Holds |
|---|---|
| `monitors` | One row per website: name, address, date added |
| `checks` | One row per check: time, up or down, status code, response time, error |

Uptime is the share of checks in the last 24 hours that were up. Times are stored in UTC.

## Why it is built this way

| Choice | Reason |
|---|---|
| Separate `web` and `checker` | A slow website cannot slow down the dashboard, and either can restart alone |
| One image for both | Only one image to build, scan and publish |
| Named volume for MySQL | Data survives when containers are removed and recreated |
| Containers find each other by name | Compose provides DNS, so the app connects to `db`, not an IP address |
| Requirements copied before the code | Docker reuses the installed packages when only the code changes |

## Health checks

| Container | Healthy when |
|---|---|
| `db` | A query succeeds |
| `web` | `/readyz` answers, meaning it can reach MySQL |
| `checker` | A round of checks finished in the last 10 minutes |

Docker Compose restarts a container that exits. It does **not** restart one that is only unhealthy;
it just reports it.

## Security

- The app containers run as an ordinary user, not root.
- The database password comes from `.env`. MySQL's root password is random.
- MySQL has no port open to the host computer.
- The dashboard port is bound to `127.0.0.1`, because the app has no login.
- The checker refuses private addresses and does not follow redirects. Otherwise someone could use it
  to reach internal systems, known as server-side request forgery (SSRF). It looks the address up
  separately from sending the request, so an attacker who controls the DNS could still get past this.
- Forms submitted from other websites are rejected in browsers that send `Sec-Fetch-Site`.
