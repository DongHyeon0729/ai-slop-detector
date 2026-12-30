import shutil
import struct
import zipfile

import docx
import pymupdf
import pytest
from docx.oxml.ns import qn
from lxml import etree
from pptx import Presentation
from pptx.opc.package import Part
from pptx.opc.packuri import PackURI
from pptx.util import Inches, Pt

from text_slop.document import Role
from text_slop.extract import Unreadable, read_document
from text_slop.extract.flow import Flow
from text_slop.extract.hwp import read_section


def seen(document):
    return [(u.text, u.role, u.page) for u in document.units]


def write(tmp_path, name, content, encoding="utf-8"):
    path = tmp_path / name
    path.write_bytes(content.encode(encoding))
    return path


def test_pptx_title_bullets_table_notes_and_hidden_slides(tmp_path):
    deck = Presentation()
    slide = deck.slides.add_slide(deck.slide_layouts[1])
    slide.shapes.title.text = "Plan"
    slide.placeholders[1].text = "First point\nSecond point\vwrapped"
    table = slide.shapes.add_table(2, 2, Inches(1), Inches(5), Inches(6), Inches(1)).table
    for row, column in ((0, 0), (0, 1), (1, 0), (1, 1)):
        table.cell(row, column).text = f"c{row}{column}"
    slide.notes_slide.notes_text_frame.text = "Say hello"
    hidden = deck.slides.add_slide(deck.slide_layouts[1])
    hidden.shapes.title.text = "Secret"
    hidden._element.set("show", "0")
    code = deck.slides.add_slide(deck.slide_layouts[6])
    run = code.shapes.add_textbox(0, Inches(3), Inches(4), Inches(1)).text_frame.paragraphs[0].add_run()
    run.text, run.font.name = "cargo test", "Consolas"
    heading = code.shapes.add_textbox(Inches(1), Inches(0.2), Inches(6), Inches(1)).text_frame
    heading.text, heading.paragraphs[0].font.size = "Untitled layout", Pt(36)
    deck.save(tmp_path / "a.pptx")

    document = read_document(tmp_path / "a.pptx")

    assert seen(document) == [
        ("Plan", Role.TITLE, 1),
        ("First point", Role.BODY, 1),
        ("Second point\nwrapped", Role.BODY, 1),
        ("c00", Role.CELL, 1),
        ("c01", Role.CELL, 1),
        ("c10", Role.CELL, 1),
        ("c11", Role.CELL, 1),
        ("Say hello", Role.NOTE, 1),
        ("Untitled layout", Role.TITLE, 3),
        ("cargo test", Role.CODE, 3),
    ]
    assert document.units[6].where == "표 2행 2열"
    assert document.place(document.units[7]) == "슬라이드 1, 발표자 노트"
    assert any("숨긴 슬라이드(2)" in warning for warning in document.warnings)


def test_pdf_wrapped_lines_columns_furniture_and_references(tmp_path):
    pdf = pymupdf.open()
    for number in range(1, 4):
        page = pdf.new_page()
        page.insert_text((40, 30), "Running header", fontsize=9)
        left = [
            "The first paragraph is long and it goes on to the hyphen-",
            "ated end of the left column on this page.",
        ]
        right = ["The right column is read after the whole left column has", "been read, from the top to the bottom."]
        word = ("one", "two", "three")[number - 1]
        for x, lines in ((40, left), (310, right)):
            for i, line in enumerate(lines if number == 1 else []):
                page.insert_text((x, 100 + i * 13), line, fontsize=9)
            for i in range(4):
                page.insert_text((x, 160 + i * 30), f"Short separate line {word} {i} here.", fontsize=9)
        page.insert_text((290, 800), str(number), fontsize=9)
    page.insert_text((310, 320), "References", fontsize=12)
    page.insert_text((310, 345), "[1] A. Author, Some paper, 2026.", fontsize=9)
    pdf.save(tmp_path / "a.pdf")

    units = read_document(tmp_path / "a.pdf").units

    first = [u.text for u in units if u.page == 1 and u.role is Role.BODY]
    assert first[0] == (
        "The first paragraph is long and it goes on to the hyphenated end of the left column on this page."
    )
    assert first.index("Short separate line one 3 here.") < first.index(
        "The right column is read after the whole left column has been read, from the top to the bottom."
    )
    assert {u.text for u in units if u.role is Role.FURNITURE} == {"Running header", "1", "2", "3"}
    assert [u.role for u in units if u.text.startswith("[1]")] == [Role.REFERENCE]


