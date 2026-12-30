import json
import os
import subprocess
import sys

import pytest

CLAUDE = """#!{python}
import json, os, sys
arguments = sys.argv[1:]
assert arguments[arguments.index("--tools") + 1] == ""
schema = json.loads(arguments[arguments.index("--json-schema") + 1])
prompt = sys.stdin.read()
reply = json.loads(os.environ["REPLY"]) if "REPLY" in os.environ else None
if reply is None:
    if "findings" in schema["properties"]:
        kinds = schema["properties"]["findings"]["items"]["properties"]["kind"]["enum"]
        places = [{{"unit": 1, "quote": "혁신적인 결과"}}]
        found = [{{"kind": "inflated", "places": places, "reason": "이유이다."}}] if "inflated" in kinds else []
        answer = {{"genre_and_reader": "", "findings": found}}
    else:
        answer = {{"marks": [{{"id": 0, "refutation": "", "kind": "inflated", "grade": 2, "reason": "근거가 없다."}}]}}
    reply = {{"type": "result", "subtype": "success", "is_error": False, "structured_output": answer}}
print(json.dumps(reply))
"""


@pytest.fixture
def run(tmp_path):
    folder = tmp_path / "bin"
    folder.mkdir()

    def go(*arguments, claude=True, **variables):
        if claude:
            (folder / "claude").write_text(CLAUDE.format(python=sys.executable))
            (folder / "claude").chmod(0o755)
        env = {**os.environ, "PATH": str(folder), **variables}
        command = [sys.executable, "-m", "text_slop.cli", *map(str, arguments)]
        return subprocess.run(command, capture_output=True, text=True, env=env, check=False)

    return go


@pytest.fixture
def report(tmp_path):
    path = tmp_path / "보고서.md"
    path.write_text("# 결과\n\n우리는 혁신적인 결과를 얻었다.\n", encoding="utf-8")
    return path


def test_the_report_is_written_next_to_the_file(run, report):
    done = run(report)

    folder = report.parent / "보고서.md 텍스트 슬롭"
    assert done.returncode == 0, done.stderr
    assert "확실 1건, 의심 0건" in done.stdout
    assert str(folder / "report.md") in done.stdout
    assert "우리는 **혁신적인 결과를** 얻었다." in (folder / "report.md").read_text(encoding="utf-8")
    assert json.loads((folder / "report.json").read_text(encoding="utf-8"))["findings"][0]["kind"] == "inflated"


def test_quick_does_not_need_claude(run, report, tmp_path):
    done = run("--quick", "-o", tmp_path / "out", report, claude=False)

    assert done.returncode == 0, done.stderr
    assert (tmp_path / "out" / "보고서.md 텍스트 슬롭" / "report.md").exists()


@pytest.mark.parametrize(
    ("reply", "message"),
    [
        ({"type": "result", "is_error": True, "result": "Not logged in · Please run /login"}, "로그인이 필요합니다"),
        ({"type": "result", "is_error": True, "result": "You've hit your usage limit"}, "사용 한도"),
    ],
)
def test_claude_troubles_are_told_in_korean_and_leave_no_report(run, report, reply, message):
    done = run(report, REPLY=json.dumps(reply))

    assert done.returncode == 1
    assert message in done.stderr
    assert not (report.parent / "보고서.md 텍스트 슬롭").exists()


def test_missing_claude_is_explained(run, report):
    done = run(report, claude=False)

    assert done.returncode == 1
    assert "Claude Code를 찾을 수 없습니다" in done.stderr


def test_one_bad_file_does_not_stop_the_others(run, report, tmp_path):
    done = run(tmp_path / "없는 파일.pptx", tmp_path / "그림.png", report)

    assert done.returncode == 1
    assert "없는 파일.pptx: 파일을 찾을 수 없습니다" in done.stderr
    assert "그림.png: .png 파일은 지원하지 않습니다" in done.stderr
    assert (report.parent / "보고서.md 텍스트 슬롭" / "report.md").exists()


def test_files_of_one_name_get_a_report_each(run, tmp_path):
    for name in ("a", "b"):
        (tmp_path / name).mkdir()
        (tmp_path / name / "보고서.md").write_text(f"담당: [담당자 입력] {name}\n", encoding="utf-8")

    run("--quick", "-o", tmp_path / "out", tmp_path / "a/보고서.md", tmp_path / "b/보고서.md", claude=False)

    reports = sorted((tmp_path / "out").glob("*/report.md"))
    assert [name in r.read_text(encoding="utf-8") for name, r in zip("ab", reports, strict=True)] == [True, True]


def test_nothing_is_left_behind(run, report, tmp_path):
    (tmp_path / "temporary").mkdir()

    done = run(report, TMPDIR=str(tmp_path / "temporary"))

    assert done.returncode == 0, done.stderr
    assert list((tmp_path / "temporary").iterdir()) == []
