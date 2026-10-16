"""
NOSP review viewer server (plan_example_review_viewer.md Stage 2 Item 1).

  scripts\\viewer.bat [--port N] [--no-browser]

Binds 127.0.0.1 only. Every state-changing route is POST with the header
`X-NOSP-Viewer: 1` and a same-origin check; a run names {key, action} only and
the command line comes from the source adapter, never from the client; /file
serves only paths under the sources' allowed roots. Stdlib only.
"""
from __future__ import annotations

import argparse
import atexit
import json
import mimetypes
import sys
import threading
import urllib.parse
import webbrowser
from dataclasses import asdict, is_dataclass
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Dict, List, Optional, Tuple

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

import decisions  # noqa: E402
import interpret  # noqa: E402
import jobs  # noqa: E402
import sources  # noqa: E402

HEADER = "X-NOSP-Viewer"


# -- security helpers (pure, unit-tested) -------------------------------------------------

def post_allowed(headers, own_origin: str) -> Tuple[bool, str]:
    if headers.get(HEADER) != "1":
        return False, f"missing {HEADER}: 1 header"
    origin = headers.get("Origin")
    if origin is not None and origin != own_origin:
        return False, f"foreign origin {origin!r}"
    return True, ""


def resolve_file(query: str, repo: Path, roots: List[Path]) -> Optional[Path]:
    """The resolved path when it lies under an allowed root (or IS an allowed
    file), else None. Symlinks and '..' are resolved before the check."""
    q = urllib.parse.unquote(query or "")
    if not q:
        return None
    p = Path(q)
    try:
        p = (p if p.is_absolute() else repo / p).resolve()
    except (OSError, RuntimeError):
        return None
    for r in roots:
        rr = r.resolve()
        if p == rr or (rr.is_dir() and p.is_relative_to(rr)):
            return p
    return None


def _jsonable(o):
    if is_dataclass(o):
        return {k: _jsonable(v) for k, v in asdict(o).items()}
    if isinstance(o, Path):
        return str(o)
    if isinstance(o, dict):
        return {k: _jsonable(v) for k, v in o.items()}
    if isinstance(o, (list, tuple)):
        return [_jsonable(v) for v in o]
    return o


# -- application ---------------------------------------------------------------------------

class App:
    def __init__(self, repo: Path, decisions_path: Path):
        self.repo = repo
        self.registry = sources.load_all(repo)
        self.store = decisions.Store(decisions_path)
        self.queue = jobs.JobQueue()

    def _items(self) -> Tuple[List[Tuple[object, "sources.Item"]], List[dict]]:
        found, errors = [], []
        for src in self.registry:
            try:
                for it in src.discover():
                    found.append((src, it))
            except Exception as exc:  # noqa: BLE001 -- one broken source never hides the others
                errors.append({"id": src.id, "label": src.label, "error": str(exc)})
        return found, errors

    def find(self, key: str):
        for src, it in self._items()[0]:
            if it.key == key:
                return src, it
        return None, None

    def roots(self) -> List[Path]:
        out = []
        for src in self.registry:
            try:
                out += src.allowed_roots()
            except Exception:  # noqa: BLE001
                pass
        return out

    def summary_row(self, src, it) -> dict:
        try:
            res = src.collect(it)
        except Exception as exc:  # noqa: BLE001
            res = sources.Result(status="error", why=f"collect failed: {exc}")
        acts = src.actions(it)
        fp = src.fingerprint(it)
        rec = self.store.get(it.key)
        words = interpret.interpret(res, acts[0].label if acts else "")
        return {"key": it.key, "source": src.id, "title": it.title, "group": it.group, "summary": it.summary,
                "order": it.order, "status": res.status, "headline": words["headline"], "colour": words["colour"],
                "variant": res.variant, "decision": rec["decision"] if rec else None,
                "stale": self.store.stale(rec, fp), "actions": _jsonable(acts)}

    def items(self) -> dict:
        found, errors = self._items()
        rows = [self.summary_row(s, i) for s, i in found]
        rows.sort(key=lambda r: (r["source"], r["group"], r["order"], r["key"]))
        keys = {r["key"] for r in rows}
        orphans = [{"key": k, **v} for k, v in sorted(self.store.all().items()) if k not in keys]
        return {"items": rows, "source_errors": errors, "orphaned_decisions": orphans}

    def detail(self, key: str) -> Optional[dict]:
        src, it = self.find(key)
        if src is None:
            return None
        res = src.collect(it)
        acts = src.actions(it)
        fp = src.fingerprint(it)
        rec = self.store.get(key)
        words = interpret.interpret(res, acts[0].label if acts else "")
        return {"key": key, "title": it.title, "summary": it.summary, "group": it.group,
                "result": _jsonable(res), **words, "actions": _jsonable(acts), "decision": rec,
                "fingerprint": fp, "stale": self.store.stale(rec, fp)}


