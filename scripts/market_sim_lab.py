"""Five-bus DC market simulation lab (SCED, LMP, N-1, ATC, SCUC, bidding game).

This is a teaching sandbox, not a production market-clearing engine. It is
deliberately small so every number can be traced by hand:

* 5 buses, 6 DC lines, 4 generators (3 thermal + 1 wind), 4 load buses;
* DC power flow with bus 1 as slack; PTDF matrix built from line reactances;
* SCED as a linear program (scipy.optimize.linprog) with load shedding at a
  high penalty so infeasible cases are reported, not hidden;
* LMP by load perturbation (re-solve with +1 MW at each bus); this avoids
  sign-convention mistakes in LP duals and is cheap for five buses;
* N-1 by removing each line and re-clearing;
* ATC by binary search with a virtual generator at the source bus;
* SCUC by enumerating commitment states over three periods, with min up/down,
  startup and no-load costs;
* a joint multi-period LP with a battery (SOC, efficiency, terminal stock) and
  ramp limits, whose commitment is still enumerated outside the LP;
* day-ahead versus real-time two-settlement on top of that joint model, with
  LMPs by load perturbation under a fixed commitment;
* a discrete bidding game, a sticky best-response variant and a Cournot
  equilibrium for contrast.

All data are synthetic grade D. Nothing here is a price forecast, settlement
instruction or trading recommendation.
"""

from __future__ import annotations

import argparse
import itertools
import json
from dataclasses import dataclass, field

import numpy as np
from scipy.optimize import linprog


EPS = 1e-7
SHED_COST = 5000.0  # yuan/MWh, high enough to be a last resort


@dataclass(frozen=True)
class Bus:
    name: str
    load: float = 0.0


@dataclass(frozen=True)
class Line:
    name: str
    from_bus: int
    to_bus: int
    x: float
    limit: float


@dataclass(frozen=True)
class Generator:
    name: str
    bus: int
    pmin: float
    pmax: float
    cost: float


@dataclass(frozen=True)
class Storage:
    name: str
    bus: int
    power: float
    energy: float
    eta_charge: float
    eta_discharge: float
    soc_min: float
    soc_max: float
    soc_initial: float


@dataclass
class Network:
    buses: list[Bus]
    lines: list[Line]
    generators: list[Generator]

    def ptdf(self) -> np.ndarray:
        """Line-by-bus PTDF matrix, slack at bus 0 (column 0 is zero)."""
        n = len(self.buses)
        m = len(self.lines)
        b = np.zeros((n, n))
        for line in self.lines:
            y = 1.0 / line.x
            i, j = line.from_bus, line.to_bus
            b[i, i] += y
            b[j, j] += y
            b[i, j] -= y
            b[j, i] -= y
        b_red = b[1:, 1:]
        try:
            inv = np.linalg.inv(b_red)
        except np.linalg.LinAlgError as exc:
            raise ValueError("network is islanded; check line set") from exc
        ptdf = np.zeros((m, n))
        for row, line in enumerate(self.lines):
            a = np.zeros(n)
            a[line.from_bus] = 1.0
            a[line.to_bus] = -1.0
            ptdf[row, 1:] = (1.0 / line.x) * (a[1:] @ inv)
        return ptdf

    def without_line(self, name: str) -> "Network":
        return Network(self.buses, [l for l in self.lines if l.name != name], self.generators)

    def gen_bus_matrix(self) -> np.ndarray:
        matrix = np.zeros((len(self.buses), len(self.generators)))
        for col, gen in enumerate(self.generators):
            matrix[gen.bus, col] = 1.0
        return matrix


def _line_matrices(net: Network) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    ptdf = net.ptdf()
    gen_bus = net.gen_bus_matrix()
    limits = np.array([line.limit for line in net.lines], dtype=float)
    return ptdf, gen_bus, limits


def solve_sced(
    net: Network,
    loads: list[float] | np.ndarray,
    pmax_override: list[float] | None = None,
    pmin_override: list[float] | None = None,
    shed_cost: float = SHED_COST,
) -> dict:
    """Clear one period. Returns generation, load shedding, flows and cost."""
    loads = np.asarray(loads, dtype=float)
    if len(loads) != len(net.buses):
        raise ValueError("loads length must equal number of buses")
    ptdf, gen_bus, limits = _line_matrices(net)
    ngen = len(net.generators)
    nbus = len(net.buses)

    pmin = np.array(
        [g.pmin if pmin_override is None else pmin_override[i] for i, g in enumerate(net.generators)],
        dtype=float,
    )
    pmax = np.array(
        [g.pmax if pmax_override is None else pmax_override[i] for i, g in enumerate(net.generators)],
        dtype=float,
    )
    if np.any(pmax < pmin - EPS):
        raise ValueError("pmax must be >= pmin for every generator")

    c = np.concatenate([np.array([g.cost for g in net.generators], dtype=float), np.full(nbus, shed_cost)])
    a_eq = np.ones((1, ngen + nbus))
    b_eq = np.array([loads.sum()])

    # PTDF @ (gen - load + shed) <= limit
    # PTDF @ gen + PTDF @ shed <= limit + PTDF @ load
    a_line = np.hstack([ptdf @ gen_bus, ptdf])
    b_line = limits + ptdf @ loads
    a_ub = np.vstack([a_line, -a_line])
    b_ub = np.concatenate([b_line, limits - ptdf @ loads])

    bounds = [(pmin[i], pmax[i]) for i in range(ngen)] + [(0.0, loads[j]) for j in range(nbus)]
    result = linprog(c, A_ub=a_ub, b_ub=b_ub, A_eq=a_eq, b_eq=b_eq, bounds=bounds, method="highs")
    if not result.success:
        raise RuntimeError(f"SCED infeasible: {result.message}")

    gen = result.x[:ngen]
    shed = result.x[ngen:]
    injection = gen_bus @ gen - loads + shed
    flows = ptdf @ injection
    return {
        "generation": {g.name: float(gen[i]) for i, g in enumerate(net.generators)},
        "load_shed": {net.buses[i].name: float(shed[i]) for i in range(nbus)},
        "total_shed": float(shed.sum()),
        "flows": {line.name: float(flows[i]) for i, line in enumerate(net.lines)},
        "cost": float(result.fun),
        "injection": injection,
        "gen_vector": gen,
    }


