"""로컬 패키지 검증이 잘못된 입력과 실사용 설치 식별자를 거부하는지 확인한다."""

import xml.etree.ElementTree as ET

import pytest

from scripts import build_windows_preview as preview


def test_wrong_checksum_stops_build(tmp_path):
    path = tmp_path / "server"
    path.write_bytes(b"damaged")
    with pytest.raises(ValueError, match="SHA-256"):
        preview.verify(path, preview.HASHES[preview.SERVER])


def test_preview_installer_is_separate(tmp_path, monkeypatch):
    monkeypatch.setattr(preview, "WORK", tmp_path)
    original = ET.parse(preview.ROOT / "installer/ClaudeUsageWidget.wxs")
    result = ET.parse(preview.preview_installer())
    # 레지스트리 값의 이름은 키 경로 안에서만 고유하다.
    def identifiers(tree, field):
        return {(item.get("Key"), item.get(field)) for item in tree.iter() if item.get(field)}

    for field in ("UpgradeCode", "Guid", "Key", "Name"):
        assert identifiers(result, field)
        assert identifiers(result, field).isdisjoint(identifiers(original, field))
    assert result.find(".//{*}File").get("Source") == "$(SourceExe)"
