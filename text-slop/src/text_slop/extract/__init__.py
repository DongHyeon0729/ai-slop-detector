"""Turn a file into located text units."""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

from text_slop.document import Document
from text_slop.extract import docx, html, hwp, hwpx, markdown, office, pdf, pptx, text
from text_slop.extract.base import Result, Unreadable, build

__all__ = ["Unreadable", "read_document"]


def _export_first(path: Path) -> Result:
    raise Unreadable(f"{path.suffix} 파일은 바로 읽을 수 없습니다. PDF로 내보낸 뒤 다시 시도해 주세요.")


_READERS: dict[str, Callable[[Path], Result]] = {
    ".pptx": pptx.read,
    ".pdf": pdf.read,
    ".docx": docx.read,
    ".hwpx": hwpx.read,
    ".hwp": hwp.read,
    ".md": markdown.read,
    ".markdown": markdown.read,
    ".txt": text.read,
    ".html": html.read,
    ".htm": html.read,
    **dict.fromkeys((".ppt", ".doc", ".odp", ".odt", ".rtf"), office.read),
    **dict.fromkeys((".key", ".pages", ".show"), _export_first),
}


def read_document(path: Path) -> Document:
    path = Path(path)
    reader = _READERS.get(path.suffix.lower())
    if reader is None:
        raise Unreadable(
            f"{path.suffix or '확장자 없는'} 파일은 지원하지 않습니다. PDF로 내보낸 뒤 다시 시도해 주세요."
        )
    if not path.exists():
        raise Unreadable("파일을 찾을 수 없습니다. 경로를 확인해 주세요.")
    if not path.is_file() and reader is not _export_first:
        raise Unreadable("폴더는 읽을 수 없습니다. 파일 하나를 지정해 주세요.")
    try:
        result = reader(path)
    except Unreadable:
        raise
    except PermissionError as error:
        raise Unreadable("파일을 열 권한이 없습니다. 권한을 확인해 주세요.") from error
    except Exception as error:
        # Untrusted input can break any parser in any way, and the user needs one sentence.
        raise Unreadable("파일이 손상되었거나 형식이 달라 읽지 못했습니다. 다시 저장한 뒤 시도해 주세요.") from error
    return build(path.name, result)
