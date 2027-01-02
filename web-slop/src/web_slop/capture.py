"""Open a page without a window and bring back pictures, numbered elements and measured facts."""

from __future__ import annotations

import base64
import contextlib
import ipaddress
import itertools
import json
import math
import re
import signal
import threading
from collections.abc import Iterator
from dataclasses import dataclass, field, replace
from importlib import resources
from pathlib import Path
from urllib.parse import urlsplit

from playwright.sync_api import BrowserContext, Page, Playwright, Response, sync_playwright
from playwright.sync_api import Error as PlaywrightError
from playwright.sync_api import TimeoutError as PlaywrightTimeout

from web_slop.model import Box, Screen

WIDE_SIZE = (1440, 900)
PHONE_SIZE = (390, 844)
LIMIT = {Screen.WIDE: 12_000, Screen.PHONE: 9_000}
WHOLE_LIMIT = 60_000  # a page that grows while it scrolls has no end
LOAD_SECONDS = 45
QUIET_SECONDS = 4
SLICE_AIM, SLICE_LEAST, SLICE_MOST, SLICE_REST, SLICE_JOINED = 1000, 700, 1300, 400, 1500
OVERVIEW_WIDTH, OVERVIEW_COLUMN, SHEET_COLUMN, SHEET_COLUMNS = 480, 1600, 1700, 6
FACTS_CHARS = 2500
HOVER_GROUPS = 6


class PageError(Exception):
    """A message for the person running the check."""


@dataclass(frozen=True)
class Element:
    """A visible thing on the page that a judge can point at by number."""

    id: int  # unique across both views
    box: Box
    selector: str
    line: str  # one line for the judge: kind, look and own text
    same: str = ""  # equal on both views when it is the same element with the same content


@dataclass(frozen=True)
class Piece:
    """One horizontal slice of a view."""

    top: int
    height: int
    png: bytes  # one pixel per CSS pixel, for the judge
    webp: bytes  # two pixels per CSS pixel, for the viewer


@dataclass(frozen=True)
class PageView:
    screen: Screen
    width: int
    height: int
    left_out: int
    pieces: tuple[Piece, ...]
    elements: tuple[Element, ...]
    faults: dict[str, tuple[int, ...]] = field(default_factory=dict)  # element numbers by rule
    facts: dict[str, object] = field(default_factory=dict)  # fonts, colours, surfaces and motion of the whole view
    hidden: dict[str, tuple[int, ...]] = field(default_factory=dict)  # missing text by the way it is hidden


@dataclass(frozen=True)
class Capture:
    address: str  # after redirects
    title: str
    wide: PageView
    phone: PageView
    overview: bytes  # PNG of the whole wide view in one small picture
    phone_sheet: bytes  # PNG of the whole phone view, slices side by side


def capture(address: str, profile: Path | None = None, whole: bool = False) -> Capture:
    """Raises PageError. The profile is a Chrome user data folder that already holds the login."""
    url = resolve(address)
    urls = [url]
    if url.startswith("https://") and "://" not in address:
        urls.append("http://" + url.removeprefix("https://"))
    with _interrupt_kept(), sync_playwright() as playwright:
        try:
            return _capture(playwright, urls, profile, whole)
        except PlaywrightError as error:
            raise PageError(_explain(error)) from error


@contextlib.contextmanager
def _interrupt_kept() -> Iterator[None]:
    """Ctrl-C also ends Playwright's driver, whose own error would otherwise hide the interrupt."""
    if threading.current_thread() is not threading.main_thread():
        yield
        return
    pressed = []
    before = signal.getsignal(signal.SIGINT)

    def note(number, frame):
        pressed.append(number)
        if callable(before):
            before(number, frame)

    signal.signal(signal.SIGINT, note)
    try:
        yield
    except Exception:
        if pressed:
            raise KeyboardInterrupt from None
        raise
    finally:
        signal.signal(signal.SIGINT, before)


