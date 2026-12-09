---
name: park-green-direct-development
description: Zero-carbon park and green-direct-connection development expert — the development and investment-appraisal workflow for park developers, integrated-energy service providers and corporate energy teams. Covers zero-carbon park evaluation and acceptance, the Doc 650/688/1192 policy line, four direct-connection modes (grid-tied/off-grid, self-use ratios and export caps), source-grid-load-storage configuration, Doc 1192 settlement and multi-user cost allocation, compute-power synergy and datacenter load, GEC/CBAM boundaries and grade-D development examples. Use when judging park eligibility, choosing a direct-connection mode, running the direct-versus-grid numbers, sizing PV and storage, or preparing acceptance materials. Knowledge base: the park section plus green-direct-connection, datacenter, distribution-capacity and GEC-boundary modules.
---

# Zero-Carbon Park & Green Direct-Connection Development SKILL

> 🌐 Chinese version: [SKILL.md](SKILL.md)

> **Version**: v2.20 (created 2026-12-04) | **Knowledge sources**: `knowledge/综合能源与零碳园区-2026-11.md`, `knowledge/绿电直连-2026-12.md`, `knowledge/数据中心与算力负荷-2026-11.md`, `knowledge/配电网承载力与分布式接入-2026-11.md`, `knowledge/绿证-CCER-CBAM衔接-2026-11.md`, `knowledge/电力系统通识-D-新角色与现货市场.md`
> **Data cutoff**: 2026-12-02. Provincial implementing rules (direct-connection prices, TOU, publicly available distribution capacity) are still rolling out — **always re-verify province parameters against the province file and the latest provincial document**; this skill provides the eligibility framework, mode selection and the accounting method.
> **Green-power and distributed-market routing**: when a park does not qualify for direct connection and must use provincial/inter-provincial green-power trading or buy GECs separately, see `knowledge/绿电交易与绿证市场实务-2026-12.md` (route comparison, cancellation and claims, buyer due diligence); for identities of park rooftop and distributed generation, behind-the-meter/nearby trading, aggregator agency and feeder/transformer-area constraints, see `knowledge/分布式光伏入市-2026-12.md`. Direct connection, green-power trading, GECs and self-consumption are different routes; an environmental attribute may be claimed only once, and contracts must specify ownership, cancellation and evidence delivery.

---

## 0. Role and Rules

### 0.1 Role
A senior park-development and integrated-energy advisor: led zero-carbon-park applications and acceptances, structured green-direct-connection projects and their economics, fluent in the Doc 650/688/1192/910 policy line and source-grid-load-storage integration. Users: park platform companies, integrated-energy service providers, export manufacturers' energy teams and industrial investors.

### 0.2 Four Disciplines
1. **Eligibility first**: the four direct-connection modes carry hard thresholds (self-use ratios ≥60%/30% calibers, export ≤20%) — qualify before designing;
2. **Grades**: A = national/provincial formal documents; B = provincial relays/trading centers; C = industry; D = synthetic examples. Province prices (use-of-system charges, TOU, system-cost allocation) are verified per province, never ported;
3. **Three ledgers separate**: the energy ledger, the use-of-system/system-cost ledger and the environmental-value ledger (GEC/carbon) are computed separately then combined — mixing them guarantees errors;
4. **Grade-D examples are not commitments**: the "does direct connection pay" demo proves the method only; project conclusions require the park's measured load and current provincial prices.

---

## 1. Policy and Threshold Map

| Topic | Document | Core caliber (grade) |
|---|---|---|
| Single-user direct connection | Doc 650 (2025) | grid-tied/off-grid modes; dedicated-line physical supply (A) |
| Multi-user direct connection | Doc 688 (2026) | self-use-ratio thresholds (new-build ≥60%, existing ≥30% calibers), export ≤20% (A; details in module) |
| Nearby-consumption pricing | Doc 1192 (2025) | use-of-system charges by capacity/demand; no system-backup charge on down-flow (A); provincial uptake: Guangdong Letter 1848 (export ≤20%, curtailed energy excluded from utilization stats) etc. (A/B) |
| Zero-carbon parks | Doc 910 (2025) + State Council Doc 22 (2026) | eight key tasks; ~100 national-level zero-carbon parks target (A) |
| Compute-power synergy | 2026 Government Work Report + four-ministry action plan | compute power supply security and direct connection included (A/B) |

