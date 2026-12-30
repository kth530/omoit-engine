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
    ("items", lambda d: d["items"][0].update(parent="없는 옷")),
    ("items", lambda d: d["items"][0].update(parent=d["items"][-1]["name"])),
    ("outfits", lambda d: d["pairs"][0].update(top="없는 옷")),
    ("outfits", lambda d: d["pairs"][0].update(grade="없는 등급")),
    ("outfits", lambda d: d["exclusions"].append(["없는 옷", "상의-A"])),
])
def test_unknown_names_stop(tmp_path, name, change):
    with pytest.raises(TableError):
        load(_broken(tmp_path, name, change))


def test_child_inherits_pairs_and_exclusions(tables):
    """세부 아이템은 원래 아이템의 조합과 같이 못 입는 쌍을 물려받는다."""
    children = [i for i in tables.items.values() if i.parent]
    assert children
    listed = {(r["top"], r["bottom"]): r for r in tables.pairs}
    assert len(listed) == len(tables.pairs) == len({r["id"] for r in tables.pairs})
    for child in children:
        for row in [r for r in tables.pairs if child.parent in (r["top"], r["bottom"])]:
            names = tuple(child.name if n == child.parent else n for n in (row["top"], row["bottom"]))
            assert listed[names]["grade"] == row["grade"]
        for pair in [p for p in tables.exclusions if child.parent in p]:
            assert pair - {child.parent} | {child.name} in tables.exclusions


def test_written_pair_beats_inherited(tmp_path):
    """직접 적은 조합이 있으면 물려받지 않는다."""
    def write(data):
        row = next(r for r in data["pairs"] if r["top"] == "상의-C")
        data["pairs"].append({**row, "id": "P90", "top": "상의-C 세부"})

    tables = load(_broken(tmp_path, "outfits", write))
    written = next(r for r in tables.pairs if r["id"] == "P90")
    same = [r for r in tables.pairs if (r["top"], r["bottom"]) == (written["top"], written["bottom"])]
    assert same == [written]
