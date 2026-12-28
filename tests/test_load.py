"""표 읽기 — 이름이 어긋난 표는 멈춰야 한다."""

import json
import shutil

import pytest

from engine import config
from engine.load import TableError, load


def _broken(tmp_path, name, change):
    """샘플 표를 복사해 JSON 하나만 고친 폴더."""
    folder = tmp_path / "data"
    shutil.copytree(config.DATA_DIR, folder)
    path = folder / f"{name}.json"
    data = json.loads(path.read_text(encoding="utf-8"))
    change(data)
    path.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    return folder


def test_sample_tables_load(tables):
    assert tables.items and tables.pairs and tables.bands


@pytest.mark.parametrize("name, change", [
    ("items", lambda d: d["items"][0]["colors"].append("없는 색")),
    ("items", lambda d: d["items"][0]["styles"].append("없는 스타일")),
    ("items", lambda d: d["items"][0].update(slot="없는 칸")),
    ("items", lambda d: d["items"][0].update(warm_twin="없는 옷")),
    ("outfits", lambda d: d["pairs"][0].update(top="없는 옷")),
    ("outfits", lambda d: d["pairs"][0].update(grade="없는 등급")),
    ("outfits", lambda d: d["exclusions"].append(["없는 옷", "상의-A"])),
])
def test_unknown_names_stop(tmp_path, name, change):
    with pytest.raises(TableError):
        load(_broken(tmp_path, name, change))
