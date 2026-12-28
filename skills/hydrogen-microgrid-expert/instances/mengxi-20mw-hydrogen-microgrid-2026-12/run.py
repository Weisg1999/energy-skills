#!/usr/bin/env python3
"""Run the Mengxi 20 MW wind-PV-hydrogen microgrid instance pack.

Workflow:
  1. validate instance.json (meta, rule provenance, asset, data contract);
  2. read the 24 h synthetic profile (wind, PV, load, price);
  3. dispatch: electrolyser (minimum load) -> battery -> curtail; deficit:
     battery -> fuel cell -> grid;
  4. annualise the representative day (x365): generation, load, H2, curtailment;
  5. compute LCOH under two boundaries (electrolyser only; electrolyser +
     H2 storage + fuel cell) and project IRR/NPV;
  6. sweep electricity price x hydrogen price for LCOH and IRR.

All bundled numbers are synthetic grade D.  They are not an investment,
procurement, safety or regulatory opinion.
"""

from __future__ import annotations

import argparse
import csv
import json
import math
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
H2_LHV_KWH_PER_KG = 33.3  # grade A property
H2_STORAGE_FRACTION = 0.25  # initial H2 inventory as share of storage capacity


class ConfigError(ValueError):
    """Raised when the instance or input profile fails validation."""


def need(block: dict, key: str, path: str):
    if not isinstance(block, dict) or key not in block:
        raise ConfigError(f"{path} is missing {key}")
    return block[key]


def text(block: dict, key: str, path: str) -> str:
    value = need(block, key, path)
    if not isinstance(value, str) or not value.strip():
        raise ConfigError(f"{path}.{key} must be a non-empty string")
    return value.strip()


def number(value, path: str, low: float | None = None, high: float | None = None) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ConfigError(f"{path} must be a number")
    if not math.isfinite(value):
        raise ConfigError(f"{path} must be finite")
    if low is not None and value < low - 1e-12:
        raise ConfigError(f"{path} must be >= {low}")
    if high is not None and value > high + 1e-12:
        raise ConfigError(f"{path} must be <= {high}")
    return float(value)


def check_rule(rules: dict, name: str, report: dict) -> dict:
    block = need(rules, name, "rules")
    grade = text(block, "grade", f"rules.{name}")
    source = text(block, "source", f"rules.{name}")
    if grade not in {"A", "B", "C", "D", "A/B", "B/C", "C/D", "B/C/D"}:
        raise ConfigError(f"rules.{name}.grade {grade!r} is not a known grade")
    report["provenance"].append({"block": f"rules.{name}", "grade": grade, "source": source})
    return block


