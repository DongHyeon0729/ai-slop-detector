from slop_ai import Answer

from text_slop.detect import detect
from text_slop.document import Role

FILLER = "- " * 900  # makes a document long without giving the counting anything to do


class Reader:
    """Stands in for the AI client. `marks` are what the reading reports, `verdicts` what the check says about a quote."""

    def __init__(self, marks, verdicts):
        self.marks, self.verdicts = marks, verdicts
        self.read = []  # (kinds asked for, text shown) of every reading

    def ask(self, system, prompt, schema):
        if "findings" in schema["properties"]:
            wanted = schema["properties"]["findings"]["items"]["properties"]["kind"]["enum"]
            self.read.append((wanted, prompt))
            found = [
                {"kind": kind, "reason": "읽고 적은 이유이다.", "places": [{"unit": u, "quote": q} for u, q in places]}
                for kind, places in self.marks
                if kind in wanted
            ]
            return Answer({"genre_and_reader": "", "findings": found})
        marks = []
        for block in prompt.split("\n\nMark ")[1:]:
            number, kind = block.split("\n")[0].split(": ")
            for quote, (grade, name) in self.verdicts.items():
                if f"“{quote}”" in block:
                    marks.append(
                        {
                            "id": int(number),
                            "refutation": "",
                            "kind": name or kind,
                            "grade": grade,
                            "reason": "이유이다.",
                        }
                    )
                    break
        return Answer({"marks": marks})


def found(document, marks, verdicts):
    return detect(document, Reader(marks, verdicts))


def test_only_marks_that_survive_the_check_are_reported(make):
    document = make("혁신적인 결과를 얻었다.", "응답 시간은 3초이다.")
    marks = [("inflated", [(0, "혁신적인 결과")]), ("vague", [(1, "응답 시간은 3초이다.")])]

    (finding,) = found(document, marks, {"혁신적인 결과": (2, None), "응답 시간은 3초이다.": (0, None)})

    assert (finding.kind_id, finding.first.quote, finding.sure) == ("inflated", "혁신적인 결과", True)


def test_the_check_can_move_a_mark_to_another_kind(make):
    document = make("혁신적인 결과를 얻었다.")

    (finding,) = found(document, [("inflated", [(0, "혁신적인 결과")])], {"혁신적인 결과": (1, "empty")})

    assert (finding.kind_id, finding.sure) == ("empty", False)


def test_a_quote_that_is_not_in_the_document_is_never_reported(make):
    document = make("응답 시간은 3초이다.", ("print('빠르다')", Role.CODE, None))
    marks = [("inflated", [(0, "세계 최고의 속도")]), ("vague", [(1, "빠르다")])]

    assert found(document, marks, {"세계 최고의 속도": (3, None), "빠르다": (3, None)}) == []


def test_a_quote_under_the_wrong_number_is_found_where_it_stands(make):
    document = make("제목", "내용을  정리했다.", "혁신적인 결과를 얻었다.")

    (finding,) = found(document, [("inflated", [(1, "혁신적인  결과")])], {"혁신적인 결과": (2, None)})

    assert (finding.first.unit.index, finding.first.quote) == (2, "혁신적인 결과")


def test_a_mark_without_an_answer_stays_as_a_suspicion(make):
    document = make("혁신적인 결과를 얻었다.")

    (finding,) = found(document, [("inflated", [(0, "혁신적인 결과")])], {})

    assert (finding.sure, finding.reason) == (False, "읽고 적은 이유이다.")


def test_one_place_gets_one_finding_that_names_every_kind(make):
    document = make("모두가 함께 노력해 더 나은 미래를 만들어 가겠다.")
    quote = "더 나은 미래를 만들어 가겠다."
    marks = [("empty", [(0, quote)]), ("closing", [(0, document.units[0].text)])]

    (finding,) = found(document, marks, {quote: (2, None), document.units[0].text: (3, None)})

    assert (finding.kind_id, finding.also) == ("closing", ("empty",))


