"""The LLM runner with a fake model: cache, budget, usage log, batches, out-of-credits; and Claude's request body."""
import json

import pytest

from panko import llm
from panko.providers.base import LLM, Answer, Ask
from panko.providers.llm import OutOfCredits, cost


class Fake(LLM):
    name, model = "fake", "claude-opus-5-5"

    def __init__(self, fail=(), broke_after=None):
        super().__init__({})
        self.calls, self.fail, self.broke_after, self.batches = [], set(fail), broke_after, {}

    def ask(self, a):
        if self.broke_after is not None and len(self.calls) >= self.broke_after:
            raise OutOfCredits("no credits")
        self.calls.append(a.id)
        if a.id in self.fail:
            return Answer(id=a.id, model=self.model, error="refused", usage={"input": 10, "output": 0})
        u = {"input": 1000, "output": 500}
        return Answer(id=a.id, model=self.model, data={"echo": a.parts[0]}, usage=u, cost=cost(self.model, u))

    def count_tokens(self, a):
        return 1000

    def batch_submit(self, asks):
        bid = f"b{len(self.batches)}"
        self.batches[bid] = asks
        return bid

    def batch_status(self, bid):
        return {"done": True, "status": "ended", "counts": {}}

    def batch_results(self, bid):
        return [Answer(id=a.id, model=self.model, data={"echo": a.parts[0]}, usage={"input": 1000, "output": 500},
                       cost=cost(self.model, {"input": 1000, "output": 500}, batch=True), batch=True)
                for a in self.batches[bid]]


@pytest.fixture(autouse=True)
def tmp_root(tmp_path, monkeypatch):
    monkeypatch.setattr(llm, "_root", lambda: tmp_path)
    return tmp_path


def asks(n):
    return [Ask(id=f"a{i}", system="task", parts=[f"item {i}"]) for i in range(n)]


def test_run_caches_and_logs(tmp_root):
    f = Fake()
    out = llm.run("t", asks(3), llm=f, quiet=True)
    assert [out[f"a{i}"].data for i in range(3)] == [{"echo": f"item {i}"} for i in range(3)]
    assert out["a0"].cost == pytest.approx((1000 * 4 + 500 * 20) / 1e6)
    again = llm.run("t", asks(4), llm=f, quiet=True)          # only the new one is asked
    assert f.calls.count("a0") == 1 and f.calls.count("a3") == 1 and len(again) == 4
    assert len((tmp_root / "data" / "llm-usage.jsonl").read_text().splitlines()) == 4
    assert llm.usage()["answers"] == 4


def test_failed_answers_are_not_cached(tmp_root):
    f = Fake(fail={"a1"})
    out = llm.run("t", asks(2), llm=f, quiet=True)
    assert out["a1"].error and not out["a0"].error
    llm.run("t", asks(2), llm=f, quiet=True)
    assert f.calls.count("a1") == 2 and f.calls.count("a0") == 1


def test_budget_stops_before_spending():
    f = Fake()
    with pytest.raises(llm.BudgetExceeded):
        llm.run("t", asks(100), llm=f, budget=0.10, expect_out=1500, quiet=True)
    assert f.calls == []


def test_out_of_credits_stops_the_run():
    f = Fake(broke_after=2)
    out = llm.run("t", asks(6), llm=f, workers=1, quiet=True)
    assert len(f.calls) == 2
    assert sum(1 for a in out.values() if a.error) == 4


def test_batch_then_collect_then_rerun_is_free(tmp_root):
    f = Fake()
    assert llm.run("t", asks(3), llm=f, batch=True, quiet=True) == {}
    rec = json.loads((tmp_root / "data" / "llm-batches.json").read_text())
    assert list(rec) == ["b0"]
    rep = llm.collect(llm=f)
    assert rep["b0"]["saved"] == 3
    out = llm.run("t", asks(3), llm=f, quiet=True)
    assert f.calls == [] and out["a2"].batch and out["a2"].cost == pytest.approx((1000 * 4 + 500 * 20) / 2e6)


def test_cache_key_follows_file_contents(tmp_path):
    img = tmp_path / "p.png"
    img.write_bytes(b"one")
    f = Fake()
    k1 = llm.key(f, Ask(id="x", system="s", parts=[{"image": img}]))
    img.write_bytes(b"two")
    assert llm.key(f, Ask(id="x", system="s", parts=[{"image": img}])) != k1


def test_claude_request_body(tmp_path):
    from panko.providers.llm.claude import Claude
    img = tmp_path / "page.png"
    img.write_bytes(b"\x89PNG")
    c = Claude({"model": "claude-opus-5-5", "effort": "medium"})
    schema = {"type": "object", "properties": {"w": {"type": "string"}}, "required": ["w"], "additionalProperties": False}
    b = c.params(Ask(id="1", system="Extract.", parts=["Page 3", {"image": img}], schema=schema, effort="high"))
    assert b["system"][0]["cache_control"] == {"type": "ephemeral"}
    assert b["output_config"] == {"effort": "high", "format": {"type": "json_schema", "schema": schema}}
    assert [x["type"] for x in b["messages"][0]["content"]] == ["text", "image"]
    assert b["messages"][0]["content"][1]["source"]["media_type"] == "image/png"


