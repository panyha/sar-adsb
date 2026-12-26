import sys

import pandas as pd

from reference import load_frozen

day = pd.Timestamp(sys.argv[1])
cases = load_frozen()
cases["days_apart"] = (pd.to_datetime(cases["event_date"]) - day).dt.days.abs()

print(cases.sort_values("days_apart")[["ntsb", "event_date", "days_apart"]].head(3).to_string(index=False))

if cases["days_apart"].min() <= 1:
    sys.exit(f"ใช้ไม่ได้: {day.date()} ชนวันเกิดเหตุ ±1 วัน")
print(f"ใช้ได้: {day.date()} ห่างจากเคสที่ใกล้ที่สุด {cases['days_apart'].min()} วัน")