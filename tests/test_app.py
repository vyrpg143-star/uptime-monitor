import socket
from datetime import timedelta

import pymysql
import pytest
import requests
from sqlalchemy import func, select
from sqlalchemy.exc import OperationalError
from sqlalchemy.orm import Session

from app import checker
from app.db import Base, Check, Monitor, make_engine, utcnow
from app.web import create_app


@pytest.fixture
def engine(tmp_path):
    engine = make_engine(f"sqlite:///{tmp_path / 'test.db'}")
    Base.metadata.create_all(engine)
    yield engine
    engine.dispose()


@pytest.fixture
def client(engine):
    return create_app(engine).test_client()


def add(engine, *checks):
    with Session(engine) as session:
        monitor = Monitor(name="Example", url="https://example.com")
        session.add(monitor)
        session.flush()
        session.add_all(Check(monitor_id=monitor.id, **c) for c in checks)
        session.commit()
        return monitor.id


def count(engine, table):
    with Session(engine) as session:
        return session.scalar(select(func.count()).select_from(table))


def test_health_endpoints(client):
    assert client.get("/healthz").status_code == 200
    assert client.get("/readyz").status_code == 200


def test_readyz_fails_without_database(tmp_path):
    engine = make_engine(f"sqlite:///{tmp_path / 'missing' / 'x.db'}")
    client = create_app(engine).test_client()
    assert client.get("/readyz").status_code == 503
    assert client.get("/healthz").status_code == 200


@pytest.mark.parametrize("ca,expected", [(None, None), ("/ca.pem", {"ca": "/ca.pem"})])
def test_database_encryption_setting(monkeypatch, ca, expected):
    seen = {}

    def connect(**params):
        seen.update(params)
        raise pymysql.err.OperationalError(2003, "no server")

    monkeypatch.setattr(pymysql, "connect", connect)
    monkeypatch.delenv("DATABASE_URL", raising=False)
    monkeypatch.delenv("DB_SSL_CA", raising=False)
    for name, value in {"DB_USER": "u", "DB_PASSWORD": "p", "DB_NAME": "n", "DB_SSL_CA": ca}.items():
        if value:
            monkeypatch.setenv(name, value)
    with pytest.raises(OperationalError):
        make_engine().connect()
    assert seen.get("ssl") == expected


def test_add_and_delete_monitor(client, engine):
    response = client.post("/monitors", data={"name": "Example", "url": "https://example.com"})
    assert response.status_code == 303
    row = client.get("/api/monitors").json[0]
    assert (row["name"], row["status"], row["uptime_24h"]) == ("Example", "pending", None)
    client.post(f"/monitors/{row['id']}/delete")
    assert client.get("/api/monitors").json == []


@pytest.mark.parametrize(
    "url", ["", "example.com", "ftp://example.com", "javascript:alert(1)", "http://[bad", "https://u:p@example.com"]
)
def test_bad_address_is_rejected(client, engine, url):
    assert client.post("/monitors", data={"name": "Bad", "url": url}).status_code == 400
    assert count(engine, Monitor) == 0


def test_cross_site_post_is_blocked(client):
    response = client.post(
        "/monitors",
        data={"name": "x", "url": "https://example.com"},
        headers={"Sec-Fetch-Site": "cross-site"},
    )
    assert response.status_code == 403


def test_name_is_escaped(client):
    client.post("/monitors", data={"name": "<script>x</script>", "url": "https://example.com"})
    assert b"<script>x" not in client.get("/").data


def test_uptime_uses_last_24_hours(client, engine):
    old = utcnow() - timedelta(hours=30)
    add(
        engine,
        {"is_up": False, "checked_at": old},
        {"is_up": True}, {"is_up": True}, {"is_up": True},
        {"is_up": False, "error": "ConnectTimeout"},
    )
    row = client.get("/api/monitors").json[0]
    assert (row["uptime_24h"], row["status"], row["error"]) == (75.0, "down", "ConnectTimeout")


class FakeResponse:
    def __init__(self, status_code):
        self.status_code = status_code

    def __enter__(self):
        return self

    def __exit__(self, *_):
        pass


@pytest.mark.parametrize("code,is_up", [(200, True), (301, True), (404, False), (500, False)])
def test_status_codes(monkeypatch, code, is_up):
    monkeypatch.setattr(checker, "is_public", lambda host: True)
    monkeypatch.setattr(requests, "get", lambda *a, **k: FakeResponse(code))
    result = checker.check_url("https://example.com")
    assert (result["is_up"], result["status_code"]) == (is_up, code)


def test_connection_error_is_down(monkeypatch):
    def fail(*args, **kwargs):
        raise requests.ConnectTimeout

    monkeypatch.setattr(checker, "is_public", lambda host: True)
    monkeypatch.setattr(requests, "get", fail)
    assert checker.check_url("https://example.com") == {"is_up": False, "error": "ConnectTimeout"}


def test_unknown_host_has_readable_error(monkeypatch):
    def fail(*args):
        raise socket.gaierror

    monkeypatch.setattr(socket, "getaddrinfo", fail)
    assert checker.check_url("https://example.com")["error"] == "Website address not found"


@pytest.mark.parametrize("host", ["127.0.0.1", "10.0.0.5", "169.254.169.254", "[::1]"])
def test_private_addresses_are_never_requested(monkeypatch, host):
    monkeypatch.setattr(requests, "get", lambda *a, **k: pytest.fail("request was sent"))
    assert checker.check_url(f"http://{host}/")["is_up"] is False


def test_run_once_saves_result_and_removes_old_ones(monkeypatch, engine):
    add(engine, {"is_up": True, "checked_at": utcnow() - timedelta(days=8)})
    result = {"is_up": True, "status_code": 200, "response_ms": 5}
    monkeypatch.setattr(checker, "check_url", lambda url: result)
    checker.run_once(engine)
    with Session(engine) as session:
        assert [c.response_ms for c in session.scalars(select(Check))] == [5]