def solve_multiperiod(
    net: Network,
    loads_t: list[list[float]] | list[np.ndarray],
    wind_avail: list[float] | None = None,
    storage: Storage | None = None,
    commitment: list[dict[str, int]] | None = None,
    ramp: dict[str, float] | None = None,
    shed_cost: float = SHED_COST,
) -> dict:
    """Joint multi-period dispatch LP with optional storage and ramp limits.

    Commitment (thermal on/off) stays exogenous so the whole horizon is one
    pure LP. Wind is a dispatchable variable bounded by availability at zero
    cost, so it is curtailed only when the network or ramp forces it.
    """
    T = len(loads_t)
    nbus = len(net.buses)
    thermal = [g for g in net.generators if g.name != "wind"]
    wind = next((g for g in net.generators if g.name == "wind"), None)
    if wind is None:
        raise ValueError("network needs a generator named wind")
    if wind_avail is None:
        wind_avail = [wind.pmax] * T
    wind_avail = [float(x) for x in wind_avail]
    if len(wind_avail) != T:
        raise ValueError("wind_avail length must equal number of periods")
    loads_arr = [np.asarray(x, dtype=float) for x in loads_t]
    for load in loads_arr:
        if len(load) != nbus:
            raise ValueError("each load vector must match the number of buses")
    if commitment is None:
        commitment = [{g.name: 1 for g in thermal} for _ in range(T)]
    if len(commitment) != T:
        raise ValueError("commitment length must equal number of periods")
    ramp = ramp or {}

    ptdf = net.ptdf()
    limits = np.array([line.limit for line in net.lines])
    n_th = len(thermal)
    has_st = storage is not None
    extra = 3 if has_st else 0
    per = n_th + 1 + extra + nbus
    nvar = per * T

    def offset(t: int) -> int:
        return t * per

    c = np.zeros(nvar)
    bounds: list[tuple[float, float]] = [(0.0, 0.0)] * nvar
    a_eq, b_eq, a_ub, b_ub = [], [], [], []

    for t in range(T):
        o = offset(t)
        on = commitment[t]
        for i, g in enumerate(thermal):
            c[o + i] = g.cost
            state = on.get(g.name, 1)
            bounds[o + i] = (g.pmin if state else 0.0, g.pmax if state else 0.0)
        c[o + n_th] = wind.cost
        bounds[o + n_th] = (0.0, wind_avail[t])
        if has_st:
            bounds[o + n_th + 1] = (0.0, storage.power)
            bounds[o + n_th + 2] = (0.0, storage.power)
            bounds[o + n_th + 3] = (
                storage.energy * storage.soc_min,
                storage.energy * storage.soc_max,
            )
        shed_at = o + n_th + 1 + extra
        for j in range(nbus):
            c[shed_at + j] = shed_cost
            bounds[shed_at + j] = (0.0, float(loads_arr[t][j]))

        # Power balance: generation + wind + discharge - charge + shed = load.
        row = np.zeros(nvar)
        row[o:o + n_th + 1] = 1.0
        if has_st:
            row[o + n_th + 1] = -1.0
            row[o + n_th + 2] = 1.0
        row[shed_at:shed_at + nbus] = 1.0
        a_eq.append(row)
        b_eq.append(float(loads_arr[t].sum()))

        # Line constraints: PTDF @ (injection) <= limit + PTDF @ load.
        inject = np.zeros((nbus, per))
        for i, g in enumerate(thermal):
            inject[g.bus, i] = 1.0
        inject[wind.bus, n_th] = 1.0
        if has_st:
            inject[storage.bus, n_th + 1] = -1.0
            inject[storage.bus, n_th + 2] = 1.0
        inject[:, per - nbus:] = np.eye(nbus)
        block = np.zeros((len(net.lines), nvar))
        block[:, o:o + per] = ptdf @ inject
        a_ub.append(block)
        b_ub.append(limits + ptdf @ loads_arr[t])
        a_ub.append(-block)
        b_ub.append(limits - ptdf @ loads_arr[t])

        if has_st:
            # soc_t = soc_{t-1} + eta_c * charge - discharge / eta_d.
            row = np.zeros(nvar)
            row[o + n_th + 3] = 1.0
            row[o + n_th + 1] = -storage.eta_charge
            row[o + n_th + 2] = 1.0 / storage.eta_discharge
            if t == 0:
                b_eq.append(storage.energy * storage.soc_initial)
            else:
                row[offset(t - 1) + n_th + 3] = -1.0
                b_eq.append(0.0)
            a_eq.append(row)

        if t == 0:
            # The pre-horizon output is unknown, so ramping binds from t=1 on.
            continue
        for i, g in enumerate(thermal):
            limit = ramp.get(g.name)
            if limit is None:
                continue
            for sign in (1.0, -1.0):
                row = np.zeros(nvar)
                row[o + i] = sign
                row[offset(t - 1) + i] = -sign
                a_ub.append(row)
                b_ub.append(limit)

    if has_st:
        # Terminal energy must be at least the initial stock (no free dumping).
        row = np.zeros(nvar)
        row[offset(T - 1) + n_th + 3] = -1.0
        a_ub.append(row)
        b_ub.append(-storage.energy * storage.soc_initial)

    result = linprog(
        c,
        A_ub=np.vstack(a_ub),
        b_ub=np.concatenate([np.atleast_1d(np.asarray(x, dtype=float)) for x in b_ub]),
        A_eq=np.vstack(a_eq),
        b_eq=np.array(b_eq, dtype=float),
        bounds=bounds,
        method="highs",
    )
    if not result.success:
        raise RuntimeError(f"multi-period dispatch infeasible: {result.message}")

    periods = []
    total_cost = 0.0
    for t in range(T):
        o = offset(t)
        gen = {g.name: float(result.x[o + i]) for i, g in enumerate(thermal)}
        gen[wind.name] = float(result.x[o + n_th])
        shed_at = o + n_th + 1 + extra
        shed = {net.buses[j].name: float(result.x[shed_at + j]) for j in range(nbus)}
        injection = np.zeros(nbus)
        for i, g in enumerate(thermal):
            injection[g.bus] += gen[g.name]
        injection[wind.bus] += gen[wind.name]
        storage_row = None
        if has_st:
            charge = float(result.x[o + n_th + 1])
            discharge = float(result.x[o + n_th + 2])
            soc = float(result.x[o + n_th + 3])
            injection[storage.bus] += discharge - charge
            storage_row = {
                "charge": charge,
                "discharge": discharge,
                "soc": soc,
                "soc_fraction": soc / storage.energy,
            }
        injection += np.array([shed[net.buses[j].name] for j in range(nbus)])
        injection -= loads_arr[t]
        flows = ptdf @ injection
        energy_cost = sum(gen[g.name] * g.cost for g in net.generators)
        energy_cost += shed_cost * sum(shed.values())
        total_cost += energy_cost
        periods.append(
            {
                "period": t + 1,
                "load": float(loads_arr[t].sum()),
                "wind_available": wind_avail[t],
                "generation": gen,
                "storage": storage_row,
                "load_shed": shed,
                "total_shed": float(sum(shed.values())),
                "flows": {line.name: float(flows[i]) for i, line in enumerate(net.lines)},
                "energy_cost": float(energy_cost),
            }
        )

    storage_totals = None
    if has_st:
        storage_totals = {
            "charge": float(sum(p["storage"]["charge"] for p in periods)),
            "discharge": float(sum(p["storage"]["discharge"] for p in periods)),
            "throughput": float(
                sum(p["storage"]["charge"] + p["storage"]["discharge"] for p in periods)
            ),
            "final_soc": periods[-1]["storage"]["soc"],
        }

    return {
        "periods": periods,
        "total_energy_cost": float(total_cost),
        "total_shed": float(sum(p["total_shed"] for p in periods)),
        "storage": storage_totals,
    }