def validate(config: dict) -> dict:
    report = {"ok": True, "provenance": [], "checks": [], "warnings": []}
    meta = need(config, "meta", "instance")
    for key in ("instance_id", "province", "market", "entity_type", "rule_version",
                "data_cutoff", "grade", "scope", "disclaimer"):
        text(meta, key, "meta")

    rules = need(config, "rules", "instance")
    elz = check_rule(rules, "electrolyzer", report)
    storage = check_rule(rules, "storage", report)
    finance = check_rule(rules, "finance", report)
    grid = check_rule(rules, "grid", report)

    number(need(elz, "system_kwh_per_kg", "rules.electrolyzer"),
           "rules.electrolyzer.system_kwh_per_kg", 40, 75)
    number(need(elz, "min_load_ratio", "rules.electrolyzer"),
           "rules.electrolyzer.min_load_ratio", 0.05, 0.8)
    number(need(elz, "capex_cny_per_kw", "rules.electrolyzer"),
           "rules.electrolyzer.capex_cny_per_kw", 500, 20000)
    number(need(elz, "opex_ratio", "rules.electrolyzer"),
           "rules.electrolyzer.opex_ratio", 0.0, 0.1)

    number(need(storage, "h2_storage_capex_cny_per_kg", "rules.storage"),
           "rules.storage.h2_storage_capex_cny_per_kg", 0, 3000)
    number(need(storage, "fc_capex_cny_per_kw", "rules.storage"),
           "rules.storage.fc_capex_cny_per_kw", 500, 30000)
    number(need(storage, "fc_efficiency_lhv", "rules.storage"),
           "rules.storage.fc_efficiency_lhv", 0.3, 0.7)

    number(need(finance, "discount_rate", "rules.finance"),
           "rules.finance.discount_rate", 0.0, 0.3)
    number(need(finance, "life_years", "rules.finance"),
           "rules.finance.life_years", 5, 30)
    number(need(finance, "h2_price_cny_per_kg", "rules.finance"),
           "rules.finance.h2_price_cny_per_kg", 5, 100)
    number(need(finance, "electricity_opportunity_cny_per_kwh", "rules.finance"),
           "rules.finance.electricity_opportunity_cny_per_kwh", 0, 2)
    text(grid, "price_source", "rules.grid")

    asset = need(config, "asset", "instance")
    for key in ("wind_mw", "pv_mw", "load_mw", "electrolyzer_mw", "h2_storage_t",
                "fc_mw", "battery_mw", "battery_mwh"):
        number(need(asset, key, "asset"), f"asset.{key}", 0.0, 5000)
    if asset["electrolyzer_mw"] <= 0 or asset["load_mw"] <= 0:
        raise ConfigError("asset.electrolyzer_mw and asset.load_mw must be positive")
    if asset["battery_mwh"] <= 0:
        raise ConfigError("asset.battery_mwh must be positive")
    if asset["h2_storage_t"] <= 0:
        raise ConfigError("asset.h2_storage_t must be positive")

    contract = need(config, "data_contract", "instance")
    profile = need(contract, "profile", "data_contract")
    text(profile, "file", "data_contract.profile")
    fields = need(profile, "required_fields", "data_contract.profile")
    if not isinstance(fields, list) or not fields:
        raise ConfigError("data_contract.profile.required_fields must be a non-empty list")

    report["checks"].append(
        f"meta: {meta['instance_id']} / {meta['province']} / {meta['grade']}; "
        f"electrolyser {asset['electrolyzer_mw']} MW, H2 storage {asset['h2_storage_t']} t, "
        f"FC {asset['fc_mw']} MW, battery {asset['battery_mw']} MW/{asset['battery_mwh']} MWh"
    )
    report["checks"].append(
        f"electrolyser {elz['system_kwh_per_kg']} kWh/kg, min load {elz['min_load_ratio']:.0%}, "
        f"CAPEX {elz['capex_cny_per_kw']} CNY/kW"
    )
    report["checks"].append(
        f"finance: discount {finance['discount_rate']:.0%}, life {finance['life_years']:.0f} y, "
        f"H2 {finance['h2_price_cny_per_kg']} CNY/kg, power opp. "
        f"{finance['electricity_opportunity_cny_per_kwh']} CNY/kWh"
    )
    return report


def read_profile(path: Path, required: list[str]) -> list[dict]:
    if not path.exists():
        raise ConfigError(f"profile file not found: {path}")
    with path.open(newline="", encoding="utf-8") as handle:
        rows = list(csv.DictReader(handle))
    if len(rows) != 24:
        raise ConfigError(f"profile must have 24 hourly rows, found {len(rows)}")
    if not rows or any(field not in rows[0] for field in required):
        raise ConfigError(f"profile is missing required columns: {required}")
    out = []
    for index, row in enumerate(rows):
        try:
            item = {
                "hour": int(float(row["hour"])),
                "wind_mw": float(row["wind_mw"]),
                "pv_mw": float(row["pv_mw"]),
                "load_mw": float(row["load_mw"]),
                "price_cny_per_mwh": float(row["price_cny_per_mwh"]),
            }
        except (TypeError, ValueError) as exc:
            raise ConfigError(f"profile row {index + 1} has a non-numeric value") from exc
        if item["hour"] != index:
            raise ConfigError(f"profile hour must be 0..23 in order (got {item['hour']} at row {index + 1})")
        out.append(item)
    return out


def crf(rate: float, years: float) -> float:
    return rate * (1 + rate) ** years / ((1 + rate) ** years - 1)


