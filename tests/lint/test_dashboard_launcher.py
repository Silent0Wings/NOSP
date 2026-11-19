"""
Launcher contract + hardening for scripts/dashboard/dashboard_server.ps1
(audit_20261006-182259: W1 launcher test, B5 security fix).

    python tests/lint/test_dashboard_launcher.py <repo_root>

Starts the real server on a free localhost port, then asserts:
  * GET /manifest -> 200 JSON; GET / -> 200; no Access-Control-* header anywhere;
  * GET /launch -> 405 (side effects need POST);
  * POST /launch without 'X-NOSP-Launch: 1' -> 403;
  * POST /launch with a foreign Origin -> 403;
  * POST /launch of an unknown app -> 404 naming examples_manifest.json;
  * non-allowlisted args (--snapshot-dir <path>) -> 400; unpaired args -> 400;
  * a same-origin dry run resolves the manifest row: category path, existing exe,
    cwd = repo root, args forwarded exactly;
  * GET /ideas -> 200 JSON, one row per playground/NN_* folder, `diagram` true exactly
    when doc/repport/diagrams/<id>.png exists, no Access-Control-* header;
  * GET /diagram?idea=<id> -> 200 image/png with the file's bytes; a path-like or
    missing idea -> 400; an unknown idea -> 404.
Exit 0 = all pass, 1 = any failure, 2 = the server never came up.
"""

from __future__ import annotations

import json
import re
import socket
import subprocess
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path


def free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def request(url: str, method: str = "GET", headers: dict | None = None):
    data = b"" if method == "POST" else None  # http.sys needs a Content-Length on POST
    req = urllib.request.Request(url, data=data, method=method, headers=headers or {})
    try:
        with urllib.request.urlopen(req, timeout=10) as r:
            return r.status, dict(r.headers), r.read().decode("utf-8", "replace")
    except urllib.error.HTTPError as e:
        return e.code, dict(e.headers), e.read().decode("utf-8", "replace")
    except OSError:  # timeout or refused: status 0 fails that one check instead of aborting the rest
        return 0, {}, ""


def request_bytes(url: str):
    try:
        with urllib.request.urlopen(url, timeout=10) as r:
            return r.status, dict(r.headers), r.read()
    except urllib.error.HTTPError as e:
        return e.code, dict(e.headers), e.read()
    except OSError:
        return 0, {}, b""


def main() -> int:
    repo = Path(sys.argv[1] if len(sys.argv) > 1 else Path(__file__).resolve().parents[2]).resolve()
    port = free_port()
    base = f"http://127.0.0.1:{port}"
    server = subprocess.Popen(
        ["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File",
         str(repo / "scripts" / "dashboard" / "dashboard_server.ps1"), "-Port", str(port), "-NoBrowser"],
        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    failures: list[str] = []
    try:
        for _ in range(60):
            try:
                if request(base + "/manifest")[0] == 200:
                    break
            except OSError:
                pass
            time.sleep(0.5)
        else:
            print("dashboard server did not come up", file=sys.stderr)
            return 2

        def check(name: str, ok: bool, detail: str = "") -> None:
            print(f"{'PASS' if ok else 'FAIL'}  {name}{(': ' + detail) if detail else ''}")
            if not ok:
                failures.append(name)

        launch = base + "/launch?app="
        target = "nosp_example_framework_selftest"
        hdr = {"X-NOSP-Launch": "1"}

        st, h, body = request(base + "/manifest")
        check("manifest_200_json", st == 200 and json.loads(body).get("version") == 1)
        check("no_cors_on_manifest", not any(k.lower().startswith("access-control") for k in h))
        st, h, _ = request(base + "/")
        check("dashboard_page_200", st == 200)
        check("no_cors_on_page", not any(k.lower().startswith("access-control") for k in h))

        folders = sorted(p.name for p in (repo / "playground").iterdir()
                         if p.is_dir() and re.fullmatch(r"[0-9]{2}_[a-z0-9_]+", p.name))
        diagrams = repo / "doc" / "repport" / "diagrams"
        st, h, body = request(base + "/ideas")
        ideas = json.loads(body).get("ideas", []) if st == 200 else []
        check("ideas_200_json", st == 200 and isinstance(ideas, list), f"{st}")
        check("no_cors_on_ideas", not any(k.lower().startswith("access-control") for k in h))
        check("ideas_one_row_per_folder", [r.get("id") for r in ideas] == folders,
              f"{len(ideas)} rows vs {len(folders)} folders")
        check("ideas_diagram_flag_matches_disk",
              all(r.get("diagram") is (diagrams / f"{r.get('id')}.png").is_file() for r in ideas))
        with_png = [f for f in folders if (diagrams / f"{f}.png").is_file()]
        if with_png:
            st, h, raw = request_bytes(base + "/diagram?idea=" + with_png[0])
            check("diagram_200_png", st == 200 and h.get("Content-Type", "").startswith("image/png")
                  and raw == (diagrams / f"{with_png[0]}.png").read_bytes(), f"{st}")
        check("diagram_missing_idea_400", request_bytes(base + "/diagram")[0] == 400)
        check("diagram_path_idea_400", request_bytes(base + "/diagram?idea=..%5C..%5CCMakeLists.txt")[0] == 400)
        check("diagram_unknown_idea_404", request_bytes(base + "/diagram?idea=99_no_such_idea")[0] == 404)

        check("get_launch_405", request(launch + target + "&dryRun=1")[0] == 405)
        check("post_without_header_403", request(launch + target + "&dryRun=1", "POST")[0] == 403)
        check("foreign_origin_403",
              request(launch + target + "&dryRun=1", "POST",
                      {**hdr, "Origin": "https://evil.example"})[0] == 403)
        st, _, body = request(launch + "does_not_exist", "POST", hdr)
        check("unknown_app_404", st == 404 and "examples_manifest.json" in body, f"{st}")
        st, _, body = request(launch + target + "&dryRun=1&args=--snapshot-dir%20C:/x", "POST", hdr)
        check("non_allowlisted_args_400", st == 400 and "--snapshot-dir" in body, f"{st}")
        check("unpaired_args_400",
              request(launch + target + "&dryRun=1&args=--smoke", "POST", hdr)[0] == 400)

        st, _, body = request(launch + target + "&dryRun=1&args=--smoke%205", "POST",
                              {**hdr, "Origin": f"http://127.0.0.1:{port}"})
        ok = st == 200
        payload = json.loads(body) if ok else {}
        check("same_origin_dry_run_200", ok, f"{st}")
        if ok:
            check("dry_run_category_path",
                  payload.get("rel_path") == f"examples/render_engine/{target}.exe", payload.get("rel_path", ""))
            check("dry_run_exe_exists", payload.get("exists") is True and Path(payload["path"]).is_file())
            check("dry_run_cwd_repo_root", Path(payload.get("working_directory", "")).resolve() == repo)
            check("dry_run_args_forwarded", payload.get("args") == ["--smoke", "5"], str(payload.get("args")))
    finally:
        server.kill()
        try:
            server.wait(timeout=10)
        except subprocess.TimeoutExpired:
            pass

    print(f"dashboard_launcher: {len(failures)} failure(s)")
    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main())