def lmp_by_perturbation(net: Network, loads: list[float] | np.ndarray) -> np.ndarray:
    """LMP at each bus from a 1 MW load increase, holding the network fixed."""
    base = solve_sced(net, loads)
    base_cost = base["cost"]
    lmp = np.zeros(len(net.buses))
    for bus in range(len(net.buses)):
        perturbed = np.asarray(loads, dtype=float).copy()
        perturbed[bus] += 1.0
        lmp[bus] = solve_sced(net, perturbed)["cost"] - base_cost
    return lmp


def settlement(net: Network, loads: list[float] | np.ndarray, result: dict, lmp: np.ndarray) -> dict:
    loads = np.asarray(loads, dtype=float)
    gen = result["gen_vector"]
    gen_bus = net.gen_bus_matrix()
    load_payment = float(lmp @ loads)
    gen_revenue = float(lmp @ (gen_bus @ gen))
    ptdf = net.ptdf()
    flows = ptdf @ result["injection"]
    congestion_rent = 0.0
    for i, line in enumerate(net.lines):
        congestion_rent += flows[i] * (lmp[line.to_bus] - lmp[line.from_bus])
    return {
        "load_payment": load_payment,
        "gen_revenue": gen_revenue,
        "merchandise_surplus": load_payment - gen_revenue,
        "congestion_rent": congestion_rent,
        "residual": load_payment - gen_revenue - congestion_rent,
    }


def n1_scan(net: Network, loads: list[float] | np.ndarray) -> list[dict]:
    base = solve_sced(net, loads)
    rows = []
    for line in net.lines:
        reduced = net.without_line(line.name)
        try:
            result = solve_sced(reduced, loads)
            rows.append(
                {
                    "outage": line.name,
                    "status": "feasible",
                    "cost": result["cost"],
                    "cost_increase": result["cost"] - base["cost"],
                    "total_shed": result["total_shed"],
                    "max_flow_ratio": max(
                        abs(result["flows"][l.name]) / l.limit for l in reduced.lines
                    ),
                }
            )
        except Exception as exc:  # island or infeasible
            rows.append(
                {
                    "outage": line.name,
                    "status": "infeasible",
                    "cost": None,
                    "cost_increase": None,
                    "total_shed": None,
                    "error": str(exc),
                }
            )
    return rows


