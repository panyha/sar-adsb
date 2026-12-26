import gzip
import json
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, "src")
import gold
import silver

DEC_1 = 1796083200  # 2026-12-01 00:00 UTC เป็นวินาที


def point(second, alt, geom):
    # เรียงตามรูปแบบของ ADSB.lol: วินาที, lat, lon, ความสูง, ความเร็ว, ทิศ, flag, อัตราไต่, ข้อมูลเสริม, ชนิดสัญญาณ, ความสูง GPS
    return [second, 18.8, 98.9, alt, 120, 90, 0, 0, None, "adsb_icao", geom]


def aircraft(icao, start, points):
    return {"icao": icao, "r": "HS-" + icao[:3].upper(), "timestamp": start, "trace": points}


days = {
    "2026-12-01": [
        # ลำที่ 1: จุดที่วินาที 10 ซ้ำกัน แล้วหายไปจนถึงวินาทีที่ 200
        aircraft("aaa111", DEC_1, [point(0, 5000, 5200), point(10, 5000, 5200), point(10, 5000, 5200),
                                   point(200, 4800, 5000), point(210, "ground", None)]),
        # ลำที่ 2: หายตอน 23:59
        aircraft("bbb222", DEC_1, [point(86330, 6000, 6200), point(86340, 6000, 6200)]),
    ],
    # ลำที่ 2 กลับมาตอน 00:05 ของวันถัดไป แล้วลงจอด
    "2026-12-02": [aircraft("bbb222", DEC_1 + 86400, [point(300, 5900, 6100), point(310, "ground", None)])],
}

with tempfile.TemporaryDirectory() as folder:
    silver.BRONZE = Path(folder) / "bronze"
    silver.SILVER = gold.SILVER = Path(folder) / "silver"
    gold.GOLD = Path(folder) / "gold"
    (silver.BRONZE / "north_th").mkdir(parents=True)

    for day, traces in days.items():
        with gzip.open(silver.BRONZE / "north_th" / f"{day}.jsonl.gz", "wt", encoding="utf-8") as file:
            for trace in traces:
                file.write(json.dumps(trace) + "\n")

    print("=== BRONZE: 1 บรรทัดแรก ===")
    print(json.dumps(days["2026-12-01"][0])[:150], "...")

    print("\n=== SILVER ===")
    _, table, _ = silver.run("2026-12-01")
    silver.run("2026-12-02")
    print(table[["icao", "timestamp", "on_ground", "alt_baro_ft", "alt_geom_m"]].to_string())

    print("\n=== GOLD ===")
    _, gaps, _, _ = gold.run_gaps("2026-12-01")
    print(gaps[["icao", "gap_start_time", "gap_end_time", "gap_seconds", "reappeared"]].to_string())