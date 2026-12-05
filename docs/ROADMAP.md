# Roadmap and status

Update the **Now** section at the end of every work session: it's what a fresh session
(or one after context compaction) reads first. Personal details (names, collection numbers, paid plans) go in
`data/STATUS.md` (git-ignored), not here: this repo is public.

## Now (2026-12-03)
- **Open sign-up (2026-12-05):** the front door can let anyone make an account (`PANKO_SIGNUP=N`: up to N accounts,
  3 an hour per address); unset, it's invite-only as before. See DECISIONS.
- **Walkthrough videos (2026-12-05):** 15 short narrated videos, one per part of Panko (why, the card, signing
  in or installing, setup, a source, a model, reading, then a tour of every page), cut from the learner's own
  recordings, with private text blurred, a title card, short notes and captions. Their titles and descriptions are
  `help.VIDEOS` (in two parts: getting started, a tour of every page); the files aren't in the repo. The front door
  shows the first on the sign-in and install pages, and all of them on `/host/watch` (a player with the transcript,
  then a grid by part), when its data folder has a `videos/` folder, and passes its address to every hosted Panko's help page
  (`PANKO_VIDEOS_URL`); an installed Panko shows them once `help.VIDEOS_URL` names where they're published. Next:
  copy them to the server, and decide where they live publicly for installed copies.
- **Publish from the hub (2026-12-05):** the library page has two tabs, **browse** (decks to add; a deck you built
  is marked yours, with "publish a new version") and **share yours** (`#/library/share`), which does what `panko publish` does:
  a free check (what goes in, what's left out and why, which sources may share sentences, saved to hub.toml), the
  build as a job, then the files to download and a filled-in GitHub issue for the library repo (the gh steps instead
  when `[library] repo` is your own). Earlier builds are listed to hand over again, each saying whether it's in the library yet. Versions follow the library's
  index. Tried on a copy of the demo Panko (728 cards, 50 MB pack). GitHub takes 25 MB in an issue, so most decks
  need a download link pasted in; a bigger-file route (a release upload by the keeper) is still manual.
- **Your Anki decks, no add-on (2026-12-05):** on your own computer the hub's "add a source → an Anki deck" lists
  the decks in your Anki and reads the one you pick from a copy of Anki's files (`anki/local.py`; Anki open or
  closed, never written). Hosted, or for a deck from elsewhere, an exported `.apkg` (`anki/unpack.py`). The MCP
  export is only the fallback when there's no Anki folder. Tried in `hub-newuser` against a real collection. Not
  released yet.
- **Setup fetches the references (2026-12-05):** setup, and "add a language", start downloading the free references
  for the language just picked (Egyptian gets Egyptian Arabic Wiktionary, Spanish gets Spanish; the Darija dataset only
  comes with Darija), so the first checks have evidence instead of the model's memory. "Add a language" now takes
  the script from the name too. Tried in a fresh `hub-newuser` with Egyptian.
- **Two-question setup (2026-12-05):** setup asks what you're learning and your language; script, romanisation,
  varieties and decks follow from the name (`setup.guess`, `lang/known.py`), "Arabic" offers which Arabic, the rest is
  under "more". Tried in a brand-new Panko (`hub-newuser` in `.claude/launch.json`). Not released yet.
- **Arabic with Darija and Fusha (2026-12-04, after 0.1.3):** the language is Arabic; Darija and Fusha each describe
  themselves in `[varieties.<name>]` (name, spelling, standard, loans, examples) and get their own prompts. The
  learner's config migrated (old copy in `config/panko.toml.bak`); `[anki] note_types` keeps the add-on's note types
  named "Moroccan Darija". Released as 0.1.4.
- **Several languages in one Panko (2026-12-04):** a variety can be a language of its own (`[varieties.<name>]`,
  added from setup or `panko init --add spanish`): its own reading instructions, references, speech-to-text language,
  voices and deck. Not yet tried with a real Spanish source in the learner's own Panko.
- **Help and the demo (2026-12-04):** the hub's help page (how-tos, the tour, report a problem) and a demo video
  slot on the front door's sign-in and install pages (`demo.mp4` in its data folder, or `PANKO_DEMO_URL`). Now
  replaced by the walkthrough videos when they're there (below).
