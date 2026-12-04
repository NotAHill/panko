"""Recording a lesson (media/record.py): the hub's start → stop → a lesson source with two tracks, the learner's never
clipped. The Mac's capture itself is faked: it needs macOS permissions a test can't grant."""
import shutil
import subprocess
import threading
import time

import pytest

pytest.importorskip("starlette")

from starlette.testclient import TestClient  # noqa: E402

from panko import hub, work  # noqa: E402
from panko.hub import api  # noqa: E402
from panko.hub.jobs import Jobs  # noqa: E402
from panko.media import record  # noqa: E402

TOKEN = "test-token"


class FakeRecorder:
    def __init__(self, folder, app="", mic="", max_minutes=240):
        self.folder, self.app, self.mic_used, self.seconds = folder, app, "Test Mic", 0.0
        self.done, self.ended = threading.Event(), ""

    def start(self):
        self.folder.mkdir(parents=True)
        self.seconds = 12.0

    def stop(self):
        for name in ("call", "me"):
            (self.folder / f"{name}.m4a").write_bytes(b"audio")
        self.done.set()
        return {"call": str(self.folder / "call.m4a"), "me": str(self.folder / "me.m4a"), "seconds": 754.0,
                "silent": ["me"], "mic": self.mic_used, "gaps": {}, "call_stops": [], "ended": self.ended}


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.delenv("PANKO_HOSTED", raising=False)
    monkeypatch.setattr(work, "WORK", tmp_path / "work")
    monkeypatch.setattr(work, "duration", lambda p: 754.0)
    monkeypatch.setattr(record, "missing", lambda: "")
    monkeypatch.setattr(record, "Recorder", FakeRecorder)
    monkeypatch.setattr(record, "folder_for", lambda when=None: tmp_path / "recordings" / "2026-12-03-1800")
    api._REC.clear()
    api.JOBS = Jobs()
    c = TestClient(hub.app(TOKEN), base_url="http://127.0.0.1:8770")
    c.get(f"/?t={TOKEN}", follow_redirects=False)
    c.headers["X-Panko"] = "1"
    yield c
    api._REC.clear()


def test_record_start_then_stop_adds_a_lesson(client):
    assert client.get("/api/record").json() == {"available": True, "why": "", "recording": False, "seconds": 0,
                                                "title": "", "app": "", "mic": "", "done": None}
    st = client.post("/api/record/start", json={"title": "At the market", "app": "Chrome"}).json()
    assert st["recording"] and st["app"] == "Chrome" and st["mic"] == "Test Mic" and st["seconds"] == 12
    assert client.post("/api/record/start", json={}).status_code == 400        # one at a time
    out = client.post("/api/record/stop", json={}).json()
    assert out["title"] == "At the market" and out["minutes"] == 12.6 and out["silent"] == ["me"]
    s = work.source(out["id"])
    assert s["type"] == "audio" and s["kind"] == "lesson" and s["learner"] == "me" and s["units"] == []
    assert [t["speaker"] for t in s["tracks"]] == ["teacher", "me"]
    assert s["tracks"][0]["path"].endswith("call.m4a") and s["tracks"][1]["path"].endswith("me.m4a")
    assert not client.get("/api/record").json()["recording"]
    assert client.post("/api/record/stop", json={}).status_code == 400


def test_record_gets_its_own_id_each_time(client, tmp_path):
    from datetime import datetime
    when = datetime(2026, 12, 3, 18, 0)
    ids = []
    for i in range(2):
        folder = tmp_path / f"r{i}"
        folder.mkdir()
        for name in ("call", "me"):
            (folder / f"{name}.m4a").write_bytes(b"audio")
        ids.append(record.add_as_source({"call": str(folder / "call.m4a"), "me": str(folder / "me.m4a")}, when)["id"])
    assert ids == ["lesson-2026-12-03-1800", "lesson-2026-12-03-1800-2"]
    assert work.source(ids[0])["title"] == "Lesson 2026-12-03 18:00"


def test_not_on_the_server(client, monkeypatch):
    monkeypatch.setenv("PANKO_HOSTED", "1")
    st = client.get("/api/record").json()
    assert not st["available"] and "your own Panko" in st["why"]
    assert client.post("/api/record/start", json={}).status_code == 403


def test_a_recording_that_stops_itself_is_saved_and_added(client):
    client.post("/api/record/start", json={"title": "Long one"})
    r = api._REC["rec"]
    r.ended = "the disk is almost full"
    r.done.set()
    for _ in range(100):
        st = client.get("/api/record").json()
        if not st["recording"]:
            break
        time.sleep(0.02)
    assert not st["recording"] and st["done"]["ended"] == "the disk is almost full"
    assert work.source(st["done"]["id"])["title"] == "Long one"


@pytest.mark.skipif(not shutil.which("ffmpeg"), reason="needs ffmpeg")
def test_gaps_become_silence_so_the_tracks_stay_in_line(tmp_path):
    f = tmp_path / "call.m4a"
    subprocess.run(["ffmpeg", "-loglevel", "error", "-f", "lavfi", "-i", "sine=frequency=440:duration=4", "-c:a", "aac",
                    str(f)], check=True)
    record.pad_gaps(f, [(1.0, 2.5), (3.0, 1.0)])      # 2.5 s missing after 1 s of file, 1 s more after 3 s
    secs = float(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0",
                                 str(f)], capture_output=True, text=True).stdout)
    assert 7.3 < secs < 7.7
    quiet = subprocess.run(["ffmpeg", "-hide_banner", "-nostats", "-i", str(f), "-af", "silencedetect=d=0.5",
                            "-f", "null", "-"], capture_output=True, text=True).stderr
    starts = [round(float(x.split("silence_start:")[1])) for x in quiet.splitlines() if "silence_start:" in x]
    assert starts == [1, 6] or starts == [1, 5]       # 1 s of tone, 2.5 s quiet, 2 s of tone, 1 s quiet (5.5 s)
