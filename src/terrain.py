import math
import os
import sys

import numpy as np
import rasterio
import requests

from config import AIRPORTS, DEM, GEOID, NORTH_TH, PROVINCES

DEM_URL = "https://copernicus-dem-30m.s3.amazonaws.com/{name}/{name}.tif"
FILES = {
    GEOID: "https://raw.githubusercontent.com/OSGeo/PROJ-data/master/us_nga/us_nga_egm08_25.tif",
    AIRPORTS: "https://davidmegginson.github.io/ourairports-data/airports.csv",
}
PROVINCES_API = "https://www.geoboundaries.org/api/current/gbOpen/THA/ADM1/"


def download(url, target):
    """โหลดไฟล์แบบอะตอมมิก คืน False ถ้าเว็บบอกว่าไม่มีไฟล์"""
    if target.exists():
        return True
    target.parent.mkdir(parents=True, exist_ok=True)
    temp = target.with_suffix(".tmp")
    with requests.get(url, stream=True, timeout=60) as response:
        if response.status_code == 404:
            return False
        response.raise_for_status()
        with open(temp, "wb") as file:
            for chunk in response.iter_content(1024 * 1024):
                file.write(chunk)
    os.replace(temp, target)
    print("โหลดแล้ว", target.name)
    return True


def tile_name(lat, lon):
    """ชื่อแผ่นจากมุมล่างซ้าย เช่น 18, 98 ได้ ..._N18_00_E098_00_DEM"""
    ns, ew = "N" if lat >= 0 else "S", "E" if lon >= 0 else "W"
    return f"Copernicus_DSM_COG_10_{ns}{abs(lat):02d}_00_{ew}{abs(lon):03d}_00_DEM"


def tiles_for_box(box):
    lat1, lat2, lon1, lon2 = box
    return [(lat, lon)
            for lat in range(math.floor(lat1), math.ceil(lat2))
            for lon in range(math.floor(lon1), math.ceil(lon2))]


def download_tiles(tiles):
    """คืนรายชื่อแผ่นที่เว็บไม่มี ส่วนใหญ่คือกลางทะเล"""
    missing = []
    for lat, lon in tiles:
        name = tile_name(lat, lon)
        if not download(DEM_URL.format(name=name), DEM / f"{name}.tif"):
            missing.append(name)
    return missing


class Dem:
    """ถามความสูงพื้นดินจากพิกัด เปิดแผ่นเฉพาะตอนต้องใช้"""

    def __init__(self, folder=DEM):
        self.folder = folder
        self.tiles = {}

    def _tile(self, lat, lon):
        key = (lat, lon)
        if key not in self.tiles:
            path = self.folder / f"{tile_name(lat, lon)}.tif"
            if not path.exists():
                raise FileNotFoundError(f"ยังไม่มีแผ่น {path.name}")
            with rasterio.open(path) as source:
                self.tiles[key] = (source.read(1), source.bounds)
        return self.tiles[key]

    def sample(self, lat, lon):
        lat, lon = np.atleast_1d(lat).astype(float), np.atleast_1d(lon).astype(float)
        result = np.full(len(lat), np.nan)
        rows, cols = np.floor(lat).astype(int), np.floor(lon).astype(int)
        for key in set(zip(rows.tolist(), cols.tolist())):
            mask = (rows == key[0]) & (cols == key[1])
            data, bounds = self._tile(*key)
            height, width = data.shape
            r = (bounds.top - lat[mask]) / (bounds.top - bounds.bottom) * height
            c = (lon[mask] - bounds.left) / (bounds.right - bounds.left) * width
            result[mask] = data[np.clip(r.astype(int), 0, height - 1), np.clip(c.astype(int), 0, width - 1)]
        return result


_geoid = None


def undulation(lat, lon):
    """ค่าต่างระหว่างทรงรี WGS84 กับระดับทะเล EGM2008 หน่วยเมตร"""
    global _geoid
    if _geoid is None:
        with rasterio.open(GEOID) as source:
            _geoid = (source.read(1), source.transform)
    data, transform = _geoid
    col, row = ~transform * (np.asarray(lon, float), np.asarray(lat, float))
    return data[np.clip(row.astype(int), 0, data.shape[0] - 1), col.astype(int) % data.shape[1]]


def height_msl(df):
    """ความสูงเหนือระดับทะเล (EGM2008) ใช้ GPS ก่อน ไม่มีค่อยใช้ความดัน"""
    from_gps = df["alt_geom_m"] - undulation(df["lat"], df["lon"])
    from_baro = df["alt_baro_ft"] * 0.3048
    source = np.where(from_gps.notna(), "geom", np.where(from_baro.notna(), "baro", "none"))
    return from_gps.fillna(from_baro), source


def tiles_for_cases():
    from plan_days import case_box
    from reference import load_frozen
    return sorted({tile for _, case in load_frozen().iterrows() for tile in tiles_for_box(case_box(case))})


if __name__ == "__main__":
    for target, url in FILES.items():
        download(url, target)
    if not PROVINCES.exists():
        info = requests.get(PROVINCES_API, timeout=60).json()
        download(info["gjDownloadURL"], PROVINCES)

    tiles = tiles_for_cases() if "us" in sys.argv else tiles_for_box(NORTH_TH)
    print("ต้องใช้", len(tiles), "แผ่น")
    print("แผ่นที่เว็บไม่มี:", download_tiles(tiles))
    if "us" not in sys.argv:
        print("ดอยอินทนนท์:", Dem().sample([18.5885], [98.4867])[0], "เมตร")
        print("ค่าต่างจีออยด์ที่เชียงใหม่:", undulation([18.77], [98.96])[0], "เมตร")