def resolve(address: str) -> str:
    """The full URL for what the user typed, found without touching the network. Raises PageError."""
    address = address.strip()
    if not address:
        raise PageError("주소를 입력하세요.")
    path = Path(address).expanduser()
    with contextlib.suppress(OSError):
        if path.is_file():
            return path.resolve().as_uri()
    scheme = re.match(r"([a-z][a-z0-9+.-]*):(?!\d)", address, re.IGNORECASE)
    if scheme:
        if scheme[1].lower() not in {"http", "https", "file"}:
            raise PageError("http, https, file 주소만 검사할 수 있습니다.")
        return address
    if address.startswith(("/", ".", "~")) or path.suffix.lower() in {".html", ".htm"} and "/" not in address:
        raise PageError(f"파일이 없습니다. 경로를 확인하세요: {address}")
    host = urlsplit(f"//{address}").hostname or ""
    if host == "localhost" or host.endswith(".localhost"):
        return f"http://{address}"
    with contextlib.suppress(ValueError):
        ipaddress.ip_address(host)
        return f"http://{address}"
    return f"https://{address}"


def _explain(error: PlaywrightError) -> str:
    message = error.message
    if "distribution 'chrome' is not found" in message or "Executable doesn't exist" in message:
        return "Google Chrome이 필요합니다. Chrome을 설치한 뒤 다시 실행하세요."
    if any(sign in message for sign in ("ProcessSingleton", "already in use", "existing browser session")):
        return "로그인한 Chrome을 쓰는 다른 검사가 있습니다. 끝난 뒤 다시 실행하세요."
    reasons = {
        "ERR_CONNECTION_REFUSED": "연결이 거부되었습니다. 서버가 켜져 있는지 확인하세요.",
        "ERR_NAME_NOT_RESOLVED": "주소를 찾을 수 없습니다. 철자를 확인하세요.",
        "ERR_FILE_NOT_FOUND": "파일이 없습니다. 경로를 확인하세요.",
        "ERR_SSL": "보안 연결을 할 수 없습니다. 개발 서버라면 주소를 http://로 시작하세요.",
        "ERR_CERT": "보안 인증서에 문제가 있어 열 수 없습니다.",
        "ERR_INTERNET_DISCONNECTED": "인터넷 연결을 확인하세요.",
        "Download is starting": "웹 페이지가 아니라 내려받는 파일입니다.",
        "Timeout": "페이지가 제시간에 열리지 않았습니다.",
    }
    for code, reason in reasons.items():
        if code in message:
            return reason
    first = message.strip().splitlines()[0]
    return f"원인은 다음과 같습니다: {first[:200]}"


@contextlib.contextmanager
def _closing(closable) -> Iterator:
    try:
        yield closable
    finally:
        with contextlib.suppress(Exception):
            closable.close()


def _capture(playwright: Playwright, urls: list[str], profile: Path | None, whole: bool) -> Capture:
    script = resources.files("web_slop").joinpath("measure.js").read_text(encoding="utf-8")
    chrome = {"channel": "chrome", "headless": True}
    wide_options = {"viewport": {"width": WIDE_SIZE[0], "height": WIDE_SIZE[1]}}

    def context(browser, options) -> BrowserContext:
        if profile is None:
            made = browser.new_context(**options)
        else:
            # Without the flag Chrome drops the logins that a site keeps only until the browser closes.
            made = playwright.chromium.launch_persistent_context(
                profile, args=["--restore-last-session"], **chrome, **options
            )
        made.add_init_script(script)
        return made

    with _closing(playwright.chromium.launch(**chrome)) as browser:
        with _closing(context(browser, wide_options)) as wide_context:
            page = wide_context.new_page()
            agent = page.evaluate("navigator.userAgent")
            url = _open(page, urls)
            wide, title, final = _view(page, Screen.WIDE, whole, start=1)
            on_hover = _shown_on_hover(page, wide)

        phone_options = {
            "viewport": {"width": PHONE_SIZE[0], "height": PHONE_SIZE[1]},
            "user_agent": _phone_agent(agent),
            "device_scale_factor": 1,
            "is_mobile": True,
            "has_touch": True,
        }
        with _closing(context(browser, phone_options)) as phone_context:
            page = phone_context.new_page()
            _open(page, [url])
            last = max((element.id for element in wide.elements), default=0)
            phone, _, _ = _view(page, Screen.PHONE, whole, start=last + 1)

        with _closing(browser.new_context()) as board:
            page = board.new_page()
            scale = OVERVIEW_WIDTH / wide.width
            overview = _sheet(page, wide, scale, OVERVIEW_COLUMN, math.inf)
            phone_sheet = _sheet(page, phone, 1, SHEET_COLUMN, SHEET_COLUMNS)

    return Capture(final, title, _without(on_hover, wide), _without(on_hover, phone), overview, phone_sheet)


