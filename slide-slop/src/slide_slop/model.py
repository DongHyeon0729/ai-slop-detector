"""The shape both tools share: a report is a list of spots on numbered slides."""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass
from enum import StrEnum
from pathlib import Path

FORMAT = 1


class Level(StrEnum):
    CLEAR = "clear"  # reads as AI-made on its own
    WEAK = "weak"  # adds to the impression
    MINOR = "minor"  # a small flaw, not slop


SLOP = (Level.CLEAR, Level.WEAK)


@dataclass(frozen=True)
class Box:
    """A place on a slide as fractions of its width and height, origin at the top left."""

    left: float
    top: float
    right: float
    bottom: float

    def __post_init__(self) -> None:
        if not (0 <= self.left < self.right <= 1 and 0 <= self.top < self.bottom <= 1):
            raise ValueError(f"box outside the slide: {self}")

    @classmethod
    def from_pixels(cls, corners: list[float], width: int, height: int) -> Box | None:
        """Clamp to the slide. None when nothing of the box is left."""
        if len(corners) != 4:
            return None
        x1, x2 = sorted((corners[0] / width, corners[2] / width))
        y1, y2 = sorted((corners[1] / height, corners[3] / height))
        x1, y1, x2, y2 = (round(min(max(v, 0.0), 1.0), 4) for v in (x1, y1, x2, y2))
        return cls(x1, y1, x2, y2) if x1 < x2 and y1 < y2 else None


@dataclass(frozen=True)
class Spot:
    """One thing on one slide that a person should look at. It has several boxes when its parts sit apart."""

    slide: int
    level: Level
    rules: tuple[str, ...]  # worst first
    what: str  # Korean name of the thing
    why: str  # Korean sentence
    boxes: tuple[Box, ...]


@dataclass(frozen=True)
class Slide:
    number: int
    image: str  # path inside the report folder
    checked: bool


@dataclass(frozen=True)
class Report:
    deck: str  # file name
    created: str  # local time, minutes
    slides: tuple[Slide, ...]
    spots: tuple[Spot, ...]
    replaced_fonts: tuple[str, ...] = ()

    @property
    def slop(self) -> list[Spot]:
        return [spot for spot in self.spots if spot.level in SLOP]

    def save(self, path: Path) -> None:
        path.write_text(json.dumps({"format": FORMAT, **asdict(self)}, ensure_ascii=False, indent=2) + "\n")

    @classmethod
    def load(cls, path: Path) -> Report:
        raw = json.loads(path.read_text())
        if raw.pop("format", None) != FORMAT:
            raise ValueError(f"unknown report format in {path}")
        return cls(
            deck=raw["deck"],
            created=raw["created"],
            slides=tuple(Slide(**slide) for slide in raw["slides"]),
            spots=tuple(
                Spot(
                    slide=spot["slide"],
                    level=Level(spot["level"]),
                    rules=tuple(spot["rules"]),
                    what=spot["what"],
                    why=spot["why"],
                    boxes=tuple(Box(**box) for box in spot["boxes"]),
                )
                for spot in raw["spots"]
            ),
            replaced_fonts=tuple(raw["replaced_fonts"]),
        )
