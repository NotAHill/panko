"""Read a deck exported from Anki as a file (.apkg) into the shape `panko.anki.export` writes, so a deck can become a
source without the Anki MCP add-on, Anki being open, or Panko running on the same computer (the hosted Panko too).

An .apkg is a zip holding the deck's collection as SQLite: `collection.anki21b` (Anki 2.1.50 and later, compressed
with zstd, schema 18: note types and fields in their own tables), else `collection.anki21` or `collection.anki2` (older
Anki or "support older Anki versions": note types as JSON in `col`). Newer packages also carry a stub
`collection.anki2` that only says "please update Anki", so the newest file inside wins. Media is left out: Panko finds
its own pictures and makes its own audio.

`studied` = any of the note's cards has been reviewed. That's only known when the export included scheduling
information; without it every note counts as new and Panko makes cards for all of them.
"""
from __future__ import annotations

import json
import sqlite3
import tempfile
import zipfile
from pathlib import Path

INSIDE = ("collection.anki21b", "collection.anki21", "collection.anki2")
MAX_BYTES = 1 << 30          # a collection bigger than this unpacked is not a deck (or is a zip bomb)


class NotADeck(ValueError):
    pass


def _unzstd(src, dst) -> None:
    try:
        from compression import zstd  # Python 3.14+
        reader = zstd.ZstdFile(src)
    except ImportError:
        import zstandard
        reader = zstandard.ZstdDecompressor().stream_reader(src)
    _copy(reader, dst)


def _copy(src, dst) -> None:
    n = 0
    while chunk := src.read(1 << 20):
        n += len(chunk)
        if n > MAX_BYTES:
            raise NotADeck("this package unpacks to more than 1 GB: export a single deck instead")
        dst.write(chunk)


def _tables(db: sqlite3.Connection) -> set[str]:
    return {r[0] for r in db.execute("select name from sqlite_master where type = 'table'")}


def _models(db: sqlite3.Connection) -> dict[int, tuple[str, list[str]]]:
    """{note type id: (name, field names in order)}."""
    if "notetypes" in _tables(db):          # schema 18
        names = dict(db.execute("select id, name from notetypes"))
        fields: dict[int, list[str]] = {i: [] for i in names}
        for ntid, name in db.execute("select ntid, name from fields order by ntid, ord"):
            fields.setdefault(ntid, []).append(name)
        return {i: (names.get(i, ""), fields.get(i, [])) for i in names}
    models = json.loads(db.execute("select models from col").fetchone()[0] or "{}")
    return {int(i): (m.get("name", ""), [f["name"] for f in sorted(m.get("flds", []), key=lambda f: f.get("ord", 0))])
            for i, m in models.items()}


def _decks(db: sqlite3.Connection) -> dict[int, str]:
    if "decks" in _tables(db):
        return {i: n.replace("\x1f", "::") for i, n in db.execute("select id, name from decks")}
    decks = json.loads(db.execute("select decks from col").fetchone()[0] or "{}")
    return {int(i): d.get("name", "") for i, d in decks.items()}


def _title(names: list[str], fallback: str) -> str:
    """The deck the cards are in, or the parent they share ("Darija::Food" and "Darija::Verbs" → "Darija")."""
    parts = [n.split("::") for n in names if n]
    if not parts:
        return fallback
    common = []
    for level in zip(*parts, strict=False):
        if len(set(level)) > 1:
            break
        common.append(level[0])
    return "::".join(common) or fallback


def in_deck(names: dict[int, str], deck: str) -> set[int]:
    """Ids of the deck called `deck` and its subdecks."""
    return {i for i, n in names.items() if n == deck or n.startswith(deck + "::")}


def from_db(db: sqlite3.Connection, fallback: str, deck: str | None = None) -> dict:
    """{"deck", "notes"} from an open collection: every note, or only those with a card in `deck` (or its subdecks)."""
    models, decks = _models(db), _decks(db)
    dids = in_deck(decks, deck) if deck else set(decks)
    cards = [(nid, did, studied) for nid, did, studied in
             db.execute("select nid, did, type != 0 or reps > 0 from cards") if did in dids or not deck]
    keep = {nid for nid, _, _ in cards}
    studied = {nid for nid, _, s in cards if s}
    notes = []
    for nid, mid, tags, flds in db.execute("select id, mid, tags, flds from notes order by id"):
        if nid not in keep:
            continue
        model, names = models.get(mid, ("", []))
        values = flds.split("\x1f")
        names = names + [f"Field {i + 1}" for i in range(len(names), len(values))]
        notes.append({"nid": nid, "model": model, "tags": tags.split(), "studied": nid in studied,
                      "fields": dict(zip(names, values, strict=False))})
    title = deck or _title(sorted({decks.get(did, "") for _, did, _ in cards}), fallback)
    return {"deck": title, "notes": notes}


def read(path: Path) -> dict:
    """{"deck", "notes": [{nid, model, tags, fields {name: html}, studied}]} from an .apkg."""
    path = Path(path)
    if path.suffix.lower() == ".colpkg":
        raise NotADeck("that's a backup of a whole Anki collection (.colpkg). In Anki, export one deck as an "
                       "\"Anki Deck Package (.apkg)\" instead")
    try:
        z = zipfile.ZipFile(path)
    except zipfile.BadZipFile as e:
        raise NotADeck(f"{path.name} isn't an Anki package (not a zip file)") from e
    with z, tempfile.TemporaryDirectory() as tmp:
        name = next((n for n in INSIDE if n in z.namelist()), None)
        if not name:
            raise NotADeck(f"{path.name} has no Anki collection inside: export the deck from Anki as an "
                           "\"Anki Deck Package (.apkg)\"")
        db_path = Path(tmp) / "collection.sqlite"
        with z.open(name) as src, open(db_path, "wb") as dst:
            (_unzstd if name.endswith("b") else _copy)(src, dst)
        db = sqlite3.connect(f"file:{db_path}?mode=ro", uri=True)
        try:
            d = from_db(db, path.stem)
        except sqlite3.DatabaseError as e:
            raise NotADeck(f"couldn't read the collection in {path.name}: {e}") from e
        finally:
            db.close()
    if not d["notes"]:
        raise NotADeck(f"{path.name} has no notes in it")
    return d


def save(d: dict, out_dir: Path) -> Path:
    """Write a deck's notes as `<deck>.json` in `out_dir` (what `work.add_source` reads)."""
    from panko.work import slug
    out = out_dir / f"{slug(d['deck'])}.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(d, ensure_ascii=False), encoding="utf-8")
    return out


def to_json(path: Path, out_dir: Path) -> Path:
    return save(read(path), out_dir)