def atc(net: Network, source_bus: int, sink_bus: int, max_transfer: float = 500.0) -> float:
    """Network transfer capability with a virtual generator at the source bus.

    This ignores generation adequacy outside the virtual unit; it is a network
    ATC, not a commercial ATC with all operational constraints.
    """
    loads = np.array([b.load for b in net.buses], dtype=float)
    lo, hi = 0.0, max_transfer
    for _ in range(50):
        mid = 0.5 * (lo + hi)
        trial_gens = list(net.generators) + [Generator("virtual_source", source_bus, 0.0, mid, 0.0)]
        trial = Network(net.buses, net.lines, trial_gens)
        trial_loads = loads.copy()
        trial_loads[sink_bus] += mid
        try:
            result = solve_sced(trial, trial_loads)
            if result["total_shed"] < 1e-6:
                lo = mid
            else:
                hi = mid
        except Exception:
            hi = mid
    return lo


def _commitment_ok(seq: tuple[int, ...], min_up: int, min_down: int) -> bool:
    if not seq:
        return True
    runs = []
    current = seq[0]
    length = 1
    for value in seq[1:]:
        if value == current:
            length += 1
        else:
            runs.append((current, length))
            current = value
            length = 1
    runs.append((current, length))
    for value, length in runs:
        if value == 1 and length < min_up:
            return False
        if value == 0 and length < min_down:
            return False
    return True


def scuc(net: Network, periods: int = 3) -> dict:
    """Enumerate commitments for the three thermal units; wind is must-take."""
    base_loads = np.array([b.load for b in net.buses], dtype=float)
    multipliers = [0.8, 1.0, 0.9][:periods]
    wind_availability = [120.0, 80.0, 150.0][:periods]
    thermal = [g for g in net.generators if g.name != "wind"]
    wind = next(g for g in net.generators if g.name == "wind")
    min_up = {g.name: 2 for g in thermal}
    min_down = {g.name: 2 for g in thermal}
    startup = {"coal": 50_000.0, "gas": 20_000.0, "peaker": 5_000.0}
    no_load = {"coal": 10_000.0, "gas": 5_000.0, "peaker": 1_000.0}

    best = None
    period_states = list(itertools.product([0, 1], repeat=len(thermal)))
    for schedule_bits in itertools.product(period_states, repeat=periods):
        seqs = {
            g.name: tuple(schedule_bits[t][i] for t in range(periods))
            for i, g in enumerate(thermal)
        }
        if not all(_commitment_ok(seqs[g.name], min_up[g.name], min_down[g.name]) for g in thermal):
            continue
        total = 0.0
        schedule = []
        for t in range(periods):
            gens = []
            for i, g in enumerate(thermal):
                on = schedule_bits[t][i]
                gens.append(Generator(g.name, g.bus, g.pmin if on else 0.0, g.pmax if on else 0.0, g.cost))
                if on:
                    total += no_load[g.name]
                    if t == 0 or schedule_bits[t - 1][i] == 0:
                        total += startup[g.name]
            gens.append(Generator(wind.name, wind.bus, 0.0, wind_availability[t], wind.cost))
            trial = Network(net.buses, net.lines, gens)
            loads = base_loads * multipliers[t]
            result = solve_sced(trial, loads)
            total += result["cost"]
            schedule.append(
                {
                    "period": t + 1,
                    "load_multiplier": multipliers[t],
                    "wind_available": wind_availability[t],
                    "commitment": {g.name: int(schedule_bits[t][i]) for i, g in enumerate(thermal)},
                    "generation": result["generation"],
                    "total_shed": result["total_shed"],
                    "energy_cost": result["cost"],
                }
            )
        if best is None or total < best["total_cost"]:
            best = {"total_cost": total, "schedule": schedule, "commitment": schedule_bits}

    return best


def build_storage() -> Storage:
    """50 MW / 200 MWh battery at Center, round-trip efficiency 85%."""
    eta = 0.85 ** 0.5
    return Storage(
        name="center_bess",
        bus=2,
        power=50.0,
        energy=200.0,
        eta_charge=eta,
        eta_discharge=eta,
        soc_min=0.10,
        soc_max=0.90,
        soc_initial=0.50,
    )


