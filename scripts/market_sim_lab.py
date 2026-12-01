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
* a discrete bidding game and a Cournot equilibrium for contrast.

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
    game = bid_game()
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
        "bid_game": game,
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
    print("\nBid game:")
    print("  pure equilibria:", data["bid_game"]["pure_equilibria"])
    print("  best-response cycle:", data["bid_game"]["best_response_cycle"])
    print("\nCournot:", data["cournot"])


if __name__ == "__main__":
    main()