def _phone_agent(desktop: str) -> str:
    agent = re.sub(r"\([^)]*\)", "(Linux; Android 10; K)", desktop, count=1)
    return re.sub(r"(?:Headless)?Chrome/(\S+) Safari", r"Chrome/\1 Mobile Safari", agent)


def _open(page: Page, urls: list[str]) -> str:
    for url in urls:
        try:
            response = page.goto(url, wait_until="commit", timeout=LOAD_SECONDS * 1000)
        except PlaywrightError as error:
            plain = any(sign in error.message for sign in ("ERR_CONNECTION_REFUSED", "ERR_SSL_PROTOCOL_ERROR"))
            if url != urls[-1] and plain:
                # Chrome still has to show its own error page, which would break off the next address.
                with contextlib.suppress(PlaywrightTimeout):
                    page.wait_for_url("chrome-error://**", wait_until="commit", timeout=5000)
                continue
            raise
        _wait_loaded(page)
        _refuse(page, response)
        return url
    raise AssertionError("no address to open")


def _wait_loaded(page: Page) -> None:
    try:
        page.wait_for_load_state("load", timeout=LOAD_SECONDS * 1000)
    except PlaywrightTimeout:
        if not page.evaluate("Boolean(document.body && document.body.children.length)"):
            raise
    with contextlib.suppress(PlaywrightTimeout):
        page.wait_for_load_state("networkidle", timeout=QUIET_SECONDS * 1000)
    page.evaluate("Promise.race([document.fonts.ready.then(() => 0), new Promise((done) => setTimeout(done, 3000))])")


def _refuse(page: Page, response: Response | None) -> None:
    seen = page.evaluate(
        """() => ({
            title: document.title,
            text: (document.body?.innerText ?? "").trim().length,
            drawn: document.querySelectorAll("img, svg, canvas, video, iframe, input, button").length,
            challenge: Boolean(document.querySelector("#challenge-form, #challenge-running, .cf-challenge")),
            captcha: Boolean(document.querySelector(
                'iframe[src*="captcha"], iframe[src*="challenges.cloudflare.com"], .g-recaptcha, .h-captcha')),
            form: [...document.querySelectorAll("input")].some(
                (input) => /^(text|email|tel|password)$/.test(input.type) && input.checkVisibility()),
        })"""
    )
    title = seen["title"].lower()
    if (
        title.startswith(("just a moment", "attention required"))
        or seen["challenge"]
        or (seen["captcha"] and seen["text"] < 300 and not seen["form"])
    ):
        raise PageError("사람인지 확인하는 화면이 나와 검사할 수 없습니다.")
    if response is not None and response.status >= 400:
        raise PageError(f"서버가 오류를 보냈습니다(HTTP {response.status}). 주소를 확인하세요.")
    if not seen["text"] and not seen["drawn"]:
        # A page can draw with nothing but boxes, so ask whether anything has a ground of its own.
        painted = page.evaluate(
            """() => [...document.querySelectorAll("body *")].some((el) => {
                const box = el.getBoundingClientRect();
                const style = getComputedStyle(el);
                return box.width > 4 && box.height > 4 && (style.backgroundImage !== "none"
                    || style.backgroundColor !== "rgba(0, 0, 0, 0)");
            })"""
        )
        if not painted:
            raise PageError("빈 페이지라 검사할 내용이 없습니다.")


