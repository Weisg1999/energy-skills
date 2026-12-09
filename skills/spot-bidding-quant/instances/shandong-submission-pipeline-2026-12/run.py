#!/usr/bin/env python3
"""Run the Shandong submission-pipeline instance pack (execution layer).

The engine is local, the instance is local:

* ``instance.json`` holds the rule parameters, the execution profile, the
  simulated gateway and the deterministic fault script. A trader edits it; no
  code change is needed for another subject, batch or fault scenario.
* ``data/curve_demo.csv`` is the 96-point intent curve (3 segments per slot).
* ``data/clearing_demo.csv`` and ``data/meter_demo.csv`` are the clearing and
  metering tables used by the four-table bridge.

The pipeline is: quantise -> repair monotonicity -> clip to the declaration
limits -> build the declaration package and its canonical hash -> pre-submit
validation (V001-V016) -> idempotent submission against a simulated gateway ->
receipt reconciliation -> four-table bridge -> invariant checks.

Everything runs on a virtual clock with a deterministic fault script: the same
seed and the same script always reproduce the same trajectory. No system clock
and no random number generator are used.

All bundled numbers are synthetic grade D. They are not a market forecast, a
live trading signal or investment advice.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import re
import sys
from datetime import datetime, timedelta
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from pathlib import Path

HERE = Path(__file__).resolve().parent

ALLOWED_TRANSITIONS = {
    "DRAFT": {"VALIDATED", "FAILED"},
    "VALIDATED": {"SUBMITTED", "RETRY", "FAILED"},
    "SUBMITTED": {"ACKED", "RETRY", "FAILED"},
    "RETRY": {"SUBMITTED", "RETRY", "FAILED"},
    "ACKED": {"CLOSED"},
    "FAILED": {"CLOSED"},
    "CLOSED": set(),
}

SIDES = ("DISCHARGE", "CHARGE")


class ConfigError(ValueError):
    """Raised when the instance or an input file fails validation."""


class StateError(RuntimeError):
    """Raised on an illegal state transition."""


class Conflict(RuntimeError):
    """Raised when one business key carries two different payloads."""


class TimeoutOrUnknown(RuntimeError):
    """The gateway timed out; whether the declaration was accepted is unknown."""


class RetryableServerError(RuntimeError):
    """The gateway returned a retryable server error; nothing was accepted."""


def _need(mapping, key, path):
    if not isinstance(mapping, dict) or key not in mapping:
        raise ConfigError(f"{path}.{key} is required")
    return mapping[key]


def _text(mapping, key, path):
    value = _need(mapping, key, path)
    if not isinstance(value, str) or not value.strip():
        raise ConfigError(f"{path}.{key} must be a non-empty string")
    return value.strip()


def _int(mapping, key, path, minimum=None):
    value = _need(mapping, key, path)
    if isinstance(value, bool) or not isinstance(value, int):
        raise ConfigError(f"{path}.{key} must be an integer")
    if minimum is not None and value < minimum:
        raise ConfigError(f"{path}.{key} must be >= {minimum}")
    return value


def _dec(value, path):
    try:
        number = Decimal(str(value).strip())
    except (InvalidOperation, AttributeError, ValueError):
        raise ConfigError(f"{path} must be a decimal number")
    if not number.is_finite():
        raise ConfigError(f"{path} must be finite")
    return number


def _number(mapping, key, path, minimum=None):
    number = _dec(_need(mapping, key, path), f"{path}.{key}")
    if minimum is not None and number < Decimal(str(minimum)):
        raise ConfigError(f"{path}.{key} must be >= {minimum}")
    return number


def _bool(mapping, key, path):
    value = _need(mapping, key, path)
    if not isinstance(value, bool):
        raise ConfigError(f"{path}.{key} must be true or false")
    return value


def _parse_iso(text, path):
    try:
        return datetime.fromisoformat(str(text).strip())
    except ValueError:
        raise ConfigError(f"{path} must be an ISO 8601 timestamp with offset")


def _fmt(value, places):
    step = Decimal(1).scaleb(-places)
    return str(Decimal(value).quantize(step, rounding=ROUND_HALF_UP))


def _write_csv(path, rows, fields):
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields)
        writer.writeheader()
        for row in rows:
            writer.writerow({key: row.get(key, "") for key in fields})


def _jitter(key, attempt, max_seconds):
    digest = hashlib.sha256(f"{key}:{attempt}".encode("utf-8")).hexdigest()
    return int(digest[:8], 16) % (max_seconds + 1)


class VirtualClock:
    """Deterministic clock: only explicit advances move it forward."""

    def __init__(self, start):
        self.now = start

    def advance(self, seconds):
        self.now = self.now + timedelta(seconds=int(seconds))


class LimitLedger:
    """Reserve -> commit -> release ledger for the shared energy limit."""

    def __init__(self, total):
        self.total = Decimal(total)
        self.reserved = {}
        self.committed = {}

    def available(self):
        return self.total - sum(self.reserved.values(), Decimal(0)) - sum(
            self.committed.values(), Decimal(0)
        )

    def reserve(self, key, amount):
        amount = Decimal(amount)
        if amount > self.available():
            raise ConfigError(
                f"limit ledger: need {amount} MWh but only {self.available()} MWh available"
            )
        self.reserved[key] = self.reserved.get(key, Decimal(0)) + amount

    def commit(self, key, amount):
        self.reserved.pop(key, None)
        self.committed[key] = self.committed.get(key, Decimal(0)) + Decimal(amount)

    def release(self, key):
        self.reserved.pop(key, None)

    def committed_total(self):
        return sum(self.committed.values(), Decimal(0))

    def reserved_total(self):
        return sum(self.reserved.values(), Decimal(0))


class Store:
    """Business-key store with a unique-constraint emulation and a lease."""

    def __init__(self):
        self.rows = {}
        self.leases = {}
        self.log = []

    def get_or_create(self, key, request_hash):
        row = self.rows.get(key)
        if row is None:
            row = {
                "business_key": key,
                "request_hash": request_hash,
                "state": "DRAFT",
                "attempts": 0,
                "receipt_id": None,
                "ack_mismatch": False,
                "disposition": None,
            }
            self.rows[key] = row
            self.log.append(
                {
                    "at": None,
                    "business_key": key,
                    "from": "",
                    "to": "DRAFT",
                    "reason": "CREATED",
                    "attempt": 0,
                }
            )
        elif row["request_hash"] != request_hash:
            raise Conflict(f"same business key, different payload: {key}")
        return row

    def move(self, row, state, reason, clock, attempt=None):
        current = row["state"]
        if state not in ALLOWED_TRANSITIONS[current]:
            raise StateError(f"illegal transition {current} -> {state} ({reason})")
        row["state"] = state
        self.log.append(
            {
                "at": clock.now.isoformat(),
                "business_key": row["business_key"],
                "from": current,
                "to": state,
                "reason": reason,
                "attempt": row["attempts"] if attempt is None else attempt,
            }
        )

    def acquire_lease(self, key, owner, ttl_seconds, clock):
        lease = self.leases.get(key)
        if lease and lease["owner"] != owner and lease["expires_at"] > clock.now:
            return False
        self.leases[key] = {
            "owner": owner,
            "expires_at": clock.now + timedelta(seconds=int(ttl_seconds)),
        }
        return True


def validate_instance(config):
    """Validate every block and return a provenance report."""
    meta = _need(config, "meta", "instance")
    for key in (
        "instance_id",
        "province",
        "market",
        "entity_type",
        "rule_version",
        "data_cutoff",
        "grade",
        "scope",
        "disclaimer",
    ):
        _text(meta, key, "meta")
    units = _need(meta, "units", "meta")
    for key in ("power", "energy", "price"):
        _text(units, key, "meta.units")

    rules = _need(config, "rules", "instance")
    execution = _need(config, "execution", "instance")
    gateway = _need(config, "gateway", "instance")
    faults = _need(config, "faults", "instance")
    data_contract = _need(config, "data_contract", "instance")

    provenance = []
    for name in ("spot", "curve_requirements", "submission"):
        block = _need(rules, name, "rules")
        provenance.append(
            {
                "block": f"rules.{name}",
                "grade": _text(block, "grade", f"rules.{name}"),
                "source": _text(block, "source", f"rules.{name}"),
            }
        )
    for name, block in (
        ("execution", execution),
        ("gateway", gateway),
        ("faults", faults),
        ("data_contract", data_contract),
    ):
        provenance.append(
            {
                "block": name,
                "grade": _text(block, "grade", name),
                "source": _text(block, "source", name),
            }
        )

    spot = rules["spot"]
    mtu = _int(spot, "market_time_unit_min", "rules.spot", 1)
    points = _int(spot, "points_per_day", "rules.spot", 1)
    if points * mtu != 24 * 60:
        raise ConfigError(
            f"rules.spot.points_per_day ({points}) does not match 24*60/{mtu}"
        )
    declare_floor = _number(spot, "declare_floor_cny_per_mwh", "rules.spot")
    declare_cap = _number(spot, "declare_cap_cny_per_mwh", "rules.spot")
    clear_floor = _number(spot, "clear_floor_cny_per_mwh", "rules.spot")
    clear_cap = _number(spot, "clear_cap_cny_per_mwh", "rules.spot")
    if not (clear_floor <= declare_floor < declare_cap <= clear_cap):
        raise ConfigError(
            "limits must satisfy clear_floor <= declare_floor < declare_cap <= clear_cap"
        )

    segments = _int(execution, "segments_per_slot", "execution", 1)
    decimals = _need(execution, "payload_decimals", "execution")
    volume_places = _int(decimals, "volume", "execution.payload_decimals", 0)
    price_places = _int(decimals, "price", "execution.payload_decimals", 0)
    precision = _need(execution, "demo_precision", "execution")
    price_step = _number(precision, "price_cny_per_mwh", "execution.demo_precision")
    qty_step = _number(precision, "quantity_mw", "execution.demo_precision")
    mono_tol = _number(
        precision, "monotonic_tolerance_cny_per_mwh", "execution.demo_precision", 0
    )
    if price_step <= 0 or qty_step <= 0:
        raise ConfigError("execution.demo_precision steps must be positive")

    limits = _need(execution, "limits", "execution")
    max_qty = _number(limits, "max_quantity_mw_per_slot", "execution.limits", 0)
    min_qty = _number(limits, "min_quantity_mw_per_segment", "execution.limits", 0)
    energy_limit = _number(limits, "daily_energy_limit_mwh", "execution.limits", 0)

    approval = _need(execution, "approval", "execution")
    for key in ("approval_id", "reviewer_a", "reviewer_b", "approver", "approved_at"):
        _text(approval, key, "execution.approval")
    _parse_iso(approval["approved_at"], "execution.approval.approved_at")

    decision_time = _parse_iso(
        _text(execution, "decision_time_local", "execution"), "execution.decision_time_local"
    )
    deadline = _parse_iso(
        _text(execution, "demo_deadline_local", "execution"), "execution.demo_deadline_local"
    )
    if deadline <= decision_time:
        raise ConfigError("execution.demo_deadline_local must be after decision_time_local")
    delivery_date = _text(execution, "delivery_date", "execution")
    if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", delivery_date):
        raise ConfigError("execution.delivery_date must be YYYY-MM-DD")

    gateway_cfg = {
        "timeout_seconds": _int(gateway, "timeout_seconds", "gateway", 0),
        "submit_latency_seconds": _int(gateway, "submit_latency_seconds", "gateway", 0),
        "query_latency_seconds": _int(gateway, "query_latency_seconds", "gateway", 0),
        "max_attempts": _int(gateway, "max_attempts", "gateway", 1),
        "backoff_base_seconds": _int(gateway, "backoff_base_seconds", "gateway", 0),
        "backoff_max_seconds": _int(gateway, "backoff_max_seconds", "gateway", 0),
        "jitter_max_seconds": _int(gateway, "jitter_max_seconds", "gateway", 0),
        "lease_ttl_seconds": _int(gateway, "lease_ttl_seconds", "gateway", 1),
        "dedupe_by_business_key": _bool(gateway, "dedupe_by_business_key", "gateway"),
    }
    if _text(gateway, "mode", "gateway") != "simulated":
        raise ConfigError("gateway.mode must be 'simulated' in this pack")

    events = _need(faults, "events", "faults")
    if not isinstance(events, list) or not events:
        raise ConfigError("faults.events must be a non-empty list")
    seen_ids = set()
    for event in events:
        event_id = _text(event, "id", "faults.events")
        if event_id in seen_ids:
            raise ConfigError(f"duplicate fault id: {event_id}")
        seen_ids.add(event_id)
        target = _text(event, "target", "faults.events")
        if target not in {"submit", "ack"}:
            raise ConfigError(f"faults.events[{event_id}].target must be submit or ack")
        _text(event, "kind", "faults.events")
        if target == "submit":
            _int(event, "attempt", "faults.events", 1)
    _int(faults, "seed", "faults", 0)

    for name in ("curve", "clearing", "meter"):
        block = _need(data_contract, name, "data_contract")
        _text(block, "file", f"data_contract.{name}")
        fields = _need(block, "required_fields", f"data_contract.{name}")
        if not isinstance(fields, list) or not fields:
            raise ConfigError(f"data_contract.{name}.required_fields must be a non-empty list")

    warnings = []
    for block_name in ("curve_requirements", "submission"):
        block = rules[block_name]
        for key, value in block.items():
            if value is None:
                warnings.append(f"rules.{block_name}.{key} 为 null（待核实），本包不填估算值")
    if not gateway_cfg["dedupe_by_business_key"]:
        warnings.append(
            "gateway.dedupe_by_business_key=false：模拟机构侧不按业务键去重，"
            "重发前必须先查单；真实语义待核实"
        )

    return {
        "provenance": provenance,
        "warnings": warnings,
        "points": points,
        "mtu_min": mtu,
        "mtu_h": Decimal(mtu) / Decimal(60),
        "declare_floor": declare_floor,
        "declare_cap": declare_cap,
        "segments": segments,
        "volume_places": volume_places,
        "price_places": price_places,
        "price_step": price_step,
        "qty_step": qty_step,
        "mono_tol": mono_tol,
        "max_qty": max_qty,
        "min_qty": min_qty,
        "energy_limit": energy_limit,
        "decision_time": decision_time,
        "deadline": deadline,
        "delivery_date": delivery_date,
        "gateway": gateway_cfg,
        "reserve_seconds": _int(execution, "deadline_reserve_min", "execution", 0) * 60,
    }


def _read_rows(path, required_fields, label):
    path = Path(path)
    if not path.exists():
        raise ConfigError(f"{label} file not found: {path}")
    with path.open("r", encoding="utf-8-sig", newline="") as handle:
        reader = csv.DictReader(handle)
        missing = [field for field in required_fields if field not in (reader.fieldnames or [])]
        if missing:
            raise ConfigError(f"{label} missing columns: {', '.join(missing)}")
        rows = [row for row in reader if any((value or "").strip() for value in row.values())]
    if not rows:
        raise ConfigError(f"{label} has no data rows")
    return rows


def read_curve(path, config, report):
    contract = config["data_contract"]["curve"]
    rows = _read_rows(path, contract["required_fields"], "curve")
    segments = report["segments"]
    dates = {row["date"].strip() for row in rows}
    if len(dates) != 1:
        raise ConfigError("curve must contain exactly one trading day")
    date = dates.pop()
    if date != report["delivery_date"]:
        raise ConfigError(
            f"curve date {date} does not match execution.delivery_date {report['delivery_date']}"
        )
    side_enum = set(contract.get("side_enum") or SIDES)
    parsed = []
    for index, row in enumerate(rows):
        slot = _dec(row["slot"], f"curve[{index}].slot")
        if slot != int(slot) or int(slot) != index:
            raise ConfigError(f"curve slot must be contiguous from 0; got {row['slot']} at row {index}")
        side = row["side"].strip().upper()
        if side not in side_enum:
            raise ConfigError(f"curve[{index}].side must be one of {sorted(side_enum)}")
        published_at = _parse_iso(row["published_at"], f"curve[{index}].published_at")
        quantities = []
        prices = []
        for seg in range(1, segments + 1):
            quantities.append(_dec(row[f"q{seg}_mw"], f"curve[{index}].q{seg}_mw"))
            prices.append(
                _dec(row[f"p{seg}_cny_per_mwh"], f"curve[{index}].p{seg}_cny_per_mwh")
            )
        parsed.append(
            {
                "slot": index,
                "start": row["start"].strip(),
                "end": row["end"].strip(),
                "side": side,
                "published_at": published_at,
                "raw_qty": quantities,
                "raw_price": prices,
            }
        )
    if len(parsed) != report["points"]:
        raise ConfigError(
            f"curve must contain {report['points']} points, got {len(parsed)}"
        )
    return {"date": date, "rows": parsed}


def read_side_table(path, config, key, report, label):
    contract = config["data_contract"][key]
    rows = _read_rows(path, contract["required_fields"], label)
    dates = {row["date"].strip() for row in rows}
    if len(dates) != 1:
        raise ConfigError(f"{label} must contain exactly one trading day")
    if dates.pop() != report["delivery_date"]:
        raise ConfigError(f"{label} date does not match execution.delivery_date")
    table = {}
    for index, row in enumerate(rows):
        slot = _dec(row["slot"], f"{label}[{index}].slot")
        if slot != int(slot):
            raise ConfigError(f"{label}[{index}].slot must be an integer")
        table[int(slot)] = {
            field: _dec(row[field], f"{label}[{index}].{field}")
            for field in contract["required_fields"]
            if field not in {"date", "slot"}
        }
    if len(table) != report["points"]:
        raise ConfigError(f"{label} must contain {report['points']} points")
    return table


def build_declaration(curve, config, report):
    """Quantise, repair monotonicity, clip prices, then build the package."""
    execution = config["execution"]
    price_step = report["price_step"]
    qty_step = report["qty_step"]
    mono_tol = report["mono_tol"]
    floor = report["declare_floor"]
    cap = report["declare_cap"]
    repairs = []
    points = []

    for row in curve["rows"]:
        quantities = []
        prices = []
        actions = []
        for seg in range(report["segments"]):
            raw_q = row["raw_qty"][seg]
            raw_p = row["raw_price"][seg]
            q = raw_q.quantize(qty_step, rounding=ROUND_HALF_UP)
            p = raw_p.quantize(price_step, rounding=ROUND_HALF_UP)
            action = "NONE"
            detail = ""
            if q != raw_q or p != raw_p:
                action = "QUANTIZED"
                detail = f"q {raw_q}->{q}; p {raw_p}->{p}"
            quantities.append(q)
            prices.append(p)
            actions.append([action, detail])

        for seg in range(1, report["segments"]):
            previous = prices[seg - 1]
            current = prices[seg]
            violation = (
                current - previous if row["side"] == "DISCHARGE" else previous - current
            )
            if violation > 0:
                if violation <= mono_tol:
                    prices[seg] = previous
                    actions[seg][0] = "REPAIRED_MONOTONIC"
                    actions[seg][1] = (
                        f"violation {violation} <= tolerance {mono_tol}; clamped to {previous}"
                    )
                else:
                    actions[seg][0] = "MONOTONIC_VIOLATION"
                    actions[seg][1] = (
                        f"violation {violation} > tolerance {mono_tol}; not repaired"
                    )

        for seg in range(report["segments"]):
            price = prices[seg]
            if price > cap:
                overshoot = price - cap
                if overshoot <= price_step:
                    prices[seg] = cap
                    actions[seg][0] = "CLIPPED_PRICE"
                    actions[seg][1] = f"overshoot {overshoot} <= step {price_step}; clipped to {cap}"
                else:
                    actions[seg][0] = "PRICE_OUT_OF_RANGE"
                    actions[seg][1] = f"overshoot {overshoot} > step {price_step}; not clipped"
            elif price < floor:
                overshoot = floor - price
                if overshoot <= price_step:
                    prices[seg] = floor
                    actions[seg][0] = "CLIPPED_PRICE"
                    actions[seg][1] = f"overshoot {overshoot} <= step {price_step}; clipped to {floor}"
                else:
                    actions[seg][0] = "PRICE_OUT_OF_RANGE"
                    actions[seg][1] = f"overshoot {overshoot} > step {price_step}; not clipped"

        cumulative = Decimal(0)
        for seg in range(report["segments"]):
            cumulative += quantities[seg]
            repairs.append(
                {
                    "slot": row["slot"],
                    "start": row["start"],
                    "side": row["side"],
                    "segment": seg + 1,
                    "raw_qty_mw": str(row["raw_qty"][seg]),
                    "raw_price_cny_per_mwh": str(row["raw_price"][seg]),
                    "final_qty_mw": str(quantities[seg]),
                    "final_price_cny_per_mwh": str(prices[seg]),
                    "cumulative_qty_mw": str(cumulative),
                    "action": actions[seg][0],
                    "detail": actions[seg][1],
                }
            )

        start_dt = datetime.fromisoformat(
            f"{report['delivery_date']}T{row['start']}:00{execution['timezone']}"
        )
        end_dt = start_dt + timedelta(minutes=report["mtu_min"])
        points.append(
            {
                "start": start_dt.isoformat(),
                "end": end_dt.isoformat(),
                "side": row["side"],
                "segments": [
                    {
                        "volume": _fmt(quantities[seg], report["volume_places"]),
                        "price": _fmt(prices[seg], report["price_places"]),
                    }
                    for seg in range(report["segments"])
                ],
            }
        )

    business_key = execution["business_key_template"].format(
        subject=execution["subject_id"],
        market_id=execution["market_id"],
        product=execution["product"],
        delivery_date=report["delivery_date"],
        resource=execution["resource_id"],
        batch=execution["batch_id"],
    )
    package = {
        "schema_version": execution["schema_version"],
        "market": {"id": execution["market_id"], "product": execution["product"]},
        "delivery_date": report["delivery_date"],
        "subject": {"id": execution["subject_id"], "resource": execution["resource_id"]},
        "business_key": business_key,
        "timezone": execution["timezone"],
        "interval": {
            "granularity_minutes": report["mtu_min"],
            "expected_count": report["points"],
        },
        "price_unit": config["meta"]["units"]["price"],
        "volume_unit": config["meta"]["units"]["power"],
        "points": points,
        "versions": {
            "rule": config["meta"]["rule_version"],
            "template": execution["template_version"],
            "model": execution["model_version"],
            "params": execution["params_version"],
            "data_snapshot": execution["data_snapshot"],
        },
    }
    request_hash = canonical_hash(package)
    return {"package": package, "request_hash": request_hash, "repairs": repairs}


def canonical_hash(payload):
    """Hash the normalised business payload; volatile metadata is excluded."""
    blob = json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    return "sha256:" + hashlib.sha256(blob.encode("utf-8")).hexdigest()


def declared_energy_mwh(package, report):
    total = Decimal(0)
    for point in package["points"]:
        for segment in point["segments"]:
            total += Decimal(segment["volume"])
    return total * report["mtu_h"]


def validate_package(package, request_hash, config, report, clock, ledger):
    """Run the pre-submit rule catalogue and return the findings."""
    findings = []
    execution = config["execution"]
    points = package["points"]
    floor = report["declare_floor"]
    cap = report["declare_cap"]

    def add(rule_id, severity, reason, detail, disposition):
        findings.append(
            {
                "rule_id": rule_id,
                "severity": severity,
                "reason_code": reason,
                "detail": detail,
                "disposition": disposition,
            }
        )

    if len(points) != package["interval"]["expected_count"]:
        add("V001", "BLOCK", "MISSING_INTERVAL", f"{len(points)} points", "补齐并重新生成快照")
    else:
        add("V001", "INFO", "INTERVAL_COMPLETE", f"{len(points)} points", "通过")

    starts = [point["start"] for point in points]
    granularity = timedelta(minutes=report["mtu_min"])
    duplicates = len(starts) != len(set(starts))
    contiguous = all(
        datetime.fromisoformat(starts[i + 1]) - datetime.fromisoformat(starts[i]) == granularity
        for i in range(len(starts) - 1)
    )
    if duplicates or not contiguous:
        add("V002", "BLOCK", "DUPLICATE_INTERVAL", "starts are duplicated or not contiguous", "去重或重建曲线")
    else:
        add("V002", "INFO", "INTERVAL_UNIQUE", "starts unique and contiguous", "通过")

    out_of_range = []
    for point in points:
        for segment in point["segments"]:
            price = Decimal(segment["price"])
            if price < floor or price > cap:
                out_of_range.append(f"{point['start']} {price}")
    if out_of_range:
        add("V003", "BLOCK", "PRICE_OUT_OF_RANGE", "; ".join(out_of_range[:5]), "退回修改，不得默认强提")
    else:
        add("V003", "INFO", "PRICE_IN_RANGE", f"{floor} ~ {cap}", "通过")

    volume_issues = []
    for point in points:
        cumulative = Decimal(0)
        for segment in point["segments"]:
            volume = Decimal(segment["volume"])
            cumulative += volume
            if volume < report["min_qty"]:
                volume_issues.append(f"{point['start']} segment {volume} < {report['min_qty']}")
        if cumulative > report["max_qty"]:
            volume_issues.append(f"{point['start']} cumulative {cumulative} > {report['max_qty']}")
    if volume_issues:
        add("V004", "BLOCK", "VOLUME_OUT_OF_RANGE", "; ".join(volume_issues[:5]), "重算可行域并复核")
    else:
        add("V004", "INFO", "VOLUME_IN_RANGE", f"<= {report['max_qty']} MW/slot", "通过")

    add("V005", "NOT_APPLICABLE", "ENERGY_BALANCE_NOT_MODELED", "本包不做 SOC 与能量平衡", "由策略层实例负责")

    ramp_limit = execution["limits"].get("ramp_mw_per_slot")
    if ramp_limit is None:
        add("V006", "SKIPPED", "RAMP_LIMIT_UNVERIFIED", "爬坡限值待核实，未填不估算", "核实后补入 limits.ramp_mw_per_slot")
    else:
        add("V006", "SKIPPED", "RAMP_NOT_IMPLEMENTED", "本包未实现爬坡校验", "由策略层实例负责")

    add("V007", "NOT_APPLICABLE", "NO_CONTRACT", "本包不含合约覆盖", "合约口径见策略层实例")

    needed = declared_energy_mwh(package, report)
    if needed > ledger.available():
        add("V008", "BLOCK", "CREDIT_LIMIT_EXCEEDED", f"need {needed} MWh > available {ledger.available()} MWh", "停止提交，按信用与授权流程处置")
    else:
        add("V008", "INFO", "LIMIT_AVAILABLE", f"need {needed} MWh of {ledger.total} MWh", "通过")

    worst_case = (
        report["gateway"]["max_attempts"]
        * (report["gateway"]["timeout_seconds"] + report["gateway"]["backoff_max_seconds"])
        + report["reserve_seconds"]
    )
    if clock.now + timedelta(seconds=worst_case) > report["deadline"]:
        add("V009", "BLOCK", "DEADLINE_TOO_CLOSE", f"worst case {worst_case}s from {clock.now.isoformat()}", "转应急/人工通道并登记")
    else:
        add("V009", "INFO", "DEADLINE_OK", f"worst case {worst_case}s", "通过")

    late = []
    for row in report["curve_rows"]:
        if row["published_at"] > report["decision_time"]:
            late.append(f"slot {row['slot']} published_at {row['published_at'].isoformat()}")
    if late:
        add("V010", "BLOCK", "LOOKAHEAD_DETECTED", "; ".join(late[:5]), "弃用数据并回滚可复现版本")
    else:
        add("V010", "INFO", "LOOKAHEAD_CLEAR", f"decision {report['decision_time'].isoformat()}", "通过")

    units = config["meta"]["units"]
    if package["price_unit"] != units["price"] or package["volume_unit"] != units["power"]:
        add("V011", "BLOCK", "UNIT_MISMATCH", f"{package['price_unit']} / {package['volume_unit']}", "停止整批，换算后全量重跑")
    else:
        add("V011", "INFO", "UNIT_OK", f"{package['price_unit']} / {package['volume_unit']}", "通过")

    versions = package["versions"]
    missing_versions = [key for key, value in versions.items() if not str(value).strip()]
    if missing_versions or versions.get("rule") != config["meta"]["rule_version"]:
        add("V012", "BLOCK", "VERSION_MISMATCH", ", ".join(missing_versions) or "rule version drift", "锁定适用版本后重算")
    else:
        add("V012", "INFO", "VERSION_OK", ", ".join(sorted(versions)), "通过")

    negatives = [
        f"{point['start']} {segment['price']}"
        for point in points
        for segment in point["segments"]
        if Decimal(segment["price"]) < 0
    ]
    if negatives:
        ack = execution.get("warn_acknowledgements", {}).get("V013")
        if ack:
            add("V013", "INFO", "NEGATIVE_PRICE_ACKNOWLEDGED", f"{len(negatives)} segments; ack by {ack.get('by')}", "已确认，保留负价")
        else:
            add("V013", "WARN", "NEGATIVE_PRICE_REVIEW", f"{len(negatives)} segments", "复核策略；禁止仅因负数拦截")
    else:
        add("V013", "INFO", "NO_NEGATIVE_PRICE", "0 segments", "通过")

    structure_issues = []
    for point in points:
        if len(point["segments"]) != report["segments"]:
            structure_issues.append(f"{point['start']} segments {len(point['segments'])}")
            continue
        prices = [Decimal(segment["price"]) for segment in point["segments"]]
        for index in range(1, len(prices)):
            violation = (
                prices[index] - prices[index - 1]
                if point["side"] == "DISCHARGE"
                else prices[index - 1] - prices[index]
            )
            if violation > 0:
                structure_issues.append(f"{point['start']} monotonic violation {violation}")
    if structure_issues:
        add("V014", "BLOCK", "CURVE_INVALID", "; ".join(structure_issues[:5]), "按市场模板重建")
    else:
        add("V014", "INFO", "CURVE_OK", f"{report['segments']} segments, monotone", "通过")

    schema_issues = []
    volume_pattern = re.compile(rf"^-?\d+\.\d{{{report['volume_places']}}}$")
    price_pattern = re.compile(rf"^-?\d+\.\d{{{report['price_places']}}}$")
    for point in points:
        if point["side"] not in SIDES:
            schema_issues.append(f"{point['start']} side {point['side']}")
        for segment in point["segments"]:
            if not volume_pattern.match(segment["volume"]) or not price_pattern.match(segment["price"]):
                schema_issues.append(f"{point['start']} decimal places")
    if canonical_hash(package) != request_hash:
        schema_issues.append("canonical hash mismatch")
    if schema_issues:
        add("V015", "BLOCK", "SCHEMA_INVALID", "; ".join(schema_issues[:5]), "修复适配器或源数据")
    else:
        add("V015", "INFO", "SCHEMA_OK", f"volume {report['volume_places']} dp / price {report['price_places']} dp", "通过")

    approval = execution["approval"]
    approval_issues = []
    if not approval.get("dual_review"):
        approval_issues.append("dual_review is false")
    if approval["reviewer_a"] == approval["reviewer_b"]:
        approval_issues.append("reviewers are not independent")
    if approval["approver"] in {approval["reviewer_a"], approval["reviewer_b"]}:
        approval_issues.append("approver is also a reviewer")
    if _parse_iso(approval["approved_at"], "execution.approval.approved_at") > report["decision_time"]:
        approval_issues.append("approved after the decision time")
    if approval_issues:
        add("V016", "BLOCK", "APPROVAL_INVALID", "; ".join(approval_issues), "退回授权链，禁止发送")
    else:
        add("V016", "INFO", "APPROVAL_OK", approval["approval_id"], "通过")

    return findings


class SimulatedGateway:
    """Deterministic gateway: same fault script, same trajectory."""

    def __init__(self, config, report, clock):
        self.clock = clock
        self.report = report
        self.cfg = report["gateway"]
        self.dedupe = self.cfg["dedupe_by_business_key"]
        self.faults = config["faults"]["events"]
        self.records = []
        self.submit_calls = 0
        self.query_calls = 0
        self._receipt_seq = 0

    def _fault(self, target, attempt=None):
        for event in self.faults:
            if event["target"] != target:
                continue
            if target == "submit" and event.get("attempt") != attempt:
                continue
            return event
        return None

    def _accept(self, package, request_hash):
        key = package["business_key"]
        if self.dedupe:
            for record in self.records:
                if record["business_key"] == key:
                    return record
        self._receipt_seq += 1
        record = {
            "receipt_id": f"RCPT-{self._receipt_seq:04d}",
            "business_key": key,
            "request_hash": request_hash,
            "accepted_at": self.clock.now.isoformat(),
            "slot_count": len(package["points"]),
            "total_mwh": str(declared_energy_mwh(package, self.report)),
        }
        record["content_hash"] = hashlib.sha256(
            json.dumps(
                {k: record[k] for k in ("receipt_id", "business_key", "request_hash", "slot_count", "total_mwh")},
                sort_keys=True,
                ensure_ascii=False,
            ).encode("utf-8")
        ).hexdigest()[:16]
        self.records.append(record)
        return record

    def submit(self, package, request_hash):
        self.submit_calls += 1
        self.clock.advance(self.cfg["submit_latency_seconds"])
        fault = self._fault("submit", self.submit_calls)
        kind = fault["kind"] if fault else None
        if kind == "server_5xx":
            raise RetryableServerError(fault["id"])
        record = self._accept(package, request_hash)
        if kind == "timeout_after_accept":
            raise TimeoutOrUnknown(fault["id"])
        return record["receipt_id"]

    def query_by_business_key(self, key):
        self.query_calls += 1
        self.clock.advance(self.cfg["query_latency_seconds"])
        return [record for record in self.records if record["business_key"] == key]

    def deliver_receipts(self):
        events = [dict(record) for record in self.records]
        for event in self.faults:
            if event["target"] != "ack":
                continue
            if event["kind"] == "duplicate_ack" and events:
                events.insert(1, dict(events[0]))
            elif event["kind"] == "orphan_ack":
                events.append(
                    {
                        "receipt_id": "RCPT-9999",
                        "business_key": events[0]["business_key"].rsplit("|", 1)[0] + "|batch-99"
                        if events
                        else "unknown|batch-99",
                        "request_hash": "sha256:orphan-not-a-real-digest",
                        "accepted_at": self.clock.now.isoformat(),
                        "slot_count": 96,
                        "total_mwh": "0",
                        "content_hash": "orphan0000000000",
                    }
                )
            elif event["kind"] == "out_of_order_ack":
                events.reverse()
        return events


def submit_once(package, request_hash, config, report, store, gateway, clock, ledger, policy):
    """Idempotent submission: query before resending, respect the deadline reserve."""
    key = package["business_key"]
    row = store.get_or_create(key, request_hash)
    if row["state"] in {"ACKED", "CLOSED", "FAILED"}:
        return row
    if row["state"] == "DRAFT":
        store.move(row, "VALIDATED", "PRECHECK_PASSED", clock)
    if not store.acquire_lease(key, "worker-1", report["gateway"]["lease_ttl_seconds"], clock):
        return row

    needed = declared_energy_mwh(package, report)
    ledger.reserve(key, needed)

    delay = report["gateway"]["backoff_base_seconds"]
    while row["attempts"] < report["gateway"]["max_attempts"]:
        if clock.now + timedelta(seconds=report["reserve_seconds"]) >= report["deadline"]:
            store.move(row, "FAILED", "DEADLINE_RESERVE_EXHAUSTED", clock)
            return row
        try:
            if policy == "query-first":
                prior = gateway.query_by_business_key(key)
                if prior:
                    row["receipt_id"] = prior[0]["receipt_id"]
                    store.move(row, "SUBMITTED", "QUERY_FOUND", clock)
                    return row
            row["attempts"] += 1
            receipt_id = gateway.submit(package, request_hash)
            row["receipt_id"] = receipt_id
            store.move(row, "SUBMITTED", "SUBMIT_OK", clock)
            return row
        except TimeoutOrUnknown:
            store.move(row, "RETRY", "TIMEOUT_UNKNOWN", clock)
            if policy == "query-first":
                prior = gateway.query_by_business_key(key)
                if prior:
                    row["receipt_id"] = prior[0]["receipt_id"]
                    store.move(row, "SUBMITTED", "QUERY_FOUND", clock)
                    return row
        except RetryableServerError:
            store.move(row, "RETRY", "SERVER_5XX", clock)
        if row["attempts"] >= report["gateway"]["max_attempts"]:
            break
        clock.advance(
            min(delay, report["gateway"]["backoff_max_seconds"])
            + _jitter(key, row["attempts"], report["gateway"]["jitter_max_seconds"])
        )
        delay *= 2

    store.move(row, "FAILED", "RETRY_EXHAUSTED", clock)
    return row


def process_receipts(events, store, package, request_hash, report, clock):
    stats = {"acked": 0, "duplicate_ack": 0, "ignored_after_ack": 0, "orphan": 0, "mismatch": 0}
    orphans = []
    seen = {}
    expected_mwh = str(declared_energy_mwh(package, report))
    for event in events:
        if event["receipt_id"] in seen:
            if seen[event["receipt_id"]] == event["content_hash"]:
                stats["duplicate_ack"] += 1
            else:
                stats["mismatch"] += 1
            continue
        seen[event["receipt_id"]] = event["content_hash"]
        row = store.rows.get(event["business_key"])
        if row is None:
            stats["orphan"] += 1
            orphans.append(event)
            continue
        if row["state"] == "ACKED":
            stats["ignored_after_ack"] += 1
            continue
        if row["state"] == "RETRY":
            store.move(row, "SUBMITTED", "ACK_ARRIVED", clock)
        if row["state"] != "SUBMITTED":
            stats["mismatch"] += 1
            continue
        if (
            event["request_hash"] != request_hash
            or event["slot_count"] != len(package["points"])
            or event["total_mwh"] != expected_mwh
        ):
            stats["mismatch"] += 1
            row["ack_mismatch"] = True
            continue
        row["receipt_id"] = event["receipt_id"]
        store.move(row, "ACKED", "ACK_CONSISTENT", clock)
        stats["acked"] += 1
    return stats, orphans


def reconcile_accepted(gateway, package, request_hash):
    key = package["business_key"]
    records = gateway.query_by_business_key(key)
    rows = []
    matched = 0
    for index, record in enumerate(records, start=1):
        if record["request_hash"] != request_hash:
            status = "HASH_MISMATCH"
        elif index > 1:
            status = "DUPLICATE_ACCEPTED"
        else:
            status = "MATCHED"
            matched += 1
        rows.append(
            {
                "receipt_id": record["receipt_id"],
                "business_key": record["business_key"],
                "accepted_at": record["accepted_at"],
                "request_hash": record["request_hash"],
                "status": status,
            }
        )
    return rows, records, matched


def build_bridge(package, request_hash, records, report, clearing, meter):
    """Four-table bridge: declaration -> accepted -> cleared -> metered."""
    mtu_h = report["mtu_h"]
    declared = {}
    for slot, point in enumerate(package["points"]):
        total = sum((Decimal(segment["volume"]) for segment in point["segments"]), Decimal(0))
        declared[slot] = {"side": point["side"], "mw": total}

    accepted_count = len([r for r in records if r["request_hash"] == request_hash])
    buckets = []
    totals = {
        "declared_mwh": Decimal(0),
        "accepted_mwh": Decimal(0),
        "cleared_mwh": Decimal(0),
        "metered_mwh": Decimal(0),
    }
    money = {"execution": Decimal(0), "market": Decimal(0), "metering": Decimal(0)}

    for slot in sorted(declared):
        entry = declared[slot]
        side = entry["side"]
        declared_mwh = entry["mw"] * mtu_h
        accepted_mwh = declared_mwh * accepted_count
        if clearing is not None:
            cleared_mw = clearing[slot][f"cleared_{side.lower()}_mw"]
            price = clearing[slot]["cleared_price_cny_per_mwh"]
        else:
            cleared_mw = accepted_mwh / mtu_h if accepted_count else Decimal(0)
            price = Decimal(0)
        cleared_mwh = cleared_mw * mtu_h
        if meter is not None:
            metered_mwh = meter[slot][f"metered_{side.lower()}_mwh"]
        else:
            metered_mwh = cleared_mwh

        totals["declared_mwh"] += declared_mwh
        totals["accepted_mwh"] += accepted_mwh
        totals["cleared_mwh"] += cleared_mwh
        totals["metered_mwh"] += metered_mwh

        execution_delta = accepted_mwh - declared_mwh
        market_delta = cleared_mwh - accepted_mwh
        metering_delta = metered_mwh - cleared_mwh
        money["execution"] += execution_delta * price
        money["market"] += market_delta * price
        money["metering"] += metering_delta * price

        buckets.append(
            {
                "slot": slot,
                "side": side,
                "declared_mwh": str(declared_mwh),
                "accepted_mwh": str(accepted_mwh),
                "cleared_mwh": str(cleared_mwh),
                "metered_mwh": str(metered_mwh),
                "reference_price_cny_per_mwh": str(price),
                "execution_delta_mwh": str(execution_delta),
                "market_delta_mwh": str(market_delta),
                "metering_delta_mwh": str(metering_delta),
            }
        )

    total_delta = totals["metered_mwh"] - totals["declared_mwh"]
    bucket_sum = sum((Decimal(b["execution_delta_mwh"]) for b in buckets), Decimal(0)) + sum(
        (Decimal(b["market_delta_mwh"]) for b in buckets), Decimal(0)
    ) + sum((Decimal(b["metering_delta_mwh"]) for b in buckets), Decimal(0))
    residual = total_delta - bucket_sum

    cent = Decimal("0.01")
    summary = {
        "totals_mwh": {key: str(value) for key, value in totals.items()},
        "deltas_mwh": {
            "execution": str(totals["accepted_mwh"] - totals["declared_mwh"]),
            "market": str(totals["cleared_mwh"] - totals["accepted_mwh"]),
            "metering": str(totals["metered_mwh"] - totals["cleared_mwh"]),
        },
        "buckets_cny": {
            key: str(value.quantize(cent, rounding=ROUND_HALF_UP)) for key, value in money.items()
        },
        "total_delta_mwh": str(total_delta),
        "residual_mwh": str(residual),
        "accepted_records": accepted_count,
    }
    return buckets, summary


def check_invariants(store, gateway, ledger, package, request_hash):
    """Executable monitors for the five invariants of the execution layer."""
    violations = []
    records = [r for r in gateway.records if r["business_key"] == package["business_key"]]
    effective = [r for r in records if r["request_hash"] == request_hash]
    if len(effective) > 1:
        violations.append(
            {
                "invariant": "INV-1",
                "detail": f"同一业务键存在 {len(effective)} 笔有效申报",
            }
        )

    for entry in store.log:
        if entry["from"] == "ACKED" and entry["to"] in {"SUBMITTED", "RETRY"}:
            violations.append({"invariant": "INV-2", "detail": f"ACKED 回退到 {entry['to']}"})

    for row in store.rows.values():
        if row["state"] in {"RETRY", "SUBMITTED"} and row["business_key"] in ledger.committed:
            violations.append(
                {
                    "invariant": "INV-3",
                    "detail": f"{row['business_key']} 结果未知却被计入已申报量",
                }
            )
        if row["ack_mismatch"]:
            violations.append(
                {
                    "invariant": "INV-3",
                    "detail": f"{row['business_key']} 回执字段不符，未按未申报处置",
                }
            )

    identity = ledger.available() + ledger.reserved_total() + ledger.committed_total()
    if identity != ledger.total:
        violations.append(
            {
                "invariant": "INV-4",
                "detail": f"账本恒等式 {identity} != 总额 {ledger.total}",
            }
        )

    accepted_mwh = Decimal(0)
    for record in records:
        if record["request_hash"] == request_hash:
            accepted_mwh += Decimal(record["total_mwh"])
    if ledger.committed_total() != accepted_mwh:
        violations.append(
            {
                "invariant": "INV-5",
                "detail": f"账本已提交 {ledger.committed_total()} MWh != 网关受理 {accepted_mwh} MWh",
            }
        )
    return violations


def write_review(path, config, report, package, request_hash, findings, submit_allowed, state_log, stats, orphans, reconcile_rows, bridge_summary, violations, policy):
    execution = config["execution"]
    lines = [
        f"# 申报执行流水线复核表 · {config['meta']['instance_id']}",
        "",
        f"> 交易日 {report['delivery_date']}｜业务键 `{package['business_key']}`｜重试策略 `{policy}`",
        f"> {config['meta']['disclaimer']}",
        "",
        "## 1. 来源与未核实项",
        "",
        "| 块 | 级别 | 来源 |",
        "|---|---|---|",
    ]
    for item in report["provenance"]:
        lines.append(f"| {item['block']} | {item['grade']} | {item['source']} |")
    lines += ["", "未核实与告警：", ""]
    for warning in report["warnings"]:
        lines.append(f"- {warning}")
    lines += [
        "",
        "## 2. 阶梯化与修复",
        "",
        f"- 量化：量 {report['qty_step']} MW、价格 {report['price_step']} CNY/MWh（D 级占位）",
        f"- 单调修复容差：{report['mono_tol']} CNY/MWh；超出容差不修复，直接按 V014 拦截",
        f"- 价越限仅在越界 ≤ 量化步长时裁剪；原始意图越限按 V003 拦截，不默认强提",
        f"- 规范化哈希：`{request_hash}`",
        "",
        "## 3. 提交前校验",
        "",
        "| 规则 | 级别 | 原因码 | 明细 | 处置 |",
        "|---|---|---|---|---|",
    ]
    for finding in findings:
        lines.append(
            f"| {finding['rule_id']} | {finding['severity']} | {finding['reason_code']} | {finding['detail']} | {finding['disposition']} |"
        )
    lines += [
        "",
        f"**是否允许提交**：{'是' if submit_allowed else '否'}",
        "",
        "## 4. 状态机与提交",
        "",
        "| 时间（虚拟时钟） | 从 | 到 | 原因 | 尝试 |",
        "|---|---|---|---|---:|",
    ]
    for entry in state_log:
        lines.append(
            f"| {entry['at'] or '—'} | {entry['from'] or '—'} | {entry['to']} | {entry['reason']} | {entry['attempt']} |"
        )
    lines += [
        "",
        "## 5. 回执对账",
        "",
        f"- 受理记录 {len(reconcile_rows)} 条；ACK 一致 {stats['acked']}，重复回执 {stats['duplicate_ack']}，"
        f"已 ACK 后忽略 {stats['ignored_after_ack']}，孤儿 {stats['orphan']}，字段不符 {stats['mismatch']}",
        "",
        "| 受理号 | 状态 | 受理时间 |",
        "|---|---|---|",
    ]
    for row in reconcile_rows:
        lines.append(f"| {row['receipt_id']} | {row['status']} | {row['accepted_at']} |")
    if orphans:
        lines += ["", "孤儿回执（按未申报处置并登记）：", ""]
        for event in orphans:
            lines.append(f"- `{event['receipt_id']}` → `{event['business_key']}`")
    lines += ["", "## 6. 四表差异桥", ""]
    if bridge_summary is None:
        lines.append("未提供出清或计量表，本轮不出差异桥。")
    else:
        lines += [
            "| 桶 | 电量差（MWh） | 金额（CNY，按参考价） |",
            "|---|---:|---:|",
            f"| 执行层（申报→受理） | {bridge_summary['deltas_mwh']['execution']} | {bridge_summary['buckets_cny']['execution']} |",
            f"| 市场层（受理→出清） | {bridge_summary['deltas_mwh']['market']} | {bridge_summary['buckets_cny']['market']} |",
            f"| 计量层（出清→计量） | {bridge_summary['deltas_mwh']['metering']} | {bridge_summary['buckets_cny']['metering']} |",
            "",
            f"申报 {bridge_summary['totals_mwh']['declared_mwh']} → 受理 {bridge_summary['totals_mwh']['accepted_mwh']}"
            f" → 出清 {bridge_summary['totals_mwh']['cleared_mwh']} → 计量 {bridge_summary['totals_mwh']['metered_mwh']} MWh。",
            f"总差异 {bridge_summary['total_delta_mwh']} MWh，残差 {bridge_summary['residual_mwh']} MWh（应为 0）。",
        ]
    lines += ["", "## 7. 不变量检查", ""]
    if not violations:
        lines.append("五条不变量全部通过。")
    else:
        for violation in violations:
            lines.append(f"- **{violation['invariant']}**：{violation['detail']}")
    lines += [
        "",
        "## 8. 三个复核问题",
        "",
        "1. 执行层差异能否归因到具体原因码（超时未查单、重复受理、字段不符、孤儿回执）？",
        "2. 未核实项（段数、单调性、精度、截止、改单与幂等语义）是否已在当期接口文档中核对？未核对前不得把本包参数当现行值。",
        "3. 若出现重复受理或孤儿申报，是否已按异常事件单登记并转人工处置？",
        "",
        "## 9. 边界",
        "",
        "- 本包只覆盖执行层；策略优化、出清仿真与结算科目分解不在范围内。",
        "- 模拟网关与故障脚本为 D 级合成，不对应任何真实通道或机构行为。",
        f"- 截止时刻为 D 级占位（{execution['demo_deadline_local']}），非山东现行申报截止时刻。",
        "",
    ]
    path.write_text("\n".join(lines), encoding="utf-8")


def run_pipeline(instance_path, curve_path, clearing_path, meter_path, out_dir, policy, decision_override, max_attempts, disposition):
    config = json.loads(Path(instance_path).read_text(encoding="utf-8"))
    report = validate_instance(config)
    if decision_override:
        report["decision_time"] = _parse_iso(decision_override, "--decision-time")
    if max_attempts:
        report["gateway"]["max_attempts"] = int(max_attempts)

    curve = read_curve(curve_path, config, report)
    report["curve_rows"] = curve["rows"]
    clearing = (
        read_side_table(clearing_path, config, "clearing", report, "clearing")
        if clearing_path
        else None
    )
    meter = (
        read_side_table(meter_path, config, "meter", report, "meter") if meter_path else None
    )

    built = build_declaration(curve, config, report)
    package = built["package"]
    request_hash = built["request_hash"]

    clock = VirtualClock(report["decision_time"])
    ledger = LimitLedger(report["energy_limit"])
    findings = validate_package(package, request_hash, config, report, clock, ledger)
    blocks = [f for f in findings if f["severity"] == "BLOCK"]
    warns = [f for f in findings if f["severity"] == "WARN"]
    submit_allowed = not blocks and not warns

    store = Store()
    gateway = SimulatedGateway(config, report, clock)
    stats = {"acked": 0, "duplicate_ack": 0, "ignored_after_ack": 0, "orphan": 0, "mismatch": 0}
    orphans = []
    receipt_events = []
    reconcile_rows = []
    bridge_buckets = []
    bridge_summary = None
    violations = []
    row = None

    if submit_allowed:
        row = submit_once(package, request_hash, config, report, store, gateway, clock, ledger, policy)
        if row["state"] == "SUBMITTED":
            receipt_events = gateway.deliver_receipts()
            stats, orphans = process_receipts(
                receipt_events, store, package, request_hash, report, clock
            )
            if row["state"] == "ACKED":
                ledger.commit(row["business_key"], declared_energy_mwh(package, report))
        if row["state"] == "FAILED" and disposition:
            row["disposition"] = disposition
            store.move(row, "CLOSED", "MANUAL_DISPOSITION", clock)
        reconcile_rows, records, _ = reconcile_accepted(gateway, package, request_hash)
        if clearing is not None and meter is not None:
            bridge_buckets, bridge_summary = build_bridge(
                package, request_hash, records, report, clearing, meter
            )
        violations = check_invariants(store, gateway, ledger, package, request_hash)

    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "declaration.json").write_text(
        json.dumps(
            {
                "request_hash": request_hash,
                "submit_allowed": submit_allowed,
                "package": package,
            },
            ensure_ascii=False,
            indent=2,
        ),
        encoding="utf-8",
    )
    _write_csv(
        out_dir / "repair_report.csv",
        built["repairs"],
        [
            "slot",
            "start",
            "side",
            "segment",
            "raw_qty_mw",
            "raw_price_cny_per_mwh",
            "final_qty_mw",
            "final_price_cny_per_mwh",
            "cumulative_qty_mw",
            "action",
            "detail",
        ],
    )
    _write_csv(
        out_dir / "validation.csv",
        findings,
        ["rule_id", "severity", "reason_code", "detail", "disposition"],
    )
    _write_csv(
        out_dir / "state_log.csv",
        store.log,
        ["at", "business_key", "from", "to", "reason", "attempt"],
    )
    _write_csv(
        out_dir / "accepted_records.csv",
        reconcile_rows,
        ["receipt_id", "business_key", "accepted_at", "request_hash", "status"],
    )
    _write_csv(
        out_dir / "receipts.csv",
        receipt_events,
        [
            "receipt_id",
            "business_key",
            "accepted_at",
            "request_hash",
            "slot_count",
            "total_mwh",
            "content_hash",
        ],
    )
    if bridge_buckets:
        _write_csv(
            out_dir / "bridge.csv",
            bridge_buckets,
            [
                "slot",
                "side",
                "declared_mwh",
                "accepted_mwh",
                "cleared_mwh",
                "metered_mwh",
                "reference_price_cny_per_mwh",
                "execution_delta_mwh",
                "market_delta_mwh",
                "metering_delta_mwh",
            ],
        )
        (out_dir / "bridge.json").write_text(
            json.dumps(bridge_summary, ensure_ascii=False, indent=2), encoding="utf-8"
        )
    _write_csv(out_dir / "invariants.csv", violations, ["invariant", "detail"])

    write_review(
        out_dir / "review.md",
        config,
        report,
        package,
        request_hash,
        findings,
        submit_allowed,
        store.log,
        stats,
        orphans,
        reconcile_rows,
        bridge_summary,
        violations,
        policy,
    )

    summary = {
        "instance_id": config["meta"]["instance_id"],
        "delivery_date": report["delivery_date"],
        "business_key": package["business_key"],
        "request_hash": request_hash,
        "retry_policy": policy,
        "submit_allowed": submit_allowed,
        "final_state": row["state"] if row else "NOT_SUBMITTED",
        "findings": {
            "block": len(blocks),
            "warn": len(warns),
            "info": len([f for f in findings if f["severity"] == "INFO"]),
        },
        "gateway_calls": {
            "submit": gateway.submit_calls,
            "query": gateway.query_calls,
        },
        "receipts": stats,
        "accepted_records": len(reconcile_rows),
        "bridge": bridge_summary,
        "invariant_violations": violations,
        "warnings": report["warnings"],
        "files": {
            "declaration": "declaration.json",
            "repair_report": "repair_report.csv",
            "validation": "validation.csv",
            "state_log": "state_log.csv",
            "accepted_records": "accepted_records.csv",
            "receipts": "receipts.csv",
            "bridge": "bridge.json" if bridge_summary else None,
            "invariants": "invariants.csv",
            "review": "review.md",
        },
    }
    (out_dir / "summary.json").write_text(
        json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    return summary, out_dir


def _resolve(config, key, override=None):
    if override:
        return Path(override)
    path = Path(config["data_contract"][key]["file"])
    return path if path.is_absolute() else HERE / path


def main(argv=None):
    parser = argparse.ArgumentParser(description="Shandong submission-pipeline instance runner")
    parser.add_argument("--instance", default=str(HERE / "instance.json"))
    parser.add_argument("--curve", help="intent curve CSV")
    parser.add_argument("--clearing", help="clearing CSV; omit to skip the market bucket")
    parser.add_argument("--meter", help="metering CSV; omit to skip the metering bucket")
    parser.add_argument("--out", help="output directory")
    parser.add_argument("--demo", action="store_true", help="use the bundled synthetic demo data")
    parser.add_argument(
        "--demo-blocked",
        action="store_true",
        help="use the bundled curve that must be blocked before submission",
    )
    parser.add_argument("--check-config", action="store_true", help="validate and print provenance")
    parser.add_argument(
        "--retry-policy",
        choices=("query-first", "naive"),
        default="query-first",
        help="naive resends after a timeout without querying first",
    )
    parser.add_argument("--decision-time", help="override execution.decision_time_local (ISO 8601)")
    parser.add_argument("--max-attempts", type=int, help="override gateway.max_attempts")
    parser.add_argument("--disposition", help="manual disposition recorded when a row ends in FAILED")
    args = parser.parse_args(argv)

    try:
        config = json.loads(Path(args.instance).read_text(encoding="utf-8"))
        report = validate_instance(config)
    except (OSError, json.JSONDecodeError, ConfigError) as exc:
        print(f"配置校验失败：{exc}", file=sys.stderr)
        return 1

    if args.check_config:
        print(f"配置校验通过：{config['meta']['instance_id']}")
        for item in report["provenance"]:
            print(f"  {item['block']:<28} {item['grade']:<5} {item['source']}")
        for warning in report["warnings"]:
            print(f"  warning: {warning}")
        return 0

    if args.demo or args.demo_blocked:
        curve_name = "curve_blocked_demo.csv" if args.demo_blocked else "curve_demo.csv"
        curve_path = HERE / "data" / curve_name
        clearing_path = _resolve(config, "clearing")
        meter_path = _resolve(config, "meter")
        suffix = "demo-blocked" if args.demo_blocked else "demo"
        if args.retry_policy == "naive" and not args.demo_blocked:
            suffix = "demo-naive"
        out_dir = Path(args.out) if args.out else HERE / "out" / suffix
    else:
        if not args.curve:
            print("必须提供 --curve，或使用 --demo / --demo-blocked", file=sys.stderr)
            return 1
        curve_path = Path(args.curve)
        clearing_path = Path(args.clearing) if args.clearing else None
        meter_path = Path(args.meter) if args.meter else None
        out_dir = Path(args.out) if args.out else HERE / "out" / "run"

    try:
        summary, out_dir = run_pipeline(
            args.instance,
            curve_path,
            clearing_path,
            meter_path,
            out_dir,
            args.retry_policy,
            args.decision_time,
            args.max_attempts,
            args.disposition,
        )
    except (ConfigError, StateError, Conflict) as exc:
        print(f"运行失败：{exc}", file=sys.stderr)
        return 1

    print(f"实例：{summary['instance_id']} / 交付日 {summary['delivery_date']}")
    print(f"业务键：{summary['business_key']}")
    print(f"请求哈希：{summary['request_hash']}")
    print(
        f"校验：BLOCK {summary['findings']['block']} / WARN {summary['findings']['warn']} / "
        f"INFO {summary['findings']['info']}；允许提交：{'是' if summary['submit_allowed'] else '否'}"
    )
    print(f"终态：{summary['final_state']}（重试策略 {summary['retry_policy']}）")
    print(
        f"回执：ACK {summary['receipts']['acked']} / 重复 {summary['receipts']['duplicate_ack']} / "
        f"已 ACK 后忽略 {summary['receipts']['ignored_after_ack']} / 孤儿 {summary['receipts']['orphan']} / "
        f"不符 {summary['receipts']['mismatch']}；受理记录 {summary['accepted_records']} 条"
    )
    if summary["bridge"]:
        print(
            f"差异桥：总差异 {summary['bridge']['total_delta_mwh']} MWh，"
            f"残差 {summary['bridge']['residual_mwh']} MWh"
        )
    if summary["invariant_violations"]:
        for violation in summary["invariant_violations"]:
            print(f"不变量违反 {violation['invariant']}：{violation['detail']}")
    print(f"输出目录：{out_dir}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
