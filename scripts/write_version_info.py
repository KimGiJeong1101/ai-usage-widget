"""Windows exe에 넣을 파일 정보(PyInstaller --version-file)를 만든다.

exe 파일 이름은 기존 사용자 호환 때문에 ClaudeUsageWidget.exe로 남겨 두지만,
파일 설명이 비어 있으면 Windows가 알림·작업 관리자에 파일 이름을 그대로 보여준다.
그래서 이름 대신 보일 "AI Usage Widget"을 파일 정보로 넣는다.

사용법: python scripts/write_version_info.py 0.6.2 version_info.txt
"""

import sys

NAME = "AI Usage Widget"


def main(version: str, out: str) -> None:
    numbers = [int(part) for part in version.split(".")]
    # Windows 파일 버전은 숫자 4개로 채운다(0.6.2 -> 0.6.2.0).
    numbers = tuple((numbers + [0, 0, 0, 0])[:4])
    text = f"""VSVersionInfo(
  ffi=FixedFileInfo(filevers={numbers}, prodvers={numbers}),
  kids=[
    StringFileInfo([StringTable('040904B0', [
      StringStruct('FileDescription', '{NAME}'),
      StringStruct('ProductName', '{NAME}'),
      StringStruct('FileVersion', '{version}'),
      StringStruct('ProductVersion', '{version}'),
      StringStruct('OriginalFilename', 'ClaudeUsageWidget.exe'),
    ])]),
    VarFileInfo([VarStruct('Translation', [1033, 1200])]),
  ],
)
"""
    with open(out, "w", encoding="utf-8") as file:
        file.write(text)


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
