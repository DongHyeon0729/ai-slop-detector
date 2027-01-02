# 발표 자료 디자인 검사

슬라이드에서 반복되는 배치나 불필요한 장식을 찾아 해당 위치에 표시합니다. 문장은 [글 검사](../text-slop/README.md)로 찾습니다.

![발표 자료에서 문제가 있는 곳에 빨간 상자와 번호를 표시한 화면](../docs/design.png)

[설치 방법](../README.md#설치)

> [!WARNING]
> 숨긴 슬라이드까지 이미지로 바꿔 AI 서비스에 보냅니다. 외부로 보낼 수 없는 자료는 검사하지 마세요.

## 검사하고 결과 열기

1. 터미널에 `slide-slop`을 입력하고 한 칸 띄웁니다.
2. 발표 자료를 터미널로 끌어놓고 Enter를 누릅니다.
3. 검사가 끝나면 `slide-slop-show`를 실행합니다.

```sh
slide-slop "발표 자료.pdf"
slide-slop-show
```

PowerPoint에서 저장한 **PDF**를 권장합니다. PPTX, PPT, ODP는 [LibreOffice](https://www.libreoffice.org/download/download-libreoffice/)가 필요하며, 설치되지 않은 글꼴은 비슷한 글꼴로 바뀔 수 있습니다.

원본 옆의 `발표 자료.pdf 디자인 슬롭` 폴더에 결과가 저장됩니다. `보고서.md`에는 문제별 설명이, `slide-slop-show`로 만든 `화면.html`에는 슬라이드 이미지와 표시가 들어 있습니다.

| 원하는 작업 | 방법 |
| --- | --- |
| 지난 결과 다시 열기 | `slide-slop-show "발표 자료.pdf"` |
| 다른 폴더에 결과 저장하기 | `slide-slop -o "검사 결과" "발표 자료.pdf"` |
| 브라우저를 열지 않고 HTML 만들기 | `slide-slop-show --no-open` |

## 화면 읽기

- 상자나 오른쪽 설명에 마우스를 올리면 해당 위치가 강조됩니다.
- 왼쪽과 오른쪽 방향키로 문제를 하나씩 확인합니다.
- 위쪽의 문제 이름을 누르면 해당 슬라이드만 보입니다. 다시 누르면 전체가 보입니다.

| 표시 | 뜻 |
| --- | --- |
| 뚜렷함 | 그곳만 봐도 AI가 만든 느낌이 납니다. |
| 약함 | 사람도 쓰지만 AI 느낌을 더합니다. |
| 작은 흠 | AI 느낌은 거의 없지만 다듬으면 좋습니다. 개수에 넣지 않습니다. |

문제는 25가지로 나눕니다. 이름과 판단 기준은 `src/slide_slop/rules.py` 한곳에 있습니다.

AI가 만든 자료인지 판정하는 도구가 아닙니다. 사람이 만든 자료에도 AI처럼 보이는 곳이 있을 수 있습니다.

<details>
<summary>모델과 추론 강도</summary>

Claude Code와 Codex에서는 현재 세션의 설정을 따릅니다. 일반 터미널에서는 Claude 기본값을 사용합니다. `--provider`, `--model`, `--effort`로 이번 검사에서만 변경할 수도 있습니다. 이미지를 읽을 수 있는 모델을 선택하세요.

</details>

<details>
<summary>정확도</summary>

아래는 2026년 12월 30일에 Claude Sonnet 5.6으로 측정한 결과입니다. 모델과 추론 강도에 따라 결과, 시간, 사용량이 달라집니다. 당시에는 19장 검사에 약 15초가 걸렸고, API 요금 기준으로 약 0.4달러에 해당하는 사용량이 들었습니다.

규칙을 만들 때 보지 않은 발표자료 34개에서 한 장씩 검사했습니다.

| 발표자료 | 검사한 슬라이드 | 슬롭이 나온 슬라이드 |
| --- | --- | --- |
| AI가 만든 자료 | 14장 | 13장 |
| 사람이 2018년부터 2022년까지 만든 자료 | 14장 | 1장 |
| 컨설팅 회사의 자료 | 6장 | 3장 |

컨설팅 회사도 아이콘 상자처럼 AI 도구가 자주 쓰는 형식을 사용합니다. 그래서 사람이 만든 자료도 표시될 수 있습니다.

19장짜리 보고서로는 다음을 확인했습니다.

- 같은 PDF를 두 번 검사하자 20곳 중 19곳이 다시 나왔습니다.
- 표시한 상자 30개 중 29개가 실제 도형과 90% 이상 겹쳤습니다.
- 보고서대로 고친 사본에서는 21곳이 1곳으로 줄었습니다.

</details>

<details>
<summary>판단 기준의 근거</summary>

| 연구 | 반영한 내용 |
| --- | --- |
| [AI 슬라이드 94장과 실제 슬라이드 100장 비교](https://aa-not-ai-decks.vercel.app/)(Analyst Academy, 2026년 11월) | 제목 위 작은 글, 넘친 글자, 요약 띠는 AI 쪽에 많습니다. 아이콘과 꼬리표는 사람도 많이 쓰므로 약한 근거로 봅니다. 같은 장치가 여러 장에서 반복되면 더 강하게 봅니다. |
| [DeskEval-Slides](https://arxiv.org/abs/2612.31455)(2026년 12월) | AI 발표자료의 84%에서 어떤 내용에나 쓸 수 있는 틀이 발견되었습니다. 상자 나열, 같은 구성, 빈 공간 규칙에 반영했습니다. |
| [Oderinwale, Gelman](https://arxiv.org/abs/2612.04369)(2026년 11월) | AI는 사람보다 같은 구성을 더 많이 반복합니다. 그래서 한 장을 볼 때 전체 슬라이드도 함께 봅니다. |
| [SlideAudit](https://arxiv.org/abs/2508.03630)(UIST 2025) | 문제 목록 전체를 알려 준 모델이 디자인 결함을 더 정확히 찾았습니다. 그래서 25가지 규칙을 모두 알려 줍니다. |
| [Vision is Not Enough](https://aclanthology.org/2026.emnlp-industry.184.pdf)(EMNLP 2026) | AI가 말하는 위치는 부정확할 수 있다고 합니다. 그래서 표시한 상자를 실제 도형과 비교해 확인했습니다. |

규칙의 이름과 예시는 [Impeccable](https://impeccable.style/slop), [infoDiagram](https://blog.infodiagram.com/2026/12/ai-slop-presentation-slides.html), [SlideCraft](https://github.com/Mhahx/SlideCraft/pull/1)도 참고했습니다.

시험 자료는 [Slides-Align](https://huggingface.co/datasets/Yqy6/Slides-Align)(AI가 만든 자료), [Zenodo10K](https://huggingface.co/datasets/Forceless/Zenodo10K)(2018년부터 2022년까지 사람이 만든 자료), [컨설팅 회사의 공개 자료](https://www.theanalystacademy.com/consulting-presentations/)입니다.

</details>

<details>
<summary>화면 디자인의 근거</summary>

| 참고한 화면 | 반영한 내용 |
| --- | --- |
| [Impeccable](https://impeccable.style/slop) | 무채색 화면에서 문제가 있는 곳만 색 테두리로 표시 |
| [MarkUp.io](https://www.markup.io/) | 그림 위 번호와 옆 설명 연결 |
| [Polypane](https://polypane.app/docs/accessibility-panel/) | 설명을 고르면 해당 위치 강조 |
| [Chromatic](https://www.chromatic.com/docs/review/) | 한 곳씩 넘기며 확인 |
| [Radix Colors](https://www.radix-ui.com/colors) | 회색 바탕, 빨간색과 갈색 표시. 읽기 쉽게 더 어둡게 조정 |

</details>

<details>
<summary>개발</summary>

```
uv sync
uv run pytest
```

개발 중인 코드를 바로 실행하려면 이 폴더에서 `uv tool install --editable .`을 사용하세요. 두 도구가 함께 쓰는 `../shared` 폴더의 파일을 바꾸면 다시 설치하세요.

아래는 개발 당시 규칙을 만들 때 쓴 자료로 세 모델을 비교한 결과입니다.

| 모델 | 19장 검사 비용 | 사람이 만든 28장 중 잘못 표시한 슬라이드 |
| --- | --- | --- |
| Haiku 5.5 | 0.05달러 | 8장 |
| Sonnet 5.6 | 0.4달러 | 1장 |
| Opus 5.6 | 1달러 | 1장 |

</details>
