#!/usr/bin/env python3
"""Generate the synthetic 24 h profile for the Mengxi hydrogen microgrid pack.

The profile is grade D synthetic data: 60 MW wind + 40 MW PV + 10 MW load,
scaled to 504 MWh wind and 153.6 MWh PV per representative day.  It includes
an evening lull (hours 18-22) to exercise battery discharge and fuel-cell
backup, and midday surplus to exercise electrolyser curtailment.
"""

from __future__ import annotations

import csv
from pathlib import Path

HERE = Path(__file__).resolve().parent
OUT = HERE / "data" / "profile_demo.csv"

WIND_BASE = [38, 40, 42, 40, 36, 32, 28, 22, 18, 16, 14, 12,
             12, 14, 16, 20, 24, 26, 2, 1, 0.5, 1, 2, 36]
PV_BASE = [0, 0, 0, 0, 0, 0, 0.4, 1.8, 4.5, 8.3, 12.2, 15.2,
           16.8, 15.2, 12.2, 8.3, 4.5, 1.8, 0.4, 0, 0, 0, 0, 0]
WIND_DAILY_MWH = 504.0
PV_DAILY_MWH = 153.6
LOAD_MW = 10.0
PRICES = [220] * 8 + [350] * 9 + [600] * 6 + [300]


def scaled(base: list[float], target: float) -> list[float]:
    factor = target / sum(base)
    return [round(value * factor, 2) for value in base]


def main() -> None:
    wind = scaled(WIND_BASE, WIND_DAILY_MWH)
    pv = scaled(PV_BASE, PV_DAILY_MWH)
    OUT.parent.mkdir(parents=True, exist_ok=True)
    with OUT.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.writer(handle)
        writer.writerow(["hour", "wind_mw", "pv_mw", "load_mw", "price_cny_per_mwh"])
        for hour in range(24):
            writer.writerow([hour, f"{wind[hour]:.2f}", f"{pv[hour]:.2f}",
                             f"{LOAD_MW:.1f}", PRICES[hour]])
    print(f"wrote {OUT} ({len(wind)} rows; wind={sum(wind):.1f} MWh, pv={sum(pv):.1f} MWh)")


if __name__ == "__main__":
    main()
