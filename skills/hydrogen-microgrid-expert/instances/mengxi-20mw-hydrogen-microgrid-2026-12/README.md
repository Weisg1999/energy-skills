# 蒙西 20 MW 风光储氢微网 · 代表日调度与 LCOH/IRR 样板实例

> 本目录是 `skills/hydrogen-microgrid-expert/instances/` 的第一个纵向切片：**一省（蒙西）+ 一主体（20 MW 风光储氢微网）+ 一个口径（代表日 24 h 调度 → 年化电量、LCOH、项目 IRR/NPV、敏感性）**。配置改 `instance.json`，数据换 `data/profile_demo.csv`，运行 `run.py`，不改代码。
>
> 全部风电、光伏、负荷、电价、设备参数与价格均为 **D 级合成数据**，不对应任何真实项目，不构成投资、采购、安全、并网或合规意见。

## 1. 一条命令

```bash
# 配置校验 + 规则来源表
python skills/hydrogen-microgrid-expert/instances/mengxi-20mw-hydrogen-microgrid-2026-12/run.py --check-config

# 合成数据全流程：24 h 调度 → 年化 → LCOH（两种边界）→ IRR/NPV → 敏感性
python skills/hydrogen-microgrid-expert/instances/mengxi-20mw-hydrogen-microgrid-2026-12/run.py --demo

# 真实数据（路径指向仓库外）
python skills/hydrogen-microgrid-expert/instances/mengxi-20mw-hydrogen-microgrid-2026-12/run.py \
  --instance /path/to/instance.json --out /path/to/out
```

合成数据可重新生成：

```bash
python skills/hydrogen-microgrid-expert/instances/mengxi-20mw-hydrogen-microgrid-2026-12/make_demo.py
```

## 2. 交付物

| 文件 | 内容 |
|---|---|
| `instance.json` | 唯一配置入口：`meta` / `rules`（electrolyzer、storage、finance、grid）/ `asset` / `policy` / `data_contract` |
| `data/profile_demo.csv` | 24 h 代表日：风电、光伏、负荷、分时电价（合成；风电 504 MWh、光伏 153.6 MWh、负荷 240 MWh） |
| `out/demo/dispatch.csv` | 逐时功率、电池充放、燃料电池、弃电、购电与储氢库存 |
| `out/demo/lcoh.csv` | 两种 LCOH 边界：仅电解槽；含储氢+燃料电池 |
| `out/demo/sensitivity.csv` | 电价 0.20/0.30/0.40 元/kWh × 氢价 20/25/30 元/kg 的 LCOH、净现金流、IRR、NPV |
| `out/demo/summary.json` | 配置快照、来源表、校验、年化、LCOH、财务、敏感性行数 |
| `out/demo/review.md` | 复核表：关键结果、口径提醒 |
| `pitfalls.md` | 风光储氢微网 LCOH/IRR 的 8 条易错点 |

## 3. 运行逻辑（从输入到复核表）

1. **配置校验**：`meta` 必填字段；四个规则块均有 `grade` + `source`；资产为正；数据契约含必需列。
2. **读数据**：`profile_demo.csv` 必须 24 行、小时 0–23 连续、字段齐全。
3. **24 h 调度**：
   - 富余电量（风+光−负荷）≥ 电解槽最低负荷（20 MW × 40% = 8 MW）时，电解槽按 `min(20 MW, 富余)` 运行；低于最低负荷不运行；
   - 剩余富余先给电池充电（20 MW/40 MWh、效率 90%），再弃电；
   - 缺电时先电池放电，再由燃料电池（5 MW、50% LHV、耗氢 16.65 kWh/kg）补足，最后从电网购电；
   - 储氢初始库存为 20 t 的 25%（5,000 kg），逐时记录库存。
