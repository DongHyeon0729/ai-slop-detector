# AI 슬롭 탐지 도구

발표 자료와 글에서 AI가 자주 쓰는 디자인이나 표현을 찾아 위치와 이유를 알려 줍니다. 사람이 만든 자료도 표시될 수 있으므로 결과만으로 작성자를 판단할 수 없습니다.

| 도구 | 검사 대상 | Claude로 보내는 내용 |
| --- | --- | --- |
| [slide-slop](slide-slop/) | 슬라이드의 배치, 도형, 여백 등 | 각 슬라이드의 이미지와 전체 미리보기. PPTX의 숨긴 슬라이드도 포함합니다. |
| [text-slop](text-slop/) | 반복, 과장, 모호한 표현 등 | 문서에서 읽은 글. PPTX의 발표자 노트도 포함합니다. |

**외부로 보낼 수 없는 문서는 `text-slop --quick`으로만 검사하세요.** 이 모드는 Claude를 호출하지 않고 기호, 대화 흔적, 반복되는 표현 등을 찾습니다. 디자인 검사에는 이 모드가 없습니다.

## Mac에 설치하기

[uv](https://docs.astral.sh/uv/)를 설치한 뒤 이 저장소의 최상위 폴더에서 필요한 도구만 설치하세요.

```sh
uv tool install --python 3.12 --editable ./slide-slop
uv tool install --python 3.12 --editable './text-slop[ocr]'
```

기본 검사에는 Claude Code가 필요합니다. 각자 자신의 계정으로 로그인하세요. 검사할 때 해당 계정의 사용량이 차감됩니다.

PDF 이외의 발표 자료를 디자인 검사에 사용하거나 PPT, DOC 등 구형 문서에서 글을 읽으려면 LibreOffice가 필요합니다.

## 검사하기

```sh
slide-slop 발표자료.pdf
slide-slop-show
text-slop 보고서.docx
text-slop --quick 초안.txt
```

검사 결과는 원본 옆에 저장됩니다. `slide-slop-show`는 마지막 디자인 검사 결과를 브라우저로 엽니다.

## 다른 사람과 공유하기

도구만 공유할 때는 GitHub에서 내려받은 ZIP 파일을 전달하세요. 작업 폴더에는 개인 설정, 검사한 문서와 보고서가 남아 있을 수 있습니다.

결과를 공유할 때는 원문과 그림을 먼저 확인하세요. 디자인 보고서의 `화면.html`에는 슬라이드 이미지가 들어 있습니다. 텍스트 보고서의 `report.md`와 `report.json`에는 원문 인용이 들어 있습니다.