def scuc_with_storage(
    net: Network,
    storage: Storage,
    periods: int = 3,
    load_multipliers: list[float] | None = None,
    wind_availability: list[float] | None = None,
    ramp: dict[str, float] | None = None,
) -> dict:
    """Enumerate thermal commitments, clearing each candidate with one joint LP."""
    multipliers = list(load_multipliers or [0.8, 1.0, 0.9])[:periods]
    winds = list(wind_availability or [120.0, 80.0, 150.0])[:periods]
    if len(multipliers) != periods or len(winds) != periods:
        raise ValueError("periods must match the load and wind series")
    thermal = [g for g in net.generators if g.name != "wind"]
    base_loads = np.array([b.load for b in net.buses], dtype=float)
    loads_t = [base_loads * m for m in multipliers]
    startup = {"coal": 50_000.0, "gas": 20_000.0, "peaker": 5_000.0}
    no_load = {"coal": 10_000.0, "gas": 5_000.0, "peaker": 1_000.0}
    min_up = {g.name: 2 for g in thermal}
    min_down = {g.name: 2 for g in thermal}
    ramp = ramp if ramp is not None else {"coal": 120.0, "gas": 150.0, "peaker": 200.0}

    best = None
    period_states = list(itertools.product([0, 1], repeat=len(thermal)))
    for schedule_bits in itertools.product(period_states, repeat=periods):
        seqs = {
            g.name: tuple(schedule_bits[t][i] for t in range(periods))
            for i, g in enumerate(thermal)
        }
        if not all(
            _commitment_ok(seqs[g.name], min_up[g.name], min_down[g.name])
            for g in thermal
        ):
            continue
        fixed = 0.0
        commitment = []
        for t in range(periods):
            row = {}
            for i, g in enumerate(thermal):
                on = schedule_bits[t][i]
                row[g.name] = on
                if on:
                    fixed += no_load[g.name]
                    if t == 0 or schedule_bits[t - 1][i] == 0:
                        fixed += startup[g.name]
            commitment.append(row)
        try:
            result = solve_multiperiod(net, loads_t, winds, storage, commitment, ramp)
        except RuntimeError:
            continue
        total = result["total_energy_cost"] + fixed
        if best is None or total < best["total_cost"]:
            best = {
                "total_cost": float(total),
                "fixed_cost": float(fixed),
                "energy_cost": result["total_energy_cost"],
                "schedule": result["periods"],
                "commitment": [
                    {g.name: int(schedule_bits[t][i]) for i, g in enumerate(thermal)}
                    for t in range(periods)
                ],
                "total_shed": result["total_shed"],
            }
    if best is None:
        raise RuntimeError("no feasible commitment schedule with storage")
    return best


def lmp_multiperiod(
    net: Network,
    loads_t: list[np.ndarray],
    wind_avail: list[float],
    storage: Storage | None,
    commitment: list[dict[str, int]],
    ramp: dict[str, float] | None = None,
) -> np.ndarray:
    """LMPs for every bus and period, holding the commitment fixed.

    Re-clearing with +1 MW at one bus and one period prices the whole horizon
    consistently, because storage and ramping couple periods together.
    """
    base = solve_multiperiod(net, loads_t, wind_avail, storage, commitment, ramp)
    base_cost = base["total_energy_cost"]
    T = len(loads_t)
    lmp = np.zeros((T, len(net.buses)))
    for t in range(T):
        for j in range(len(net.buses)):
            perturbed = [np.asarray(x, dtype=float).copy() for x in loads_t]
            perturbed[t][j] += 1.0
            result = solve_multiperiod(net, perturbed, wind_avail, storage, commitment, ramp)
            lmp[t, j] = result["total_energy_cost"] - base_cost
    return lmp


def two_settlement(
    net: Network,
    storage: Storage,
    da: dict | None = None,
    da_multipliers: list[float] | None = None,
    da_wind: list[float] | None = None,
    rt_multipliers: list[float] | None = None,
    rt_wind: list[float] | None = None,
    ramp: dict[str, float] | None = None,
) -> dict:
    """Day-ahead plus real-time settlement, keeping the day-ahead commitment.

    Real time re-dispatches thermal output and storage but never re-commits
    units; this isolates the two-settlement price effect from commitment
    changes. Deviations are settled at real-time LMPs.
    """
    da_multipliers = list(da_multipliers or [0.8, 1.0, 0.9])
    rt_multipliers = list(rt_multipliers or [0.84, 1.04, 0.88])
    da_wind = list(da_wind or [120.0, 80.0, 150.0])
    rt_wind = list(rt_wind or [90.0, 70.0, 130.0])
    periods = len(da_multipliers)
    base_loads = np.array([b.load for b in net.buses], dtype=float)
    da_loads = [base_loads * m for m in da_multipliers]
    rt_loads = [base_loads * m for m in rt_multipliers]
    if da is None:
        da = scuc_with_storage(net, storage, periods, da_multipliers, da_wind, ramp)
    commitment = da["commitment"]
    rt = solve_multiperiod(net, rt_loads, rt_wind, storage, commitment, ramp)
    lmp_da = lmp_multiperiod(net, da_loads, da_wind, storage, commitment, ramp)
    lmp_rt = lmp_multiperiod(net, rt_loads, rt_wind, storage, commitment, ramp)

    bus_of = {g.name: g.bus for g in net.generators}
    ptdf = net.ptdf()

    load_pay_da = gen_rev_da = st_rev_da = rent_da = 0.0
    for t in range(periods):
        price = lmp_da[t]
        load_pay_da += float(price @ da_loads[t])
        gen_rev_da += sum(
            price[bus_of[g.name]] * da["schedule"][t]["generation"][g.name]
            for g in net.generators
        )
        st = da["schedule"][t]["storage"]
        st_rev_da += price[storage.bus] * (st["discharge"] - st["charge"])
        flows = np.array([da["schedule"][t]["flows"][line.name] for line in net.lines])
        rent_da += float(
            sum(
                flows[i] * (price[line.to_bus] - price[line.from_bus])
                for i, line in enumerate(net.lines)
            )
        )

    load_pay_rt = gen_rev_rt = st_rev_rt = rent_rt = 0.0
    for t in range(periods):
        price = lmp_rt[t]
        delta_load = rt_loads[t] - da_loads[t]
        load_pay_rt += float(price @ delta_load)
        delta_inject = np.zeros(len(net.buses))
        for g in net.generators:
            delta = (
                rt["periods"][t]["generation"][g.name]
                - da["schedule"][t]["generation"][g.name]
            )
            gen_rev_rt += price[bus_of[g.name]] * delta
            delta_inject[bus_of[g.name]] += delta
        st_da = da["schedule"][t]["storage"]
        st_rt = rt["periods"][t]["storage"]
        delta_st = (st_rt["discharge"] - st_rt["charge"]) - (
            st_da["discharge"] - st_da["charge"]
        )
        st_rev_rt += price[storage.bus] * delta_st
        delta_inject[storage.bus] += delta_st
        delta_inject -= delta_load
        flows = ptdf @ delta_inject
        rent_rt += float(
            sum(
                flows[i] * (price[line.to_bus] - price[line.from_bus])
                for i, line in enumerate(net.lines)
            )
        )

    load_total = load_pay_da + load_pay_rt
    gen_total = gen_rev_da + gen_rev_rt
    storage_total = st_rev_da + st_rev_rt
    rent_total = rent_da + rent_rt
    residual = load_total - gen_total - storage_total - rent_total
    return {
        "da_loads": [float(x.sum()) for x in da_loads],
        "rt_loads": [float(x.sum()) for x in rt_loads],
        "da_wind": da_wind,
        "rt_wind": rt_wind,
        "lmp_da": [[float(x) for x in row] for row in lmp_da],
        "lmp_rt": [[float(x) for x in row] for row in lmp_rt],
        "da": {
            "total_cost": da["total_cost"],
            "energy_cost": da["energy_cost"],
            "fixed_cost": da["fixed_cost"],
            "schedule": da["schedule"],
        },
        "rt": rt,
        "settlement": {
            "load_payment_da": float(load_pay_da),
            "load_payment_rt": float(load_pay_rt),
            "load_payment_total": float(load_total),
            "gen_revenue_da": float(gen_rev_da),
            "gen_revenue_rt": float(gen_rev_rt),
            "gen_revenue_total": float(gen_total),
            "storage_revenue_da": float(st_rev_da),
            "storage_revenue_rt": float(st_rev_rt),
            "storage_revenue_total": float(storage_total),
            "congestion_rent_da": float(rent_da),
            "congestion_rent_rt_deviation": float(rent_rt),
            "identity_residual": float(residual),
        },
    }