def _view(page: Page, screen: Screen, whole: bool, start: int) -> tuple[PageView, str, str]:
    size = page.viewport_size
    limit = WHOLE_LIMIT if whole else LIMIT[screen]
    page.evaluate("__webslop.settle(); __webslop.watch()")
    _scroll_through(page, size["height"], limit)
    for _ in range(3):
        extra = page.evaluate(
            "(() => { const s = __webslop.shell(); return s ? s.scrollHeight - s.clientHeight : 0 })()"
        )
        height = min(limit, page.viewport_size["height"] + extra)
        if height <= page.viewport_size["height"]:
            break
        page.set_viewport_size({"width": size["width"], "height": height})
        page.wait_for_timeout(300)
    page.evaluate(
        """async () => {
            const loading = [...document.images].filter((i) => !i.complete).map((i) => new Promise((done) => {
                i.addEventListener("load", done);
                i.addEventListener("error", done);
            }));
            await Promise.race([Promise.all(loading), new Promise((done) => setTimeout(done, 2000))]);
        }"""
    )
    page.wait_for_timeout(500)
    page.evaluate("__webslop.settle(); __webslop.restore()")
    found = page.evaluate(
        "(args) => __webslop.measure(args)", {"start": start, "limit": limit, "phone": screen is Screen.PHONE}
    )
    if found["left_out"]:
        # Chrome draws the whole document for every picture, which takes minutes on a very long page.
        page.evaluate("(height) => __webslop.cut(height)", found["height"])
    pieces = _pieces(page, screen, found)
    title, address = page.title(), page.url
    facts = found["facts"]
    if screen is Screen.WIDE:
        facts["motion"]["hover"] = _hover(page)
    view = PageView(
        screen=screen,
        width=found["width"],
        height=found["height"],
        left_out=found["left_out"],
        pieces=pieces,
        elements=tuple(Element(**{**e, "box": Box(**e["box"])}) for e in found["elements"]),
        faults={rule: tuple(ids) for rule, ids in found["faults"].items()},
        facts=_shorten(facts),
        hidden={way: tuple(ids) for way, ids in found["hidden"].items()},
    )
    return view, title, address


def _scroll_through(page: Page, viewport: int, limit: int) -> None:
    """Scroll the document, or the inner container of an app shell, so that lazy and revealed content appears."""
    step = int(viewport * 0.75)
    for top in range(0, limit, step):
        more = page.evaluate(
            """async ([top, step]) => {
                const scroller = __webslop.shell() ?? document.scrollingElement ?? document.documentElement;
                scroller.scrollTo({top, behavior: "instant"});
                await __webslop.painted(80);
                __webslop.settle();
                __webslop.sample();
                return top + step < scroller.scrollHeight;
            }""",
            [top, step],
        )
        if not more:
            break
    page.evaluate("__webslop.revisit()")
    page.evaluate(
        """() => {
            (__webslop.shell() ?? document.scrollingElement)?.scrollTo({top: 0, behavior: "instant"});
            scrollTo({top: 0, left: 0, behavior: "instant"});
        }"""
    )
    page.wait_for_timeout(300)


def _cuts(height: int, solid: list[list[float]], edges: list[float]) -> list[tuple[int, int]]:
    """Slices as (top, height), cut where the fewest elements are crossed and best between two sections."""
    crossed = [0] * (height + 1)
    for top, bottom in solid:
        for y in range(max(0, int(top) + 1), min(height, math.ceil(bottom))):
            crossed[y] += 1
    between = {round(edge) for edge in edges}

    def cost(y: int, aim: int) -> float:
        return crossed[y] * 10 - (5 if y in between else 0) + abs(y - aim) / 100

    slices, top = [], 0
    while height - top > SLICE_MOST:
        y = min(range(top + SLICE_LEAST, top + SLICE_MOST + 1), key=lambda y: cost(y, top + SLICE_AIM))
        slices.append((top, y - top))
        top = y
    rest = height - top
    if slices and rest < SLICE_REST and slices[-1][1] + rest < SLICE_JOINED:
        top, last = slices.pop()
        rest += last
    slices.append((top, rest))
    return slices


