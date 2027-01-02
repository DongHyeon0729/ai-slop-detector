import base64
import functools
import json
import re
import socket
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import pytest
from playwright.sync_api import sync_playwright

from web_slop import capture as capture_module
from web_slop.capture import PageError, capture, resolve

PAGES = Path(__file__).parent / "pages"


@functools.cache
def captured(name: str):
    return capture(str(PAGES / name))


def line_with(view, *words: str):
    found = [e for e in view.elements if all(word in e.line for word in words)]
    assert found, f"no line with {words} in:\n" + "\n".join(e.line for e in view.elements)
    return found[0]


def faults(view, rule: str) -> list[str]:
    """The lines of every element named by a fault of this rule."""
    lines = {e.id: e.line for e in view.elements}
    return [lines[i] for i in view.faults[rule]]


@pytest.mark.parametrize(
    ("typed", "url"),
    [
        ("example.com/a", "https://example.com/a"),
        ("localhost:3000", "http://localhost:3000"),
        ("127.0.0.1:8000/x", "http://127.0.0.1:8000/x"),
        ("[::1]:80", "http://[::1]:80"),
        ("http://example.com", "http://example.com"),
    ],
)
def test_resolve_completes_what_was_typed(typed, url):
    assert resolve(typed) == url


def test_resolve_turns_a_file_into_a_file_url():
    assert resolve(str(PAGES / "landing.html")) == (PAGES / "landing.html").resolve().as_uri()


@pytest.mark.parametrize("typed", ["", "ftp://example.com", "javascript:alert(1)", "/no/such/page.html", "gone.html"])
def test_resolve_refuses_what_it_cannot_open(typed):
    with pytest.raises(PageError):
        resolve(typed)


def test_card_has_its_box_and_look_and_group():
    wide = captured("landing.html").wide
    card = line_with(wide, "card in group", "radius 16", "border 1px #e5e7eb")
    assert (card.box.left, card.box.right - card.box.left, card.box.bottom - card.box.top) == (40, 300, 200)
    line_with(wide, "group of 3 cards in a row")
    line_with(wide, "icon tile", "#eef2ff")


def test_what_a_designer_notices_is_on_the_lines():
    wide = captured("landing.html").wide
    line_with(wide, "#6366f1", "uppercase", "spacing 2px", "FEATURES")
    line_with(wide, "accent span in h1", "#6366f1", '"faster"')
    line_with(wide, "glow 200x80", "#a855f7")
    line_with(wide, "endless animation pulse")
    assert not [e for e in wide.elements if e.line.endswith('"Ship"')], "plain words of a headline are not elements"
    assert [m["change"] for m in wide.facts["motion"]["hover"]] == ["moves"]
    assert len(json.dumps(wide.facts)) < 2500


def test_selectors_match_exactly_one_element():
    result = captured("landing.html")
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(channel="chrome", headless=True)
        page = browser.new_page(viewport={"width": 1440, "height": 900})
        page.goto(result.address)
        matches = [page.locator(f"css={e.selector}").count() for e in result.wide.elements]
        browser.close()
    assert matches == [1] * len(matches)
    assert any(e.selector == "#first" for e in result.wide.elements)


def test_only_what_a_field_shows_is_on_the_lines():
    result = captured("fields.html")
    for view in (result.wide, result.phone):
        for shown in (
            "kim@example.com",
            "Typed note",
            "Chosen option",
            "Empty field",
            "Salary of Kim",
            "Workspace Mine",
            "Recovery code •••••••••••••••",
            "Where is it",
            "Read more",
            "Coming later",
            "Half done",
            "TOTAL DUE TODAY",
            "ILETIŞIM",
            "ΟΔΟΣ 5",
        ):
            line_with(view, f'"{shown}"')
        sent = "\n".join(e.line for e in view.elements) + json.dumps(view.facts)
        assert not re.search(r'secret|"42"|"#5ec2e7"', sent), sent


def test_a_block_that_chrome_skips_off_the_screen_keeps_its_text(tmp_path):
    (tmp_path / "skipped.html").write_text(
        "<!doctype html><meta name='viewport' content='width=device-width'>"
        "<style>body { margin: 0 } section { content-visibility: auto; contain-intrinsic-size: 100px }"
        " .badge, .blob { position: absolute; top: 0; right: 0 } .blob { right: -90px; width: 200px; height: 90px }</style>"
        "<h1>Top</h1><div style='height: 5000px'></div><section><p>Far <b>below</b></p><p>Farther down</p>"
        "<div class='blob' style='background: gold'></div><div class='badge'>Badge</div></section>"
        "<div style='height: 5000px'></div>"
    )
    result = capture(str(tmp_path / "skipped.html"))
    for view in (result.wide, result.phone):
        line_with(view, '"Far below"')
        line_with(view, '"Farther down"')
        assert line_with(view, '"Badge"').box.top > 5000
        assert not view.faults["phone-overflow"]