- **Recording lessons (2026-12-03):** `panko record` / the hub's "● record a lesson" (sources page) saves the call's
  sound and your microphone as two aligned files in `data/recordings/` and adds them as a lesson source; next,
  `work transcribe`. Mac only (`uv sync --extra record`); macOS asks once for Microphone and Screen & System Audio
  Recording for the app Panko runs in. First real lesson recorded 2026-12-04 (42 min, both tracks whole, onto the
  SSD) after hardening: 10-second fragments, display kept awake, gaps filled with silence, stops itself on a full
  disk or after 4 hours. A 3-minute cut through Scribe (2026-12-04): forced Arabic and auto-detect came out almost
  the same (auto picked Arabic too; English words kept in Latin either way); the tracks line up within 0.04 s; the
  learner's track also holds the teacher (no headphones), about a third of its words: now dropped at merge (same
  word, same moment; 821 words in this lesson). Transcribed whole and read in chat mode: 32 new candidates, about
  100 sightings of known words, 123 teacher clips. Scribe with forced Arabic sometimes writes the teacher's Darija
  as Standard Arabic and once left hundreds of empty words (now dropped at merge). Next: pictures for the new ones,
  then activate with the 23 Dec batch; a speech-to-text run without the forced language to compare on that stretch.
- **Your Claude plan from the hub (2026-12-03):** a `claude-code` model provider runs API mode's steps through
  Claude Code on your own computer, on your Claude plan: no key, nothing spent (hub: setup → your Claude plan; or
  `chain = ["claude-code", …]`). Also `openai-compatible` for local or hosted open-weight models. Not on a server.
  To do: a full source run on it compared with API mode, and the three-model test on an open model before
  recommending one.
- **Fusha round (Phase 6, second round) done (2026-11-30):** the Fusha decks (Arabiyyah Bayna Yadayk 1–3, iExplore)
  went through chat mode as `--variety fusha` sources; every reviewed old note (Fusha, a Darija picture deck, and
  reviewed Darija notes whose word Panko already had) was converted with its history, uploaded once, and voiced.
  The unreviewed Fusha words wait in the inbox, to be activated in batches. Batch 1 (100 words) is active
  (2026-12-03); the rest have pictures and checks and wait for the next audio allowance (about 23 Dec): then activate,
  sync, and remove the matching unreviewed old notes. Meanwhile Phase 4: one real lesson end to end.
- **Built:** the Panko store (SQLite) with in-place sync to Anki; provider chains for audio (ElevenLabs), pictures
  (real photos from Wikidata, Commons, Openverse, Pexels and Pixabay first; generated drawings otherwise) and the
  language model (Claude by default); migration of studied old-deck notes with their history (`panko migrate`).
- **Standalone track S1–S6 done:** the language-model layer, generic prompts, chat mode (`panko mcp`), API mode
  (`panko work run`), settings for any learner (`panko init`, `panko refs`), and packaging (AGPL-3.0-or-later,
  README quickstart, fake-Anki sync tests).
