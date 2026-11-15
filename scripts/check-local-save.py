#!/usr/bin/env python3
"""Public loopback contract against a real independently restarted service."""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request
import uuid

launcher = Path(sys.argv[1]).resolve() if len(sys.argv) > 1 else Path("client-service/build/install/client-service/bin/client-service").resolve()
with tempfile.TemporaryDirectory(prefix="idea-capture-local-save-") as tmp:
    state = Path(tmp)
    env = dict(os.environ, IDEA_CAPTURE_STATE_DIR=tmp, TZ="Pacific/Kiritimati")
    env.pop("IDEA_CAPTURE_BACKEND_URL", None)  # Local-only fixture must never deliver to an inherited endpoint.
    process = None
    candidates = {}
    def start():
        global process
        process = subprocess.Popen([str(launcher), "--service"], env=env, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
        for _ in range(200):
            if process.poll() is not None:
                raise AssertionError(process.stderr.read().decode())
            try:
                discovery = json.loads((state / "service.json").read_text())
                status, _ = request("GET", "/v1/queue", discovery=discovery)
                if status != 200: raise ConnectionError("discovery did not authenticate")
                return discovery
            except (OSError, ValueError, urllib.error.URLError):
                time.sleep(.05)
        raise AssertionError("service did not publish working discovery")
    def stop():
        process.terminate()
        process.wait(timeout=10)
        process.stderr.close()
    def request(method, route, body=None, discovery=None, token=True, origin=None):
        d = discovery or current
        headers = {"Content-Type": "application/json"}
        if token: headers["Authorization"] = "Bearer " + d["token"]
        if origin: headers["Origin"] = origin
        if method == "PUT" and body is not None:
            body = dict(body)
            candidate = candidates.setdefault(route, {"captureId": str(uuid.uuid4()), "capturedAt": "2026-11-15T18:19:20.123+14:00"})
            body.update(candidate)
        data = None if body is None else json.dumps(body, ensure_ascii=False).encode()
        req = urllib.request.Request(f"http://127.0.0.1:{d['port']}{route}", data=data, headers=headers, method=method)
        try:
            with urllib.request.urlopen(req, timeout=5) as result:
                return result.status, json.load(result)
        except urllib.error.HTTPError as error:
            return error.code, json.load(error)
    try:
        current = start()
        assert state.stat().st_mode & 0o777 == 0o700
        assert (state / "service.json").stat().st_mode & 0o777 == 0o600
        assert request("GET", "/v1/queue", token=False)[0] == 403
        assert request("GET", "/v1/queue", origin="https://untrusted.invalid")[0] == 403
        competitor = subprocess.run([str(launcher), "--service"], env=env, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, timeout=5)
        assert competitor.returncode != 0
        assert json.loads((state / "service.json").read_text()) == current
        print("PASS A09: competing process cannot replace sole queue owner; discovery is private and authenticated")
        before = request("GET", "/v1/queue")[1]
        assert request("PUT", "/v1/submissions/" + str(uuid.uuid4()), {"version": 1, "comment": " \n\t"})[0] == 400
        assert request("GET", "/v1/queue")[1] == before
        print("PASS A02: blank comment rejected without adding a capture")
        text = "  Точная мысль 🐈\nsecond line\n  "
        submission = str(uuid.uuid4())
        status, saved = request("PUT", "/v1/submissions/" + submission, {"version": 1, "comment": text})
        assert status == 200, (status, saved)
        assert "comment" not in saved
        queued = request("GET", "/v1/queue")[1][0]
        assert queued["capture"]["comment"] == text
        assert queued["state"] == "waiting"
        assert saved["capturedAt"].endswith("+14:00"), saved
        assert saved["localDate"] == saved["capturedAt"][:10]
        assert saved["utcOffset"] == "+14:00"
        assert request("GET", "/v1/queue")[1] == [queued]
        assert request("PUT", "/v1/submissions/" + submission, {"version": 1, "comment": text}) == (200, saved)
        assert request("PUT", "/v1/submissions/" + submission, {"version": 1, "comment": "changed"})[0] == 409
        assert request("GET", "/v1/queue")[1] == [queued]
        print("PASS A05/A06: same submission replays prior result; changed body cannot overwrite")
        stop()
        current = start()
        assert request("GET", "/v1/submissions/" + submission) == (200, saved)
        assert request("GET", "/v1/queue")[1] == [queued]
        repeated = request("PUT", "/v1/submissions/" + str(uuid.uuid4()), {"version": 1, "comment": text})
        assert repeated[0] == 200
        assert repeated[1]["captureId"] != saved["captureId"]
        assert request("GET", "/v1/queue")[1][1]["capture"]["comment"] == text
        assert len(request("GET", "/v1/queue")[1]) == 2
        assert request("PUT", "/v1/submissions/" + str(uuid.uuid4()), {"version": 99, "comment": "new"})[0] == 400
        assert len(request("GET", "/v1/queue")[1]) == 2
        print("PASS A04/A05: literal comment, permanent identity/time and waiting queue survive real process restart; deliberate identical save creates another capture")
    finally:
        if process is not None and process.poll() is None: stop()
