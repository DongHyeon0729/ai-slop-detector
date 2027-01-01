"""The two commands: web-slop finds slop, web-slop-show draws a report on the page."""

from __future__ import annotations

import argparse
import os
import re
import subprocess
import sys
import unicodedata
from hashlib import sha256
from pathlib import Path
from urllib.parse import unquote, urlsplit

from slop_ai import AIError, Client, add_ai_options

from web_slop import check, report, viewer
from web_slop.capture import PageError, resolve
from web_slop.model import Report

STATE = Path.home() / ".local/state/web-slop"
REPORTS = Path.home() / "web-slop"
MARKDOWN, DATA, SCREEN = "보고서.md", "보고서.json", "화면.html"
LONGEST = 80  # characters of an address in a folder name


def folder_for(address: str, place: Path) -> Path:
    """The report's own folder. The same address always gets the same one."""
    parts = urlsplit(resolve(address))
    path = unquote(parts.path).strip("/")
    rest = (f"?{parts.query}" if parts.query else "") + (f"#{parts.fragment}" if parts.fragment else "")
    full = unicodedata.normalize("NFC", f"{_site(address)}/{path}".strip("/") + rest)
    name = "/".join(full.split("/")[-2:]) if parts.scheme == "file" else full
    safe = re.sub(r"[^\w.-]+", "_", name).strip("_.")
    # Different addresses can shorten to one name, and a Mac ignores the case of a folder name.
    if len(safe) > LONGEST or not safe.replace("_", "/") == full == full.lower():
        safe = f"{safe[:LONGEST]}-{sha256(full.encode()).hexdigest()[:6]}"
    return place / f"{safe} 화면 슬롭"


def _site(address: str) -> str:
    return urlsplit(resolve(address)).netloc.rpartition("@")[2].lower()


def find() -> None:
    parser = argparse.ArgumentParser(prog="web-slop", description="웹 화면의 UI와 UX에서 AI 슬롭을 찾습니다.")
    parser.add_argument("address", help="웹 주소나 HTML 파일")
    parser.add_argument("-o", "--output", type=Path, help=f"보고서 폴더를 만들 곳(기본: {REPORTS})")
    parser.add_argument("--login", action="store_true", help="Chrome 창에서 먼저 로그인합니다. 로그인은 유지됩니다")
    parser.add_argument("--all", action="store_true", help="긴 페이지를 끝까지 검사합니다. 시간과 사용량이 늘어납니다")
    add_ai_options(parser)
    arguments = parser.parse_args()
    try:
        folder = folder_for(arguments.address, (arguments.output or REPORTS).expanduser().absolute())
        if not os.access(next(place for place in (folder, *folder.parents) if place.exists()), os.W_OK):
            sys.exit(f"이 폴더에는 보고서를 저장할 수 없습니다. -o로 다른 폴더를 지정하세요: {folder.parent}")
        client = Client.from_args(arguments)
        print(client.description(), file=sys.stderr, flush=True)
        profile = _profile(arguments.address, arguments.login)
        if profile:
            print("저장한 로그인을 사용합니다.", file=sys.stderr)
        elif _sites():
            print(f"저장한 로그인을 사용하지 않습니다. 로그인한 사이트: {', '.join(_sites())}", file=sys.stderr)
        print("화면을 여는 중입니다.", file=sys.stderr, flush=True)
        result = check.check(arguments.address, folder, _progress, client, profile, arguments.all)
        if arguments.login:
            _remember(_site(result.address))
    except (PageError, AIError) as error:
        sys.exit(f"\n검사하지 못했습니다. {error}")
    except KeyboardInterrupt:
        sys.exit("\n검사를 멈췄습니다.")
    text = report.markdown(result)
    (folder / MARKDOWN).write_text(text)
    result.save(folder / DATA)
    (folder / SCREEN).unlink(missing_ok=True)
    (STATE / "reports").mkdir(parents=True, exist_ok=True)
    for latest in (STATE / "last", STATE / "reports" / folder.name):
        latest.write_text(str(folder))
    print(text)
    print(f"보고서: {folder / MARKDOWN}\n화면으로 보기: web-slop-show", file=sys.stderr)


def _progress(done: int, total: int) -> None:
    print(f"\r{total}개 중 {done}개 검사", end="\n\n" if done == total else "", file=sys.stderr, flush=True)


def _profile(address: str, login: bool) -> Path | None:
    """The browser folder that holds the logins, only for sites where the user logged in through this tool.

    One folder can serve one check at a time, so every other site keeps out of it."""
    site, folder = _site(address), STATE / "chrome"
    if login:
        folder.mkdir(parents=True, exist_ok=True, mode=0o700)
        print("열린 Chrome에서 로그인한 뒤 Command+Q로 종료하세요. 종료하면 검사를 시작합니다.", file=sys.stderr)
        # A plain Chrome, because many login pages refuse an automated one.
        chrome = [f"--user-data-dir={folder}", "--no-first-run", "--no-default-browser-check", "--use-mock-keychain"]
        done = subprocess.run(
            ["open", "-n", "-W", "-a", "Google Chrome", "--args", *chrome, resolve(address)], check=False
        )
        if done.returncode:
            raise PageError("Google Chrome을 열 수 없습니다. 설치 여부를 확인하세요.")
        _remember(site)
        return folder
    return folder if site in _sites() and folder.is_dir() else None


def _sites() -> list[str]:
    sites = STATE / "sites"
    return sites.read_text().split() if sites.is_file() else []


def _remember(site: str) -> None:
    if site not in _sites():
        (STATE / "sites").write_text("\n".join([*_sites(), site]) + "\n")


def show() -> None:
    parser = argparse.ArgumentParser(prog="web-slop-show", description="보고서의 AI 슬롭을 웹 화면 위에 표시합니다.")
    parser.add_argument("report", nargs="?", help="검사한 주소나 보고서(기본: 마지막으로 만든 보고서)")
    parser.add_argument("--no-open", action="store_true", help="파일만 만들고 브라우저를 열지 않습니다")
    arguments = parser.parse_args()
    folder = _report_folder(arguments.report)
    if not folder or not (folder / DATA).is_file():
        sys.exit("보고서가 없습니다. 먼저 web-slop으로 화면을 검사하세요.")
    try:
        page = viewer.page(Report.load(folder / DATA), folder)
    except (ValueError, KeyError, TypeError, OSError):
        sys.exit(f"보고서를 읽을 수 없습니다. web-slop으로 다시 검사하세요: {folder}")
    screen = folder / SCREEN
    screen.write_text(page)
    print(screen)
    if not arguments.no_open and os.environ.get("BROWSER") != "none":
        subprocess.run(["open", str(screen)], check=False)


def _report_folder(given: str | None) -> Path | None:
    if given is None:
        last = STATE / "last"
        return Path(last.read_text()) if last.is_file() else None
    path = Path(given).expanduser().absolute()
    if (path / DATA).is_file():
        return path
    if path.is_file() and unicodedata.normalize("NFC", path.name) in (MARKDOWN, DATA, SCREEN):
        return path.parent
    try:
        usual = folder_for(given, REPORTS)
    except PageError:
        return None
    latest = STATE / "reports" / usual.name
    folder = Path(latest.read_text()) if latest.is_file() else usual
    return folder if (folder / DATA).is_file() else usual
