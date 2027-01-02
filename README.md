# AI 슬롭 탐지 도구

웹 화면, 발표 자료, 글에서 **AI가 만든 티가 나는 곳**을 찾아 표시합니다.

![웹 화면에서 문제가 있는 곳에 테두리와 번호를 표시하고 옆에 설명을 붙인 모습](docs/web.png)

## 설치

Mac의 **터미널** 앱에 아래 한 줄을 붙여 넣고 Enter를 누르세요.

```sh
curl -LsSf https://raw.githubusercontent.com/DongHyeon0729/ai-slop-detector/main/install.sh | sh
```

설치가 끝나면 터미널 창을 새로 여세요. 업데이트할 때도 같은 줄을 실행합니다.

## 사용

**웹 화면**은 명령 뒤에 주소를 입력합니다.

```sh
web-slop example.com
```

**발표 자료와 글**은 명령을 입력하고 **한 칸 띄운 뒤, 파일을 터미널 창으로 끌어다 놓고** Enter를 누르세요.

| 명령 | 검사 대상 | AI에 보내는 내용 |
| --- | --- | --- |
| `text-slop --quick` | 글에 남은 기호와 AI 대화 흔적 | **없음** |
| `text-slop` | 글 전체 | 문서의 글, 발표자 노트 |
| `slide-slop` | 발표 자료의 디자인(PDF 권장) | 슬라이드 이미지(숨긴 슬라이드 포함) |
| `web-slop` | 웹 화면의 디자인과 사용성 | 화면 사진, 페이지 제목, 화면에 보이는 글, 그림 설명 |

> [!WARNING]
> 외부로 보낼 수 없는 자료는 `text-slop --quick`으로만 검사하세요.

`text-slop --quick`을 제외한 검사는 [Claude Code](https://code.claude.com/docs/ko/quickstart) 로그인이 필요합니다. [Codex](https://developers.openai.com/codex/cli/)를 쓴다면 명령 뒤에 `--provider codex`를 붙이세요. 검사할 때마다 그 계정의 사용량이 차감됩니다. `web-slop`은 [Google Chrome](https://www.google.com/chrome/)도 필요합니다.

## 결과

원본은 그대로 두고, 원본 옆에 결과 폴더를 만듭니다. 웹 화면의 결과는 홈 폴더의 `web-slop` 폴더에 있습니다.

- **웹 화면:** `web-slop-show`를 실행하면 맨 위 그림과 같은 화면이 열립니다.
- **발표 자료:** `slide-slop-show`를 실행하면 슬라이드 위에 같은 방식으로 표시됩니다.
- **글:** 결과 폴더의 `report.md`를 여세요. 아래는 마크다운 앱에서 본 모습입니다.

![상투적이거나 구체적이지 않은 문장을 인용하고 이유를 적은 보고서](docs/text.png)

사람이 만든 자료에서도 나올 수 있습니다. **누가 만들었는지 판단하는 데 쓰지 마세요.**

## 더 알아보기

- [웹 화면 검사](web-slop/README.md): 로그인이 필요한 화면, 검사 범위, 정확도
- [발표 자료 검사](slide-slop/README.md): 지원 파일, 화면 사용법, 정확도
- [글 검사](text-slop/README.md): 지원 파일, 찾는 표현 18종류, 정확도

<details>
<summary>AI 모델 바꾸기</summary>

`--provider`, `--model`, `--effort`로 이번 검사에만 적용합니다.

```sh
web-slop --model sonnet example.com
slide-slop --provider claude --model sonnet --effort high "발표 자료.pdf"
text-slop --provider codex --effort high "보고서 초안.docx"
```

지정하지 않으면 Claude Code나 Codex 대화 안에서는 그 대화의 설정을, 일반 터미널에서는 Claude Code의 기본값을 사용합니다.

</details>

<details>
<summary>개인정보</summary>

- 위 표에 적은 내용만 선택한 AI 서비스에 보냅니다. 오류가 나도 다른 서비스로 보내지 않습니다.
- Claude Code나 Codex 대화 안에서 실행하면 모델 설정을 찾으려고 이 Mac의 대화 기록을 읽습니다. 대화 내용은 보내지 않습니다.
- 결과 폴더에는 화면 사진, 슬라이드 이미지, 원문이 들어 있으니 공유할 때 주의하세요.

</details>

<details>
<summary>문제 해결</summary>

| 증상 | 해결 방법 |
| --- | --- |
| 명령을 찾을 수 없다고 나옵니다. | 터미널 창을 새로 엽니다. 그래도 같으면 설치 명령을 다시 실행합니다. |
| Claude Code를 찾을 수 없다고 나옵니다. | Claude Code를 설치하거나, Codex를 쓴다면 `--provider codex`를 붙입니다. |
| 로그인이 필요하다고 나옵니다. | `claude auth login` 또는 `codex login`을 실행합니다. |
| 두 세션이 모두 감지됐다고 나옵니다. | 명령에 `--provider claude` 또는 `--provider codex`를 붙입니다. |

</details>

<details>
<summary>삭제</summary>

```sh
uv tool uninstall slide-slop text-slop web-slop
```

함께 설치된 uv는 남습니다. 필요 없으면 [uv 삭제 방법](https://docs.astral.sh/uv/getting-started/installation/#uninstallation)을 따르세요.

</details>

## 라이선스

[AGPL-3.0](LICENSE)
