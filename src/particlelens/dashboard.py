"""Local interactive exploration of the same validated dimuon snapshot."""

import argparse
import json
import logging
import math
from contextlib import suppress
from functools import lru_cache
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

from .ingestion import acquire
from .pipeline import analyze
from .quality import blocked, check_quality, records, stage

WEB = Path(__file__).with_name("web")
STATIC = {
    "/": ("index.html", "text/html; charset=utf-8"),
    "/style.css": ("style.css", "text/css; charset=utf-8"),
    "/app.js": ("app.js", "text/javascript; charset=utf-8"),
}
BIN_WIDTHS = (0.1, 0.25, 0.5, 1.0, 2.0, 5.0)
PAGE_SIZE = 12
API_VERSION = 3
MAX_QUERY_LENGTH = 2048
EXPLORE_KEYS = {
    "run_id",
    "event_id",
    "min_mass",
    "max_mass",
    "charge",
    "review",
    "width",
    "page",
    "sort",
}


def number(q, key, default, low, high, *, integer=False):
    value = q.get(key, [str(default)])[0]
    try:
        result = int(value) if integer else float(value)
    except ValueError as exc:
        raise ValueError(f"Invalid {key}") from exc
    if not low <= result <= high or not math.isfinite(result):
        raise ValueError(f"Invalid {key}: expected {low}–{high}")
    return result


def filter_conditions(q):
    """Apply a single set of filters to all aggregate queries."""
    lo = number(q, "min_mass", 2, 2, 110)
    hi = number(q, "max_mass", 110, 2, 110)
    if lo > hi:
        raise ValueError("Minimum mass must not exceed maximum mass")
    clauses = ["published_mass BETWEEN ? AND ?"]
    params = [lo, hi]
    for field in ("run_id", "event_id"):
        value = q.get(field, [""])[0]
        if value:
            clauses.append(f"{field} = ?")
            params.append(number(q, field, 0, 1, 2**63 - 1, integer=True))
    charge = q.get("charge", ["all"])[0]
    if charge not in {"all", "opposite", "same"}:
        raise ValueError("Invalid charge selection")
    if charge != "all":
        clauses.append("q1 = q2" if charge == "same" else "q1 <> q2")
    review = q.get("review", ["all"])[0]
    if review not in {"all", "flagged"}:
        raise ValueError("Invalid review selection")
    if review == "flagged":
        clauses.append("absolute_residual > 0.01")
    width = number(q, "width", 0.5, 0.1, 5)
    if width not in BIN_WIDTHS:
        raise ValueError("Unsupported bin width")
    page = number(q, "page", 0, 0, 100000, integer=True)
    sort_key = q.get("sort", ["residual"])[0]
    if sort_key not in {"residual", "event"}:
        raise ValueError("Invalid sort")
    order = (
        "absolute_residual DESC, run_id, event_id" if sort_key == "residual" else "run_id, event_id"
    )
    return " AND ".join(clauses), params, width, page, order


def query_records(con, query, params):
    result = con.execute(query, params)
    names = [column[0] for column in result.description]
    return [dict(zip(names, row, strict=True)) for row in result.fetchall()]


def aggregate_selection(con, condition, params, width):
    """Compute cohort aggregates once; page and sort do not affect them."""
    scoped = f"SELECT * FROM masses WHERE {condition}"
    stats = query_records(
        con,
        f"""SELECT count(*) AS events, count(DISTINCT run_id) AS runs,
            count(*) FILTER (WHERE absolute_residual>0.01) AS flagged,
            max(absolute_residual) AS max_residual,
            quantile_cont(absolute_residual,0.95) AS p95_residual,
            count(*) FILTER (WHERE absolute_residual <= 0.0001) AS band_1,
            count(*) FILTER (WHERE absolute_residual > 0.0001
                AND absolute_residual <= 0.001) AS band_2,
            count(*) FILTER (WHERE absolute_residual > 0.001
                AND absolute_residual <= 0.01) AS band_3,
            count(*) FILTER (WHERE absolute_residual > 0.01
                AND absolute_residual <= 0.1) AS band_4,
            count(*) FILTER (WHERE absolute_residual > 0.1) AS band_5
            FROM ({scoped})""",
        params,
    )[0]
    residual_bands = [stats.pop(f"band_{index}") for index in range(1, 6)]
    data = query_records(
        con,
        f"""WITH scoped AS ({scoped}),
        published AS (SELECT floor(published_mass/? )::INTEGER AS bin, count(*) AS n FROM scoped GROUP BY 1),
        computed AS (SELECT floor(recomputed_mass/? )::INTEGER AS bin, count(*) AS n FROM scoped GROUP BY 1)
        SELECT coalesce(p.bin,c.bin) AS bin, coalesce(p.n,0) AS published_count,
            coalesce(c.n,0) AS computed_count
        FROM published p FULL JOIN computed c USING (bin) ORDER BY 1""",
        [*params, width, width],
    )
    return stats, data, residual_bands


