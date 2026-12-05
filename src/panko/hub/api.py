"""The hub's JSON API: thin routes over Panko's modules (panko.work, store, checks, pipeline, anki.sync…), the same
logic the commands and chat tools use. Steps that take a while or cost money run as jobs (`panko.hub.jobs`); paid
ones answer with an estimate unless the request says `confirm: true`, and they honour a budget.
"""
from __future__ import annotations

import datetime as dt
import json
import os
import re
import subprocess
import sys
import threading
from pathlib import Path

from starlette.concurrency import run_in_threadpool
from starlette.requests import Request
from starlette.responses import FileResponse, JSONResponse, Response
from starlette.routing import Route

from panko import modes
from panko.anki.sync import PREFIX
from panko.examples import needs_example
from panko.hub.jobs import Job, Jobs

ROUTES: list[Route] = []
JOBS: Jobs | None = None
EXPECTED = (ValueError, KeyError, FileNotFoundError, FileExistsError, PermissionError, RuntimeError)


class Req:
    def __init__(self, request: Request | None, body: dict):
        self.path = dict(request.path_params) if request else {}
        self.query = dict(request.query_params) if request else {}
        self.body = body
        self.base = str(request.base_url) if request else ""

    @classmethod
    def again(cls, replay: dict) -> Req:
        """The request that started a job, to start it again after a restart."""
        r = cls(None, dict(replay.get("body") or {}))
        r.path, r.query, r.base = dict(replay.get("path") or {}), dict(replay.get("query") or {}), replay.get("base", "")
        return r


HANDLERS: dict[str, object] = {}
_asked = threading.local()          # the request a handler is answering, so a job it starts can be started again


def _answer(fn, req: Req, replay: dict):
    _asked.replay = replay
    try:
        return fn(req)
    finally:
        _asked.replay = None


def _json(data, status: int = 200) -> Response:
    text = json.dumps(data, ensure_ascii=False, default=str)
    from panko.config import ROOT, hosted
    if hosted():    # the server's own layout isn't shown: paths in the user's folder go relative to it
        text = text.replace(str(ROOT) + "/", "").replace(json.dumps(str(ROOT))[1:-1], "")
    return Response(text, status_code=status, media_type="application/json")


def api(method: str, path: str):
    """Register `fn(req)` (run in a worker thread) under /api`path`."""
    def deco(fn):
        async def endpoint(request: Request):
            body = {}
            if request.method in ("POST", "PATCH", "PUT", "DELETE"):
                raw = await request.body()
                try:
                    body = json.loads(raw) if raw else {}
                except json.JSONDecodeError:
                    return _json({"error": "the request body isn't JSON"}, 400)
            req = Req(request, body)
            replay = {"handler": fn.__name__, "path": req.path, "query": req.query, "body": body, "base": req.base}
            try:
                res = await run_in_threadpool(_answer, fn, req, replay)
            except KeyError as e:
                return _json({"error": str(e.args[0]) if e.args else "not found"}, 404)
            except PermissionError as e:
                return _json({"error": str(e)}, 403)
            except EXPECTED as e:
                return _json({"error": str(e)}, 400)
            return res if isinstance(res, Response) else _json(res)
        ROUTES.append(Route("/api" + path, endpoint, methods=[method]))
        assert fn.__name__ not in HANDLERS, f"two hub handlers named {fn.__name__}"
        HANDLERS[fn.__name__] = fn
        return fn
    return deco


def _jobs() -> Jobs:
    assert JOBS is not None
    return JOBS


# steps that add files (downloads, packages, audio, pictures, pages): stopped while the Panko is at its quota.
# Collecting finished batches is never stopped: those answers are paid for already.
GROWS = {"export", "publish", "library", "audio", "draw", "pictures-apply", "picture-search", "add-deck", "refs", "run",
         "transcribe", "pictures"}


def _start(kind: str, title: str, fn, paid: bool = False) -> dict:
    if kind in GROWS:
        from panko.config import not_full
        not_full()
    return {"job": _jobs().submit(kind, title, fn, paid, replay=getattr(_asked, "replay", None)).view()}


def resume(jid: str, answer: dict | None = None) -> dict:
    """Start an interrupted job again with the request that started it. The steps keep what they finished (answers
    in the model cache, audio, saved searches, ingested units), so only what's left is done. A paid one is priced
    again first, like any paid step: without `answer` {"confirm": true, "budget", "batch"} it returns the estimate."""
    old = _jobs().get(jid)
    if not old:
        raise KeyError(f"no job {jid}")
    if not old.resumable():
        raise ValueError("only a job a restart interrupted can be resumed" if not old.resumed_as
                         else f"already resumed as job {old.resumed_as}")
    fn = HANDLERS.get(old.replay["handler"])
    if fn is None:
        raise ValueError("this kind of job can't be started again: start it from its page")
    body = dict(old.replay.get("body") or {})
    if old.paid:
        body.pop("confirm", None)
        body.update({k: v for k, v in (answer or {}).items() if k in ("confirm", "budget", "batch")})
    replay = {**old.replay, "body": body, "resumed": old.replay.get("resumed", 0) + 1}
    res = _answer(fn, Req.again(replay), replay)
    if isinstance(res, dict) and "estimate" in res:
        return res
    new = (res or {}).get("job") if isinstance(res, dict) else None
    if not new:
        old.resumed_as = "-"            # nothing left to do (it finished what it could before the restart)
        _jobs().save()
        return {"job": None, "note": "nothing left to do"}
    old.resumed_as = new["id"]
    _jobs().save()
    return res


AUTO_RESUMES = 1      # a free job is started again by itself once; if it is cut off again, it waits for you


def resume_interrupted() -> list[str]:
    """After a restart: start again the free jobs it cut off. Paid ones wait for you (a button on the jobs page)."""
    started = []
    for j in _jobs().interrupted():
        if j.paid or j.replay.get("resumed", 0) >= AUTO_RESUMES:
            continue
        try:
            r = resume(j.id)
            if r.get("job"):
                started.append(r["job"]["id"])
        except Exception as e:  # noqa: BLE001  one that can't start again stays interrupted, with the reason
            j.say(f"— couldn't start it again: {e}")
            _jobs().save()
    return started


def _store():
    from panko.store import Store
    return Store()


def _config_ready() -> bool:
    from panko import setup
    return setup.CONFIG.exists()


def _reload():
    """After the config changed: settings and everything read from them are read again."""
    from panko import config, evidence
    config.settings.cache_clear()
    evidence._references.cache_clear()
    evidence._INDEX.clear()


def _shown(p) -> str:
    """A path for the page: on the server, relative to the user's folder (the server's own layout isn't shown)."""
    from panko.config import ROOT, hosted
    if not hosted() or not p:
        return str(p)
    p = Path(p)
    return "" if p == ROOT or not p.is_relative_to(ROOT) else str(p.relative_to(ROOT))


def _local_only(what: str):
    """Things that reach this computer's own apps (Anki, Finder) don't exist on the server."""
    from panko.config import hosted
    if hosted():
        raise PermissionError(f"{what} works in your own Panko, not on the server")


def _confirmed(req: Req) -> bool:
    return req.body.get("confirm") is True


def _budget(req: Req) -> float | None:
    b = req.body.get("budget")
    return float(b) if b not in (None, "") else None


# ---- meta, overview, readiness -------------------------------------------------------------------------------------

def _presets() -> list[dict]:
    from panko import setup
    out = []
    for slug in setup.presets():
        d = setup.defaults(slug)
        out.append({"slug": slug, "title": d["title"], "language": d["language"], "script": d["script"], "varieties": d["varieties"],
                    "translit": d["translit"], "wiktionary": d["wiktionary"]})
    return out


@api("GET", "/meta")
def meta(req: Req):
    from panko import help, lang, setup
    from panko.config import ROOT, hosted
    if not _config_ready():
        from panko.lang import known
        return {"config": False, "root": _shown(ROOT), "presets": _presets(), "defaults": setup.DEFAULTS,
                "known": known.names(),
                "profiles": [] if hosted() else setup.anki_profiles(), "hosted": hosted(), "help": help.links()}
    from panko.cards import build
    from panko.config import deck, language_of, languages, settings
    s = settings()
    L = s.get("learner", {})
    morph = {}
    try:
        from panko import providers
        morph = {v: p.name for p in providers.chain("morph") for v in p.dbs()}
    except Exception:  # an analyser that can't load must not stop the hub
        pass
    return {"config": True, "root": _shown(ROOT), "config_path": _shown(setup.CONFIG), "hosted": hosted(),
            "help": help.links(), "language": L.get("language", ""),
            "gloss_language": L.get("gloss_language", "English"), "romanised": lang.romanised(),
            "regions": L.get("regions", []), "topics": L.get("topics", []),
            "languages": [{"language": k, "varieties": vs} for k, vs in languages().items()],
            "varieties": [{"name": v, "title": v.replace("_", " ").title(), "language": language_of(v),
                           "script": lang.label(v), "rtl": lang.is_rtl(v),
                           "font": lang.font(v)[0], "deck": deck(v), "translit": build.shows_translit(v),
                           "analyser": morph.get(v, "")} for v in L.get("varieties", [])],
            "budget": s.get("llm", {}).get("budget_usd", 5)}


def _disk_parts() -> list[dict]:
    """What takes room in the Panko folder, biggest first; `clear` names the parts that can be emptied for free."""
    from panko import library
    from panko.config import CACHE, ROOT, folder_size
    from panko.hub import uploads_dir
    named = [("pictures", "pictures on your cards", ROOT / "data" / "media", None),
             ("audio", "audio (paid for: kept)", CACHE / "media", None),
             ("sources", "your sources and uploads", ROOT / "data" / "sources", None),
             ("pages", "pages of your sources, ready to read", CACHE / "pages", None),
             ("refs", "reference data (downloads again for free)", CACHE / "refs", None),
             ("exports", "Anki packages you made (make them again any time)", library.out_dir(), "exports"),
             ("library", "decks downloaded from the library (already added)", CACHE / "library", "library"),
             ("searches", "saved answers from the photo sites", CACHE / "images", "searches")]
    out, counted = [], 0
    for key, label, path, clear in named:
        try:
            inside = Path(path).resolve().is_relative_to(ROOT.resolve())
        except OSError:
            inside = False
        if not inside or uploads_dir() == path:
            continue
        n = folder_size(path)
        counted += n
        out.append({"key": key, "label": label, "bytes": n, "clear": bool(clear and n)})
    from panko.config import disk_use
    out.append({"key": "other", "label": "everything else (cards, settings, the rest of the cache)",
                "bytes": max(0, disk_use() - counted), "clear": False})
    return sorted(out, key=lambda x: -x["bytes"])


@api("GET", "/disk")
def disk(req: Req):
    """How full the Panko is (on the server, against the quota) and what takes room."""
    from panko.config import disk_use, quota_state
    return {"quota": quota_state(fresh=True), "used": disk_use(), "parts": _disk_parts()}


@api("POST", "/disk/clear")
def disk_clear(req: Req):
    """Empty a part that costs nothing to fill again: Anki packages, library downloads, saved photo-site answers."""
    import shutil

    from panko import library
    from panko.config import CACHE, ROOT, disk_use
    where = {"exports": library.out_dir(), "library": CACHE / "library", "searches": CACHE / "images"}
    part = str(req.body.get("part", ""))
    if part not in where:
        raise ValueError(f"only {', '.join(where)} can be emptied here")
    path = Path(where[part])
    if not path.resolve().is_relative_to(ROOT.resolve()):
        raise PermissionError("that folder isn't in your Panko folder: empty it yourself")
    before = disk_use()
    for p in path.iterdir() if path.exists() else []:
        shutil.rmtree(p) if p.is_dir() and not p.is_symlink() else p.unlink(missing_ok=True)
    after = disk_use()
    return {"freed": max(0, before - after), "used": after}


