"""All steps in order: count, read, argue, then keep one finding per place."""

from __future__ import annotations

from collections.abc import Callable

from slop_ai import Client

from .document import Document
from .finding import Finding, in_order, overlap
from .reader import check, read
from .repetition import repeated_phrases, similar_sentences
from .rules import by_rule

MOST_COUNTED = 24  # repeats handed to the reader from counting; more would drown the reading's own candidates

# Kinds that only make sense across several places are kept apart from the ones that describe a single place.
_ACROSS = (("repeat", "template"), ("symbol",), ("triad",))


def _across(kind_id: str) -> tuple[str, ...] | None:
    return next((family for family in _ACROSS if kind_id in family), None)


def _counted(document: Document) -> list[Finding]:
    """Wording that comes back in three places or more. Most of it is terms and names, so the reader has to judge it."""
    repeats = [r for r in similar_sentences(document) if len(r.spans) >= 3] + repeated_phrases(document)
    repeats.sort(key=lambda r: -len(r.spans) * len(r.words))
    return [
        Finding("repeat", in_order(r.spans), f"비슷한 말이 {len(r.spans)}곳에 나온다.", "count")
        for r in repeats[:MOST_COUNTED]
    ]


def _on(a: Finding, b: Finding) -> int:
    """How many places of `a` lie on places of `b`."""
    return sum(any(overlap(s, t) for t in b.spans) for s in a.spans)


def _shared(a: Finding, b: Finding) -> bool:
    """At least half of the places of the smaller finding lie on places of the other."""
    small, large = sorted((a, b), key=lambda f: len(f.spans))
    return _on(small, large) * 2 >= len(small.spans)


def _covered(weak: Finding, strong: Finding) -> bool:
    """Every place of `weak` is told by `strong`, and not as one sentence among many, which would hide its reason."""
    many = _across(weak.kind_id) is None and len(strong.spans) > 3 * len(weak.spans)
    return not many and _on(weak, strong) == len(weak.spans)


def _told(weak: Finding, strong: Finding) -> bool:
    """Repeats that share places are one repeat and pool them. Any other finding must be covered completely."""
    both_repeat = weak.kind_id == strong.kind_id == "repeat"
    return _shared(weak, strong) if both_repeat else _covered(weak, strong)


def _weighed(finding: Finding) -> Finding:
    """What people do just as much counts one grade less: unnatural wording, and saying a thing twice."""
    twice_only = finding.kind_id == "repeat" and len({s.unit.index for s in finding.spans}) < 3
    return finding.with_(grade=finding.grade - 1) if finding.kind_id == "awkward" or twice_only else finding


def merge(findings: list[Finding]) -> list[Finding]:
    """The strongest finding speaks for a place and names the other kinds that fit it."""
    kept: list[Finding] = []
    for f in sorted(findings, key=lambda f: (-f.grade, -len(f.spans))):
        family = _across(f.kind_id)
        i = next((i for i, k in enumerate(kept) if _across(k.kind_id) == family and _told(f, k)), None)
        if i is None or f.kind_id == "symbol":
            kept.append(f)
            continue
        k = kept[i]
        if f.kind_id == k.kind_id == "repeat":
            k = k.with_(spans=in_order([*k.spans, *f.spans]))
        kinds = (x for x in (*k.also, f.kind_id, *f.also) if x != k.kind_id)
        kept[i] = k.with_(also=tuple(dict.fromkeys(kinds)))
    return sorted(kept, key=lambda f: (f.first.unit.index, f.first.start))


def detect(document: Document, client: Client | None, tell: Callable[[str], None] = lambda _: None) -> list[Finding]:
    """Findings in reading order. Without AI only what counting can decide."""
    found = by_rule(document)
    if client:
        candidates = read(document, client)
        repeats = [f for f in candidates if f.kind_id == "repeat"]
        candidates += [c for c in _counted(document) if not any(_shared(c, r) for r in repeats)]
        tell(f"의심되는 곳 {len(candidates)}건을 찾았습니다. 하나씩 반박해 보고 있습니다.")
        for f, v in zip(candidates, check(document, candidates, client), strict=True):
            found.append(_weighed(f.with_(kind_id=v.kind_id, reason=v.reason or f.reason, grade=v.grade)))
    return merge([f for f in found if f.grade > 0])
