"""Reading order on a slide: cards and columns stay together, real rows are read across."""

from __future__ import annotations

from dataclasses import dataclass
from itertools import count

from text_slop.extract.base import reading_rows

Box = tuple[float, float, float, float]
_PAGE_SHARE = 0.8  # a frame this large is the page's own background
_INSIDE = 0.9
_SHORT_LABEL = 20


@dataclass(frozen=True)
class Placed:
    index: int  # into the blocks that were given
    group: str | None  # shared by the blocks of one card or column, None for a block on its own
    card: int | None


def _area(box: Box) -> float:
    return max(box[2] - box[0], 0) * max(box[3] - box[1], 0)


def holds(panel: Box, box: Box) -> bool:
    x, y = (box[0] + box[2]) / 2, (box[1] + box[3]) / 2
    if not (panel[0] <= x <= panel[2] and panel[1] <= y <= panel[3]):
        return False
    shared = (max(panel[0], box[0]), max(panel[1], box[1]), min(panel[2], box[2]), min(panel[3], box[3]))
    return _area(shared) >= _INSIDE * _area(box)


def _widest_gap(boxes: list[Box], entries: list, axis: int, slack: float) -> tuple[float, list, list] | None:
    ordered = sorted(entries, key=lambda e: boxes[e[1]][axis])
    best = None
    end = boxes[ordered[0][1]][axis + 2]
    for position, entry in enumerate(ordered[1:], 1):
        gap = boxes[entry[1]][axis] - end
        if gap >= -slack and (best is None or gap > best[0]):
            best = (gap, ordered[:position], ordered[position:])
        end = max(end, boxes[entry[1]][axis + 2])
    return best


def arrange(blocks: list[Box], panels: list[Box], width: float, height: float) -> list[Placed]:
    """Order free blocks and cards. A panel is a card when it holds at least two blocks."""
    slack = 0.005 * min(width, height)
    cards: list[tuple[Box, frozenset[int]]] = []
    drawn = list(blocks)  # how far each block reaches on the slide
    for panel in sorted(panels, key=_area):
        if _area(panel) >= _PAGE_SHARE * width * height:
            continue
        members = frozenset(i for i, box in enumerate(blocks) if holds(panel, box))
        if len(members) == 1:
            # A block alone on its own shape is as wide as the shape, which is what tells columns apart.
            (i,) = members
            if drawn[i] == blocks[i]:
                lows = (min(blocks[i][0], panel[0]), min(blocks[i][1], panel[1]))
                drawn[i] = (*lows, max(blocks[i][2], panel[2]), max(blocks[i][3], panel[3]))
        # A shadow or border around a card holds the same blocks: the smallest one stands for it.
        elif members and all(members != other for _, other in cards):
            cards.append((panel, members))

    boxes = drawn + [panel for panel, _ in cards]
    children: dict[int | None, list] = {}
    for i, box in enumerate(blocks):
        home = next((k for k, (_, members) in enumerate(cards) if i in members), None)
        children.setdefault(home, []).append(("block", i))
    for k, (panel, members) in enumerate(cards):
        parent = next(
            (j for j in range(k + 1, len(cards)) if members < cards[j][1] and holds(cards[j][0], panel)), None
        )
        children.setdefault(parent, []).append(("card", len(blocks) + k))

    columns = count()

    def cut(entries: list, column: str | None) -> list[tuple[tuple, str | None]]:
        if len(entries) < 2:
            return [(e, column) for e in entries]
        across = _widest_gap(boxes, entries, 1, slack)
        down = _widest_gap(boxes, entries, 0, slack)
        if across and (not down or across[0] >= down[0] - slack):
            return cut(across[1], column) + cut(across[2], column)
        if down:
            return cut(down[1], f"col{next(columns)}") + cut(down[2], f"col{next(columns)}")
        return [(e, column) for e in reading_rows(entries, lambda e: boxes[e[1]])]

    def walk(card: int | None) -> list[Placed]:
        placed = []
        for (kind, position), column in cut(children.get(card, []), None):
            if kind == "card":
                placed += walk(position - len(blocks))
            elif card is None:
                placed.append(Placed(position, column, None))
            else:
                placed.append(Placed(position, f"card{card}", card))
        return placed

    placed = walk(None)
    # Columns that hold a single block are not worth a shared name.
    sizes = [p.group for p in placed]
    return [p if p.card is not None or sizes.count(p.group) > 1 else Placed(p.index, None, None) for p in placed]


def card_label(first_text: str) -> str | None:
    line = first_text.split("\n")[0].strip()
    return f'상자 "{line}"' if 0 < len(line) <= _SHORT_LABEL else None
