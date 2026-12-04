"""Phase 6: turn the old-deck notes you studied into Panko notes in place, so their review history stays.

Uses the official `anki` library (extra `migrate`, pinned to the desktop version) on the collection file, with Anki
closed: the MCP add-on can't change note types, and Change Note Type forces one full sync.

For each studied store entry (origin.notes[].nid), the old note:
- changes note type to Panko Word/Phrase; each old card keeps its id, reviews and schedule, mapped by direction:
  the target language on the front → Recognition, the gloss language on the front → Production;
- keeps its old Front/Back verbatim in Spare3/Spare4 (hidden; nothing of yours is lost);
- gets the rendered Panko fields (never MyNotes), Panko tags on top of its own, and moves to Panko Sandbox;
- is linked in the store, so `panko sync` updates it in place from then on.
A note that fed two entries goes to the first; the second entry becomes a new note on the next `panko sync`.
A word Panko already had when the old note turned up (a sighting from an old deck, or an active card) takes the old
note instead of its own Panko note when that one was never reviewed: the old note is converted and the Panko note
deleted. When both have reviews, both stay and the row says so.
"""
from __future__ import annotations

import json
import re
import shutil
import subprocess
from pathlib import Path

from panko import lang
from panko.anki.sync import MEDIA_DIRS, PREFIX
from panko.cards import build as B
from panko.cards import note_types as T

KEEP = ("Spare3", "Spare4")   # old Front, old Back
TEMPLATE_INDEX = {"recognition": 0, "production": 1}


def anki_running() -> bool:
    return subprocess.run(["pgrep", "-x", "Anki"], capture_output=True).returncode == 0


def card_map(note) -> dict[int, str]:
    """Old card ord → Panko card for this note's type: `[anki.card_map]` in config if it names the type, else by
    which side each template shows first (the target language's script on the front → recognition, anything else →
    production; when the gloss language shares the script, name the type in `[anki.card_map]`)."""
    from panko.config import anki
    model = note.note_type()
    given = anki()["card_map"].get(model["name"])
    if given:
        return {i: c for i, c in enumerate(given) if c}
    out = {}
    for t in model["tmpls"]:
        names = [re.sub(r"^(type|text|furigana|kana|kanji):", "", f).strip()
                 for f in re.findall(r"\{\{([^#/^!}][^}]*)\}\}", t["qfmt"])]
        shown = " ".join(note[f] for f in names if f in note.keys())
        out[t["ord"]] = "recognition" if lang.in_target(shown, lang.default_variety()) else "production"
    return out


def _old_notes(store, e: dict) -> list[dict]:
    """The studied old notes behind an entry: its origin ({"notes": [...]} or one {"deck", "nid", "studied"}) and the
    old-deck sightings it gathered as a known word."""
    o = e.get("origin") or {}
    found = [*o.get("notes", []), *([o] if o.get("nid") else [])]
    for s in store.sightings(e["id"]):
        try:
            n = json.loads(s.get("note") or "null")
        except ValueError:
            continue
        if isinstance(n, dict):
            found.append(n)
    out, seen = [], set()
    for n in found:
        if n.get("studied") and n.get("nid") and int(n["nid"]) not in seen:
            seen.add(int(n["nid"]))
            out.append({**n, "nid": int(n["nid"])})
    return out


def _note(col, nid: int):
    try:
        return col.get_note(nid)
    except Exception:  # noqa: BLE001  (anki raises NotFoundError for a deleted note)
        return None