4. **年化**：代表日 × 365；输出年发电、负荷、电解槽用电、产氢、燃料电池、购电、弃电与自给率。
5. **LCOH**：
   - 仅电解槽 = (电解槽 CAPEX×CRF + O&M + 机会电费) ÷ 年产氢量；
   - 含储氢+FC = (电解槽 + 储氢 + FC CAPEX)×CRF + O&M + 机会电费) ÷ 年产氢量。
6. **财务**：年收入 = 产氢量 × 氢价；年净现金流 = 收入 − O&M − 机会电费；对 CAPEX 求 15 年项目 IRR 与 8% NPV。
7. **敏感性**：电价 × 氢价 3×3 网格，输出两种 LCOH、净现金流、IRR、NPV。

## 4. 合成演示基准输出（`out/demo/`）

| 项目 | 值 |
|---|---:|
| 年风电 / 年光伏 | 184.0 / 56.1 GWh |
| 年负荷 | 87.6 GWh |
| 年电解槽用电 | 134.3 GWh |
| 年产氢 | 2,441.9 t |
| 年燃料电池发电 | 1.8 GWh |
| 年购电 | 0.6 GWh |
| 年弃电 / 弃电率 | 15.0 GWh / 6.25% |
| 自给率 | 99.3% |
| **LCOH（仅电解槽）** | **21.0 元/kg** |
| **LCOH（含储氢+FC）** | **23.6 元/kg** |
| 年净现金流（氢 25 元/kg） | 1,823.6 万元 |
| 项目 IRR / NPV@8% | 11.7% / 3,009 万元 |

敏感性节选（`sensitivity.csv`）：

| 电价 元/kWh | 氢价 元/kg | LCOH（含储氢+FC）元/kg | 年净现金流 万元 | IRR |
|---:|---:|---:|---:|---:|
| 0.20 | 20 | 18.1 | 1,945.7 | 13.0% |
| 0.20 | 25 | 18.1 | 3,166.6 | 24.2% |
| 0.30 | 20 | 23.6 | 602.6 | −3.9% |
| 0.30 | 25 | 23.6 | 1,823.6 | 11.7% |
| 0.30 | 30 | 23.6 | 3,044.5 | 23.1% |
| 0.40 | 25 | 29.1 | 480.6 | −6.3% |

> 读法：电价 0.30 元/kWh、氢价 25 元/kg 时 IRR 11.7%；氢价降到 20 元/kg 或电价升到 0.40 元/kWh，IRR 转负。**电价与氢价是项目成败的一号、二号变量**，与《风光储氢微网定容》与《氢微网市场政策与商业模式》结论一致。

## 5. 口径边界与陷阱

- **两种 LCOH 不可混用**：21.0 元/kg 是"仅电解槽"边界；23.6 元/kg 含 20 t 储氢与 5 MW FC；对外报价必须写清边界。
- **机会电费**：本包按 0.30 元/kWh 计入；若弃电本来要弃掉且无外售，机会成本可设为 0，LCOH 会显著下降——但必须在报告中说明。
- **代表日 ×365**：未计季节、检修、衰减、电堆更换与极端无风；真实项目应做 8,760 h 时序与压力测试。
- **未计项**：储运、合成氨/甲醇、认证、补贴、绿证/碳、辅助服务/需求响应、融资结构（项目 IRR 非资本金 IRR）。
- 更多易错点见 [pitfalls.md](pitfalls.md)。

## 6. 怎么改

- 改配置：先复制本目录到仓库外或新目录名，改 `instance.json` 的 `meta.instance_id`（与目录同名）、`asset` 与 `rules`，保留旧文件便于比较。
- 换数据：按 `data/profile_demo.csv` 的 24 小时列格式替换；或把 `data_contract.profile.file` 指向新文件。
- 改策略：在 `run.py` 的 `dispatch()` 中调整优先级/最低负荷/电池/FC 规则；改 `policy.sensitivity` 改网格。
- 不要把本包的 D 级合成结果写进真实可研或合同报价。