def irr(cashflows: list[float]) -> float | None:
    def npv(rate: float) -> float:
        return sum(cf / (1 + rate) ** t for t, cf in enumerate(cashflows))

    low, high = -0.99, 1.0
    if npv(low) * npv(high) > 0:
        return None
    for _ in range(200):
        mid = (low + high) / 2
        if npv(low) * npv(mid) <= 0:
            high = mid
        else:
            low = mid
    return (low + high) / 2


def dispatch(config: dict, profile: list[dict]) -> tuple[list[dict], dict]:
    elz_rule = config["rules"]["electrolyzer"]
    st_rule = config["rules"]["storage"]
    asset = config["asset"]
    el_max = float(asset["electrolyzer_mw"])
    el_min = el_max * float(elz_rule["min_load_ratio"])
    kwh_per_kg = float(elz_rule["system_kwh_per_kg"])
    fc_mw = float(asset["fc_mw"])
    fc_kwh_per_kg_out = H2_LHV_KWH_PER_KG * float(st_rule["fc_efficiency_lhv"])
    bat_mw = float(asset["battery_mw"])
    bat_mwh = float(asset["battery_mwh"])
    eff = 0.90  # round-trip efficiency, grade D assumption
    soc = 0.0
    h2_kg = float(asset["h2_storage_t"]) * 1000.0 * H2_STORAGE_FRACTION
    h2_max = float(asset["h2_storage_t"]) * 1000.0
    rows: list[dict] = []
    totals = {"wind": 0.0, "pv": 0.0, "load": 0.0, "el": 0.0, "h2_prod": 0.0,
              "fc": 0.0, "grid": 0.0, "curt": 0.0, "bch": 0.0, "bdis": 0.0}

    for item in profile:
        net = item["wind_mw"] + item["pv_mw"] - item["load_mw"]
        el = ch = dis = fc = grid = curt = 0.0
        if net > 0:
            if net >= el_min:
                el = min(el_max, net)
            remaining = net - el
            # electrolyser may be capped by H2 storage headroom
            if el > 0:
                room_mwh = max(0.0, (h2_max - h2_kg)) / 1000.0 * kwh_per_kg
                if el * 1.0 > room_mwh:
                    el = max(0.0, room_mwh)
                if 0 < el < el_min:
                    el = 0.0
                remaining = net - el
            ch = min(bat_mw, remaining, max(0.0, bat_mwh - soc) / eff)
            soc += ch * eff
            remaining -= ch
            curt = max(0.0, remaining)
        elif net < 0:
            deficit = -net
            dis = min(bat_mw, deficit, soc * eff)
            soc -= dis / eff
            deficit -= dis
            available_mwh = h2_kg * fc_kwh_per_kg_out / 1000.0
            fc = min(fc_mw, deficit, available_mwh)
            h2_kg -= fc * 1000.0 / fc_kwh_per_kg_out
            deficit -= fc
            grid = max(0.0, deficit)

        h2_prod = el * 1000.0 / kwh_per_kg
        h2_kg += h2_prod
        rows.append({
            "hour": item["hour"],
            "wind_mw": round(item["wind_mw"], 2),
            "pv_mw": round(item["pv_mw"], 2),
            "load_mw": round(item["load_mw"], 2),
            "price_cny_per_mwh": round(item["price_cny_per_mwh"], 2),
            "net_mw": round(net, 2),
            "electrolyzer_mw": round(el, 2),
            "battery_charge_mw": round(ch, 2),
            "battery_discharge_mw": round(dis, 2),
            "fuel_cell_mw": round(fc, 2),
            "grid_mw": round(grid, 2),
            "curtail_mw": round(curt, 2),
            "h2_inventory_kg": round(h2_kg, 1),
            "h2_price_cny_per_mwh": round(item["price_cny_per_mwh"], 2),
        })
        totals["wind"] += item["wind_mw"]
        totals["pv"] += item["pv_mw"]
        totals["load"] += item["load_mw"]
        totals["el"] += el
        totals["h2_prod"] += h2_prod
        totals["fc"] += fc
        totals["grid"] += grid
        totals["curt"] += curt
        totals["bch"] += ch
        totals["bdis"] += dis

    totals["soc_end_mwh"] = round(soc, 2)
    totals["h2_end_kg"] = round(h2_kg, 1)
    return rows, totals


