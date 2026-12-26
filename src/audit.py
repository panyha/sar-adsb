import re
import sys
import unicodedata

import pandas as pd
from pyproj import Geod

from config import EXCLUDED, GOLD, ROOT, SILVER
from reference import load_frozen

GEOD = Geod(ellps="WGS84")
REPORT = ROOT / "reports" / "data_quality_audit.md"
GO, PIVOT = 10, 8       # เกณฑ์ Go/No-Go ตามเล่ม
MAX_SPEED_KT = 700      # เกินนี้ถือว่าน่าสงสัย (ค่าที่เราเสนอ)
MAX_ALT_DIFF_FT = 4000  # ความสูง 2 แบบต่างกันเกินนี้ถือว่าน่าสงสัย (ค่าที่เราเสนอ)
LABELS = {"track_found": "เจอ", "no_track": "ไม่เจอ", "other_flight": "เที่ยวบินอื่น",
          "Tier1_Core": "1", "Tier2_Extended": "2", "Tier3_StressOnly": "3"}


def number(text):
    """แปลงเป็นตัวเลข ถ้าช่องนั้นเป็นข้อความหรือว่างให้คืน None"""
    return float(text) if re.fullmatch(r"-?\d+(\.\d+)?", str(text).strip()) else None


def utc_time(text):
    """ดึงวันเวลาออกจากข้อความ เช่น '~2024-08-08 18:46:01 (จาก Stratus)'"""
    found = re.search(r"\d{4}-\d{2}-\d{2} \d{2}:\d{2}(:\d{2})?", str(text))
    return pd.Timestamp(found.group(), tz="UTC") if found else None


def compare_cases():
    """เทียบจุดสุดท้ายของ ADSB.lol กับ FAA ทีละเคส"""
    match = pd.read_parquet(GOLD / "case_track_match.parquet").set_index("ntsb")
    rows = []
    for _, case in load_frozen().iterrows():
        found = match.loc[case["ntsb"]]
        status = found["status"]
        # ไฟล์ล็อกจดไว้ว่าไม่มีเส้นทางของเที่ยวที่ตก แต่เราเจอทะเบียนนี้ แปลว่าเป็นเที่ยวอื่น
        if status == "track_found" and str(case["lkp_adsblol_status"]).startswith("ไม่มี track"):
            status = "other_flight"
        row = {"ntsb": case["ntsb"], "tier": case["validation_tier"], "status": status,
               "points": int(found["points"]), "distance_km": None, "minutes": None}
        if status == "track_found":
            lat, lon = number(case["lkp_faa_lat"]), number(case["lkp_faa_lon"])
            if lat is not None and lon is not None:
                meters = GEOD.inv(found["last_lon"], found["last_lat"], lon, lat)[2]
                row["distance_km"] = round(meters / 1000, 1)
            faa = utc_time(case["lkp_faa_time_utc"])
            if faa is not None:
                row["minutes"] = round((faa - pd.Timestamp(found["last_time"])).total_seconds() / 60, 1)
        rows.append(row)
    return pd.DataFrame(rows)


def check_points(day):
    """ความครบของคอลัมน์ และค่าที่น่าสงสัย ใน Silver ภาคเหนือ 1 วัน"""
    df = pd.read_parquet(SILVER / "north_th" / f"{day}.parquet")
    air = df[~df["on_ground"]]
    filled = {col: round(air[col].notna().mean() * 100, 1)
              for col in ["alt_baro_ft", "alt_geom_ft", "gs_kt", "track_deg", "vert_rate_fpm"]}
    diff = air["alt_geom_ft"] - air["alt_baro_ft"]
    odd = {
        "ความสูงความดันเกินช่วง -1,000 ถึง 60,000 ฟุต": int((~air["alt_baro_ft"].dropna().between(-1000, 60000)).sum()),
        f"ความสูง 2 แบบต่างกันเกิน {MAX_ALT_DIFF_FT:,} ฟุต": int((diff.abs() > MAX_ALT_DIFF_FT).sum()),
        f"เร็วเกิน {MAX_SPEED_KT} นอต": int((air["gs_kt"] > MAX_SPEED_KT).sum()),
    }
    return len(df), df["icao"].nunique(), len(air), filled, odd


