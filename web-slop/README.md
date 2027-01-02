# 웹 화면 검사

웹 페이지에서 AI가 만든 티가 나는 화면 구성, 장식, 색, 움직임을 찾아 그 위치에 표시합니다. 문장은 [글 검사](../text-slop/README.md)로 찾습니다.

[설치 방법](../README.md#설치) | [Google Chrome](https://www.google.com/chrome/)이 필요합니다.

> [!WARNING]
> 화면 사진과 화면에 보이는 글을 AI 서비스에 보냅니다. 외부로 보낼 수 없는 화면은 검사하지 마세요.

## 검사하고 결과 열기

```sh
web-slop example.com
web-slop-show
```

`web-slop`은 보고서를 터미널에 출력하고 홈 폴더의 `web-slop` 폴더에 저장합니다. `web-slop-show`는 방금 검사한 화면 위에 문제가 있는 곳을 표시해 브라우저로 엽니다.

| 원하는 작업 | 방법 |
| --- | --- |
| 개발 중인 화면 검사하기 | `web-slop localhost:3000` |
| HTML 파일 검사하기 | `web-slop "소개 페이지.html"` |
| 로그인이 필요한 화면 검사하기 | `web-slop --login example.com/orders` |
| 긴 페이지를 끝까지 검사하기 | `web-slop --all example.com` |
| 지난 결과 다시 열기 | `web-slop-show example.com` |
| 다른 폴더에 저장하기 | `web-slop -o "검사 결과" example.com` |
| 브라우저를 열지 않고 HTML 만들기 | `web-slop-show --no-open` |

주소에 `?`나 `&`가 있으면 따옴표로 감싸세요.

`--login`을 붙이면 검사용 Chrome 창이 열립니다. 로그인한 뒤 Command+Q로 종료하면 검사가 시작됩니다. 그 사이트는 다음부터 `--login` 없이도 로그인한 상태로 검사합니다. 저장한 로그인을 사용하는지는 검사를 시작할 때 터미널에 표시합니다.

## 화면 읽기

- 테두리나 오른쪽 설명에 마우스를 올리면 해당 위치가 강조됩니다.
- 왼쪽과 오른쪽 방향키로 한 곳씩 확인합니다.
- 위쪽의 문제 이름을 누르면 그 문제만 보입니다. 다시 누르면 전체가 보입니다.
- 눈 모양 버튼을 누르면 표시가 사라져 원래 화면을 볼 수 있습니다.

번호는 보고서와 화면에서 같습니다.

| 표시 | 뜻 |
| --- | --- |
| 뚜렷함 | 그곳만 봐도 AI가 만든 느낌이 납니다. |
| 약함 | 사람도 쓰지만 AI 느낌을 더합니다. |
| 작은 흠 | AI 느낌은 거의 없지만 다듬으면 좋습니다. 개수에 넣지 않습니다. |

## 검사 범위

- 컴퓨터 화면(너비 1,440px)은 구역마다 자세히 봅니다. 휴대폰 화면(너비 390px)은 전체 모습과 화면 밖으로 넘친 요소를 봅니다. 긴 휴대폰 화면의 아래쪽 문제는 위치 없이 적을 수 있습니다.
- 컴퓨터 화면은 위에서 12,000px까지, 휴대폰 화면은 9,000px까지 검사합니다. 남은 길이는 보고서에 적습니다. `--all`을 붙이면 60,000px까지 검사하고, 그만큼 시간과 사용량이 늘어납니다.
- 처음 열었을 때의 화면을 스크롤하며 봅니다. 눌러야 나오는 메뉴와 창은 보지 않습니다. 스크롤에 따라 한자리에서 장면이 바뀌는 구역은 빈 곳으로 찍힐 수 있습니다.
- 주소 하나만 검사합니다. 다른 페이지는 따로 검사하세요.

문제는 37가지로 나눕니다. 이름과 판단 기준은 `src/web_slop/rules.py` 한곳에 있습니다.

AI가 만든 페이지인지 판정하는 도구가 아닙니다. 사람이 만든 페이지에도 AI처럼 보이는 곳이 있을 수 있습니다.

<details>
<summary>모델과 추론 강도</summary>

Claude Code와 Codex에서는 현재 세션의 설정을 따릅니다. 일반 터미널에서는 Claude 기본값을 사용합니다. `--provider`, `--model`, `--effort`로 이번 검사에서만 변경할 수도 있습니다. 이미지를 읽을 수 있는 모델을 선택하세요.

</details>

<details>
<summary>정확도</summary>

2026년 12월 31일에 Claude로 측정한 결과입니다. 모델과 추론 강도에 따라 결과, 시간, 사용량이 달라집니다.

규칙을 만들 때 보지 않은 페이지 45개를 Sonnet 5.6으로 검사했습니다. 페이지마다 전체 모습과 구역 두 곳을 봤습니다.

| 페이지 | 개수 | 뚜렷한 슬롭이 나온 페이지 | 약한 것만 나온 페이지 |
| --- | --- | --- | --- |
| AI가 만든 페이지 | 16개 | 13개 | 3개 |
| 사람이 만든 서비스와 개인 사이트 | 26개 | 0개 | 2개 |
| 2010년대 무료 템플릿 | 3개 | 0개 | 3개 |

사람이 만든 페이지는 AI 도구가 퍼지기 전인 2019년과 2020년의 보관본 16개와, 오래 운영한 사이트의 현재 화면 10개입니다. 유명한 사이트가 많아 AI가 알아보고 후하게 판단했을 수 있습니다.

보고서대로 고치면 슬롭이 없어지는지도 확인했습니다. 다른 AI에게 보고서를 주고 고치게 한 뒤, Claude와 Codex로 각각 다시 검사했습니다.

| 페이지 | 고치기 전 | 고친 후 |
| --- | --- | --- |
| 서비스 소개 페이지 | 32곳 | 0곳 |
| 관리자 화면 | 23곳 | 0곳 |

같은 페이지를 두 번 검사하자 32곳 중 28곳이 같은 위치에서 같은 문제로 다시 나왔습니다. 검사 시간은 짧은 페이지에서 약 20초, 가장 긴 페이지에서 약 45초였습니다.

</details>

<details>
<summary>판단 기준의 근거</summary>

| 연구 | 반영한 내용 |
| --- | --- |
| [ScreenProof](https://arxiv.org/abs/2611.10234)(2026년 11월) | 최신 AI도 멀쩡한 화면의 18~62%를 문제가 있다고 했습니다. 그래서 규칙마다 문제가 아닌 경우를 함께 적고, 사람이 만든 페이지로 잘못 표시하는 비율을 측정했습니다. 위치는 AI가 짐작하지 않고 페이지의 요소 번호로 답합니다. |
| [Design Creativity Bench](https://arxiv.org/abs/2610.11539)(2026년 10월) | AI끼리 만든 디자인은 사람과 함께 만든 디자인보다 독창성과 다양성이 낮았습니다. 같은 구성과 장치의 반복을 더 강하게 봅니다. |
| [Design Theater](https://arxiv.org/abs/2607.22928)(2026년 7월) | AI가 만든 화면은 서로 비슷하고, 요구한 기능이 실제로는 없는 경우가 많았습니다. 눌러도 반응이 없는 버튼을 브라우저로 찾습니다. |
| [Contra Labs](https://contralabs.com/research/landing-page-annotations-jul26)(2026년 7월) | 디자이너 8명이 AI 페이지 40개에 남긴 표시 754개에서 배치, 간격, 우선순위 문제가 가장 많았습니다. 빈 공간, 어긋난 배치, 우선순위 규칙에 반영했습니다. |
| [Adrian Krebs](https://www.adriankrebs.ch/blog/design-slop)(2026년 4월) | 새로 공개된 페이지 1,590개에서 자주 나온 16가지 모양을 규칙에 반영했습니다. |
| [SlideAudit](https://arxiv.org/abs/2508.03630)(UIST 2025) | 문제 목록 전체를 알려 준 모델이 디자인 결함을 더 정확히 찾았습니다. 그래서 모든 규칙을 알려 줍니다. |

AI가 자주 고르는 색, 글꼴, 구성은 [Anthropic의 디자인 지침](https://github.com/anthropics/skills), [OpenAI의 화면 제작 지침](https://developers.openai.com/api/docs/guides/frontend-prompt), [Impeccable](https://impeccable.style/slop), [avoid-ai-design](https://github.com/funboy322/avoid-ai-design)도 참고했습니다.

</details>

<details>
<summary>화면 디자인의 근거</summary>

| 참고한 화면 | 반영한 내용 |
| --- | --- |
| [Impeccable](https://impeccable.style/slop) | 테두리 모서리에 붙인 작은 이름표, 표시 숨기기 |
| [Vercel Comments](https://vercel.com/docs/comments/using-comments) | 한 곳씩 넘기기, 골라 보기 |
| [BugHerd](https://bugherd.com/feature/easy-website-annotations) | 화면 요소에 붙는 표시 |
| [Polypane](https://polypane.app/docs/accessibility-panel/) | 설명을 고르면 해당 위치 강조 |
| [Radix Colors](https://www.radix-ui.com/colors) | 회색 바탕, 빨간색과 갈색 표시. 읽기 쉽게 더 어둡게 조정 |

</details>

<details>
<summary>개인정보</summary>

- 선택한 AI 서비스에 화면 사진, 페이지 제목, 화면에 보이는 글, 그림과 버튼에 붙은 설명, 요소의 모양을 보냅니다. 비밀번호와 주소는 보내지 않습니다. 접어 둔 글, 흐리게 처리한 글, 점으로 가린 글도 보내지 않습니다. 다른 요소에 가려진 글, 색이 투명하거나 배경과 같은 글, 크기를 0으로 줄인 글처럼 다른 방법으로 숨긴 글은 보낼 수 있습니다.
- `--login`으로 로그인한 상태는 이 Mac의 `~/.local/state/web-slop/chrome`에만 남습니다. 평소 쓰는 Chrome과는 따로 관리하며, 평소 Chrome과 달리 Mac의 키체인으로 보호하지 않습니다. 이 폴더를 복사하거나 공유하지 마세요. 폴더를 지우면 로그아웃됩니다.
- 보고서 폴더에는 화면 사진이 들어 있으니 공유할 때 주의하세요.

</details>

<details>
<summary>개발</summary>

```
uv sync
uv run pytest
```

개발 중인 코드를 바로 실행하려면 이 폴더에서 `uv tool install --editable .`을 사용하세요. 도구들이 함께 쓰는 `../shared` 폴더의 파일을 바꾸면 다시 설치하세요.

| 파일 | 하는 일 |
| --- | --- |
| `measure.js`, `capture.py` | 페이지를 열어 사진을 찍고 요소마다 번호를 붙입니다. |
| `rules.py`, `judge.py` | 규칙을 정하고 구역마다 AI에 묻습니다. |
| `check.py` | 답과 측정값을 모아 중복을 합치고 번호를 매깁니다. |
| `report.py`, `viewer.py` | 보고서와 표시 화면을 만듭니다. |

</details>
