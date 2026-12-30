"""text-slop <file>...: find the AI slop in the text of documents."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from .claude import Claude, ClaudeError
from .detect import detect
from .extract import Unreadable, read_document
from .language import document_words
from .report import data, markdown, summary


def _tell(line: str) -> None:
    print(line, file=sys.stderr, flush=True)


def _inspect(path: Path, folder: Path, claude: Claude | None) -> None:
    document = read_document(path)
    if not document_words(document):
        raise Unreadable("검사할 글이 없습니다. 그림으로만 된 문서인지 확인해 주세요.")
    _tell(f"{path.name}: {document_words(document):,}단어를 읽었습니다.")
    findings = detect(document, claude, _tell)
    folder.mkdir(parents=True, exist_ok=True)
    report = folder / "report.md"
    report.write_text(markdown(document, findings, claude is not None), encoding="utf-8")
    found = data(document, findings, claude is not None)
    (folder / "report.json").write_text(json.dumps(found, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print("\n".join([*summary(findings), f"보고서: {report}"]))


def main() -> int:
    parser = argparse.ArgumentParser(prog="text-slop", description="문서의 글에서 AI 슬롭을 찾아 보고서로 만듭니다.")
    parser.add_argument(
        "files", nargs="+", type=Path, metavar="파일", help="PPT, PDF, 한글, 워드, 텍스트, 마크다운, HTML"
    )
    parser.add_argument("-o", "--output", type=Path, metavar="폴더", help="보고서를 저장할 폴더 (기본: 문서 옆)")
    parser.add_argument("--quick", action="store_true", help="Claude를 쓰지 않고 기호와 상투적인 꼴만 셉니다")
    options = parser.parse_args()
    claude = None if options.quick else Claude()
    failed = 0
    used: set[Path] = set()
    for path in options.files:
        beside = options.output or path.absolute().parent
        folder = beside / f"{path.name} 텍스트 슬롭"
        number = 2
        while folder in used:
            folder = beside / f"{path.name} 텍스트 슬롭 {number}"
            number += 1
        used.add(folder)
        try:
            _inspect(path, folder, claude)
        except (Unreadable, ClaudeError) as error:
            _tell(f"{path.name}: {error}")
            failed += 1
        except OSError as error:
            _tell(f"{path.name}: 보고서를 저장하지 못했습니다. -o로 다른 폴더를 지정해 주세요. ({error.strerror})")
            failed += 1
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
