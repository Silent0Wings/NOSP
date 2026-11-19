"""Server contract on a fixture repo (plan Stage 3 Item 2): the real server.py in a
child process, fake .bat "examples", no real executable or flow runs."""
import json
import socket
import subprocess
import sys
import tempfile
import time
import unittest
import urllib.error
import urllib.request
from pathlib import Path

import _fixture as F

H = {"X-NOSP-Viewer": "1", "Content-Type": "application/json"}


def free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def pid_alive(pid: int) -> bool:
    out = subprocess.run(["tasklist", "/FI", f"PID eq {pid}", "/NH"], capture_output=True, text=True).stdout
    return str(pid) in out


@unittest.skipUnless(sys.platform == "win32", "Windows process-group / taskkill contract")
class ServerContract(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.repo = F.make_repo(Path(cls.tmp.name) / "repo")
        cls.port = free_port()
        cls.base = f"http://127.0.0.1:{cls.port}"
        cls.proc = subprocess.Popen([sys.executable, str(F.VIEWER / "server.py"), "--no-browser", "--port",
                                     str(cls.port), "--repo", str(cls.repo), "--decisions",
                                     str(Path(cls.tmp.name) / "decisions.json")],
                                    stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                    creationflags=subprocess.CREATE_NEW_PROCESS_GROUP)
        deadline = time.time() + 20
        while time.time() < deadline:
            try:
                urllib.request.urlopen(cls.base + "/api/sources", timeout=1)
                return
            except OSError:
                time.sleep(0.2)
        raise RuntimeError("viewer server did not start")

    @classmethod
    def tearDownClass(cls):
        subprocess.run(["taskkill", "/T", "/F", "/PID", str(cls.proc.pid)], capture_output=True)
        cls.proc.wait(timeout=20)
        cls.tmp.cleanup()

    def get(self, path):
        with urllib.request.urlopen(self.base + path, timeout=10) as r:
            return json.loads(r.read().decode("utf-8"))

    def post(self, path, body, headers=H):
        req = urllib.request.Request(self.base + path, data=json.dumps(body).encode(), headers=headers, method="POST")
        try:
            with urllib.request.urlopen(req, timeout=10) as r:
                return r.status, json.loads(r.read().decode("utf-8"))
        except urllib.error.HTTPError as e:
            return e.code, json.loads(e.read().decode("utf-8") or "{}")

    def wait_job(self, job_id, timeout=30):
        deadline = time.time() + timeout
        while time.time() < deadline:
            j = [x for x in self.get("/api/jobs") if x["id"] == job_id][0]
            if j["state"] not in ("queued", "running"):
                return j
            time.sleep(0.2)
        raise AssertionError(f"job {job_id} did not finish")

    def test_items_and_security(self):
        items = {i["key"]: i for i in self.get("/api/items")["items"]}
        self.assertEqual(len(items), 3 + 5)
        self.assertEqual(items["playground:01_pass"]["status"], "good")
        self.assertEqual(self.post("/api/run", {"key": "step:fake_verify", "action": "verify"}, headers={"Content-Type": "application/json"})[0], 403)
        self.assertEqual(self.post("/api/run", {"key": "step:fake_verify", "action": "verify"},
                                   headers={**H, "Origin": "http://evil.example"})[0], 403)
        self.assertEqual(self.post("/api/run", {"key": "step:nope", "action": "verify"})[0], 404)
        self.assertEqual(self.post("/api/run", {"key": "step:fake_verify", "action": "rm -rf"})[0], 400)
        self.assertEqual(self.post("/api/run", {"key": "playground:01_pass", "action": "run_full"})[0], 409)
        with self.assertRaises(urllib.error.HTTPError) as cm:
            urllib.request.urlopen(self.base + "/file?path=" + urllib.request.quote(str(self.repo / "playground/01_pass/run_all.bat")))
        self.assertEqual(cm.exception.code, 403)

    def test_verify_job_turns_item_good_and_decision_goes_stale(self):
        code, r = self.post("/api/run", {"key": "step:fake_verify", "action": "verify", "argv": ["calc.exe"]})
        self.assertEqual(code, 200)
        j = self.wait_job(r["job_id"])
        self.assertEqual((j["state"], j["exit_code"]), ("done", 0))
        d = self.get("/api/items/step:fake_verify")
        self.assertEqual(d["result"]["status"], "good")
        self.assertEqual(d["result"]["metrics"]["checks"], 6)
        code, rec = self.post("/api/decisions", {"key": "step:fake_verify", "decision": "keep", "note": "ok",
                                                 "fingerprint": "client-lie"})
        self.assertEqual(code, 200)
        self.assertNotEqual(rec["fingerprint"], "client-lie")
        self.assertFalse(self.get("/api/items/step:fake_verify")["stale"])
        time.sleep(0.05)
        exe = self.repo / "build/examples/x/fake_verify.bat"
        exe.write_text(exe.read_text(encoding="utf-8") + "rem touched\r\n", encoding="utf-8")
        self.assertTrue(self.get("/api/items/step:fake_verify")["stale"])

    def test_cancel_leaves_no_child(self):
        code, r = self.post("/api/run", {"key": "step:fake_sleep", "action": "verify"})
        self.assertEqual(code, 200)
        deadline = time.time() + 10
        while [x for x in self.get("/api/jobs") if x["id"] == r["job_id"]][0]["state"] != "running":
            self.assertLess(time.time(), deadline)
            time.sleep(0.1)
        # A slow CI runner can take seconds to reach ping inside the batch file. Cancel either way:
        # a job left running blocks the queue for the other tests and locks the temp repo.
        pings = ""
        deadline = time.time() + 15
        while "PING.EXE" not in pings.upper() and time.time() < deadline:
            pings = subprocess.run(["tasklist", "/FI", "IMAGENAME eq PING.EXE", "/NH"], capture_output=True, text=True).stdout
            time.sleep(0.2)
        state = [x for x in self.get("/api/jobs") if x["id"] == r["job_id"]][0]
        self.post(f"/api/jobs/{r['job_id']}/cancel", {})
        self.assertIn("PING.EXE", pings.upper(), f"job state: {state}")
        j = self.wait_job(r["job_id"])
        self.assertEqual(j["state"], "cancelled")
        time.sleep(0.5)
        exitf = self.repo / "build/viewer_runs/fake_sleep/verify.log.exit"
        self.assertEqual(exitf.read_text(encoding="utf-8").strip(), "cancelled")
        self.assertEqual(self.get("/api/items/step:fake_sleep")["result"]["status"], "error")


if __name__ == "__main__":
    unittest.main()