def bid_game(
    costs: tuple[float, float] = (20.0, 40.0),
    capacities: tuple[float, float] = (250.0, 250.0),
    demand: float = 300.0,
    grid: range = range(20, 102, 2),
) -> dict:
    """Discrete uniform-price bid game with two units.

    Returns all pure Nash equilibria, or a best-response cycle if none exists.
    """
    bids = list(grid)

    def dispatch(b1: float, b2: float) -> tuple[float, float]:
        if b1 < b2:
            q1 = min(capacities[0], demand)
            q2 = min(capacities[1], demand - q1)
        elif b2 < b1:
            q2 = min(capacities[1], demand)
            q1 = min(capacities[0], demand - q2)
        else:
            q1 = min(capacities[0], demand / 2.0)
            q2 = min(capacities[1], demand - q1)
            if q2 < demand - q1:
                q1 = min(capacities[0], demand - q2)
        return q1, q2

    def payoff(b1: float, b2: float) -> tuple[float, float]:
        q1, q2 = dispatch(b1, b2)
        return (b1 - costs[0]) * q1, (b2 - costs[1]) * q2

    pure = []
    for b1 in bids:
        for b2 in bids:
            p1, p2 = payoff(b1, b2)
            best1 = max(payoff(x, b2)[0] for x in bids)
            best2 = max(payoff(b1, x)[1] for x in bids)
            if p1 >= best1 - EPS and p2 >= best2 - EPS:
                pure.append({"bids": [b1, b2], "payoffs": [p1, p2]})

    cycle = None
    if not pure:
        state = (bids[0], bids[0])
        seen = {}
        path = []
        while state not in seen:
            seen[state] = len(path)
            path.append(state)
            b1, b2 = state
            best1 = max(bids, key=lambda x: (payoff(x, b2)[0], -x))
            best2 = max(bids, key=lambda x: (payoff(b1, x)[1], -x))
            state = (best1, best2)
        cycle = [list(s) for s in path[seen[state]:]]

    return {
        "costs": list(costs),
        "capacities": list(capacities),
        "demand": demand,
        "pure_equilibria": pure,
        "best_response_cycle": cycle,
    }


