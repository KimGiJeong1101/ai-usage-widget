"""프로그램 시작 시 잠금과 데이터 경로를 선택하기 전에 실행 환경을 정한다."""

import argparse
import sys

dev = False
preview = False
service = "claude"
# 정식 빌드는 Codex App Server를 Windows용만 함께 넣는다. macOS는 아직 준비 중이다.
official_codex = sys.platform == "win32"


def configure(args=None) -> None:
    global dev, service
    service = "claude"
    parser = argparse.ArgumentParser(allow_abbrev=False)
    parser.add_argument("--dev", action="store_true", help="개발용 데이터와 실행 설정 사용")
    dev = parser.parse_args(args).dev


def multi_service() -> bool:
    return dev or preview or official_codex


def app_name() -> str:
    if preview:
        return "ClaudeUsageWidgetPreview"
    return "ClaudeUsageWidgetDev" if dev else "ClaudeUsageWidget"