@api("GET", "/overview")
def overview(req: Req):
    from panko import llm, work
    st = _store()
    counts: dict[str, dict] = {}
    for e in st.entries(None):
        c = counts.setdefault(e["variety"], {"candidate": 0, "active": 0, "retired": 0, "duplicate": 0, "rejected": 0,
                                             "doubtful": 0, "in_anki": 0, "no_picture": 0, "no_example": 0})
        c[e["status"]] += 1
        if e["status"] == "retired":
            c[_shown_status(e)] += 1
        if e["status"] == "candidate" and "panko::doubtful" in e.get("tags", []):
            c["doubtful"] += 1
        if e["status"] == "active" and not e.get("image") and e.get("picture_pref") != "none":
            c["no_picture"] += 1
        if e["status"] != "retired" and needs_example(e) and not e.get("examples"):
            c["no_example"] += 1
    linked = dict(st.db.execute("SELECT e.variety, COUNT(*) FROM anki a JOIN entries e ON e.id = a.entry_id "
                                "GROUP BY e.variety").fetchall())
    for v, n in linked.items():
        counts.setdefault(v, {}).update(in_anki=n)
    srcs = _sources()
    month = dt.date.today().replace(day=1).isoformat()
    steps = []
    for sid, s in srcs.items():
        if s["submitted"]:
            steps.append({"text": f"{s['submitted']} unit{'s' if s['submitted'] != 1 else ''} of {s['title']} ready to ingest", "go": f"#/sources/{sid}"})
        if s["held"]:
            steps.append({"text": f"{s['title']}: {s['held']} unit{'s' if s['held'] != 1 else ''} with items to decide", "go": f"#/sources/{sid}"})
    cand = sum(c.get("candidate", 0) for c in counts.values())
    if cand:
        steps.append({"text": f"{cand} candidate{'s' if cand != 1 else ''} waiting in the inbox",
                      "go": "#/cards?status=candidate"})
    since = (dt.date.today() - dt.timedelta(days=13)).isoformat()
    added = dict(st.db.execute("SELECT substr(created, 1, 10) d, COUNT(*) FROM entries WHERE created >= ? GROUP BY d",
                               (since,)).fetchall())
    days = [(dt.date.today() - dt.timedelta(days=13 - i)).isoformat() for i in range(14)]
    return {"counts": counts, "sources": srcs, "spend": {"all": llm.usage()["usd"], "month": llm.usage(month)["usd"]},
            "added": [{"day": d, "n": added.get(d, 0)} for d in days], "steps": steps, "jobs": [j.view(tail=3) for j in _jobs().busy()],
            "batches": len(json.loads(llm._batches_file().read_text(encoding="utf-8"))) if llm._batches_file().exists() else 0,
            "work_dir": str(work.WORK), "modes": modes.state(), "quota": _quota()}


def _quota():
    from panko.config import quota_state
    return quota_state()


@api("GET", "/readiness")
def readiness(req: Req):
    from panko import setup
    return {"rows": [{"what": w, "ok": ok, "detail": d} for w, ok, d in setup.check()]}


@api("GET", "/usage")
def usage(req: Req):
    from panko import llm
    month = dt.date.today().replace(day=1).isoformat()
    f = llm._usage_file()
    days: dict[str, float] = {}
    recent = []
    if f.exists():
        for line in f.read_text(encoding="utf-8").splitlines():
            r = json.loads(line)
            days[r["at"][:10]] = days.get(r["at"][:10], 0) + r["cost"]
            recent.append(r)
    return {"all": llm.usage(), "month": llm.usage(month), "days": [{"day": d, "usd": round(v, 4)}
                                                                    for d, v in sorted(days.items())[-60:]],
            "recent": [{k: r.get(k) for k in ("at", "task", "model", "cost", "batch", "id")} for r in recent[-40:][::-1]],
            "budget": llm.budget_default()}


# ---- jobs ----------------------------------------------------------------------------------------------------------

@api("GET", "/jobs")
def jobs(req: Req):
    return {"jobs": [j.view(tail=1) for j in _jobs().all()[:60]]}


@api("GET", "/jobs/{jid}")
def job(req: Req):
    j = _jobs().get(req.path["jid"])
    if not j:
        raise KeyError(f"no job {req.path['jid']}")
    return j.view(tail=int(req.query.get("tail", 600)))


@api("POST", "/jobs/{jid}/cancel")
def cancel(req: Req):
    return {"cancelled": _jobs().cancel(req.path["jid"])}


@api("POST", "/jobs/{jid}/resume")
def resume_job(req: Req):
    return resume(req.path["jid"], req.body)


# ---- sources -------------------------------------------------------------------------------------------------------

def _sources() -> dict:
    from panko import work
    out = {}
    for sid, s in work.sources().items():
        st = work.state(sid)
        out[sid] = {"id": sid, "title": s["title"], "kind": s["kind"], "type": s["type"], "date": s.get("date", ""),
                    "units": len(st), "added": s.get("added", ""),
                    **{k: sum(1 for v in st.values() if v == k) for k in ("todo", "submitted", "held", "ingested")},
                    "transcribe_first": s["type"] == "audio" and not s["units"]}
    return out


@api("GET", "/sources")
def sources(req: Req):
    """Sources in the queue (units to read), and the ones already in the store from before the queue existed."""
    queued = _sources()
    rows = _store().db.execute(
        "SELECT s.id, s.kind, s.title, s.date, s.trust, COUNT(DISTINCT g.entry_id) FROM sources s "
        "LEFT JOIN sightings g ON g.source_id = s.id GROUP BY s.id ORDER BY s.trust DESC, s.title").fetchall()
    known = [{"id": r[0], "kind": r[1], "title": r[2], "date": r[3] or "", "trust": r[4], "entries": r[5],
              "queued": r[0] in queued} for r in rows]
    return {"sources": list(queued.values()), "known": known}


@api("GET", "/sources/{sid}")
def source(req: Req):
    from panko import work
    sid = req.path["sid"]
    s = work.source(sid)
    st = work.state(sid)
    units = []
    for u, v in st.items():
        r = work.result(sid, u) or {}
        units.append({"unit": u, "state": v, "items": len(r.get("items", [])),
                      "page": work.book_page(s, u) if s["type"] in ("pdf", "images") else None})
    info = {k: v for k, v in s.items() if k not in ("files",)}
    if s["type"] == "audio":
        info["minutes"] = round(s.get("duration", 0) * len(s.get("tracks", [])) / 60, 1)
    try:
        from panko import providers
        llm_ready = bool(providers.chain("llm"))
    except Exception:      # a provider that can't load means no API mode, not a broken page
        llm_ready = False
    return {"source": info, "units": units, "pending": work.pending(sid), "llm_ready": llm_ready}


@api("GET", "/sources/{sid}/units/{unit}")
def unit(req: Req):
    from panko import work
    sid, u = req.path["sid"], req.path["unit"]
    p = work.page(sid, u)
    r = work.result(sid, u) or {}
    return {"unit": u, "state": work.state(sid).get(u), "page": p.get("page"), "text": p.get("text", ""),
            "layer": p.get("layer", ""), "layer_state": p.get("layer_state", ""), "layer_note": p.get("layer_note", ""),
            "rows": p.get("rows"), "image": f"/api/sources/{sid}/units/{u}/image" if p.get("image") else "",
            "items": r.get("items", []), "held": r.get("held", []), "dropped": r.get("dropped", [])}


@api("GET", "/sources/{sid}/units/{unit}/image")
def unit_image(req: Req):
    from panko import work
    p = work.page(req.path["sid"], req.path["unit"])
    if not p.get("image"):
        raise KeyError("this unit has no image")
    return FileResponse(p["image"])


@api("GET", "/anki/decks")
def anki_decks(req: Req):
    """The decks in your Anki, read from a copy of its files (no add-on, nothing in Anki changes)."""
    from panko.anki import local
    from panko.setup import anki_profiles
    why = local.why_not()
    if why:
        return {"available": False, "why": why, "decks": []}
    profile = req.query.get("profile", "")
    c = local.collection(profile)
    return {"available": True, "why": "", "profile": c.parent.name if c else profile, "profiles": anki_profiles(),
            "decks": local.decks(profile)}


@api("POST", "/sources")
def add_source(req: Req):
    """Register a source by path (`path`), or export an Anki deck (`deck`, a job: Anki must be open)."""
    from panko import work
    b = req.body
    kind, title = b.get("kind") or "notes", (b.get("title") or "").strip()
    if not title:
        raise ValueError("give the source a title")
    sid = b.get("id", "")
    if not sid:     # a second source with the same title gets its own id instead of replacing the first
        taken, base = work.sources(), work.slug(title)
        sid = next(c for c in [base, *(f"{base}-{i}" for i in range(2, 1000))] if c not in taken)
    opts = dict(sid=sid, date=b.get("date", ""), trust=int(b.get("trust") or 70))
    extra = dict(page_offset=int(b.get("page_offset") or 0), first=int(b.get("first_page") or 1),
                 last=int(b.get("last_page") or 0), tracks=[t for t in b.get("tracks", []) if t],
                 speakers=[x.strip() for x in (b.get("speakers") or "").split(",") if x.strip()],
                 learner=b.get("learner", ""), transcript=b.get("transcript", ""), variety=b.get("variety", ""))
    if b.get("deck"):
        _local_only("reading a deck from Anki")

        def run(job: Job):
            from panko.anki import local
            if local.collection(b.get("profile", "")):        # Anki's own files: no add-on, Anki open or not
                path, d = local.to_json(b["deck"], work.WORK / "decks", b.get("profile", ""))
            else:                                              # no Anki folder here: the MCP add-on, if it's set up
                from panko.anki.export import export_deck
                path = work.WORK / "decks" / f"{work.slug(b['deck'])}.json"
                d = export_deck(b["deck"], path)
            job.say(f"read {len(d['notes'])} notes ({sum(n['studied'] for n in d['notes'])} studied)")
            s = work.add_source(str(path), kind or "deck", title, opts["sid"], opts["date"], opts["trust"],
                                variety=extra["variety"])
            return {"id": s["id"], "units": len(s["units"])}
        return _start("add-deck", f"Read deck {b['deck']}", run)
    if not b.get("path"):
        raise ValueError("give a file or folder")
    try:
        s = work.add_source(str(Path(b["path"].strip()).expanduser()), kind, title, opts["sid"], opts["date"],
                            opts["trust"], **extra)
    except FileNotFoundError as e:   # a tool Panko runs, rather than the file, can be what's missing
        tool = {"pdfinfo": "poppler (brew install poppler)", "ffprobe": "ffmpeg (brew install ffmpeg)"}.get(e.filename or "")
        raise ValueError(f"reading this needs {tool}" if tool else str(e)) from e
    return {"id": s["id"], "units": len(s["units"]), "type": s["type"], "rows": s.get("rows", 0),
            "studied": s.get("studied", 0)}


_REC: dict = {}      # the lesson being recorded on this Mac: {"rec": Recorder, "when", "title"}; "done": the last one saved
_REC_LOCK = threading.Lock()


def _rec_state() -> dict:
    from panko.config import hosted
    from panko.media import record
    why = "recording happens in your own Panko on your Mac, not on the server" if hosted() else record.missing()
    r = _REC.get("rec")
    return {"available": not why, "why": why, "recording": bool(r), "seconds": round(r.seconds) if r else 0,
            "title": _REC.get("title", ""), "app": r.app if r else "", "mic": getattr(r, "mic_used", "") if r else "",
            "done": _REC.get("done")}


