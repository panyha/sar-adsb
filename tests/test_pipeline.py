import io
import gzip
import json
import sys
import tarfile
from pathlib import Path

import pandas as pd
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

import bronze
import checks
import gold
import silver
from reference import load_frozen

DAY = 1796083200  # 2026-12-01 00:00 UTC


def point(seconds, lat=18.8, lon=98.9, alt=5000):
    return [seconds, lat, lon, alt, 200, 90, 0, 0, None, "adsb_icao", alt]


def make_trace(icao="abc123", points=None, **extra):
    return {"icao": icao, "timestamp": DAY, "trace": points or [point(0), point(10), point(200)], **extra}


def make_tar(traces):
    buffer = io.BytesIO()
    with tarfile.open(fileobj=buffer, mode="w") as tar:
        for t in traces:
            body = gzip.compress(json.dumps(t).encode())
            info = tarfile.TarInfo(f"./traces/{t['icao'][-2:]}/trace_full_{t['icao']}.json")
            info.size = len(body)
            tar.addfile(info, io.BytesIO(body))
    return buffer.getvalue()


def test_frozen_has_12_cases_with_dates():
    cases = load_frozen()
    assert len(cases) == 12
    assert cases["event_date"].notna().all() and cases["registration"].notna().all()


def test_bronze_keeps_only_region(tmp_path):
    data = make_tar([make_trace(), make_trace("far001", [point(0, lat=40.0, lon=-100.0)])])
    stats = bronze.filter_tar(io.BytesIO(data), tmp_path / "a.gz", "north_th")
    assert stats == {"seen": 2, "kept": 1, "bad": 0}


class FakeResponse:
    """แกล้งเป็นเว็บที่บอกขนาดไฟล์ไว้ แต่ส่งมาไม่ครบ"""

    def __init__(self, data, promised):
        self.raw = io.BytesIO(data)
        self.headers = {"Content-Length": str(promised)}

    def raise_for_status(self):
        pass

    def close(self):
        pass


def test_reader_joins_parts(monkeypatch):
    files = {"a": b"hello ", "b": b"world"}
    monkeypatch.setattr(bronze.requests, "get", lambda url, **k: FakeResponse(files[url], len(files[url])))
    assert bronze.PartsReader(["a", "b"]).read(100) == b"hello world"


def test_reader_detects_cut_file(monkeypatch):
    monkeypatch.setattr(bronze.requests, "get", lambda url, **k: FakeResponse(b"half", 8))
    with pytest.raises(ConnectionError):
        bronze.PartsReader(["a"]).read(100)


def test_silver_same_hash_twice(tmp_path):
    path = tmp_path / "a.gz"
    bronze.filter_tar(io.BytesIO(make_tar([make_trace("bbb222"), make_trace()])), path, "north_th")
    first, second = silver.build(path, "north_th"), silver.build(path, "north_th")
    assert silver.content_hash(first) == silver.content_hash(second)
    assert checks.check_silver(first)[0] == []


def test_gap_found(tmp_path):
    path = tmp_path / "a.gz"
    bronze.filter_tar(io.BytesIO(make_tar([make_trace()])), path, "north_th")
    gaps = gold.find_gaps(silver.build(path, "north_th"), "2026-12-01")
    assert gaps["gap_seconds"].dropna().tolist() == [190.0]   # หายจากวินาทีที่ 10 ถึง 200
    assert gaps["reappeared"].tolist() == [True, False]


def test_bad_coordinates_blocked(tmp_path):
    path = tmp_path / "a.gz"
    bronze.filter_tar(io.BytesIO(make_tar([make_trace()])), path, "north_th")
    df = silver.build(path, "north_th")
    df.loc[0, "lat"] = 123
    assert checks.check_silver(df)[0]


def test_leakage_blocked():
    bad = pd.DataFrame({"registration": ["N2764Q"], "timestamp": ["2024-08-09T12:00:00Z"]})
    good = pd.DataFrame({"registration": ["N2764Q"], "timestamp": ["2024-08-20T12:00:00Z"]})
    assert checks.check_no_leakage(bad)
    assert checks.check_no_leakage(good) == []