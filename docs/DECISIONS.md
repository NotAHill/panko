# Decisions

Newest first. One paragraph each: what, and why. Reverse one by adding a new entry.

**2026-12-04 · The teacher overheard on the learner's microphone is dropped when tracks are merged.** Without
headphones the learner's track also holds the teacher (a third of its words in the first lesson), so every teacher
line came twice, once as the learner's. At merge, a learner-track word is dropped when another track has the same
word (folded, direction marks off) within 0.6 s; words the learner says back later stay theirs. Dropping everything
said while the teacher's track has speech was tried and rejected: it cut real learner lines. Each track's raw
speech-to-text answer is kept (`stt-N.json`), so merging again (`work.merge_transcripts`) never pays twice.

**2026-12-03 · Panko records lessons itself, on a Mac: the call's sound and your microphone as two files.**
`panko record` (and the hub's "record a lesson" on the sources page) captures what the Mac plays with ScreenCaptureKit
(everything but Panko's own sound, or one app's) and the microphone with AVFoundation, through PyObjC (`record`
extra). Two tracks separate teacher and learner without diarization, and the learner's track is never clipped. Both
stamp audio with the host clock, and each file starts at the same instant, so `work add CALL --track ME` lines the
words up; no virtual audio device or ffmpeg capture (the learner's Mac had a silent virtual device as its default
input, so virtual inputs are skipped). Stopping adds the files as a lesson source (trust 90); transcribing stays a
separate, paid step. macOS asks the app Panko runs in for Microphone and Screen & System Audio Recording once.
Mac only, not on a server; Windows and Linux can add their own capture behind the same `Recorder`. Recording a
lesson needs the teacher's consent, and the hub says so.
*Hardened after the first real run (2026-12-04):* a recording nobody stopped ran 20 hours on a full disk, lost the
call's capture when the screen slept, and left both files unreadable. Now the files are written in 10-second
fragments (a crash or a full disk keeps what's done), the display is kept awake while recording (`caffeinate`), a
capture macOS stops is started again, and any audio that never came is put back as silence when the recording stops
(the writer closes gaps up, which would put the two tracks out of line). It stops itself, saved, below 300 MB free or
after 4 hours, and won't start with under 1 GB. `[record] dir` puts recordings on another disk.

**2026-12-03 · Your Claude plan can do API mode's steps, through Claude Code on your own computer.** Chat mode
spends nothing but means working from a Claude app; API mode works from the hub but needs paid credits. A third way
gets both: the `claude-code` model provider runs the Claude Code command line the learner installed and signed in to
(`claude -p`, headless: Panko's prompt as the whole system prompt, no tools, no MCP servers, no customisations,
nothing saved, the schema in `--json-schema`, page images on stdin), so the hub's buttons and `panko work run` run on
the learner's plan. Panko never signs anyone in: Anthropic doesn't let third-party apps offer sign-in with a Claude
account, so it only runs the learner's own `claude`, and drops any API key from its environment so the plan, not
the API, answers. Not on a server (a plan belongs to one person: hosted learners keep chat mode). Providers say
who pays (`paid_by`): those not paid per token show no price, no budget and no batches, and a plan usage limit stops
a run like running out of credits. Same prompts and schemas, so results match API mode with the same model. Also
`openai-compatible` (any OpenAI-style server at `base_url`, a local model free), with the warning that open models
did much worse on the house rules; re-run the three-model test before trusting one.

**2026-11-28 · Only words get example sentences.** A phrase is already its own example, so phrases are never flagged "no example", never counted on the overview and never sent to `panko examples` or chat mode's examples step. Replaces the 2026-11-27 rule that phrases of up to four words needed one too (your call).

**2026-11-27 · A full Panko stops adding files, never stops working.** At its quota a hosted Panko still opens,
reads, edits and syncs; only steps that add files wait (downloads, audio, pictures, Anki packages, reading pages),
with a message saying what takes room. Collecting finished batches never waits, since those answers are paid for.
Setup → disk empties only what costs nothing to fill again; audio (paid for) and your pictures and sources are never
offered for emptying.

**2026-11-27 · A picture belongs to a meaning, is reused only when confirmed, and never between synonyms.**
Pictures you already have are offered for cards with the same meaning (the gloss's main sense and part of speech),
first in every search and as a list on the pictures page, but always confirmed (by you, or the model picking from a
sheet): "glass" can be a cup or the material. The list only offers pictures from another variety: two words of one
variety with one meaning are synonyms, and the same picture would make their production cards look alike; a file
already shown on a card of the card's own variety isn't offered either. For varieties studied side by side the page
suggests another photo of the same thing (the photos found for the first card come up, free), since the same
picture on both cards can bring the other variety's word to mind.

**2026-11-28 · The server's picture pool shares only what anyone may share, and never says who.** A photo goes in
when its licence lets anyone pass it on for any use (CC BY, CC BY-SA, CC0, public domain); non-commercial and
no-derivatives licences stay out (some sites mean personal use, and the pool keeps a resized copy), and so do Pexels
and Pixabay, whose licences forbid passing the files on as a collection. Pictures cut from someone's own sources are
never shared; drawings only when their owner opts in. The front door collects from everyone's cards every hour rather
than each Panko sending pictures, so stopping sharing or leaving takes your pictures out without your Panko running.
A Panko asks the pool with its own front-door secret; the answer carries the picture, credit and licence, never the
person, card or gloss it came from, and your own pictures never come back to you from it.

**2026-11-27 · Chat mode on your own computer is a "uv" Claude Desktop extension that installs Panko from PyPI.**
A classic Python extension must carry its dependencies, and compiled ones (pydantic, under the MCP library) can't be
carried portably; a uv extension holds only a manifest and a `pyproject.toml`, and Claude's desktop app installs
Python and the pinned `pankohub` release itself. So a release has to be on PyPI before an extension names it: bump
the version and push its tag together. The extension and `panko hub` share one folder, the extension's only setting.
Claude Code and checkouts keep `panko mcp --config`, which runs the local copy.

**2026-11-27 · A server update runs detached from the terminal that started it.** A dropped SSH connection once
stopped `deploy/update.sh` between creating the new container and starting it, and the site was down until someone
noticed. Now the update runs on its own on the server (nohup, its own session, from a copy of the script so
`git pull` can't change it mid-run) with a lock and a log; the terminal only follows the log. After switching it
waits for the container's health check and starts it once more if it didn't start.

**2026-11-27 · An installed Panko is complete and keeps one folder, `~/Panko`.** The hub and chat mode became core
dependencies (a few small libraries), so `uv tool install` needs no extras and `panko hub` just works; the extras
stay as empty names so old commands still run. An installed copy no longer falls back to the current folder, which
scattered `config/` and `data/` wherever someone happened to run it; a checkout still uses itself, and a folder with
`config/panko.toml` above the current one still wins. On PyPI it's `pankohub` ("panko" is taken by another project); the
command and the module stay `panko`, and installs come from GitHub until the first release is published. The add-on gets a lasting code on a local Panko (made on the sync page, a file only you can
read), because the hub's launch key changes on every start; it's checked only on 127.0.0.1, like the rest of the hub.

**2026-11-27 · Panko on your own computer is a track of its own (D), offered from the sign-in page.** For people
who don't want an account: the same CLI, local hub and local chat mode a developer uses today, made easy to install.
Staged so the cheap parts come first: a package and an install page, then the same Anki add-on pointed at a local
Panko, then a Claude Desktop extension for chat mode; a signed desktop app only on demand (signing costs money and
needs its own updater). Trade-offs accepted: chat mode works only in Claude's desktop apps there (the web and phone
apps can't reach a computer), and each person brings their own paid keys (no shared server keys).

**2026-11-27 · Monitoring: GitHub checks from outside, ntfy carries alerts, nothing new to sign up for.** A dead
server can't report itself, so a scheduled GitHub workflow asks `/host/health` every 15 minutes and GitHub emails
when it fails; the address is a repository secret, so the public repo doesn't name the server. What only the server
knows (a user's Panko crashing, a full disk) is shown on the admin page and, with `PANKO_ALERT_URL`, sent to any
address that takes a POST (an ntfy.sh topic needs no account). Alerts never carry a user's content.

**2026-11-27 · A job a restart cuts off is replayed from its request; a paid one asks again.** Every job keeps the
request that started it, and the steps already keep what they finished (model answers in the cache, audio files,
saved photo searches, ingested units), so starting the same request again does only what's left. Free jobs start
again by themselves, once (a job that is cut off twice may be what stops the server). A paid job never reuses its old
yes: resuming it prices what's left and asks, like any paid step.

**2026-11-27 · A phrase that ends like a sentence is its own example.** Example sentences go to words and to
phrases of up to four words, but most short phrase cards are whole sentences ("How was the trip?", "It's too
expensive"), and giving those another sentence adds nothing. A phrase whose Arabic or gloss ends in . ? ! or ؟
counts as a sentence, like a phrase longer than four words already did.

**2026-11-27 · Without a voice filter in config, the voices page works one out from the language.** Only the
shipped presets set `[audio.elevenlabs] library`, so a learner of Iraqi Arabic saw every voice in ElevenLabs'
library. When `library` is empty, `lang.voice_filter` decides: for Arabic, `lang/arabic.py` maps a word in the
variety's or language's name to ElevenLabs' accent label (Iraqi, Gulf, Levantine, Egyptian, Moroccan, Modern
Standard), else Arabic voices of any accent; other languages still show everything. A `library` in config wins.

**2026-11-27 · A language kaikki.org has no file for gets its Wiktionary reference from Wiktionary itself.**
kaikki.org publishes per-language extracts only for languages with many entries (Moroccan and Gulf Arabic, not
Iraqi Arabic, which has about 220 lemmas). When its file is missing (404), `panko refs --download` lists the
language's lemmas from Wiktionary's API and fetches each one's definitions, writing the same `word`/`pos`/`glosses`
lines (up to 3000 lemmas; more would have a kaikki file). One reference that fails no longer stops the others.

**2026-11-27 · On the server, the front door is its own OAuth server for chat mode.** The learner's Claude
connects to `<site>/mcp` as a custom connector, so the front door implements the MCP authorisation spec itself
(dynamic registration and client metadata documents, PKCE, consent, rotating refresh tokens) rather than bringing in
an identity provider: the accounts already live there, it adds no service and no cost, and a grant is one row the
learner can end on their account page. `/mcp` takes the access token only, never the session cookie, so no web page
can call the tools on a signed-in learner's behalf. Each user's Panko serves MCP statelessly, so stopping an idle
Panko never breaks a chat. Tool errors are passed to Claude as `ToolError`s with their reason, since the MCP SDK
hides the text of any other exception.

**2026-11-27 · A PDF's text layer reaches the model only when it can be trusted.** Scanned books (the Internet
Archive's, for one) carry an invisible OCR layer that reads Latin well and mangles Arabic. When a page's text is
OCR (`GlyphLessFont`) and the learner's script isn't Latin, or it's stored as shaped glyphs, or too many of its
words are broken, the model gets the page image alone (`lang.text_layer`, `work.page`); the hub still shows the
layer, folded, with the reason. The image was always the truth; a bad layer only cost tokens and invited mistakes.

**2026-11-26 · The front door keeps sessions on the server and asks nothing of the browser.** Sessions are
random tokens stored hashed in `host.db`, not signed cookies, so disabling someone or changing a password ends their
sessions at once. Changes are guarded by SameSite=Lax plus an Origin check on every POST, so the front door's pages
need no script and no CSRF tokens; the hub's own `X-Panko` header still guards its changes behind the proxy. A
deleted account's folder is moved aside, not erased, until `panko host purge`, so a mistaken delete can be undone.
Each user's Panko gets a small environment of its own, never the front door's.

**2026-11-26 · The hosted Panko starts on Oracle Cloud Always Free with a DuckDNS name.** It costs nothing:
Oracle's free Arm machine (2 cores, 12 GB) is the only free server big enough for Panko and CAMeL Tools (Google's
free machine has 1 GB; Fly.io has no free tier for new accounts), and DuckDNS gives a stable name that points at
it, with HTTPS from Let's Encrypt through Caddy. Platform names like `github.io` or `vercel.app` only point at
those platforms, and a proxy through Vercel would cap uploads and long jobs and see every password. Your own domain
on Cloudflare with a Tunnel (about $10 a year, no open ports) comes later; moving changes the address once.

**2026-11-26 · On the server, limits come from the environment, and nothing a user writes reaches outside their
folder.** A user can edit their own config and keys, so the quota, the upload limit, the front door's secret and the
CAMeL Tools interpreter come from the environment the front door starts their Panko with, never from their config.
Every path from a user or their config is kept inside their folder (`config.inside`), and URLs from the config must
be public https (`config.public_url`), since all users' Pankos run as one system user on one machine. Keys can be
set from the hub's setup page in every mode (written to `.env`, readable only by you, used at once). WAL stays off
locally so copying `panko.db` is still a whole backup; the busy timeout is on everywhere.

**2026-11-26 · The hosted Panko is a website first.** Not a desktop or phone app: one codebase, nothing to install
but the Anki add-on, any device with a browser. What only a local program can do (writing into Anki, noticing a
lesson call) goes to small helpers: the Anki add-on now, a menu-bar recorder maybe later. DODa stays on; it is
switched off if its authors object.

**2026-11-26 · A hosted Panko runs one Panko per user, and an Anki add-on carries the cards.** For you plus a
few invited people, on one small server (a plain server or a container host with a disk; serverless platforms
like Vercel can't hold Panko's long jobs, store and media). Panko assumes one folder per process, so the server
runs one Panko per user with `PANKO_HOME` set to their folder, behind a front door that handles accounts, invites
and OAuth, and stops idle ones. Each user's keys and spend stay theirs (their own API key, or their own Claude in
chat mode). Cards are rendered on the server and an Anki add-on writes them in place under the same rules as sync
(no MyNotes, no deletes, no field changes). Spec: `docs/SPEC-hosted.md`.

**2026-11-26 · The library repo is `panko-decks`, and its decks can carry their audio.** The library is
github.com/NotAHill/panko-decks: a README for both kinds of learner, `index.json`, and one release per deck version.
Card text is CC BY-SA 4.0, and photos keep their own licences, listed in each pack's `credits.json`. A deck's audio
goes in when it was made on a plan with a commercial licence (ElevenLabs' paid plans); otherwise the deck goes out
without audio. You publish; Panko only prints the steps.

**2026-11-26 · Getting a deck: checked downloads, and the library can be a file.** `panko library get` and the
hub's library page download a deck only over https and only into `[library] dir`. Each file is checked against
the index's sha256 before anything is imported, and a file that doesn't match is deleted. The index can be a local
file with the decks beside it, so a deck can be tried in an empty Panko before it's uploaded. Index entries are
data: one with a bad id or no files is skipped. Taking a newer version over an older one waits for L4, so until
then Panko refuses rather than half-updating.

**2026-11-26 · What a published deck leaves out.** `panko publish` is for strangers, so it is stricter than a pack
built for a friend. A photo keeps its place only under a licence Panko can read: CC (NC, ND and SA included, since the
library is free), public domain, Pexels, Pixabay, or drawn for Panko. Any other photo is dropped and the card goes
without it. Only sentences written by Panko or from a source listed in `[library] public_sources` go in. Lessons,
teacher sheets and shared decks of unknown licence stay out, and a public source keeps its name as attribution.
People named in private source titles ("Lesson with X", "X's notes") and `[library] private_names` are looked for in
the card text. An example or note naming one is dropped. A card whose word or gloss names one is left out. Picture
credits aren't searched: they must stay, and a photographer can share a name. Panko writes the files, the index entry
and a report for you. It never uploads.

**2026-11-26 · A pack is imported through the unit queue, and its cards stay apart.** `panko library import`
writes a pack's cards as already-submitted units, so the same ingest that handles a book decides each one, and its
held cards are settled the same way. A pack's verdicts are kept (no paid re-check). Two cards the pack keeps apart
stay apart, even when they differ only by a shadda. Cards of a variety the learner doesn't have are skipped, not
added to their config.

**2026-11-26 · The hub shows whether chat mode or API mode is in use.** The model's work is done either by the
learner's own Claude through Panko's tools (free here) or by Panko with an API key (paid). The status bar says which:
chat mode while a Panko tool was called in the last 15 minutes, otherwise API mode when a key is set, otherwise no
model. Hovering it, or the setup page, gives both states. Panko can't see a Claude connection directly (Claude starts
the server when it needs it), so the MCP server notes the time of each call. Claude sessions in this folder get the
tools from `.mcp.json` and use chat mode unless the learner asks for API mode.

**2026-11-26 · The deck library: Panko packs and an .apkg, on GitHub, published by you.** A shared deck is a Panko
pack (entries, pictures, audio, credits) with an .apkg built from it. Anki-only learners take the .apkg; Panko
learners import the pack and keep building their own deck on top. Importing a pack is ingest, so a deck someone
already partly has merges instead of doubling. Files are on GitHub releases (too big for git), listed in an index
in a separate repo that the hosted service can read later. Only you publish until the format settles. Publishing
drops photos with no known licence, examples from private lessons, doubtful words and native clips. Uploading
stays a manual step. Spec: `docs/SPEC-library.md`.

**2026-11-26 · You settle gloss clashes card by card; the model only suggests.** Each card in a clash group has a
choice in the hub (keep, a sharper gloss, recognition only, or the same word as another card in the group), saved
as you make it and marked as yours, so the model never overwrites it and groups you chose for aren't sent to it. A
group you call fine stays out until a new card joins it. "The same word as" makes an inbox card a duplicate of the
kept one (not a rejection), and the model's own drops name the card they copy so they do the same.

**2026-11-26 · Cards can be shared as an .apkg, built apart from your Anki.** `panko export` and the sync page's
"share as a file" build the package in a scratch collection with Anki's own library (the `apkg` extra), so the real
collection and its history are never opened. It holds active cards, the pictures and the audio already made (nothing
is paid for), and no scheduling. Where each word came from and clips cut from lessons stay out unless asked for,
because source names can name a teacher; photo credits stay because the licences need them. Note guids come from the
Panko id and the note type ids are fixed, so a friend who imports a newer package gets updates, not copies. Packages
run to hundreds of MB, so the hub writes them to `[export] dir` and checks free space first.

**2026-11-26 · Set-aside cards without a reason were duplicates.** Chat agents set them aside as spelling or
wording variants in the 22-23 November merges without recording which card each copied; the hub had called them
rejected. Each now points at its closest card (`merged_into`), with other close cards in `merged_also` for those
that had more than one.

**2026-11-26 · Set-aside cards are duplicates or rejected, and a rejected word stays rejected.** The store keeps one
status, `retired` (never sent to Anki, never deleted), but the hub shows two tabs: duplicates (folded into the card you
keep; their sources show on it) and rejected (words you said no to; back to the inbox undoes it). Reading a source used
to ignore retired cards, so a rejected word came back to the inbox when a later lesson had it. Now a rejected word seen
again gets the sighting and stays rejected (the ingest report counts them), and a duplicate's sighting goes to the card
that was kept.

**2026-11-26 · A retired card keeps why it was retired.** Rejecting from the inbox, in chat or on the command line,
and dropping a card for a gloss clash, now store a reason with the card (`retired_why`); it goes when the card comes
back. Duplicates keep `merged_into` ("same as <id> …"), and the hub links both ways: the copy points at the card that
was kept, and the kept card lists its copies. Retired cards rejected before this have no reason, and the hub says so.

**2026-11-26 · Voices are picked per variety.** `[audio.elevenlabs] library` holds the default filter and one
sub-table per variety (`fusha = {accent = "modern standard"}`), so the Fusha list shows Fusha voices. "Yours" lists the
voices in your account that suit the variety, Panko's own first; the library is one click away.

**2026-11-26 · "No picture" is a choice, and the picture queue respects it.** Prayers, grammar words and the like are
often better without a picture. A card set to no picture leaves the waiting list and the no-picture counts; the hub
can set it per card or for every card with a tag, and undo it.

**2026-11-26 · The hub works for someone who has never used Panko.** Tested against an empty Panko folder: pages that
need a language say "set up Panko first" instead of failing, the setup form chooses no language for you and requires
one, the overview of an empty folder is a "start here" list, a source page says what reading it needs (an API key, or
chat mode for free), and adding a second source with the same title gets its own id instead of replacing the first.
One Panko folder held one language then; since 2026-12-04 a variety can be a language of its own (below).

**2026-11-26 · Choices made in the hub live in `config/hub.toml`, laid over `config/panko.toml`.** Card design, picture
sources and voices can be changed from the hub. Writing them into `panko.toml` would lose your comments (Python can
read TOML but not edit it in place), so the hub writes a small file of its own that `settings()` merges on top.
Deleting a section of it undoes that choice; `panko.toml` is never written by the hub.

**2026-11-26 · Card design is templates and styles only, so it never forces a full sync.** In the hub you choose
what the back of a card shows and in what order, what the fronts carry, sizes, a font, your own CSS, and which card
types new words get. Up to four sections of your own (a mnemonic, a culture note…) use the spare fields every Panko
note already has, and what each card says in them is the entry's `extra`, edited per card. The field lists and the
card templates' names never change, so the next sync updates templates and CSS in place. The default design
reproduces the built-in cards exactly (a test checks), and a test checks that no design can use a field that
doesn't exist. The answer (the word and its meaning) always shows.

**2026-11-26 · Picture choices: the chain from the hub, and a wish per card.** The `[images]` chain (which photo
sources, in which order) and whether drawings are allowed are switches in the hub's card design page. A single card
can ask for a real photo, a drawing or no picture, and say what it should show; the wish travels to the planning
model with the card, and "no picture" keeps it out of the search. Drawings stay off unless `generate` is in the
chain, so turning them off really stops the paid step.

**2026-11-26 · Voices are chosen by listening.** The hub's voice page browses the ElevenLabs shared library,
filtered by your language and accent from config (or any accent), by man or woman, with each voice's sample. Up to
four voices per variety, in order: every word is read by each. Choosing a library voice adds it to your ElevenLabs
account (they need a paid plan to speak), then saves the names and ids. The confirm dialog says that the next sync
makes new audio for every card of that variety, which costs money and which the sync plan prices first.

**2026-11-26 · The logo is a slice of toast, not an Anki card.** The first mark used Anki's card frame and gloss.
Copying them risked trademark confusion for a public tool that works with Anki, so the logo is Panko's own: a
green tile, a toast slice with a piece broken off, and crumbs. The hub's header uses the small version (the
favicon) and its overview the full one.

**2026-11-26 · The hub's colours come from the logo: blue to lead, green and crust to mean something.** You asked
for less purple, more grain, no pointer glow and "blue-ish, using colour theory". Blue leads (links, focus, the
primary button): it sits next to the logo's green on the colour wheel, so the two read as one family. Green means
done or in Anki. Crust orange, the complement of blue, means warning or money, so it stands out exactly where
attention is needed. Purple is left as a trace in the background light. The grain is stronger and sits behind the
text, blur is kept for the frame (top bar, sidebar, status line, dialogs) and not every panel, and the light no
longer follows the pointer. Copy avoids the "·" separator and lists of three where a plainer sentence works.

**2026-11-26 · The hub is local first, a terminal in glass, and a thin layer over the same modules.** You chose all
three hub steps, in order: a local dashboard made very good, then a shareable deck library, then a private hosted
service. Step 1 is `panko hub`: Starlette and plain JavaScript with no build step, so it installs with Panko (the
`hub` extra) and has no toolchain to rot. Its look is your call, in three rounds: Claude Code's terminal, then
more app-like (cards, sidebar icons, stat tiles, pills, meters), then back to monospace throughout with a purple
scheme over a slow, pulsing aurora with film grain (the aurora pulses faster while a job runs), then the colours
from the logo (see the palette entry above). Kept throughout: the block-letter banner, a `/` command
palette, and paid steps confirmed in a permission-prompt dialog. Motion stops for anyone who asks the system for
reduced motion. Every route calls the modules the commands and chat tools use, so the three ways in can't
drift. Long or paid steps are background jobs, run one at a time (one SQLite store, one budget) with their output as
a log; a paid step always answers with an estimate first and runs only with `confirm` and a budget. Safety, since it
can spend money and edit cards: it binds 127.0.0.1 only, checks the Host header (no DNS rebinding), needs the key from
the printed link (it becomes an HttpOnly, SameSite=Strict cookie), and refuses changes without an `X-Panko` header a
cross-site form can't send. Card previews render the real templates in a sandboxed iframe from `srcdoc`, with
pictures and audio inline and a policy that loads nothing from anywhere, because shared decks will bring text nobody
has read; everything else from an entry is escaped. The dev entry in `.claude/launch.json` uses a fixed key
(`dev-preview`) so the browser pane can open it; that only gets a page on this computer, and changes still need the
header.

**2026-11-25 · Any language: the language lives in config and one module; Arabic is a set of rules, not an
assumption.** Everything that depended on Arabic now asks `panko.lang`, which reads `[learner]`: `script` (a Unicode
script name or a list; letters are classified by Unicode, so no per-script tables are needed to tell them apart)
decides the submit check, the card font and direction and which CSV column is the word; matching keys are
case-folded and NFC for every language, with configured articles (`la casa` finds `casa`) and optional mark folding.
The Arabic rules (harakat, alef forms, ال, clitics, hamza seats, shadda, comparing with an analyser's reading) moved
into `lang/arabic.py` and only touch Arabic letters, so they run safely on any text: every stored key came out
identical. The Darija wording in the prompts (spelling convention, verb forms, Fusha as the standard, loan sources,
example notes) moved to `[learner]` and `[learner.examples]`, and a test keeps prompt files free of any language.
`panko init --language` fills all of it from a preset (Moroccan Darija and Spanish ship; any other name starts
neutral); a Latin-script language sets no romanisation, and items then need no `tl`. Cards mark target text with a
neutral `tgt` class and the variety (`data-v`) inside existing conditions, since a wrapper round a front would make
Anki create every optional card. The rename changes every note's field HTML once: a normal sync, no history lost.

**2026-11-25 · Standard Arabic is checked by an analyser; dialect only against references.**
The model's harakat and roots are the weakest part of a Fusha card, and a deterministic analyser knows them. Each
headword, form and example word must be one of the analyser's readings (letters equal, the harakat written a subset
of a reading's, so leaving harakat out is fine but a wrong one isn't; sukun, a fatha before alif and where tanween
sits are conventions, not errors), and the card's root must be one of theirs. Only spelling, harakat and root
problems hold a card back (`panko::doubtful`), and only candidates unless you ask: a part of speech that doesn't fit
or a word the analyser doesn't know is often the analyser's gap, so it's listed. A Standard Arabic analyser would
"correct" good Darija, so dialect words are only looked up in the references, and the misses go to your teacher,
untagged. The analyser sits behind a `[morph]` chain like every other tool. CAMeL Tools comes first; it pulls in
torch, so Panko calls it in whatever environment has it (a helper over stdin), keeping the project environment small.
Its real output added conventions to even out: the case ending is often left off and a headword's case is arbitrary
anyway, so the ending is loose (tanween counts as its vowel, anything goes where the reading has none); a dagger
alif counts as a fatha; the shadda of a sun letter after the article is dropped. CAMeL knows few imperatives
(ساعِدْ but not سافِرْ or مَثِّلْ), so an imperative is compared only with its imperative readings, and listed when
it has none.

**2026-11-25 · Recordings are sources; the words they say get the real speaker as card audio.**
A lesson or film recording is added like a PDF and transcribed once by the speech-to-text chain (ElevenLabs Scribe
first, language forced from config because auto-detect can take Darija for English). Word times turn it into
three-minute units the reader works through with the same prompts. At ingest Panko finds each item's words in the
transcript, cuts that moment with ffmpeg and indexes the clip by its text; the `native` audio provider, first in
the chain, then plays it on the card instead of a synthetic voice (once, not once per voice). The learner's own
voice is never used for a clip, and an existing clip is never replaced. Clips live in `data/media` because they are
the learner's material. Product first: moving the learner's own cards waits while Panko itself is built (your
call).

**2026-11-23 · Pictures are converted with Pillow, a core dependency; no macOS-only tools.**
Photo downloads and drawings were turned into JPEGs with `sips`, which exists only on macOS. CI (Ubuntu) failed
on it, and so would any learner on Linux or Windows. Pillow does the same job everywhere (JPEG, longest side
capped, never enlarged, transparency on white). Every card needs a picture, so Pillow is now a core dependency;
the `images` extra stays, empty, so older install commands still work.

**2026-11-23 · The last hand-run steps become commands and chat tools.**
Picture choice, example sentences and gloss clashes were briefs agents followed. They are now prompts in the
package with a command (API mode) and tools (chat mode) each, writing the same files, so another learner never
needs a brief. Picture choice searches photos for drawing-planned cards too, since a photo is free and a drawing
isn't, and reuses earlier search folders. A clash decision never removes a card already in Anki: a duplicate there
becomes recognition-only and is listed for the learner, because its review history matters.

**2026-11-23 · Fusha: one deck, production cards, no transliteration; doubtful items wait.**
Fusha gets one deck (no separate Quranic deck). Production cards (English → target) are on by default for every
language, Fusha included. Fusha cards show only the Arabic script: `[learner.translit] none_for` lists varieties
without transliteration, so another learner can choose the same for theirs. Serious Explorer's notes convert to
Panko notes keeping their pictures and word recordings; their example sentences and audio are generated. That
second Phase 6 round waits until Panko supports other languages. Doubtful items are kept in the store but not
activated until the learner clears one (by naming its id), so nothing unconfirmed reaches Anki.

**2026-11-23 · Words inside a taught phrase are items too; a teaching source isn't doubted on memory.**
S7 compared API mode with the chat agents. The packaged extract prompt kept a shop dialogue's lines as phrases but
not the words in them (bread, milk, change, dirham), so a sheet gave 31 items where the agents gave 55. A learner
needs those words, so each new content word in a phrase or example becomes an item with that line as its example.
The check also marked a teacher's words doubtful because it would have said them differently. A teaching source
now wins over memory: the item stays `ok`, the more usual word goes in `usual_word` and a learner note, and only
evidence can make it `doubtful` or `fix` (it did for ربعة, which DODa lists as "four"). Verbs with a fixed
preposition keep it in the headword (تخلص من), as in the learner's existing cards.

**2026-11-23 · AGPL-3.0-or-later, with a contributor agreement.**
Panko is open source so other learners can run and improve it. The AGPL rather than MIT means anyone who runs a changed
Panko as a service must share their changes, and it fits the AGPL `anki` library that migrations use. The owner isn't
bound by the licence, so a paid hosted service or a commercial licence stays possible. Outside contributions would
block that, so `CONTRIBUTING.md` asks contributors to grant the right to relicense what they contribute. Released
versions stay AGPL.

**2026-11-23 · Code and data apart: a Panko folder, templates in the package.**
An installed Panko can't keep a learner's config, store and media next to its code, so Panko works in a *Panko folder*:
`PANKO_HOME` if set, else the nearest folder up from the working directory that has `config/panko.toml` (like git finds
a repo), else the source checkout it runs from. A developer's checkout is its own Panko folder, so nothing moved. The
config and `.env` templates moved into the package (`src/panko/templates/`) so `panko init` works from a wheel. The
Claude snippet from `panko mcp --config` names the folder with `PANKO_HOME` for an install, since Claude starts the
server from its own working directory.

**2026-11-23 · Settings for another learner: a generic template, your config states your choices.**
`panko init` writes `config/panko.toml` from `panko.example.toml`, a template with no personal choices (no
dress rules, teacher, voices or private books), filled with a few answers; a learner adds their own rules to it.
Everything that was hard-coded for one person moved to config with the old values as defaults: deck names, the Anki
address and profile, the collection path (per operating system), and the migration card map, which is now detected
from the old note type's templates when config doesn't name it, since other people's decks use other note types. Open
reference data downloads itself (`panko refs --download`: DODa from its repo, Wiktionary from kaikki.org's extracts);
private books are only ever a path. Media file prefixes and note type names stay fixed: changing them would orphan
existing media and notes.

**2026-11-23 · "Same letters, another word" only when a doubled consonant says so.**
Transliterations are noisy: a model wrote شحال as `chhal` where the card has `sh7al`, and comparing whole consonant
skeletons made it a new word. Real same-letter pairs in Darija differ by gemination (ضحك d7ek / ضحّك de77ek,
رجع rje3 / rejje3, علاقة 3ala9a / 3alla9a), so two items with the same letters are different words only when their
skeletons are equal once doubled letters are collapsed but differ as written; any other mismatch is treated as the
same word with a spelling slip. POS splits a word only for verb vs anything else (دار house / to do) and noun vs
function word (ما water / not); adverb vs pronoun or adjective vs adverb are the same word labelled differently.

**2026-11-23 · API mode writes the same unit results as chat mode.**
`panko work run` is one pipeline per unit (extract → local evidence → check → picture plan) that ends in the same
`work.submit` a chat reader calls, rather than separate `extract`/`check`/`pictures` commands writing their own
files. One path into the store means one set of rules for validation and duplicates, and a source can be started in
chat and finished by API (or the reverse). Words the learner has are found locally before the paid steps, so they cost
nothing beyond extraction; near-duplicates go to the check as evidence and are still held at ingest for the learner
(the model doesn't get to decide "same word"). The budget covers the whole run, not each step; in batch mode each
step is one batch and re-running picks up from the cache. Output-size estimates come from the usage log per task.

**2026-11-23 · Chat mode: one result per unit, duplicates decided at ingest, sentences reach known cards.**
In chat the reader submits one result per unit (page, photo or transcript stretch): the unit's items, each already
checked and given a picture plan, rather than three separate submissions per step. The nine Peace Corps agents
worked this way and it halves the round trips; the prompts are still the packaged `extract`, `check` and
`pictures-plan`, read once per session. Results are schema-checked on submit (bounced with the errors) and wait in
`data/work/` until ingest, so a book can span many chats and nothing half-done reaches the store. Ingest, not the
reader, has the last word on duplicates: same letters and POS is the same word only when the transliterations'
consonants agree (ضحك d7ek ≠ ضحّك de77ek, which gets its shadda); anything close to an entry (spelling, wording, same
gloss) is held until the reader says `known_id` or `distinct`, instead of being merged or added silently. Known
words now get the source's sentences (skipping ones Panko wrote and ones that differ only in harakat), which the old
ingest dropped. Retired entries still count as "have it", so a rejected word doesn't come back. Paid steps stay
behind a dry run: `panko_sync()` shows notes and audio cost, `confirm=true` only after the learner agrees.

**2026-11-23 · No visible divider on card backs.**
Backs began with `<hr id="answer">`, which drew a line above the picture and made the card jump on flip (Anki scrolls
to `#answer` with `scrollIntoView()`). An empty anchor at the top still scrolled by the card's padding on backs
taller than the window, so backs have no `#answer` at all: Anki then shows the back from the top.

**2026-11-23 · More free picture sources before a paid drawing; no Unsplash.**
Two thirds of the Peace Corps picture plans were drawings, each one paid. The picture chain is now
source → Wikidata → Commons → Openverse → Pexels → Pixabay → generate. Wikidata goes first because a word's
Wikidata item usually has one well-chosen main image (P18) on Commons, which is precise for concrete nouns; it is
skipped for verbs ("to run" matched a brook). Pexels and Pixabay need free keys and both licences allow downloading
the file, which Anki media needs. Unsplash is left out: its API terms require hotlinking its servers, and an Anki
card can't. iNaturalist (animals, plants; only openly licensed photos) and ARASAAC (pictograms for actions) are
registered but off by default: ARASAAC is CC BY-NC-SA (personal use only) and its flat pictograms don't have the
hand-made look; try either for one run with `panko pictures search --providers inaturalist,arasaac`. Contact sheets
take candidates from each site in turn (10 per row, each tagged with its site) so the new sources show up next to
Commons. Every search answer is cached in `cache/images/` and each site is spaced politely; a site that rate-limits
for long is paused for the run (Pexels allows 200 searches an hour, so a big run fills over several passes, the
cache keeping what's done). Pixabay's image links expire after a day, so the chosen photo is looked up again before
download.

**2026-11-23 · Chat mode first: Panko runs inside the learner's own Claude.**
A third-party app can't bill a model call to someone's Claude subscription, so a Panko that only calls the API makes
every learner buy credits (~$30 a textbook). Instead Panko becomes an MCP server: the learner's Claude (Desktop,
claude.ai, Code) reads pages and judges, Panko serves the deterministic parts (pages, rendered prompts, evidence,
"already in your deck?", schema-checked submit, inbox, Anki sync). Same prompts and schemas as API mode, so results
match; API mode stays for unattended and batch runs. Spec: `docs/SPEC-mcp.md`.

**2026-11-23 · Opus stays the model for every step.**
A three-model test of the packaged prompts (about $0.80) found no step where a cheaper model is safe for the
learner. On checking, Haiku agreed with the earlier evidence-backed verdicts about as often as Opus (24 vs 27 of
50) but by saying `ok` to rows that had real errors, so a wrong word would reach a card unflagged; Sonnet agreed on
15, rewrote good rows and made some wrong corrections. On extraction both broke the house transliteration rules. For
examples and picture plans all three were usable, with a little Fusha creeping into the cheaper models' sentences.
The saving lever is batches (half price), not a smaller model. `[llm.tasks]` keeps the per-step override for anyone
who wants it, and the test should be re-run when evidence lookup lands (S3), since all three models judged from
memory here.

**2026-11-23 · Prompts ship with Panko; the learner's choices live in config.**
The briefs that agents followed in chat are now generic prompts in `src/panko/prompts/` (extract, deck, check,
examples, pictures-plan, pictures-pick), with shared parts (`_item`, `_verdict`, `_evidence`) and a strict JSON
schema each. Everything personal is filled in from `config/panko.toml`: `[learner]` (language, varieties, the
teacher's Arabizi style and the scholarly one, mainstream city standard, regions, topics, what to keep or drop,
picture rules) and `[evidence]` (which corpora and dictionaries the checker should trust and how to read them). A
test fails if a prompt file names a person, city, dictionary or picture rule, so another learner changes config,
not prompts. Prompts render the same for a whole run, so prompt caching makes the long instructions nearly free
after the first request. The packaged extract prompt writes the full item (glosses, grammar, an example per word),
so it costs about 6× more per page than a bare transcription: $0.17 for the densest Peace Corps page on Opus. On
that page Sonnet ($0.07) and Haiku ($0.005) read the words right but broke the house transliteration and article
rules, so extraction stays on Opus; cheaper models can be set per step in `[llm.tasks]` once an eval shows they hold up.

**2026-11-23 · How Panko spends on language models.**
Every LLM step goes through one runner (`panko.llm.run`). Before a run it counts input tokens on a sample and
prices the whole run; if the estimate is over the budget (`[llm] budget_usd`, $5 by default, `--budget` per run) it
stops before spending, and it stops mid-run if actual spend passes the budget. Successful answers are cached by
their exact input (prompt, file contents, schema, model), so re-running a command after a crash or a fix only pays
for what's missing, and big runs can go as half-price batches. Claude Opus 5.5 is the default (effort `medium`,
raised per task where it pays), with structured JSON output so answers always parse, and server-side refusal
fallbacks on. OpenAI sits behind the same interface for anyone who prefers it.

**2026-11-23 · Panko becomes a standalone package.**
Until now the thinking steps (extracting from PDFs and transcripts, checking glosses and region, writing example
sentences, resolving clashes, deciding pictures) were briefs in `data/` run by Claude agents in a chat session. You
want other learners to be able to do the same, so each of those steps becomes a `panko` command backed by an LLM
provider chain (Claude by default, swappable, per the no-lock-in rule), with the briefs turned into packaged prompts
and your personal choices moved into config. The human checkpoints stay: commands write the same reviewable JSON
files, and nothing reaches Anki without `ingest` / `activate` / `sync`. Peace Corps is the first source done this way.

**2026-11-23 · Phase 6: studied old-deck notes become Panko notes in place (`panko migrate`).**
Each old note you reviewed changes note type (official `anki` library, Anki closed) so every card keeps its id,
reviews and schedule. Old cards map by what they show first: Arabic → Recognition, English → Production. Panko then
fills the fields from the store, adds its tags to yours, moves the cards to `Panko Sandbox::Darija` and links the
note, so `panko sync` updates it from then on. Your old Front/Back stays verbatim in the hidden `Spare3`/`Spare4`
fields (including your own audio recordings), and sync never writes those two. A card you reviewed always keeps a
front, even on an entry that would otherwise be recognition-only; a never-reviewed old card for a card type that's
off is dropped. A note that held two words goes to the first; the second becomes a new note. Dry run by default; a
real run refuses while Anki is open and backs up the collection first. One full sync follows.

**2026-11-23 · The picture step is a command: `panko pictures export → search → apply`.**
It used to be agents plus scripts in a scratch folder. Now `export` lists cards without a picture, an agent decides
photo / drawing / skip per card (`PICTURE-BRIEF.md`) using `search` for Commons/Openverse contact sheets, and `apply`
downloads and credits the photos and draws the rest. Drawings can go through OpenAI's Batch API (`--batch`, collected
with `panko draw --collect`): half the price, no rate limit, results within 24 hours. Use it for big runs.

**2026-11-23 · No separate picture check; the hijab rule lives in the prompt.**
A vision check after each picture run (hijab, text, modesty) flagged mostly false positives: you looked at
every flagged picture and found them all fine. Once the hijab rule was in the house style, none of the ~1,400
drawings checked showed uncovered hair. So the check step is dropped: the style in `config/panko.toml` and the
prompt briefs carry the rules, and photos are chosen with them in mind.

**2026-11-23 · Drawings add a woman only when the scene needs one.**
Naming women in the house style ("every woman wears a hijab") nudged the model to put a woman in most pictures:
about two-thirds showed one, though a fifth of the prompts asked for one. The style now says: if a woman or girl
appears, she wears a hijab; don't add people the scene doesn't need. Prompts name exactly the people they want.
Applies from the next drawing run; existing pictures stay.

**2026-11-22 · Cards with no real picture get a generated drawing that helps you remember the word.**
Verbs, adjectives and abstract words rarely have a usable photo, so most of them had no picture. Now
`panko draw FILE` asks OpenAI's gpt-image-2 (low quality: in a test it looked as good as medium for these, at
about a ninth of the cost) for a hand-drawn ink-and-watercolour picture-dictionary drawing: one clear scene that shows
the exact sense ("to borrow": money moving towards the person), with no writing. Every woman and girl wears a
hijab and modest clothes (your wish, for religious reasons), and no clichés like fezzes. The house style lives in
`config/panko.toml`; per-word scene prompts are written by Claude (`data/sources/decks/DRAW-BRIEF.md`), and
words a picture wouldn't help (grammar particles, very abstract words) are skipped. Real pictures still come first,
and a generated one never replaces one. It's credited as "Illustration generated (model)" in Sources.

**2026-11-22 · Stage 2 of the old decks keeps only words common in DODa.**
Dave's Darija, Casablanca 1–2 and Darija hold ~5,400 headwords Panko doesn't have yet, many of them rare or
one-off sentences. Only rows with at least 10 hits in DODa's 86k-sentence corpus or a DODa word-list entry,
and at most six words long, go through extraction (1,763 rows), so effort and audio go to vocabulary you'll meet.
The rest stay in the deck exports and can be revisited.

**2026-11-22 · Long deck sentences become examples, never fronts.**
A long sentence makes a poor card (hard to recall whole from English) but is often the best example there is: real
Darija someone wrote down. So sentences longer than a short phrase, and sentences the extraction dropped as too long,
are checked for being natural and correctly translated, then attached as an example to a word they contain. They show
on that word's back and are read by both voices. Unnatural or unconfirmable ones are still dropped.

**2026-11-22 · Every example is read by both voices; one tap plays Badr, then Ghalia.**
With examples alternating, a card with one example only ever had the man's voice. Now the headword and every
example get both voices, and one ▶ tap plays them in turn. The template script plays the `<audio>` elements in a
button one after another (template edit, no full sync). It roughly doubles example TTS.

**2026-11-22 · Deck words get a dedicated region check.**
The first check of the old-deck rows looked at meaning and spelling; nearly everything came back pan-Moroccan by
default. A second pass (`data/sources/decks/REGION-BRIEF.md`) asks, per word, where in Morocco it's used
(north, Fes-Meknes, east, south, Hassaniya, rural), its register and the usual word, with evidence
(DODa, Routledge, Wiktionary's Moroccan entries, dialect papers, forums). Regional words get a `region::` tag and a
one-line note on the card back; cards already in Anki update in place.

**2026-11-22 · Old deck notes: extracted and checked in one pass, in stages; studied ones are never re-added.**
The six old Darija decks hold far more notes than were ever studied. Stage 1 is the notes you studied, the Peace Corps Darija
Dictionary and Most Used Moroccan (~1,080 rows). Rows are pre-matched against the store and DODa by script
(word lists and the 86k-sentence corpus), so the web is only needed for unattested items. Because the deck is
the least trusted source, extraction and checking happen together (`data/sources/decks/DECK-BRIEF.md`).
Each entry keeps `origin` (deck, note id, studied). `activate` skips entries from studied notes: Phase 6
converts those old notes in place so their review history survives, instead of adding a second note.
Stage 2 (Dave's Darija, Casablanca 1–2, Darija: ~8,900 rows) waits for your go-ahead.

**2026-11-22 · Your existing Darija cards are a source like any other, and get checked.**
Shared-deck cards are unverified, so they go through extraction and the same check (Routledge, DODa, web) before
anything becomes a Panko card. Studied notes keep their history through the Phase 6 migration; unstudied ones are
mined and later retired.

**2026-11-22 · Homographs are allowed in Anki; PankoID identifies a note.**
Anki rejects a note whose first field repeats another's ("duplicate"). Darija has real homographs (دار "house",
دار/يدير "to do", دار/يدور "to turn"), so sync adds notes with duplicates allowed and finds them by `PankoID`.

**2026-11-22 · Every ingested item is checked before it becomes a card; the checks are kept.**
You weren't sure some of the teacher's words were authentic or used everywhere. Each item is checked against
Routledge's *Introductory Course in Moroccan Arabic*, DODa (Darija Open Dataset, incl. its sentence corpus),
Wiktionary and the web, and gets a verdict (ok, fix, regional, uncommon, doubtful, drop) with evidence.
`panko ingest --verdicts` applies them: fixes replace fields, a short usage note goes on the card back ("the
everyday word is ساروت sarut"), unconfirmed items get `panko::doubtful`. The verdict is stored on the entry.
Hand-made `--overrides` win over verdicts. Keys are bare Arabic + part of speech, so two same-POS homographs from different sources (دار/يدور "to turn", دار/يدير "to do") collide in one key; split those by hand.

**2026-11-22 · In a set of synonyms, only the everyday word gets a production card.**
"Window" can't have two right answers on the English front. The everyday word (شرجم, ساروت, نعس, بيت…) gets both
cards; the others (شباك, مفتاح, رقد, غرفة…) get the recognition card only, so you still understand them.

**2026-11-22 · Homographs with different parts of speech are separate entries.**
دار "house" and دار "to do" no longer merge: the store matches on bare Arabic *and* part of speech.

**2026-11-22 · Words and phrases are told apart by tag, not deck. Everything sits under `Panko Sandbox` for now.**
Decks are a scheduling choice; tags are free and filterable. Decks: `Panko Sandbox::Darija` and
`Panko Sandbox::Fusha`, tags `kind::word` / `kind::phrase`. Supersedes the Words/Phrases decks.

**2026-11-22 · The Panko store (SQLite, `data/panko.db`) is the source of truth; Anki notes are rendered from it.**
Each entry is a JSON record keyed by a stable ID (`dw-00001`); the note's `PankoID` matches it. Sync renders the
note, compares a hash, and updates changed notes in place, so review history survives any design change. Sources and
sightings (who said what, where) are stored apart from entries, which is how a later source adds an example to a
word you already have instead of making a duplicate. Duplicates are matched on bare Arabic (no harakat, unified alef,
article stripped).

**2026-11-22 · Ingested words land in an inbox and go to Anki in small batches.**
`panko ingest` adds new items as candidates; `panko activate` promotes them. This keeps each day's new cards to a
handful and leaves room to fix pictures before cards appear. Everything ingested is tagged `panko::needs-review`
until checked.

**2026-11-22 · Until there is an Anthropic API key, Claude writes the extraction file in chat.**
The ingest step reads a JSON file (source + items) either way, so automating it later changes nothing downstream.

**2026-11-23 · Fusha words get the same two cards as Darija: Arabic + audio, and picture + English.**
The plural, verb-form and root cards repeated the same word several times a day, so they're off. The picture, grammar line
(plural, present · imperative · masdar, root) and examples are on the back. The extra templates stay
unused; removing them would force a full sync.

**2026-11-23 · Darija voices: Badr and Ghalia (ElevenLabs v3).**
Out of a six-voice audition, both were understood as Darija by speech-to-text, and only Badr was heard as كنابي exactly.
(Updated 2026-11-22: every example is now read by both too; see the newer entry.) The headword is read by both (man, then woman), and examples alternate between them, so you hear
two speakers without doubling the cost. Fusha keeps the built-in George for now. Voices are listed by name in
`config/panko.toml`; `uv run panko voices` re-runs the audition.

**2026-11-23 · Recognition front = Arabic + audio; no separate Listening card.**
You asked for hearing and reading together. `EnableListening` stays unused (the template is kept,
because removing it would force a full sync). On the back, the word plays again.

**2026-11-23 · Anki's page direction is pinned to LTR in CSS.**
Anki picks the direction from the first letter on the card. Once the badge was gone, the back
started with Arabic, so the English turned RTL (full stops at the start, Sources arrow flipped).
Only `.ar` elements are RTL now (since S9: `.tgt`, with the direction from the script).

**2026-11-23 · Production fronts show the picture + English; no separate picture-only card.**
A picture alone was ambiguous. `EnablePicture` stays unused (the template is kept, because removing it would force a full sync).

**2026-11-23 · Words and phrases go in separate subdecks: `<Variety>::Words` and `<Variety>::Phrases`.**
Each gets its own daily limits, and slower phrase reviews don't crowd out vocabulary. There are also
`kind::word` and `kind::phrase` tags for searching. The Anki MCP add-on allows only two deck levels, so
the sandbox decks are `Panko Darija::Words` and the like.

**2026-11-23 · Scripture is cited under the example, and never voiced by TTS.**
"Quran 16:75 (An-Nahl)" shows under the verse. This is content, not provenance. Audio for verses
will come from real recitation.

**2026-11-23 · (Superseded by Badr + Ghalia.) Interim Darija voice: ElevenLabs v3, built-in voice "George".**
Free ElevenLabs accounts can't use library voices (Badr, Ghalia… the Moroccan ones) or voice
design through the API. George round-tripped through ElevenLabs speech-to-text almost word for
word, so he reads it as Darija rather than MSA, but the accent isn't Moroccan. Switch by
changing `voice_darija` once on a paid plan.

**2026-11-22 · Example audio is tap-to-play mp3, word audio is a `[sound:]` tag.**
Anki autoplays every `[sound:]` tag on a side, so examples can't use them. A small
template script plays an `<audio>` element on tap. It must be mp3: desktop Anki's web
view can't decode AAC/m4a (this is why the v0.1 button did nothing).

**2026-11-22 · Cards carry no provenance, badges or hints in the body.**
Your feedback on v0.1: a card from a lesson must look like any other card. Sources and
audio/picture credits go only in the collapsed Sources section. The variety (Darija,
Fusha) comes from the deck, so no badge. Production fronts show only the English.

**2026-11-22 · Every external capability sits behind a provider chain.**
Audio, pictures, image generation, LLM and speech-to-text each have a named chain in
`config/panko.toml`, tried in order. This avoids vendor lock-in: use the best tool for each
job and swap it when something better appears. Real sources always come before synthetic
ones (native audio before TTS; a found photo before a generated one).

**2026-11-22 · No fallback to a voice that speaks the wrong variety.**
The macOS MSA voice reading Darija was "very wrong". Darija cards stay silent (no Listening
card) until a proper voice or a teacher clip exists.

**2026-11-22 · Teacher-said words not already in Panko become cards; teacher audio becomes example audio.**
No separate "you said it" or "correction" cards.

**2026-11-21 · Standalone app writing into real Anki, not a clone or fork.**
AnkiMobile is closed source, so fork-only features would never reach the phone. Two access
paths: the Anki MCP Server add-on while Anki is open, and the `anki` pylib with Anki closed
for schema changes (Change Note Type migrations).

**2026-11-21 · Build fresh note types; migrate only studied notes.**
Unstudied shared-deck notes are mined as source material, not converted. The AR • deck is
dropped; its audio will be re-pulled from the original Peace Corps source.

## Each Panko has its own Anki note types (2026-11-27, H3)
The Anki add-on writes the server Panko's cards into note types named after what it teaches ("Panko • Word (Iraqi
Arabic)"), not the shared "Panko • Word (proto)" that `panko sync` uses. Your call: one Anki can take cards from two
Pankos (Darija on the Mac, Iraqi on the server) and each keeps its own card design; with shared note types the last
sync would have set the look of both. Cost: moving the Mac Panko to the server later means either keeping its old
names for it or one Change Note Type (a full sync). The add-on also leaves a note in whatever deck you moved it to,
only adds tags, and refuses (never changes) a note type whose fields or card types differ.


## Every text file is read and written as UTF-8 (2026-11-28, D)
Windows reads and writes text in its own code page (cp1252) unless told otherwise, so the first Arabic word in a
language preset, a card or a cache crashed Panko there; CI's Windows install check found it on the setup page. Every
`read_text`, `write_text`, text `open`/`fdopen` and text `subprocess.run` names `encoding="utf-8"`, and a test
(`tests/test_encoding.py`) fails on one that doesn't. The console streams replace what they can't print instead of
crashing. Python's UTF-8 mode would do the same in one switch, but it has to be set before Python starts, which the
`uv tool` launcher and Claude Desktop's extension runner don't let us do.

## `panko sync` checks the profile and keeps another Panko's media (2026-11-28)
Anki opens on the last profile used. A sync with a test profile open (the add-on's) created decks and note types in
it, copied 16,000 media files there and deleted the server Panko's pictures as "stale", then stopped on a note it
couldn't find. Now a sync first checks that the open collection holds the notes this Panko synced before and stops,
changing nothing, when none are there. A note deleted in Anki is listed (`deleted_in_anki`), not re-added or crashed
on. Media cleanup runs after the notes are written and keeps every `_panko_proto_` file any note in the collection
uses, so a local Panko and the add-on's server Panko can share one Anki (both use that prefix). Deleted files go to
Anki's media trash.

## A source can teach another variety; Fusha items keep root, form and masdar (2026-11-30)
Reading the learner's Fusha decks showed three gaps. The deck prompt, worded for the main variety, drops
"standard-language-only words", which is every row of a Fusha deck; the submit schema had no place for the root,
pattern, verb form and masdar that Fusha cards show and Fusha decks give; and a new item was asked for a
transliteration even in a variety whose cards show none (`[learner.translit] none_for`). Now `work add --variety V`
(and `panko_add_source(variety=)`) records what a source teaches: its units say so to the reader (`about` on the
page, and the source note in API mode: judge rows as that variety, never drop a word for being it), and its items
default to it at submit and ingest. `root`, `pattern`, `form`, `masdar` are item fields in both modes, and no
transliteration is required for a `none_for` variety. Token counting for estimates falls back to a rough count when
the key is bad or there's no network, and the hub tests no longer see the real key.

## Reading a standard-language deck into a dialect learner's Panko: what ingest and migrate needed (2026-11-30)
Running 68 Fusha deck units (and a Darija picture deck) through ingest and Phase 6 found six gaps. (1) A near
duplicate was looked for across varieties, so a Fusha كِتَاب was held against the Darija كتاب: near duplicates are
now looked for within a variety only. (2) With no transliteration, `same_word` couldn't tell same-letter words apart,
so قَالَ "to say" and قَالَ "to nap", بَرَدَ and بَرَّدَ became one entry: for unromanised items the marks decide
(one spelling's marks must fit the other's, and a shadda one leaves out makes another word), then the root, the
present and the plurals. (3) A known item's old-deck note id was dropped at ingest, so Phase 6 couldn't find its
history: known sightings keep the item's `origin`, and API mode gives known deck rows theirs. (4) `panko migrate`
converted candidates only: a word Panko already had (active, with its own note) now takes the studied old note
instead when its Panko note was never reviewed (that note is deleted); when both have reviews both stay and the
report says so. (5) Cards in a filtered deck (a custom study session) are sent home before converting. (6) `migrate
--apply` made missing audio as it went, a paid step nobody had priced: it now uses audio already made, and the next
`panko sync` (with its `--dry-run` estimate) makes the rest. Also: `decide` settles several held items of one unit
one by one. The learner's two-word old deck lemon/orange rows were left out by hand (the deck's ليمون is lemon, the
learner's is orange).

## Help inside the hub, and a demo video on the front door (2026-12-04)
People using Panko had the tour, the ? beside each box and the shortcuts list, and nowhere to look up how to do a
step or to say something is broken. The hub now has a help page (sidebar, `g h`, `/help`, the last tour stop, and
it works before setup): the tour and shortcuts, short how-tos for each step (worded for a hosted Panko or one on
your own computer), and "something wrong?": the job log first, then your own Claude in chat mode, then a GitHub issue
(public: the page says to leave out keys and your own cards). The demo is a short screen recording from an empty
Panko to cards in Anki, recorded on a fresh folder, never the learner's own (it would show their sources). Where it
comes from is one place, `panko/help.py`: `PANKO_DEMO_URL`, else `help.DEMO` once a video is published. A front
door can serve one itself: `demo.mp4` in its data folder is played on the sign-in and install pages (same origin, so
the pages' `default-src 'self'` holds and nothing third-party loads before sign-in) and passed to each hosted Panko's
help page; a video elsewhere is only linked, opening in a new tab. A live demo account people could click through
was left for later: shared data, nightly resets and abuse limits for a page most people watch once.
The hub's add-a-source form also gained **teaches** (shown when a Panko has more than one variety), the hub's way of
saying what `work add --variety` says: before, a Fusha deck added from the hub came in as Darija.

## A variety can be a language of its own (2026-12-04)
"One Panko folder, one language" was a convenience, not a principle: a dialect and a language go through the same
steps, and most of Panko already worked per variety (deck, script, font and direction, romanisation, duplicate
checks, morphology, voices, what a source teaches). What was set once per Panko was how the reader is told about the
language (name, spelling, loans, examples, regions), the references, the speech-to-text language and the articles
left off when matching. Now `[varieties.<name>]` gives a variety its own of those: each key it sets replaces
`[learner]`'s for it, tables whole (Spanish never keeps Arabic's examples); the learner's own choices (gloss
language, topics, picture rules) carry over. `config.learner(variety)` is the one place that answers "what holds for
this variety". Prompts are rendered per language (`prompts.render(name, variety)`, `by_variety` keeps one language
per request, and the main language's varieties share one cached prompt); references name their `varieties` (one
that names none is the main language's); a lesson in another language is transcribed in it (or auto-detected, never
as the main language); its voices come from its own `voices` table. Matching keys stay one per Panko: articles of
every language are left off, and marks fold if any language folds them. A script check with no variety means the
main variety's script, never "any script here", so an English field of an Arabic deck isn't taken for a word once a
Latin-script language is added. Setup's "add a language" and `panko init --add LANGUAGE` append the table from the
language's preset (or a neutral one, given its script) and add the variety to `[learner] varieties`, keeping the
file's comments and a .bak. The strongest reason was hosted Panko: each account has one folder, so a second
language had no home there. Nothing about cards or note types changes, so no full sync.

## Arabic is the language; Darija and Fusha describe themselves (2026-12-04)
The Darija preset used to say the language was "Moroccan Darija", with Fusha a variety of it. The learner's question
was the right one: what they learn is Arabic, and Darija and Fusha are its varieties. The name wasn't only a label:
it is what the reading and checking instructions judge against ("is this genuine Moroccan Darija?", "drop
Fusha-only words speakers don't use"). So the language is now Arabic and each variety describes itself in its
`[varieties.<name>]` table without a `language` key (one with a `language` is a language of its own): `name` ("Moroccan
Darija", "Fusha (Modern Standard and Quranic Arabic)"), spelling, standard, loans, examples. Any variety with a table
gets prompts of its own (`prompts.language_key`), and no variety means the main (first) one, so a Darija source is
still judged as Darija and a Fusha one as Fusha, never as "Arabic" in general. What the prompts call a variety is
`config.called(variety)`. Kept as they were: one script and matching key, the shared romanisation (Fusha cards show
none), the references (they speak for both), regions, voices (chosen by the variety's name).
The Anki add-on names a Panko's note types after its language, and renaming them would make Anki new note types:
`[anki] note_types` now fixes that name (setup writes it; the learner's config says "Moroccan Darija", the name it
always had). Library decks match on the language or a variety's own name, so the Peace Corps deck, labelled Moroccan
Darija, still fits; packs made now carry both. Setup's button still says "Moroccan Darija" and sends the preset's slug.

## First setup asks two questions (2026-12-05)
Setup used to ask eight things at once (language, glosses, varieties, Unicode script name, romanisation, Wiktionary
name, deck, Anki profile), which a non-technical learner can't answer. Now it asks what you're learning and your own
language; the rest follows from the name (`setup.guess`): a preset when there is one (found by its title or
`aliases`: "Darija", "Moroccan Arabic", "Español"), else the script from `lang/known.py` (about a hundred languages;
"X Arabic" is Arabic script), a romanisation unless the script is Latin, one variety named after the language,
Wiktionary under its name. Typing "Arabic" offers which Arabic (`arabic.KINDS`: Moroccan Darija, Darija and Fusha,
Egyptian, Levantine, Gulf, Fusha only) without requiring an answer. A plain summary says what that means (script and
direction, romanisation, the decks in Anki); everything is still editable under "more". A language Panko doesn't know
starts with any script accepted. Guessing the language from the first source was considered: free for a source with
text (its Unicode script), but not for scans, photos or recordings until a model is connected, which on day one it
usually isn't; the name covers nearly everyone, so that waits until someone needs it.

## Anki decks come in as a file (2026-12-05)
Bringing in a deck you already have needed Anki open on the same computer with the Anki MCP Server add-on, which a
hosted learner can't do at all and a new one has no reason to have installed. Every Anki (desktop, and AnkiMobile
and AnkiDroid) can export a deck as an "Anki Deck Package (.apkg)", so that is now the way in: the hub's deck tab
gives the three clicks in Anki and takes the file, and `panko work add FILE.apkg` does the same. `anki/unpack.py`
reads the package itself (zip, then SQLite: the newer `collection.anki21b`, zstd-compressed with note types in their
own tables, or the older `collection.anki21`/`.anki2` with them as JSON) into the same deck JSON the MCP export
writes, so nothing after it changes. Media is left out (Panko finds its own pictures and makes its own audio), a
whole-collection backup (.colpkg) is refused with what to export instead, and an archive that unpacks past 1 GB is
refused. Studied notes keep their meaning: they stay in the old deck with their reviews and Panko makes cards for
the rest; a package exported without scheduling information has none studied, which the hub explains as the way to
get Panko cards for every word. Reading straight from Anki over MCP stays for those who have the add-on. Anki's own
library wasn't used to read packages: it is an optional extra and a large one, and reading two SQLite layouts is
small. The sync add-on could later offer "send this deck to Panko"; not needed while export takes three clicks.

## Panko reads your Anki decks itself (2026-12-05)
Exporting an .apkg is still a chore when Panko runs on the same computer as Anki. Anki keeps each profile's
collection as SQLite (`collection.anki2`, recent changes in `collection.anki2-wal`) and locks it exclusively while
it's open, so Panko never opens it: `anki/local.py` copies the two files into the Panko folder's `data/work` (not the
system's temp folder, which on a small disk can be full; it refuses when there isn't room), opens the copy, which
folds the WAL in, and reads it with the same code as a package (`unpack.from_db`). The copy is checked
(`quick_check`, with Anki's `unicase` collation registered) and taken again if Anki was mid-save; it is deleted
afterwards. Nothing in Anki is ever written, Anki can be open or closed, and no add-on is needed, so the hub's deck
tab simply lists your decks (with word and studied counts) and you pick one; `panko work add --deck NAME` does the
same. Which collection: `[anki] collection` or `profile`, else the only or the most recently used profile; the hub
offers the others. Hosted Panko, or a deck from another computer, still comes in as an .apkg, and the MCP export is
kept only for when there is no Anki folder on the computer.

## Publishing from the hub hands over an issue, not an upload (2026-12-05)
Publishing was terminal-only. The library page's "share yours" tab (beside "browse": getting decks and sharing yours are different jobs, for different people, but one place) runs the same `library.publish` (check, then build as a job)
and ends with the files to download and a "new deck" issue on the library repo, filled in with the deck's entry:
only the repo's owner can make releases, and Panko still never uploads anything itself. When `[library] repo` is the
learner's own, the page shows the `gh release create` steps instead. Which sources may share sentences is chosen on
the page (ticked against the sources the check found) and saved as `[library] public_sources` in `config/hub.toml`.
The version follows the library's index as well as earlier builds, so a cleaned export folder can't make v1 twice.
GitHub takes files up to 25 MB in an issue, so the page says when a pack needs a download link instead.

## Setup downloads the language's references by itself (2026-12-05)
A first run in a brand-new Panko read a deck and checked 73 words with no reference data at all: the setup page
listed the references as missing, but nothing asked for them, so every check said "no local evidence; memory only".
Now writing the config (setup's "start", or "add a language") starts the download of whatever free references that
config names and doesn't have yet (`api._fetch_references`, the same job as the setup page's button). They are the
picked language's own: its preset's (the Darija Open Dataset only for Darija) plus Wiktionary under the language's
name, from under 1 MB (Egyptian, Moroccan Arabic) to about 100 MB (Spanish). The job checks for disk room or the
hosted quota first; if it can't start, setup is still done and says so. After a restart the job downloads again; it
never reruns setup. `/setup` takes `references: false` so tests never touch the network. Along with it, "add a
language" stopped demanding a script for languages without a preset: it takes it from the name like first setup
(`lang/known.py`), and one Panko doesn't know gets any script, written as `script = ""` so the main language's script
doesn't carry over.

## Walkthrough videos: short, one per part, files outside the repo (2026-12-05)
One long demo would be watched once and never found again. Instead there are 15 short narrated videos, each about
one part of Panko, so the help page and the sign-in page can show the one a learner needs. They're cut from screen
recordings: dead time (pages loading, a crashed page) is cut, private text is blurred while it's on screen (the
browser's tab groups, found frame by frame so the blur never lands on a window over them; a teacher's name, home
paths, file pickers and autofill), and each gets a title card, a few short notes burned in, and captions from a local
transcript. The learner's own decks, card counts, spend, tabs and Dock stay visible. The sound gets one steady level
per video, with Anki's own audio turned down where it plays over the narration. The text (titles, what each shows) is in `help.VIDEOS`, so it
is translated, tested and versioned with the code; the files (about 100 MB together) are not, since the repo is
public and installs come from PyPI. They're served from the front door's own `videos/` folder (it tells each hosted
Panko where, through `PANKO_VIDEOS_URL`), or from `help.VIDEOS_URL` once published somewhere public. With neither,
the pages show the old single demo or nothing.

## Open sign-up, behind a switch (2026-12-05)
Invites kept the hosted Panko small while it was new, but every new learner had to ask first. Now the front door can
let anyone make an account: `PANKO_SIGNUP=N` (deploy/.env) opens `/host/signup`, the same name-and-password form as
an invite, up to N accounts in all, and 3 new accounts an hour from one address. Unset or 0 is invite-only, as
before, so it can close again in a minute. It costs the server only disk and CPU: each account's model spend is its
own key or its own Claude plan, unless the server shares a model key (below). New accounts are never admins; invites
still make those.

A server can also share model keys while it's being tried out: `PANKO_DEFAULT_ANTHROPIC_API_KEY` and
`PANKO_DEFAULT_OPENAI_API_KEY` in deploy/.env reach every Panko like the photo keys, a user's own key still wins, and
every run still stops at its estimate over `budget_usd`. Everyone's reading and drawings then spend the server
owner's credits, so with open sign-up it's for a short while; take the lines out and redeploy to stop.

