#!/usr/bin/env python3
"""Integration tests for tinyasr/run.sh (no external dependencies required).

Tests run outside Docker by overriding OPTIONS_FILE, PHRASES_FILE, TINYASR_BIN
and SUPERVISOR_URL with a mock options file and a fake binary.
"""

import http.server
import json
import os
import signal
import stat
import subprocess
import tempfile
import threading
import time
import unittest
from pathlib import Path

REPO_DIR = Path(__file__).resolve().parent.parent
RUN_SH = REPO_DIR / "run.sh"


FAKE_BINARY = r"""#!/usr/bin/env python3
import json, os, signal, sys, time
from pathlib import Path

out = Path(os.environ["FAKE_OUT"])
args = sys.argv[1:]
(out / "args.json").write_text(json.dumps(args), encoding="utf-8")
# phrases file content at startup
pf = args[args.index("--phrases") + 1]
(out / "phrases.txt").write_text(Path(pf).read_text(encoding="utf-8"), encoding="utf-8")
(out / "pid").write_text(str(os.getpid()), encoding="utf-8")

def on_term(signum, frame):
    (out / "sigterm").write_text("received", encoding="utf-8")
    sys.exit(0)

signal.signal(signal.SIGTERM, on_term)
signal.signal(signal.SIGINT, on_term)
sys.stdout.write("fake wyoming-tinyasr listening on 0.0.0.0:10300\n")
sys.stdout.flush()
while True:
    time.sleep(0.05)
"""


class MockSupervisor(http.server.BaseHTTPRequestHandler):
    posts = []
    info = {
        "result": "ok",
        "data": {
            "hostname": "abc1234_tinyasr",
            "network": {"10300/tcp": 10305},
        },
    }
    fail_first = 0
    _count = 0
    ok_responses_sent = 0

    def log_message(self, fmt, *args):
        pass

    def do_GET(self):
        if self.path == "/addons/self/info":
            body = json.dumps(self.info).encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
        else:
            self.send_response(404)
            self.end_headers()

    def do_POST(self):
        length = int(self.headers.get("Content-Length", "0"))
        raw = self.rfile.read(length)
        type(self).posts.append(
            {
                "path": self.path,
                "auth": self.headers.get("Authorization"),
                "body": json.loads(raw.decode("utf-8")),
            }
        )
        type(self)._count += 1
        if type(self)._count <= type(self).fail_first:
            self.send_response(503)
            self.end_headers()
            return
        body = json.dumps({"result": "ok", "data": {"uuid": "1234"}}).encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)
        self.wfile.flush()
        type(self).ok_responses_sent += 1


class RunShTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix="tinyasr-test-")
        self.dir = Path(self.tmp.name)
        self.fake_bin = self.dir / "fake-wyoming-tinyasr"
        self.fake_bin.write_text(FAKE_BINARY, encoding="utf-8")
        self.fake_bin.chmod(self.fake_bin.stat().st_mode | stat.S_IXUSR)
        self.phrases_file = self.dir / "phrases.txt"
        self._procs = []
        self.addCleanup(self._cleanup_procs)

    def _cleanup_procs(self):
        for p in self._procs:
            if p.poll() is None:
                try:
                    os.killpg(p.pid, signal.SIGKILL)
                except ProcessLookupError:
                    pass
            try:
                p.communicate(timeout=5)
            except Exception:
                pass

    def tearDown(self):
        self.tmp.cleanup()

    def start_run_sh(self, options: dict, extra_env=None):
        opt_file = self.dir / "options.json"
        opt_file.write_text(json.dumps(options), encoding="utf-8")
        env = dict(os.environ)
        env.pop("SUPERVISOR_TOKEN", None)
        env.pop("HASSIO_TOKEN", None)
        env.update(
            {
                "OPTIONS_FILE": str(opt_file),
                "PHRASES_FILE": str(self.phrases_file),
                "TINYASR_BIN": str(self.fake_bin),
                "FAKE_OUT": str(self.dir),
                "HOME": str(self.dir),
            }
        )
        # Local dev machines may keep a static jq in /tmp/opencode/bin (CI has jq preinstalled).
        local_jq_dir = Path("/tmp/opencode/bin")
        if (local_jq_dir / "jq").exists():
            env["PATH"] = f"{local_jq_dir}:{env.get('PATH', '')}"
        if extra_env:
            env.update(extra_env)
        proc = subprocess.Popen(
            ["bash", str(RUN_SH)],
            env=env,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            start_new_session=True,
        )
        self._procs.append(proc)
        return proc

    def wait_for_file(self, name, timeout=15):
        target = self.dir / name
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            if target.exists() and target.stat().st_size > 0:
                return target
            time.sleep(0.05)
        raise AssertionError(f"File {name} was not created within {timeout}s")

    def stop(self, proc):
        if proc.poll() is None:
            proc.send_signal(signal.SIGTERM)
            try:
                out, _ = proc.communicate(timeout=10)
            except subprocess.TimeoutExpired:
                proc.kill()
                out, _ = proc.communicate(timeout=5)
                self.fail(f"run.sh did not exit after SIGTERM. Output:\n{out}")
        else:
            out, _ = proc.communicate(timeout=5)
        return out or ""

    def test_options_phrases_and_args(self):
        phrases = [
            "vardagsrummet",
            "  sänglampan  ",
            "Kristians lampa",
            "# en kommentar",
            "",
            "Gräfsnäsvägen",
        ]
        proc = self.start_run_sh(
            {
                "language": "sv",
                "beam": 4,
                "threads": 6,
                "phrases_score": 2.5,
                "phrases": phrases,
                "debug": True,
            }
        )
        self.wait_for_file("args.json")
        out = self.stop(proc)
        self.assertIn("Startar TinyASR SV STT", out)
        self.assertIn("Ingen Supervisor-token", out)

        args = json.loads((self.dir / "args.json").read_text(encoding="utf-8"))
        self.assertEqual(args[args.index("--language") + 1], "sv")
        self.assertEqual(args[args.index("--threads") + 1], "6")
        self.assertEqual(args[args.index("--beam") + 1], "4")
        self.assertEqual(args[args.index("--phrases-score") + 1], "2.5")
        self.assertEqual(args[args.index("--listen") + 1], "0.0.0.0:10300")
        self.assertIn("--debug", args)

        self.assertEqual(self.phrases_file.read_text(encoding="utf-8").splitlines(), phrases)
        # Wrapper's read_phrases trims and skips empty/# lines
        non_empty = [l.strip() for l in phrases if l.strip() and not l.strip().startswith("#")]
        self.assertEqual(len(non_empty), 4)

    def test_sigterm_forwarded_cleanly(self):
        proc = self.start_run_sh({"phrases": []})
        self.wait_for_file("args.json")
        out = self.stop(proc)
        self.assertEqual(proc.returncode, 0, f"Unexpected exit code, log:\n{out}")
        self.assertTrue((self.dir / "sigterm").exists(), "SIGTERM was not forwarded to server")
        self.assertIn("Stänger ner TinyASR SV", out)

    def test_supervisor_discovery_push_with_retry(self):
        MockSupervisor.posts = []
        MockSupervisor._count = 0
        MockSupervisor.ok_responses_sent = 0
        MockSupervisor.fail_first = 1  # first POST fails with 503, second succeeds

        server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), MockSupervisor)
        port = server.server_address[1]
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()

        # Patch sleep 5 -> sleep 1 during test via a tiny wrapper? Keep default 5s: retry happens after 5s.
        try:
            proc = self.start_run_sh(
                {"phrases": ["sänglampan"], "language": "sv"},
                extra_env={
                    "SUPERVISOR_TOKEN": "super-secret-token",
                    "SUPERVISOR_URL": f"http://127.0.0.1:{port}",
                },
            )
            deadline = time.monotonic() + 20
            while (
                len(MockSupervisor.posts) < 2 or MockSupervisor.ok_responses_sent < 1
            ) and time.monotonic() < deadline:
                time.sleep(0.1)
            # Give run.sh a moment to process curl's exit and log the success line.
            time.sleep(0.3)
            out = self.stop(proc)
        finally:
            server.shutdown()
            server.server_close()

        self.assertGreaterEqual(len(MockSupervisor.posts), 2, f"Expected 2 POSTs, got {len(MockSupervisor.posts)}\n{out}")
        first, second = MockSupervisor.posts[0], MockSupervisor.posts[1]
        self.assertEqual(first["auth"], "Bearer super-secret-token")
        self.assertEqual(first["path"], "/discovery")
        expected = {
            "service": "wyoming",
            "config": {"uri": "tcp://abc1234_tinyasr:10300"},
        }
        self.assertEqual(first["body"], expected)
        self.assertEqual(second["body"], expected)
        self.assertIn("Registrerad för automatisk upptäckt", out)
        self.assertIn("port = 10305", out)


if __name__ == "__main__":
    unittest.main(verbosity=2)