def bid_game_sticky(
    costs: tuple[float, float] = (20.0, 40.0),
    capacities: tuple[float, float] = (250.0, 250.0),
    demand: float = 300.0,
    grid: range = range(20, 102, 2),
    inertia: float = 5_000.0,
    max_rounds: int = 200,
) -> dict:
    """Simultaneous best response with a switching cost (inertia, yuan).

    A unit moves to its best response only when the profit gain exceeds the
    inertia. With inertia 0 this reproduces plain best-response dynamics and
    lands in a 26-state cycle; 5,000 freezes the path at a non-Nash outcome.
    """
    bids = list(grid)

    def dispatch(b1: float, b2: float) -> tuple[float, float]:
        if b1 < b2:
            q1 = min(capacities[0], demand)
            q2 = min(capacities[1], demand - q1)
        elif b2 < b1:
            q2 = min(capacities[1], demand)
            q1 = min(capacities[0], demand - q2)
        else:
            q1 = min(capacities[0], demand / 2.0)
            q2 = min(capacities[1], demand - q1)
            if q2 < demand - q1:
                q1 = min(capacities[0], demand - q2)
        return q1, q2

    def payoff(b1: float, b2: float) -> tuple[float, float]:
        q1, q2 = dispatch(b1, b2)
        return (b1 - costs[0]) * q1, (b2 - costs[1]) * q2

    state = (50.0, 100.0)
    path = [list(state)]
    seen = {state: 0}
    cycle = None
    for _ in range(max_rounds):
        b1, b2 = state
        br1 = max(bids, key=lambda x: (payoff(x, b2)[0], -x))
        br2 = max(bids, key=lambda x: (payoff(b1, x)[1], -x))
        next_state = [b1, b2]
        if payoff(br1, b2)[0] - payoff(b1, b2)[0] > inertia + EPS:
            next_state[0] = br1
        if payoff(b1, br2)[1] - payoff(b1, b2)[1] > inertia + EPS:
            next_state[1] = br2
        if tuple(next_state) == state:
            break
        state = (next_state[0], next_state[1])
        if state in seen:
            cycle = [list(s) for s in [tuple(x) for x in path[seen[state]:]]]
            cycle.append(list(state))
            break
        seen[state] = len(path)
        path.append(list(state))

    return {
        "costs": list(costs),
        "capacities": list(capacities),
        "demand": demand,
        "inertia": inertia,
        "path": path,
        "terminal": list(state),
        "switches": len(path) - 1,
        "cycle": cycle,
    }


def cournot(a: float = 100.0, b: float = 1.0, c: float = 20.0, n: int = 2) -> dict:
    """Symmetric Cournot equilibrium for linear demand P = a - bQ."""
    q = (a - c) / (b * (n + 1))
    total = n * q
    price = a - b * total
    profit = (price - c) * q
    return {"q_each": q, "total_q": total, "price": price, "profit_each": profit}


def build_base_network() -> Network:
    buses = [
        Bus("North", 0.0),
        Bus("West", 100.0),
        Bus("Center", 300.0),
        Bus("South", 200.0),
        Bus("East", 150.0),
    ]
    lines = [
        Line("L1-2", 0, 1, 0.10, 150.0),
        Line("L1-3", 0, 2, 0.15, 200.0),
        Line("L2-3", 1, 2, 0.20, 100.0),
        Line("L3-4", 2, 3, 0.10, 150.0),
        Line("L3-5", 2, 4, 0.15, 150.0),
        Line("L4-5", 3, 4, 0.15, 150.0),
    ]
    generators = [
        Generator("coal", 0, 100.0, 500.0, 25.0),
        Generator("wind", 1, 0.0, 150.0, 0.0),
        Generator("gas", 3, 50.0, 300.0, 60.0),
        Generator("peaker", 4, 0.0, 200.0, 120.0),
    ]
    return Network(buses, lines, generators)


def report() -> dict:
    net = build_base_network()
    loads = np.array([b.load for b in net.buses], dtype=float)
    base = solve_sced(net, loads)
    lmp = lmp_by_perturbation(net, loads)
    settle = settlement(net, loads, base, lmp)
    n1 = n1_scan(net, loads)
    atc_pairs = {
        "North_to_Center": atc(net, 0, 2, max_transfer=300.0),
        "South_to_Center": atc(net, 3, 2, max_transfer=300.0),
        "East_to_Center": atc(net, 4, 2, max_transfer=300.0),
    }
    unit_commitment = scuc(net, periods=3)
    storage = build_storage()
    unit_commitment_storage = scuc_with_storage(net, storage, periods=3)
    two_stage = two_settlement(net, storage, da=unit_commitment_storage)
    game = bid_game()
    game_sticky = bid_game_sticky()
    cournot_eq = cournot()
    base_summary = {
        key: value
        for key, value in base.items()
        if key not in ("injection", "gen_vector")
    }
    return {
        "loads": {b.name: b.load for b in net.buses},
        "base": base_summary,
        "lmp": {b.name: float(lmp[i]) for i, b in enumerate(net.buses)},
        "settlement": settle,
        "n1": n1,
        "atc": {key: float(value) for key, value in atc_pairs.items()},
        "scuc": unit_commitment,
        "scuc_storage": unit_commitment_storage,
        "two_settlement": two_stage,
        "bid_game": game,
        "bid_game_sticky": game_sticky,
        "cournot": cournot_eq,
    }


