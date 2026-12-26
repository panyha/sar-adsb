import argparse
import os
from datetime import date, timedelta

import pandas as pd

from config import GAP_SECONDS, GOLD, OVERLAP_MINUTES, SILVER
from reference import load_frozen
from silver import content_hash


def shift(day, days):
    return (date.fromisoformat(day) + timedelta(days=days)).isoformat()


def load_window(day, region):
    """อ่านวันนี้ บวกท้ายวันก่อนหน้าและต้นวันถัดไปอย่างละ 30 นาที"""
    start = pd.Timestamp(day, tz="UTC")
    low = start - pd.Timedelta(minutes=OVERLAP_MINUTES)
    high = start + pd.Timedelta(days=1, minutes=OVERLAP_MINUTES)
    frames, missing = [], []
    for d in [shift(day, -1), day, shift(day, 1)]:
        path = SILVER / region / f"{d}.parquet"
        if not path.exists():
            if d == day:
                raise FileNotFoundError(f"ยังไม่มี Silver ของ {d}")
            missing.append(d)
            continue
        df = pd.read_parquet(path).drop(columns="geometry")
        frames.append(df[(df["timestamp"] >= low) & (df["timestamp"] < high)])
    points = pd.concat(frames, ignore_index=True).sort_values(["icao", "timestamp"])
    return points.drop_duplicates(["icao", "timestamp"]).reset_index(drop=True), missing


def find_gaps(points, day):
    """หาช่วงที่สัญญาณหายตั้งแต่ 60 วินาทีขึ้นไป"""
    points = points[points["source_type"] == "adsb_icao"].copy()
    points["gap_end_time"] = points.groupby("icao")["timestamp"].shift(-1)
    points["gap_seconds"] = (points["gap_end_time"] - points["timestamp"]).dt.total_seconds()

    # ค่าว่าง = ไม่กลับมาอีกเลยในหน้าต่างเวลานี้
    is_gap = points["gap_seconds"].isna() | (points["gap_seconds"] >= GAP_SECONDS)
    start = pd.Timestamp(day, tz="UTC")
    in_day = (points["timestamp"] >= start) & (points["timestamp"] < start + pd.Timedelta(days=1))
    gaps = points[is_gap & in_day & ~points["on_ground"]].rename(columns={"timestamp": "gap_start_time"})
    gaps["reappeared"] = gaps["gap_end_time"].notna()
    columns = ["icao", "gap_start_time", "gap_end_time", "gap_seconds", "reappeared", "registration",
               "category", "lat", "lon", "alt_baro_ft", "alt_geom_m", "gs_kt", "track_deg", "vert_rate_fpm"]
    return gaps[columns].sort_values(["icao", "gap_start_time"]).reset_index(drop=True)


def match_cases():
    """จับคู่ 12 เคสกับเส้นทางบินในวันเกิดเหตุ ทุกเคสต้องมีแถวเสมอ"""
    results = []
    for _, case in load_frozen().iterrows():
        row = {"ntsb": case["ntsb"], "validation_tier": case["validation_tier"],
               "registration": case["registration"], "event_date": case["event_date"],
               "status": "", "points": 0, "last_time": None, "last_lat": None, "last_lon": None}
        if not (SILVER / "cases" / f"{case['event_date']}.parquet").exists():
            row["status"] = "not_downloaded"
        else:
            points = pd.read_parquet(SILVER / "cases" / f"{case['event_date']}.parquet")
            points = points[points["registration"] == case["registration"]]
            row["status"] = "track_found" if len(points) else "no_track"
            if len(points):
                last = points.sort_values("timestamp").iloc[-1]
                row.update(points=len(points), last_time=last["timestamp"].isoformat(),
                           last_lat=last["lat"], last_lon=last["lon"])
        results.append(row)
    return pd.DataFrame(results)


def save(df, name):
    GOLD.mkdir(parents=True, exist_ok=True)
    target, temp = GOLD / f"{name}.parquet", GOLD / f"{name}.parquet.tmp"
    df.to_parquet(temp, index=False)
    os.replace(temp, target)
    print(f"เสร็จ {target.name}: {len(df):,} แถว")
    return target, content_hash(df)


def run_gaps(day, region="north_th"):
    points, missing = load_window(day, region)
    if missing:
        print("คำเตือน: ไม่มีวันข้างเคียง", missing, "ช่วงที่คร่อมเที่ยงคืนอาจผิด")
    gaps = find_gaps(points, day)
    path, digest = save(gaps, f"gaps_{region}_{day}")
    return path, gaps, digest, missing


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("what", choices=["cases", "gaps"])
    parser.add_argument("--day")
    args = parser.parse_args()
    if args.what == "cases":
        table = match_cases()
        save(table, "case_track_match")
        print(table.drop(columns=["last_lat", "last_lon"]).to_string())
    else:
        run_gaps(args.day)