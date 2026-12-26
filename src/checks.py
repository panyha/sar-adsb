import pandas as pd

from reference import load_frozen
from silver import COLUMNS


def check_silver(df):
    """คืน (ปัญหาที่ต้องหยุด, คำเตือน)"""
    errors, warnings = [], []
    if df.empty:
        errors.append("ไม่มีข้อมูลเลย")
        return errors, warnings
    if list(df.columns)[:len(COLUMNS)] != COLUMNS:
        errors.append("ลำดับคอลัมน์ไม่ตรงกับที่กำหนด")
    if not (df["lat"].between(-90, 90) & df["lon"].between(-180, 180)).all():
        errors.append("พิกัดเกินช่วงที่เป็นไปได้")
    if df[["icao", "timestamp"]].isna().any().any():
        errors.append("icao หรือ timestamp มีค่าว่าง")
    if df.duplicated(["icao", "timestamp"]).any():
        errors.append("มีแถวซ้ำ")

    no_geom = df["alt_geom_ft"].isna().mean()
    if no_geom > 0.5:
        warnings.append(f"ไม่มี alt_geom {no_geom:.0%}")
    ground = df["on_ground"].mean()
    if ground > 0.5:
        warnings.append(f"เป็นจุดบนพื้น {ground:.0%}")
    return errors, warnings


def check_gaps(gaps):
    errors, warnings = [], []
    if gaps.duplicated(["icao", "gap_start_time", "gap_end_time"]).any():
        errors.append("มีช่วงสัญญาณหายซ้ำ")
    if (gaps["gap_seconds"].dropna() < 60).any():
        errors.append("มีช่วงที่สั้นกว่า 60 วินาที")
    if len(gaps) < 30 or gaps["icao"].nunique() < 10:
        warnings.append("ยังไม่ถึง 30 ช่วง หรือ 10 ลำ")
    return errors, warnings


def check_no_leakage(df):
    """ข้อมูลสอบเทียบต้องไม่มีเครื่องในชุดทดสอบ ในวันเกิดเหตุ ±1 วัน"""
    cases = load_frozen()
    dates = pd.to_datetime(df["timestamp"], utc=True).dt.floor("D")
    leaks = []
    for _, case in cases.iterrows():
        event = pd.Timestamp(case["event_date"], tz="UTC")
        near = (dates - event).abs() <= pd.Timedelta(days=1)
        if (near & (df["registration"] == case["registration"])).any():
            leaks.append(case["ntsb"])
    return [f"ข้อมูลรั่วจากเคส {', '.join(leaks)}"] if leaks else []