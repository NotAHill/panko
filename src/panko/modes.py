"""Which way the model's work gets done: chat mode (the learner's own Claude, through `panko mcp`) or API mode (Panko
calls the model itself: with a key, paid; or on the learner's Claude plan through Claude Code, or a model on this
computer, at no cost here: `paid_by`). Both can be available at once; the hub shows each one's state.

Chat mode can't be detected from here (Claude starts the server when it wants it), so the MCP server notes the time
of each tool call in `data/work/chat.json`; "connected" means a call in the last few minutes.
"""
from __future__ import annotations

import json
import time
from datetime import UTC, datetime

from panko import work

RECENT = 15 * 60        # seconds: a tool call this recent counts as connected
_last_write = 0.0


def _path():
    return work.WORK / "chat.json"


def mark_chat(tool: str) -> None:
    """Note a chat-mode tool call (at most every 20 s, so busy sessions don't write constantly). Never fails."""
    global _last_write
    now = time.time()
    if now - _last_write < 20:
        return
    try:
        p = _path()
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(json.dumps({"last": datetime.now(UTC).isoformat(timespec="seconds"), "tool": tool}), encoding="utf-8")
        _last_write = now
    except OSError:
        pass


def chat() -> dict:
    """{"last": ISO time or "", "ago": seconds or None, "active": bool}."""
    try:
        d = json.loads(_path().read_text(encoding="utf-8"))
        ago = int((datetime.now(UTC) - datetime.fromisoformat(d["last"])).total_seconds())
        return {"last": d["last"], "ago": ago, "active": ago < RECENT}
    except (OSError, ValueError, KeyError):
        return {"last": "", "ago": None, "active": False}


def api() -> dict:
    """{"ready": bool, "provider": name, "model": model, "paid_by": "" or who pays}: whether Panko can run the model's
    steps itself here, and whether they cost anything (`paid_by` empty = per token, priced first)."""
    try:
        from panko import providers
        chain = providers.chain("llm")
    except Exception:  # a provider that can't load means API mode isn't ready
        chain = []
    if not chain:
        return {"ready": False, "provider": "", "model": "", "paid_by": ""}
    p = chain[0]
    return {"ready": True, "provider": p.name, "model": getattr(p, "model", ""), "paid_by": getattr(p, "paid_by", "")}


def plan() -> dict:
    """Your Claude plan as Panko's model (`claude-code` first in `[llm] chain`): whether it can be, and whether it is.
    {"available", "on", "installed", "logged_in", "detail", "model"}. Never on a server."""
    from panko import providers
    from panko.config import hosted, settings
    if hosted():
        return {"available": False, "on": False, "installed": False, "logged_in": False, "model": "",
                "detail": "not on a server: a Claude plan belongs to one person"}
    p = providers.get("llm", "claude-code")
    st = p.status()
    chain = settings().get("llm", {}).get("chain", [])
    return {"available": st["logged_in"], "on": bool(chain) and chain[0] == "claude-code", **st, "model": p.model}


def use_plan(on: bool) -> dict:
    """Put `claude-code` first in `[llm] chain` (in config/hub.toml), or take it out again. Returns `plan()`."""
    from panko.config import save_choices, settings
    chain = [c for c in settings().get("llm", {}).get("chain", []) if c != "claude-code"]
    if on:
        st = plan()
        if not st["available"]:
            raise ValueError(st["detail"])
        chain = ["claude-code", *chain]
    save_choices("llm", {"chain": chain})
    return plan()


def state() -> dict:
    return {"chat": chat(), "api": api()}