def test_pdf_korean_line_break_in_the_middle_of_a_word(tmp_path):
    pdf = pymupdf.open()
    page = pdf.new_page()
    # The word "암호" appears whole inside a line, so the broken one is joined without a space.
    for i, line in enumerate(
        ["새로운 암호 방식을 제안하고 그 성능을 분석하며 기존 암", "호 방식과 비교한 결과를 제시한다."]
    ):
        page.insert_text((60, 100 + i * 18), line, fontsize=11, fontname="korea")
    pdf.save(tmp_path / "a.pdf")

    assert [u.text for u in read_document(tmp_path / "a.pdf").units] == [
        "새로운 암호 방식을 제안하고 그 성능을 분석하며 기존 암호 방식과 비교한 결과를 제시한다."
    ]


def test_pdf_locked_and_broken_files_say_what_to_do(tmp_path):
    pdf = pymupdf.open()
    pdf.new_page().insert_text((50, 50), "secret")
    pdf.save(tmp_path / "locked.pdf", encryption=pymupdf.PDF_ENCRYPT_AES_256, user_pw="pw", owner_pw="pw")
    with pytest.raises(Unreadable, match="암호"):
        read_document(tmp_path / "locked.pdf")
    for name in ("broken.pdf", "broken.pptx", "broken.docx", "broken.hwp", "broken.hwpx"):
        with pytest.raises(Unreadable, match="주세요"):
            read_document(write(tmp_path, name, "not a document"))
    with pytest.raises(Unreadable, match="PDF로 내보낸"):
        read_document(write(tmp_path, "a.key", "x"))


def test_docx_body_order_headings_cells_and_deleted_text(tmp_path):
    source = docx.Document()
    source.add_heading("Method", level=1)
    paragraph = source.add_paragraph("Kept text")
    deleted = paragraph._p.makeelement(qn("w:del"), {})
    run = paragraph.add_run(" removed")
    deleted.append(run._r)
    paragraph._p.append(deleted)
    source.add_table(rows=1, cols=2).rows[0].cells[1].text = "cell"
    source.add_paragraph("After the table")
    source.save(tmp_path / "a.docx")

    document = read_document(tmp_path / "a.docx")

    assert seen(document) == [
        ("Method", Role.HEADING, None),
        ("Kept text", Role.BODY, None),
        ("cell", Role.CELL, None),
        ("After the table", Role.BODY, None),
    ]
    assert [u.where for u in document.units[1:]] == [
        "'Method' 절 1번째 문단",
        "'Method' 절 표 1, 1행 2열",
        "'Method' 절 2번째 문단",
    ]


@pytest.mark.skipif(shutil.which("soffice") is None, reason="needs LibreOffice")
def test_rtf_is_read_through_libreoffice(tmp_path):
    path = write(tmp_path, "a.rtf", r"{\rtf1\ansi First paragraph.\par Second paragraph.\par}")
    assert [u.text for u in read_document(path).units] == ["First paragraph.", "Second paragraph."]


def hwpx_paragraph(text, style="0", extra=""):
    return f'<hp:p styleIDRef="{style}"><hp:run><hp:t>{text}</hp:t>{extra}</hp:run></hp:p>'


