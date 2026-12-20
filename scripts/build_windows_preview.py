"""공식 App Server v0.178.0을 포함한 Windows x64 로컬 검증본만 만든다."""

import argparse
import hashlib
import os
import subprocess
import sys
import uuid
import xml.etree.ElementTree as ET
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile

ROOT = Path(__file__).resolve().parents[1]
WORK = ROOT / "build" / "preview-work"
OUT = ROOT / "build" / "preview-win"
SERVER = ROOT / "build/codex-probe-01780/codex-app-server-x86_64-pc-windows-msvc.exe"
NOTICES = ROOT / "build/package-notices"
HASHES = {
    SERVER.with_suffix(".exe.zip"): "ef68bf53e24a2dbc3c8b3c144b3da03f1c670695d7777bed8cf5cb41ce18df2a",
    SERVER: "688b4328e649dd6885f31b16161bde27a26e0a58f4a992d0a696962c2b526c99",
    NOTICES / "LICENSE": "d17f227e4df5da1600391338865ce0f3055211760a36688f816941d58232d8dc",
    NOTICES / "NOTICE": "9d71575ecfd9a843fc1677b0efb08053c6ba9fd686a0de1a6f5382fd3c220915",
}


def verify(path, expected):
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    if digest.hexdigest() != expected:
        raise ValueError(f"SHA-256 불일치: {path.name}")


def preview_installer():
    # 원본 설치 제품과 업그레이드 관계가 생기지 않도록 등록 정보도 분리한다.
    ns = "http://wixtoolset.org/schemas/v4/wxs"
    ET.register_namespace("", ns)
    ET.register_namespace("ui", ns + "/ui")
    tree = ET.parse(ROOT / "installer/ClaudeUsageWidget.wxs")
    package = tree.find("{*}Package")
    key = uuid.UUID("5c92f7ad-51d2-4c35-8239-817bb9a6dc6c")
    package.set("UpgradeCode", str(key))
    for item in package.findall("{*}Component"):
        item.set("Guid", str(uuid.uuid5(key, item.get("Id"))))
    for item in package.iter():
        if item.get("Name") == "AI Usage Widget":
            item.set("Name", "AI Usage Widget Preview")
        if item.get("Id") == "INSTALLFOLDER":
            item.set("Name", "ClaudeUsageWidgetPreview")
    for item in package.findall(".//{*}RegistryValue"):
        item.set("Key", r"Software\ClaudeUsageWidgetPreview")
    path = WORK / "Preview.wxs"
    tree.write(path, encoding="utf-8", xml_declaration=True)
    return path


def build(extension):
    os.chdir(ROOT)
    sys.path.insert(0, str(ROOT))
    from usage_widget import __version__

    for path, expected in HASHES.items():
        verify(path, expected)
    if not subprocess.check_output(["wix", "--version"], text=True).startswith("5."):
        raise RuntimeError("WiX 5가 필요합니다.")
    WORK.mkdir(parents=True, exist_ok=True)
    OUT.mkdir(parents=True, exist_ok=True)
    exe = OUT / "ClaudeUsageWidget.exe"
    subprocess.run([
        sys.executable, "-m", "PyInstaller", "--onefile", "--windowed", "--log-level", "WARN",
        "--distpath", OUT, "--workpath", WORK, "--specpath", WORK, "--name", exe.stem,
        "--icon", ROOT / "installer/icon/ClaudeUsageWidget.ico",
        "--add-data", f"{ROOT / 'usage_widget/assets'};usage_widget/assets",
        "--add-binary", f"{SERVER};codex", "--add-data", f"{NOTICES / 'LICENSE'};codex",
        "--add-data", f"{NOTICES / 'NOTICE'};codex", ROOT / "run_preview.py",
    ], check=True)
    with ZipFile(OUT / "AIUsageWidget-win.zip", "w", ZIP_DEFLATED) as archive:
        archive.write(exe, exe.name)
        for name in ("LICENSE", "NOTICE"):
            archive.write(NOTICES / name, f"third-party-licenses/codex/{name}")
    subprocess.run([
        "wix", "build", preview_installer(), "-d", f"SourceExe={exe}",
        "-d", f"ProductVersion={__version__}", "-arch", "x64", "-ext", extension,
        "-intermediateFolder", WORK / "wix", "-o", OUT / "AIUsageWidget.msi",
    ], check=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--extension", default="WixToolset.UI.wixext")
    build(parser.parse_args().extension)