def make_handler(app: App, own_origin: str):
    static = HERE / "static"

    class Handler(BaseHTTPRequestHandler):
        server_version = "NOSPViewer/1"

        def log_message(self, fmt, *args):  # quiet
            pass

        def _send(self, code: int, body, ctype: str = "application/json; charset=utf-8"):
            data = body if isinstance(body, bytes) else (
                json.dumps(_jsonable(body), indent=None, default=str).encode("utf-8")
                if not isinstance(body, str) else body.encode("utf-8"))
            self.send_response(code)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(data)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(data)

        def _json_body(self) -> dict:
            n = int(self.headers.get("Content-Length") or 0)
            if n <= 0:
                return {}
            try:
                return json.loads(self.rfile.read(n).decode("utf-8"))
            except ValueError:
                return {}

        # -- GET -------------------------------------------------------------------------
        def do_GET(self):
            u = urllib.parse.urlparse(self.path)
            path = u.path
            qs = urllib.parse.parse_qs(u.query)
            if path in ("/", "/index.html"):
                return self._send(200, (static / "index.html").read_bytes(), "text/html; charset=utf-8")
            if path == "/api/sources":
                return self._send(200, [{"id": s.id, "label": s.label, "error": getattr(s, "error", None)}
                                        for s in app.registry])
            if path == "/api/items":
                return self._send(200, app.items())
            if path.startswith("/api/items/"):
                d = app.detail(urllib.parse.unquote(path[len("/api/items/"):]))
                return self._send(200, d) if d else self._send(404, {"error": "unknown key"})
            if path == "/api/jobs":
                return self._send(200, app.queue.list())
            if path.startswith("/api/jobs/") and path.endswith("/stream"):
                return self._stream(path[len("/api/jobs/"):-len("/stream")])
            if path == "/api/decisions/export":
                fmt = (qs.get("fmt") or ["md"])[0]
                rows = [{"key": r["key"], "title": r["title"], "stale": r["stale"]} for r in app.items()["items"]]
                text = app.store.export("csv" if fmt == "csv" else "md", rows)
                return self._send(200, text, "text/csv; charset=utf-8" if fmt == "csv" else "text/markdown; charset=utf-8")
            if path == "/file":
                p = resolve_file((qs.get("path") or [""])[0], app.repo, app.roots())
                if p is None:
                    return self._send(403, {"error": "outside the allowed roots"})
                if not p.is_file():
                    return self._send(404, {"error": "missing"})
                ctype = mimetypes.guess_type(p.name)[0] or "text/plain"
                if ctype.startswith("text/") or p.suffix in (".md", ".log", ".csv", ".json"):
                    ctype = ("text/plain" if p.suffix in (".md", ".log") else ctype) + "; charset=utf-8"
                return self._send(200, p.read_bytes(), ctype)
            return self._send(404, {"error": "not found"})

        def _stream(self, job_id: str):
            try:
                job = app.queue.get(int(job_id))
            except ValueError:
                job = None
            if job is None:
                return self._send(404, {"error": "unknown job"})
            self.send_response(200)
            self.send_header("Content-Type", "text/event-stream; charset=utf-8")
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            q = app.queue.subscribe(job)
            try:
                while True:
                    kind, payload = q.get()
                    data = json.dumps(payload) if kind == "done" else json.dumps(payload)
                    self.wfile.write(f"event: {kind}\ndata: {data}\n\n".encode("utf-8"))
                    self.wfile.flush()
                    if kind == "done":
                        return
            except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError):
                return

        # -- POST ------------------------------------------------------------------------
        def do_POST(self):
            ok, why = post_allowed(self.headers, own_origin)
            if not ok:
                return self._send(403, {"error": why})
            path = urllib.parse.urlparse(self.path).path
            body = self._json_body()
            if path == "/api/run":
                src, it = app.find(str(body.get("key", "")))
                if src is None:
                    return self._send(404, {"error": "unknown key"})
                acts = {a.id: a for a in src.actions(it)}
                act = acts.get(str(body.get("action", "")))
                if act is None:
                    return self._send(400, {"error": "unknown action for this item"})
                if act.needs_confirm and body.get("confirm") is not True:
                    return self._send(409, {"error": "this action needs confirm: true", "est_seconds": act.est_seconds})
                if act.id == "load":
                    return self._send(200, {"reloaded": True})
                spec = src.command(it, act.id)  # argv comes from the adapter only
                if not act.queued:
                    return self._send(200, {"pid": app.queue.launch_detached(it.key, spec)})
                return self._send(200, {"job_id": app.queue.submit(it.key, act.id, spec).id})
            if path.startswith("/api/jobs/") and path.endswith("/cancel"):
                jid = path[len("/api/jobs/"):-len("/cancel")]
                try:
                    return self._send(200, {"state": app.queue.cancel(jid if jid.startswith("live-") else int(jid))})
                except (KeyError, ValueError):
                    return self._send(404, {"error": "unknown job"})
            if path == "/api/decisions":
                key = str(body.get("key", ""))
                src, it = app.find(key)
                if src is None:
                    return self._send(404, {"error": "unknown key"})
                d = body.get("decision")
                if d is None:
                    app.store.clear(key)
                    return self._send(200, {"key": key, "decision": None})
                if d not in ("keep", "omit"):
                    return self._send(400, {"error": "decision must be keep, omit or null"})
                res = src.collect(it)
                rec = app.store.set(key, d, str(body.get("note") or ""), src.fingerprint(it), res.status)
                return self._send(200, {"key": key, **rec})
            return self._send(404, {"error": "not found"})

    return Handler


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="NOSP review viewer")
    ap.add_argument("--port", type=int, default=8130)
    ap.add_argument("--no-browser", action="store_true")
    ap.add_argument("--repo", type=Path, help=argparse.SUPPRESS)        # tests: a fixture repo root
    ap.add_argument("--decisions", type=Path, help=argparse.SUPPRESS)   # tests: a temp decisions file
    a = ap.parse_args(argv)
    repo = (a.repo or HERE.parents[1]).resolve()
    try:
        app = App(repo, a.decisions or HERE / "decisions.json")
    except decisions.DecisionsError as exc:
        print(f"viewer: {exc}", file=sys.stderr)
        return 1
    origin = f"http://127.0.0.1:{a.port}"
    try:
        srv = ThreadingHTTPServer(("127.0.0.1", a.port), make_handler(app, origin))
    except OSError as exc:
        print(f"viewer: port {a.port} unavailable ({exc}); try --port N", file=sys.stderr)
        return 1
    srv.daemon_threads = True
    atexit.register(app.queue.kill_all)
    counts = []
    for s in app.registry:
        try:
            counts.append(f"{s.id}={len(s.discover())}")
        except Exception:  # noqa: BLE001
            counts.append(f"{s.id}=unavailable")
    print(f"NOSP viewer on {origin}/ (sources: {', '.join(counts)})", flush=True)
    if not a.no_browser:
        threading.Timer(0.3, lambda: webbrowser.open(origin + "/")).start()
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        app.queue.kill_all()
        srv.server_close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
