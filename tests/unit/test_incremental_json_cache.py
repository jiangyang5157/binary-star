"""Unit tests for incremental (mtime_ns, size) JSON directory caching."""
from __future__ import annotations

import os
from pathlib import Path

from src.store import io as store_io


def test_scan_json_dir_incremental_add_modify_delete_and_isolation(tmp_path, monkeypatch):
    d = tmp_path / "runs"
    d.mkdir()
    store_io.clear_json_dir_cache(d)

    p1 = d / "a.json"
    p2 = d / "b.json"
    store_io.write_json(p1, {"id": "a", "v": 1})
    store_io.write_json(p2, {"id": "b", "v": 2})

    parse_calls: list[str] = []
    real_read = store_io.read_json

    def spy_read(path: Path, default=None):
        parse_calls.append(Path(path).name)
        return real_read(path, default=default)

    monkeypatch.setattr(store_io, "read_json", spy_read)

    # 1. Cold scan parses both files
    rows = store_io.scan_json_dir(d)
    assert [n for n, _ in rows] == ["a.json", "b.json"]
    assert sorted(parse_calls) == ["a.json", "b.json"]

    # Mutating a returned dict must NOT pollute cached objects
    rows[0][1]["_file"] = "mutated"
    rows[0][1]["v"] = 999

    # 2. Warm scan does ZERO disk parses and returns clean copies
    parse_calls.clear()
    rows2 = store_io.scan_json_dir(d)
    assert parse_calls == []
    assert rows2[0][1] == {"id": "a", "v": 1}

    # 3. Incremental add parses ONLY the new file
    p3 = d / "c.json"
    store_io.write_json(p3, {"id": "c", "v": 3})
    rows3 = store_io.scan_json_dir(d)
    assert parse_calls == ["c.json"]
    assert [r["id"] for _, r in rows3] == ["a", "b", "c"]

    # 4. Modifying one file re-parses ONLY that file
    parse_calls.clear()
    store_io.write_json(p2, {"id": "b", "v": 200, "extra": "changed"})
    st = p2.stat()
    os.utime(p2, ns=(st.st_atime_ns, st.st_mtime_ns + 1_000_000))
    rows4 = store_io.scan_json_dir(d)
    assert parse_calls == ["b.json"]
    assert dict(rows4)["b.json"]["v"] == 200

    # 5. Deleting a file evicts it with zero parses
    parse_calls.clear()
    p1.unlink()
    rows5 = store_io.scan_json_dir(d)
    assert parse_calls == []
    assert [n for n, _ in rows5] == ["b.json", "c.json"]

    # 6. Missing directory returns empty safely
    assert store_io.scan_json_dir(tmp_path / "does_not_exist") == []
