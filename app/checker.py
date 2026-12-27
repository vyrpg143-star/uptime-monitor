"""Background worker: checks every website and saves the result."""
import ipaddress
import logging
import os
import signal
import socket
import threading
import time
from datetime import timedelta
from pathlib import Path
from urllib.parse import urlsplit

import requests
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.db import Check, Monitor, make_engine, utcnow

log = logging.getLogger("checker")
TIMEOUT_SECONDS = 10
KEEP_DAYS = 7


def is_public(host):
    """True only if every address of the host is on the public internet.

    Without this, anyone who can add a monitor could make the server probe its
    own private network (an SSRF attack), such as the cloud metadata address.
    """
    addresses = {info[4][0] for info in socket.getaddrinfo(host, None)}
    return all(ipaddress.ip_address(a.split("%")[0]).is_global for a in addresses)


def check_url(url):
    """Request the URL once. Any status below 400 counts as up."""
    start = time.perf_counter()
    try:
        if not is_public(urlsplit(url).hostname):
            return {"is_up": False, "error": "Private addresses are not allowed"}
        # Redirects are not followed: they could lead to a private address.
        with requests.get(
            url,
            timeout=TIMEOUT_SECONDS,
            allow_redirects=False,
            stream=True,
            headers={"User-Agent": "uptime-monitor/1.0"},
        ) as response:
            return {
                "is_up": response.status_code < 400,
                "status_code": response.status_code,
                "response_ms": round((time.perf_counter() - start) * 1000),
            }
    except socket.gaierror:
        return {"is_up": False, "error": "Website address not found"}
    except (requests.RequestException, OSError, ValueError) as exc:
        return {"is_up": False, "error": type(exc).__name__}


def run_once(engine):
    with Session(engine) as session:
        monitors = session.execute(select(Monitor.id, Monitor.name, Monitor.url)).all()
    for monitor_id, name, url in monitors:
        result = check_url(url)
        with Session(engine) as session:
            # The monitor may have been deleted while it was being checked.
            if session.get(Monitor, monitor_id):
                session.add(Check(monitor_id=monitor_id, **result))
                session.commit()
        log.info("%s is %s %s", name, "UP" if result["is_up"] else "DOWN", result)
    with Session(engine) as session:
        cutoff = utcnow() - timedelta(days=KEEP_DAYS)
        session.execute(delete(Check).where(Check.checked_at < cutoff))
        session.commit()


def main():
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    interval = int(os.getenv("CHECK_INTERVAL_SECONDS", "60"))
    heartbeat = os.getenv("HEARTBEAT_FILE")
    engine = make_engine()

    # Docker sends SIGTERM on "stop": finish the current round, then exit.
    stop = threading.Event()
    for sig in (signal.SIGTERM, signal.SIGINT):
        signal.signal(sig, lambda *_: stop.set())

    log.info("Checker started, interval %ss", interval)
    while not stop.is_set():
        try:
            run_once(engine)
            if heartbeat:
                Path(heartbeat).touch()
        except Exception:
            log.exception("Check round failed, will try again")
        stop.wait(interval)
    log.info("Checker stopped")


if __name__ == "__main__":
    main()
