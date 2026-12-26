import argparse
import gzip
import hashlib
import json
import os

import geopandas as gpd
import pandas as pd

from config import BRONZE, NORTH_TH, SILVER

COLUMNS = ["icao", "timestamp", "registration", "aircraft_type", "category", "lat", "lon",
           "on_ground", "alt_baro_ft", "alt_geom_ft", "alt_geom_m", "gs_kt", "track_deg",
           "vert_rate_fpm", "source_type", "is_military"]


def value(point, index):
    return point[index] if len(point) > index else None


def trace_to_rows(trace, region):
    rows = []
    category = None
    for p in trace["trace"]:
        if p[1] is None or p[2] is None:
            continue
        extra = value(p, 8)
        if isinstance(extra, dict) and extra.get("category"):
            category = extra["category"]
        if region.startswith("north_th"):
            lat1, lat2, lon1, lon2 = NORTH_TH
            if not (lat1 <= p[1] <= lat2 and lon1 <= p[2] <= lon2):
                continue
        ground = p[3] == "ground"
        geom = value(p, 10)
        rows.append({
            "icao": trace["icao"],
            "timestamp": trace["timestamp"] + p[0],   # เวลาเริ่มวัน + จำนวนวินาที
            "registration": trace.get("r"),
            "aircraft_type": trace.get("t"),
            "category": category,
            "lat": p[1],
            "lon": p[2],
            "on_ground": ground,
            "alt_baro_ft": None if ground else p[3],
            "alt_geom_ft": geom,
            "alt_geom_m": None if geom is None else geom * 0.3048,
            "gs_kt": value(p, 4),
            "track_deg": value(p, 5),
            "vert_rate_fpm": value(p, 7),
            "source_type": value(p, 9),
            "is_military": bool(int(trace.get("dbFlags") or 0) & 1),
        })
    return rows


def build(bronze_file, region):
    rows = []
    with gzip.open(bronze_file, "rt", encoding="utf-8") as file:
        for line in file:
            rows.extend(trace_to_rows(json.loads(line), region))
    df = pd.DataFrame(rows, columns=COLUMNS)

    # ล็อกชนิดข้อมูล ให้ทุกวันเหมือนกันแม้บางคอลัมน์ว่าง
    df["timestamp"] = pd.to_datetime(df["timestamp"].astype(float).round(3), unit="s", utc=True).astype("datetime64[ms, UTC]")
    for col in ["icao", "registration", "aircraft_type", "category", "source_type"]:
        df[col] = df[col].astype("string")
    for col in ["lat", "lon", "alt_baro_ft", "alt_geom_ft", "alt_geom_m", "gs_kt", "track_deg", "vert_rate_fpm"]:
        df[col] = pd.to_numeric(df[col]).astype("float64")
    for col in ["on_ground", "is_military"]:
        df[col] = df[col].astype(bool)

    # ตัดแถวซ้ำ แล้วเรียงแบบเดิมทุกครั้ง
    df = df.sort_values(["icao", "timestamp", "lat", "lon"], kind="stable")
    return df.drop_duplicates(["icao", "timestamp"]).reset_index(drop=True)


def content_hash(df):
    """hash ของเนื้อข้อมูล ไม่ใช่ของไฟล์"""
    text = df.to_csv(index=False, float_format="%.6f", lineterminator="\n")
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def run(day, region="north_th"):
    df = build(BRONZE / region / f"{day}.jsonl.gz", region)
    folder = SILVER / region
    folder.mkdir(parents=True, exist_ok=True)
    target, temp = folder / f"{day}.parquet", folder / f"{day}.parquet.tmp"

    points = gpd.points_from_xy(df["lon"], df["lat"], crs="EPSG:4326")
    gpd.GeoDataFrame(df, geometry=points).to_parquet(temp, index=False)
    os.replace(temp, target)

    digest = content_hash(df)
    print(f"เสร็จ {target.name}: {len(df):,} จุด {df['icao'].nunique():,} ลำ")
    print("content hash:", digest)
    return target, df, digest


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("day")
    parser.add_argument("--region", default="north_th")
    args = parser.parse_args()
    run(args.day, args.region)