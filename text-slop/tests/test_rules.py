from text_slop.document import Role
from text_slop.rules import by_rule


def quotes(document, kind):
    return [s.quote for f in by_rule(document) if f.kind_id == kind for s in f.spans]


def test_symbols_are_reported_with_the_words_they_touch(make):
    document = make(
        "보안·속도를 함께 본다", "입력 → 검증 순서로 진행한다", "① 준비 단계", "※ 표는 예시이다", "빠르다 — 정말로"
    )

    assert quotes(document, "symbol") == ["보안·속도를", "입력 → 검증", "빠르다 — 정말로", "① 준비", "※ 표는"]


def test_bullets_dates_formulas_code_and_english_are_not_symbols(make):
    document = make(
        "· 첫째 항목이다",
        "✓ 확인한 항목이다",
        "3·1 운동을 다룬 글이다",
        "n → ∞ 일 때 값이 줄어든다",
        "구현방법 – 웹 수집",
        ("a → b", Role.CODE, None),
        "The result — a surprise — was clear.",
    )

    assert quotes(document, "symbol") == []


def test_a_few_middle_dots_are_certain_on_slides_and_doubtful_in_prose(make):
    text = "보안·속도를 함께 살펴보고 필요한 기능을 하나씩 정리해 다음 회의에서 다시 이야기하기로 했다"
    filler = ["우리는 지난주에 도서관에서 만나 자료를 읽고 의견을 나누었다"] * 10

    (prose,) = by_rule(make(text, *filler))
    (slide,) = by_rule(make((text, Role.BODY, 1), *filler, page_word="슬라이드"))

    assert (prose.sure, slide.sure) == (False, True)


def test_chat_phrases_and_unfilled_blanks_are_left_over(make):
    document = make(
        "물론입니다! 보고서를 정리했습니다.",
        "담당: [담당 업무 기입]",
        "작성일 [YYYY.MM.DD]",
        "자세한 내용은 https://example.com/?utm_source=chatgpt.com 참고",
        "원하시면 표로 정리해 드리겠습니다.",
    )

    assert quotes(document, "leftover") == [
        "물론입니다! 보고서를 정리했습니다.",
        "원하시면 표로 정리해 드리겠습니다",
        "utm_source=chatgpt.com",
        "[담당 업무 기입]",
        "[YYYY.MM.DD]",
    ]


def test_ordinary_answers_and_brackets_are_not_left_over(make):
    document = make(
        "질문이 이어졌다.",
        "청중이 손을 들었다.",
        "발표자가 답했다.",
        "물론입니다. 저도 그렇게 생각합니다.",
        "[확인] 단추를 누르고 [그림 1]을 본다",
    )

    assert quotes(document, "leftover") == []


def test_denying_first_is_reported_only_when_it_is_a_habit(make):
    habit = make(
        "중요한 것은 속도가 아니라 방향이다.",
        "문제는 도구가 아니라 습관이다.",
        "답은 기술이 아니라 사람이다.",
    )
    once = make("이 값은 평균이 아니라 중앙값이다.", "표에는 월별 이용자 수를 적었다.")

    assert len(quotes(habit, "contrast")) == 3
    assert quotes(once, "contrast") == []


def test_lists_that_almost_always_hold_three_items_are_reported(make):
    three = make(*[f"항목 {i}에서는 준비, 실행, 점검을 다룬다" for i in range(8)])
    mixed = make(*[f"항목 {i}에서는 준비, 실행을 다룬다" for i in range(8)])

    assert len(quotes(three, "triad")) == 8
    assert quotes(mixed, "triad") == []
