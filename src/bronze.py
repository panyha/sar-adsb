import argparse
import gzip
import json
import os
import tarfile
import time

import requests
import urllib3

from config import BRONZE, NORTH_TH
from reference import load_frozen

URL = ("https://github.com/adsblol/globe_history_{year}/releases/download/"
       "v{tag}-planes-readsb-prod-0/v{tag}-planes-readsb-prod-0.tar")


def find_parts(day):
    """หาลิงก์ของวันนั้น บางวันเป็นไฟล์เดียว บางวันแบ่งเป็น .aa .ab .ac"""
    year = "2025" if day == "2024-12-31" else day[:4]  # ไฟล์ของวันนี้อยู่ใน repo ปี 2025
    base = URL.format(year=year, tag=day.replace("-", "."))
    if _exists(base):
        return [base]
    parts = []
    for letter in "abcdefghij":
        url = f"{base}.a{letter}"
        if not _exists(url):
            break
        parts.append(url)
    if not parts:
        raise FileNotFoundError(f"ไม่เจอไฟล์ของวันที่ {day}")
    return parts


def _exists(url):
    code = requests.head(url, allow_redirects=True, timeout=30).status_code
    if code == 200:
        return True
    if code == 404:
        return False
    raise ConnectionError(f"เว็บตอบกลับ {code} ลองใหม่ภายหลัง")


class PartsReader:
    """ต่อหลายไฟล์ให้เหมือนไฟล์เดียว และฟ้องถ้าโหลดมาไม่ครบ"""

    def __init__(self, urls):
        self.urls = list(urls)
        self.response = None

    def read(self, size):
        chunks, need = [], size
        while need > 0:
            if self.response is None:
                if not self.urls:
                    break
                url = self.urls.pop(0)
                self.response = requests.get(url, stream=True, timeout=60)
                self.response.raise_for_status()
                self.left = int(self.response.headers["Content-Length"])
            data = self.response.raw.read(min(need, self.left)) if self.left else b""
            if data:
                chunks.append(data)
                need -= len(data)
                self.left -= len(data)
            elif self.left:
                raise ConnectionError(f"ไฟล์โหลดไม่ครบ ขาดอีก {self.left:,} ไบต์")
            else:
                self.response.close()
                self.response = None
        return b"".join(chunks)

    def close(self):
        if self.response is not None:
            self.response.close()


def keep_trace(trace, region, registrations):
    """เก็บเครื่องลำนี้ไหม"""
    if region == "cases":
        return trace.get("r") in registrations
    lat1, lat2, lon1, lon2 = NORTH_TH
    return any(p[1] is not None and p[2] is not None
               and lat1 <= p[1] <= lat2 and lon1 <= p[2] <= lon2
               for p in trace.get("trace", []))


def filter_tar(stream, target, region, limit=None):
    """อ่าน .tar ทีละไฟล์ เก็บเฉพาะลำที่ต้องการ"""
    registrations = set(load_frozen()["registration"]) if region == "cases" else set()
    seen = kept = bad = 0
    # mtime=0 ทำให้ไฟล์ที่ได้เหมือนเดิมทุกครั้งที่รัน
    with open(target, "wb") as raw, gzip.GzipFile("", "wb", fileobj=raw, mtime=0) as out:
        with tarfile.open(fileobj=stream, mode="r|") as tar:
            for member in tar:
                if not member.isfile() or "trace_full_" not in member.name:
                    continue
                body = tar.extractfile(member).read()
                seen += 1
                try:
                    if body[:2] == b"\x1f\x8b":
                        body = gzip.decompress(body)
                    trace = json.loads(body)
                except (ValueError, OSError, EOFError):
                    bad += 1
                    continue
                if keep_trace(trace, region, registrations):
                    kept += 1
                    line = json.dumps(trace, separators=(",", ":"), sort_keys=True)
                    out.write(line.encode() + b"\n")
                if seen % 5000 == 0:
                    print(f"  อ่านแล้ว {seen:,} ลำ เก็บ {kept:,}")
                if limit and seen >= limit:
                    break
    return {"seen": seen, "kept": kept, "bad": bad}


def run(day, region="north_th", limit=None, tries=3):
    folder = BRONZE / (region + ("_sample" if limit else ""))
    folder.mkdir(parents=True, exist_ok=True)
    target = folder / f"{day}.jsonl.gz"
    temp = folder / f"{day}.jsonl.gz.tmp"

    for attempt in range(1, tries + 1):
        reader = None
        try:
            reader = PartsReader(find_parts(day))
            stats = filter_tar(reader, temp, region, limit)
            if stats["seen"] == 0:
                raise ValueError("ไฟล์ว่าง ไม่มีข้อมูลเครื่องบิน")
            os.replace(temp, target)      # สลับชื่อเมื่อเขียนเสร็จแล้วเท่านั้น
            print(f"เสร็จ {target.name}: {stats}")
            return target, stats
        except FileNotFoundError:
            raise
        except (requests.RequestException, urllib3.exceptions.HTTPError,
                OSError, tarfile.TarError) as error:
            print(f"รอบที่ {attempt} พลาด: {error}")
            if attempt == tries:
                raise
            time.sleep(10 * attempt)
        finally:
            if reader is not None:
                reader.close()
            temp.unlink(missing_ok=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("day", help="เช่น 2026-12-01")
    parser.add_argument("--region", default="north_th", choices=["north_th", "cases"])
    parser.add_argument("--limit", type=int, help="อ่านแค่กี่ลำ ใช้ตอนลอง")
    args = parser.parse_args()
    run(args.day, args.region, args.limit)