def economics(config: dict, totals: dict) -> dict:
    elz = config["rules"]["electrolyzer"]
    st = config["rules"]["storage"]
    fin = config["rules"]["finance"]
    asset = config["asset"]
    years = float(fin["life_years"])
    rate = float(fin["discount_rate"])
    elz_mw = float(asset["electrolyzer_mw"])
    fc_mw = float(asset["fc_mw"])
    storage_t = float(asset["h2_storage_t"])

    capex_elz = elz_mw * float(elz["capex_cny_per_kw"]) / 10.0      # 万元
    capex_h2 = storage_t * 1000.0 * float(st["h2_storage_capex_cny_per_kg"]) / 10000.0
    capex_fc = fc_mw * float(st["fc_capex_cny_per_kw"]) / 10.0       # 万元
    capex_sys = capex_elz + capex_h2 + capex_fc

    el_gwh = totals["el"] * 365.0 / 1000.0
    h2_t = totals["h2_prod"] * 365.0 / 1000.0
    elec_cost = el_gwh * float(fin["electricity_opportunity_cny_per_kwh"]) * 100.0  # 万元
    factor = crf(rate, years)
    om_elz = capex_elz * float(elz["opex_ratio"])
    om_sys = capex_sys * float(elz["opex_ratio"])

    ann_elz = capex_elz * factor + om_elz
    ann_sys = capex_sys * factor + om_sys
    lcoh_elz = (ann_elz + elec_cost) / h2_t * 10.0
    lcoh_sys = (ann_sys + elec_cost) / h2_t * 10.0

    h2_price = float(fin["h2_price_cny_per_kg"])
    revenue = h2_t * h2_price / 10.0
    net_cash = revenue - om_sys - elec_cost
    cashflows = [-capex_sys] + [net_cash] * int(years)
    project_irr = irr(cashflows)
    npv = -capex_sys + net_cash * (1 - (1 + rate) ** -years) / rate

    return {
        "capex_wan": {"electrolyser": capex_elz, "h2_storage": capex_h2,
                      "fuel_cell": capex_fc, "system": capex_sys},
        "annual": {
            "electrolyser_gwh": el_gwh,
            "h2_t": h2_t,
            "electricity_cost_wan": elec_cost,
            "om_electrolyser_wan": om_elz,
            "om_system_wan": om_sys,
            "annualized_electrolyser_wan": ann_elz,
            "annualized_system_wan": ann_sys,
            "lcoh_electrolyser_cny_per_kg": lcoh_elz,
            "lcoh_system_cny_per_kg": lcoh_sys,
        },
        "finance": {
            "h2_price_cny_per_kg": h2_price,
            "revenue_wan": revenue,
            "net_cash_wan": net_cash,
            "project_irr": project_irr,
            "npv_wan": npv,
            "discount_rate": rate,
            "life_years": years,
        },
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="Mengxi 20 MW wind-PV-hydrogen microgrid pack")
    parser.add_argument("--instance", type=Path, default=HERE / "instance.json")
    parser.add_argument("--out", type=Path, default=HERE / "out" / "demo")
    parser.add_argument("--check-config", action="store_true")
    parser.add_argument("--demo", action="store_true")
    args = parser.parse_args()

    try:
        config = json.loads(args.instance.read_text(encoding="utf-8"))
        report = validate(config)
    except (OSError, json.JSONDecodeError, ConfigError) as exc:
        print(f"[FAIL] {exc}", file=sys.stderr)
        return 1

    print("[check-config] ok")
    for item in report["checks"]:
        print("  -", item)
    for item in report["provenance"]:
        print(f"  - {item['block']} [{item['grade']}] {item['source']}")
    if args.check_config and not args.demo:
        return 0

    try:
        profile_path = (args.instance.parent / config["data_contract"]["profile"]["file"]).resolve()
        profile = read_profile(profile_path, config["data_contract"]["profile"]["required_fields"])
    except ConfigError as exc:
        print(f"[FAIL] {exc}", file=sys.stderr)
        return 1

    detail, totals = dispatch(config, profile)
    econ = economics(config, totals)
    asset = config["asset"]
    annual = {
        "wind_gwh": totals["wind"] * 365.0 / 1000.0,
        "pv_gwh": totals["pv"] * 365.0 / 1000.0,
        "load_gwh": totals["load"] * 365.0 / 1000.0,
        "electrolyser_gwh": totals["el"] * 365.0 / 1000.0,
        "h2_t": totals["h2_prod"] * 365.0 / 1000.0,
        "fuel_cell_gwh": totals["fc"] * 365.0 / 1000.0,
        "grid_gwh": totals["grid"] * 365.0 / 1000.0,
        "curtail_gwh": totals["curt"] * 365.0 / 1000.0,
        "curtail_rate": totals["curt"] / (totals["wind"] + totals["pv"]) * 100.0,
        "self_sufficiency": (1.0 - totals["grid"] / totals["load"]) * 100.0,
    }

    out_dir = args.out
    out_dir.mkdir(parents=True, exist_ok=True)

    with (out_dir / "dispatch.csv").open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(detail[0].keys()))
        writer.writeheader()
        writer.writerows(detail)

    lcoh_rows = [
        {"boundary": "electrolyser_only", "capex_wan": econ["capex_wan"]["electrolyser"],
         "annualized_wan": econ["annual"]["annualized_electrolyser_wan"],
         "electricity_cost_wan": econ["annual"]["electricity_cost_wan"],
         "h2_t": econ["annual"]["h2_t"],
         "lcoh_cny_per_kg": econ["annual"]["lcoh_electrolyser_cny_per_kg"]},
        {"boundary": "system_with_storage_and_fc", "capex_wan": econ["capex_wan"]["system"],
         "annualized_wan": econ["annual"]["annualized_system_wan"],
         "electricity_cost_wan": econ["annual"]["electricity_cost_wan"],
         "h2_t": econ["annual"]["h2_t"],
         "lcoh_cny_per_kg": econ["annual"]["lcoh_system_cny_per_kg"]},
    ]
    with (out_dir / "lcoh.csv").open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(lcoh_rows[0].keys()))
        writer.writeheader()
        writer.writerows(lcoh_rows)

    policy = config.get("policy", {}).get("sensitivity", {})
    elec_prices = [float(x) for x in policy.get("electricity_prices", [0.20, 0.30, 0.40])]
    h2_prices = [float(x) for x in policy.get("h2_prices", [20, 25, 30])]
    sens_rows = []
    h2_t = econ["annual"]["h2_t"]
    om_sys = econ["annual"]["om_system_wan"]
    capex_sys = econ["capex_wan"]["system"]
    rate = float(config["rules"]["finance"]["discount_rate"])
    years = float(config["rules"]["finance"]["life_years"])
    factor = crf(rate, years)
    for elec in elec_prices:
        elec_cost = econ["annual"]["electrolyser_gwh"] * elec * 100.0
        lcoh_elz = (econ["capex_wan"]["electrolyser"] * factor
                    + econ["annual"]["om_electrolyser_wan"] + elec_cost) / h2_t * 10.0
        lcoh_sys = (capex_sys * factor + om_sys + elec_cost) / h2_t * 10.0
        for h2_price in h2_prices:
            net = h2_t * h2_price / 10.0 - om_sys - elec_cost
            flows = [-capex_sys] + [net] * int(years)
            sens_rows.append({
                "electricity_price_cny_per_kwh": elec,
                "h2_price_cny_per_kg": h2_price,
                "lcoh_electrolyser_cny_per_kg": round(lcoh_elz, 2),
                "lcoh_system_cny_per_kg": round(lcoh_sys, 2),
                "net_cash_wan": round(net, 1),
                "irr": None if irr(flows) is None else round(irr(flows), 4),
                "npv_wan": round(-capex_sys + net * (1 - (1 + rate) ** -years) / rate, 1),
            })
    with (out_dir / "sensitivity.csv").open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(sens_rows[0].keys()))
        writer.writeheader()
        writer.writerows(sens_rows)

    summary = {
        "meta": config["meta"],
        "provenance": report["provenance"],
        "validation": report["checks"],
        "dispatch_totals": {key: round(value, 3) for key, value in totals.items()},
        "annual": {key: round(value, 3) for key, value in annual.items()},
        "lcoh": {
            "boundary_note": "electrolyser_only = electrolyser CAPEX + O&M + opportunity electricity; system_with_storage_and_fc adds H2 storage and fuel-cell CAPEX.",
            "electrolyser_cny_per_kg": round(econ["annual"]["lcoh_electrolyser_cny_per_kg"], 2),
            "system_cny_per_kg": round(econ["annual"]["lcoh_system_cny_per_kg"], 2),
            "electricity_opportunity_cny_per_kwh": config["rules"]["finance"]["electricity_opportunity_cny_per_kwh"],
        },
        "finance": {
            key: (None if isinstance(value, float) and math.isnan(value) else
                  (round(value, 4) if isinstance(value, float) else value))
            for key, value in econ["finance"].items()
        },
        "sensitivity_rows": len(sens_rows),
        "disclaimer": config["meta"]["disclaimer"],
    }
    (out_dir / "summary.json").write_text(
        json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")

    irr_text = "n/a" if econ["finance"]["project_irr"] is None else f"{econ['finance']['project_irr'] * 100:.1f}%"
    review = f"""# {config['meta']['instance_id']} · 复核表

> 全部为 D 级合成数据；不构成投资、采购、安全或合规意见。

| 项目 | 值 |
|---|---:|
| 代表日风电 / 光伏 | {annual['wind_gwh']:.1f} / {annual['pv_gwh']:.1f} GWh（年化） |
| 年负荷 | {annual['load_gwh']:.1f} GWh |
| 年电解槽用电 | {annual['electrolyser_gwh']:.1f} GWh |
| 年产氢 | {annual['h2_t']:.1f} t |
| 年弃电 / 弃电率 | {annual['curtail_gwh']:.1f} GWh / {annual['curtail_rate']:.1f}% |
| 自给率 | {annual['self_sufficiency']:.1f}% |
| LCOH（仅电解槽） | {econ['annual']['lcoh_electrolyser_cny_per_kg']:.1f} 元/kg |
| LCOH（含储氢+FC） | {econ['annual']['lcoh_system_cny_per_kg']:.1f} 元/kg |
| 年净现金流（氢 25 元/kg） | {econ['finance']['net_cash_wan']:.0f} 万元 |
| 项目 IRR / NPV@8% | {irr_text} / {econ['finance']['npv_wan']:.0f} 万元 |

## 口径提醒

1. 代表日 ×365 年化，未计季节/检修/衰减；真实项目应做 8,760 h 时序与极端场景。
2. 电费按机会成本 {config['rules']['finance']['electricity_opportunity_cny_per_kwh']} 元/kWh 计入；若弃电本来要弃掉且无外售，机会成本可设为 0，LCOH 会显著下降。
3. 两种 LCOH 边界不同：仅电解槽 vs 含储氢+FC；报告必须写明边界，不能混用。
4. 未计储运、认证、补贴、绿证/碳收益、辅助服务/需求响应与衰减/电堆更换。
"""
    (out_dir / "review.md").write_text(review, encoding="utf-8")

    print("\n[annual]")
    for key, value in annual.items():
        print(f"  {key}: {value:.2f}")
    print(f"  LCOH (electrolyser only): {econ['annual']['lcoh_electrolyser_cny_per_kg']:.2f} CNY/kg")
    print(f"  LCOH (system with storage+FC): {econ['annual']['lcoh_system_cny_per_kg']:.2f} CNY/kg")
    print(f"  net cash: {econ['finance']['net_cash_wan']:.1f} wan CNY; IRR: {irr_text}; NPV@8%: {econ['finance']['npv_wan']:.0f} wan CNY")
    print(f"\n[out] {out_dir}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
