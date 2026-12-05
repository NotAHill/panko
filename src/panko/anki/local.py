"""Your Anki decks, read straight from Anki's own files on this computer: no add-on, no export, Anki open or closed.

Anki keeps a profile's collection in `collection.anki2` (SQLite, with recent changes in `collection.anki2-wal`) and
locks it while it's open, so Panko never opens those files: it copies them into a scratch folder in the Panko folder
(`data/work`, not the system's temp folder) and reads the copy, which has everything Anki has saved, the changes
still in the WAL included. Nothing in Anki is written, ever. If Anki was writing while the copy was made the copy can come out torn: it's checked and taken again.

Which collection: `[anki] collection` or `[anki] profile` (setup writes it), else the only profile there is, else
the one used most recently. A deck read here becomes the same deck JSON as an exported .apkg (`unpack.from_db`).
"""
from __future__ import annotations

import shutil
import sqlite3
import tempfile
from contextlib import contextmanager
from pathlib import Path

from panko.anki.unpack import NotADeck, _decks, from_db, in_deck, save


def collection(profile: str = "") -> Path | None:
    """The collection file to read, or None when there's no Anki on this computer."""
    from panko import config
    folder = config.anki_folder()
    if profile:
        p = folder / profile / "collection.anki2"
        return p if p.exists() else None
    a = config.anki()
    if a.get("collection"):
        p = Path(a["collection"]).expanduser()
        return p if p.exists() else None
    named = folder / a.get("profile", "") / "collection.anki2"
    if a.get("profile") and named.exists():
        return named
    found = sorted(folder.glob("*/collection.anki2"), key=lambda p: p.stat().st_mtime, reverse=True) \
        if folder.exists() else []
    return found[0] if found else None


def why_not() -> str:
    """Why decks can't be read here, or "" when they can."""
    from panko.config import hosted
    if hosted():
        return "Panko on the server can't see the Anki on your computer: export the deck as an .apkg instead"
    if not collection():
        return "Anki isn't on this computer (or hasn't been opened yet)"
    return ""


def _unicase(a: str, b: str) -> int:
    a, b = a.casefold(), b.casefold()
    return (a > b) - (a < b)


@contextmanager
def snapshot(profile: str = ""):
    """A read-only connection to a fresh copy of the collection."""
    src = collection(profile)
    if not src:
        raise NotADeck(why_not() or f"no Anki profile called {profile!r} on this computer")
    from panko.config import ROOT
    work = ROOT / "data" / "work"          # the Panko folder, not the system's temp folder (which can be a full disk)
    work.mkdir(parents=True, exist_ok=True)
    size = sum(p.stat().st_size for p in src.parent.glob(src.name + "*"))
    if shutil.disk_usage(work).free < size + (50 << 20):
        raise NotADeck(f"not enough free disk space to read your decks ({size >> 20} MB needed, with room to spare)")
    with tempfile.TemporaryDirectory(dir=work, prefix="anki-") as tmp:
        for attempt in range(3):
            dst = Path(tmp) / f"try{attempt}" / "collection.anki2"
            dst.parent.mkdir()
            shutil.copy2(src, dst)
            wal = src.with_name(src.name + "-wal")
            if wal.exists():
                shutil.copy2(wal, dst.with_name(dst.name + "-wal"))
            db = sqlite3.connect(dst)      # the copy's own: SQLite folds the WAL in when it opens
            db.create_collation("unicase", _unicase)      # Anki's own, used by its name indexes
            try:
                if db.execute("pragma quick_check").fetchone()[0] == "ok":
                    break
            except sqlite3.DatabaseError:
                pass
            db.close()
        else:
            raise NotADeck("Anki was busy saving while Panko read your decks: try again, or close Anki first")
        try:
            yield db
        finally:
            db.close()


def decks(profile: str = "") -> list[dict]:
    """[{name, notes, studied}] for every deck with cards, parents before their subdecks (counts include them)."""
    with snapshot(profile) as db:
        names = _decks(db)
        per = {}
        for nid, did, studied in db.execute("select nid, did, type != 0 or reps > 0 from cards"):
            per.setdefault(did, {})[nid] = per.get(did, {}).get(nid, False) or bool(studied)
    out = []
    for name in sorted(set(names.values()), key=lambda n: n.lower()):
        notes: dict[int, bool] = {}
        for did in in_deck(names, name):
            for nid, s in per.get(did, {}).items():
                notes[nid] = notes.get(nid, False) or s
        if notes:
            out.append({"name": name, "notes": len(notes), "studied": sum(notes.values())})
    return out


def deck(name: str, profile: str = "") -> dict:
    """{"deck", "notes"} for one deck and its subdecks."""
    with snapshot(profile) as db:
        if not in_deck(_decks(db), name):
            raise NotADeck(f"no deck called {name!r} in your Anki")
        d = from_db(db, name, deck=name)
    if not d["notes"]:
        raise NotADeck(f"the deck {name!r} has no notes")
    return d


def to_json(name: str, out_dir: Path, profile: str = "") -> tuple[Path, dict]:
    d = deck(name, profile)
    return save(d, out_dir), d
