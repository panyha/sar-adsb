import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import dagster as dg
import pandas as pd

import bronze
import checks
import gold
import manifest
import silver
from config import BRONZE, SILVER

# end_offset ค่าเริ่มต้นคือถึงเมื่อวาน เพราะไฟล์ของวันนี้ยังไม่มี
days = dg.DailyPartitionsDefinition(start_date="2026-11-01", timezone="UTC")


@dg.asset(partitions_def=days, group_name="north_th")
def bronze_traces(context: dg.AssetExecutionContext):
    """ข้อมูลดิบ 1 วัน เก็บเฉพาะลำที่ผ่านภาคเหนือตอนบน"""
    day, started = context.partition_key, time.time()
    path, stats = bronze.run(day)
    manifest.write(context.run_id, f"bronze_{day}", stats=stats, bytes=path.stat().st_size,
                   seconds=round(time.time() - started, 1))
    return dg.MaterializeResult(metadata=stats)


@dg.asset(partitions_def=days, group_name="north_th", deps=[bronze_traces])
def silver_points(context: dg.AssetExecutionContext):
    """ตารางจุดบินที่ทำความสะอาดแล้ว"""
    day, started = context.partition_key, time.time()
    path, df, digest = silver.run(day)
    errors, warnings = checks.check_silver(df)
    manifest.write(context.run_id, f"silver_{day}", rows=len(df), content_hash=digest,
                   errors=errors, warnings=warnings, bytes=path.stat().st_size,
                   seconds=round(time.time() - started, 1))
    return dg.MaterializeResult(metadata={"rows": len(df), "content_hash": digest})


# Gold ของวัน D ต้องใช้ Silver ของวันก่อนหน้าและวันถัดไปด้วย
window = dg.TimeWindowPartitionMapping(start_offset=-1, end_offset=1,
                                       allow_nonexistent_upstream_partitions=True)


@dg.asset(partitions_def=days, group_name="north_th",
          deps=[dg.AssetDep(silver_points, partition_mapping=window)])
def gold_gaps(context: dg.AssetExecutionContext):
    """ช่วงที่สัญญาณหายตั้งแต่ 60 วินาที"""
    day, started = context.partition_key, time.time()
    path, gaps, digest, missing = gold.run_gaps(day)
    errors, warnings = checks.check_gaps(gaps)
    manifest.write(context.run_id, f"gold_{day}", rows=len(gaps), content_hash=digest,
                   missing_neighbor_days=missing, errors=errors, warnings=warnings,
                   bytes=path.stat().st_size, seconds=round(time.time() - started, 1))
    return dg.MaterializeResult(metadata={"rows": len(gaps), "content_hash": digest})


@dg.asset(group_name="cases")
def case_track_match():
    """จับคู่ 12 เคสกับเส้นทางบิน"""
    table = gold.match_cases()
    gold.save(table, "case_track_match")
    return dg.MaterializeResult(metadata=table["status"].value_counts().to_dict())


@dg.asset_check(asset=silver_points, blocking=True, partitions_def=days)
def silver_quality(context: dg.AssetCheckExecutionContext):
    """ถ้าไม่ผ่าน Gold จะไม่รันต่อ"""
    df = pd.read_parquet(SILVER / "north_th" / f"{context.partition_key}.parquet")
    errors, warnings = checks.check_silver(df)
    return dg.AssetCheckResult(passed=not errors, metadata={"errors": errors, "warnings": warnings})


@dg.asset_check(asset=bronze_traces, blocking=True, partitions_def=days)
def bronze_not_empty(context: dg.AssetCheckExecutionContext):
    size = (BRONZE / "north_th" / f"{context.partition_key}.jsonl.gz").stat().st_size
    return dg.AssetCheckResult(passed=size > 100, metadata={"bytes": size})


defs = dg.Definitions(
    assets=[bronze_traces, silver_points, gold_gaps, case_track_match],
    asset_checks=[bronze_not_empty, silver_quality],
)