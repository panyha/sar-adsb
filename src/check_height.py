import sys

import pandas as pd

from config import AIRPORTS, SILVER
from terrain import Dem, height_msl

day = sys.argv[1]
airport = pd.read_csv(AIRPORTS).set_index("ident").loc["VTCC"]
df = pd.read_parquet(SILVER / "north_th" / f"{day}.parquet")

# จุดที่ลอยแล้วและอยู่ในกรอบเล็กๆ รอบสนามบินเชียงใหม่
near = df[~df["on_ground"] & df["alt_geom_m"].notna()
          & df["lat"].between(airport["latitude_deg"] - 0.03, airport["latitude_deg"] + 0.03)
          & df["lon"].between(airport["longitude_deg"] - 0.03, airport["longitude_deg"] + 0.03)].copy()
near["agl_m"] = height_msl(near)[0] - Dem().sample(near["lat"], near["lon"])
lowest = near.groupby("icao")["agl_m"].min()
print("จำนวนลำ:", len(lowest))
print("ความสูงเหนือพื้นตอนต่ำสุด ค่ากลาง:", round(lowest.median(), 1), "เมตร")