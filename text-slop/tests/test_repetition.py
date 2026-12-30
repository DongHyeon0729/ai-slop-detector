from text_slop.document import Role
from text_slop.repetition import repeated_phrases, similar_sentences


def test_a_phrase_is_found_again_with_other_particles_and_endings(make):
    document = make(
        "이 도구는 오류를 실행 전에 찾아서 막는다.",
        "비용은 지난해와 같다.",
        "우리는 오류가 실행 전에 찾아져 안심한다.",
        "결국 오류를 실행 전에 찾는 도구이다.",
    )

    (repeat,) = repeated_phrases(document)

    assert [(s.unit.index, s.quote) for s in repeat.spans] == [
        (0, "오류를 실행 전에 찾아서"),
        (2, "오류가 실행 전에 찾아져"),
        (3, "오류를 실행 전에 찾는"),
    ]


def test_a_technical_term_or_a_title_may_come_back(make):
    document = make(
        "격자 기반 암호 알고리즘은 빠르다.",
        "그래서 격자 기반 암호 알고리즘을 골랐다.",
        "표에는 격자 기반 암호 알고리즘만 적었다.",
        *[("오류를 실행 전에 찾는다", Role.TITLE, n) for n in range(3)],
    )

    assert repeated_phrases(document) == []


def test_near_copies_of_a_sentence_form_one_group(make):
    document = make(
        "학생들은 매주 도서관에서 책을 빌려 읽고 감상을 적었다.",
        "선생님은 회의에 참석했다.",
        "학생들은 매주 도서관에서 책을 빌려 읽고 감상을 발표했다.",
    )

    (group,) = similar_sentences(document)

    assert [s.unit.index for s in group.spans] == [0, 2]
