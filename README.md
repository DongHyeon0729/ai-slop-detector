# AI 슬롭 탐지 도구

발표 자료와 글에서 AI가 자주 쓰는 디자인이나 표현을 찾아 위치와 이유를 알려 줍니다. 결과만으로 누가 작성했는지 판단할 수는 없습니다.

| 검사 | 찾는 예 | AI 서비스에 보내는 내용 |
| --- | --- | --- |
| [디자인](slide-slop/README.md) | 반복되는 상자 배치, 불필요한 장식 | 전체 미리보기와 각 슬라이드 이미지. 숨긴 슬라이드도 포함합니다. |
| [텍스트 전체 검사](text-slop/README.md) | 같은 말 반복, 과장, 모호한 표현 | 문서에서 읽은 글. PPTX의 발표자 노트도 포함합니다. |
| 텍스트 간편 검사 | AI 대화 흔적, 기호, 반복되는 문장 형식 | 보내지 않습니다. |

**외부로 보낼 수 없는 자료에는 텍스트 간편 검사만 사용하세요.**

## 1. Mac에 설치하기

**처음 한 번만** 터미널에서 [uv](https://docs.astral.sh/uv/getting-started/installation/)를 설치하세요. 이미 설치했다면 다음 단계로 넘어가세요.

```sh
curl -LsSf https://astral.sh/uv/install.sh | sh
```

1. 받은 ZIP 파일의 압축을 풉니다.
2. 새 터미널 창에서 `cd`를 입력하고 한 칸 띄웁니다.
3. `slide-slop`, `text-slop`, `shared`가 함께 들어 있는 폴더를 터미널로 끌어놓고 Enter를 누릅니다.
4. 아래 두 줄을 실행합니다. 디자인만 필요하면 첫 줄, 텍스트만 필요하면 둘째 줄만 실행하세요.

```sh
uv tool install --python 3.12 ./slide-slop
uv tool install --python 3.12 './text-slop[ocr]'
```

이전 버전을 설치했다면 새 ZIP을 푼 폴더에서 첫 줄 끝에 `--reinstall-package slide-slop`을, 둘째 줄 끝에 `--reinstall-package text-slop`을 붙여 실행하세요.

텍스트 도구를 설치했다면 이 안내문으로 바로 시험할 수 있습니다. AI 서비스에 로그인할 필요가 없습니다.

```sh
text-slop --quick README.md
```

검사 건수와 보고서 위치가 나오면 성공입니다. `text-slop`이나 `slide-slop`을 찾을 수 없다고 나오면 [`uv tool update-shell`](https://docs.astral.sh/uv/concepts/tools/#tool-executables)을 실행하고 새 터미널 창을 여세요.

## 2. 내 파일 검사하기

설치 후에는 어느 폴더에서나 검사할 수 있습니다. 아래 예시에서 파일명 앞까지 입력한 뒤 **한 칸 띄우고 파일을 터미널로 끌어놓으세요.** Enter를 누르면 검사가 시작됩니다.

### 텍스트 간편 검사

```sh
text-slop --quick "보고서 초안.docx"
```

### 디자인 검사와 텍스트 전체 검사

검사를 실행하는 곳에 따라 서비스가 정해집니다. 사용할 서비스에만 로그인하세요.

| 실행하는 곳 | 사용하는 서비스 | 모델과 추론 강도 |
| --- | --- | --- |
| Claude Code 대화에서 실행 | [Claude Code](https://code.claude.com/docs/ko/quickstart) | 현재 대화의 설정 |
| Codex 대화에서 실행 | [Codex CLI](https://developers.openai.com/codex/cli/) | 현재 대화의 설정 |
| 일반 터미널 | Claude Code | 본인이 저장한 Claude 기본값 |

Claude Code는 `claude auth login`으로, Codex CLI는 `codex login`으로 로그인하세요. 검사는 해당 계정의 사용량에 포함됩니다.

**현재 대화의 설정을 쓰려면** 아래 검사 명령을 Claude Code나 Codex 대화창에 붙여 넣고 실행해 달라고 요청하세요. 직접 터미널에 입력하면 Claude 기본값을 사용합니다.

**디자인 검사**는 첫 줄을 실행하면 시작합니다. 검사가 끝나면 둘째 줄을 실행해 브라우저에서 결과를 확인하세요.

```sh
slide-slop "발표 자료.pdf"
slide-slop-show
```

**텍스트 전체 검사**는 문맥을 읽고 반복이나 과장까지 찾습니다.

```sh
text-slop "보고서 초안.docx"
```

발표 자료는 디자인을 볼 때 PDF를, 글을 볼 때 원본 PPTX를 권장합니다. PPTX를 디자인 검사에 쓰려면 [LibreOffice](https://www.libreoffice.org/download/download-libreoffice/)도 필요합니다.

## 3. 결과 확인하기

원본 파일 옆에 검사 결과 폴더가 생깁니다. 원본은 바뀌지 않습니다.

| 검사 | 결과 폴더 예시 | 열어 볼 파일 |
| --- | --- | --- |
| 디자인 | `발표 자료.pdf 디자인 슬롭` | `화면.html`에서 위치 확인, `보고서.md`에서 설명 확인 |
| 텍스트 | `보고서 초안.docx 텍스트 슬롭` | `report.md`에서 원문과 지적 이유 확인 |

도구만 공유할 때는 원래 받은 ZIP이나 GitHub에서 새로 내려받은 ZIP을 전달하세요. 결과 파일에는 슬라이드 이미지나 원문 인용이 들어 있습니다.

## 모델과 추론 강도 바꾸기

검사를 시작할 때 서비스, 모델, 추론 강도가 표시됩니다. 이번 검사에서만 바꾸려면 두 도구 모두 `--provider`, `--model`, `--effort` 중 원하는 옵션을 붙이세요.

```sh
slide-slop --provider claude --model sonnet --effort high "발표 자료.pdf"
text-slop --provider codex --effort high "보고서 초안.docx"
```

- 직접 지정한 값이 우선합니다. 지정하지 않은 항목은 현재 세션에서 확인하고, 확인할 수 없으면 해당 서비스의 기본값을 사용합니다.
- 두 세션이 함께 감지되면 검사를 시작하지 않습니다. `--provider claude` 또는 `--provider codex`를 지정하세요. 오류가 나도 다른 서비스로 문서를 보내지 않습니다.
- 세션 설정은 환경 변수와 해당 세션의 로컬 기록에서 확인합니다. 기존 대화 내용은 검사 요청에 넣지 않습니다. `--quick`은 세션을 확인하지 않고 AI도 호출하지 않습니다.
