#!/bin/sh
set -eu

# Everything is inside main so that a truncated download runs nothing.
main() {
    tmp=$(mktemp -d)
    trap cleanup EXIT
    trap 'exit 1' HUP INT TERM

    if ! command -v uv >/dev/null 2>&1; then
        echo "설치 도구 uv를 먼저 설치합니다."
        curl -LsSf https://astral.sh/uv/install.sh -o "$tmp/uv.sh"
        UV_INSTALL_DIR="$HOME/.local/bin" sh "$tmp/uv.sh"
        PATH="$HOME/.local/bin:$PATH"
    fi

    echo "검사 도구를 설치합니다. 몇 분 걸릴 수 있습니다."
    archive=${1:-}
    if [ -z "$archive" ]; then
        archive=$tmp/main.tar.gz
        curl -LsSf https://github.com/DongHyeon0729/ai-slop-detector/archive/refs/heads/main.tar.gz -o "$archive"
    fi
    mkdir "$tmp/src"
    tar -xzf "$archive" -C "$tmp/src" --strip-components 1

    install_tool slide-slop "$tmp/src/slide-slop"
    install_tool text-slop "$tmp/src/text-slop[ocr]"
    install_tool web-slop "$tmp/src/web-slop"

    # Fails when the profile is already set up but this window has not reloaded it.
    uv tool update-shell >/dev/null 2>&1 || true

    echo
    echo "설치를 마쳤습니다. 새 터미널 창을 열어 주세요."
    echo "로그인 없이 바로 검사해 보려면 text-slop --quick 을 입력하고 한 칸 띄운 뒤,"
    echo "파일을 터미널로 끌어놓고 Enter를 누르세요."
}

# Managed Python only: probing /usr/bin/python3 can open the Xcode tools installer.
# The version stays the same between releases, so force a rebuild.
# PyMuPDF dropped Intel wheels, and compiling it needs Xcode. An older release still has them.
install_tool() {
    uv tool install --python 3.12 --python-preference only-managed --no-build-package pymupdf --reinstall-package "$1" "$2"
}

cleanup() {
    status=$?
    rm -rf "$tmp"
    [ "$status" -eq 0 ] || echo "설치하지 못했습니다. 인터넷 연결을 확인하고 다시 실행해 주세요. 계속 실패하면 위에 표시된 내용을 알려 주세요." >&2
}

main "$@"