def test_hwpx_headings_breaks_and_tables(tmp_path):
    namespaces = 'xmlns:hp="http://www.hancom.co.kr/hwpml/2011/paragraph" xmlns:hh="urn:head"'
    cell = f'<hp:tc><hp:subList>{hwpx_paragraph("in cell")}</hp:subList><hp:cellAddr colAddr="1" rowAddr="0"/></hp:tc>'
    body = (
        hwpx_paragraph("방법", style="1")
        + hwpx_paragraph("첫 줄<hp:lineBreak/>둘째 줄", extra=f"<hp:tbl><hp:tr>{cell}</hp:tr></hp:tbl>")
        + hwpx_paragraph("끝 문단")
    )
    with zipfile.ZipFile(tmp_path / "a.hwpx", "w") as archive:
        archive.writestr("Contents/header.xml", f'<hh:head {namespaces}><hh:style id="1" name="개요 1"/></hh:head>')
        archive.writestr("Contents/section0.xml", f"<sec {namespaces}>{body}</sec>")

    document = read_document(tmp_path / "a.hwpx")

    assert seen(document) == [
        ("방법", Role.HEADING, None),
        ("첫 줄\n둘째 줄", Role.BODY, None),
        ("in cell", Role.CELL, None),
        ("끝 문단", Role.BODY, None),
    ]
    assert document.units[2].where == "'방법' 절 표 1, 1행 2열"
    assert document.units[3].where == "'방법' 절 2번째 문단"


def record(tag, level, data):
    return struct.pack("<I", tag | level << 10 | len(data) << 20) + data


def units16(*parts):
    """PARA_TEXT bytes: strings are text, numbers are control codes of the sizes the format gives them."""
    out = b""
    for part in parts:
        if isinstance(part, str):
            out += part.encode("utf-16-le")
        else:
            size = 1 if part in (10, 13) else 8
            out += struct.pack("<H", part) + b"\0\0" * (size - 2) + (struct.pack("<H", part) if size > 1 else b"")
    return out


def paragraph(level, *parts):
    header = record(66, level, bytes(22))
    return header + record(67, level + 1, units16(*parts, 13))


def test_hwp_record_stream_text_controls_and_cells():
    table = record(71, 1, b" lbt" + bytes(40)) + record(77, 2, bytes(8))
    for row, column, text in ((0, 0, "왼쪽"), (0, 1, "오른쪽")):
        table += record(72, 2, bytes(8) + struct.pack("<HH", column, row) + bytes(8)) + paragraph(2, text)
    stream = paragraph(0, "탭", 9, "뒤", 10, "다음 줄") + paragraph(0, 11) + table + paragraph(0, "끝")
    flow = Flow()

    read_section(stream, flow)

    assert [(d.text, d.role) for d in flow.drafts] == [
        ("탭 뒤\n다음 줄", Role.BODY),
        ("왼쪽", Role.CELL),
        ("오른쪽", Role.CELL),
        ("끝", Role.BODY),
    ]
    assert flow.drafts[2].where == "표 1, 1행 2열"


def test_markdown_shows_what_a_reader_sees(tmp_path):
    source = """---
title: x
---
# Title

Some **bold** [link](http://x) ![img](y.png)
wrapped <!-- hidden -->

- one
- two

| a | b |
|---|---|
| 1 | 2 |

```
code
```
"""
    document = read_document(write(tmp_path, "a.md", source))

    assert [(u.text, u.role, u.where) for u in document.units] == [
        ("Title", Role.TITLE, "4째 줄"),
        ("Some bold link wrapped", Role.BODY, "6째 줄"),
        ("one", Role.BODY, "9째 줄"),
        ("two", Role.BODY, "10째 줄"),
        ("a", Role.CELL, "12째 줄 표 1열"),
        ("b", Role.CELL, "12째 줄 표 2열"),
        ("1", Role.CELL, "14째 줄 표 1열"),
        ("2", Role.CELL, "14째 줄 표 2열"),
        ("code", Role.CODE, "16째 줄"),
    ]