def explore(con, q, aggregate=None):
    condition, params, width, page, order = filter_conditions(q)
    # Fixed SQL fragments; values are bound parameters.
    scoped = f"SELECT * FROM masses WHERE {condition}"
    if aggregate is None:
        stats, data, residual_bands = aggregate_selection(con, condition, params, width)
    else:
        stats, data, residual_bands = aggregate(condition, tuple(params), width)
    # Clamp requested page instead of returning an empty page after filtering.
    pages = max(1, (stats["events"] + PAGE_SIZE - 1) // PAGE_SIZE)
    page = min(page, pages - 1)
    events = query_records(
        con,
        f"""SELECT row_id,run_id,event_id,published_mass,recomputed_mass,absolute_residual,
            type1,type2,q1,q2 FROM ({scoped}) ORDER BY {order} LIMIT ? OFFSET ?""",
        [*params, PAGE_SIZE, page * PAGE_SIZE],
    )
    return {
        "api_version": API_VERSION,
        "stats": stats,
        "histogram": data,
        "residual_bands": residual_bands,
        "width": width,
        "events": events,
        "page": page,
        "pages": pages,
    }


def event_detail(con, q):
    row_id = number(q, "row_id", 0, 1, 100000, integer=True)
    rows = query_records(
        con,
        """SELECT e.*,m.recomputed_mass,m.absolute_residual,m.mass_squared
        FROM events e JOIN masses m USING (row_id) WHERE e.row_id=?""",
        [row_id],
    )
    if not rows:
        return None
    return rows[0]


def make_handler(con, audit):
    """Expose read-only endpoints and exactly three static assets."""

    @lru_cache(maxsize=16)
    def aggregate(condition, params, width):
        return aggregate_selection(con, condition, params, width)

    static = {path: ((WEB / name).read_bytes(), mime) for path, (name, mime) in STATIC.items()}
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

    class Handler(BaseHTTPRequestHandler):
        # Bound slow local clients; keep the single DuckDB connection serialized.
        timeout = 5

        def trusted_request(self):
            port = self.server.server_port
            hosts = {f"127.0.0.1:{port}", f"localhost:{port}"}
            host = self.headers.get("Host", "")
            origin = self.headers.get("Origin")
            return (
                host in hosts
                and (origin is None or origin == f"http://{host}")
                and self.headers.get("Sec-Fetch-Site") != "cross-site"
            )

        def query(self, url, allowed):
            if len(url.query) > MAX_QUERY_LENGTH:
                raise ValueError("Query too long")
            q = parse_qs(url.query, max_num_fields=16, keep_blank_values=True)
            if set(q) - allowed or any(len(values) != 1 for values in q.values()):
                raise ValueError("Unknown or duplicate query parameters")
            return q

        def respond(self, status, payload, mime):
            self.send_response(status)
            self.send_header("Content-Type", mime)
            self.send_header("Content-Length", str(len(payload)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("Referrer-Policy", "no-referrer")
            self.send_header("Cross-Origin-Resource-Policy", "same-origin")
            self.send_header("X-Frame-Options", "DENY")
            self.send_header(
                "Content-Security-Policy",
                "default-src 'self'; object-src 'none'; frame-ancestors 'none'; base-uri 'none'; form-action 'self'",
            )
            self.end_headers()
            with suppress(BrokenPipeError, ConnectionResetError):
                self.wfile.write(payload)

        def json_response(self, status, value):
            self.respond(
                status,
                json.dumps(value, allow_nan=False).encode("utf-8"),
                "application/json; charset=utf-8",
            )

        def do_GET(self):  # noqa: N802 - stdlib handler API
            if not self.trusted_request():
                self.json_response(403, {"error": "Local requests only"})
                return
            try:
                url = urlsplit(self.path)
                if url.path in static:
                    payload, mime = static[url.path]
                    self.respond(200, payload, mime)
                elif url.path == "/api/meta":
                    self.json_response(200, metadata)
                elif url.path == "/api/explore":
                    self.json_response(200, explore(con, self.query(url, EXPLORE_KEYS), aggregate))
                elif url.path == "/api/event":
                    event = event_detail(con, self.query(url, {"row_id"}))
                    self.json_response(
                        200 if event else 404, event if event else {"error": "Event not found"}
                    )
                else:
                    self.json_response(404, {"error": "Not found"})
            except ValueError as exc:
                self.json_response(400, {"error": str(exc)})
            except Exception:
                logging.exception("Dashboard request failed")
                self.json_response(500, {"error": "Dashboard request failed; see terminal log"})

        def log_message(self, format, *args):  # noqa: A002 - stdlib handler API
            # Keep the local terminal quiet; browser errors remain visible in the UI.
            return

    Handler.aggregate_cache = staticmethod(aggregate)
    return Handler


def main():
    parser = argparse.ArgumentParser(description="ParticleLens interactive scientific workbench")
    parser.add_argument("--mode", choices=("cached", "sample"), default="cached")
    parser.add_argument("--port", type=int, default=8765)
    args = parser.parse_args()
    if not 1024 <= args.port <= 65535:
        parser.error("Port must be between 1024 and 65535")
    print("Validating pinned dataset and generating audit...", flush=True)
    data, meta = acquire(args.mode)
    audit = analyze(data, meta)
    if audit["status"] != "PASS":
        raise SystemExit("Scientific validation failed; dashboard will not start.")
    with stage(data) as con:
        rules = check_quality(con)
        if blocked(rules):
            raise SystemExit("Data-quality checks blocked the dashboard.")
        with HTTPServer(("127.0.0.1", args.port), make_handler(con, audit)) as server:
            print(f"ParticleLens ready: http://127.0.0.1:{args.port}", flush=True)
            print("Press Ctrl+C to stop.", flush=True)
            try:
                server.serve_forever()
            except KeyboardInterrupt:
                print("Stopped.")


if __name__ == "__main__":
    main()
