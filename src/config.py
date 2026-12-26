from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
BRONZE = ROOT / "data" / "bronze"
SILVER = ROOT / "data" / "silver"
GOLD = ROOT / "data" / "gold"
MANIFESTS = ROOT / "data" / "manifests"
FROZEN = ROOT / "reference" / "test_set_frozen.csv"
EXCLUDED = ROOT / "reference" / "test_set_excluded_log.csv"

# ค่า SHA-256 ที่จดไว้ตอนล็อกชุดทดสอบ
FROZEN_SHA256 = "c0979d408c885782bcfd93ac2e032d360f4a7a53092374922da59e6789e8511d"

# เคสนี้ไม่มีวันที่ในไฟล์ล็อก จึงใส่ไว้ตรงนี้แทนการแก้ไฟล์ (วันที่จากฐานข้อมูล NTSB)
EXTRA_EVENT_DATES = {"WPR27FA014": "2026-10-11"}

# ขอบ 8 จังหวัด (geoBoundaries) + 84 กม. (Koester & Greatbatch 2016, ระยะที่ครอบ 95%)
NORTH_TH = (16.4, 21.3, 96.5, 102.2)

GAP_SECONDS = 60       # สัญญาณหายกี่วินาทีถึงนับ
OVERLAP_MINUTES = 30   # ดึงข้อมูลวันก่อนหน้าและวันถัดไปมาทับกี่นาที
