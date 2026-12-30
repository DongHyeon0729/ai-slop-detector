"""Every kind of slop the tool reports: its Korean name for the reader and the rule for deciding it."""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum


class Level(StrEnum):
    WORD = "낱말"
    SENTENCE = "문장"
    DOCUMENT = "글 전체"


@dataclass(frozen=True)
class Kind:
    id: str
    name: str  # Korean, shown in the report
    meaning: str  # Korean, one line, shown in the report
    level: Level
    counts: str = ""  # English guideline for Claude: what is this kind
    excludes: str = ""  # English guideline for Claude: what looks like it and is not
    proof: str = ""  # English guideline for the check: how to refute it


_ALL = [
    # ---- found by reading, graded by a second reading ----
    Kind(
        "repeat",
        "같은 말 반복",
        "이미 한 말을 새로운 내용 없이 다시 한다.",
        Level.DOCUMENT,
        counts=(
            "The document makes the same statement, gives the same fact or praises the same feature in three places or more "
            "without adding anything. Wording may differ; what matters is that the reader learns nothing new. Saying "
            "something twice for emphasis is normal. List every place, the first ones too."
        ),
        excludes=(
            "Names of things and technical terms, headings, table headers and labels, one summary or conclusion that "
            "restates the main result once, items of one list that say the same thing about different objects, a table "
            "or figure that the text introduces."
        ),
        proof="Write down the proposition each quote states. Reject when the propositions differ or only a name recurs.",
    ),
    Kind(
        "template",
        "같은 문장 틀 반복",
        "내용만 바꾼 같은 모양의 문장이 이어진다.",
        Level.DOCUMENT,
        counts=(
            "Four or more full sentences, headings or descriptions in different parts of the document are cast in one "
            "mould with only the words swapped, or start with the same connecting phrase, so the text reads as generated. "
            "Or most sections are built from the same parts in the same order, for example a claim, three points and a "
            "closing remark. List every place."
        ),
        excludes=(
            "Bullets of one list, table cells, test cases, requirements, steps, captions and forms, which are meant to "
            "look alike. A plain subject such as '본 연구는' that a field uses by convention."
        ),
        proof="Reject when the likeness is what a list, table or field convention requires.",
    ),
    Kind(
        "empty",
        "알맹이 없는 말",
        "지워도 잃는 정보가 없다.",
        Level.SENTENCE,
        counts=(
            "The sentence or phrase carries no information. Test: delete it and the reader loses nothing, or put another "
            "project's name in it and it is just as true. Truisms, generic benefits, announcements of what comes next, "
            "sentences that only say that something is important, comments that explain what the line before already "
            "showed, both-sides sentences that take no position, decorative labels."
        ),
        excludes="Headings, agenda items, definitions, required form fields, a sentence that holds one concrete fact.",
        proof="Name the concrete fact that only this sentence gives. If there is one, reject.",
    ),
    Kind(
        "vague",
        "구체적이지 않은 말",
        "무엇을 어떻게 한다는 것인지 알 수 없다.",
        Level.SENTENCE,
        counts=(
            "A plan, measure, result, use or effect made of abstract words only (확대, 강화, 개선, 연계, 고도화, 체계화, "
            "활성화, 최적화, 활용, 지원, enhance, streamline, leverage), so that it could stand in any project's document. "
            "It sounds like work, but the reader cannot picture what was or will be done, to what, or how."
        ),
        excludes=(
            "A concrete statement that lacks one more detail the reader might like. A sentence with a word missing. The "
            "detail is given nearby or anywhere else in the document. Headings, labels and overview lines whose details "
            "follow. A news item or notice that sums up a rule."
        ),
        proof=(
            "Search the whole document for the detail, then ask what a reader can picture from the line alone. If either "
            "gives something specific to this work, reject."
        ),
    ),
    Kind(
        "inflated",
        "과장",
        "내용이 뒷받침하는 것보다 크게 말한다.",
        Level.SENTENCE,
        counts=(
            "Praise, importance or effect beyond what the content supports: superlatives, evaluative adjectives without a "
            "measure, a routine step presented as an achievement, sweeping claims about society or the future."
        ),
        excludes=(
            "Claims backed by a number, comparison or reason in the document. Fixed terms such as 고성능 컴퓨팅. A personal "
            "opinion told as an opinion."
        ),
        proof="Look for the number, comparison or reason that backs it. If it is there and fits, reject.",
    ),
    Kind(
        "unsupported",
        "근거 없는 주장",
        "읽는 사람이 근거를 물을 말인데 근거가 없다.",
        Level.SENTENCE,
        counts=(
            "The document claims that its own work reached an effect or result, but nothing in it shows this. Or it leans on "
            "an authority nobody can check: 많은 연구, 연구에 따르면, 전문가들은, studies show, without a name or source."
        ),
        excludes=(
            "Opinions and general claims about the world in an essay or column. Words of a named person. Plans and hopes. A "
            "figure that merely has no footnote. Claims supported elsewhere in the document."
        ),
        proof="Search the document for the data, test or reason behind the claim. If something there supports it, reject.",
    ),
    Kind(
        "overdetail",
        "지나치게 자세한 말",
        "이 글의 독자에게 필요 없는 세부 내용이다.",
        Level.SENTENCE,
        counts=(
            "Detail far below the level of its surroundings: a command, file, function or parameter name in a sentence for "
            "people who will not touch the code, internal implementation choices in an overview, a sentence so full of "
            "figures that its point is lost, figures already shown in a table or chart next to it, a side note nobody asked "
            "for."
        ),
        excludes=(
            "The document is a manual, specification or paper section whose readers act on that detail. The main results, "
            "given once. Table cells. A slide whose very topic is that detail."
        ),
        proof=(
            "Say who reads this document and what they decide with it. Reject only when they would miss the detail if it "
            "were gone."
        ),
    ),
    Kind(
        "offtopic",
        "제목이나 주제와 맞지 않는 내용",
        "그 자리의 제목이나 글의 목적과 맞지 않는다.",
        Level.DOCUMENT,
        counts=(
            "A block does not belong under its title, or does not serve what the document is for: a table on expected "
            "effects that lists features, a slide on interface design whose boxes praise safety, a topic nobody planned."
        ),
        excludes="Content that a reasonable outline of this title would hold, background that the next lines use.",
        proof=(
            "State the question the title raises and the question the block answers. If they are the same question, reject. "
            "Being about the same product is not enough."
        ),
    ),
    Kind(
        "abrupt",
        "갑자기 나온 내용",
        "앞에서 말한 적 없는 것을 아는 것처럼 쓴다.",
        Level.DOCUMENT,
        counts=(
            "A part, activity, result or plan of the work described here turns up as if the reader knew it, but the "
            "document never introduced it and this place does not explain it either."
        ),
        excludes=(
            "Technical terms, abbreviations, proper names and outside facts that are merely not defined. Things that this "
            "same slide, paragraph or table introduces or explains. Titles and tables of contents."
        ),
        proof="Search everything before this place for the thing or a synonym of it. If it was introduced, reject and say where.",
    ),
    Kind(
        "dangling",
        "가리키는 대상이 불분명한 말",
        "무엇을 가리키는지 알 수 없다.",
        Level.SENTENCE,
        counts=(
            "이, 이를, 해당, 본 plus noun, or this/these, points to nothing in particular or to a whole passage at once. Or a "
            "generic name stands for the authors' own work although it fits other people's work in the document just as well."
        ),
        excludes="The nearest sensible reading is unique for an ordinary reader. A name defined earlier in the document.",
        proof="Name the thing it points to. If only one candidate makes sense in context, reject.",
    ),
    Kind(
        "awkward",
        "어색한 표현",
        "문법은 맞지만 사람이 그렇게 말하지 않는다. 번역투와 조사 없이 쌓은 명사도 포함한다.",
        Level.WORD,
        counts=(
            "The grammar is fine, but no native writer of the field would put it this way: English word order or idiom in "
            "translation ('~를 가능하게 한다', '~에 의해 제공되는'), a thing or an abstract noun acting like a person, stiff "
            "noun chains such as 확보, 수행, 진행, 도모 in place of a plain verb, four or more nouns stacked without "
            "particles in a sentence, a grand word for a small thing, an odd metaphor, a coined ~화 or ~성."
        ),
        excludes=(
            "Slips of a human writer: broken agreement of subject and verb, a wrong or missing particle, a missing word, a "
            "tangled or overlong sentence, a doubled word, spoken style. Established terms of the field and official names. "
            "Noun-ending bullets and headings, which slides and reports normally use. Mere preference between two natural "
            "wordings."
        ),
        proof=(
            "Ask whether it is a slip or a tangle that a tired person could write; then reject. Ask whether people in the "
            "field say it; then reject."
        ),
    ),
    Kind(
        "cryptic",
        "뜻을 알기 어려운 압축",
        "기호와 이름을 눌러 담아 풀어 읽을 수 없다.",
        Level.WORD,
        counts=(
            "Several facts, options or names packed into one label with symbols, slashes, brackets, codes or bare nouns "
            "instead of words, so that the intended reader cannot read it out as a phrase."
        ),
        excludes=(
            "Standard formulas, units and names, shorthand the document explains, common abbreviations of the field. An "
            "unfinished note or a sentence with a word missing."
        ),
        proof="Read it out as one plain phrase, using only the document and common knowledge. If that works at once, reject.",
    ),
    Kind(
        "cliche",
        "AI 상투 표현",
        "AI가 자주 쓰는 틀에 박힌 표현이다.",
        Level.SENTENCE,
        counts=(
            "A stock formula used for effect instead of content: '단순한 X를 넘어 Y', 'X가 아니라 Y' used to dramatise, "
            "'핵심은/답은 ~이다', '~는 선택이 아닌 필수', a question the text answers itself, a colon title of the form "
            "'주제: 멋진 부제', abstract metaphors such as 여정, 나침반, 신호탄, 지평, 마중물; in English 'not just X but Y', "
            "'it's not X, it's Y', 'serves as a testament', 'plays a crucial role', 'highlighting the importance of', trailing "
            "-ing comments on significance, triads of abstract nouns."
        ),
        excludes=(
            "A contrast that corrects something the reader could really believe, or that separates two real options. Literal "
            "use of the word. Phrases a person in this genre writes all the time, such as '~를 통해', '~에 대해', '~을 위해'."
        ),
        proof="Say what the plain version would lose. If the formula carries real content that the plain version loses, reject.",
    ),
    Kind(
        "closing",
        "틀에 박힌 맺음말",
        "내용 없이 기대나 의의로 끝맺는다.",
        Level.SENTENCE,
        counts=(
            "The end of the document or of a section only repeats, praises or hopes: '~에 기여할 것으로 기대된다', '~의 토대가 "
            "될 것이다', 'paving the way for', an invented lesson, a formulaic paragraph on challenges and the future."
        ),
        excludes="A concrete next step, limit or decision. One plain sentence of conclusion that states the result.",
        proof="Point to the concrete result, step or limit it states. If there is one, reject.",
    ),
    # ---- decided by counting ----
    Kind(
        "symbol",
        "키보드로 입력하기 어려운 기호",
        "사람이 직접 입력하면 잘 쓰지 않는 기호이다.",
        Level.WORD,
    ),
    Kind(
        "leftover",
        "AI 대화 흔적",
        "AI의 대답이나 빈칸이 그대로 남아 있다.",
        Level.SENTENCE,
    ),
    Kind(
        "contrast",
        "'A가 아니라 B' 남용",
        "반대말을 먼저 부정하는 문장이 사람 글보다 훨씬 많다.",
        Level.DOCUMENT,
    ),
    Kind(
        "triad",
        "셋씩 나열",
        "나열이 대부분 세 개로 맞추어져 있다.",
        Level.DOCUMENT,
    ),
]

KINDS: dict[str, Kind] = {k.id: k for k in _ALL}

# Claude reads the document once per group. Few kinds per reading find more than one long list does (Shaib et al., COLM
# 2026). On a deck with 34 reviewer comments, groups of one to three kinds found 28 of them and groups of two to five
# found 22 to 26; one kind per reading found no more. Sonnet reads most groups as well as Opus. On a deck read by both, it
# missed the names without a clear owner and the cryptic shorthand, so Opus reads those two groups.
READINGS: tuple[tuple[str, tuple[str, ...]], ...] = (
    ("sonnet", ("repeat",)),
    ("sonnet", ("template", "cliche", "closing")),
    ("sonnet", ("empty", "vague")),
    ("opus", ("overdetail", "dangling")),
    ("sonnet", ("inflated", "unsupported")),
    ("sonnet", ("offtopic", "abrupt")),
    ("opus", ("awkward", "cryptic")),
)
