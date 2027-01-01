from __future__ import annotations

import json
from collections.abc import Callable
from dataclasses import replace
from pathlib import Path

import pytest

from tests.conftest import SPOT, WHOLE, install_command
from web_slop import check, cli
from web_slop.capture import Capture
from web_slop.model import Box, Level, Report, Screen

FOLDER = "example.com 화면 슬롭"


def run(monkeypatch: pytest.MonkeyPatch, command: Callable[[], None], *arguments: object) -> None:
    monkeypatch.setattr("sys.argv", ["command", *map(str, arguments)])
    command()


def load(tmp_path: Path) -> Report:
    return Report.load(tmp_path / "reports" / FOLDER / "보고서.json")


def test_find_writes_the_report_and_prints_it(
    fake_claude: Callable[..., None],
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    tmp_path: Path,
) -> None:
    fake_claude([SPOT], [WHOLE])
    run(monkeypatch, cli.find, "example.com")
    folder = tmp_path / "reports" / FOLDER
    printed = capsys.readouterr()
    assert printed.out.strip() == (folder / "보고서.md").read_text().strip()
    assert "3개 중 3개 검사" in printed.err
    assert "아래 500px은 뺐습니다" in printed.out
    assert [tile.name for tile in sorted((folder / "tiles").iterdir())] == [
        "phone-01.webp",
        "wide-01.webp",
        "wide-02.webp",
    ]
    assert (folder / "tiles/wide-02.webp").read_bytes() == b"webp 2"