def _rec_finish() -> dict:
    """Stop the recording, save both files and add them as a lesson source; once, whoever gets here first."""
    from panko.media import record
    with _REC_LOCK:
        r = _REC.get("rec")
        if not r:
            raise ValueError("nothing is being recorded")
        try:
            out = r.stop()
            s = record.add_as_source(out, _REC.get("when"), _REC.get("title", ""))
        finally:            # it shows as recording until it's saved (or failed)
            for k in ("rec", "when", "title"):
                _REC.pop(k, None)
        _REC["done"] = {"id": s["id"], "title": s["title"], "minutes": round(out["seconds"] / 60, 1),
                        "silent": out["silent"], "ended": out.get("ended", ""), "gaps": out.get("gaps", {}),
                        "call_stops": out.get("call_stops", [])}
        return _REC["done"]


@api("GET", "/record")
def record_state(req: Req):
    """Whether a lesson can be recorded here, and the one being recorded."""
    return _rec_state()


@api("GET", "/record/apps")
def record_apps(req: Req):
    """Open apps, to record only one's sound; and the microphones."""
    from panko.media import record
    _local_only("recording a lesson")
    return {"apps": record.apps(), "mics": record.mics()}


@api("POST", "/record/start")
def record_start(req: Req):
    """{"title", "app"}: start recording the call's sound and your microphone (macOS asks for permission once)."""
    from panko.media import record
    _local_only("recording a lesson")
    if _REC.get("rec"):
        raise ValueError("a lesson is already being recorded")
    when = dt.datetime.now()
    r = record.Recorder(record.folder_for(when), app=str(req.body.get("app") or ""))
    try:
        r.start()
    except record.RecordError as e:
        raise ValueError(str(e)) from e
    _REC.update(rec=r, when=when, title=str(req.body.get("title") or "").strip())
    _REC.pop("done", None)

    def watch():        # it stopped itself (disk nearly full, hours on): save it all the same
        r.done.wait()
        if r.ended and _REC.get("rec") is r:
            try:
                _rec_finish()
            except ValueError:
                pass
    threading.Thread(target=watch, daemon=True).start()
    return _rec_state()


@api("POST", "/record/stop")
def record_stop(req: Req):
    """Stop, save both files and add them as a lesson source (next: transcribe it)."""
    return _rec_finish()


@api("POST", "/sources/{sid}/estimate")
def run_estimate(req: Req):
    from panko import pipeline
    return pipeline.estimate(req.path["sid"], req.body.get("units") or None, int(req.body.get("n") or 5))


@api("POST", "/sources/{sid}/run")
def run_source(req: Req):
    """API mode on the next units (paid): estimate unless `confirm`."""
    from panko import pipeline
    sid, units, n = req.path["sid"], req.body.get("units") or None, int(req.body.get("n") or 5)
    if not _confirmed(req):
        return {"estimate": pipeline.estimate(sid, units, n)}
    batch, budget = bool(req.body.get("batch")), _budget(req)

    def run(job: Job):
        r = pipeline.run(sid, units, n, batch=batch, budget=budget, store=_store())
        job.say(f"done {len(r['done'])}, waiting {len(r['waiting'])}, failed {len(r['failed'])}; spent ${r['spent']:.2f}")
        return r
    return _start("run", f"Run {n if not units else len(units)} unit(s) of {sid}", run, paid=True)


@api("POST", "/sources/{sid}/transcribe")
def transcribe(req: Req):
    from panko import work
    sid = req.path["sid"]
    s = work.source(sid)
    if s["type"] != "audio":
        raise ValueError(f"{sid} isn't a recording")
    mins = round(s["duration"] * len(s["tracks"]) / 60, 1)
    if not _confirmed(req):
        return {"estimate": {"tracks": len(s["tracks"]), "minutes": mins}}
    return _start("transcribe", f"Transcribe {s['title']}", lambda job: {"units": work.transcribe(sid)["units"]},
                  paid=True)


@api("POST", "/sources/{sid}/ingest")
def ingest(req: Req):
    from panko import work
    sid = req.path["sid"]

    def run(job: Job):
        r = work.ingest_source(sid, _store())
        job.say(f"{r['new']} new candidates, {r['known']} known, {r['dropped']} dropped, {r['merged']} merged, "
                f"{len(r['homographs'])} homographs, {len(r['held'])} held"
                + (f", {len(r['rejected_again'])} you'd rejected kept out" if r.get("rejected_again") else ""))
        return r
    return _start("ingest", f"Ingest {sid}", run)


@api("POST", "/sources/{sid}/decide")
def decide(req: Req):
    from panko import work
    b = req.body
    return work.decide(req.path["sid"], b["unit"], b["ar"], b.get("known_id", ""), bool(b.get("distinct")))


# ---- entries -------------------------------------------------------------------------------------------------------

SET_ASIDE = ("duplicate", "rejected")


def _shown_status(e: dict) -> str:
    """In the store a card set aside is "retired"; the hub says which kind: a duplicate, or a word you rejected."""
    if e["status"] != "retired":
        return e["status"]
    return "duplicate" if e.get("merged_into") else "rejected"


def _audio_ready(e: dict) -> bool:
    """The headword's audio is made for the current voices (or a native clip has it): checked in the cache, free."""
    from panko.anki.sync import PREFIX
    from panko.media import audio
    todo: list = []
    return audio.speak(e["ar"].rstrip(".؟?"), e["variety"], PREFIX, dry=todo) is not None and not todo


def _flags(e: dict, linked: set) -> list[str]:
    """What a card lacks (shown on its row) and what it has (`has-…`, for the filter only)."""
    if e["status"] == "retired":      # the tab already says why it's there
        return []
    f = []
    if "panko::doubtful" in e.get("tags", []):
        f.append("doubtful")
    v = (e.get("check") or {}).get("verdict")
    if v and v not in ("ok", "fix", "doubtful"):
        f.append(v)
    if (e.get("check") or {}).get("morph"):
        f.append("check")
    if not e.get("image") and e.get("picture_pref") != "none":
        f.append("no-picture")
    if needs_example(e) and not e.get("examples"):
        f.append("no-example")
    if e["id"] in linked:
        f.append("in-anki")
    f.append("has-audio" if _audio_ready(e) else "no-audio")
    if e.get("image"):
        f.append("has-picture")
    if e.get("examples"):
        f.append("has-example")
    return f


def _match(e: dict, q: str) -> bool:
    from panko import lang
    key = lang.bare(q)
    hay = " ".join([lang.bare(e["ar"]), (e.get("tl") or "").lower(), (e.get("gloss") or "").lower(), e["id"],
                    " ".join(e.get("tags", [])).lower()])
    return all(w in hay for w in key.split()) or q.lower() in hay


@api("GET", "/entries")
def entries(req: Req):
    q = req.query
    st = _store()
    status = q.get("status", "candidate")
    status = "rejected" if status == "retired" else status          # old links
    es = st.entries(None if status == "all" else "retired" if status in SET_ASIDE else status, q.get("variety") or None)
    if status in SET_ASIDE:
        es = [e for e in es if _shown_status(e) == status]
    linked = {r[0] for r in st.db.execute("SELECT entry_id FROM anki")}
    flag, tag, text = q.get("flag", ""), q.get("tag", ""), q.get("q", "").strip()
    if q.get("source"):
        seen = {r[0] for r in st.db.execute("SELECT entry_id FROM sightings WHERE source_id = ?", (q["source"],))}
        es = [e for e in es if e["id"] in seen]
    if q.get("kind") in ("word", "phrase"):
        es = [e for e in es if e["kind"] == q["kind"]]
    rows, flag_counts = [], {}
    for e in es:
        fl = _flags(e, linked)
        for f in fl:
            flag_counts[f] = flag_counts.get(f, 0) + 1
        if flag and flag not in fl:
            continue
        if tag and not any(t.startswith(tag) for t in e.get("tags", [])):
            continue
        if text and not _match(e, text):
            continue
        rows.append({"id": e["id"], "status": _shown_status(e), "variety": e["variety"], "kind": e["kind"], "ar": e["ar"],
                     "tl": e.get("tl", ""), "gloss": e.get("gloss", ""), "pos": e.get("pos", ""), "flags": fl,
                     "updated": e.get("updated", ""), "image": (e.get("image") or {}).get("file", "")})
    sort = q.get("sort", "id")
    if sort == "word":
        rows.sort(key=lambda r: r["ar"])
    elif sort == "gloss":
        rows.sort(key=lambda r: r["gloss"].lower())
    elif sort == "recent":
        rows.sort(key=lambda r: r["updated"], reverse=True)
    if q.get("ids") == "1":       # every match, for "select all": the ids, and which of them are doubtful
        return {"total": len(rows), "ids": [r["id"] for r in rows],
                "doubtful": [r["id"] for r in rows if "doubtful" in r["flags"]]}
    off, lim = int(q.get("offset", 0)), min(int(q.get("limit", 100)), 500)
    tags: dict[str, int] = {}
    for e in es:
        for t in e.get("tags", []):
            tags[t] = tags.get(t, 0) + 1
    return {"total": len(rows), "offset": off, "rows": rows[off:off + lim], "flags": flag_counts,
            "tags": sorted(tags.items(), key=lambda x: (-x[1], x[0]))[:200]}


@api("GET", "/entries/{eid}")
def entry(req: Req):
    from panko.store import EDITABLE
    st = _store()
    e = st.get(req.path["eid"])
    if not e:
        raise KeyError(f"no entry {req.path['eid']}")
    same = re.match(r"same as (\S+)", e.get("merged_into") or "")
    kept = st.get(same.group(1)) if same else None
    dups = st.duplicates_of(e["id"])
    seen = st.sightings(e["id"]) + [x for d in dups for x in st.sightings(d["id"])]   # its copies' sources count too
    return {"entry": e, "sightings": seen, "anki": st.link(e["id"]), "editable": sorted(EDITABLE),
            "kept": _brief(kept) if kept else None, "duplicates": [_brief(x) for x in dups],
            "also": [_brief(x) for i in e.get("merged_also", []) if (x := st.get(i))]}


def _brief(x: dict) -> dict:
    return {"id": x["id"], "ar": x["ar"], "tl": x.get("tl", ""), "gloss": x.get("gloss", ""), "status": x["status"]}


@api("PATCH", "/entries/{eid}")
def edit(req: Req):
    from panko.store import EDITABLE
    fields = req.body.get("fields", {})
    bad = sorted(set(fields) - EDITABLE)
    if bad:
        raise ValueError(f"can't edit {bad}")
    st = _store()
    e = st.get(req.path["eid"])
    if not e:
        raise KeyError(f"no entry {req.path['eid']}")
    st.put({**e, **fields})
    return {"id": e["id"], "changed": sorted(fields), "entry": st.get(e["id"])}


@api("POST", "/entries/activate")
def activate(req: Req):
    from panko.ingest import activate as act
    return {"activated": act(_store(), ids=list(req.body.get("ids", [])))}


@api("POST", "/entries/reject")
def reject(req: Req):
    st = _store()
    ids = list(req.body.get("ids", []))
    done = [i for i in ids if (e := st.get(i)) and e["status"] == "candidate"]
    for i in done:
        st.set_status(i, "retired", why="rejected in the inbox")
    return {"retired": done, "skipped": [i for i in ids if i not in done]}


@api("POST", "/entries/restore")
def restore(req: Req):
    """A rejected word back to the inbox (set-aside entries never reached Anki)."""
    st = _store()
    done = [i for i in req.body.get("ids", []) if (e := st.get(i)) and e["status"] == "retired" and not st.link(i)
            and not e.get("merged_into")]       # a duplicate belongs to the card that was kept
    for i in done:
        st.set_status(i, "candidate")
    return {"restored": done}


