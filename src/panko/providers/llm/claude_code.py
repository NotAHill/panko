"""Claude on the learner's own Claude plan (Pro, Max, Team), through the Claude Code command line they installed
and signed in to themselves: `claude -p`, one request per run of the command, no API key and nothing spent here.

Each request runs `claude` headless with Panko's prompt as the whole system prompt, no tools, no MCP servers, none of
the learner's own Claude Code customisations (`--safe-mode`) and nothing saved, in an empty folder. The schema goes
in `--json-schema`, so the answer comes back already checked. Pages and photos go in as image blocks on stdin
(`--input-format stream-json`).

What it can't do: batches (there is no half price on a plan), counting tokens before a run, a max_tokens limit. The
plan's own usage limits apply instead: when Claude Code reports one, the run stops like an API run out of credits.

Only on your own computer: on a server (`PANKO_HOSTED`) it is never ready, since a plan belongs to one person.
Anthropic doesn't let third-party apps offer sign-in with a Claude account, so Panko never signs anyone in: it runs
the `claude` you installed, as you.
"""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import tempfile
import time

from panko.providers import register
from panko.providers.base import LLM, Answer, Ask

# environment variables that would send the request somewhere other than your plan (an API key in Panko's .env
# would bill the API instead), or tie the run to a Claude Code session Panko happens to be started from
_KEEP = ("CLAUDE_CONFIG_DIR",)
_login: dict[str, tuple[float, dict]] = {}     # command → (when checked, `claude auth status`)
LOGIN_TTL = 300


def clean_env() -> dict:
    return {k: v for k, v in os.environ.items()
            if k in _KEEP or not (k.startswith(("CLAUDE", "ANTHROPIC_")))}


@register("llm", "claude-code")
class ClaudeCode(LLM):
    family = "claude"
    paid_by = "your Claude plan"

    def __init__(self, cfg: dict):
        super().__init__(cfg)
        self.model = cfg.get("model", "claude-opus-5-5")
        self.command = cfg.get("command", "claude")
        self.workers = int(cfg.get("workers", 3))
        self.timeout = int(cfg.get("timeout", 900))

    # readiness -------------------------------------------------------------------------------------------------

    def path(self) -> str | None:
        return shutil.which(self.command)

    def status(self) -> dict:
        """{"installed", "logged_in", "method", "detail"}; the sign-in check is cached for a few minutes."""
        from panko.config import hosted
        if hosted():
            return {"installed": False, "logged_in": False, "method": "",
                    "detail": "not on a server: a Claude plan belongs to one person"}
        exe = self.path()
        if not exe:
            return {"installed": False, "logged_in": False, "method": "",
                    "detail": "Claude Code isn't installed (or `claude` isn't on the PATH)"}
        now = time.time()
        hit = _login.get(exe)
        if not hit or now - hit[0] > LOGIN_TTL:
            try:
                r = subprocess.run([exe, "auth", "status"], capture_output=True, text=True, encoding="utf-8", timeout=20,
                                   env=clean_env())
                st = json.loads(r.stdout or "{}")
            except (OSError, subprocess.SubprocessError, ValueError):
                st = {}
            _login[exe] = hit = (now, st)
        st = hit[1]
        method = str(st.get("authMethod") or "")
        ok = bool(st.get("loggedIn")) and "api" not in method.lower()      # an API key would bill the API
        return {"installed": True, "logged_in": ok, "method": method,
                "detail": "signed in to your Claude account" if ok else
                "not signed in with a Claude account: run `claude` once and sign in, or `claude setup-token`"}

    def ready(self) -> bool:
        return self.status()["logged_in"]

    # one request -----------------------------------------------------------------------------------------------

    def argv(self, a: Ask) -> list[str]:
        cmd = [self.path() or self.command, "-p", "--verbose", "--output-format", "stream-json",
               "--input-format", "stream-json", "--model", self.model, "--system-prompt", a.system,
               "--tools", "", "--strict-mcp-config", "--safe-mode", "--no-session-persistence",
               "--permission-prompts", "none"]
        effort = a.effort or self.cfg.get("effort")
        if effort:
            cmd += ["--effort", effort]
        if a.schema:
            cmd += ["--json-schema", json.dumps(a.schema, ensure_ascii=False)]
        return cmd

    def message(self, a: Ask) -> str:
        """The user turn as one stream-json line: the same content blocks the API takes."""
        from panko.providers.llm.claude import content_blocks
        msg = {"role": "user", "content": content_blocks(a.parts)}
        return json.dumps({"type": "user", "message": msg}, ensure_ascii=False) + "\n"

    def ask(self, a: Ask) -> Answer:
        try:
            with tempfile.TemporaryDirectory(prefix="panko-claude-") as cwd:
                r = subprocess.run(self.argv(a), input=self.message(a), capture_output=True, text=True, encoding="utf-8",
                                   timeout=self.timeout, cwd=cwd, env=clean_env())
        except subprocess.TimeoutExpired:
            return Answer(id=a.id, model=self.model, error=f"no answer from Claude Code within {self.timeout} s")
        except OSError as e:
            return Answer(id=a.id, model=self.model, error=f"can't run {self.command}: {e}")
        return self.parse(a, r.stdout, r.stderr, r.returncode)

    def parse(self, a: Ask, stdout: str, stderr: str = "", code: int = 0) -> Answer:
        from panko.providers.llm import OutOfCredits
        result, limit = None, {}
        for line in stdout.splitlines():
            try:
                ev = json.loads(line)
            except ValueError:
                continue
            if ev.get("type") == "result":
                result = ev
            elif ev.get("type") == "rate_limit_event":
                limit = ev.get("rate_limit_info") or {}
        if limit.get("status") == "rejected":
            raise OutOfCredits(f"Claude plan: usage limit reached{_resets(limit)}; run it again then")
        if result is None:
            msg = (stderr or stdout).strip().splitlines()
            return Answer(id=a.id, model=self.model,
                          error=f"Claude Code stopped (exit {code}): {msg[-1][:300] if msg else 'no output'}")
        u = result.get("usage") or {}
        usage = {"input": u.get("input_tokens", 0), "output": u.get("output_tokens", 0),
                 "cache_read": u.get("cache_read_input_tokens", 0), "cache_write": u.get("cache_creation_input_tokens", 0)}
        model = next(iter(result.get("modelUsage") or {}), self.model)
        ans = Answer(id=a.id, model=model, usage=usage, cost=0.0)
        text = result.get("result") or ""
        if result.get("is_error") or result.get("subtype") != "success":
            if "limit" in text.lower() and ("usage" in text.lower() or "rate" in text.lower()):
                raise OutOfCredits(f"Claude plan: {text[:200]}")
            ans.error = f"Claude Code: {text[:300] or result.get('subtype', 'error')}"
            return ans
        if result.get("stop_reason") == "max_tokens":
            ans.error = "cut off: the answer was too long; split the input"
            return ans
        if a.schema:
            data = result.get("structured_output")
            if data is None:
                try:
                    data = json.loads(text)
                except ValueError as e:
                    ans.error = f"bad JSON: {e}"
                    return ans
            ans.data = data
        else:
            ans.data = text
        return ans


def _resets(info: dict) -> str:
    at = info.get("resetsAt")
    return f" until {time.strftime('%H:%M', time.localtime(at))}" if at else ""