def test_overlapping_repeats_pool_their_places(make):
    document = make(*[f"우리 도구는 빠르다. 그래서 {i}번째로 골랐다." for i in range(4)])
    quote = "우리 도구는 빠르다."
    marks = [("repeat", [(i, quote) for i in (0, 1, 2)]), ("repeat", [(i, "도구는 빠르다") for i in (1, 2, 3)])]

    (finding,) = found(document, marks, {quote: (2, None), "도구는 빠르다": (2, None)})

    assert [s.unit.index for s in finding.spans] == [0, 1, 2, 3]


def test_what_people_do_as_often_counts_one_grade_less(make):
    document = make("참조 검증을 한다.", "값을 확인했다.", "값을 다시 확인했다.")
    marks = [("awkward", [(0, "참조 검증")]), ("repeat", [(1, "값을 확인했다."), (2, "값을 다시 확인했다.")])]

    doubtful = found(document, marks, {"참조 검증": (2, None), "값을 확인했다.": (2, None)})
    dropped = found(document, marks, {"참조 검증": (1, None), "값을 확인했다.": (1, None)})

    assert [(f.kind_id, f.sure) for f in doubtful] == [("awkward", False), ("repeat", False)]
    assert dropped == []


def test_repeats_that_only_counting_noticed_are_checked_too(make):
    document = make(
        "이 도구는 오류를 실행 전에 찾아서 막는다.",
        "우리는 오류가 실행 전에 찾아져 안심한다.",
        "결국 오류를 실행 전에 찾는 도구이다.",
    )

    (finding,) = found(document, [], {"오류를 실행 전에 찾아서": (2, None)})

    assert (finding.kind_id, len(finding.spans)) == ("repeat", 3)


def test_without_ai_only_counting_is_reported(make):
    document = make("혁신적인 결과를 얻었다. 담당: [담당자 입력]")

    assert [f.kind_id for f in detect(document, None)] == ["leftover"]


def test_a_long_document_is_read_in_parts_and_every_part_is_reported(make):
    document = make(*[f"{FILLER}끝에서 {i}번째 혁신을 이루었다." for i in range(60)])
    marks = [("inflated", [(i, f"{i}번째 혁신을 이루었다.")]) for i in (0, 59)]

    findings = found(document, marks, {f"{i}번째 혁신을 이루었다.": (2, None) for i in (0, 59)})

    assert {f.first.unit.index for f in findings if f.kind_id == "inflated"} == {0, 59}


def test_repetition_is_looked_for_across_the_whole_of_a_long_document(make):
    document = make("처음에 한 말이다.", *[f"{FILLER}{i}번째 날이다." for i in range(35)], "끝에 다시 한 말이다.")
    client = Reader([], {})

    detect(document, client)

    together = {
        kind
        for kinds, prompt in client.read
        for kind in kinds
        if "처음에 한 말이다." in prompt and "끝에 다시 한 말이다." in prompt
    }
    assert "repeat" in together
    assert "awkward" not in together


def test_running_headers_and_bibliographies_are_not_read(make):
    header, entry = "2026 연구 보고서", "[1] 김하늘, 도서관 이용 연구, 2024."
    document = make((header, Role.FURNITURE, None), "응답 시간은 3초이다.", (entry, Role.REFERENCE, None))
    client = Reader([], {})

    detect(document, client)

    assert all("응답 시간은 3초이다." in prompt for _, prompt in client.read)
    assert not any(header in prompt or entry in prompt for _, prompt in client.read)


def test_no_place_is_lost_when_findings_meet(make):
    document = make("혁신적인 결과이다.", "모두에게 뜻깊다.", "미래가 밝다.")
    inflated, empty = "혁신적인 결과", "혁신적인 결과이다."
    marks = [("inflated", [(0, inflated)]), ("empty", [(0, empty), (1, "모두에게 뜻깊다."), (2, "미래가 밝다.")])]

    findings = found(document, marks, {inflated: (3, None), empty: (2, None)})

    assert {f.kind_id: len(f.spans) for f in findings} == {"empty": 3, "inflated": 1}