@api("GET", "/entries/{eid}/preview")
def preview(req: Req):
    from panko.hub import preview as P
    e = _store().get(req.path["eid"])
    if not e:
        raise KeyError(f"no entry {req.path['eid']}")
    side = req.query.get("side")
    dirs = media_dirs()
    c = P.cards(e, have=lambda name: any((d / name).is_file() for d in dirs))
    if side:        # one side as a document, for an iframe
        i = int(req.query.get("card", 0))
        card = c["cards"][min(i, len(c["cards"]) - 1)] if c["cards"] else {"front": "", "back": ""}
        body = P.inline_images(card[side], dirs)
        return Response(P.page(c["css"], body, req.query.get("theme", "")), media_type="text/html",
                        headers={"Cache-Control": "no-store", "Content-Security-Policy": f"sandbox allow-scripts; {P.CSP}"})
    return {**{k: v for k, v in c.items() if k != "css"}, "cards": [{"name": x["name"]} for x in c["cards"]]}


@api("GET", "/entries/{eid}/evidence")
def entry_evidence(req: Req):
    from panko import evidence
    e = _store().get(req.path["eid"])
    if not e:
        raise KeyError(f"no entry {req.path['eid']}")
    [r] = evidence.lookup([{"ar": e["ar"], "tl": e.get("tl", ""), "tl_alt": e.get("tl_alt", ""), "pos": e.get("pos", ""),
                            "gloss": e.get("gloss", ""), "variety": e["variety"]}])
    r["near"] = [n for n in r["near"] if n["id"] != e["id"]]
    r["same_letters"] = [n for n in r["same_letters"] if n["id"] != e["id"]]
    if r.get("panko") and r["panko"]["id"] == e["id"]:
        r["panko"] = None
    return r


@api("POST", "/entries/{eid}/audio")
def entry_audio(req: Req):
    """The entry's audio: what's missing (free) or, with confirm, generate it (paid, then cached for sync)."""
    from panko.cards import build
    from panko.media import audio
    e = _store().get(req.path["eid"])
    if not e:
        raise KeyError(f"no entry {req.path['eid']}")
    dry = audio.DryRun(prefix=PREFIX)
    build.to_note(e, dry)
    est = {"clips": len(dry.todo), "characters": sum(len(t) for _, t in dry.todo)}
    if not _confirmed(req) or not dry.todo:
        return {"estimate": est}
    return _start("audio", f"Audio for {e['ar']}", lambda job: (build.to_note(e, audio.Narrator(prefix=PREFIX)),
                                                               est)[1], paid=True)


# ---- checks, examples, clashes -------------------------------------------------------------------------------------

@api("POST", "/verify")
def verify(req: Req):
    from panko import checks
    status, apply = req.body.get("status", "candidate"), bool(req.body.get("apply"))
    st = ("candidate", "active") if status == "all" else (status,)

    def run(job: Job):
        m = {v: p.name for p in __import__("panko.providers", fromlist=["chain"]).chain("morph") for v in p.dbs()}
        job.say("analysers: " + (", ".join(f"{v} ({n})" for v, n in m.items()) or "none ready"))
        r = checks.run(_store(), st, apply=apply)
        job.say(f"checked {r['checked']}: {r['fine']} fine, {len(r['doubtful'])} doubtful, {len(r['listed'])} listed; "
                f"{len(r['ungrounded'])} words in no reference" + (f"; tagged {r['tagged']}" if apply else ""))
        return {**r, "analysers": m, "applied": apply}
    return _start("verify", "Check with tools" + (" and tag" if apply else ""), run)


def _llm_ready() -> bool:
    from panko import providers
    try:
        return bool(providers.chain("llm"))
    except Exception:  # noqa: BLE001  a provider that can't load: not ready
        return False


@api("GET", "/examples")
def examples_state(req: Req):
    """Cards that still need an example sentence (status active or candidate, optionally one tag)."""
    from panko import examples as ex
    st, status, tag = _store(), req.query.get("status", "active"), req.query.get("tag", "")
    every = ex.todo(st, status)
    tags: dict[str, int] = {}
    for e in every:
        for t in e.get("tags", []):
            tags[t] = tags.get(t, 0) + 1
    es = [e for e in every if not tag or tag in e.get("tags", [])]
    return {"todo": len(es), "status": status, "llm_ready": _llm_ready(),
            "cards": [{k: e.get(k, "") for k in ("id", "kind", "ar", "tl", "gloss", "variety")} for e in es],
            "tags": sorted(tags.items(), key=lambda x: (-x[1], x[0]))[:80],
            "other": len(ex.todo(st, "candidate" if status == "active" else "active"))}


@api("POST", "/examples")
def examples(req: Req):
    from panko import examples as ex
    st = _store()
    status, want = req.body.get("status", "candidate"), int(req.body.get("want") or 1)
    es = ex.todo(st, status, req.body.get("ids") or None, req.body.get("tag", ""), want)
    if not _confirmed(req):
        return {"estimate": ex.estimate(es, st, want) if es else {"entries": 0, "usd": 0, "usd_batch": 0}}
    batch, budget = bool(req.body.get("batch")), _budget(req)

    def run(job: Job):
        r = ex.run(es, _store(), want, batch=batch, budget=budget)
        job.say(f"{r['added']} examples on {r['entries']} of {len(es)} entries; none for {len(r['skipped'])}")
        return r
    return _start("examples", f"Examples for {len(es)} {status} entries", run, paid=True)


def _clash_path() -> Path:
    from panko.config import ROOT
    return ROOT / "data" / "work" / "clashes.json"


def _clash_groups(every: bool) -> list[dict]:
    """Clash groups (touching the inbox unless `every`), less the ones you called fine."""
    from panko import clashes
    st = _store()
    groups = clashes.find(st, None if every else [e["id"] for e in st.entries("candidate")])
    return clashes.open_groups(groups, _clash_path())


@api("GET", "/clashes")
def clashes_list(req: Req):
    from panko import clashes
    groups = _clash_groups(bool(req.query.get("all")))
    saved = clashes.load(_clash_path())
    for g in groups:
        g["key"] = clashes.key(g)
    return {"groups": groups[:200], "total": len(groups), "decisions": saved,
            "undecided": len(clashes.undecided(groups, saved)), "fine": len(clashes.fine(_clash_path()))}


CHOICES = ("keep", "gloss", "recognition", "same")


@api("POST", "/clashes/choose")
def clashes_choose(req: Req):
    """Your choice for one card: {"id", "choice": keep | gloss (with "gloss") | recognition | same (with "same"), or
    "" to clear it}. Saved with the model's decisions, marked as yours, so the model leaves it alone."""
    from panko import clashes
    eid, choice = str(req.body.get("id") or ""), req.body.get("choice") or ""
    st = _store()
    if not st.get(eid):
        raise KeyError(f"no entry {eid}")
    saved = clashes.load(_clash_path())
    if not choice:
        saved.pop(eid, None)
    elif choice not in CHOICES:
        raise ValueError(f"choose one of {', '.join(CHOICES)}")
    elif choice == "gloss":
        gloss = str(req.body.get("gloss") or "").strip()
        if not gloss:
            raise ValueError("what should the new gloss be?")
        saved[eid] = {"gloss": gloss, "by": "you"}
    elif choice == "same":
        other = str(req.body.get("same") or "")
        if not st.get(other) or other == eid:
            raise ValueError("the same word as which card?")
        saved[eid] = {"same": other, "drop": f"the same word as {other}", "by": "you"}
    else:
        saved[eid] = {"keep": True, "by": "you"} if choice == "keep" else {"cards": ["recognition"], "note": "", "by": "you"}
    clashes.save(saved, _clash_path())
    return {"decision": saved.get(eid)}


@api("POST", "/clashes/fine")
def clashes_fine(req: Req):
    """A group you're happy with as it is ({"key"}, or with "undo"). Its cards' saved decisions go, so nothing is applied
    to them; the group comes back if a new card joins it."""
    from panko import clashes
    k = str(req.body.get("key") or "")
    if not k:
        raise ValueError("which group?")
    clashes.mark_fine(_clash_path(), k, undo=bool(req.body.get("undo")))
    if not req.body.get("undo"):
        saved = clashes.load(_clash_path())
        clashes.save({i: d for i, d in saved.items() if i not in k.split("|")}, _clash_path())
    return {"fine": len(clashes.fine(_clash_path()))}


@api("POST", "/clashes/decide")
def clashes_decide(req: Req):
    from panko import clashes
    groups = clashes.undecided(_clash_groups(bool(req.body.get("all"))), clashes.load(_clash_path()))
    if not _confirmed(req):
        return {"estimate": clashes.estimate(groups) if groups else {"groups": 0, "usd": 0, "usd_batch": 0}}
    budget = _budget(req)

    def run(job: Job):
        d = clashes.decide(groups, budget=budget)
        clashes.save(clashes.merge(clashes.load(_clash_path()), d), _clash_path())
        job.say(f"{len(groups)} groups decided; look them over, then apply")
        return {"decisions": d}
    return _start("clashes", f"Decide {len(groups)} gloss clashes", run, paid=True)


@api("POST", "/clashes/apply")
def clashes_apply(req: Req):
    """Apply the saved decisions; the ones applied leave the file (choices to keep a card stay)."""
    from panko import clashes
    if req.body.get("decisions"):
        return clashes.apply(_store(), req.body["decisions"])
    saved = clashes.load(_clash_path())
    rep = clashes.apply(_store(), saved)
    clashes.save({i: d for i, d in saved.items() if d.get("keep")}, _clash_path())
    return rep


# ---- library -------------------------------------------------------------------------------------------------------

@api("GET", "/library")
def library_state(req: Req):
    """The library's decks, with what fits this Panko and what you have. A library that can't be reached says why."""
    from panko import library
    src = library.index_source()
    out = {"source": src, "dir": _shown(library_dir_safe()), "decks": [], "error": "", "mine": _mine()}
    if not src:
        out["error"] = "no library set"
        return out
    try:
        out["decks"] = library.decks()
    except Exception as e:  # noqa: BLE001  offline, a bad index: shown, never fatal
        out["error"] = str(e) or type(e).__name__
    return out


def library_dir_safe():
    from panko import library
    try:
        return library.library_dir()
    except Exception:  # noqa: BLE001
        return ""


@api("POST", "/library/get")
def library_get(req: Req):
    """Download a deck (sha256 checked) and import it through the normal ingest, as a job."""
    from panko import library
    did, activate = str(req.body.get("id", "")), bool(req.body.get("activate"))
    d = next((x for x in library.decks() if x["id"] == did), None)
    if not d:
        return JSONResponse({"error": "no such deck in the library"}, 404)
    from panko.config import room_for
    room_for(2 * sum(int(f.get("bytes") or 0) for f in d.get("files", []) if f.get("kind") == "pack"))  # zip + media

    def run(job: Job):
        step = {"at": -1}

        def progress(done, total):
            pct = int(done * 100 / total) if total else 0
            if pct // 10 != step["at"]:
                step["at"] = pct // 10
                job.say(f"downloaded {done / 1e6:.0f} of {total / 1e6:.0f} MB" if total else f"downloaded {done / 1e6:.0f} MB")
        job.say(f"getting {d.get('title', did)} v{d.get('version', 1)}")
        r = library.get(did, activate=activate, store=_store(), progress=progress)
        job.say(f"{r['new']} new cards, {r['known']} you already had, {len(r['held'])} held for you to decide")
        return {k: r[k] for k in ("pack", "version", "new", "known", "activated", "other_varieties") if k in r} | \
            {"held": len(r["held"]), "rejected_again": len(r["rejected_again"])}
    return _start("library", f"Get {d.get('title', did)}", run)


# ---- publish --------------------------------------------------------------------------------------------------------

ORDER = ["panko.zip", "apkg", "index.json", "report.md"]
BUILT = re.compile(r"(?P<stem>[a-z0-9][a-z0-9-]{1,47}-v\d+)\.(?P<kind>panko\.zip|apkg|index\.json|report\.md)")