def plan(store, col) -> list[dict]:
    """One row per old note to convert. Raises on an old note type with no card map."""
    panko = (T.WORD_MODEL, T.PHRASE_MODEL)
    rows, taken = [], set()
    entries = sorted([*store.entries("candidate"), *store.entries("active")], key=lambda x: x["id"])
    for e in entries:
        olds = _old_notes(store, e)
        replaces = None
        if e["status"] == "active":
            link = store.link(e["id"])
            mine = link["note_id"] if link else None
            olds = [n for n in olds if n["nid"] != mine and n["nid"] not in taken
                    and (note := _note(col, n["nid"])) is not None and note.note_type()["name"] not in panko]
            if not olds:
                continue          # nothing of an old deck behind it, or already converted
            current = _note(col, mine) if mine else None
            if current is not None:
                reps = sum(c.reps for c in current.cards())
                if reps:
                    rows.append({"eid": e["id"], "nid": None, "ar": e["ar"], "gloss": e.get("gloss", ""),
                                 "both_reviewed": olds[0]["nid"], "panko_note": mine, "panko_reps": reps})
                    continue
                replaces = mine
        if not olds:
            continue
        nid = olds[0]["nid"]
        if _note(col, nid) is None:
            continue              # deleted in Anki since
        if nid not in taken and col.get_note(nid).note_type()["name"] in panko:
            taken.add(nid)   # converted in an earlier run (e.g. the test batch) for the entry it fed first
        if nid in taken:
            rows.append({"eid": e["id"], "nid": None, "ar": e["ar"], "gloss": e.get("gloss", ""), "shared_with": nid})
            continue
        taken.add(nid)
        note = col.get_note(nid)
        old_model = note.note_type()["name"]
        cmap = card_map(note)
        if any(c.ord not in cmap for c in note.cards()):
            raise ValueError(f"{e['id']}: [anki.card_map] for {old_model!r} doesn't cover all its cards")
        cards = [{"cid": c.id, "ord": c.ord, "to": cmap[c.ord], "reps": c.reps,
                  "deck": col.decks.name(c.did)} for c in note.cards()]
        rows.append({"eid": e["id"], "nid": nid, "ar": e["ar"], "gloss": e.get("gloss", ""), "kind": e["kind"],
                     "old_model": old_model, "old_fields": dict(note.items()), "cards": cards,
                     **({"replaces": replaces} if replaces else {})})
    return rows


def _cards_for(entry: dict, row: dict) -> list[str]:
    """Panko's card switches, plus any card the old note already reviewed (its history must keep a front)."""
    want = list(entry.get("cards", B.DEFAULT_CARDS))
    for c in row["cards"]:
        if c["reps"] and c["to"] not in want:
            want.append(c["to"])
    return want


def _copy_media(note: dict, media_dir: Path) -> list[str]:
    import json
    used = set(re.findall(rf"({re.escape(PREFIX)}[\w.-]+?\.(?:mp3|jpg|jpeg|png|svg|webp))", json.dumps(note, ensure_ascii=False)))
    missing = []
    for name in sorted(used):
        src = next((d / name for d in MEDIA_DIRS if (d / name).exists()), None)
        if src is None:
            missing.append(name)
        elif not (media_dir / name).exists():
            shutil.copy2(src, media_dir / name)
    return missing


def convert(store, col, rows: list[dict], narrator=None) -> dict:
    """Change note type, fill fields, move cards, link in the store. `rows` from `plan` (a subset is fine)."""
    from anki.models import ChangeNotetypeRequest  # noqa: F401  (pylib present)

    todo = [r for r in rows if r.get("nid")]
    models = {"word": col.models.by_name(T.WORD_MODEL), "phrase": col.models.by_name(T.PHRASE_MODEL)}
    # cards sitting in a filtered deck (a custom study session) go home first, history untouched
    col.sched.remFromDyn([c["cid"] for r in todo for c in r["cards"]])
    # 1. change note type, grouped by (old type, new type)
    groups: dict[tuple, list[dict]] = {}
    for r in todo:
        groups.setdefault((r["old_model"], r["kind"]), []).append(r)
    for (old_name, kind), rs in groups.items():
        old, new = col.models.by_name(old_name), models[kind]
        info = col.models.change_notetype_info(old_notetype_id=old["id"], new_notetype_id=new["id"])
        req = info.input
        n_old = len(old["flds"])   # old field i → KEEP[i] (Spare3 = old first field, Spare4 = old second)
        req.new_fields[:] = [KEEP.index(f["name"]) if f["name"] in KEEP and KEEP.index(f["name"]) < n_old else -1
                             for f in new["flds"]]
        tmpl = [-1] * len(new["tmpls"])
        for c in (c for r in rs for c in r["cards"]):   # same note type → same map
            tmpl[TEMPLATE_INDEX[c["to"]]] = c["ord"]
        req.new_templates[:] = tmpl
        req.note_ids[:] = [r["nid"] for r in rs]
        col.models.change_notetype_of_notes(req)
    # 2. fields, tags, media, deck, store link
    media_dir = Path(col.media.dir())
    missing, replaced = [], 0
    for r in todo:
        e = store.get(r["eid"])
        e["cards"] = _cards_for(e, r)
        e["status"] = "active"
        rendered = B.to_note(e, narrator) if narrator else B.to_note(e)
        note = col.get_note(r["nid"])
        for k, v in rendered["fields"].items():
            if k not in KEEP:
                note[k] = v
        for t in rendered["tags"]:
            note.add_tag(t)
        col.update_note(note)
        unwanted = [c.id for c in note.cards() if c.ord not in {TEMPLATE_INDEX.get(x, -1) for x in e["cards"]}
                    and c.ord in TEMPLATE_INDEX.values() and c.reps == 0]   # never-reviewed old card for a card type that's off
        if unwanted:
            col.remove_cards_and_orphaned_notes(unwanted)
        missing += _copy_media(rendered, media_dir)
        did = col.decks.id(rendered["deck"])
        col.set_deck([c.id for c in note.cards()], did)
        if r.get("replaces") and _note(col, r["replaces"]) is not None:
            if sum(c.reps for c in col.get_note(r["replaces"]).cards()):
                raise RuntimeError(f"{r['eid']}: its Panko note {r['replaces']} has reviews now; plan again")
            col.remove_notes([r["replaces"]])
            replaced += 1
        store.put(e, "active")
        store.set_link(r["eid"], r["nid"], B.note_hash(rendered))
    # 3. the second entry of a shared note becomes a new note on the next sync
    for r in rows:
        if not r.get("nid") and r.get("shared_with"):
            store.set_status(r["eid"], "active")
    return {"converted": len(todo), "replaced": replaced,
            "new_on_next_sync": sum(1 for r in rows if r.get("shared_with")),
            "both_reviewed": [r["eid"] for r in rows if r.get("both_reviewed")],
            "missing_media": sorted(set(missing))}


