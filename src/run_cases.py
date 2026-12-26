import bronze
import silver
from config import SILVER
from reference import load_frozen

# ดึงวันเกิดเหตุของทั้ง 12 เคส ทีละวัน วันที่ทำแล้วจะข้าม
for day in sorted(load_frozen()["event_date"].unique()):
    if (SILVER / "cases" / f"{day}.parquet").exists():
        print("ข้าม", day)
        continue
    print("เริ่ม", day)
    bronze.run(day, "cases")
    silver.run(day, "cases")