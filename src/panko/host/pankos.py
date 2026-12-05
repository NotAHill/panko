"""Each user's own Panko: a `panko hub --socket` process with PANKO_HOME set to their folder, started when they
arrive and stopped after it has been idle a while (never while one of its jobs runs).

Layout under the front door's data folder:
    users/<id>/      the user's Panko folder (config, .env, store, media)
    run/<id>.sock    their hub's socket (the folder is open to the front door only)
    logs/<id>.log    what their Panko printed
A process gets a small environment of its own: never the front door's, only what a Panko needs plus the server's
shared settings (`PASS_ENV`, `PANKO_DEFAULT_*`)."""
from __future__ import annotations

import asyncio
import json
import os
import secrets
import signal
import socket
import subprocess
import sys
import time
from dataclasses import dataclass, field
from pathlib import Path

# from the front door's own environment into each user's Panko: the server's tools and its shared photo keys
PASS_ENV = ("PATH", "LANG", "LC_ALL", "TZ", "PANKO_CAMEL_PYTHON", "CAMELTOOLS_DATA", "SSL_CERT_FILE", "PANKO_DEMO_URL")
SHARED_PREFIX = "PANKO_DEFAULT_"
DEMO_FILE = "demo.mp4"          # a demo video the front door serves itself, in its data folder
VIDEOS_DIR = "videos"           # the walkthrough videos (help.VIDEOS), when the front door serves them itself


def has_videos(data: Path) -> bool:
    from panko import help
    return bool(help.VIDEOS) and (data / VIDEOS_DIR / f"{help.VIDEOS[0]['id']}.mp4").is_file()
START_TIMEOUT = 30


@dataclass
class Running:
    proc: subprocess.Popen
    sock: Path
    secret: str
    started: float = field(default_factory=time.time)
    used: float = field(default_factory=time.time)