def _library_repo() -> tuple[str, bool]:
    """(the library repo, whether config names it: else the public one)."""
    from panko import library
    repo = library._lib().get("repo", "")
    return repo or library.PUBLIC_REPO, bool(repo)


def _built() -> list[dict]:
    """Decks built for the library earlier, newest first: [{stem, files [{name, kind, bytes}], made}]."""
    from panko import library
    by: dict[str, list] = {}
    d = library.out_dir()
    for f in d.iterdir() if d.is_dir() else []:
        if (m := BUILT.fullmatch(f.name)) and f.is_file():
            by.setdefault(m["stem"], []).append(f)
    out = []
    for stem, fs in by.items():
        entry = next((f for f in fs if f.name.endswith(".index.json")), None)
        try:
            meta = json.loads(entry.read_text(encoding="utf-8")) if entry else {}
        except (OSError, json.JSONDecodeError):
            meta = {}
        decks = [f for f in fs if f.name.endswith((".panko.zip", ".apkg"))]
        out.append({"stem": stem, "id": stem.rsplit("-v", 1)[0], "version": int(stem.rsplit("-v", 1)[1]),
                    "title": meta.get("title", stem), "made": max(f.stat().st_mtime for f in fs),
                    "entry": meta, "upload": library.upload_steps(meta, decks, None) if meta.get("id") else [],
                    "files": [{"name": f.name, "kind": BUILT.fullmatch(f.name)["kind"], "bytes": f.stat().st_size}
                              for f in sorted(fs, key=lambda f: ORDER.index(BUILT.fullmatch(f.name)["kind"]))]})
    return sorted(out, key=lambda b: -b["made"])


def _mine() -> dict[str, int]:
    """{deck id: the newest version you built} for the decks you made here."""
    mine: dict[str, int] = {}
    for b in _built():
        pid, v = b["stem"].rsplit("-v", 1)
        mine[pid] = max(mine.get(pid, 0), int(v))
    return mine


def _live() -> dict[str, int]:
    """{deck id: its version in the library}, or {} when the library can't be reached."""
    from panko import library
    try:
        return {d["id"]: int(d.get("version", 1)) for d in library.load_index().get("decks", []) if d.get("id")}
    except Exception:  # noqa: BLE001  offline: the page still works
        return {}


@api("GET", "/publish")
def publish_state(req: Req):
    """What a deck for the library can be made from: varieties and tags of your active cards, the library repo,
    the sources whose sentences may be shared, and the decks built before."""
    import importlib.util

    from panko import library
    from panko.config import settings
    es = [e for e in _store().entries("active") if "panko::doubtful" not in e.get("tags", [])]
    per: dict[str, int] = {}
    tags: dict[str, int] = {}
    for e in es:
        per[e["variety"]] = per.get(e["variety"], 0) + 1
        for t in e.get("tags", []):
            if not t.startswith("panko::"):
                tags[t] = tags.get(t, 0) + 1
    known = settings().get("learner", {}).get("varieties", [])
    repo, own = _library_repo()
    lib = library._lib()
    return {"varieties": [{"name": v, "cards": per.get(v, 0)} for v in dict.fromkeys([*known, *per])],
            "tags": sorted(([t, n] for t, n in tags.items()), key=lambda x: (-x[1], x[0]))[:80],
            "cards": len(es), "repo": repo, "own_repo": own, "licence": library.text_licence(),
            "public_sources": list(lib.get("public_sources", [])), "private_names": len(lib.get("private_names", [])),
            "apkg": importlib.util.find_spec("anki") is not None, "dir": _shown(library.out_dir()), "built": _built(),
            "live": _live()}


def _publish_args(req: Req) -> dict:
    b = req.body
    pid, title = str(b.get("id", "")).strip(), str(b.get("title", "")).strip()
    if not title:
        raise ValueError("give the deck a title")
    return {"pack_id": pid, "title": title, "varieties": [str(v) for v in b.get("varieties") or []] or None,
            "tag": str(b.get("tag", "")), "description": str(b.get("description", "")).strip(),
            "audio_files": bool(b.get("audio", True)), "version": _published_version(pid)}


def _published_version(pid: str) -> int | None:
    """The next version after the library's own and the ones built here, so a version is never made twice."""
    from panko import library
    try:
        seen = [int(d.get("version", 0)) for d in library.load_index().get("decks", []) if d.get("id") == pid]
    except Exception:  # noqa: BLE001  offline: the builds here still count
        seen = []
    seen += [int(m["stem"].rsplit("-v", 1)[1]) for f in (library.out_dir().iterdir() if library.out_dir().is_dir()
             else []) if (m := BUILT.fullmatch(f.name)) and m["stem"].rsplit("-v", 1)[0] == pid]
    return max(seen) + 1 if seen else None


@api("POST", "/publish/check")
def publish_check(req: Req):
    """What would go in the deck and what would be left out (nothing written, nothing spent)."""
    from panko import library
    return library.publish(**_publish_args(req), dry_run=True, store=_store())


@api("POST", "/publish/sources")
def publish_sources(req: Req):
    """{"public_sources": [...]}: the sources whose sentences may go in a published deck (saved in hub.toml)."""
    from panko.config import save_choices
    names = list(dict.fromkeys(str(n).strip() for n in req.body.get("public_sources") or [] if str(n).strip()))
    save_choices("library", {"public_sources": names})
    return {"public_sources": names}


@api("POST", "/publish")
def publish_build(req: Req):
    """Build the deck for the library (a job): the pack, the .apkg, its index entry and your report, ready to hand
    over. Panko never uploads anything."""
    from panko import library
    from panko.config import room_for
    args = _publish_args(req)
    check = library.publish(**args, dry_run=True, store=_store())
    import shutil
    need = 3 * check["bytes_estimate"] + (50 << 20)            # the pack, the .apkg and the .apkg's scratch room
    room_for(need)
    dest = library.out_dir()
    dest.mkdir(parents=True, exist_ok=True)
    if shutil.disk_usage(dest).free < need:
        raise ValueError(f"building it needs about {need / 1e6:,.0f} MB free in {_shown(dest)}: free some room, or "
                         "set [export] dir to a bigger disk")

    def run(job: Job):
        job.say(f"building {args['title']} v{check['version']}: {check['cards']} cards, {check['pictures']} pictures, "
                f"{check['audio']} audio clips")
        r = library.publish(**args, store=_store())
        files = [Path(f) for f in r["files"]] + [Path(r["entry"]), Path(r["report"])]
        entry = json.loads(Path(r["entry"]).read_text(encoding="utf-8"))
        job.say("made " + ", ".join(f"{f.name} ({f.stat().st_size / 1e6:.1f} MB)" for f in files[:-2]))
        repo, own = _library_repo()
        return {"version": r["version"], "cards": r["cards"], "stem": f"{args['pack_id']}-v{r['version']}",
                "files": [{"name": f.name, "kind": BUILT.fullmatch(f.name)["kind"], "bytes": f.stat().st_size}
                          for f in files], "entry": entry, "upload": r["upload"], "repo": repo, "own_repo": own,
                "apkg_skipped": r.get("apkg_skipped", "")}
    return _start("publish", f"Build {args['title']} for the library", run)


async def publish_file(request: Request):
    """A file built by /publish, as a download."""
    from panko import library
    name = request.path_params["name"]
    p = library.out_dir() / name
    if not BUILT.fullmatch(name) or not p.is_file():
        return JSONResponse({"error": "no such file"}, 404)
    kind = "application/json" if name.endswith(".json") else "text/markdown" if name.endswith(".md") \
        else "application/octet-stream"
    return FileResponse(p, filename=name, media_type=kind)


# ---- pictures ------------------------------------------------------------------------------------------------------

def _picture_cards(status: str, tag: str = "") -> list[dict]:
    from panko.media import choose, pictures
    st, done = _store(), choose.load_decisions()
    return [c for c in pictures.export(st, status=status) if c["id"] not in done
            and (not tag or tag in (st.get(c["id"]) or {}).get("tags", []))]


@api("GET", "/pictures")
def pictures_state(req: Req):
    from panko.media import choose
    status = req.query.get("status", "active")
    cards = _picture_cards(status, req.query.get("tag", ""))
    decisions = choose.load_decisions()
    st = _store()
    sheets: dict[str, dict] = {}

    def thumb(eid: str, d: dict) -> str:
        """The candidate the model chose, for a photo not downloaded yet (its thumbnail on the site)."""
        ph = d.get("photo")
        if not ph:
            return ""
        if ph["dir"] not in sheets:
            try:
                sheets[ph["dir"]] = json.loads((Path(ph["dir"]) / "cands.json").read_text(encoding="utf-8"))
            except (OSError, ValueError):
                sheets[ph["dir"]] = {}
        try:
            return sheets[ph["dir"]][eid][ph["index"]].get("thumb", "")
        except (KeyError, IndexError, TypeError):
            return ""

    rows = []
    for k, v in decisions.items():
        e = st.get(k) or {}
        im = e.get("image") if isinstance(e.get("image"), dict) else {}
        rows.append({"id": k, **v, "ar": e.get("ar", ""), "gloss": e.get("gloss", ""), "applied": bool(im),
                     "file": im.get("file", ""), "thumb": "" if im else thumb(k, v)})
    tags: dict[str, int] = {}
    for c in _picture_cards(status):
        for t in (st.get(c["id"]) or {}).get("tags", []):
            tags[t] = tags.get(t, 0) + 1
    none = sum(1 for e in st.entries(status) if e.get("picture_pref") == "none" and not e.get("image"))
    from panko import providers
    try:
        llm_ready = bool(providers.chain("llm"))
    except Exception:  # noqa: BLE001  a provider that can't load: not ready
        llm_ready = False
    from panko.media import reuse
    from panko.providers.imagegen import Generate
    saved = _searches()[0]
    reusable = reuse.matches(st, cards)
    for c in cards:
        c["searched"] = len(saved[c["id"]]) if c["id"] in saved else None
    return {"todo": len(cards), "cards": cards, "ids": [c["id"] for c in cards], "decisions": rows[::-1],
            "tags": sorted(tags.items(), key=lambda x: (-x[1], x[0]))[:80], "none": none,
            "drawings_waiting": len(_drawings_todo(st)), "draw_ready": Generate({}).ready(), "llm_ready": llm_ready,
            "searched": sum(1 for c in cards if c["searched"] is not None), "sources": _photo_sources(),
            "reuse": len(reusable), "reuse_sure": sum(1 for x in reusable if x["sure"])}


def _photo_sources() -> dict:
    """The photo sites in your [images] chain: those searched now, and those left out until you add their key."""
    from panko import providers
    from panko.config import settings
    out: dict[str, list] = {"ready": [], "need_key": []}
    if settings().get("images", {}).get("reuse", True):
        out["ready"].append(PHOTO_SITE["yours"])
    pool = providers.get("images", "pool")
    if pool is not None and pool.ready() and settings().get("images", {}).get("pool", True) is not False:
        out["ready"].append(PHOTO_SITE["pool"])
    for name in settings().get("images", {}).get("chain", []):
        p = providers.get("images", name)
        if p is None or not hasattr(p, "search"):
            continue
        out["ready" if p.ready() else "need_key"].append(PHOTO_SITE.get(name, name))
    return out


PHOTO_SITE = {"yours": "your own pictures", "pool": "pictures shared on this server", "source": "the source's own pages", "wikidata": "Wikidata", "commons": "Wikimedia Commons",
              "openverse": "Openverse", "pexels": "Pexels", "pixabay": "Pixabay", "inaturalist": "iNaturalist",
              "arasaac": "ARASAAC"}


def _drawings_file() -> Path:
    from panko.config import ROOT
    return ROOT / "data" / "pictures" / "drawings.json"


