"""Where a learner gets help: the demo video, and where to report a problem. One place for the hub's help page and
the front door's sign-in and install pages.

The demo is a short screen recording of Panko from an empty folder to cards in Anki. `PANKO_DEMO_URL` names it (a
video page or a file's address); otherwise `DEMO`, filled in once a video is published. The front door can also serve
one itself: `demo.mp4` in its data folder (see host/app.py), which then wins and is passed to each hosted Panko."""
from __future__ import annotations

import os

from panko import SOURCE

DEMO = ""                                 # the published demo video, once there is one
ISSUES = f"{SOURCE}/issues"
NEW_ISSUE = f"{SOURCE}/issues/new"


def demo_url() -> str:
    return os.environ.get("PANKO_DEMO_URL", "").strip() or DEMO


def links() -> dict:
    """What the hub's help page links to."""
    from panko import version
    return {"demo": demo_url(), "issues": ISSUES, "new_issue": NEW_ISSUE, "source": SOURCE, "version": version()}