def test_task_model_override(monkeypatch):
    from panko import config
    from panko.providers.llm.claude import Claude
    real = config.settings()
    fake = {**real, "llm": {**real.get("llm", {}), "tasks": {"extract": "claude-haiku-5-5"}}}
    monkeypatch.setattr(config, "settings", lambda: fake)
    monkeypatch.setattr("panko.providers.chain", lambda cap: [Claude({"model": "claude-opus-5-5", "effort": "medium"})])
    assert llm.provider(task="extract").model == "claude-haiku-5-5"
    assert llm.provider(task="extract").cfg["effort"] == "medium"
    assert llm.provider(task="check").model == "claude-opus-5-5"


# ---- providers that aren't paid per token: your Claude plan (claude-code), a model on this computer -----------------

class Plan(Fake):
    name, paid_by, workers = "plan", "your Claude plan", 2

    def ask(self, a):
        ans = super().ask(a)
        ans.cost = 0.0
        return ans


def test_a_plan_run_is_cached_free_and_never_held_to_a_budget(tmp_root):
    p = Plan()
    out = llm.run("extract", asks(3), llm=p, budget=0.0001, quiet=True)
    assert all(not a.error and a.cost == 0 for a in out.values()) and len(p.calls) == 3
    llm.run("extract", asks(3), llm=p, budget=0, quiet=True)
    assert len(p.calls) == 3                                            # the second run came from the cache
    with pytest.raises(ValueError, match="no batches"):
        llm.run("extract", asks(4), llm=p, batch=True, quiet=True)


def test_a_plan_estimate_shows_who_pays_not_a_price():
    est = llm.estimate(Plan(), asks(4), 1000)
    assert est["usd"] == 0 and est["usd_batch"] is None and est["paid_by"] == "your Claude plan"
    assert "paid_by" not in llm.estimate(Fake(), asks(4), 1000)


def test_task_model_override_reaches_claude_code(monkeypatch):
    from panko import config
    from panko.providers.llm.claude_code import ClaudeCode
    real = config.settings()
    monkeypatch.setattr(config, "settings", lambda: {**real, "llm": {**real.get("llm", {}),
                                                                      "tasks": {"examples": "claude-haiku-5-5"}}})
    monkeypatch.setattr("panko.providers.chain", lambda cap: [ClaudeCode({"model": "claude-opus-5-5"})])
    p = llm.provider(task="examples")
    assert p.name == "claude-code" and p.model == "claude-haiku-5-5"


def stream(*events):
    return "\n".join(json.dumps(e) for e in events) + "\n"


RESULT = {"type": "result", "subtype": "success", "is_error": False, "result": '{"w": "lma"}',
          "structured_output": {"w": "lma"}, "stop_reason": "tool_use",
          "usage": {"input_tokens": 12, "output_tokens": 30, "cache_read_input_tokens": 5,
                    "cache_creation_input_tokens": 1700},
          "modelUsage": {"claude-opus-5-5": {"costUSD": 0.04}}, "total_cost_usd": 0.04}
SCHEMA = {"type": "object", "properties": {"w": {"type": "string"}}, "required": ["w"], "additionalProperties": False}


def test_claude_code_request(tmp_path):
    """Headless, with Panko's prompt as the whole system prompt, nothing of the learner's Claude Code loaded, the
    schema checked by Claude Code, and pages going in as the same image blocks the API takes."""
    from panko.providers.llm.claude_code import ClaudeCode
    img = tmp_path / "page.png"
    img.write_bytes(b"\x89PNG")
    c = ClaudeCode({"model": "claude-opus-5-5", "effort": "medium"})
    a = Ask(id="1", system="Extract.", parts=["Page 3", {"image": img}], schema=SCHEMA)
    cmd = c.argv(a)
    for flag in ("-p", "--safe-mode", "--strict-mcp-config", "--no-session-persistence"):
        assert flag in cmd
    assert cmd[cmd.index("--system-prompt") + 1] == "Extract."
    assert cmd[cmd.index("--tools") + 1] == "" and cmd[cmd.index("--effort") + 1] == "medium"
    assert json.loads(cmd[cmd.index("--json-schema") + 1]) == SCHEMA
    msg = json.loads(c.message(a))
    assert msg["type"] == "user" and [b["type"] for b in msg["message"]["content"]] == ["text", "image"]