def selftest() -> None:
    net = build_base_network()
    loads = np.array([b.load for b in net.buses], dtype=float)
    ptdf = net.ptdf()
    assert np.allclose(ptdf[:, 0], 0.0, atol=1e-12), "slack column must be zero"
    assert np.all(np.abs(ptdf) < 1.0 + 1e-9), "PTDF magnitude above 1; check reactances"

    base = solve_sced(net, loads)
    assert base["total_shed"] < 1e-6, "base case must not shed load"
    for line in net.lines:
        assert abs(base["flows"][line.name]) <= line.limit + 1e-5, f"{line.name} overloaded"

    lmp = lmp_by_perturbation(net, loads)
    assert lmp.max() - lmp.min() > 0.1, "expected spatial price separation"
    settle = settlement(net, loads, base, lmp)
    assert settle["congestion_rent"] > 0.0, "expected positive congestion rent"
    assert abs(settle["residual"]) < 1e-3, "settlement identity must close"

    n1 = n1_scan(net, loads)
    assert len(n1) == len(net.lines)
    assert any((row["total_shed"] or 0.0) > 0.0 or (row["cost_increase"] or 0.0) > 1e-6 for row in n1), (
        "expected at least one binding contingency"
    )

    atc_values = {
        "North_to_Center": atc(net, 0, 2, max_transfer=300.0),
        "South_to_Center": atc(net, 3, 2, max_transfer=300.0),
        "East_to_Center": atc(net, 4, 2, max_transfer=300.0),
    }
    assert all(0.0 < value <= 300.0 for value in atc_values.values())

    scuc_result = scuc(net, periods=3)
    assert scuc_result is not None
    assert len(scuc_result["schedule"]) == 3
    for g in ("coal", "gas", "peaker"):
        seq = tuple(row["commitment"][g] for row in scuc_result["schedule"])
        assert _commitment_ok(seq, 2, 2), f"{g} violates min up/down"

    game = bid_game()
    assert game["pure_equilibria"] or game["best_response_cycle"], "game must return NE or a cycle"

    storage = build_storage()
    uc_storage = scuc_with_storage(net, storage, periods=3)
    assert len(uc_storage["schedule"]) == 3
    for row in uc_storage["schedule"]:
        soc = row["storage"]["soc"]
        assert storage.energy * storage.soc_min - 1e-6 <= soc, "storage below soc_min"
        assert soc <= storage.energy * storage.soc_max + 1e-6, "storage above soc_max"
    terminal_soc = uc_storage["schedule"][-1]["storage"]["soc"]
    assert terminal_soc >= storage.energy * storage.soc_initial - 1e-6, "terminal soc below initial"
    assert uc_storage["total_shed"] < 1e-6, "storage case must not shed load"

    two_stage = two_settlement(net, storage, da=uc_storage)
    assert abs(two_stage["settlement"]["identity_residual"]) < 1e-2, "two-settlement identity must close"
    assert two_stage["settlement"]["storage_revenue_total"] >= -1e-6, "storage must not lose money"

    sticky = bid_game_sticky()
    assert sticky["path"] and sticky["terminal"], "sticky game must return a path"
    assert sticky["cycle"] is None and sticky["switches"] > 0, "5,000 inertia must settle"
    cycling = bid_game_sticky(inertia=0.0)
    assert cycling["cycle"] is not None, "zero inertia must reproduce the best-response cycle"
    frozen = bid_game_sticky(inertia=1e12)
    assert frozen["switches"] == 0, "huge inertia must freeze the initial state"

    cournot_eq = cournot()
    assert cournot_eq["q_each"] > 0.0 and cournot_eq["price"] > 20.0

    json.dumps(report(), ensure_ascii=False)

    print("selftest ok")


def main() -> None:
    parser = argparse.ArgumentParser(description="Five-bus DC market simulation lab")
    parser.add_argument("--json", action="store_true", help="print JSON instead of a text report")
    parser.add_argument("--selftest", action="store_true", help="run assertions")
    args = parser.parse_args()

    if args.selftest:
        selftest()
        return

    data = report()
    if args.json:
        print(json.dumps(data, ensure_ascii=False, indent=2))
        return

    print("Five-bus DC market lab (synthetic grade D)")
    print("=" * 52)
    print("Loads (MW):", data["loads"])
    print("\nBase dispatch:")
    for name, mw in data["base"]["generation"].items():
        print(f"  {name:8s} {mw:8.2f}")
    print("  total shed", round(data["base"]["total_shed"], 4))
    print("\nLine flows (MW) and limits:")
    for line in build_base_network().lines:
        flow = data["base"]["flows"][line.name]
        print(f"  {line.name:5s} {flow:8.2f} / {line.limit:6.1f}")
    print("\nLMP (yuan/MWh):")
    for name, value in data["lmp"].items():
        print(f"  {name:8s} {value:8.2f}")
    print("\nSettlement:")
    for key, value in data["settlement"].items():
        print(f"  {key:22s} {value:12.2f}")
    print("\nN-1 scan:")
    for row in data["n1"]:
        print(
            f"  {row['outage']:5s} {row['status']:10s} "
            f"cost +{row['cost_increase'] if row['cost_increase'] is not None else 'n/a'} "
            f"shed {row['total_shed'] if row['total_shed'] is not None else 'n/a'}"
        )
    print("\nATC (MW):")
    for key, value in data["atc"].items():
        print(f"  {key:18s} {value:8.2f}")
    print("\nSCUC total cost:", round(data["scuc"]["total_cost"], 2))
    for row in data["scuc"]["schedule"]:
        print(" ", row)
    print("\nSCUC with storage total cost:", round(data["scuc_storage"]["total_cost"], 2))
    for row in data["scuc_storage"]["schedule"]:
        print(" ", row)
    settle = data["two_settlement"]["settlement"]
    print("\nTwo-settlement residual:", round(settle["identity_residual"], 6))
    print("  load payment total:   ", round(settle["load_payment_total"], 2))
    print("  storage revenue total:", round(settle["storage_revenue_total"], 2))
    print("\nSticky bid game:", data["bid_game_sticky"]["terminal"],
          "switches:", data["bid_game_sticky"]["switches"])
    print("\nBid game:")
    print("  pure equilibria:", data["bid_game"]["pure_equilibria"])
    print("  best-response cycle:", data["bid_game"]["best_response_cycle"])
    print("\nCournot:", data["cournot"])


if __name__ == "__main__":
    main()
