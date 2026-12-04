"""Packaged prompts for Panko's language-model steps, filled in from the learner's config.

A prompt is a Markdown file in this folder. `{{name}}` is replaced by a value; `{{#name}}…{{/name}}` is kept only
when the value is truthy; `{{> part}}` includes `_part.md`. Values come from `[learner]` and `[evidence]` in
config/panko.toml (see `context()`), plus anything the caller passes for the whole run. A variety with its own
`[varieties.<name>]` table (a language of its own, or a variety that describes itself) gets its own values: pass
`variety=` to `render` and `ask`, and keep one variety per request (`by_variety`). Everything that changes
per item goes in the request itself, not here, so the rendered prompt is identical across a run and is cached.
"""
from __future__ import annotations

import re
from functools import cache
from pathlib import Path

from panko import lang
from panko.prompts.schemas import SCHEMAS

DIR = Path(__file__).parent
PROMPTS = ("extract", "deck", "check", "examples", "pictures-plan", "pictures-pick", "clashes")


def _bullets(items) -> str:
    return "\n".join(f"- {x}" for x in items)


def context(variety: str | None = None) -> dict:
    """Prompt values from config, for one variety's language (the main language's without one). Missing settings
    fall back to neutral wording."""
    from panko import config
    from panko.evidence import applies
    variety = language_key(variety)       # none: the main variety's, when it describes itself
    s = config.settings()
    L, ev = config.learner(variety), s.get("evidence", {})
    tr, pics, ex = L.get("translit", {}), L.get("pictures", {}), L.get("examples", {})
    mine = variety if config.own_language(variety) else None      # whose references: this language's
    corpora = [c for c in ev.get("corpora", []) if applies(c, mine)]
    dicts = [d for d in ev.get("dictionaries", []) if applies(d, mine)]
    return {
        "language": config.called(variety) or "the target language",
        "script": lang.label(variety if mine else None),
        "rtl": lang.is_rtl(variety if mine else None),
        "spelling": L.get("spelling", ""),
        "standard": L.get("standard", ""),
        "loans": L.get("loans", ""),
        "ex_verb": ex.get("verb", ""),
        "ex_fixed_prep": ex.get("fixed_preposition", ""),
        "ex_present": ex.get("present", ""),
        "ex_learner_note": ex.get("learner_note", "Mainly in the north; elsewhere people say …"),
        "ex_everyday": ex.get("everyday_word", "The everyday word is …"),
        "learner": L.get("learner", "a learner"),
        "gloss_language": L.get("gloss_language", "English"),
        "varieties": ", ".join(f"`{v}`" for v in config.same_language(variety)),
        "mainstream": L.get("mainstream", ""),
        "regions": ", ".join(f"`{r}`" for r in L.get("regions", [])),
        "topics": ", ".join(L.get("topics", [])),
        "keep": L.get("keep", ""),
        "drop": L.get("drop", ""),
        "tl_main": tr.get("main", "a learner-friendly romanisation") or "\"\" (no romanisation: the script is enough)",
        "tl_main_rules": tr.get("main_rules", ""),
        "tl_alt": tr.get("alt", "a scholarly transliteration") or "\"\"",
        "picture_rules": _bullets(pics.get("rules", [])),
        "picture_skip": pics.get("skip", "words a picture can't show"),
        "sources": _bullets([*(f"{c['name']}" + (f": {c['notes']}" if c.get("notes") else "") for c in corpora),
                             *(f"{d['name']}" + (f" ({d['notes']})" if d.get("notes") else "") for d in dicts)])
        or "- (none configured: rely on the web and your knowledge, and say so)",
        "web_search": bool(ev.get("web_search")),
        "web_searches": ev.get("web_searches_per_item", 2),
    }


@cache
def _raw(name: str) -> str:
    return (DIR / f"{name}.md").read_text(encoding="utf-8")


def render(name: str, variety: str | None = None, **extra) -> str:
    """The prompt `name` with config values for `variety`'s language (and `extra`, which win) filled in."""
    vals = {**context(variety), **extra}
    text = re.sub(r"\{\{>\s*(\w[\w-]*)\s*\}\}", lambda m: _raw(f"_{m.group(1)}"), _raw(name))

    def section(m):
        return m.group(2) if vals.get(m.group(1)) else ""

    while True:   # innermost sections first, so they can nest
        new = re.sub(r"\{\{#(\w+)\}\}((?:(?!\{\{#).)*?)\{\{/\1\}\}", section, text, flags=re.S)
        if new == text:
            break
        text = new
    missing = set(re.findall(r"\{\{(\w+)\}\}", text)) - set(vals)
    if missing:
        raise KeyError(f"prompt {name}: no value for {sorted(missing)}")
    text = re.sub(r"\{\{(\w+)\}\}", lambda m: str(vals[m.group(1)]), text)
    return re.sub(r"\n{3,}", "\n\n", text).strip() + "\n"


def schema(name: str) -> dict:
    return SCHEMAS[name]


def ask(name: str, id: str, parts: list, run: dict | None = None, variety: str | None = None, **kw):
    """An `Ask` for prompt `name`: rendered prompt (for `variety`'s language, with run-wide values `run`) as the
    cached system prompt, the prompt's answer schema, and this item's `parts`. Extra keywords go to `Ask`
    (max_tokens, effort)."""
    from panko.providers.base import Ask
    return Ask(id=id, system=render(name, variety, **(run or {})), parts=parts, schema=schema(name), **kw)


def language_key(variety: str | None) -> str | None:
    """The variety a prompt is written for: itself when it has a `[varieties.<name>]` table (a language of its own,
    or a variety that describes itself, like Darija and Fusha of Arabic), else None, so varieties without one
    share the main language's cached prompt. No variety means the main (first) one."""
    from panko.config import own
    variety = variety or lang.default_variety()
    return variety if own(variety) else None


def by_variety(items: list, size: int, variety=lambda x: x.get("variety")) -> list[tuple[str | None, list]]:
    """Items in chunks of at most `size`, each chunk of one language: [(variety for `ask`, items)]."""
    groups: dict = {}
    for it in items:
        groups.setdefault(language_key(variety(it)), []).append(it)
    return [(v, g[i:i + size]) for v, g in groups.items() for i in range(0, len(g), size)]
