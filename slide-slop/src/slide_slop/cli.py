"""The two commands: slide-slop finds slop, slide-slop-show draws a report on the slides."""

from __future__ import annotations

import argparse
import os
import subprocess
import sys
import unicodedata
from pathlib import Path

from slop_ai import AIError, Client, add_ai_options

from slide_slop import check, report, viewer
from slide_slop.deck import DeckError
from slide_slop.model import Report

LAST = Path.home() / ".local/state/slide-slop/last"
MARKDOWN, DATA, SCREEN = "보고서.md", "보고서.json", "화면.html"


def folder_for(deck: Path, place: Path | None = None) -> Path:
    """The report's own folder, beside the deck unless told otherwise.

    The suffix stays in the name, so a PPTX and its PDF do not collide."""
    return (place or deck.parent) / f"{deck.name} 디자인 슬롭"


def find() -> None:
    parser = argparse.ArgumentParser(prog="slide-slop", description="발표자료의 디자인에서 AI 슬롭을 찾습니다.")
    parser.add_argument("deck", type=Path, help="PPTX나 PDF 파일")
    parser.add_argument("-o", "--output", type=Path, help="보고서 폴더를 만들 곳(기본: 검사한 파일 옆)")
    add_ai_options(parser)
    arguments = parser.parse_args()
    deck = arguments.deck.expanduser().absolute()
    folder = folder_for(deck, arguments.output and arguments.output.expanduser().absolute())
    if not os.access(next(place for place in (folder, *folder.parents) if place.exists()), os.W_OK):
        sys.exit(f"이 폴더에는 보고서를 저장할 수 없습니다. -o로 다른 폴더를 지정하세요: {folder.parent}")
    try:
        client = Client.from_args(arguments)
        print(client.description(), file=sys.stderr, flush=True)
        result = check.check(deck, folder, _progress, client)
    except (DeckError, AIError) as error:
        sys.exit(f"\n검사하지 못했습니다. {error}")
    except KeyboardInterrupt:
        sys.exit("\n검사를 멈췄습니다.")
    text = report.markdown(result)
    (folder / MARKDOWN).write_text(text)
    result.save(folder / DATA)
    (folder / SCREEN).unlink(missing_ok=True)
    LAST.parent.mkdir(parents=True, exist_ok=True)
    LAST.write_text(str(folder))
    print(text)
    print(f"보고서: {folder / MARKDOWN}\n화면으로 보기: slide-slop-show", file=sys.stderr)


def _progress(done: int, total: int) -> None:
    print(f"\r{total}장 중 {done}장 검사", end="\n\n" if done == total else "", file=sys.stderr, flush=True)


def show() -> None:
    parser = argparse.ArgumentParser(prog="slide-slop-show", description="보고서의 AI 슬롭을 슬라이드 위에 표시합니다.")
    parser.add_argument("report", type=Path, nargs="?", help="보고서나 검사한 파일(기본: 마지막으로 만든 보고서)")
    parser.add_argument("--no-open", action="store_true", help="파일만 만들고 브라우저를 열지 않습니다")
    arguments = parser.parse_args()
    folder = _report_folder(arguments.report)
    if not folder or not (folder / DATA).is_file():
        sys.exit("보고서가 없습니다. 먼저 slide-slop으로 파일을 검사하세요.")
    try:
        page = viewer.page(Report.load(folder / DATA), folder)
    except (ValueError, KeyError, TypeError, OSError):
        sys.exit(f"보고서를 읽을 수 없습니다. slide-slop으로 다시 검사하세요: {folder}")
    screen = folder / SCREEN
    screen.write_text(page)
    print(screen)
    if not arguments.no_open and os.environ.get("BROWSER") != "none":
        subprocess.run(["open", str(screen)], check=False)


def _report_folder(given: Path | None) -> Path | None:
    if given is None:
        return Path(LAST.read_text()) if LAST.is_file() else None
    given = given.expanduser().absolute()
    if given.is_dir():
        return given
    name = unicodedata.normalize("NFC", given.name)
    return given.parent if name in (MARKDOWN, DATA, SCREEN) else folder_for(given)