def test_html_blocks_and_source_lines(tmp_path):
    source = "<html><head><title>t</title><style>p{}</style></head><body>\n<h1>Head</h1>\n<p>One<br>two</p>\n"
    source += "<table><tr><td>cell</td></tr></table>\n<pre>x = 1</pre></body></html>"
    document = read_document(write(tmp_path, "a.html", source))

    assert [(u.text, u.role, u.where) for u in document.units] == [
        ("Head", Role.TITLE, "2째 줄"),
        ("One\ntwo", Role.BODY, "3째 줄"),
        ("cell", Role.CELL, "4째 줄"),
        ("x = 1", Role.CODE, "5째 줄"),
    ]


@pytest.mark.parametrize("encoding", ["utf-8", "utf-16", "cp949"])
def test_text_encodings_and_characters_are_normalised(tmp_path, encoding):
    text = "첫 문장이다.\n\n둘째   문장이다.\n"
    if encoding != "cp949":
        text = text.replace("첫", "\u110e\u1165\u11ba\u200b")
    document = read_document(write(tmp_path, "a.txt", text, encoding))

    assert [(u.text, u.where) for u in document.units] == [("첫 문장이다.", "1째 줄"), ("둘째 문장이다.", "3째 줄")]


def test_pptx_smartart_is_read_in_the_order_of_its_tree(tmp_path):
    a = "http://schemas.openxmlformats.org/drawingml/2006/main"
    diagram = "http://schemas.openxmlformats.org/drawingml/2006/diagram"
    r = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"

    def point(key, text, kind=""):
        body = f"<dgm:t><a:bodyPr/><a:p><a:r><a:t>{text}</a:t></a:r></a:p></dgm:t>"
        return f'<dgm:pt modelId="{key}"{kind}>{body}</dgm:pt>'

    links = "".join(
        f'<dgm:cxn modelId="c{dest}" srcId="0" destId="{dest}" srcOrd="{order}"/>'
        for dest, order in (("2", 1), ("1", 0))
    )
    data = (
        f'<dgm:dataModel xmlns:dgm="{diagram}" xmlns:a="{a}"><dgm:ptLst>'
        f"{point('0', '', ' type=' + chr(34) + 'doc' + chr(34))}{point('2', 'later')}{point('1', 'sooner')}"
        f"</dgm:ptLst><dgm:cxnLst>{links}</dgm:cxnLst></dgm:dataModel>"
    )
    deck = Presentation()
    slide = deck.slides.add_slide(deck.slide_layouts[6])
    part = Part(PackURI("/ppt/diagrams/data1.xml"), "application/xml", deck.part.package, data.encode())
    key = slide.part.relate_to(part, f"{r}/diagramData")
    frame = (
        f'<p:graphicFrame xmlns:p="http://schemas.openxmlformats.org/presentationml/2006/main" xmlns:a="{a}">'
        '<p:nvGraphicFramePr><p:cNvPr id="9" name="d"/><p:cNvGraphicFramePr/><p:nvPr/></p:nvGraphicFramePr>'
        '<p:xfrm><a:off x="0" y="0"/><a:ext cx="100" cy="100"/></p:xfrm><a:graphic>'
        f'<a:graphicData uri="{diagram}"><dgm:relIds xmlns:dgm="{diagram}" xmlns:r="{r}" r:dm="{key}"/>'
        "</a:graphicData></a:graphic></p:graphicFrame>"
    )
    slide.shapes._spTree.append(etree.fromstring(frame))
    deck.save(tmp_path / "a.pptx")

    assert [u.text for u in read_document(tmp_path / "a.pptx").units] == ["sooner", "later"]


