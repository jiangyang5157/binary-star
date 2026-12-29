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


def test_scan_json_dir_deep_copy_inode_oserror_lru_and_mega_dir(tmp_path, monkeypatch):
    store_io.clear_json_dir_cache()
    d = tmp_path / "dir_a"
    d.mkdir()
    p = d / "x.json"
    store_io.write_json(p, {"nested": {"k": [1, 2]}, "v": "orig"})

    rows = store_io.scan_json_dir(d)
    assert rows[0][1]["nested"]["k"] == [1, 2]
    # Mutating nested dict/list must NOT pollute cached entry
    rows[0][1]["nested"]["k"].append(999)
    rows[0][1]["nested"]["extra"] = True
    rows2 = store_io.scan_json_dir(d)
    assert rows2[0][1]["nested"] == {"k": [1, 2]}

    # Inode change with identical size and identical mtime_ns MUST still re-parse
    st_orig = p.stat()
    tmp_rep = d / "x.tmp"
    tmp_rep.write_text(p.read_text(encoding="utf-8").replace("orig", "newv"), encoding="utf-8")
    assert tmp_rep.stat().st_size == st_orig.st_size
    os.utime(tmp_rep, ns=(st_orig.st_atime_ns, st_orig.st_mtime_ns))
    os.replace(tmp_rep, p)
    assert p.stat().st_ino != st_orig.st_ino
    assert p.stat().st_mtime_ns == st_orig.st_mtime_ns
    assert p.stat().st_size == st_orig.st_size
    rows3 = store_io.scan_json_dir(d)
    assert rows3[0][1]["v"] == "newv"

    # OSError during scandir pops dir_key from cache
    dir_key = str(d.resolve())
    assert dir_key in store_io._JSON_DIR_CACHE
    real_scandir = os.scandir

    def boom_scandir(path):
        raise OSError("simulated scandir error")

    monkeypatch.setattr(os, "scandir", boom_scandir)
    assert store_io.scan_json_dir(d) == []
    assert dir_key not in store_io._JSON_DIR_CACHE
    monkeypatch.setattr(os, "scandir", real_scandir)

    # Mega-directory skip (> _JSON_DIR_MAX_FILES_PER_DIR)
    monkeypatch.setattr(store_io, "_JSON_DIR_MAX_FILES_PER_DIR", 3)
    mega = tmp_path / "mega"
    mega.mkdir()
    for i in range(4):
        store_io.write_json(mega / f"{i}.json", {"i": i})
    res_mega = store_io.scan_json_dir(mega)
    assert len(res_mega) == 4
    assert str(mega.resolve()) not in store_io._JSON_DIR_CACHE

    # LRU eviction across dirs when total cached files > _JSON_DIR_MAX_TOTAL_FILES
    monkeypatch.setattr(store_io, "_JSON_DIR_MAX_FILES_PER_DIR", 10)
    monkeypatch.setattr(store_io, "_JSON_DIR_MAX_TOTAL_FILES", 4)
    store_io.clear_json_dir_cache()
    d1, d2, d3 = tmp_path / "lru1", tmp_path / "lru2", tmp_path / "lru3"
    for idx, sub in enumerate((d1, d2, d3)):
        sub.mkdir()
        for j in range(2):
            store_io.write_json(sub / f"f{j}.json", {"d": idx, "j": j})
    store_io.scan_json_dir(d1)
    store_io.scan_json_dir(d2)
    assert str(d1.resolve()) in store_io._JSON_DIR_CACHE
    assert str(d2.resolve()) in store_io._JSON_DIR_CACHE
    # Touching d1 makes d2 the least-recently-used
    store_io.scan_json_dir(d1)
    store_io.scan_json_dir(d3)
    assert str(d3.resolve()) in store_io._JSON_DIR_CACHE
    assert str(d1.resolve()) in store_io._JSON_DIR_CACHE
    assert str(d2.resolve()) not in store_io._JSON_DIR_CACHE
    store_io.clear_json_dir_cache()


def test_scan_json_dir_concurrent_older_scan_does_not_clobber_newer_scan(tmp_path, monkeypatch):
    import threading

    store_io.clear_json_dir_cache()
    d = tmp_path / "race"
    d.mkdir()
    store_io.write_json(d / "a.json", {"id": "a"})

    real_read = store_io.read_json
    a_entered = threading.Event()
    a_release = threading.Event()
    call_count = {"a": 0}

    def slow_first_read(path: Path, default=None):
        if Path(path).name == "a.json":
            call_count["a"] += 1
            if call_count["a"] == 1:
                a_entered.set()
                a_release.wait(timeout=5)
        return real_read(path, default=default)

    monkeypatch.setattr(store_io, "read_json", slow_first_read)

    res_a: list = []

    def worker_a():
        res_a.extend(store_io.scan_json_dir(d))

    t = threading.Thread(target=worker_a)
    t.start()
    assert a_entered.wait(timeout=5)

    # While Thread A is mid-parse on {a.json}, b.json is added and Thread B completes a newer scan
    store_io.write_json(d / "b.json", {"id": "b"})
    res_b = store_io.scan_json_dir(d)
    assert [n for n, _ in res_b] == ["a.json", "b.json"]

    # Now let Thread A finish; it must NOT clobber b.json out of _JSON_DIR_CACHE
    a_release.set()
    t.join(timeout=5)
    assert [n for n, _ in res_a] == ["a.json"]

    cached_names = sorted(store_io._JSON_DIR_CACHE[str(d.resolve())].keys())
    assert cached_names == ["a.json", "b.json"]
    store_io.clear_json_dir_cache()
