"""Older office formats: LibreOffice converts them to a format that has a reader."""

from __future__ import annotations

import shutil
import subprocess
import tempfile
from pathlib import Path

from text_slop.extract import docx, pptx
from text_slop.extract.base import Result, Unreadable

_TARGETS = {".ppt": "pptx", ".odp": "pptx", ".doc": "docx", ".odt": "docx", ".rtf": "docx"}


def read(path: Path) -> Result:
    target = _TARGETS[path.suffix.lower()]
    save_as = f"{target} 또는 PDF로 저장한 뒤 다시 시도해 주세요."
    soffice = shutil.which("soffice")
    if soffice is None:
        raise Unreadable(f"{path.suffix} 파일을 읽으려면 LibreOffice가 필요합니다. {save_as}")
    with tempfile.TemporaryDirectory() as directory:
        work = Path(directory)
        source = work / f"input{path.suffix.lower()}"
        shutil.copyfile(path, source)
        command = [soffice, f"-env:UserInstallation={(work / 'profile').as_uri()}", "--headless", "--norestore"]
        command += ["--convert-to", target, "--outdir", str(work / "out"), str(source)]
        converted = work / "out" / f"input.{target}"
        try:
            subprocess.run(command, capture_output=True, timeout=180, check=True, cwd=work)
        except (subprocess.SubprocessError, OSError) as error:
            raise Unreadable(f"파일을 변환하지 못했습니다. {save_as}") from error
        if not converted.exists():
            raise Unreadable(f"파일을 변환하지 못했습니다. {save_as}")
        return (pptx if target == "pptx" else docx).read(converted)
