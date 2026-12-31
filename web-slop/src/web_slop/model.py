"""The shape both commands share: a report is a numbered list of spots on two views of one page."""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass
from enum import StrEnum
from pathlib import Path

FORMAT = 1


class Screen(StrEnum):
    WIDE = "wide"
    PHONE = "phone"


class Level(StrEnum):
    CLEAR = "clear"  # reads as AI-made on its own
    WEAK = "weak"  # adds to the impression
    MINOR = "minor"  # a small flaw, not slop


SLOP = (Level.CLEAR, Level.WEAK)


@dataclass(frozen=True)
class Box:
    """A place on a view in CSS pixels, origin at the top left of the page."""

    left: int
    top: int
    right: int
    bottom: int

    def __post_init__(self) -> None:
        if not (0 <= self.left < self.right and 0 <= self.top < self.bottom):
            raise ValueError(f"box outside the page: {self}")


@dataclass(frozen=True)
class Place:
    box: Box
    selector: str = ""  # CSS selector of the element, empty for a bare area


@dataclass(frozen=True)
class Spot:
    """One thing that a person should look at. Without places it concerns the whole page."""

    number: int  # unique in the report, shown on the page and in the text
    screen: Screen
    level: Level
    rules: tuple[str, ...]  # worst first
    what: str  # Korean name of the thing
    why: str  # Korean sentence
    places: tuple[Place, ...] = ()


@dataclass(frozen=True)
class Tile:
    """One horizontal slice of a view. Slices of a view follow each other without gaps."""

    image: str  # path inside the report folder
    top: int
    height: int
    checked: bool


@dataclass(frozen=True)
class View:
    screen: Screen
    width: int
    height: int  # of all tiles together
    left_out: int  # height of the page below the last tile
    tiles: tuple[Tile, ...]


@dataclass(frozen=True)
class Report:
    address: str
    title: str
    created: str  # local time, minutes
    views: tuple[View, ...]
    spots: tuple[Spot, ...]
    page_checked: bool  # False when the request about the page as a whole failed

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
        views = tuple(
            View(**{**view, "screen": Screen(view["screen"]), "tiles": tuple(Tile(**tile) for tile in view["tiles"])})
            for view in raw["views"]
        )
        spots = tuple(
            Spot(
                **{
                    **spot,
                    "screen": Screen(spot["screen"]),
                    "level": Level(spot["level"]),
                    "rules": tuple(spot["rules"]),
                    "places": tuple(Place(Box(**place["box"]), place["selector"]) for place in spot["places"]),
                }
            )
            for spot in raw["spots"]
        )
        return cls(**{**raw, "views": views, "spots": spots})
