#!/usr/bin/env python3
"""Regenerate the synthetic demo CSVs for this instance.

The demo is deterministic so the review sheet stays reproducible: no random
number generator, no system clock. It is grade D: not a forecast, not a market
sample and not investment advice.

    python make_demo.py

Writes ``data/curve_demo.csv`` (passes validation), ``data/curve_blocked_demo.csv``
(must be blocked before submission), ``data/clearing_demo.csv`` and
``data/meter_demo.csv``.
"""

from __future__ import annotations

import csv
import json
import math
from decimal import Decimal, ROUND_HALF_UP
from pathlib import Path

HERE = Path(__file__).resolve().parent
CONFIG = json.loads((HERE / "instance.json").read_text(encoding="utf-8"))
DELIVERY_DATE = CONFIG["execution"]["delivery_date"]
PUBLISHED_AT = "2026-12-09T08:30:00+08:00"
POINTS = CONFIG["rules"]["spot"]["points_per_day"]
MTU_MIN = CONFIG["rules"]["spot"]["market_time_unit_min"]
QTY_STEP = Decimal(str(CONFIG["execution"]["demo_precision"]["quantity_mw"]))
SEGMENTS = CONFIG["execution"]["segments_per_slot"]


def base_price(slot):
    """Synthetic intraday shape: night low, morning peak, midday trough, evening peak."""
    hour = slot * MTU_MIN / 60.0
    if hour < 6:
        price = 180.0
    elif hour < 9:
        price = 520.0
    elif hour < 11:
        price = 330.0
    elif hour < 12:
        price = 60.0
    elif hour < 14:
        price = -30.0
    elif hour < 15:
        price = 60.0
    elif hour < 17:
        price = 380.0
    elif hour < 21:
        price = 700.0
    else:
        price = 260.0
    return price + 20.0 * math.sin(2.0 * math.pi * slot / POINTS)


def side_for(price):
    return "CHARGE" if price < 300.0 else "DISCHARGE"


def intent(slot):
    price = base_price(slot)
    side = side_for(price)
    quantities = [Decimal("10"), Decimal("15"), Decimal("15")]
    if side == "CHARGE":
        prices = [Decimal(f"{price - 10:.2f}"), Decimal(f"{price - 5:.2f}"), Decimal(f"{price:.2f}")]
    else:
        prices = [Decimal(f"{price + 12:.2f}"), Decimal(f"{price + 6:.2f}"), Decimal(f"{price:.2f}")]
    return side, quantities, prices


def clock_text(slot):
    minutes = slot * MTU_MIN
    return f"{minutes // 60:02d}:{minutes % 60:02d}"


def end_text(slot):
    minutes = (slot + 1) * MTU_MIN
    if minutes >= 24 * 60:
        return "24:00"
    return f"{minutes // 60:02d}:{minutes % 60:02d}"


def build_rows(blocked):
    rows = []
    for slot in range(POINTS):
        side, quantities, prices = intent(slot)
        published_at = PUBLISHED_AT

        if blocked:
            if slot == 5:
                published_at = "2026-12-09T09:30:00+08:00"
            if slot == 60:
                prices[1] = prices[0] + Decimal("20.00")
            if slot == 70:
                quantities = [Decimal("40"), Decimal("40"), Decimal("40")]
            if slot == 80:
                prices[0] = Decimal("1350.00")
            if slot == 90:
                quantities[0] = Decimal("0.04")
        else:
            if slot == 12:
                quantities[0] = Decimal("20.04")
            if slot == 45:
                prices[1] = prices[0] - Decimal("0.014")
            if slot == 70:
                prices[0] = Decimal("1300.006")

        row = {
            "date": DELIVERY_DATE,
            "slot": slot,
            "start": clock_text(slot),
            "end": end_text(slot),
            "published_at": published_at,
            "side": side,
        }
        for index in range(SEGMENTS):
            row[f"q{index + 1}_mw"] = str(quantities[index])
            row[f"p{index + 1}_cny_per_mwh"] = str(prices[index])
        rows.append(row)
    return rows


def declared_mw(row):
    """Same quantisation rule as run.py, so the bridge's declared side matches."""
    total = Decimal(0)
    for index in range(SEGMENTS):
        total += Decimal(row[f"q{index + 1}_mw"]).quantize(QTY_STEP, rounding=ROUND_HALF_UP)
    return total


def build_side_tables(rows):
    clearing = []
    meter = []
    for row in rows:
        slot = int(row["slot"])
        side = row["side"]
        declared = declared_mw(row)
        factor = Decimal("0.92") if slot % 7 == 0 else Decimal("1.00")
        cleared = (declared * factor).quantize(Decimal("0.1"), rounding=ROUND_HALF_UP)
        price = Decimal(f"{base_price(slot):.2f}")
        energy = cleared * Decimal(MTU_MIN) / Decimal(60)
        if slot % 11 == 0:
            energy = energy * Decimal("0.99")
        energy = energy.quantize(Decimal("0.001"), rounding=ROUND_HALF_UP)

        clearing.append(
            {
                "date": DELIVERY_DATE,
                "slot": slot,
                "cleared_discharge_mw": str(cleared if side == "DISCHARGE" else Decimal("0.0")),
                "cleared_charge_mw": str(cleared if side == "CHARGE" else Decimal("0.0")),
                "cleared_price_cny_per_mwh": str(price),
            }
        )
        meter.append(
            {
                "date": DELIVERY_DATE,
                "slot": slot,
                "metered_discharge_mwh": str(energy if side == "DISCHARGE" else Decimal("0.000")),
                "metered_charge_mwh": str(energy if side == "CHARGE" else Decimal("0.000")),
            }
        )
    return clearing, meter


def write(path, rows, fields):
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)


def main():
    data_dir = HERE / "data"
    data_dir.mkdir(parents=True, exist_ok=True)
    curve_fields = CONFIG["data_contract"]["curve"]["required_fields"]
    clearing_fields = CONFIG["data_contract"]["clearing"]["required_fields"]
    meter_fields = CONFIG["data_contract"]["meter"]["required_fields"]

    clean_rows = build_rows(blocked=False)
    blocked_rows = build_rows(blocked=True)
    clearing, meter = build_side_tables(clean_rows)

    write(data_dir / "curve_demo.csv", clean_rows, curve_fields)
    write(data_dir / "curve_blocked_demo.csv", blocked_rows, curve_fields)
    write(data_dir / "clearing_demo.csv", clearing, clearing_fields)
    write(data_dir / "meter_demo.csv", meter, meter_fields)

    print(f"已生成 {POINTS} 点意图曲线（通过版）与拦截版各一份")
    print(f"已生成出清表与计量表（交付日 {DELIVERY_DATE}）")


if __name__ == "__main__":
    main()
