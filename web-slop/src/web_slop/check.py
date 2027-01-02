"""Check a page: open it, ask about every slice and about the whole, decide what matters and number it."""

from __future__ import annotations

from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import replace
from datetime import datetime
from pathlib import Path
from threading import Event

from slop_ai import AIError, Client

from web_slop import judge
from web_slop.capture import Capture, PageView, capture
from web_slop.judge import Candidate
from web_slop.model import Level, Place, Report, Screen, Spot, Tile, View

WORKERS = 8
WAITS = (3, 15)  # seconds before each new try
CLEAR_FROM = 6
WEAK_FROM = 4
MEASURED = {  # rule: what, why, strength
    "dead-control": ("눌러도 반응이 없는 링크나 버튼", "누를 수 있어 보이지만 아무 동작도 연결되지 않았습니다.", 5),
    "missing-content": ("화면에 나타나지 않는 내용", "자리는 차지하지만 내용이 보이지 않습니다.", 4),
    "phone-overflow": ("휴대폰 너비를 넘친 요소", "화면보다 넓어서 페이지가 옆으로 밀립니다.", 5),
}
WHOLE = -1  # stands for the request about the whole page among the slice numbers


def check(
    address: str,
    folder: Path,
    progress: Callable[[int, int], None],
    client: Client,
    profile: Path | None = None,
    whole: bool = False,
) -> Report:
    """Write the pictures into the folder and return the report. Raises PageError or AIError."""
    page = capture(address, profile, whole)
    found, failure = _ask(client, page, progress)
    if failure and not found:
        raise failure
    candidates = [c for found_there in found.values() for c in found_there] + _measured(page)
    (folder / "tiles").mkdir(parents=True, exist_ok=True)
    for old in (folder / "tiles").glob("*.webp"):
        old.unlink()
    checked = {Screen.WIDE: set(found), Screen.PHONE: set(range(99)) if WHOLE in found else set()}
    return Report(
        address=page.address,
        title=page.title,
        created=datetime.now().astimezone().strftime("%Y-%m-%d %H:%M"),
        views=tuple(_save(view, folder, checked[view.screen]) for view in (page.wide, page.phone)),
        spots=settle(candidates),
        page_checked=WHOLE in found,
    )


def _ask(
    client: Client, page: Capture, progress: Callable[[int, int], None]
) -> tuple[dict[int, list[Candidate]], AIError | None]:
    found: dict[int, list[Candidate]] = {}
    failure: AIError | None = None
    stopped = Event()
    with ThreadPoolExecutor(WORKERS) as pool:
        jobs = {pool.submit(_try, stopped, client, page, i): i for i in (WHOLE, *range(len(page.wide.pieces)))}
        try:
            for done, job in enumerate(as_completed(jobs), 1):
                try:
                    found[jobs[job]] = job.result()
                except AIError as error:
                    failure = error
                progress(done, len(jobs))
        except KeyboardInterrupt:
            stopped.set()
            pool.shutdown(wait=False, cancel_futures=True)
            raise
    return found, failure


def _try(stopped: Event, client: Client, page: Capture, index: int) -> list[Candidate]:
    def look() -> list[Candidate]:
        return judge.look_at_page(client, page) if index == WHOLE else judge.look_at_slice(client, page, index)

    for wait in WAITS:
        try:
            return look()
        except AIError:
            if stopped.wait(wait):
                raise
    return look()


def _measured(page: Capture) -> list[Candidate]:
    """One candidate for each kind of fault and view. The phone view leaves out what the computer view already shows."""
    found, shown = [], set()
    for view in (page.wide, page.phone):
        known = {element.id: element for element in view.elements}
        for rule, (what, why, strength) in MEASURED.items():
            elements = [known[i] for i in view.faults.get(rule, ()) if i in known]
            elements = [e for e in elements if (rule, e.selector) not in shown]
            shown |= {(rule, element.selector) for element in elements}
            if elements:
                found.append(Candidate(view.screen, (rule,), what, why, strength, tuple(elements)))
    return found


def _save(view: PageView, folder: Path, checked: set[int]) -> View:
    tiles = []
    for index, piece in enumerate(view.pieces):
        image = f"tiles/{view.screen}-{index + 1:02d}.webp"
        (folder / image).write_bytes(piece.webp)
        tiles.append(Tile(image, piece.top, piece.height, index in checked))
    return View(view.screen, view.width, view.height, view.left_out, tuple(tiles))


def settle(candidates: list[Candidate]) -> tuple[Spot, ...]:
    """Join what two slices both saw, then number from the whole page to the computer view to the phone view."""
    joined: list[Candidate] = []
    for new in sorted(candidates, key=lambda c: -c.strength):
        ids = {e.id for e in new.elements}
        for at, old in enumerate(joined):
            if ids & {e.id for e in old.elements} and old.rules[0] == new.rules[0]:
                extra = tuple(e for e in new.elements if e not in old.elements)
                joined[at] = replace(old, elements=old.elements + extra)
                break
        else:
            joined.append(new)
    spots = []
    for candidate in joined:
        boxes = [Place(e.box, e.selector) for e in candidate.elements]
        boxes += [Place(candidate.area)] if candidate.area else []
        places = tuple(sorted(boxes, key=lambda p: (p.box.top, p.box.left)))
        spots.append(
            Spot(
                0, candidate.screen, _level(candidate.strength), candidate.rules, candidate.what, candidate.why, places
            )
        )
    spots.sort(
        key=lambda s: (
            s.screen is Screen.PHONE,
            *((s.places[0].box.top, s.places[0].box.left) if s.places else (-1, -1)),
        )
    )
    return tuple(replace(spot, number=number) for number, spot in enumerate(spots, 1))


def _level(strength: int) -> Level:
    if strength >= CLEAR_FROM:
        return Level.CLEAR
    return Level.WEAK if strength >= WEAK_FROM else Level.MINOR