def test_ids_are_unique_across_views_and_boxes_stay_inside():
    result = captured("landing.html")
    ids = [e.id for view in (result.wide, result.phone) for e in view.elements]
    assert len(ids) == len(set(ids))
    assert min(e.id for e in result.phone.elements) > max(e.id for e in result.wide.elements)
    for view in (result.wide, result.phone):
        assert all(e.box.right <= view.width and e.box.bottom <= view.height for e in view.elements)
    assert (result.wide.width, result.phone.width) == (1440, 390)


def test_slices_cover_the_view_without_gaps():
    result = captured("reveal.html")
    for view in (result.wide, result.phone):
        assert view.pieces[0].top == 0
        assert all(a.top + a.height == b.top for a, b in zip(view.pieces, view.pieces[1:], strict=False))
        assert view.pieces[-1].top + view.pieces[-1].height == view.height
        assert all(p.height < 1500 for p in view.pieces)
        assert all(p.png.startswith(b"\x89PNG") and p.webp[8:12] == b"WEBP" for p in view.pieces)
    assert result.overview.startswith(b"\x89PNG") and result.phone_sheet.startswith(b"\x89PNG")


def colour(picture: bytes, x: int, y: int) -> list[int]:
    """Red, green and blue of one pixel."""
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(channel="chrome", headless=True)
        found = browser.new_page().evaluate(
            """async ([data, x, y]) => {
                const image = new Image();
                image.src = `data:;base64,${data}`;
                await image.decode();
                const pen = new OffscreenCanvas(image.width, image.height).getContext("2d");
                pen.drawImage(image, 0, 0);
                return [...pen.getImageData(x, y, 1, 1).data.slice(0, 3)];
            }""",
            [base64.b64encode(picture).decode(), x, y],
        )
        browser.close()
    return found


EDGE = "div { height: 3000px; border-right: 20px solid #f00 }"


@pytest.mark.parametrize(
    "page",
    [
        pytest.param(
            "<meta name='viewport' content='width=device-width'>"
            f"<style>body {{ margin: 0; height: 100dvh }} main {{ height: 100%; overflow: auto }} {EDGE}</style>"
            "<main><div>Row</div></main>",
            id="app shell",
        ),
        pytest.param(f"<style>body {{ margin: 0 }} {EDGE}</style><div>Row</div>", id="no viewport"),
        pytest.param(
            "<meta name='viewport' content='width=device-width'>"
            f"<style>body {{ margin: 0 }} {EDGE} @media (max-device-width: 1024px) {{ body {{ margin: 0 40px }} }}"
            " @media (max-device-width: 400px) { body { margin: 0 } }</style><div>Row</div>",
            id="device width",
        ),
    ],
)
def test_a_page_is_drawn_as_it_was_measured(tmp_path, page):
    (tmp_path / "page.html").write_text(f"<!doctype html>{page}")
    result = capture(str(tmp_path / "page.html"))
    for view in (result.wide, result.phone):
        assert view.height == 3000
        assert colour(view.pieces[0].png, view.width - 10, 500) == [255, 0, 0], view.screen


def test_only_controls_that_nothing_listens_to_are_dead():
    dead = faults(captured("controls.html").wide, "dead-control")
    assert sorted(line.split('"')[-2] for line in dead) == ["Dead button", "Dead fragment", "Dead hash", "Dead pointer"]
    assert all("leads nowhere" in line for line in dead)


def test_a_delegated_listener_leaves_links_out():
    assert faults(captured("delegated.html").wide, "dead-control") == []


def test_reveals_are_counted_and_only_lost_content_is_missing():
    result = captured("reveal.html")
    wide = result.wide
    line_with(wide, '"Shows while on screen')
    for view in (wide, result.phone):
        missing = [e.selector for e in view.elements if e.id in view.faults["missing-content"]]
        assert missing == ["#never", "#gone"]
    assert wide.facts["motion"]["hidden_before_scroll"].startswith("2 of ")