def _drawings_todo(st) -> dict[str, str]:
    """The drawing prompts waiting (data/pictures/drawings.json) for cards that still have no picture."""
    from panko.media import pictures
    p = _drawings_file()
    try:
        prompts = json.loads(p.read_text(encoding="utf-8")) if p.exists() else {}
    except ValueError:
        prompts = {}
    return pictures._todo(st, prompts, False)


@api("POST", "/pictures/draw")
def pictures_draw(req: Req):
    """Make the drawings that are waiting (paid, the [images.generate] provider with your key). Without `confirm`:
    how many, and the price if `usd_per_image` is set in [images.generate]."""
    from panko.config import settings
    from panko.media import pictures
    from panko.providers.imagegen import Generate
    st = _store()
    todo = _drawings_todo(st)
    gen = settings().get("images", {}).get("generate", {})
    if todo and not Generate({}).ready():
        from panko.providers.imagegen import BACKENDS
        raise ValueError(f"drawings need {BACKENDS.get(gen.get('provider', 'openai'), 'a key')}: add it in setup")
    each = gen.get("usd_per_image")
    if not _confirmed(req):
        est = {"cards": len(todo), "model": gen.get("model", ""), "quality": gen.get("quality", "")}
        return {"estimate": est | ({"usd": round(len(todo) * float(each), 2)} if each else
                                   {"price": "not set: add usd_per_image to [images.generate] to see it"})}
    budget = _budget(req)
    if each and budget:                           # never more drawings than the budget pays for
        todo = dict(list(todo.items())[:int(budget // float(each))])

    def run(job: Job):
        r = pictures.draw(todo, store=_store())
        bad = {k: v for k, v in r.items() if str(v).startswith("error")}
        job.say(f"drew {len(r) - len(bad)}, failed {len(bad)}" + (f": {next(iter(bad.values()))}" if bad else ""))
        return {"drawn": len(r) - len(bad), "failed": bad}
    return _start("draw", f"Make {len(todo)} drawings", run, paid=True)


def _chosen_dir() -> Path:
    from panko.config import ROOT
    return ROOT / "data" / "pictures" / "chosen"


_SEARCHES = threading.Lock()      # the search-all job and a search from the chooser write the same files


def _searches() -> tuple[dict, dict]:
    """Your own photo searches, kept: {card: candidates} (cands.json, what /pictures/choose reads) and {card: query}."""
    d = _chosen_dir()
    out = []
    for name in ("cands.json", "queries.json"):
        try:
            out.append(json.loads((d / name).read_text(encoding="utf-8")))
        except (OSError, ValueError):
            out.append({})
    return out[0], out[1]


def _save_searches(found: dict[str, tuple[str, list]]) -> None:
    """Keep these searches ({card: (query, candidates)}), next to the ones already kept."""
    if not found:
        return
    with _SEARCHES:
        cands, queries = _searches()
        for eid, (q, got) in found.items():
            cands[eid], queries[eid] = got, q
        d = _chosen_dir()
        d.mkdir(parents=True, exist_ok=True)
        for name, data in (("cands.json", cands), ("queries.json", queries)):
            tmp = d / f".{name}.tmp"
            tmp.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
            tmp.replace(d / name)


def _cards(n: int) -> str:
    return f"{n} card" + ("" if n == 1 else "s")


@api("POST", "/pictures/search")
def pictures_search(req: Req):
    """Search your photo sources for every card waiting for a picture, in the background (free: no model, no spend).
    The chooser then opens on each card's photos at once. Cards searched before are skipped unless `again`."""
    from panko.media import pictures
    status, tag = str(req.body.get("status", "active")), str(req.body.get("tag", ""))
    cards = _picture_cards(status, tag)
    if not req.body.get("again"):
        done = _searches()[0]
        cards = [c for c in cards if c["id"] not in done]
    if not cards:
        raise ValueError("every card waiting has been searched")
    src = _photo_sources()
    if not src["ready"]:
        raise ValueError("no photo source is ready: turn one on in card design")
    st = _store()
    asks = [(c["id"], pictures.query_for(st.get(c["id"]) or c)) for c in cards]   # the store stays in this thread

    def run(job: Job):
        from concurrent.futures import ThreadPoolExecutor
        job.say(f"searching {', '.join(src['ready'])} for {_cards(len(cards))}"
                + (f" ({', '.join(src['need_key'])} left out: no key)" if src["need_key"] else ""))

        def one(ask):
            errors: dict = {}
            try:
                return *ask, pictures.candidates(ask[1], per_provider=6, errors=errors), errors
            except Exception as ex:  # noqa: BLE001  one card's search failing leaves it for next time, not the rest
                return *ask, [], {"search": str(ex)}
        found, empty, failed, n_done, sites = {}, 0, 0, 0, {}
        with ThreadPoolExecutor(4) as pool:
            for eid, q, got, errors in pool.map(one, asks):
                n_done += 1
                if errors:                # a site missing from it: not kept, so the next search tries it again
                    failed += 1
                    for site, why in errors.items():
                        if site not in sites:
                            sites[site] = why
                            job.say(f"  {PHOTO_SITE.get(site, site)} failed: {why[:200]}")
                    continue
                found[eid] = (q, got)
                empty += not got
                if len(found) >= 10:
                    _save_searches(found)
                    found = {}
                    job.say(f"  {n_done}/{len(cards)}")
        _save_searches(found)
        job.say(f"searched {_cards(n_done - failed)}; nothing found for {empty}"
                + (f"; {failed} not kept because a site failed (search again to retry them)" if failed else ""))
        return {"searched": n_done - failed, "nothing": empty, "failed": failed, "sites_failed": sorted(sites)}
    return _start("picture-search", f"Search photos for {_cards(len(cards))}", run)


@api("GET", "/pictures/candidates")
def pictures_candidates(req: Req):
    """Photos for one card, to choose from yourself: the model's sheet for it if it has one (unless you search), else
    a search of your picture sources (free: no model). Searches are kept in data/pictures/chosen/cands.json."""
    from panko.media import choose, pictures
    eid = req.query.get("id", "")
    e = _store().get(eid)
    if not e:
        return JSONResponse({"error": "no such card"}, 404)
    q = req.query.get("q", "").strip()
    d = choose.load_decisions().get(eid, {})
    if not q and d.get("photo"):
        try:
            got = json.loads((Path(d["photo"]["dir"]) / "cands.json").read_text(encoding="utf-8"))[eid]
            return {"id": eid, "query": pictures.query_for(e), "dir": d["photo"]["dir"], "chosen": d["photo"]["index"],
                    "from": "the model's search", "candidates": _cands_out(got)}
        except (OSError, ValueError, KeyError):
            pass
    if not q:                                     # searched before (search all, or an earlier search here)
        cands, queries = _searches()
        if eid in cands:
            return {"id": eid, "query": queries.get(eid) or pictures.query_for(e), "dir": str(_chosen_dir()),
                    "chosen": None, "from": "searched earlier", "candidates": _cands_out(cands[eid])}
        # a card with the same meaning was searched: its photos, and its picture
        from panko.media import reuse
        for m in reuse.matches(_store(), [{**e, "id": eid}]):
            src = next((s for s in m["sources"] if s["id"] in cands), None)
            if src:
                query = queries.get(src["id"]) or pictures.query_for(e)
                got = reuse.search(query, store=_store()) + [c for c in cands[src["id"]] if not c.get("file")]
                _save_searches({eid: (query, got)})
                return {"id": eid, "query": query, "dir": str(_chosen_dir()), "chosen": None,
                        "from": f"found for {src['ar']} ({src['variety']})", "candidates": _cands_out(got)}
    q = q or pictures.query_for(e)
    errors: dict = {}
    got = pictures.candidates(q, per_provider=6, errors=errors)
    _save_searches({eid: (q, got)})
    return {"id": eid, "query": q, "dir": str(_chosen_dir()), "chosen": None, "from": "your search",
            "candidates": _cands_out(got), "failed": [PHOTO_SITE.get(s, s) for s in errors]}


def _cands_out(cands: list[dict]) -> list[dict]:
    return [{"i": i, "thumb": c.get("thumb", ""), "title": c.get("title", ""), "author": c.get("author", ""),
             "license": c.get("license", ""), "provider": c.get("provider", ""), "page": c.get("page", "")}
            for i, c in enumerate(cands)]


@api("GET", "/pictures/reuse")
def pictures_reuse(req: Req):
    """Cards waiting for a picture that could use one you already have (same meaning), sure ones marked."""
    from panko.media import reuse
    cards = _picture_cards(req.query.get("status", "active"), req.query.get("tag", ""))
    found = reuse.matches(_store(), cards)
    return {"cards": found, "sure": sum(1 for x in found if x["sure"])}


@api("POST", "/pictures/reuse")
def pictures_reuse_apply(req: Req):
    """Use these pictures: {"pairs": [{"id": card, "source": card whose picture it takes}]}. Free, nothing fetched."""
    from panko.media import reuse
    st, done, failed = _store(), [], {}
    for p in req.body.get("pairs") or []:
        try:
            reuse.use(st, str(p["id"]), str(p["source"]))
            done.append(p["id"])
        except (KeyError, ValueError, TypeError) as ex:
            failed[str(p.get("id"))] = str(ex.args[0] if ex.args else ex)
    return {"done": done, "failed": failed}


@api("POST", "/pictures/choose")
def pictures_choose(req: Req):
    """Put the photo you chose on the card now, and keep it as the card's decision (by you)."""
    from panko.config import not_full
    from panko.media import choose, pictures
    not_full()
    eid, idx = str(req.body.get("id", "")), int(req.body.get("index", -1))
    d = choose.load_decisions().get(eid, {})
    allowed = {str(_chosen_dir())} | ({d["photo"]["dir"]} if d.get("photo") else set())
    from panko.config import inside
    try:
        where = str(inside(str(req.body.get("dir", "")))) if req.body.get("dir") else ""
    except ValueError:
        where = ""
    if where not in allowed:
        return JSONResponse({"error": "pick from the candidates shown"}, 400)
    try:
        c = json.loads((Path(where) / "cands.json").read_text(encoding="utf-8"))[eid][idx]
    except (OSError, ValueError, KeyError, IndexError):
        return JSONResponse({"error": "that candidate is gone: search again"}, 400)
    try:
        image = pictures.use(eid, c, store=_store())
    except Exception as ex:  # noqa: BLE001  a site that refuses the download
        return JSONResponse({"error": f"couldn't download it ({ex}): try another"}, 502)
    choose.save_decisions({eid: {"photo": {"dir": where, "index": idx}, "by": "you"}})
    return {"id": eid, "image": image}


@api("POST", "/pictures/none")
def pictures_none(req: Req):
    """Cards that should have no picture (or, with `undo`, go back to Panko deciding). They leave the picture queue."""
    st = _store()
    ids = [str(i) for i in req.body.get("ids") or []][:2000]
    done = []
    for i in ids:
        e = st.get(i)
        if not e:
            continue
        if req.body.get("undo"):
            e.pop("picture_pref", None)
        else:
            e["picture_pref"] = "none"
        st.put(e)
        done.append(i)
    return {"changed": done}


@api("POST", "/pictures/decide")
def pictures_decide(req: Req):
    from panko.media import choose
    status = req.body.get("status", "active")
    cards = _picture_cards(status, req.body.get("tag", ""))
    lim = int(req.body.get("limit") or 0)
    cards = cards[:lim] if lim else cards
    if not _confirmed(req):
        return {"estimate": choose.estimate(cards) if cards else {"cards": 0, "usd": 0, "usd_batch": 0}}
    budget = _budget(req)

    def run(job: Job):
        r = choose.decide(cards, budget=budget)
        s = choose.save_decisions(r["decisions"])
        job.say(f"{len(cards)} cards: {r['counts']}; {s.get('total')} decisions saved")
        w = r["waiting"]
        return {"counts": r["counts"], "waiting": w if isinstance(w, int) else len(w)}
    return _start("pictures", f"Choose pictures for {len(cards)} cards", run, paid=True)


@api("POST", "/pictures/apply")
def pictures_apply(req: Req):
    def run(job: Job):
        from panko.config import ROOT
        from panko.media import choose, pictures
        r = pictures.apply(choose.load_decisions(), store=_store())
        p = ROOT / "data" / "pictures" / "drawings.json"
        p.parent.mkdir(parents=True, exist_ok=True)
        old = json.loads(p.read_text(encoding="utf-8")) if p.exists() else {}
        p.write_text(json.dumps({**old, **r["prompts"]}, ensure_ascii=False, indent=1), encoding="utf-8")
        job.say(f"photos {r['photo']}, skips {r['skip']}, drawings waiting {len({**old, **r['prompts']})}, "
                f"failed {len(r['failed'])}")
        return {"photos": r["photo"], "skips": r["skip"], "failed": r["failed"]}
    return _start("pictures-apply", "Download chosen photos", run)


# ---- card design ---------------------------------------------------------------------------------------------------

@api("GET", "/design")
def design_state(req: Req):
    from panko.cards import design as D
    return {"design": D.load(), "default": D.normalise({}), "word": D.WORD_BACK, "phrase": D.PHRASE_BACK,
            "names": D.SECTION_NAMES, "required": sorted(D.REQUIRED), "card_types": D.CARD_TYPES,
            "fonts": list(D.FONTS), "slots": D.EXTRA_SLOTS}


def _sample(eid: str, kind: str):
    st = _store()
    e = st.get(eid) if eid else None
    if not e:
        e = next((x for x in st.entries("active") if x["kind"] == kind and x.get("examples")), None) \
            or next((x for x in st.entries("all") if x["kind"] == kind), None)
    if not e:
        raise KeyError("no card to preview yet: add a source first")
    return e


@api("POST", "/design/preview")
def design_preview(req: Req):
    """A card with a draft design, as a document for the preview frame (nothing is saved)."""
    from panko.cards import design as D
    from panko.hub import preview as P
    draft = D.normalise(req.body.get("design"))
    e = dict(_sample(str(req.body.get("id") or ""), req.body.get("kind") or "word"))
    e["extra"] = {**{x["slot"]: f"Your {x['label'].lower()} for this card." for x in draft["extras"]},
                  **(e.get("extra") or {})}
    dirs = media_dirs()
    c = P.cards(e, have=lambda name: any((d / name).is_file() for d in dirs), design=draft)
    names = [x["name"] for x in c["cards"]]
    i = min(int(req.body.get("card", 0)), max(len(c["cards"]) - 1, 0))
    card = c["cards"][i] if c["cards"] else {"front": "", "back": ""}
    side = "front" if req.body.get("side") == "front" else "back"
    body = P.inline_images(card[side], dirs)
    return Response(P.page(c["css"], body, req.body.get("theme", "")), media_type="text/html",
                    headers={"Cache-Control": "no-store", "X-Panko-Cards": ",".join(names), "X-Panko-Entry": e["id"],
                             "Content-Security-Policy": f"sandbox allow-scripts; {P.CSP}"})


@api("POST", "/design")
def design_save(req: Req):
    """Save the card design to config/hub.toml. It reaches Anki on the next sync (templates and CSS only, so never a
    full sync)."""
    from panko.cards import design as D
    from panko.config import save_choices
    if req.body.get("reset"):
        path = save_choices("cards", {k: None for k in D.DEFAULT})
    else:
        path = save_choices("cards", D.normalise(req.body.get("design")))
    _reload()
    return {"design": D.load(), "path": _shown(path)}


# ---- picture choices -----------------------------------------------------------------------------------------------

IMAGE_ABOUT = {
    "source": "cropped from the page the word came from", "wikidata": "the Wikidata item's own picture",
    "commons": "Wikimedia Commons", "openverse": "Openverse (open-licence photos)", "pexels": "Pexels (free key)",
    "pixabay": "Pixabay (free key)", "inaturalist": "iNaturalist (animals and plants)",
    "arasaac": "ARASAAC pictograms (personal use only)", "generate": "drawn by an image model when no photo fits (paid)",
}


@api("GET", "/pictures/prefs")
def picture_prefs(req: Req):
    from panko import providers
    from panko.config import settings
    s = settings()
    img, gen = s.get("images", {}), s.get("images", {}).get("generate", {})
    chain = img.get("chain", [])
    rows = []
    for name in chain + [n for n in providers.available("images") if n not in chain]:
        if name == "pool":              # not a site to put in order: the switches below
            continue
        p = providers.get("images", name)
        rows.append({"name": name, "on": name in chain, "ready": bool(p and p.ready()), "about": IMAGE_ABOUT.get(name, ""),
                     "needs": list(getattr(p, "needs", ()) or ())})
    pics = s.get("learner", {}).get("pictures", {})
    pool = providers.get("images", "pool")
    shared = ({"use": img.get("pool", True) is not False, "share": img.get("share", True) is not False,
               "share_drawings": img.get("share_drawings", False) is True} if pool is not None and pool.ready() else None)
    return {"providers": rows, "drawings": "generate" in chain, "pool": shared, "style": gen.get("style", ""),
            "quality": gen.get("quality", "low"), "model": gen.get("model", ""), "rules": pics.get("rules", []),
            "skip": pics.get("skip", "")}


@api("POST", "/pictures/prefs")
def picture_prefs_save(req: Req):
    from panko import providers
    from panko.config import save_choices
    b = req.body
    known = set(providers.available("images"))
    if "chain" in b:
        chain = [n for n in dict.fromkeys(b["chain"]) if n in known]
        if not chain:
            raise ValueError("keep at least one picture source")
        save_choices("images", {"chain": chain})
    flags = {k: bool(b[k]) for k in ("pool", "share", "share_drawings") if k in b}
    if flags:
        save_choices("images", flags)
    gen = {k: str(b[k]) for k in ("style", "quality") if k in b}
    if gen.get("quality") and gen["quality"] not in ("low", "medium", "high"):
        raise ValueError("quality is low, medium or high")
    if gen:
        save_choices("images.generate", gen)
    pics = {}
    if "rules" in b:
        pics["rules"] = [str(r).strip() for r in b["rules"] if str(r).strip()][:30]
    if "skip" in b:
        pics["skip"] = str(b["skip"]).strip()
    if pics:
        save_choices("learner.pictures", pics)
    _reload()
    return picture_prefs(req)


# ---- voices --------------------------------------------------------------------------------------------------------

@api("GET", "/voices")
def voices_state(req: Req):
    from panko.config import settings
    from panko.media import voices
    s = settings()
    varieties = s.get("learner", {}).get("varieties", [])
    q = req.query
    variety = q.get("variety") if q.get("variety") in varieties else (varieties[0] if varieties else "")
    out = {"ready": voices.ready(), "varieties": varieties, "variety": variety, "filter": voices.filters(variety),
           "in_chain": "elevenlabs" in s.get("audio", {}).get("chain", [])}
    if not out["ready"]:
        return {**out, "chosen": {v: [] for v in varieties}, "voices": [], "more": False}
    if q.get("only") != "list":
        out["chosen"] = voices.chosen(varieties)
    if q.get("source") == "library":
        found = voices.library(gender=q.get("gender", ""), search=q.get("q", ""), accent=q.get("accent", ""),
                               page=int(q.get("page", 0) or 0), variety=variety)
    else:
        found = {"voices": voices.yours(variety, q.get("gender", ""), q.get("q", ""), q.get("accent") == "any"),
                 "more": False}
    return {**out, **found}


@api("POST", "/voices/choose")
def voices_choose(req: Req):
    from panko.media import voices
    r = voices.choose(str(req.body.get("variety", "")), list(req.body.get("picks") or []))
    _reload()
    return r


# ---- sync ----------------------------------------------------------------------------------------------------------

@api("POST", "/sync/plan")
def sync_plan(req: Req):
    def run(job: Job):
        from panko.anki import sync
        p = sync.plan(_store())
        job.say(f"add {len(p['add'])}, update {len(p['update'])}, unchanged {p['unchanged']}; "
                f"{p['audio_clips']} audio clips to generate")
        st = _store()

        def rows(ids):
            return [{"id": i, "ar": e["ar"], "gloss": e.get("gloss", ""), "variety": e["variety"]}
                    for i in ids[:300] if (e := st.get(i))]
        return {**p, "add_count": len(p["add"]), "update_count": len(p["update"]), "add": rows(p["add"]),
                "update": rows(p["update"]), "audio_total": sum(p["audio_chars"].values())}
    return _start("sync-plan", "What a sync would do", run)


@api("POST", "/sync")
def sync_now(req: Req):
    _local_only("syncing straight to Anki")
    if not _confirmed(req):
        raise ValueError("a sync needs confirm: true (check what it would do first)")

    def run(job: Job):
        from panko.anki import sync
        return sync.sync(_store())
    return _start("sync", "Sync to Anki", run, paid=True)


def exports_dir() -> Path:
    """`[export] dir` in your config, else cache/exports in the Panko folder (packages can be hundreds of MB)."""
    from panko import library
    return library.out_dir()


@api("POST", "/export/apkg")
def export_apkg(req: Req):
    """Active cards as an .apkg to share (a job); the file is then downloaded from /export/file/<name>."""
    from panko.config import settings
    known = settings().get("learner", {}).get("varieties", [])
    varieties = [v for v in req.body.get("varieties") or [] if v in known] or known
    personal = bool(req.body.get("personal"))

    def run(job: Job):
        from panko.anki import apkg
        name = f"panko-{'-'.join(varieties)}-{dt.date.today().isoformat()}.apkg"
        r = apkg.export(exports_dir() / name, varieties, personal, _store())
        job.say(f"{r['notes']} cards, {r['media']} media files, {r['bytes'] / 1e6:.0f} MB"
                + (f"; {r['audio_not_made']} audio clips not made yet were left out" if r["audio_not_made"] else ""))
        return {**r, "name": name}
    return _start("export", "Make an Anki package", run)


async def export_file(request: Request):
    """A package made by /export/apkg, as a download."""
    name = request.path_params["name"]
    p = exports_dir() / name
    if not re.fullmatch(r"panko-[\w-]+\.apkg", name) or not p.is_file():
        return JSONResponse({"error": "no such package"}, 404)
    return FileResponse(p, filename=name, media_type="application/octet-stream")


@api("POST", "/llm/collect")
def llm_collect(req: Req):
    def run(job: Job):
        from panko import llm
        done = llm.collect()
        job.say(f"collected {len(done)} batch answer(s)")
        return {"collected": len(done)}
    return _start("collect", "Collect finished batches", run)


# ---- setup ---------------------------------------------------------------------------------------------------------

@api("GET", "/setup")
def setup_state(req: Req):
    from panko import evidence, setup
    from panko.lang import known
    out = {"config": _config_ready(), "presets": _presets(), "profiles": setup.anki_profiles(),
           "defaults": setup.DEFAULTS, "path": _shown(setup.CONFIG), "known": known.names()}
    if out["config"]:
        out["modes"] = modes.state()
        out["references"] = evidence.references_status()
        out["text"] = setup.CONFIG.read_text(encoding="utf-8")
        from panko.config import hosted
        if hosted():     # chat mode through the front door: the connector address (host/oauth.py)
            site = os.environ.get("PANKO_HOST_URL", "").rstrip("/")
            out["chat"], out["chat_url"] = "", f"{site}/mcp" if site else ""
            return out
        try:
            from panko.mcp_server import config_snippet
            out["chat"] = config_snippet()
        except ImportError:
            out["chat"] = ""
    return out


@api("GET", "/setup/plan")
def setup_plan(req: Req):
    """Whether your Claude plan (through Claude Code on this computer) can do the model's steps here, and whether it
    does."""
    return modes.plan()


@api("POST", "/setup/plan")
def setup_plan_write(req: Req):
    """{"on": bool}: run the model's steps on your Claude plan (claude-code first in [llm] chain, in hub.toml), or stop."""
    from panko.config import hosted
    if hosted():
        raise ValueError("not on a server: connect your Claude in chat mode instead")
    out = modes.use_plan(bool(req.body.get("on")))
    _reload()
    return out


@api("GET", "/setup/keys")
def setup_keys(req: Req):
    """Which keys are set (never their values), the disk quota on the server."""
    from panko import setup
    from panko.config import disk_use, host_limits, hosted
    out = {"keys": setup.keys(), "hosted": hosted()}
    if hosted():
        out["disk"] = {"used": disk_use(), **host_limits()}
    return out


@api("POST", "/setup/keys")
def setup_key_write(req: Req):
    """Set or clear one key in .env; it works at once, no restart."""
    from panko import setup
    name = str(req.body.get("name", ""))
    setup.set_key(name, str(req.body.get("value") or ""))
    _reload()
    return {"name": name, "set": bool(str(req.body.get("value") or "").strip())}


@api("POST", "/setup/language")
def setup_language(req: Req):
    """Add a language of its own to this Panko (setup.add_language): its variety, deck, prompts, references, voices."""
    from panko import setup
    if not _config_ready():
        raise ValueError("set up Panko first")
    out = setup.add_language(str(req.body.get("language") or ""), str(req.body.get("variety") or ""),
                             str(req.body.get("script") or ""))
    _reload()
    return {**out, **(_fetch_references() if req.body.get("references", True) else {})}


@api("POST", "/setup/text")
def setup_text(req: Req):
    """Save the config as edited on the setup page (checked as TOML first; the old one kept as panko.toml.bak)."""
    import shutil
    import tomllib

    from panko import setup
    text = str(req.body.get("text") or "")
    try:
        tomllib.loads(text)
    except tomllib.TOMLDecodeError as e:
        raise ValueError(f"that isn't valid TOML: {e}") from e
    if not text.strip():
        raise ValueError("the config can't be empty")
    if setup.CONFIG.exists():
        shutil.copy2(setup.CONFIG, setup.CONFIG.with_suffix(".toml.bak"))
    setup.CONFIG.write_text(text, encoding="utf-8")
    _reload()
    return {"path": _shown(setup.CONFIG)}


@api("POST", "/setup/guess")
def setup_guess(req: Req):
    """What setup can tell from the language's name: script, romanisation, varieties, and kinds to choose from."""
    from panko import setup
    return setup.guess(str(req.body.get("language") or ""))


@api("POST", "/setup/preview")
def setup_preview(req: Req):
    from panko import setup
    return {"text": setup.render(req.body.get("answers", {}))}


@api("POST", "/setup")
def setup_write(req: Req):
    from panko import setup
    answers = req.body.get("answers", {})
    if not str(answers.get("language") or "").strip():
        raise ValueError("which language are you learning?")
    p = setup.write_config(answers, force=bool(req.body.get("force")))
    _reload()
    return {"path": _shown(p), **(_fetch_references() if req.body.get("references", True) else {})}


def _fetch_references() -> dict:
    """Start downloading the free references the config names that aren't here yet: the ones for the language(s) just
    set up, so the first checks have evidence instead of the model's memory. {"refs": [names], "job"} or {}."""
    from panko import evidence
    names = [r["name"] for r in evidence.references_status() if r["url"] and not r["present"]]
    if not names:
        return {}
    asked = getattr(_asked, "replay", None)    # after a restart the job starts the download again, not setup
    _asked.replay = {"handler": "refs_download", "path": {}, "query": {}, "body": {}, "base": ""}
    try:
        return {"refs": names, **refs_download(Req.again(_asked.replay))}
    except Exception as e:          # no room, say: setup is still done, and the setup page offers the download
        return {"refs": names, "refs_error": str(e)}
    finally:
        _asked.replay = asked


@api("POST", "/refs/download")
def refs_download(req: Req):
    def run(job: Job):
        from panko import evidence
        r = evidence.download(force=bool(req.body.get("force")), say=job.say)
        _reload()
        return {"references": r}
    return _start("refs", "Download reference data", run)


@api("POST", "/open")
def open_path(req: Req):
    """Open the config file, the Panko folder or the folder of built packages in this computer's own app (local hub
    only)."""
    from panko import library, setup
    from panko.config import ROOT
    _local_only("opening files on the computer")
    what = {"config": setup.CONFIG, "folder": ROOT, "exports": library.out_dir()}.get(req.body.get("what", ""))
    if not what or not what.exists():
        raise ValueError("nothing to open")
    cmd = ["open", str(what)] if sys.platform == "darwin" else ["xdg-open", str(what)] \
        if sys.platform.startswith("linux") else ["cmd", "/c", "start", "", str(what)]
    subprocess.Popen(cmd)
    return {"opened": str(what)}


# ---- media ---------------------------------------------------------------------------------------------------------

SAFE = re.compile(r"^[\w.\- ]+$")


def media_dirs() -> list[Path]:
    from panko.anki.sync import MEDIA_DIRS
    from panko.config import CACHE, ROOT
    from panko.media import audio, clips
    return list(dict.fromkeys([*MEDIA_DIRS, clips._media(), audio.MEDIA, ROOT / "data" / "media", CACHE / "media"]))


async def media(request: Request):
    """A card's picture or audio by file name, from Panko's media folders only."""
    name = request.path_params["name"]
    if not SAFE.match(name) or name.startswith("."):
        return JSONResponse({"error": "bad name"}, 400)
    for d in media_dirs():
        p = d / name
        if p.is_file():
            return FileResponse(p)
    return JSONResponse({"error": "not found"}, 404)


# ---- the Anki add-on ("Panko sync", anki/remote.py) ------------------------------------------------------------------
# /anki/* is the add-on's alone: on the server the front door lets it in on a device code (never the cookie); in your
# own Panko, on its lasting code (`remote.local_code`, made on the sync page) as a bearer token.

async def _body(request: Request) -> dict:
    try:
        raw = await request.body()
        return json.loads(raw) if raw else {}
    except (json.JSONDecodeError, UnicodeDecodeError):
        return {}


async def anki_pull(request: Request):
    from panko.anki import remote
    body = await _body(request)
    try:
        version = int(body.get("addon") or 0)
    except (TypeError, ValueError):
        version = 0
    if version < remote.ADDON_MIN:
        return _json({"error": "this Panko needs a newer add-on: download it again from Panko's sync page"}, 426)
    have = body.get("have") if isinstance(body.get("have"), dict) else {}
    skip = [str(x) for x in body.get("skip") or []][:20000]
    try:
        page = max(0, min(remote.PAGE, int(body.get("page", remote.PAGE))))
    except (TypeError, ValueError):
        page = remote.PAGE
    try:
        if page == 0:          # the note types alone (the add-on's first question)
            return _json({"addon_min": remote.ADDON_MIN, "models": await run_in_threadpool(remote.models)})
        return _json(await run_in_threadpool(lambda: remote.pull(have, _store(), skip, page)))
    except EXPECTED as ex:
        return _json({"error": str(ex)}, 400)


async def anki_media(request: Request):
    from panko.anki import remote
    p = remote.media_file(request.path_params["name"])
    return FileResponse(p) if p else _json({"error": "not found"}, 404)


async def anki_done(request: Request):
    from panko.anki import remote
    body = await _body(request)
    links = body.get("links") if isinstance(body.get("links"), dict) else {}
    return _json(await run_in_threadpool(lambda: remote.done(links, _store())))


async def addon_file(request: Request):
    """The add-on itself, as an .ankiaddon file (a zip of src/panko/anki_addon) to open in Anki."""
    from panko.anki.addon import NAME, addon_zip
    return Response(addon_zip(), media_type="application/zip",
                    headers={"Content-Disposition": f'attachment; filename="{NAME}"'})


async def extension_file(request: Request):
    """Chat mode as a Claude Desktop extension, set to this Panko's folder (on your own computer only: on a server,
    Claude connects to the address on the account page)."""
    from panko import mcpb
    from panko.config import ROOT, hosted
    if hosted():
        return Response("Not here: on a server, add Panko to Claude as a connector (your account page).", 404)
    data = await run_in_threadpool(lambda: mcpb.bundle(folder=ROOT))
    return Response(data, media_type="application/zip",
                    headers={"Content-Disposition": f'attachment; filename="{mcpb.NAME}"', "Cache-Control": "no-store"})


@api("GET", "/anki/addon")
def anki_addon_state(req: Req):
    """For the sync page: the add-on's last sync, and where its device code is made."""
    from panko.anki import remote
    from panko.config import hosted
    return {"last": remote.last_sync(), "hosted": hosted(), "models": list(remote.model_names().values()),
            "server": os.environ.get("PANKO_HOST_URL", "") if hosted() else "",
            "code": "" if hosted() else remote.local_code()}


@api("POST", "/anki/code")
def anki_code(req: Req):
    """On your own computer: a new code for the add-on (the old one stops working). On a server, device codes are
    made on the account page."""
    from panko.anki import remote
    from panko.config import hosted
    if hosted():
        raise ValueError("on the server, make a device code on your account page")
    return {"code": remote.new_local_code()}


@api("POST", "/audio/make")
def audio_make(req: Req):
    """Make the audio your active cards still need (paid: your [audio] provider and key), so the next sync carries
    it. Without `confirm`: how many clips and characters."""
    from panko import providers
    from panko.anki import sync
    if not any(x.name != "native" for x in providers.chain("audio")):
        raise ValueError("making audio needs a voice key (ELEVENLABS_API_KEY): add it in setup")
    p = sync.plan(_store())
    chars = sum(p["audio_chars"].values())
    if not _confirmed(req):
        return {"estimate": {"clips": p["audio_clips"], "characters": chars}}
    if not p["audio_clips"]:
        raise ValueError("every card's audio is made")

    def run(job: Job):
        from panko.cards import build as B
        from panko.media import audio

        class Asked(audio.DryRun):          # remembers each clip still to make with its variety and voice slot
            def __init__(self):
                super().__init__(prefix=sync.PREFIX)
                self.asked: dict[str, tuple[str, int]] = {}

            def say(self, text, variety, slot=0):
                n = len(self.todo)
                v = super().say(text, variety, slot)
                if len(self.todo) > n:
                    self.asked[text] = (variety, slot)
                return v

        entries = _store().entries("active")
        before = Asked()
        for e in entries:
            B.to_note(e, before)
        narrator = audio.Narrator(prefix=sync.PREFIX)
        for i, e in enumerate(entries, 1):
            B.to_note(e, narrator)
            if i % 100 == 0:
                job.say(f"  {i}/{len(entries)} cards")
        silent = sorted(t for t, (v, slot) in before.asked.items()
                        if audio.speak(t, v, sync.PREFIX, slot, dry=[]) is None)
        failed = sorted(t for t, (v, slot) in before.asked.items() if t not in silent and
                        (x := audio.speak(t, v, sync.PREFIX, slot, dry=[])) and x.source == "not generated yet")
        made = len(before.asked) - len(silent) - len(failed)
        job.say(f"made {made} clips"
                + (f"; the voice gave no sound for {len(silent)}: {', '.join(silent[:10])} (usually a single letter "
                   "on its own; not tried again)" if silent else "")
                + (f"; {len(failed)} failed (try again later): {', '.join(failed[:10])}" if failed else ""))
        return {"made": made, "no_sound": silent, "failed": failed}
    return _start("audio", f"Make {p['audio_clips']} audio clips", run, paid=True)