- **Sources run so far:** lessons and teacher sheets, the learner's old shared Darija decks (checked, with a region
  pass), and the public-domain Peace Corps *Moroccan Arabic* textbook (run through Panko's own prompts).
- **S7 done (2026-11-23): the commands reproduce the chat agents.** Old Anki decks are now a source like any other:
  `panko work add --deck NAME` exports one read-only (studied notes marked), it splits into 25-row units, and API
  mode runs the `deck` prompt on them (rows you already have are known for free); chat mode follows the same prompt.
  A teacher sheet (2 pages) and 25 deck rows were run through API mode and compared with the agents' results. First
  run: the deck matched closely, but the sheet gave 31 items to the agents' 55, because words inside dialogue lines
  weren't items of their own. Prompt fixes: new content words in a phrase or example become items too; a verb with a
  fixed preposition keeps it in the headword (تخلص من); no shadda in Darija headwords; a second sense after a
  semicolon; a deck row that was corrected is `fix`, not `ok`; the check is told the source, and a teaching source's
  word is never `doubtful` on memory alone (the usual word goes in `usual_word` instead). After the fixes: sheet 51 of
  the agents' 55 headwords plus useful extras (half, litre, how much, shop), deck 23 of 23; remaining differences are
  gloss punctuation and romanisation detail, and a few evidence-backed fixes the agents missed. Cost $2.21 in all.
- **CI fix (2026-11-23):** picture conversion uses Pillow instead of macOS-only `sips`; Pillow is a core
  dependency.
- **Doubtful items stay out of Anki** until cleared: `activate --batch` skips `panko::doubtful`; naming one by id
  clears it. Cards for a variety in `[learner.translit] none_for` (Fusha) show no transliteration.
- **S8 built (2026-11-23): no step needs a hand-written brief any more.** `panko pictures decide` chooses a picture
  per card (saved plan or the `pictures-plan` prompt → photo search on the free sites, reusing earlier search
  folders → the `pictures-pick` prompt looks at each contact sheet; about $0.004 a card on Opus), writing decisions
  that `panko pictures apply` reads. `panko examples` gives words without one a sentence from the learner's sources
  or the corpora (or writes one). `panko clashes` finds production cards whose glosses share a sense and decides:
  sharpen, recognition-only or drop (a card already in Anki is never removed, only made recognition-only, and
  listed for the learner). Chat mode has all of it as tools (`panko_pictures_todo`, `panko_photo_search`,
  `panko_pictures_save`, `panko_pictures_apply`, `panko_clashes`, `panko_clashes_apply`, `panko_audio` to hear a
  card before syncing), and `panko mcp --skill DIR` writes the workflow as a Claude skill. Tested with a fake model.
- **Focus: the product (your call, 2026-11-25).** Work on Panko itself comes first; moving your own cards (Peace
  Corps pictures, activation and sync, the Fusha round of Phase 6) is paused and tracked in `data/STATUS.md`.
- **Phase 4 built (2026-11-25): recordings are sources.** `panko work add lesson.m4a [--track call.m4a] --speakers
  teacher,me --learner me` registers a recording; `panko work transcribe SOURCE [--estimate]` runs speech-to-text
  (the new `[stt]` chain, ElevenLabs Scribe first; paid) or `--transcript FILE` uses one you have. Word times give
  three-minute units read like pages (`[m:ss] speaker: …`, chat tool `panko_transcribe`). At ingest each item the
  recording says, and each of its sentences from it, gets a clip of the real speaker (ffmpeg, `data/media`), which
  the card plays instead of a synthetic voice; never the learner's voice. Tried free on a Peace Corps track with its
  existing transcript: six clips cut and found by the audio chain. Not yet: a real lesson end to end, guiding
  speech-to-text with the sheet, a second engine to compare.
- **Phase 5 built (2026-11-25): checks by tools, not judgement.** `panko verify [ids] [--status] [--apply]` (chat
  tool `panko_verify`) checks Standard Arabic entries against a morphological analyser (the new `[morph]` chain,
  CAMeL Tools first): headword, plural, present, imperative, masdar and every word of a written example must be one
  of the analyser's readings (same letters, harakat a subset), the card's root one of theirs, the part of speech
  fitting. Spelling, harakat or root problems hold a candidate as `panko::doubtful`; the rest is listed. New items
  are checked at ingest, and the analyser's readings are evidence for the check prompt. Dialect words are never
  checked with a Standard Arabic analyser: the ones no reference lists are listed for your teacher. Reference look-ups are indexed once, so a full run takes seconds.
  Run for real with CAMeL Tools 1.6 (`calima-msa-r13`, in its own environment on another disk): its output showed
  more spelling conventions (case ending left off, dagger alif for fatha, no shadda on a sun letter after the
  article), now evened out, and it knows few imperatives, so imperatives are judged only by the ones it has.
- **S9 built (2026-11-25): any language.** The language is config, not code: `[learner] script` (Unicode script
  names) drives the submit check, card fonts and direction, and reference columns; matching keys work for any script
  (case, articles, optional accent folding) and the Arabic rules sit in `panko.lang.arabic`, touching Arabic letters
  only (every stored key unchanged). The Darija wording left the prompts for `[learner]` / `[learner.examples]`; a
  test keeps prompt files language-free. `panko init --language spanish` (or `moroccan-darija`) fills script, prompt
  wording, references, speech-to-text language and voice audition from a preset; Spanish is tested end to end
  (source → submit without romanisation → ingest → Latin-script card). The card class rename means the next sync
  updates every note's HTML once (normal sync).
- **S10 step 1 built (2026-11-26): the local hub.** Your call on scope: all three (local dashboard first, made
  very good; then a shareable deck library; then a private hosted service). `panko hub` serves a dashboard on
  127.0.0.1: a terminal in glass (monospace, blue with the logo's green and crust, a slow aurora with grain, a
  command palette on `/`, permission-prompt dialogs for paid steps): overview, sources (upload or path or Anki deck; units grid; read with the model;
  ingest; held items to decide), the inbox and every card (search, flags, keyboard triage, bulk activate/reject,
  editing, a preview of each card as Anki shows it, look-ups), tool checks and gloss clashes, pictures, the sync
  plan and sync, spend, job logs, and setup (readiness, references, config, chat-mode snippet, a first-run wizard).
  The same modules as the commands sit behind it; long or paid steps are background jobs with their own log; paid
  ones always estimate first and run only when confirmed, with a budget. Tested with a scratch store and checked in
  the browser on the real one (nothing paid, nothing synced).
- **Hub round 2 built (2026-11-26).** Card design (section order and visibility, your own sections in the spare
  fields, fronts, default card types, sizes, font, your CSS, with a live preview; templates and CSS only, so a normal
  sync), picture choices (photo sources and order, drawings on or off, style and rules; per card: photo, drawing or
  none, and what it should show), a voice picker (ElevenLabs library by language, accent and man or woman, with
  samples, up to four per variety), a walkthrough of the interface, a tag filter, references looked up as soon as a
  card opens, each source listed once per card, a click on the preview flips it. Choices go in `config/hub.toml`.
  `panko examples` covers words only (2026-11-28: a phrase is its own example).
  The card HTML lost its "·" separators, so the next sync updates every note in place once (normal sync).
- **Hub round 3 (2026-11-26).** Voices as a list per variety; the sources page lists the sources from before the
  queue (and filters cards by source); "no picture" per card or per tag; retired cards say why, with duplicates
  linked both ways; a ? on each box says what it is for; the check box in plain words; the full logo in the header.
  Tested as a first-time user against an empty folder (setup, empty overview, first source): fixed pages that failed
  before setup, a slow page painting over the next one, setup defaults, and same-title sources replacing each other.
  Retired is now two tabs, duplicates and rejected; rejected words no longer come back to the inbox. Cards can be
  shared as an .apkg (`panko export`, or "share as a file" on the sync page). Gloss clashes are settled card by
  card in the hub, with the model as an optional suggester. The status bar shows chat mode or API mode.
- **S10 step 2 planned (2026-11-26): the deck library.** Spec: `docs/SPEC-library.md`. Each deck is a Panko pack
  plus an .apkg built from it. The library is a separate public GitHub repo, with an index and the files on
  releases. Only you publish for now. Learners use a library page in the hub or `panko library`. Importing a pack
  is ingest, so duplicates, holds and rejected words work as for any source. The first deck is the Peace Corps words
  (public domain).
- **Library L1 built (2026-11-26): Panko packs.** `panko pack build ID --title T [--variety] [--tag]` writes one
  `.panko.zip` (cards without sources or personal tags, pictures, the audio already made with its notes, credits);
  `panko library import FILE [--activate]` registers it as a source whose units are already submitted and runs the
  normal ingest, so your cards stay yours (they gain real sentences, and a picture if they had none), near ones are
  held, rejected words stay rejected, and new cards come in whole with their origin. Tried on 210 real food cards.
- **Library L2 built (2026-11-26): `panko publish`.** `panko publish ID --title T [--tag] [--dry-run] [--index FILE]`
  builds a deck for the public library: the pack, the `.apkg` built from the pack's own cards (guids from pack id +
  card id), an index entry (counts, picture licences, sizes, sha256, samples) and a report of what was left out.
  Photos with a licence it can't read lose their picture. Sentences from sources that aren't public stay out, and so
  does anything naming someone from a private source. The version goes up by itself. Uploading is printed as steps.
  Tried on the 728 Peace Corps cards: 694 pictures and 2,408 clips, 112 MB each for the pack and the .apkg. One
  picture and 8 sentences were left out. The .apkg imports into a fresh Anki as 728 notes.