def test_text_that_waits_for_the_mouse_is_not_missing_in_a_long_list(tmp_path):
    rows = "".join(f"<p class='row'>Row {i} <span class='tool'>Edit {i}</span></p>" for i in range(70))
    (tmp_path / "list.html").write_text(
        "<!doctype html><style>.tool, .late, #never { opacity: 0 } .row:hover .tool { opacity: 1 }</style>"
        f"{rows}<p class='slow'>Slow <span class='late'>Shown by a script</span></p><p id='never'>Never appears</p>"
        "<script>const late = document.querySelector('.late');"
        "document.querySelector('.slow').onmouseenter = () => setTimeout(() => (late.style.opacity = 1), 300)</script>"
    )
    result = capture(str(tmp_path / "list.html"))
    for view in (result.wide, result.phone):
        missing = [e.selector for e in view.elements if e.id in view.faults["missing-content"]]
        assert missing == ["#never"]


def test_a_phone_that_lists_other_buttons_does_not_miss_them(server):
    folder, host = server
    (folder / "index.html").write_text(
        "<!doctype html><meta name='viewport' content='width=device-width'>"
        "<style>p { margin: 0; font-size: 11px } .tool, #never { opacity: 0 } .row:hover .tool { opacity: 1 }"
        " @media (max-width: 600px) { .narrow { opacity: 0 } }</style><section></section>"
        "<p id='never'>Never appears</p><p id='narrow' class='narrow'>Lost on a phone</p><script>"
        "const phone = innerWidth < 600, names = phone ? ['Ed', 'Cp', 'Mv', 'Rm'] : ['Edit', 'Copy', 'Move', 'Remove'];"
        "const row = (i) => `<p class='row'>Row ${i} ${names.map((n) => `<b class='tool'>${n} ${i}</b>`).join(' ')}</p>`;"
        "document.querySelector('section').innerHTML = (phone ? '<p class=\"row\">Get the app</p>' : '')"
        " + \"<p class='row'>Title row <b class='tool' style='opacity: 0'>Nothing here</b></p>\""
        " + Array.from({length: 90}, (_, i) => row(i)).join('')</script>"
    )
    result = capture(host)
    missing = [
        [e.selector for e in view.elements if e.id in view.faults["missing-content"]]
        for view in (result.wide, result.phone)
    ]
    assert missing == [["#never"], ["#never", "#narrow"]]


def test_an_element_is_recognised_on_both_views_only_when_it_is_the_same(server):
    folder, host = server
    (folder / "index.html").write_text(
        "<!doctype html><meta name='viewport' content='width=device-width'><div><p>Shared words</p></div><section><h2></h2></section><x-box></x-box><script>"
        "document.querySelector('h2').textContent = innerWidth < 600 ? 'Mobile news' : 'Stock prices';"
        "document.querySelector('x-box').attachShadow({mode: 'open'}).innerHTML = '<p>One</p><p>Two</p>'</script>"
    )
    result = capture(host)
    wide, phone = (
        {e.line.split('"')[-2]: e for e in view.elements if '"' in e.line} for view in (result.wide, result.phone)
    )
    for words in ("Shared words", "One", "Two"):
        assert wide[words].same == phone[words].same
    assert wide["One"].selector == wide["Two"].selector and wide["One"].same != wide["Two"].same
    assert wide["Stock prices"].selector == phone["Mobile news"].selector
    assert wide["Stock prices"].same != phone["Mobile news"].same


def test_inner_scroller_of_an_app_shell_is_shown_whole():
    wide = captured("shell.html").wide
    assert wide.height > 3000
    last = line_with(wide, '"Row 30"')
    assert last.box.bottom <= wide.height and last.box.bottom - last.box.top > 90


def test_phone_overflow_names_the_outermost_culprit():
    result = captured("overflow.html")
    (number,) = result.phone.faults["phone-overflow"]
    culprit = next(e for e in result.phone.elements if e.id == number)
    assert culprit.selector.endswith("div:nth-of-type(1)")
    assert not result.wide.faults["phone-overflow"]


