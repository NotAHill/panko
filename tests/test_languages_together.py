"""Several languages in one Panko: a variety can be a language of its own (`[varieties.<name>]`), with its own
reading instructions, references, romanisation, speech-to-text language, voices and deck, added by
`setup.add_language` (setup's "add a language", `panko init --add`)."""
import tomllib

import pytest

from panko import config, evidence, lang, prompts, setup, work
from panko.cards import build


def use(monkeypatch, cfg: dict):
    for mod in (config, build, evidence):
        monkeypatch.setattr(mod, "settings", lambda: cfg)
    evidence._references.cache_clear()


@pytest.fixture
def both(tmp_path, monkeypatch):
    """A Darija + Fusha Panko, then Spanish added the way setup adds it."""
    path = tmp_path / "panko.toml"
    path.write_text(setup.render({"language": "moroccan-darija", "varieties": ["darija", "fusha"]}), encoding="utf-8")
    use(monkeypatch, tomllib.loads(path.read_text(encoding="utf-8")))
    out = setup.add_language("spanish", path=path)
    cfg = tomllib.loads(path.read_text(encoding="utf-8"))
    use(monkeypatch, cfg)
    yield path, cfg, out
    evidence._references.cache_clear()


def test_adding_a_language_keeps_the_config_and_its_comments(both, monkeypatch):
    path, cfg, out = both
    assert out == {"variety": "spanish", "language": "Spanish", "deck": "Panko::Spanish", "script": "Latin",
                   "references": ["Wiktionary, Spanish entries"], "preset": True}
    assert cfg["learner"]["varieties"] == ["darija", "fusha", "spanish"]
    assert "# what the cards teach" in path.read_text() and path.with_suffix(".toml.bak").exists()
    assert config.languages() == {"Moroccan Darija": ["darija", "fusha"], "Spanish": ["spanish"]}
    assert config.same_language("fusha") == ["darija", "fusha"] and config.same_language("spanish") == ["spanish"]
    assert config.deck("spanish") == "Panko::Spanish"
    with pytest.raises(ValueError, match="already learns Spanish"):
        setup.add_language("Spanish", variety="castellano", path=path)
    with pytest.raises(ValueError, match="already has a variety"):
        setup.add_language("Catalan", variety="spanish", script="Latin", path=path)
    with pytest.raises(ValueError, match="which script"):
        setup.add_language("Klingon", path=path)


def test_each_language_is_read_with_its_own_settings(both):
    sp, da = config.learner("spanish"), config.learner("darija")
    assert sp["language"] == "Spanish" and da["language"] == "Moroccan Darija" and config.learner("fusha") == da
    assert sp["mainstream"] == "" and sp["regions"][0] == "pan-Hispanic"          # nothing leaks from Darija
    assert sp["gloss_language"] == da["gloss_language"]                           # the learner's own choices stay
    assert lang.label("spanish") == "Latin script" and lang.label("darija") == "Arabic script"
    assert not lang.romanised("spanish") and lang.romanised("darija") and not build.shows_translit("spanish")
    assert not lang.is_rtl("spanish") and lang.is_rtl("fusha")
    assert set(lang.target()) == {"Arabic", "Latin"}
    assert '[data-v="Spanish"]' in lang.card_css() and "direction: ltr" in lang.card_css()
    assert lang.strip_article("la casa") == "casa" and lang.strip_article("الدار") == lang.strip_article("دار")


def test_prompts_are_written_for_the_sources_language(both):
    es, ar = prompts.render("extract", "spanish"), prompts.render("extract")
    assert "Spanish" in es and "Arabizi" not in es and "Moroccan Darija" not in es and "`spanish`" in es
    assert "Arabizi" in ar and "Spanish entries" not in prompts.context()["sources"]
    assert "Spanish entries" in prompts.context("spanish")["sources"]
    assert "Moroccan Arabic entries" not in prompts.context("spanish")["sources"]
    assert prompts.context("fusha")["language"] == "Moroccan Darija"              # a variety of the main language
    groups = prompts.by_variety([{"variety": "darija"}, {"variety": "spanish"}, {"variety": "fusha"}], 10)
    assert [(v, len(g)) for v, g in groups] == [(None, 2), ("spanish", 1)]


def test_references_belong_to_their_language(both):
    es = {"name": "es", "varieties": ["spanish"]}
    assert evidence.applies(es, "spanish") and not evidence.applies(es, "darija")
    assert evidence.applies({"name": "main"}, "darija") and evidence.applies({"name": "main"}, "fusha")
    assert not evidence.applies({"name": "main"}, "spanish")


def test_a_lesson_in_another_language_is_transcribed_in_it(both, monkeypatch, tmp_path):
    class Stt:
        name = "fake"

        def transcribe(self, path, language="", diarize=True):
            self.language = language
            return {"text": "", "words": []}

    for v, want in (("spanish", "spa"), ("", ""), ("fusha", "")):
        monkeypatch.setattr(work, "WORK", tmp_path)
        monkeypatch.setattr(work, "source", lambda sid, v=v: {"id": sid, "type": "audio", "variety": v,
                                                             "tracks": [{"path": "x.m4a"}]})
        monkeypatch.setattr(work, "sources", dict)
        monkeypatch.setattr(work, "_save_transcript", lambda *a, **k: None)
        monkeypatch.setattr(work, "_save_sources", lambda r: None)
        stt = Stt()
        work.transcribe("l", stt=stt)
        assert stt.language == want, v


def test_voices_go_by_the_language_never_the_main_ones(both, monkeypatch):
    from panko.media import voices
    cfg = {**config.settings(), "audio": {"elevenlabs": {"library": {"language": "ar", "accent": "moroccan"}}}}
    use(monkeypatch, cfg)
    monkeypatch.setattr(voices, "settings", lambda: cfg)
    assert voices.filters("spanish") == {"language": "es"} and voices.filters("darija")["accent"] == "moroccan"


def test_a_deck_finds_its_word_in_its_own_languages_script(both):
    from panko.ingest.decks import generic
    note = {"nid": 1, "studied": False, "fields": {"Hint": "Recall the word.", "Word": "بزاف", "Meaning": "a lot"}}
    assert generic("x", note)["ar"] == "بزاف"                           # not the English hint, now Latin is here too
    es = {"nid": 2, "studied": False, "fields": {"Palabra": "la casa", "Meaning": "the house"}}
    assert generic("y", es, "spanish")["ar"] == "la casa"
    errs = work.validate({"items": [{"kind": "word", "ar": "casa", "tl": "", "gloss": "house", "pos": "noun"}]})
    assert errs and "Arabic script" in errs[0]                         # no variety: the main one, never "any script"
