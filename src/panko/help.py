"""Where a learner gets help: the demo video, and where to report a problem. One place for the hub's help page and
the front door's sign-in and install pages.

The demo is a short screen recording of Panko from an empty folder to cards in Anki. `PANKO_DEMO_URL` names it (a
video page or a file's address); otherwise `DEMO`, filled in once a video is published. The front door can also serve
one itself: `demo.mp4` in its data folder (see host/app.py), which then wins and is passed to each hosted Panko.

The walkthrough videos are short narrated clips, one per part of Panko (`VIDEOS`: their titles and what each
shows). The files (`<id>.mp4`, a `<id>.jpg` poster and `<id>.vtt` captions) aren't in this repo: they're served from
`PANKO_VIDEOS_URL` (a folder's address), which the front door sets to its own `videos/` folder when it has one, or
from `VIDEOS_URL` once they're published."""
from __future__ import annotations

import os

from panko import SOURCE

DEMO = ""                                 # the published demo video, once there is one
ISSUES = f"{SOURCE}/issues"
NEW_ISSUE = f"{SOURCE}/issues/new"


VIDEOS_URL = ""                           # the published videos' folder, once they're published
START, TOUR = "Getting started", "A tour of every page"     # the two parts the videos come in
VIDEOS: list[dict] = [                    # in the order to watch them; minutes are rounded up
    {"id": "01-why-panko", "part": START, "title": "Why Panko", "minutes": 3,
     "about": "Anki's shared decks each follow their own template, with different fields, gaps and order, so words "
              "from two decks never sit together. Panko makes every card the same way, from whatever you learn from."},
    {"id": "02-what-you-get", "part": START, "title": "What a Panko card looks like", "minutes": 2,
     "about": "The finished cards in Anki: a picture and the meaning on the front; the word, two voices, grammar, an "
              "example sentence with its transliteration and translation on the back. A real photo when one fits."},
    {"id": "03-sign-in-or-install", "part": START, "title": "Sign in, or run it on your computer", "minutes": 3,
     "about": "Two ways in: an account on a hosted Panko (by invite), or Panko on your own computer, free and with no "
              "account. Installing takes two commands, then the Anki add-on and, if you like, chat mode for Claude."},
    {"id": "04-set-up", "part": START, "title": "Set up the language you're learning", "minutes": 2,
     "about": "Setup asks what you're learning. Arabic offers Darija, Egyptian, Levantine and Fusha; any other "
              "language works too (Korean here), with its script and romanisation. Free dictionaries download for "
              "the checks."},
    {"id": "05-add-a-source", "part": START, "title": "Add something to learn from", "minutes": 2,
     "about": "A source can be a textbook, a PDF, photos of pages, a recording of a lesson or an Anki deck you "
              "already have. Here a free Korean textbook goes in, and each page becomes a unit to read."},
    {"id": "06-connect-a-model", "part": START, "title": "Let a model do the reading", "minutes": 4,
     "about": "Three ways to have the units read: an API key (paid per use), chat mode, where your own Claude does the "
              "reading, or your Claude plan when Panko runs on your computer."},
    {"id": "07-read-and-ingest", "part": START, "title": "Read, bring in, check", "minutes": 3,
     "about": "Open a unit to see the page next to the text Panko read. Read units are brought into the inbox as new "
              "cards, each checked against the free dictionary; activate the ones you want."},
    {"id": "08-overview-and-inbox", "part": TOUR, "title": "The overview and the inbox", "minutes": 3,
     "about": "A Panko in daily use: the overview says what needs doing, and the inbox holds new cards until you "
              "look at them. A card a check isn't sure about is marked doubtful; activate, reject or edit it."},
    {"id": "09-find-any-card", "part": TOUR, "title": "Find any card", "minutes": 3,
     "about": "Search and filter every card by variety, words or phrases, flags (doubtful, no picture, in Anki), tag "
              "and source. Duplicates show which card was kept; rejected words stay out of Anki."},
    {"id": "10-checks", "part": TOUR, "title": "Checks: two words, one meaning", "minutes": 2,
     "about": "When two cards share a meaning, the card that asks for the word can't be answered. Keep both, give one "
              "a sharper meaning, make one recognition only, or mark them as the same word."},
    {"id": "11-pictures", "part": TOUR, "title": "Pictures", "minutes": 3,
     "about": "Cards without a picture get one: real photos first, from open collections, and a drawing made only "
              "when no photo fits. Each choice says why; you can pick a photo yourself or mark a card as no picture."},
    {"id": "12-library", "part": TOUR, "title": "The library", "minutes": 2,
     "about": "Ready-made decks from other learners, like Anki's shared decks, but checked and made the Panko way. "
              "Browse the ones for your language, or share your own."},
    {"id": "13-sync-to-anki", "part": TOUR, "title": "Into Anki", "minutes": 2,
     "about": "Get your cards into Anki: make a package file to import, or install the Panko add-on and press "
              "Tools → Panko: sync now. Example sentences for words without one are on the examples page."},
    {"id": "14-design-and-voices", "part": TOUR, "title": "Card design and voices", "minutes": 2,
     "about": "Choose what the back of a card shows, the fonts and sizes, where pictures come from and the drawing "
              "style. Then pick the voices that read each language."},
    {"id": "15-usage-jobs-help", "part": TOUR, "title": "Usage, jobs, setup and help", "minutes": 2,
     "about": "What you've spent and on what, the steps running in the background, the keys worth adding in setup, "
              "and the help page with the tour, how-tos and where to report a problem."},
]


def videos_url() -> str:
    u = os.environ.get("PANKO_VIDEOS_URL", "").strip() or VIDEOS_URL
    return u if not u or u.endswith("/") else u + "/"


def videos(base: str = "") -> list[dict]:
    """The walkthrough videos with their files' addresses (in `base`, else `videos_url()`), or [] when they aren't
    anywhere to watch."""
    base = base or videos_url()
    if not base:
        return []
    return [{**v, "src": f"{base}{v['id']}.mp4", "poster": f"{base}{v['id']}.jpg", "captions": f"{base}{v['id']}.vtt"}
            for v in VIDEOS]


def demo_url() -> str:
    return os.environ.get("PANKO_DEMO_URL", "").strip() or DEMO


def links() -> dict:
    """What the hub's help page links to."""
    from panko import version
    return {"demo": demo_url(), "videos": videos(), "issues": ISSUES, "new_issue": NEW_ISSUE, "source": SOURCE, "version": version()}
