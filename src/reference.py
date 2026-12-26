import hashlib
import re

import pandas as pd

from config import EXCLUDED, EXTRA_EVENT_DATES, FROZEN, FROZEN_SHA256

def sha256_file(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def load_frozen():
    """อ่านชุดทดสอบ แต่ถ้าไฟล์ถูกแก้จะหยุดทันที"""
    actual = sha256_file(FROZEN)
    if actual != FROZEN_SHA256:
        raise ValueError(f"ชุดทดสอบถูกแก้! SHA-256 ตอนนี้คือ {actual}")

    df = pd.read_csv(FROZEN, encoding="utf-8-sig", dtype=str)
    if len(df) != 12:
        raise ValueError(f"ต้องมี 12 เคส แต่เจอ {len(df)}")

    # ทะเบียนเครื่องอยู่ในวงเล็บ เช่น "Cessna 182K (N2764Q)"
    df["registration"] = df["aircraft"].str.extract(r"\((N[0-9A-Z]+)\)", expand=False)
    df["event_date"] = df.apply(_event_date, axis=1)
    return df


def _event_date(row):
    # บางเคสไม่มีเวลาตก จึงใช้วันของพิกัดสุดท้ายแทน
    for col in ["crash_time_utc", "lkp_faa_time_utc", "lkp_adsblol_time_utc"]:
        found = re.search(r"\d{4}-\d{2}-\d{2}", str(row[col]))
        if found:
            return found.group()
    return EXTRA_EVENT_DATES[row["ntsb"]]


if __name__ == "__main__":
    cases = load_frozen()
    print(cases[["ntsb", "validation_tier", "registration", "event_date"]].to_string())
    print("รายการคัดออก:", len(pd.read_csv(EXCLUDED, encoding="utf-8-sig")), "เคส")
