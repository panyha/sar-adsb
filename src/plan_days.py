import math
import re
from datetime import date, timedelta

import pandas as pd

from config import DAYS_TH, DAYS_US, MDA_BUFFER_KM
from reference import load_frozen

WINDOW = 14
TH_START, TH_DAYS = "2026-11-09", 14


def us_days(event):
    """±14 วัน เว้นวันเกิดเหตุและข้างละ 1 วัน เหลือ 26 วัน"""
    center = date.fromisoformat(event)
    return [(center + timedelta(days=n)).isoformat()
            for n in range(-WINDOW, WINDOW + 1) if abs(n) > 1]


def case_box(case):
    """กรอบรอบ LKP ห้ามใช้พิกัดจุดตก เพราะเป็นคำตอบ"""
    points = [(float(case[f"lkp_{s}_lat"]), float(case[f"lkp_{s}_lon"]))
              for s in ["faa", "adsblol"] if re.match(r"-?\d", str(case[f"lkp_{s}_lat"]))]
    lats, lons = [p[0] for p in points], [p[1] for p in points]
    dlat = MDA_BUFFER_KM / 111.0
    dlon = dlat / math.cos(math.radians(max(abs(x) for x in lats)))
    return min(lats) - dlat, max(lats) + dlat, min(lons) - dlon, max(lons) + dlon


def build():
    cases = load_frozen()
    blocked = {(date.fromisoformat(d) + timedelta(days=n)).isoformat()
               for d in cases["event_date"] for n in (-1, 0, 1)}
    rows = [{"ntsb": c["ntsb"], "day": day} for _, c in cases.iterrows() for day in us_days(c["event_date"])]
    us = pd.DataFrame(rows)
    clash = us[us["day"].isin(blocked)]
    if len(clash):
        raise ValueError(f"มีวันที่ชนวันเกิดเหตุของเคสอื่น:\n{clash}")

    start = date.fromisoformat(TH_START)
    th = pd.DataFrame([{"day": (start + timedelta(days=n)).isoformat(),
                        "role": "count" if 0 <= n < TH_DAYS else "margin"}
                       for n in range(-1, TH_DAYS + 1)])
    if set(th["day"]) & blocked:
        raise ValueError("ช่วงวันของไทยชนวันเกิดเหตุ")
    return us, th


if __name__ == "__main__":
    if DAYS_US.exists() or DAYS_TH.exists():
        raise SystemExit("ล็อกไปแล้ว ถ้าจะเปลี่ยนต้องลบไฟล์เองและจดเหตุผล")
    us, th = build()
    us.to_csv(DAYS_US, index=False, lineterminator="\n")
    th.to_csv(DAYS_TH, index=False, lineterminator="\n")
    print("สหรัฐฯ:", us["ntsb"].nunique(), "เคส", len(us), "คู่เคสกับวัน", us["day"].nunique(), "วันไม่ซ้ำ")
    print("ไทย: นับ", (th["role"] == "count").sum(), "วัน ดึงจริง", len(th), "วัน")