def test_claude_code_answers():
    from panko.providers.llm.claude_code import ClaudeCode
    c, a = ClaudeCode({}), Ask(id="1", system="s", parts=["x"], schema=SCHEMA)
    ans = c.parse(a, stream({"type": "system", "subtype": "init"}, RESULT))
    assert ans.data == {"w": "lma"} and ans.cost == 0 and ans.model == "claude-opus-5-5"
    assert ans.usage == {"input": 12, "output": 30, "cache_read": 5, "cache_write": 1700}
    bad = c.parse(a, stream({**RESULT, "subtype": "error_during_execution", "is_error": True, "result": "boom"}))
    assert "boom" in bad.error and bad.data is None
    assert "exit 1" in c.parse(a, "", "error: unknown option '--safe-mode'", 1).error
    with pytest.raises(OutOfCredits, match="usage limit"):
        c.parse(a, stream({"type": "rate_limit_event", "rate_limit_info": {"status": "rejected", "resetsAt": 1796304000}},
                          {**RESULT, "is_error": True, "subtype": "error_during_execution"}))


def test_claude_code_runs_your_claude_without_an_api_key(tmp_path, monkeypatch):
    """A stand-in `claude` on the PATH: Panko's .env key never reaches it (it would bill the API instead of the
    plan), nor the variables of a Claude Code session Panko was started from; its config folder does."""
    from panko.providers.llm import claude_code
    fake = tmp_path / "claude"
    seen = tmp_path / "env.txt"
    fake.write_text("#!/bin/sh\n"
                    f"env > {seen}\n"
                    'if [ "$1" = auth ]; then echo \'{"loggedIn": true, "authMethod": "claude.ai"}\'; exit 0; fi\n'
                    "cat > /dev/null\n"
                    f"echo '{json.dumps(RESULT)}'\n")
    fake.chmod(0o755)
    monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-should-not-pass")
    monkeypatch.setenv("CLAUDECODE", "1")
    monkeypatch.setenv("CLAUDE_CONFIG_DIR", str(tmp_path / "cfg"))
    monkeypatch.setenv("PANKO_HOSTED", "")
    monkeypatch.setattr(claude_code, "_login", {})
    c = claude_code.ClaudeCode({"command": str(fake)})
    assert c.ready()
    ans = c.ask(Ask(id="1", system="s", parts=["x"], schema=SCHEMA))
    assert ans.data == {"w": "lma"}, ans.error
    env = seen.read_text()
    assert "sk-should-not-pass" not in env and "CLAUDECODE=" not in env and "CLAUDE_CONFIG_DIR=" in env
    monkeypatch.setenv("PANKO_HOSTED", "1")
    assert not c.ready()                                                # never on a server


def test_openai_compatible_server(monkeypatch):
    """Any OpenAI-style server: no key needed, a server on this computer costs nothing, one elsewhere is priced."""
    from panko.providers.llm.openai_chat import Compatible, OpenAIChat
    monkeypatch.setenv("OPENAI_API_KEY", "")
    local = Compatible({"model": "qwen2.5vl"})
    assert local.base_url == "http://localhost:11434/v1" and local.ready() and local.paid_by == "this computer"
    assert local._headers() == {}
    away = Compatible({"model": "m", "base_url": "https://openrouter.ai/api/v1", "key_env": "OPENROUTER_API_KEY"})
    monkeypatch.setenv("OPENROUTER_API_KEY", "")
    assert not away.ready() and away.paid_by == ""
    monkeypatch.setenv("OPENROUTER_API_KEY", "k")
    assert away.ready() and away._headers() == {"Authorization": "Bearer k"}
    assert Compatible({"model": "m", "base_url": "https://x.example/v1", "free": True}).paid_by == "your own server"
    assert not OpenAIChat({"model": "gpt"}).ready()                     # OpenAI itself still needs its key
    assert "can't read PDFs" in local.ask(Ask(id="1", system="s", parts=[{"pdf": "x.pdf"}])).error


def test_openai_compatible_request_goes_to_its_server(monkeypatch):
    import httpx

    from panko.providers.llm.openai_chat import Compatible
    sent = {}

    def post(url, json=None, timeout=None, headers=None):
        sent.update(url=url, headers=headers)
        return httpx.Response(200, json={"model": "qwen", "usage": {"prompt_tokens": 9, "completion_tokens": 4},
                                         "choices": [{"finish_reason": "stop", "message": {"content": '{"w": "lma"}'}}]})
    monkeypatch.setattr(httpx, "post", post)
    ans = Compatible({"model": "qwen", "base_url": "http://127.0.0.1:1234/v1"}).ask(
        Ask(id="1", system="s", parts=["x"], schema=SCHEMA))
    assert sent["url"] == "http://127.0.0.1:1234/v1/chat/completions" and sent["headers"] == {}
    assert ans.data == {"w": "lma"} and ans.cost == 0


def test_a_servers_shared_anthropic_key_reaches_the_client(monkeypatch):
    """On the server every Panko may get PANKO_DEFAULT_ANTHROPIC_API_KEY; the SDK itself only reads ANTHROPIC_API_KEY."""
    from panko.providers.llm.claude import Claude
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    monkeypatch.setenv("PANKO_DEFAULT_ANTHROPIC_API_KEY", "sk-ant-shared")
    c = Claude({"model": "claude-opus-5-5"})
    assert c.ready() and c.client.api_key == "sk-ant-shared"
    monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-ant-own")
    assert Claude({"model": "claude-opus-5-5"}).client.api_key == "sk-ant-own"      # your own key wins