@pytest.mark.parametrize("contents", ["서론\n참고문헌\n부록", "1. 서론\n2. 참고문헌"])
def test_a_table_of_contents_does_not_start_the_bibliography(tmp_path, contents):
    source = (
        f"{contents}\n\n본론은 2024년에 시작했다.\n\n결론을 적는다.\n\n참고문헌\n\n[1] 김하늘, 도서관 연구, 2024.\n"
    )
    document = read_document(write(tmp_path, "a.txt", source))

    roles = {u.text: u.role for u in document.units}
    assert roles["본론은 2024년에 시작했다."] is roles["결론을 적는다."] is Role.BODY
    assert roles["[1] 김하늘, 도서관 연구, 2024."] is Role.REFERENCE


def test_text_after_the_bibliography_is_read_again(tmp_path):
    source = "# 참고문헌\n\n[1] 김하늘, 도서관 연구, 2024.\n\n# 추가 실험\n\n실험을 한 번 더 했다.\n"
    document = read_document(write(tmp_path, "a.md", source))

    assert [u.role for u in document.units if not u.role.judged] == [Role.REFERENCE]
    assert document.units[-1].role is Role.BODY


@pytest.mark.parametrize(("rotation", "turned"), [(90, 90), (270, 270), (0, 90), (0, 270)])
def test_pdf_pages_stored_on_their_side_are_read(tmp_path, rotation, turned):
    pdf = pymupdf.open()
    page = pdf.new_page()
    page.insert_text((300, 400), "This page stands on its side.", fontsize=11, rotate=turned)
    page.set_rotation(rotation)
    pdf.save(tmp_path / "a.pdf")

    assert [u.text for u in read_document(tmp_path / "a.pdf").units] == ["This page stands on its side."]


def test_pdf_scan_with_a_typed_page_number_is_treated_as_a_picture(tmp_path):
    drawn = pymupdf.open()
    drawn.new_page().insert_text((60, 120), "Printed words on a scanned page", fontsize=24)
    pdf = pymupdf.open()
    page = pdf.new_page()
    page.insert_image(page.rect, pixmap=drawn[0].get_pixmap(dpi=100))
    page.insert_text((290, 820), "1", fontsize=9)
    pdf.save(tmp_path / "a.pdf")

    (warning,) = read_document(tmp_path / "a.pdf").warnings

    assert warning.startswith("1쪽은 그림")


@pytest.mark.parametrize(
    ("end", "start", "word"),
    [
        ("well-", "known", "well-known"),
        ("state-of-the-", "art", "state-of-the-art"),
        ("docu-", "ment", "document"),
        ("side-", "channel", "side-channel"),
    ],
)
def test_pdf_hyphens_at_the_end_of_a_line(tmp_path, end, start, word):
    pdf = pymupdf.open()
    page = pdf.new_page()
    first = f"One line with many plain words runs on up to the {end}"
    for i, line in enumerate((first, f"{start} way, and a side-channel ends the text.")):
        page.insert_text((60, 100 + i * 14), line, fontsize=11)
    pdf.save(tmp_path / "a.pdf")

    (unit,) = read_document(tmp_path / "a.pdf").units

    assert f"up to the {word} way," in unit.text


def test_html_names_the_line_on_which_the_text_starts(tmp_path):
    source = "<body>\n<p>\n  First\n</p>\n<div>\n\n  <b>Second</b>\n</div>\n</body>"
    document = read_document(write(tmp_path, "a.html", source))

    assert [(u.text, u.where) for u in document.units] == [("First", "3째 줄"), ("Second", "7째 줄")]


def test_html_inside_markdown_is_read_as_html(tmp_path):
    source = "Intro\n\n<style>\n.a { color: red; }\n</style>\n\n<div>\n<p>A&nbsp;&amp;&nbsp;B</p>\n</div>\n"
    document = read_document(write(tmp_path, "a.md", source))

    assert [(u.text, u.where) for u in document.units] == [("Intro", "1째 줄"), ("A & B", "8째 줄")]