def test_a_huge_page_stays_short_and_fast(tmp_path):
    cells = "".join(f"<span>cell {i}</span> <a href='/x{i}'>link</a> " for i in range(2500))
    (tmp_path / "huge.html").write_text(f"<!doctype html><body style='font-size:10px'><div>{cells}</div></body>")
    start = time.monotonic()
    result = capture(str(tmp_path / "huge.html"))
    assert time.monotonic() - start < 40
    for view in (result.wide, result.phone):
        assert len(view.elements) <= 120 * (view.height // 1000 + 1)


def test_a_very_long_page_is_cut_unless_the_whole_is_wanted(tmp_path):
    rows = "".join(f"<p style='height:200px'>row {i}</p>" for i in range(200))
    (tmp_path / "long.html").write_text(f"<!doctype html><body>{rows}</body>")
    start = time.monotonic()
    result = capture(str(tmp_path / "long.html"))
    assert time.monotonic() - start < 40
    assert result.wide.height == 12_000 and result.wide.left_out > 20_000
    assert result.phone.height == 9_000
    whole = capture(str(tmp_path / "long.html"), whole=True)
    assert whole.wide.height > 32_000 and not whole.wide.left_out
    assert not whole.phone.left_out


@pytest.fixture
def server(tmp_path):
    class Quiet(SimpleHTTPRequestHandler):
        def log_message(self, *args):
            pass

    httpd = ThreadingHTTPServer(("127.0.0.1", 0), functools.partial(Quiet, directory=tmp_path))
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    yield tmp_path, f"127.0.0.1:{httpd.server_port}"
    httpd.shutdown()


def test_served_page_and_its_error_statuses(server):
    folder, host = server
    (folder / "index.html").write_text("<!doctype html><title>Served</title><h1>Hello</h1>")
    assert capture(host).title == "Served"
    with pytest.raises(PageError, match="HTTP 404"):
        capture(f"{host}/nothing")


@pytest.mark.parametrize(
    ("html", "reason"),
    [
        ("<!doctype html><title>Just a moment...</title><p>Checking</p>", "사람인지"),
        ("<!doctype html><title>Nothing</title>", "빈 페이지"),
    ],
)
def test_challenge_and_empty_pages_are_refused(tmp_path, html, reason):
    (tmp_path / "page.html").write_text(html)
    with pytest.raises(PageError, match=reason):
        capture(str(tmp_path / "page.html"))


def test_a_sign_in_form_with_a_captcha_is_a_page(tmp_path):
    captcha = "<div class='g-recaptcha' style='width:300px;height:74px'></div>"
    (tmp_path / "sign-in.html").write_text(
        f"<!doctype html><h1>Sign in</h1><form><input type='email'><input type='password'>{captcha}</form>"
    )
    line_with(capture(str(tmp_path / "sign-in.html")).wide, "password input")
    (tmp_path / "check.html").write_text(
        f"<!doctype html><p>One more step</p><form><input type='hidden'>{captcha}</form>"
    )
    with pytest.raises(PageError, match="사람인지"):
        capture(str(tmp_path / "check.html"))


def test_a_plain_server_behind_a_host_name_opens(server, monkeypatch):
    folder, host = server
    (folder / "index.html").write_text("<!doctype html><title>Plain</title><h1>Hello</h1>")
    with pytest.raises(PageError, match="http://"):
        capture(f"https://{host}")
    # Stands for a host name, which gets https when nothing else was typed.
    monkeypatch.setattr(capture_module, "resolve", lambda address: f"https://{address}")
    assert capture(host).address == f"http://{host}/"


def test_closed_port_is_refused():
    with socket.socket() as taken:
        taken.bind(("127.0.0.1", 0))
        port = taken.getsockname()[1]
    with pytest.raises(PageError, match="연결이 거부"):
        capture(f"127.0.0.1:{port}")


def test_a_profile_keeps_its_login_and_reports_when_taken(server, tmp_path):
    folder, host = server
    (folder / "index.html").write_text(
        "<!doctype html><h1></h1><script>document.querySelector('h1').textContent ="
        " document.cookie || 'signed out'</script>"
    )
    profile = tmp_path / "profile"
    with sync_playwright() as playwright:
        chrome = playwright.chromium.launch_persistent_context(profile, channel="chrome", headless=True)
        page = chrome.new_page()
        page.goto(f"http://{host}")
        page.evaluate("document.cookie = 'user=kim; max-age=3600'")
        with ThreadPoolExecutor(1) as other, pytest.raises(PageError, match="로그인한 Chrome을 쓰는 다른 검사"):
            other.submit(capture, host, profile).result()
        chrome.close()
    signed_in = capture(host, profile)
    for view in (signed_in.wide, signed_in.phone):
        line_with(view, '"user=kim"')