def report(rows: list[dict]) -> str:
    """The dry-run list, as Markdown."""
    name = {"recognition": "Recognition", "production": "Production"}
    out = ["| Entry | Word | Meaning | Old deck · note type | Cards (reviews) → Panko |", "|---|---|---|---|---|"]
    for r in rows:
        if r.get("both_reviewed"):
            out.append(f"| {r['eid']} | {r['ar']} | {r['gloss']} | old note {r['both_reviewed']} | both reviewed "
                       f"(Panko note: {r['panko_reps']}): left as they are |")
            continue
        if not r.get("nid"):
            out.append(f"| {r['eid']} | {r['ar']} | {r['gloss']} | shares note {r['shared_with']} | new note on next sync |")
            continue
        cards = ", ".join(f"{c['ord'] + 1} ({c['reps']}) → {name[c['to']]}" for c in sorted(r["cards"], key=lambda c: c["ord"]))
        deck = r["cards"][0]["deck"] if r["cards"] else ""
        swap = f"; replaces unreviewed note {r['replaces']}" if r.get("replaces") else ""
        out.append(f"| {r['eid']} | {r['ar']} | {r['gloss']} | {deck} · {r['old_model']} | {cards}{swap} |")
    return "\n".join(out)


def run(dry_run: bool = True, ids: list[str] | None = None, collection: Path | None = None,
        scratch: Path | None = None, store=None, narrator=None) -> dict:
    """Dry run: plan against a throwaway copy (safe with Anki open). Real run: Anki must be closed; backs up first."""
    import tempfile
    import time

    from anki.collection import Collection

    from panko.config import collection_path
    collection = Path(collection) if collection else collection_path()

    from panko.store import Store

    st = store or Store()
    base = scratch or (Path("/Volumes/external_ssd/panko-scratch") if Path("/Volumes/external_ssd").exists()
                       else Path(tempfile.gettempdir()))
    base.mkdir(parents=True, exist_ok=True)
    if dry_run:
        tmp = Path(tempfile.mkdtemp(dir=base))
        for suffix in ("", "-wal"):
            if Path(f"{collection}{suffix}").exists():
                shutil.copy2(f"{collection}{suffix}", tmp / f"collection.anki2{suffix}")
        path = tmp / "collection.anki2"
    else:
        if anki_running():
            raise SystemExit("Close Anki first (Change Note Type needs the collection to itself).")
        backup = base / f"collection-before-phase6-{time.strftime('%Y%m%d-%H%M%S')}.anki2"
        shutil.copy2(collection, backup)
        print("backup:", backup)
        path = collection
    col = Collection(str(path))
    try:
        rows = plan(st, col)
        if ids:
            rows = [r for r in rows if r["eid"] in ids]
        if dry_run:
            return {"rows": rows, "report": report(rows)}
        if narrator is None:     # audio already made only: what's missing is a paid step for `panko sync`, priced there
            from panko.media import audio
            narrator = audio.DryRun(prefix=PREFIX)
        out = {"rows": rows, **convert(st, col, rows, narrator)}
        if hasattr(narrator, "todo"):
            out["audio_for_next_sync"] = len(narrator.todo)
        return out
    finally:
        col.close()
        if dry_run:
            shutil.rmtree(path.parent, ignore_errors=True)
