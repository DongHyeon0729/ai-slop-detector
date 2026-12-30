import pytest

from text_slop.document import Document, Role, Unit


@pytest.fixture
def make():
    """A document from (text, role, page) rows or plain strings."""

    def build(*rows, page_word=""):
        units = []
        for i, row in enumerate(rows):
            text, role, page = row if isinstance(row, tuple) else (row, Role.BODY, None)
            units.append(Unit(i, text, role, page, f"{i + 1}번째 문단", f"g{i}"))
        return Document("sample.txt", page_word, tuple(units))

    return build
