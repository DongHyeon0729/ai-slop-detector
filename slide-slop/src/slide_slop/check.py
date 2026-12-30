"""Check a whole deck: render it, ask about every slide, decide how much each spot matters."""

from __future__ import annotations

import unicodedata
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime
from pathlib import Path
from threading import Event

from slop_ai import AIError, Client

from slide_slop import deck, judge
from slide_slop.model import Level, Report, Slide, Spot

WORKERS = 8
WAITS = (3, 15)  # seconds before each new try
CLEAR_FROM = 6
WEAK_FROM = 4


def check(path: Path, folder: Path, progress: Callable[[int, int], None], client: Client) -> Report:
    """Write the slide pictures into the folder and return the report. Raises DeckError or AIError."""
    pictures, replaced_fonts = deck.slides(path)
    overview, total = deck.overview(pictures), len(pictures)
    found: dict[int, list[judge.Candidate]] = {}
    failure: AIError | None = None
    stopped = Event()
    with ThreadPoolExecutor(WORKERS) as pool:
        jobs = {
            pool.submit(_look, stopped, client, picture, overview, number, total, bool(replaced_fonts)): number
            for number, picture in enumerate(pictures, 1)
        }
        try:
            for done, job in enumerate(as_completed(jobs), 1):
                try:
                    found[jobs[job]] = job.result()
                except AIError as error:
                    failure = error
                progress(done, total)
        except KeyboardInterrupt:
            stopped.set()
            pool.shutdown(wait=False, cancel_futures=True)
            raise
    if failure and not found:
        raise failure
    (folder / "slides").mkdir(parents=True, exist_ok=True)
    for old in (folder / "slides").glob("*.png"):
        old.unlink()
    slides = []
    for number, picture in enumerate(pictures, 1):
        image = f"slides/{number:03d}.png"
        (folder / image).write_bytes(picture.png)
        slides.append(Slide(number, image, checked=number in found))
    created = datetime.now().astimezone().strftime("%Y-%m-%d %H:%M")
    name = unicodedata.normalize("NFC", path.name)
    return Report(name, created, tuple(slides), settle(found), tuple(replaced_fonts))


def _look(stopped: Event, *question: object) -> list[judge.Candidate]:
    for wait in WAITS:
        try:
            return judge.look(*question)[0]
        except AIError:
            if stopped.wait(wait):
                raise
    return judge.look(*question)[0]


def settle(found: dict[int, list[judge.Candidate]]) -> tuple[Spot, ...]:
    """Name a level for every spot and put the worst of each slide first."""
    ranked = [(number, c) for number in sorted(found) for c in sorted(found[number], key=lambda c: -c.strength)]
    return tuple(Spot(number, _level(c.strength), c.rules, c.what, c.why, c.boxes) for number, c in ranked)


def _level(strength: int) -> Level:
    if strength >= CLEAR_FROM:
        return Level.CLEAR
    return Level.WEAK if strength >= WEAK_FROM else Level.MINOR