class Pankos:
    def __init__(self, data: Path, *, idle_minutes: float = 20, quota_gb: float = 5, upload_mb: float = 500,
                 base_url: str = "", notify=None, pool_url: str = ""):
        self.data = Path(data)
        self.notify = notify            # notify(kind, text, uid, detail): the front door's Watch.note
        self.base_url = base_url
        self.pool_url = pool_url        # the front door's picture pool, asked with the Panko's own secret
        self.idle = idle_minutes * 60
        self.quota_gb, self.upload_mb = quota_gb, upload_mb
        self.running: dict[str, Running] = {}
        self._locks: dict[str, asyncio.Lock] = {}
        for d, mode in (("users", 0o700), ("run", 0o700), ("logs", 0o700)):
            (self.data / d).mkdir(parents=True, exist_ok=True)
            os.chmod(self.data / d, mode)

    def home(self, uid: str) -> Path:
        return self.data / "users" / uid

    def sock(self, uid: str) -> Path:
        return self.data / "run" / f"{uid}.sock"

    def env(self, uid: str, secret: str, quota_gb: float | None) -> dict:
        env = {k: os.environ[k] for k in PASS_ENV if os.environ.get(k)}
        env.update({k: v for k, v in os.environ.items() if k.startswith(SHARED_PREFIX) and v})
        env.update({"HOME": str(self.home(uid)), "PANKO_HOME": str(self.home(uid)), "PANKO_HOSTED": "1",
                    "PANKO_FRONT_SECRET": secret, "PANKO_QUOTA_GB": str(quota_gb or self.quota_gb),
                    "PANKO_UPLOAD_MB": str(self.upload_mb), "PYTHONUNBUFFERED": "1"})
        if self.base_url:     # its setup page shows the address to connect Claude to (<site>/mcp)
            env["PANKO_HOST_URL"] = self.base_url
        if self.pool_url:
            env["PANKO_POOL_URL"] = self.pool_url
        if (self.data / DEMO_FILE).is_file():    # the front door's own demo video wins (its help page links to it)
            env["PANKO_DEMO_URL"] = "/host/" + DEMO_FILE
        if has_videos(self.data):                # and its videos, for each Panko's help page
            env["PANKO_VIDEOS_URL"] = f"/host/{VIDEOS_DIR}/"
        return env

    def alive(self, uid: str) -> Running | None:
        r = self.running.get(uid)
        if r and r.proc.poll() is None:
            return r
        if r:             # it stopped by itself: stop() forgets a Panko before stopping it
            self.running.pop(uid, None)
            self._tell("crash", f"a Panko stopped by itself (exit code {r.proc.returncode})", uid)
        return None

    def _tell(self, kind: str, text: str, uid: str) -> None:
        if self.notify:
            from panko.host.watch import log_tail
            try:
                self.notify(kind, text, uid, log_tail(self.data / "logs" / f"{uid}.log"))
            except Exception as e:  # noqa: BLE001  noting it must never break serving
                print(f"notify: {e}", file=sys.stderr)

    async def ensure(self, uid: str, quota_gb: float | None = None) -> Running:
        """The user's Panko, started if it isn't running. Waits until its socket answers."""
        lock = self._locks.setdefault(uid, asyncio.Lock())
        async with lock:
            r = self.alive(uid)
            if r:
                r.used = time.time()
                return r
            home, sock = self.home(uid), self.sock(uid)
            home.mkdir(parents=True, exist_ok=True)
            os.chmod(home, 0o700)
            secret = secrets.token_urlsafe(32)
            log = open(self.data / "logs" / f"{uid}.log", "ab")    # noqa: SIM115  the process keeps it
            proc = subprocess.Popen([sys.executable, "-m", "panko", "hub", "--socket", str(sock)], cwd=home,
                                    env=self.env(uid, secret, quota_gb), stdout=log, stderr=subprocess.STDOUT,
                                    stdin=subprocess.DEVNULL, start_new_session=True)
            log.close()
            deadline = time.time() + START_TIMEOUT
            while time.time() < deadline:
                if proc.poll() is not None:
                    self._tell("start-failed", f"a Panko stopped while starting (exit code {proc.returncode})", uid)
                    raise RuntimeError(f"your Panko stopped while starting (see logs/{uid}.log on the server)")
                if _answers(sock):
                    r = Running(proc, sock, secret)
                    self.running[uid] = r
                    return r
                await asyncio.sleep(0.1)
            _stop(proc)
            self._tell("start-failed", f"a Panko took longer than {START_TIMEOUT} s to start", uid)
            raise RuntimeError("your Panko took too long to start: try again in a minute")

    async def busy(self, uid: str) -> bool:
        """True while one of the user's jobs is queued or running (a read, a sync): it isn't stopped then."""
        r = self.alive(uid)
        if not r:
            return False
        import httpx
        try:
            async with httpx.AsyncClient(transport=httpx.AsyncHTTPTransport(uds=str(r.sock)), timeout=5) as c:
                jobs = (await c.get("http://panko/api/jobs", headers={"X-Panko-Front": r.secret})).json()
        except Exception:  # noqa: BLE001  a Panko that doesn't answer isn't doing a job for anyone
            return False
        rows = jobs.get("jobs", jobs) if isinstance(jobs, dict) else jobs
        return any(j.get("status") in ("queued", "running") for j in rows if isinstance(j, dict))

    async def reap(self) -> list[str]:
        """Stop the Pankos idle for longer than the limit (and notice any that stopped by themselves). Returns who
        was stopped."""
        stopped = []
        for uid in list(self.running):
            r = self.alive(uid)
            if r and time.time() - r.used > self.idle:
                if await self.busy(uid):
                    r.used = time.time()
                    continue
                self.stop(uid)
                stopped.append(uid)
        return stopped

    async def reaper(self, every: float = 60):
        while True:
            await asyncio.sleep(every)
            try:
                await self.reap()
            except Exception as e:  # noqa: BLE001  the reaper must keep going
                print(f"reaper: {e}", file=sys.stderr)

    def stop(self, uid: str) -> None:
        r = self.running.pop(uid, None)
        if r:
            _stop(r.proc)
        self.sock(uid).unlink(missing_ok=True)

    def stop_all(self) -> None:
        for uid in list(self.running):
            self.stop(uid)

    # ---- jobs across restarts (each Panko keeps its jobs in data/work/jobs.json)
    def jobs_on(self, uid: str) -> list[dict]:
        """The user's queued or running jobs as their Panko last saved them."""
        try:
            rows = json.loads((self.home(uid) / "data" / "work" / "jobs.json").read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return []
        return [j for j in rows if isinstance(j, dict) and j.get("status") in ("queued", "running")]

    def working(self) -> dict[str, list[dict]]:
        """{user id: jobs} for the Pankos running a job right now (their socket answers: a Panko that stopped
        without saving isn't working, whatever its file says)."""
        users = self.data / "users"
        return {d.name: js for d in sorted(users.iterdir()) if d.is_dir()
                and (js := self.jobs_on(d.name)) and _answers(self.sock(d.name))} if users.exists() else {}

    async def wake(self, store) -> list[str]:
        """At start: start the Pankos whose jobs a restart cut off, so the free ones carry on without waiting for
        their user to come back (paid ones wait for a click on the jobs page)."""
        woken = []
        for u in store.users():
            if u["disabled"] or not self.jobs_on(u["id"]) or self.alive(u["id"]):
                continue
            try:
                await self.ensure(u["id"], u["quota_gb"])
                woken.append(u["id"])
            except Exception as e:  # noqa: BLE001  one that can't start doesn't stop the others
                print(f"wake {u['id']}: {e}", file=sys.stderr)
        return woken


def _answers(sock: Path) -> bool:
    if not sock.exists():
        return False
    s = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    try:
        s.connect(str(sock))
        return True
    except OSError:
        return False
    finally:
        s.close()


def _stop(proc: subprocess.Popen, wait: float = 10) -> None:
    if proc.poll() is not None:
        return
    try:
        os.killpg(proc.pid, signal.SIGTERM)
        proc.wait(wait)
    except (subprocess.TimeoutExpired, ProcessLookupError, PermissionError):
        try:
            os.killpg(proc.pid, signal.SIGKILL)
        except (ProcessLookupError, PermissionError):
            pass
        proc.wait(5)