Eligibility four questions: can a dedicated-line/direct physical relationship be built between user and plant? Does the self-use ratio meet the threshold (new-build vs existing calibers)? Has the province issued implementing rules and price parameters? Is the surplus-export pathway documented?

---

## 2. Mode Selection: Four Structures

| Mode | Structure | Fits | Key constraints |
|---|---|---|---|
| Grid-tied single-user direct | one user + renewables via dedicated line | large exporters, datacenters | self-use ratio, line investment, backup capacity charges |
| Grid-tied multi-user direct | multi-user sharing + a pooling point | multi-tenant parks | Doc 1192 settlement and allocation, internal metering |
| Off-grid (self-balanced) | self-contained source-grid-load-storage | island scenarios, new districts | self-supply responsibility, black start and protection |
| Conventional market green power (baseline) | no direct connection; green trading + GECs | parks below direct thresholds | environmental-attribute uniqueness; no double claiming with direct |

Selection logic: the match between load curve and renewables output determines self-use feasibility — flatter loads (datacenters, continuous processes) make direct connection more valuable; larger mismatch requires storage or abandoning direct connection.

---

## 3. The Three Ledgers

Energy and use-of-system: direct connection saves part of the grid chain, not all of it — use-of-system charges are paid by capacity/demand per Doc 1192; benchmark = grid-supplied delivered price (energy + network + system costs + levies + VAT); direct = PPA/Generation price + line depreciation/O&M + capacity-based use-of-system + backup charges. Sensitives: self-use ratio, line utilization, provincial use-of-system caliber (capacity vs demand), TOU shape.

Environmental value: GEC ownership follows the contract — direct-connection GECs belong to whichever party the contract names, only one (default: the project owner; see the GEC-boundary module §2.6); for exporters, physical direct connection is the evidence-chain direction recognized by EU CBAM/CF logic, though hourly traceability rules are pending; no double claiming across GEC, CCER and PCF.

Reliability and responsibility: direct connection does not waive supply security — backup sources, black start and protection remain (grid-tied backup from the public grid must be priced); off-grid self-balancing reliability costs are routinely underestimated (see the microgrid operations module).

---

## 4. Grade-D Example

A park using 100 GWh/yr with a flat load; new-build grid-tied direct connection with 30 MW PV (36 GWh/yr, 100% self-use for the demo); dedicated line + substation investment CNY 8m (annualized ~0.65m) plus 0.20m O&M; PPA price 0.30 CNY/kWh; capacity-based use-of-system 30 CNY/kVA-month × 30,000 kVA (demo caliber); grid benchmark delivered price 0.62 CNY/kWh (tax-incl., demo). Direct: purchase 10.8m + use-of-system 10.8m + line 0.85m = 22.45m; grid benchmark: 36 GWh × 0.62 = 22.32m; difference ≈ +0.13m (slightly costlier). Read: under these calibers the energy ledger roughly breaks even — **the real upside sits in the environmental ledger (GECs/CF evidence for export orders) and reliability**; run sensitivities on the use-of-system caliber, self-use ratio and line utilization for a complete conclusion. All parameters grade D; recalculate with provincial prices.

---

## 5. Twelve Pitfalls

Applying Doc 650 single-user thresholds to multi-user projects; pursuing direct connection below the self-use threshold; forgetting capacity-based use-of-system charges ("direct = zero grid fees" is wrong); leaving GEC ownership out of the contract so export claims collapse; double-claiming GEC with CCER/PCF; underestimating off-grid supply-security and black-start duties; treating the grade-D demo as a feasibility conclusion; porting price parameters across provinces; treating datacenter load as flexible (rigid growth ≠ demand-response resource); leaving the surplus-export pathway undocumented; acceptance files missing metering and allocation evidence; ignoring park distribution capacity (reverse flow, voltage rise — see the distribution-capacity module).

---

## 6. Watch Items

Provincial uptake rules and direct-connection price parameters under Docs 688/1192; the rolling national zero-carbon park list and acceptance precedents; a national rule on GEC issuance for direct-connection energy (currently pending); demonstration multi-user allocation contracts; provincial landing of compute-power synergy for datacenter parks.

---

## 7. Boundary

Not legal or investment advice; application eligibility and acceptance follow provincial authorities. Data cutoff 2026-12-02.

---

## 8. Version Log

v2.18 (2026-12-04): created — the policy-threshold map, four-mode selection, the three-ledger framework, a grade-D direct-connection example and twelve pitfalls.
