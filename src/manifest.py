import json
import os
import subprocess
from datetime import datetime, timezone

from config import FROZEN, MANIFESTS, ROOT
from reference import sha256_file


def git_commit():
    result = subprocess.run(["git", "rev-parse", "HEAD"], cwd=ROOT, capture_output=True, text=True)
    return result.stdout.strip() or "ยังไม่ได้ commit"


def write(run_id, step, **details):
    MANIFESTS.mkdir(parents=True, exist_ok=True)
    data = {
        "run_id": run_id,
        "step": step,
        "written_at_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "git_commit": git_commit(),
        "frozen_sha256": sha256_file(FROZEN),
        **details,
    }
    target = MANIFESTS / f"run_manifest_{run_id}_{step}.json"
    temp = target.with_suffix(".tmp")
    temp.write_text(json.dumps(data, ensure_ascii=False, indent=2, default=str), encoding="utf-8")
    os.replace(temp, target)
    return target