- **Library L3 built (2026-11-26).** `panko library list` reads the index (`[library] index`: a
  URL or a file; default the repo's raw `index.json`) and says which decks fit this Panko and which you have.
  `panko library get ID [--activate] [--apkg]` downloads a deck into `[library] dir`, checks its sha256 against the
  index and imports it. The hub has a **library page** (sidebar, `g l`): each deck with its counts, size, licences
  and samples, an "add to my Panko" job, and the .apkg link for Anki-only learners. A pack's source page says it
  came from the library instead of offering to read it. Tried in an empty Panko against a local index: the 728
  Peace Corps cards came in with their pictures.
- **The library is live (2026-11-26): [NotAHill/panko-decks](https://github.com/NotAHill/panko-decks).** README,
  licence (card text CC BY-SA 4.0) and `index.json`. First deck: **Moroccan Arabic (Peace Corps) v1**, 424 words
  and 304 phrases with 694 pictures and 2,420 clips, as a pack and an .apkg on the release `darija-peace-corps-v1`.
  Only one picture was left out (its licence couldn't be read). `panko library list` finds it on GitHub, and both
  files download and match the index's sha256.
- **L4 skipped for now (your call, 2026-11-26):** it matters once a deck has a v2 to ship; until then `get`
  refuses to take a newer version over an older one.
- **S10 step 3 planned (2026-11-26): a hosted Panko.** Spec: `docs/SPEC-hosted.md`. For you plus a few invited
  people, on one small server; each user brings their own key or their own Claude; cards reach Anki through a
  small Anki add-on. One Panko process per user behind a front door (accounts, invites, admin, OAuth for chat
  mode), so the code runs nearly unchanged. Build order H1 (hosted mode inside Panko) → H2 (front door and the
  server) → H3 (the Anki add-on) → H4 (chat mode remotely) → H5 (polish).
- **H1 built (2026-11-26): hosted mode inside Panko.** With `PANKO_HOSTED=1`, `panko hub --socket PATH` listens on
  a Unix socket only its user can open and trusts the front door's secret (`PANKO_FRONT_SECRET`) in place of the
  launch link. Every path a user gives or a config names stays inside their folder (sources, references, library
  files, exports); URLs from the config must be public https; the CAMeL Tools interpreter is the server's. Keys are
  set on the setup page (locally too, no restart; values never shown again), and the config is edited there.
  Uploads have a size limit and the folder a quota, both from the front door's environment. The store waits for
  other writers (busy timeout, all modes) and uses WAL on the server. Sync to Anki and "open the folder" are refused;
  the .apkg is the way to Anki until the add-on. Tests: `tests/test_hosted.py`, including two hubs on two sockets
  side by side; tried in the browser (`hub-hosted` in `.claude/launch.json`).
- **Server chosen (your call, 2026-11-26):** Oracle Cloud Always Free (Arm) with a DuckDNS name and Caddy for
  HTTPS, at no cost. Your own domain with a Cloudflare Tunnel comes later in the roadmap.
- **H2 deployed (2026-11-26): the front door.** `panko host serve|invite|users|purge`
  (`src/panko/host/`): invite-only accounts (argon2, hashed tokens, sessions), each user's own Panko started on
  demand behind a streaming proxy and stopped when idle (never mid-job), admin (invites, disable, quotas, export,
  delete) and an account page (download everything, change password). Tried locally end to end (`host` in
  `.claude/launch.json`) and tested with real Pankos for two users. `deploy/` has the Dockerfile (arm64), Compose
  with Caddy, backups with restic, and a step-by-step README for Oracle and DuckDNS.
  Live on the Oracle server with a DuckDNS name; your admin account is made. Backups aren't set up yet.
- **PDF text layers (2026-11-27):** a scanned book's OCR layer (or a garbled or presentation-form one) no longer
  reaches the model; the hub's page view says which kind of layer a page has (`lang.text_layer`).
- **H4 deployed (2026-11-27): chat mode on the server.** Connected from claude.ai and used end to end. Each user's Panko serves the MCP tools at
  `/mcp` (streamable HTTP, stateless); the front door is an OAuth 2.1 server for their Claude (discovery documents,
  dynamic registration and client metadata documents, PKCE, consent page, rotating refresh tokens) and lets `/mcp`
  through on an access token only. The account page shows the connector address and the connected apps (end one
  any time); the hub's setup page shows the address too. Tool errors now reach Claude with their reason (the MCP
  SDK hid them, locally too). Tests: `tests/test_host_oauth.py`, including a full run against a real Panko.
- **Pictures without keys (2026-11-27):** the pictures page has "search photos for all" (a free background job:
  the free photo sites for every card waiting, kept in `data/pictures/chosen/`) and "go through them" (the chooser
  opens on each card's photos in turn: click one, skip, or no picture). The model's button is off without a key,
  with the chat-mode request to copy instead; drawings are made from the page with the learner's image key, price
  first when `usd_per_image` is set. No automatic pick without a model: a wrong photo teaches the wrong meaning.
  Found on the server: Wikimedia (Commons, Wikidata) answered 403 to Panko's old vague User-Agent from a cloud
  address, so only Openverse was searched, silently. Panko now names itself with the project's address
  (`panko.USER_AGENT`, one for every site), and a site that fails is named in the job; its cards aren't kept, so
  the next search tries them again ("search again").
- **H3 built (2026-11-27): the Anki add-on.** "Panko sync" in Anki (Tools → Panko: sync now) pulls the user's
  cards from their server Panko on a device code made on the account page, writes them through Anki's library
  (adds new notes, updates the rest in place, never MyNotes, review history or note type fields), and downloads the
  media. Each Panko gets its own note types (your call). Audio is made on the server from the sync page (the
  server's own voice key, `PANKO_DEFAULT_ELEVENLABS_API_KEY`, when a user has none). Tried in a scratch Anki
  profile: it syncs.
- **Examples page (2026-11-27).** The hub's examples page lists the cards still without an example sentence, with a
  request to copy into chat (free: `panko_examples_todo` / `panko_examples_save`, which add without replacing) and
  the model button (API key, priced first). A short phrase that is a whole sentence ("How was the trip?") is its own
  example, so it no longer counts as missing one.
- **H5 started (2026-11-27): jobs survive a restart.** Each Panko keeps its jobs and their logs in
  `data/work/jobs.json` with the request that started each. A job a restart cut off comes back as interrupted: the
  front door starts that user's Panko when it comes back, free jobs carry on by themselves (once), paid ones wait
  with a resume button that prices what's left first (the old yes isn't reused). `deploy/update.sh` builds first and
  waits for running jobs before switching (`panko host busy`).
- **H5: simple monitoring (2026-11-27).** `/host/health` answers 503 when the disk is nearly full or the database
  doesn't answer; the admin page shows health and what happened lately (a Panko that stopped by itself, with its
  last log lines; a failed start; low disk); alerts go to `PANKO_ALERT_URL` (an ntfy.sh topic) when set; a GitHub
  workflow (`uptime.yml`) checks `/host/health` from outside every 15 minutes, its address a repository secret.
- **Pictures you already have (2026-11-27, stage 1 of reuse).** A card that means the same as a card with a picture
  can take it, free: "your own pictures" come first in every photo search (the model's contact sheets tag them `yo`),
  the pictures page lists the cards of one variety that match pictures from another (clear matches ticked, one click
  to use them), and the chooser offers the photos already found for the matching card. A reused picture shares the
  file. Pictures now record where they came from and the meaning they were chosen for. Stage 2 (later): a pool on the
  server shared between people, for openly licensed photos, drawings only if their owner opts in.
- **H5: quota warnings (2026-11-27).** The hub shows how full a hosted Panko is (status bar, a toast at 80% and when
  full) and setup → disk shows what takes room, emptying only what costs nothing to fill again (Anki packages,
  library downloads, saved photo-site answers). At the quota, steps that add files (downloads, audio, pictures,
  packages, reading pages) wait with a clear message; collecting finished batches never does. The account page has a
  bar; the admin page shows everyone's use and who is near their limit, and alerts when someone gets near or full.
- **Track D1–D3 built (2026-11-27): Panko on your own computer.** `uv tool install pankohub`
  then `panko hub` gives a working Panko: the hub and chat mode are part of every install (no extras), and an
  installed copy keeps everything in `~/Panko` wherever it's run from (`panko init --here` or `PANKO_HOME` for another
  folder); `panko --version`. Tried from a built wheel in a throwaway home: it opens on the setup wizard. The server's
  sign-in page links to `/host/install` (no account needed: what's different, install, start, Anki, chat mode) and
  serves the add-on there too. The same add-on syncs from a local Panko: the sync page makes a lasting code (the old
  launch key changed on every start), the add-on takes `127.0.0.1:8770` as an http address and stays quiet when Anki
  opens while the hub isn't running. Tested with the add-on's own network code against a real local hub into a
  scratch collection. On PyPI as `pankohub` (`panko` there is another project; the command stays `panko`): 0.1.0
  published 2026-11-27 from the `v0.1.0` tag and installed from PyPI in a throwaway home; 0.1.1 published
  2026-12-03; 0.1.2 (lesson recording) 2026-12-04; 0.1.3 (languages of their own, help page) 2026-12-04; 0.1.4 (Arabic with Darija and Fusha described) 2026-12-04. Windows: see the CI
  install check below.
- **Deploys survive a dropped connection (2026-11-27).** `deploy/update.sh` runs detached on the server with a lock
  and a log, and checks the new container answers. `.github/workflows/publish.yml` publishes `pankohub` to PyPI on a
  `v*` tag through trusted publishing (no token in the repo).
- **D4 built (2026-11-27): chat mode as a Claude Desktop extension.** `panko.mcpb` (`src/panko/mcpb/`) is a "uv"
  extension (manifest 0.4): a manifest, the icon, and a `pyproject.toml` naming this release of `pankohub`, so
  Claude's desktop app installs Python and Panko itself, with nothing installed first. Its one setting is the Panko
  folder (`~/Panko` by default; a local hub's copy offers its own folder). Offered on the hub's setup page (chat mode),
  on the install page, and by `panko mcp --bundle FILE`. Checked with Anthropic's `mcpb validate`, and its server
  started as Claude would (`uv run` in the unpacked bundle): pankohub from PyPI, all 28 tools, the chosen folder.
  Not yet tried inside Claude's desktop app itself. Also fixed: two threads saving the jobs file at once could
  write the older picture last (a flaky test showed it).
- **Picture pool, stage 2 of picture reuse (2026-11-28).** On a server, pictures one person found are offered to
  the others for cards with the same meaning (`host/pool.py`, the `pool` photo source, second after your own in
  every search, tagged `sh` on sheets). The front door collects them from everyone's cards every hour: photos under
  licences that let anyone share them (CC BY, CC BY-SA, CC0, public domain; not non-commercial, no-derivatives,
  Pexels or Pixabay), never pictures cut from your own sources, drawings only if their owner opts in. One copy per
  file, kept by hash; a person who stops sharing or leaves is taken out. Others see only the picture, its credit and
  licence. Switches in card design ("shared on this server"); the privacy page says what's shared; the admin page
  counts it. Tried on the local front door with two scratch accounts: the second one's chooser showed the first
  one's photo first, and taking it put it on the card with its credit.
- **Install checked on Windows, macOS and Linux in CI (2026-11-28).** The `install` job builds the wheel, installs it
  with `uv tool install` and runs `.github/scripts/smoke_install.py`: the hub opens in `~/Panko`, chat mode lists its
  tools, the Claude Desktop extension is written. Its first Windows run found two crashes, both fixed: the ✻ in the
  first line printed to a pipe, and every text file read in Windows' own code page, so the first Arabic word (the
  language presets) failed; every text read and write now names UTF-8, and a test keeps it so. The server's first
  pool fill after a deploy once took nothing; each fill now logs what it did and tries anyone it couldn't read again
  in five minutes.
- **Next:** the last of H5 (invite emails, when inviting more
  than a couple of people); backups before inviting anyone (`deploy/README.md` §5, skipped for now). DODa stays on
  (free and invite-only fits its terms; switched off if its authors object).
- The learner's own state (deck sizes, what's waiting on whom, plans) is in `data/STATUS.md` (git-ignored).

## Phases
| # | Phase | Status |
|---|---|---|
| 0 | Card design in a sandbox (note types, templates, real pictures) | v0.3 done |
| 1 | Provider layer: audio, pictures, LLM, behind swappable chains | ElevenLabs working (cached); OpenAI image generation working (`panko draw`); Azure untested (no key) |
| 2 | Panko store (SQLite) as source of truth; re-render notes from it | built: store, ingest inbox, in-place sync |
| 3 | Source adapters: teacher PDFs (vision LLM), Granola transcripts, Peace Corps, old Darija decks | lesson + 6 teacher PDFs + notes ingested and in Anki (extraction by Claude in chat); old Darija decks stages 1–2 in Anki (checked + region pass) |
| 4 | Lessons and recordings as sources: speech-to-text, timed units, native clips | built 2026-11-25 (Scribe, units, clips at ingest); still to do: a real lesson end to end, speech-to-text guided by the sheet, a second engine to compare. Recording your own lessons needs your teacher's consent |
| 5 | Verification: lexicon grounding, CAMeL Tools checks, doubt flags | built 2026-11-25: `panko verify`, `[morph]` chain (CAMeL Tools, in its own environment), checks at ingest, readings as evidence, ungrounded dialect words listed; run with real CAMeL Tools 2026-11-25. Later: CATT as a second vote on harakat, roots from Qabas/kaikki, conjugation tables generated |
| 6 | Migrate studied notes from old decks (pylib, Anki closed, one full sync) | Darija: done (studied notes converted, history kept). Second round (Fusha decks, Serious Explorer) after other languages are supported: one Fusha deck, production cards on, no transliteration; Serious Explorer's pictures and word recordings are kept, example sentences and their audio generated |
| 7 | Chat interface: Panko's own MCP server | built as Standalone S3 (`panko mcp`); spec in `docs/SPEC-mcp.md` |

## Standalone track (from 2026-11-23)
Goal: someone else learning a language this way installs Panko, points it at their sources and Anki, and gets the
same checked cards, without a Claude Code session doing the thinking. Since S8 every step that used to be a
hand-written brief run by Claude agents in chat is a command (API mode) and a set of chat-mode tools.

| # | Step | What "done" means |
|---|---|---|
| S1 ✅ | **LLM provider chain** (built and live-tested 2026-11-23) | `providers/llm/`: Claude by default (Anthropic SDK), OpenAI as an alternative, same interface. Structured JSON output checked against a schema, retries, prompt caching, the Batch API for big runs (half price). Every paid run prints a cost estimate first and honours a budget cap. |
| S2 ✅ | **Prompts in the package** (built 2026-11-23) | The briefs move to `src/panko/prompts/` as generic prompts. Personal choices move to config: teacher and their Arabizi style, region, transliteration order, picture rules (hijab, no fez), what to skip. |
| S3 ✅ | **Chat mode: Panko as an MCP server** (decided 2026-11-23) | A learner with a Claude subscription runs the pipeline with no API credits: their Claude reads pages and judges, Panko serves tools (pages, rendered prompts, evidence, schema-checked submit, inbox, sync) plus a skill with the workflow. Same prompts and schemas as API mode. Spec: `docs/SPEC-mcp.md`. Built 2026-11-23 (`panko mcp`); the planned done-test (rest of Peace Corps) was moot since chat agents finished the book, so it was tried on a done page instead. Still to add: pictures/audio tools and a skill file. |
| S4 ✅ | **A command per step** (API mode, for unattended runs; built 2026-11-23 as `panko work run` over the S3 units: one pipeline instead of separate commands, deck rows and `examples` not yet wired) | `panko extract` (PDF pages via vision, text, transcripts, deck rows), `panko check` (verify + region, with evidence), `panko examples`, `panko dedupe` (clashes), `panko pictures decide`. Parallel, resumable, cached per item; they write the JSON that `ingest` / `pictures apply` already read, so the human review points stay. |
| S5 ✅ | **Evidence and settings for anyone** (built 2026-11-23: `panko init`, `panko refs`, `[anki]` decks/profile/card map) | `panko init` writes the config: Anki profile, deck names, varieties, voices, keys. Nothing hard-coded (profile "User 1", "Panko Sandbox", the old-deck card map: detect which side shows Arabic from the templates, with an override file). Open evidence downloads itself (DODa); private dictionaries are a path in config. |
| S6 ✅ | **Packaging and docs** (built 2026-11-23; AGPL-3.0-or-later; publishing is your call) | README quickstart for a new learner, licence, a worked example on a free source (Peace Corps), tests with a fake Anki and fake LLM. Publish when you decide. |
| S7 ✅ | **Check it matches** (done 2026-11-23 on a teacher sheet and 25 deck rows; the Fusha round waits for your call) | Re-run one teacher sheet and one old-deck batch through the commands and compare with what the agents produced. Fix the prompts until they agree. Then the Fusha round (Phase 6, second round) runs on the commands too. |
| S8 ✅ | **The steps still done by agents** (built 2026-11-23) | Picture choice from the contact sheets as a command (`pictures-pick` prompt, API) and as chat tools; example sentences (`examples` prompt) and gloss clashes as commands; an audio tool and a packaged skill file for chat mode. Then the Peace Corps pictures run on the chat-mode picture step. |
| S9 ✅ | **Any language** (built 2026-11-25) | Nothing Arabic-specific left in code or prompts: script detection, romanisation rules, references and voices come from config; a worked setup for a second language. Built as `panko.lang` + language presets (Moroccan Darija, Spanish); Arabic rules kept in one module; Spanish tested end to end. Not yet: a real Spanish source run with the model, presets for more languages, a morphological analyser for a second language. |
| S10 | **Panko hub** (steps 1 and 2 built 2026-11-26, `docs/SPEC-library.md`; step 3 under way, H1 built, `docs/SPEC-hosted.md`) | A web dashboard or app: search pre-built language decks, or configure your own (language, varieties, sources, card types) and have Panko build it; the same pipeline behind it. Three steps (your call, 2026-11-26): (1) a local dashboard, `panko hub`, built; (2) a shareable deck library; (3) a hosted web service, private at first. |

S10 has numbered tracks of its own: one per later step, and D for running it on your own computer:

| Track | Step | Status |
|---|---|---|
| **L** (S10 step 2): the deck library, `docs/SPEC-library.md` | L1 Panko packs (`panko pack build`, `panko library import`) · L2 `panko publish` · L3 the library repo, `panko library list` / `get`, the hub's library page · L4 updates (a deck's v2 over v1, your edits kept) | L1–L3 built 2026-11-26, library live; L4 waits for a deck's v2 |
| **H** (S10 step 3): the hosted Panko, `docs/SPEC-hosted.md` | H1 hosted mode inside Panko · H2 the front door and the server · H3 the Anki add-on · H4 chat mode remotely (MCP over HTTP, OAuth) · H5 polish (jobs survive a restart, quota warnings, invite emails, monitoring) | H1–H4 deployed; H5: restarts, monitoring and quota warnings done, invite emails to do |
| **D** (after H5): Panko on your own computer, for those who don't want an account | D1 a package: `uv tool install pankohub`, then `panko hub` · D2 an install page, linked from the sign-in page ("or run it on your own computer") · D3 the Panko sync add-on tried end to end against a local Panko (one add-on for both) · D4 chat mode as a one-click Claude Desktop extension · D5 a signed double-click app, only if people ask | D1–D4 built, `pankohub` 0.1.4 on PyPI; D5 only if asked |

Order (your call, 2026-11-23; product first from 2026-11-25): Phase 4 (lessons and recordings, built), Phase 5
(verification, built), S9 (any language, built), S10. Card migration (Peace Corps pictures and sync, the Fusha round of Phase 6) waits until
you pick it up again. Settled: AGPL-3.0-or-later, published on GitHub; Opus for every step, batches
for big runs; one Fusha deck, production cards on by default for every language, no transliteration on Fusha cards.

## Open questions
- (none open)
