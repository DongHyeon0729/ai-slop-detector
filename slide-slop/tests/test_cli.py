from __future__ import annotations

import json
import re
import sys
import unicodedata
from collections.abc import Callable
from pathlib import Path

import pytest

from slide_slop import cli
from slide_slop.model import Report, Slide
from tests.conftest import SPOT


def run(monkeypatch: pytest.MonkeyPatch, command: Callable[[], None], *arguments: object) -> None:
    monkeypatch.setattr("sys.argv", ["command", *map(str, arguments)])
    command()


def test_find_writes_the_report_beside_the_deck_and_prints_it(
    make_pdf: Callable[..., Path],
    fake_claude: Callable[..., None],
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    fake_claude([SPOT])
    deck = make_pdf(pages=2)
    before = deck.read_bytes()
    run(monkeypatch, cli.find, deck)
    folder = deck.parent / "deck.pdf 디자인 슬롭"
    printed = capsys.readouterr()
    assert printed.out.strip() == (folder / "보고서.md").read_text().strip()
    assert "2장 중 2장 검사" in printed.err
    assert len(json.loads((folder / "보고서.json").read_text())["spots"]) == 2
    assert deck.read_bytes() == before


def test_codex_receives_both_images_and_the_selected_settings_for_each_slide(
    ai_bin: Path,
    make_pdf: Callable[..., Path],
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    script = ai_bin / "codex"
    script.write_text(f"""#!{sys.executable}
import json, sys
from pathlib import Path
args = sys.argv[1:]
assert args[0] == "exec"
assert args[args.index("--model") + 1] == "test-model"
assert 'model_reasoning_effort="high"' in args
images = [Path(args[i+1]) for i, flag in enumerate(args) if flag in ("-i", "--image")]
assert len(images) == 2 and all(p.read_bytes().startswith(b"\\x89PNG") for p in images)
assert "spots" in json.loads(Path(args[args.index("--output-schema") + 1]).read_text())["properties"]
assert "is slide " in sys.stdin.read()
Path(args[args.index("--output-last-message") + 1]).write_text({json.dumps({"spots": [SPOT]})!r})
""")
    script.chmod(0o755)
    deck = make_pdf(pages=2)
    run(monkeypatch, cli.find, deck, "--provider", "codex", "--model", "test-model", "--effort", "high")
    assert capsys.readouterr().err.count("test-model") == 1
    report = Report.load(deck.parent / "deck.pdf 디자인 슬롭" / "보고서.json")
    assert [spot.slide for spot in report.spots] == [1, 2]


def test_show_finds_the_report_from_anything_the_user_has_at_hand(
    make_pdf: Callable[..., Path],
    fake_claude: Callable[..., None],
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    fake_claude([SPOT])
    deck = make_pdf()
    run(monkeypatch, cli.find, deck)
    folder = deck.parent / "deck.pdf 디자인 슬롭"
    decomposed = unicodedata.normalize("NFD", "보고서.md")
    for given in [(), (deck,), (folder,), (folder / "보고서.md",), (folder / decomposed,), (folder / "보고서.json",)]:
        capsys.readouterr()
        run(monkeypatch, cli.show, "--no-open", *given)
        assert capsys.readouterr().out.strip() == str(folder / "화면.html")


def test_the_page_carries_the_slides_and_treats_deck_text_as_text(
    make_pdf: Callable[..., Path], fake_claude: Callable[..., None], monkeypatch: pytest.MonkeyPatch
) -> None:
    trap = "</script><script>alert(1)</script>"
    fake_claude([{**SPOT, "what": trap}])
    deck = make_pdf()
    run(monkeypatch, cli.find, deck)
    run(monkeypatch, cli.show, "--no-open", deck)
    page = (deck.parent / "deck.pdf 디자인 슬롭/화면.html").read_text()
    assert trap not in page
    data = json.loads(re.search(r"const report = (.*);\n", page).group(1))
    assert data["spots"][0]["what"] == trap
    assert data["slides"][0]["image"].startswith("data:image/png;base64,")
    assert "src=" not in page.replace("src: slide.image", "")


@pytest.mark.parametrize("image", ["../other.png", "slides/002.png"])
def test_show_rejects_a_different_picture(monkeypatch: pytest.MonkeyPatch, tmp_path: Path, image: str) -> None:
    folder = tmp_path / "report"
    (folder / "slides").mkdir(parents=True)
    (folder / image).write_bytes(b"unrelated picture")
    Report("deck.pdf", "", (Slide(1, image, True),), ()).save(folder / "보고서.json")
    with pytest.raises(SystemExit, match="보고서를 읽을 수 없습니다"):
        run(monkeypatch, cli.show, "--no-open", folder)
    assert not (folder / "화면.html").exists()


@pytest.mark.parametrize("link", ["slides", "slides/001.png"])
def test_show_rejects_linked_pictures(monkeypatch: pytest.MonkeyPatch, tmp_path: Path, link: str) -> None:
    folder = tmp_path / "report"
    image = "slides/001.png"
    (tmp_path / "slides").mkdir()
    (tmp_path / image).write_bytes(b"unrelated picture")
    (folder / link).parent.mkdir(parents=True)
    (folder / link).symlink_to(tmp_path / link, target_is_directory=link == "slides")
    Report("deck.pdf", "", (Slide(1, image, True),), ()).save(folder / "보고서.json")
    with pytest.raises(SystemExit, match="보고서를 읽을 수 없습니다"):
        run(monkeypatch, cli.show, "--no-open", folder)
    assert not (folder / "화면.html").exists()


def test_failures_end_with_a_reason_and_no_report(
    fake_claude: Callable[..., None], make_pdf: Callable[..., Path], monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    fake_claude(fail_on=(1,))
    deck = make_pdf()
    with pytest.raises(SystemExit, match="사용 한도"):
        run(monkeypatch, cli.find, deck)
    with pytest.raises(SystemExit, match="파일이 없습니다"):
        run(monkeypatch, cli.find, tmp_path / "none.pptx")
    with pytest.raises(SystemExit, match="보고서가 없습니다"):
        run(monkeypatch, cli.show, "--no-open")
    with pytest.raises(SystemExit, match="보고서가 없습니다"):
        run(monkeypatch, cli.show, "--no-open", deck)


def test_a_new_check_leaves_nothing_of_the_old_one(
    make_pdf: Callable[..., Path], fake_claude: Callable[..., None], monkeypatch: pytest.MonkeyPatch
) -> None:
    fake_claude([SPOT])
    run(monkeypatch, cli.find, make_pdf(pages=3))
    run(monkeypatch, cli.show, "--no-open")
    deck = make_pdf(pages=1)
    run(monkeypatch, cli.find, deck)
    folder = deck.parent / "deck.pdf 디자인 슬롭"
    names = sorted(unicodedata.normalize("NFC", str(p.relative_to(folder))) for p in folder.rglob("*") if p.is_file())
    assert names == ["slides/001.png", "보고서.json", "보고서.md"]


def test_files_in_a_chosen_folder_are_left_alone(
    make_pdf: Callable[..., Path], fake_claude: Callable[..., None], monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    fake_claude([SPOT])
    mine = tmp_path / "talk/slides/001.png"
    mine.parent.mkdir(parents=True)
    mine.write_text("my own picture")
    run(monkeypatch, cli.find, make_pdf(), "-o", tmp_path / "talk")
    assert mine.read_text() == "my own picture"
    assert (tmp_path / "talk/deck.pdf 디자인 슬롭/보고서.md").is_file()


def test_a_folder_that_cannot_be_written_is_noticed_before_the_check(
    make_pdf: Callable[..., Path], fake_claude: Callable[..., None], monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    fake_claude(fail_on=(1,))
    (tmp_path / "locked").mkdir(mode=0o500)
    with pytest.raises(SystemExit, match="저장할 수 없습니다"):
        run(monkeypatch, cli.find, make_pdf(), "-o", tmp_path / "locked/out")


@pytest.mark.parametrize("content", ["", "{}", "[]", '{"format": 1}', '{"format": 99}'])
def test_a_damaged_report_is_explained(monkeypatch: pytest.MonkeyPatch, tmp_path: Path, content: str) -> None:
    (tmp_path / "보고서.json").write_text(content)
    with pytest.raises(SystemExit, match="보고서를 읽을 수 없습니다"):
        run(monkeypatch, cli.show, "--no-open", tmp_path)
