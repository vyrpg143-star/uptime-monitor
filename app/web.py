"""Website: shows the dashboard and lets you add or delete monitors."""
from datetime import timedelta
from urllib.parse import urlsplit

from flask import Flask, abort, jsonify, redirect, render_template, request, url_for
from sqlalchemy import Integer, cast, delete, func, select, text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.db import Check, Monitor, make_engine, utcnow


def validate(name, url):
    """Return an error message, or None if the input is fine."""
    if not name or len(name) > 80:
        return "Enter a name of up to 80 characters."
    try:
        parts = urlsplit(url)
        valid = parts.scheme in ("http", "https") and parts.hostname and not parts.username
    except ValueError:
        valid = False
    if not valid or len(url) > 500:
        return "Enter a full address, such as https://example.com."
    return None


def monitor_status(session):
    """Latest result and 24-hour uptime for every monitor."""
    since = utcnow() - timedelta(hours=24)
    uptime = dict(
        session.execute(
            select(Check.monitor_id, func.avg(cast(Check.is_up, Integer)) * 100)
            .where(Check.checked_at >= since)
            .group_by(Check.monitor_id)
        ).all()
    )
    latest_ids = select(func.max(Check.id)).group_by(Check.monitor_id)
    latest = {c.monitor_id: c for c in session.scalars(select(Check).where(Check.id.in_(latest_ids)))}

    rows = []
    for m in session.scalars(select(Monitor).order_by(Monitor.name)):
        last = latest.get(m.id)
        rows.append(
            {
                "id": m.id,
                "name": m.name,
                "url": m.url,
                "status": "pending" if last is None else "up" if last.is_up else "down",
                "status_code": last.status_code if last else None,
                "response_ms": last.response_ms if last else None,
                "error": last.error if last else None,
                "checked_at": last.checked_at.isoformat() + "Z" if last else None,
                "uptime_24h": round(float(uptime[m.id]), 2) if m.id in uptime else None,
            }
        )
    return rows


def create_app(engine=None):
    app = Flask(__name__)
    engine = engine or make_engine()

    def dashboard(error=None, status=200):
        with Session(engine) as session:
            rows = monitor_status(session)
        return render_template("index.html", monitors=rows, error=error, form=request.form), status

    @app.before_request
    def block_cross_site_posts():
        # Stops other websites from submitting our forms (CSRF).
        if request.method == "POST" and request.headers.get("Sec-Fetch-Site") == "cross-site":
            abort(403)

    @app.get("/")
    def index():
        return dashboard()

    @app.post("/monitors")
    def add_monitor():
        name = request.form.get("name", "").strip()
        url = request.form.get("url", "").strip()
        error = validate(name, url)
        if error:
            return dashboard(error, 400)
        with Session(engine) as session:
            session.add(Monitor(name=name, url=url))
            session.commit()
        return redirect(url_for("index"), 303)

    @app.post("/monitors/<int:monitor_id>/delete")
    def delete_monitor(monitor_id):
        with Session(engine) as session:
            session.execute(delete(Check).where(Check.monitor_id == monitor_id))
            session.execute(delete(Monitor).where(Monitor.id == monitor_id))
            session.commit()
        return redirect(url_for("index"), 303)

    @app.get("/api/monitors")
    def api_monitors():
        with Session(engine) as session:
            return jsonify(monitor_status(session))

    @app.get("/healthz")
    def healthz():
        """Is the web process running?"""
        return jsonify(status="ok")

    @app.get("/readyz")
    def readyz():
        """Can the app reach its database?"""
        try:
            with engine.connect() as conn:
                conn.execute(text("SELECT 1"))
            return jsonify(status="ready")
        except SQLAlchemyError:
            app.logger.exception("Database is not reachable")
            return jsonify(status="database unavailable"), 503

    return app