def _pieces(page: Page, screen: Screen, found: dict) -> tuple[Piece, ...]:
    session = page.context.new_cdp_session(page)
    # Playwright sets the screen size for its own connection only. Without one here, Chrome drops the phone layout
    # for the picture and uses its own window, which is 500 px wide at least once the viewport was resized.
    size = page.viewport_size
    metrics = {
        **size,
        "screenWidth": size["width"],
        "screenHeight": size["height"],
        "deviceScaleFactor": 1,
        "mobile": screen is Screen.PHONE,
    }
    session.send("Emulation.setDeviceMetricsOverride", metrics)

    def shot(top: int, height: int, scale: int, **kind) -> bytes:
        clip = {"x": 0, "y": top, "width": found["width"], "height": height, "scale": scale}
        reply = session.send("Page.captureScreenshot", {"clip": clip, "captureBeyondViewport": True, **kind})
        return base64.b64decode(reply["data"])

    return tuple(
        Piece(top, height, shot(top, height, 1, format="png"), shot(top, height, 2, format="webp", quality=82))
        for top, height in _cuts(found["height"], found["solid"], found["edges"])
    )


def _sheet(page: Page, view: PageView, scale: float, column: int, most: float) -> bytes:
    """The whole view as columns side by side, composed by the browser."""
    width = round(view.width * scale)
    height = view.height * scale
    columns = int(min(most, math.ceil(height / column)))
    each = math.ceil(height / columns)
    images = "".join(
        f'<img src="data:image/png;base64,{base64.b64encode(piece.png).decode()}" '
        f'style="display:block;width:{width}px;height:{piece.height * scale}px">'
        for piece in view.pieces
    )
    shown = min(each, math.ceil(height))
    gap = 8
    page.set_viewport_size({"width": columns * width + (columns - 1) * gap, "height": shown})
    page.set_content(
        f"<body style='margin:0;background:#fff;display:flex;gap:{gap}px'>"
        + "".join(
            f"<div style='width:{width}px;height:{shown}px;overflow:hidden;box-shadow:0 0 0 1px #999'>"
            f"<div data-column='{n}' style='margin-top:-{n * each}px'></div></div>"
            for n in range(columns)
        )
        + f"<template>{images}</template>"
    )
    page.evaluate(
        """async () => {
            const images = document.querySelector("template").content;
            for (const holder of document.querySelectorAll("[data-column]")) holder.append(images.cloneNode(true));
            await Promise.all([...document.images].map((image) => image.decode()));
        }"""
    )
    return page.screenshot()


def _hover(page: Page) -> list[dict]:
    moved = []
    for n in range(HOVER_GROUPS):
        page.mouse.move(0, 0)
        aimed = page.evaluate("(n) => __webslop.aim(n)", n)
        if aimed is None:
            break
        page.mouse.move(aimed["x"], aimed["y"])
        page.wait_for_timeout(250)
        change = page.evaluate("(n) => __webslop.hovered(n)", n)
        if change:
            moved.append({"id": aimed["id"], "change": change})
    page.mouse.move(0, 0)
    return moved


def _shown_on_hover(page: Page, view: PageView) -> set[str]:
    """The ways of hiding text that are no fault: the mouse undoes them, or nothing hidden that way was tried."""
    tried, shown = set(), set()
    for n in itertools.count():
        page.mouse.move(0, 0)
        at = page.evaluate("(n) => __webslop.reach(n)", n)
        if at is None:
            return shown | (view.hidden.keys() - tried)
        tried.add(at["way"])
        page.mouse.move(at["x"], at["y"])
        if page.evaluate("(n) => __webslop.reached(n)", n):
            shown.add(at["way"])


def _without(on_hover: set[str], view: PageView) -> PageView:
    """A phone has no mouse, so the computer view decides for both."""
    fine = {i for way in on_hover for i in view.hidden.get(way, ())}
    missing = tuple(i for i in view.faults["missing-content"] if i not in fine)
    return replace(view, faults={**view.faults, "missing-content": missing})


def _shorten(facts: dict) -> dict:
    """Keep the facts small enough for a prompt. Long pages lose their last sections first."""

    def size() -> int:
        return len(json.dumps(facts, ensure_ascii=False))

    sections = facts["sections"]
    total = len(sections)
    for section in sections:
        if size() <= FACTS_CHARS:
            break
        section["heading"] = section["heading"][:24]
    while sections and size() > FACTS_CHARS:
        sections.pop()
        facts["sections_left_out"] = total - len(sections)
    return facts