def test_spots_are_numbered_from_the_whole_page_down(
    fake_claude: Callable[..., None], monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    phone = {**WHOLE, "what": "눌린 글", "rules": ["phone-break"], "elements": [1, 4], "strength": 4}
    fake_claude([SPOT], [phone, WHOLE])
    run(monkeypatch, cli.find, "example.com")
    spots = load(tmp_path).spots
    assert [(s.number, s.rules[0], s.screen, len(s.places)) for s in spots] == [
        (1, "stock-palette", Screen.WIDE, 0),
        (2, "same-cards", Screen.WIDE, 1),
        (3, "dead-control", Screen.WIDE, 1),
        (4, "phone-break", Screen.PHONE, 1),
    ]
    assert spots[1].places[0].selector == "#e2"
    assert [s.level for s in spots] == [Level.CLEAR, Level.CLEAR, Level.WEAK, Level.WEAK]


def test_a_spot_of_the_page_lands_on_the_view_it_concerns(
    fake_claude: Callable[..., None], monkeypatch: pytest.MonkeyPatch, tmp_path: Path, page: Capture
) -> None:
    card = page.wide.elements[1]
    same_card = replace(card, id=5, box=Box(10, 500, 380, 800))
    other_card = replace(same_card, id=6, box=Box(10, 820, 380, 890), same="other words in the same spot")
    phone = replace(page.phone, elements=(*page.phone.elements, same_card, other_card))
    monkeypatch.setattr(check, "capture", lambda *_: replace(page, phone=phone))
    fake_claude(
        whole=[
            {**WHOLE, "what": "색", "elements": [5, 2]},
            {**WHOLE, "what": "눌린 카드", "rules": ["phone-break"], "elements": [2]},
            {**WHOLE, "what": "휴대폰 메뉴", "rules": ["stock-type"], "elements": [4]},
            {**WHOLE, "what": "다른 카드", "rules": ["motion"], "elements": [6]},
        ]
    )
    run(monkeypatch, cli.find, "example.com")
    spots = {s.what: (s.screen, [p.box for p in s.places]) for s in load(tmp_path).spots}
    assert spots["색"] == (Screen.WIDE, [card.box])
    assert spots["눌린 카드"] == (Screen.PHONE, [same_card.box])
    assert spots["다른 카드"] == (Screen.PHONE, [other_card.box])
    assert spots["휴대폰 메뉴"] == (Screen.PHONE, [page.phone.elements[0].box])


def test_a_measured_fault_is_one_spot_for_each_view(
    fake_claude: Callable[..., None], monkeypatch: pytest.MonkeyPatch, tmp_path: Path, page: Capture
) -> None:
    link, card = page.wide.elements[2], page.wide.elements[1]
    same_link = replace(link, id=5)
    phone = replace(
        page.phone,
        elements=(*page.phone.elements, same_link),
        faults={"dead-control": (5, 4)},
    )
    wide = replace(page.wide, faults={"dead-control": (link.id, card.id)})
    monkeypatch.setattr(check, "capture", lambda *_: replace(page, wide=wide, phone=phone))
    fake_claude()
    run(monkeypatch, cli.find, "example.com")
    spots = [(s.screen, [p.selector for p in s.places]) for s in load(tmp_path).spots]
    assert spots == [(Screen.WIDE, ["#e2", "#e3"]), (Screen.PHONE, ["#e4"])]


def test_a_bare_area_moves_from_the_slice_to_the_page(
    fake_claude: Callable[..., None], monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    empty = {**SPOT, "rules": ["void"], "elements": [], "area": [1500, 990, 700, 600]}
    nowhere = {**SPOT, "what": "없는 요소", "elements": [77], "area": []}
    fake_claude([empty, nowhere])
    run(monkeypatch, cli.find, "example.com")
    found = [s for s in load(tmp_path).spots if s.rules != ("dead-control",)]
    boxes = [(p.box.left, p.box.top, p.box.right, p.box.bottom) for s in found for p in s.places]
    assert boxes == [(700, 600, 1440, 990), (700, 1600, 1440, 1990)]


def test_a_slice_that_fails_is_named_and_the_rest_is_kept(
    fake_claude: Callable[..., None], monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    fake_claude([SPOT], fail_on=("is slice 2 ", "The first picture is the whole page"))
    run(monkeypatch, cli.find, "example.com")
    report = load(tmp_path)
    assert [tile.checked for tile in report.views[0].tiles] == [True, False]
    assert not report.page_checked
    text = (tmp_path / "reports" / FOLDER / "보고서.md").read_text()
    assert "1,000~2,000px" in text
    assert "움직임은 검사하지 못했습니다" in text


def test_codex_receives_both_pictures(ai_bin: Path, monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    install_command(
        ai_bin / "codex",
        f"""
import sys
from pathlib import Path
args = sys.argv[1:]
images = [Path(args[i + 1]).read_bytes() for i, flag in enumerate(args) if flag == "-i"]
whole = "is slice " not in sys.stdin.read()
assert images == [b"overview", b"sheet" if whole else b"png"]
Path(args[args.index("--output-last-message") + 1]).write_text({json.dumps({"spots": [SPOT]})!r})
""",
    )
    run(monkeypatch, cli.find, "example.com", "--provider", "codex", "--model", "test-model", "--effort", "high")
    assert load(tmp_path).page_checked


def test_a_new_check_leaves_nothing_of_the_old_one(
    fake_claude: Callable[..., None], monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    fake_claude()
    old = tmp_path / "reports" / FOLDER / "tiles/wide-09.webp"
    old.parent.mkdir(parents=True)
    old.write_bytes(b"old")
    (tmp_path / "reports" / FOLDER / "화면.html").write_text("old")
    run(monkeypatch, cli.find, "example.com")
    assert not old.exists()
    assert not (tmp_path / "reports" / FOLDER / "화면.html").exists()


def test_failures_end_with_a_reason_and_no_report(
    fake_claude: Callable[..., None], monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    fake_claude(fail_on=("Page title:",))
    with pytest.raises(SystemExit, match="사용 한도"):
        run(monkeypatch, cli.find, "example.com")
    with pytest.raises(SystemExit, match="검사하지 못했습니다"):
        run(monkeypatch, cli.find, "ftp://example.com")
    with pytest.raises(SystemExit, match="보고서가 없습니다"):
        run(monkeypatch, cli.show, "--no-open")
    (tmp_path / "locked").mkdir(mode=0o500)
    with pytest.raises(SystemExit, match="저장할 수 없습니다"):
        run(monkeypatch, cli.find, "example.com", "-o", tmp_path / "locked/out")


def test_addresses_get_readable_folders_that_do_not_collide(tmp_path: Path) -> None:
    def name(address: str) -> str:
        return cli.folder_for(address, tmp_path).name

    assert name("https://example.com/") == name("example.com") == name("EXAMPLE.com") == FOLDER
    assert name("localhost:3000/orders?page=2").startswith("localhost_3000_orders_page_2-")
    assert name("https://kim:secret@example.com") == FOLDER
    assert (
        name("https://example.com/서울")
        == name("https://example.com/%EC%84%9C%EC%9A%B8")
        == "example.com_서울 화면 슬롭"
    )
    alike = ["a/b", "a_b", "a?b", "a#b", "a/b?", "A/b", "a/b/c", "a/b_c"]
    assert len({name(f"example.com/{path}").lower() for path in alike}) == len(alike) - 1, "an empty query is no query"
    for project in ("one", "two"):
        (tmp_path / project / "dist").mkdir(parents=True)
        (tmp_path / project / "dist/index.html").touch()
    first, second = (name(str(tmp_path / project / "dist/index.html")) for project in ("one", "two"))
    assert first != second and first.startswith("dist_index.html-")
    long = "https://example.com/" + "a" * 300
    assert name(long) != name(long + "b")
    assert len(name(long).encode()) < 200


def test_only_sites_with_a_login_use_the_kept_browser_folder(ai_bin: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    script = ai_bin / "open"
    script.write_text("#!/bin/sh\nexit 0\n")
    script.chmod(0o755)
    assert cli._profile("https://app.example.com/a", login=False) is None
    kept = cli._profile("https://app.example.com/a", login=True)
    assert kept
    assert cli._profile("app.example.com/b", login=False) == kept
    assert cli._profile("APP.example.com/b", login=False) == kept
    assert cli._profile("example.com", login=False) is None


def test_a_login_also_covers_the_site_it_leads_to(
    fake_claude: Callable[..., None],
    ai_bin: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    page: Capture,
) -> None:
    install_command(ai_bin / "open", "")
    fake_claude()
    run(monkeypatch, cli.find, "example.com")
    assert "저장한 로그인" not in capsys.readouterr().err
    monkeypatch.setattr(check, "capture", lambda *_: replace(page, address="https://www.example.com/home"))
    run(monkeypatch, cli.find, "--login", "example.com")
    capsys.readouterr()
    run(monkeypatch, cli.find, "www.example.com/orders")
    assert "저장한 로그인을 사용합니다" in capsys.readouterr().err
    run(monkeypatch, cli.find, "other.com")
    assert "저장한 로그인을 사용하지 않습니다" in capsys.readouterr().err


def test_show_opens_the_latest_report_of_an_address(
    fake_claude: Callable[..., None],
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    tmp_path: Path,
) -> None:
    def shown() -> str:
        capsys.readouterr()
        run(monkeypatch, cli.show, "--no-open", "example.com")
        return capsys.readouterr().out.strip()

    fake_claude()
    run(monkeypatch, cli.find, "example.com")
    run(monkeypatch, cli.find, "example.com", "-o", tmp_path / "other")
    run(monkeypatch, cli.find, "example.org")
    assert shown() == str(tmp_path / "other" / FOLDER / "화면.html")
    (tmp_path / "other").rename(tmp_path / "moved")
    assert shown() == str(tmp_path / "reports" / FOLDER / "화면.html")
