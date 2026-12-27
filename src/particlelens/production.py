"""Production HTTP entry point for ParticleLens."""

import logging
import os
from functools import lru_cache
from threading import Lock

from flask import Flask, jsonify, request, send_from_directory
from waitress import serve

from .dashboard import (
    API_VERSION,
    EXPLORE_KEYS,
    MAX_QUERY_LENGTH,
    STATIC,
    WEB,
    aggregate_selection,
    event_detail,
    explore,
)
from .ingestion import acquire
from .pipeline import analyze
from .quality import blocked, check_quality, records, stage


def create_app(con, audit, public_host=None):
    """Create a read-only web application over a validated snapshot."""
    app = Flask(__name__, static_folder=None)
    database_lock = Lock()

    allowed_hosts = {"localhost", "127.0.0.1"}
    if public_host:
        allowed_hosts.add(public_host.lower())

    @lru_cache(maxsize=16)
    def aggregate(condition, params, width):
        return aggregate_selection(con, condition, params, width)

    metadata = {
        "api_version": API_VERSION,
        "manifest": audit["manifest"],
        "summary": audit["summary"],
        "precision": audit["precision"],
        "quality_rules": audit["quality_rules"],
        "experiments": audit["experiments"],
        "status": audit["status"],
        "runs": records(con, "SELECT DISTINCT run_id FROM masses ORDER BY run_id"),
    }

    @app.before_request
    def validate_request():
        if request.path == "/health":
            return None

        host = request.host.lower().split(":")[0]
        if host not in allowed_hosts:
            return jsonify(error="Untrusted host"), 403

        origin = request.headers.get("Origin")
        scheme = "https" if public_host and host == public_host else "http"

        if origin and origin != f"{scheme}://{request.host}":
            return jsonify(error="Untrusted origin"), 403

        if request.headers.get("Sec-Fetch-Site") == "cross-site" and request.path.startswith(
            "/api/"
        ):
            return jsonify(error="Cross-site API request"), 403

        return None

    @app.after_request
    def security_headers(response):
        response.headers["Cache-Control"] = "no-store"
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["Referrer-Policy"] = "no-referrer"
        response.headers["Cross-Origin-Resource-Policy"] = "same-origin"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["Content-Security-Policy"] = (
            "default-src 'self'; object-src 'none'; "
            "frame-ancestors 'none'; base-uri 'none'; form-action 'self'"
        )
        return response

    def validated_query(allowed):
        if len(request.query_string) > MAX_QUERY_LENGTH:
            raise ValueError("Query too long")

        query = request.args.to_dict(flat=False)

        if set(query) - allowed or any(len(values) != 1 for values in query.values()):
            raise ValueError("Unknown or duplicate query parameters")

        return query

    @app.errorhandler(ValueError)
    def invalid_query(exc):
        return jsonify(error=str(exc)), 400

    @app.get("/health")
    def health():
        return jsonify(status="ok")

    @app.get("/")
    @app.get("/style.css")
    @app.get("/app.js")
    def frontend():
        filename, mime = STATIC[request.path]
        return send_from_directory(WEB, filename, mimetype=mime)

    @app.get("/api/meta")
    def meta():
        return jsonify(metadata)

    @app.get("/api/explore")
    def explore_endpoint():
        query = validated_query(EXPLORE_KEYS)
        with database_lock:
            result = explore(con, query, aggregate)
        return jsonify(result)

    @app.get("/api/event")
    def event_endpoint():
        query = validated_query({"row_id"})
        with database_lock:
            event = event_detail(con, query)

        if event is None:
            return jsonify(error="Event not found"), 404

        return jsonify(event)

    return app


def main():
    logging.basicConfig(level=logging.INFO)

    port = int(os.environ.get("PORT", "8765"))
    public_host = os.environ.get("RENDER_EXTERNAL_HOSTNAME")
    host = "0.0.0.0" if public_host else "127.0.0.1"

    print("Validating pinned scientific dataset...", flush=True)

    data, meta = acquire("cached")
    audit = analyze(data, meta)

    if audit["status"] != "PASS":
        raise SystemExit("Scientific validation failed.")

    with stage(data) as con:
        con.execute("SET threads = 2")
        con.execute("SET memory_limit = '192MB'")

        if blocked(check_quality(con)):
            raise SystemExit("Data-quality checks blocked startup.")

        app = create_app(con, audit, public_host)

        print(f"ParticleLens ready on {host}:{port}", flush=True)

        serve(
            app,
            host=host,
            port=port,
            threads=4,
            connection_limit=50,
            channel_timeout=15,
            max_request_header_size=16384,
            max_request_body_size=1024,
            expose_tracebacks=False,
        )


if __name__ == "__main__":
    main()
