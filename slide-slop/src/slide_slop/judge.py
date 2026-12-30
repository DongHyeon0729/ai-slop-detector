"""Ask Claude where the slop is on one slide."""

from __future__ import annotations

from dataclasses import dataclass

from slide_slop import claude
from slide_slop.deck import Picture
from slide_slop.model import Box
from slide_slop.rules import BY_ID, RULES, Rule

MODEL = "claude-sonnet-5-6"
EFFORT = "medium"


def _line(rule: Rule) -> str:
    return f"- {rule.id}{' (weak)' if rule.weak else ''}: {rule.slop} Fine: {rule.fine}."


SYSTEM = f"""\
You are a presentation designer who has seen thousands of decks made by AI tools and thousands made by people. \
Viewers say some decks look AI-made. You find the exact spots in the visual design of a slide that give that \
impression, so that a person who fixes every spot is left with a slide that no longer looks AI-made.

Judge the design only: shapes, layout, spacing, type size, colour, icons, images. Never judge wording, grammar, \
facts or language.

Rules. Each names what counts as slop, then what looks similar but is fine.
{"\n".join(_line(rule) for rule in RULES)}

How to decide:
- Ask of every box, line, icon, colour and image on the slide: does it carry information, or is it there because a \
generator fills slides that way? Slop is the second kind.
- Report each spot once, with every rule it breaks, the worst first. A group of equal cards is one spot. Report a \
separate spot only for a separate thing.
- Things the whole deck template shares are not slop by themselves: logo, footer, page number, date, a thin rule \
under the title. The small overview image shows the whole deck so you can tell.
- Slides made by people can be plain, dense, dated or ugly without being slop. Text with bullets, real tables, plots, \
formulas, photos of the subject, crowded text, clip art and clashing colours are not slop. If nothing on the slide \
gives the AI impression, return an empty list. Many slides deserve an empty list.

For each spot give:
- boxes: one or more [x1, y1, x2, y2] in absolute pixels of the large slide image, origin at the top left, tight \
around the thing. Use one box around a group of neighbouring equal boxes. Use one box each for small things that sit \
apart, such as icons, arrows and typed symbols, so that no box covers innocent content. For empty space, box the \
empty area. For a misalignment, box the edge that is off.
- rules: rule ids from the list above.
- what: a short Korean noun phrase that names the thing so a person can find it, for example "파란 머리띠가 있는 상자 3개".
- why: one plain Korean sentence of at most 45 characters that ends in -습니다 and says what is wrong with what you see. \
Do not say how to fix it and do not mention AI. Use only Korean letters, Latin letters, digits, commas and full stops \
in what and why.
- strength from 1 to 10:
  8 to 10: a viewer says "AI made this" at a glance because of this spot alone.
  6 or 7: a clear tell, common in generated slides and rare in slides made by people.
  4 or 5: adds to the impression, but people do this too.
  1 to 3: a small flaw that a careful person would tidy up.
A device used once can be a choice. The same device on slide after slide, or on every one of several equal cards, is a \
tell, so score it higher. A spot that breaks only weak rules and is not repeated like that gets at most 4, because \
people do the same."""

SCHEMA = {
    "type": "object",
    "additionalProperties": False,
    "required": ["spots"],
    "properties": {
        "spots": {
            "type": "array",
            "items": {
                "type": "object",
                "additionalProperties": False,
                "required": ["what", "why", "rules", "boxes", "strength"],
                "properties": {
                    "what": {"type": "string"},
                    "why": {"type": "string"},
                    "rules": {"type": "array", "items": {"type": "string", "enum": list(BY_ID)}},
                    "boxes": {"type": "array", "items": {"type": "array", "items": {"type": "integer"}}},
                    "strength": {"type": "integer"},
                },
            },
        }
    },
}

REPLACED_FONTS = (
    " Some fonts of this deck were missing and replaced for this picture, so lines may break earlier or run longer "
    "than in the original. Do not report text that wraps, leaves its box or touches something because of that."
)


@dataclass(frozen=True)
class Candidate:
    """A spot the judge proposed, before the deck decides how sure it is."""

    boxes: tuple[Box, ...]
    rules: tuple[str, ...]
    what: str
    why: str
    strength: int


def look(
    slide: Picture, overview: Picture, number: int, total: int, fonts_replaced: bool = False, effort: str = EFFORT
) -> tuple[list[Candidate], float]:
    question = (
        f"The first image is an overview of all {total} slides. The second image is slide {number}, "
        f"{slide.width} pixels wide and {slide.height} pixels tall. List the AI slop spots on slide {number}."
    )
    question += REPLACED_FONTS if fonts_replaced else ""
    content = [claude.image(overview.png), claude.image(slide.png), claude.text(question)]
    answer = claude.ask(SYSTEM, content, SCHEMA, MODEL, effort)
    found = []
    for raw in answer.data["spots"]:
        boxes = tuple(box for b in raw["boxes"] if (box := Box.from_pixels(b, slide.width, slide.height)))
        if boxes and raw["rules"]:
            rules = tuple(dict.fromkeys(raw["rules"]))
            found.append(Candidate(boxes, rules, raw["what"], raw["why"], raw["strength"]))
    return found, answer.dollars
