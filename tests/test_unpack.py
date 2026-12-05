"""Decks exported from Anki as files (.apkg) become sources without the MCP add-on (panko.anki.unpack)."""
import json
import zipfile

import pytest

pytest.importorskip("anki")

from anki.collection import Collection, ExportAnkiPackageOptions  # noqa: E402

from panko.anki import unpack  # noqa: E402


def _package(tmp_path, legacy: bool, scheduling: bool = True):
    col = Collection(str(tmp_path / "src.anki2"))
    try:
        col.decks.id("Darija")
        food = col.decks.id("Darija::Food")
        verbs = col.decks.id("Darija::Verbs")
        basic = col.models.by_name("Basic")
        words = [("خبز", "bread", food), ("ماء", "water", food), ("كلا", "to eat", verbs)]
        for front, back, did in words:
            n = col.new_note(basic)
            n["Front"], n["Back"] = front, back
            n.tags = ["darija", "food"] if did == food else ["darija"]
            col.add_note(n, did)
        # the first note has been reviewed once
        cid = col.find_cards("Front:خبز")[0]
        card = col.get_card(cid)
        card.type, card.queue, card.reps, card.ivl, card.due = 2, 2, 1, 1, col.sched.today + 1
        col.update_card(card)
        out = tmp_path / ("old.apkg" if legacy else "new.apkg")
        col.export_anki_package(out_path=str(out), limit=None,
                                options=ExportAnkiPackageOptions(with_scheduling=scheduling, with_deck_configs=False,
                                                                 with_media=False, legacy=legacy))
        return out
    finally:
        col.close()


@pytest.mark.parametrize("legacy", [False, True])
def test_reads_new_and_old_packages(tmp_path, legacy):
    path = _package(tmp_path, legacy)
    inside = zipfile.ZipFile(path).namelist()
    assert ("collection.anki21b" in inside) is not legacy
    d = unpack.read(path)
    assert d["deck"] == "Darija"            # the parent the cards' decks share
    by_front = {n["fields"]["Front"]: n for n in d["notes"] if n["model"] == "Basic"}
    assert set(by_front) == {"خبز", "ماء", "كلا"}
    assert by_front["ماء"]["fields"]["Back"] == "water"
    assert by_front["ماء"]["tags"] == ["darija", "food"]
    assert by_front["خبز"]["studied"] and not by_front["ماء"]["studied"]


def test_without_scheduling_every_note_is_new(tmp_path):
    d = unpack.read(_package(tmp_path, legacy=False, scheduling=False))
    assert not any(n["studied"] for n in d["notes"])


def test_an_apkg_becomes_a_deck_source(tmp_path, monkeypatch):
    from panko import work
    monkeypatch.setattr(work, "WORK", tmp_path / "work")
    monkeypatch.setattr(work, "_save_sources", lambda reg: None)
    monkeypatch.setattr(work, "sources", lambda: {})
    s = work.add_source(str(_package(tmp_path, legacy=False)), "deck", "My Darija deck", sid="my-darija")
    assert s["type"] == "deck" and s["deck"] == "Darija" and s["rows"] == 3 and s["units"] == ["d001"]
    rows = json.loads((tmp_path / "work" / "my-darija" / "rows.json").read_text(encoding="utf-8"))
    assert {r["ar"] for r in rows} == {"خبز", "ماء", "كلا"}
    assert (tmp_path / "work" / "decks" / "darija.json").exists()


def test_says_what_to_do_with_the_wrong_file(tmp_path):
    (tmp_path / "x.colpkg").write_bytes(b"")
    with pytest.raises(unpack.NotADeck, match="export one deck"):
        unpack.read(tmp_path / "x.colpkg")
    (tmp_path / "notes.apkg").write_text("hello")
    with pytest.raises(unpack.NotADeck, match="not a zip"):
        unpack.read(tmp_path / "notes.apkg")
    with zipfile.ZipFile(tmp_path / "empty.apkg", "w") as z:
        z.writestr("media", "{}")
    with pytest.raises(unpack.NotADeck, match="no Anki collection"):
        unpack.read(tmp_path / "empty.apkg")


# ---- your own Anki, read from a copy of its files (panko.anki.local) ------------------------------------------------

@pytest.fixture
def open_anki(tmp_path, monkeypatch):
    """A profile folder like Anki's, its collection held open (and locked) the way a running Anki holds it."""
    from panko import config
    folder = tmp_path / "Anki2"
    (folder / "Me").mkdir(parents=True)
    col = Collection(str(folder / "Me" / "collection.anki2"))
    basic = col.models.by_name("Basic")
    for front, back, deck in [("خبز", "bread", "Darija::Food"), ("ماء", "water", "Darija::Food"),
                              ("كلا", "to eat", "Darija::Verbs"), ("hola", "hello", "Spanish")]:
        n = col.new_note(basic)
        n["Front"], n["Back"] = front, back
        col.add_note(n, col.decks.id(deck))
    card = col.get_card(col.find_cards("Front:كلا")[0])
    card.type, card.queue, card.reps, card.ivl, card.due = 2, 2, 3, 4, col.sched.today + 4
    col.update_card(card)
    monkeypatch.setattr(config, "anki_folder", lambda: folder)
    monkeypatch.setattr(config, "anki", lambda: {"profile": "User 1", "collection": "", "decks": {}})
    monkeypatch.setattr(config, "ROOT", tmp_path / "panko")
    yield col
    col.close()


def test_lists_and_reads_decks_while_anki_has_them_open(open_anki):
    import hashlib

    from panko.anki import local
    path = local.collection()
    assert path.parent.name == "Me"           # the configured profile doesn't exist: the one that does
    before = {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in path.parent.glob("collection.anki2*")}
    ds = {d["name"]: d for d in local.decks()}
    assert ds["Darija"] == {"name": "Darija", "notes": 3, "studied": 1}     # subdecks counted in their parent
    assert ds["Darija::Food"]["notes"] == 2 and ds["Spanish"]["notes"] == 1
    assert "Default" not in ds                                               # no cards in it
    d = local.deck("Darija")
    assert d["deck"] == "Darija" and {n["fields"]["Front"] for n in d["notes"]} == {"خبز", "ماء", "كلا"}
    assert [n["studied"] for n in d["notes"] if n["fields"]["Front"] == "كلا"] == [True]
    after = {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in path.parent.glob("collection.anki2*")}
    assert after == before                    # Anki's own files are never written
    with pytest.raises(unpack.NotADeck, match="no deck called"):
        local.deck("French")


def test_no_anki_on_this_computer(tmp_path, monkeypatch):
    from panko import config
    from panko.anki import local
    monkeypatch.setattr(config, "anki_folder", lambda: tmp_path / "nothing")
    monkeypatch.setattr(config, "anki", lambda: {"profile": "User 1", "collection": "", "decks": {}})
    monkeypatch.setattr(config, "hosted", lambda: False)
    assert local.collection() is None and "isn't on this computer" in local.why_not()