def decide(cases):
    tier1 = int((cases["tier"] == "Tier1_Core").sum())
    tier12 = tier1 + int((cases["tier"] == "Tier2_Extended").sum())
    if tier1 >= GO:
        result = "Go"
    elif tier1 < PIVOT:
        result = "Pivot"
    elif tier12 >= GO:
        result = "Go เมื่อรวม Tier 2"
    else:
        result = "ยังไม่ผ่าน"
    return tier1, tier12, result


def width(text):
    """ความกว้างที่เห็นบนจอ สระบนล่างและวรรณยุกต์ไทยไม่กินช่อง"""
    return sum(unicodedata.category(letter) != "Mn" for letter in text)


def table(headers, rows):
    """ตาราง Markdown ที่เติมช่องว่างให้เส้นตรงกัน คอลัมน์แรกชิดซ้าย ที่เหลือชิดขวา"""
    def show(x):
        if x is None or pd.isna(x):
            return "-"
        return f"{x:,}" if isinstance(x, (int, float)) else LABELS.get(x, x)

    cells = [headers] + [[show(x) for x in row] for row in rows]
    sizes = [max(3, *(width(row[i]) for row in cells)) for i in range(len(headers))]
    lines = []
    for row in cells:
        padded = [" " * (size - width(text)) for text, size in zip(row, sizes)]
        lines.append("| " + " | ".join(text + pad if i == 0 else pad + text
                                        for i, (text, pad) in enumerate(zip(row, padded))) + " |")
    rule = ["-" * sizes[0]] + ["-" * (size - 1) + ":" for size in sizes[1:]]
    lines.insert(1, "| " + " | ".join(rule) + " |")
    return "\n".join(lines)


def build(day):
    cases = compare_cases()
    if (cases["status"] == "not_downloaded").any():
        raise SystemExit("ยังโหลดไม่ครบ 12 เคส ให้รัน run_cases.py กับ gold.py cases ก่อน")
    count = cases["status"].value_counts()
    rows, aircraft, air, filled, odd = check_points(day)
    tier1, tier12, result = decide(cases)
    excluded = len(pd.read_csv(EXCLUDED, encoding="utf-8-sig"))
    ok = int(count.get("track_found", 0))

    return "\n\n".join([
        "# รายงาน Data Quality Audit",
        "## 1. จับคู่เคสกับเส้นทางบิน",
        f"เจอเส้นทางของเที่ยวที่ตก {ok} จาก {len(cases)} เคส ({ok / len(cases):.0%}) "
        f"ไม่เจอ {count.get('no_track', 0)} เคส และเจอแต่เที่ยวบินอื่น {count.get('other_flight', 0)} เคส",
        "## 2. จุดสุดท้ายของ ADSB.lol เทียบกับ FAA",
        table(["เคส", "Tier", "เส้นทาง", "จุด", "ห่าง (กม.)", "หายก่อน (นาที)"],
              cases.itertuples(index=False)),
        "ห่าง = จุดสุดท้ายของ ADSB.lol ห่างจากของ FAA และ หายก่อน = ADSB.lol เสียสัญญาณก่อน FAA "
        "ส่วนช่อง - คือเทียบไม่ได้ เพราะไม่มีเส้นทาง หรือ FAA ไม่ได้ให้พิกัดหรือเวลา",
        f"## 3. ความครบของข้อมูลภาคเหนือ วันที่ {day}",
        f"{rows:,} จุด {aircraft:,} ลำ นับความครบเฉพาะ {air:,} จุดที่ลอยอยู่",
        table(["คอลัมน์", "มีค่า (%)"], filled.items()),
        "## 4. ค่าที่น่าสงสัย",
        table(["เรื่อง", "จำนวนจุด"], odd.items()),
        "## 5. สรุป Go/No-Go",
        f"Tier 1 มี {tier1} เคส รวม Tier 2 เป็น {tier12} เคส คัดออก {excluded} เคส",
        f"เกณฑ์: Go เมื่อมีตั้งแต่ {GO} เคส และ Pivot เมื่อ Tier 1 ต่ำกว่า {PIVOT} เคส",
        f"**ผล: {result}**",
    ]) + "\n"


if __name__ == "__main__":
    text = build(sys.argv[1])
    REPORT.parent.mkdir(exist_ok=True)
    REPORT.write_text(text, encoding="utf-8")
    print(text)
    print("บันทึกที่", REPORT)