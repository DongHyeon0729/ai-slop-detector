"""Give LibreOffice the fonts PowerPoint would use.

Office fonts such as Malgun Gothic live inside the PowerPoint app, where LibreOffice cannot see them. Fonts that
PowerPoint saved inside a deck are compressed in a way LibreOffice cannot read. Its substitutes are up to 20%
wider, which makes text overflow that fits in PowerPoint. This module writes a copy of the deck with readable
Office fonts embedded. LibreOffice reads them only from a deck marked with embedTrueTypeFonts. A font that is
missing everywhere becomes Malgun Gothic in a Korean deck, as it does in PowerPoint, and Arial in any other deck,
because Arial is rarely wider than the original. A code font becomes Consolas or Menlo, so that columns made with
spaces stay straight.
"""

from __future__ import annotations

import functools
import re
import shutil
import struct
import subprocess
import zipfile
from pathlib import Path

from fontTools.ttLib import TTFont

OFFICE_FONTS = Path("/Applications/Microsoft PowerPoint.app/Contents/Resources/DFonts")
KOREAN_FALLBACK = "Malgun Gothic"
FALLBACK = "Arial"
CODE_FALLBACKS = ("Consolas", "Menlo")
STYLES = {(False, False): "regular", (True, False): "bold", (False, True): "italic", (True, True): "boldItalic"}
TYPEFACE = re.compile(rb'typeface="([^"+][^"]*)"')
RUN_FONT = re.compile(rb'<a:(?:latin|ea) typeface="([^"+][^"]*)"')
EMBEDDED_FONTS = re.compile(rb"<p:embeddedFontLst>.*?</p:embeddedFontLst>|<p:embeddedFontLst/>", re.DOTALL)
CODE_FONT = re.compile(r"mono|code|coding|consol|courier|terminal", re.IGNORECASE)
HANGUL = re.compile("[가-힣]")


def prepare(deck: Path, copy: Path) -> list[str]:
    """Write a copy of the deck that LibreOffice can lay out. Returns the names of replaced fonts.

    Raises BadZipFile or KeyError when the file is not a presentation."""
    with zipfile.ZipFile(deck) as source:
        source.getinfo("ppt/presentation.xml")
        slides = [name for name in source.namelist() if re.fullmatch(r"ppt/slides/slide\d+\.xml", name)]
        themes = [name for name in source.namelist() if re.fullmatch(r"ppt/theme/theme\d+\.xml", name)]
        text = b"".join(source.read(name) for name in slides + themes)
        used = {name.decode() for name in RUN_FONT.findall(text)}
        office, system = _office_fonts(), _system_fonts()
        missing = {name for name in used if name.lower() not in office and name.lower() not in system}
        korean = bool(HANGUL.search(b"".join(source.read(name) for name in slides).decode(errors="ignore")))
        plain = KOREAN_FALLBACK if korean and KOREAN_FALLBACK.lower() in office else FALLBACK
        code = next((name for name in CODE_FALLBACKS if name.lower() in office or name.lower() in system), plain)
        replace = {name: code if CODE_FONT.search(name) else plain for name in missing}
        wanted = used - missing | set(replace.values())
        embed = {name for name in wanted if name.lower() in office and name.lower() not in system}
        _write(source, copy, embed, replace)
    return sorted(missing)


def _write(source: zipfile.ZipFile, copy: Path, embed: set[str], replace: dict[str, str]) -> None:
    files: dict[str, bytes] = {}
    entries, links = "", ""
    for family in sorted(embed):
        faces = ""
        for style, path in _office_fonts()[family.lower()].items():
            number = len(files) + 1
            files[f"ppt/fonts/embedded{number}.fntdata"] = _eot(path)
            faces += f'<p:{style} r:id="rIdEmbedded{number}"/>'
            links += (
                f'<Relationship Id="rIdEmbedded{number}" Target="fonts/embedded{number}.fntdata" '
                'Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/font"/>'
            )
        entries += f'<p:embeddedFont><p:font typeface="{family}"/>{faces}</p:embeddedFont>'
    font_list = f"<p:embeddedFontLst>{entries}</p:embeddedFontLst>".encode() if entries else b""
    with zipfile.ZipFile(copy, "w", zipfile.ZIP_DEFLATED, compresslevel=1) as target:
        for item in source.infolist():
            data = source.read(item.filename)
            if item.filename.startswith("ppt/") and item.filename.endswith(".xml"):
                data = TYPEFACE.sub(lambda m: _renamed(m, replace), data)
            if item.filename == "ppt/presentation.xml":
                data = EMBEDDED_FONTS.sub(b"", data)
                data = re.sub(rb' embedTrueTypeFonts="[^"]*"', b"", data)
                data = data.replace(b"<p:presentation ", b'<p:presentation embedTrueTypeFonts="1" ', 1)
                data = re.sub(rb"<p:notesSz[^>]*/>", lambda match: match.group() + font_list, data, count=1)
            elif item.filename == "ppt/_rels/presentation.xml.rels":
                data = data.replace(b"</Relationships>", links.encode() + b"</Relationships>")
            elif item.filename == "[Content_Types].xml" and b'Extension="fntdata"' not in data:
                default = b'<Default Extension="fntdata" ContentType="application/x-fontdata"/>'
                data = re.sub(rb"<Types[^>]*>", rb"\g<0>" + default, data, count=1)
            target.writestr(item, data)
        for name, data in files.items():
            target.writestr(name, data)


def _renamed(match: re.Match[bytes], replace: dict[str, str]) -> bytes:
    name = match.group(1).decode()
    return f'typeface="{replace.get(name, name)}"'.encode()


@functools.cache
def _office_fonts() -> dict[str, dict[str, Path]]:
    """Family name in lower case to its files by style."""
    found: dict[str, dict[str, Path]] = {}
    for path in sorted(OFFICE_FONTS.glob("*.[to]tf")):
        font = TTFont(path, lazy=True)
        flags = font["OS/2"].fsSelection
        style = STYLES[bool(flags & 0x20), bool(flags & 0x01)]
        for record in font["name"].names:
            if record.nameID == 1:
                found.setdefault(record.toUnicode().lower(), {})[style] = path
    return found


@functools.cache
def _system_fonts() -> set[str]:
    if not shutil.which("fc-list"):
        return set()
    listed = subprocess.run(["fc-list", ":", "family"], capture_output=True, text=True, check=False).stdout
    return {name.strip().replace("\\", "").lower() for line in listed.splitlines() for name in line.split(",")}


def _eot(path: Path) -> bytes:
    """Wrap a TrueType file in the uncompressed Embedded OpenType header that PPTX expects."""
    data, font = path.read_bytes(), TTFont(path, lazy=True)
    os2, names = font["OS/2"], font["name"]
    panose = bytes(vars(os2.panose).values())
    header = struct.pack("<II", 0x00020001, 0) + panose + bytes([1, os2.fsSelection & 1])
    header += struct.pack("<IHH", os2.usWeightClass, 0, 0x504C)
    header += struct.pack("<4I", *(getattr(os2, f"ulUnicodeRange{i}") for i in range(1, 5)))
    header += struct.pack("<2I", *(getattr(os2, f"ulCodePageRange{i}", 0) for i in (1, 2)))
    header += struct.pack("<I", font["head"].checkSumAdjustment) + bytes(16)
    for name_id in (1, 2, 5, 4):
        value = (names.getDebugName(name_id) or "").encode("utf-16-le")
        header += struct.pack("<HH", 0, len(value)) + value
    header += struct.pack("<HH", 0, 0)
    return struct.pack("<II", 8 + len(header) + len(data), len(data)) + header + data
