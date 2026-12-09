# 实例包：一省一主体的可配置交易切片

> 目录定位：`skills/spot-bidding-quant/instances/` 是**样板实例层**，不是知识模块，不改变知识库的 101 模块 / 13 分区计数。每个子目录是一个"一省 + 一主体 + 一个规则版本"的配置包，交易员只改 JSON 和 CSV，不改代码。

## 1. 为什么要有这一层

引擎层（`tools/desk.py`、`tools/bid.py`、`tools/forecast.py`）回答"方法是什么"；实例层回答"**你这个省、这个资产、这套规则、这个交易风格，明天报什么**"。三层分工：

| 层 | 输入 | 输出 | 是否入库 |
|---|---|---|---|
| 引擎层 | 公式、算法、合成算例 | 函数与自测 | 是，`tools/` |
| 实例层 | 本省规则 + 资产参数 + 风格档 + 数据契约 | 申报表、差异桥、复盘表 | 是，本目录（参数脱敏） |
| 案例层 | 真实脱敏的 T+1 复盘 | 按错误类型索引的案例库 | 暂未建，需 2–3 周真实复盘积累 |

引擎层给的是通用结论；真实交易价值在私有数据（成本、合约、检修、弃电、人脉）里。实例层的作用是把私有数据挡在本地，只把**结构与口径**放进仓库。

## 2. 目录结构

```
instances/
├── README.md                       # 本文件：schema、填写流程、验收
├── shandong-storage-2026-11/       # 山东独立储能（96 点 / 15 分钟，现货 + 容量占位 + CfD）
├── shandong-pv-storage-2026-11/    # 山东光储联合（96 点，净出力申报 + 弃光/充电权衡）
├── shandong-thermal-2026-11/       # 山东煤电/热电（96 点，供热最小出力 + 增量块 + 调频备用）
├── gansu-wind-2027/                # 甘肃风电（96 点，现货 + 2027H1 机制电价 + 钓鱼法）
├── mengxi-wind-spot-2026-11/       # 蒙西风电（96 点，全电量实时结算 + 负价弃风 + CfD）
├── shanxi-storage-2026-11/         # 山西独立储能（288 点 / 5 分钟，两结算 + 熔断压力）
├── zhejiang-storage-2026-11/       # 浙江独立储能（288 点 / 5 分钟，现货转正 + 授权差价合约 + 午间负价压力）
├── mengxi-windsolar-storage-2026-11/  # 蒙西风光储联合（288 点 / 5 分钟，联合申报 + 禁放 + 循环上限）
└── shandong-submission-pipeline-2026-12/  # 山东申报执行流水线（阶梯化 → 校验 → 幂等提交 → 回执对账 → 四表桥）
```

每个实例目录结构一致：`instance.json`（唯一配置入口）、`run.py`（配置校验 → 申报 → 差异桥 → 复盘）、`make_demo.py`（D 级合成数据）、`README.md`、`pitfalls.md`、`data/`、`out/demo/`。

| 实例 | 主体 | 粒度 | 本包特有的建模点 |
|---|---|---|---|
| `shandong-storage-2026-11` | 独立新型储能 | 96 点 / 15 分钟 | 5 情景 DP 申报、CfD 覆盖、容量补偿占位（标准留空） |
| `shandong-pv-storage-2026-11` | 光伏 + 配建储能联合主体 | 96 点 / 15 分钟 | 联合净出力申报、弃光与充电权衡、不得电网充电、无容量补偿 |
| `shandong-thermal-2026-11` | 煤电/热电联产 | 96 点 / 15 分钟 | 供热最小出力 must-run、增量块成本报价、调频备用扣减、T+1 六桶差异桥 |
| `gansu-wind-2027` | 集中式风电场 | 96 点 / 15 分钟 | 风功率情景报量、机制电价双向差价、钓鱼法 D 级考核 |
| `mengxi-wind-spot-2026-11` | 集中式风电（增量、无机制） | 96 点 / 15 分钟 | 全电量单轨实时结算、风/价配对情景、负价弃风与 CfD、偏差考核 D 级 |
| `shanxi-storage-2026-11` | 独立新型储能 | 288 点 / 5 分钟 | 价差报价、日前 + 实时两结算、熔断窗口压力测试 |
| `zhejiang-storage-2026-11` | 独立新型储能 | 288 点 / 5 分钟 | 现货 2025-08-07 转正式（463 天试运行后）、授权差价合约约 90% 电量、午间负价压力测试；限价 −200–1,200 元/MWh 为年报/征求意见稿口径（B/C） |
| `mengxi-windsolar-storage-2026-11` | 风光储联合主体 | 288 点 / 5 分钟 | 风光联合申报、午间深负价 + 禁放（富裕程度 <0 为 C 级征求意见稿的 D 级代理）、循环 1.5 次/日拉格朗日上限、联合 vs 分开加成对比、5 桶差异桥 |
| `shandong-submission-pipeline-2026-12` | 独立新型储能（执行层样板） | 96 点 / 15 分钟 | 阶梯化修复顺序（量化 → 单调 → 裁剪）、规范化哈希、V001–V016 提交前校验、幂等状态机与租约、回执去重与孤儿、四表差异桥、五条不变量；确定性故障脚本与虚拟时钟 |

## 3. `instance.json` 六个块

### 3.1 `meta`：身份与边界

| 字段 | 含义 | 要求 |
|---|---|---|
| `instance_id` | 实例唯一名 | `省-主体-年月`，与目录同名 |
| `province` / `market` | 省份与市场 | 市场写全称，避免"山东现货"这种含糊口径 |
| `entity_type` | 主体类型 | 独立新型储能 / 新能源 / 售电公司 / VPP |
| `rule_version` | 规则版本与生效日 | 必须冻结到一个版本；跨版本要切段 |
| `data_cutoff` | 本包数据截止日 | 与 D-1 输入的发布时点一致 |
| `grade` | 整体来源级别 | A/B/C/D；`D` 表示合成样板 |
| `scope` | 纳入/未纳入的品种 | 写清边界，防止把占位当完整结算 |
| `units` | 单位约定 | 功率 MW、电量 MWh、价格 CNY/MWh、时段 0–95（15 分钟）或 0–287（5 分钟） |
| `disclaimer` | 免责声明 | D 级样板必须写明不构成建议 |

### 3.2 `rules`：省级规则与来源

每个规则子块都必须带 `grade` 和 `source`，缺一个配置校验就拒绝运行。当前 runner 识别：

| 子块 | 用途 | 关键字段 |
|---|---|---|
| `spot` | 现货限价、时段粒度 | `market_time_unit_min`、`points_per_day`、申报/出清上下限 |
| `settlement` | 结算口径 | `basis`（分账方式、容量补偿是否单列） |
| `capacity_compensation` | 容量补偿公式 | `formula`、`price_cny_per_kw_year`、`supply_demand_coefficient`、`status` |
| `storage_participation` | 储能参与方式 | `requirement`、`effective_from` |
| `new_energy_participation` | 新能源与配建储能联合参与 | `joint_metering`、`clearing_plan_min_mw`、`max_colocated_storage_ratio_pv`、`charge_source`、`grid_charge_allowed`、`bid_mode_code` |
| `negative_price` | 负价背景 | `hours_2025`、`floor_share_2025` |
| `vpp_threshold` | VPP 门槛（如适用） | `storage_class`，并注明不适用于独立储能本体 |

**规则值必须是"当前生效"版本**。征求意见稿、公示值、草案放独立字段（如 `draft_2026_08_28`）并标 `status`，不得写进生效字段。

### 3.3 `asset`：资产参数

| 字段 | 单位 | 说明 |
|---|---|---|
| `power_mw` | MW | PCS/并网点可用功率 |
| `energy_mwh` | MWh | 铭牌能量 |
| `usable_energy_mwh` | MWh | 必须等于 `energy_mwh × (soc_max − soc_min)`，校验会核对 |
| `rte` | — | 往返效率，内核按 `sqrt(rte)` 拆充放两侧 |
| `soc_min` / `soc_max` / `soc_init` | — | SOC 窗口与初始值 |
| `degradation_cny_per_mwh_throughput` | CNY/MWh | 按吞吐量线性折旧 |
| `fixed_cost_cny_per_day` | CNY/日 | 固定成本分摊（可为 0） |
| `effective_capacity_mw` | MW | 容量补偿的"有效容量"，不等于铭牌 |
| `solver_states` | — | DP 状态数，越大越精确越慢 |
| `grid_connection.import_limit_mw` / `export_limit_mw` | MW | 关口进出口限制 |

光储联合包另有 `asset.pv`（`capacity_mw`、`availability`）；`grid_connection.import_limit_mw` 在 `grid_charge_allowed=false` 时必须为 0。

资产块通常是**私有数据**。入库版本用占位值并标 `grade: D`；真实参数只放本地覆盖文件，不要提交。

### 3.4 `policy`：交易风格档（与资产参数分离）

风格是交易员的选择，不是事实。同一个资产换风格档，申报曲线就不同；复盘时必须能区分"风格造成的差异"和"预测/执行造成的差异"。

| 字段 | 含义 | 典型取值 |
|---|---|---|
| `profile_id` | 风格档名 | `balanced-v1`、`aggressive-spike-v1` |
| `declared_quantity_quantile` | 申报量取情景分位 | 0.3 保守 / 0.5 中性 / 0.7 激进 |
| `price_reference_quantile` | 参考价取情景分位 | 同上 |
| `discharge_markup_cny_per_mwh` | 放电报价加价 | 覆盖预测误差与风险溢价 |
| `charge_markup_cny_per_mwh` | 充电报价压价 | 越低越难中标 |
| `spike_threshold_cny_per_mwh` | 尖峰阈值 | 超过则改用 `spike_markup` |
| `spike_markup_cny_per_mwh` | 尖峰时段加价 | 用低价情景不中标换取高价情景收益 |
| `max_cycles_per_day` | 日循环上限 | 保护电池与考核 |
| `min_daily_spread_cny_per_mwh` | 最小日价差 | 低于此值不出手 |

风格指纹 = `policy` 块规范化 JSON 的 SHA-1 前 12 位，写入复盘表。换风格就换 `profile_id`，旧文件保留，便于横向比较。

### 3.5 `contracts`：合约与 CfD

当前支持固定量固定价的 CfD 覆盖：按 `quantity_mw`（可为标量或 96 点曲线）与 `price` 结算，等价于 `Qc·(Pc − P)`。未配置时按纯现货处理。中长期曲线分解、分时段合约、差价合约的参考点选择留到后续版本。

### 3.6 `data_contract`：输入契约

`d1` 块声明 D-1 情景价格文件的字段、情景列、权重和发布截止时点；`t1` 块声明 T+1 实际价格与计量充放电量。路径相对实例目录，绝对路径用于本地私有数据。

光储联合包另增 `price_scenario_fields` 与 `pv_scenario_fields` 两组列，按同一情景编号成对使用（低价情景对应高光伏），不能把价格与光伏独立抽样后随意拼配；`t1` 另需 `actual_pv_mw`、`actual_export_mw`、`actual_curtail_mw`，并满足 `光伏 − 充电 + 放电 − 上网 = 弃光`。

### 3.7 执行层实例的块（`shandong-submission-pipeline-2026-12`）

执行层实例不做策略优化，因此**不用 `asset` / `policy` / `contracts`**，改用四个块；`meta` 与 `rules` 的要求不变。

| 块 | 作用 | 关键字段 |
|---|---|---|
| `execution` | 主体、资源、批次、版本三元组、限额、精度占位、审批链 | `business_key_template`、`segments_per_slot`、`payload_decimals`、`limits`、`demo_precision`、`approval`、`warn_acknowledgements` |
| `gateway` | 模拟网关的时延、重试、租约与幂等假设 | `max_attempts`、`backoff_*`、`lease_ttl_seconds`、`dedupe_by_business_key` |
| `faults` | 确定性故障脚本 | `seed`、`events`（`target` + `kind`） |
| `data_contract` | `curve` / `clearing` / `meter` 三张输入表 | `required_fields`、`side_enum` |

执行层实例的规则块多两个：`rules.curve_requirements`（段数、单调性、价量精度）与 `rules.submission`（截止时刻、改单与撤销语义、幂等语义、回执格式、查单能力）。这两块当前**全部为 `null`**，配置校验会逐条列为待核实警告；演示用的精度、截止与去重行为都放在 `execution` / `gateway` 并标 D 级占位。

## 4. 输入格式

### 4.1 D-1（每时段 × 5 情景）

山东/甘肃为 96 点，山西为 288 点；字段名与 `data_contract.d1.scenario_fields` 一致。

```csv
date,slot,start,end,price_s1,price_s2,price_s3,price_s4,price_s5
2026-11-18,0,00:00,00:15,283.0,300.0,330.0,360.0,390.0
```

- 只能有一个交易日；`slot` 必须从 0 到 `points_per_day − 1` 连续无缺口；
- 价格列名与 `scenario_fields` 一致，权重之和为 1；
- 情景可以来自分位数（P10/P25/P50/P75/P90）、集合预报成员或人工情景，但**必须是 D-1 截止前可得的**。

光储联合包在同一行并列价格与光伏：

```csv
date,slot,start,end,pv_s1,pv_s2,pv_s3,pv_s4,pv_s5,price_s1,price_s2,price_s3,price_s4,price_s5
2026-11-18,48,12:00,12:15,108.0,129.0,150.0,168.0,183.0,100.0,30.0,-40.0,-90.0,-120.0
```

### 4.2 T+1（实际结算价与计量电量）

```csv
date,slot,actual_price,actual_discharge_mw,actual_charge_mw
2026-11-18,0,310.0,0.0,42.5
```

- 同一交易日、按实例的 `points_per_day` 齐全；
- 充放电量非负，且不得超过 `power_mw`；
- 同一时段不允许同时充放电；
- 没有实际数据时只出申报表，不跑差异桥（`--t1` 省略）。

## 5. 填写流程（约 30 分钟）

1. **复制实例目录**：`cp -r instances/shandong-storage-2026-11 instances/<省>-<主体>-<年月>`（光储联合复制 `shandong-pv-storage-2026-11`，热电复制 `shandong-thermal-2026-11`）；
2. **改 `meta`**：实例名、省份、主体类型、规则版本、数据截止日；
3. **核对 `rules`**：只填当前生效值，逐块写 `grade` 与 `source`；草案值放独立字段；
4. **填 `asset`**：用铭牌与台账；`usable_energy_mwh` 按 SOC 窗口重算；
5. **选 `policy`**：先沿用 `balanced-v1`，跑通后再调分位与加价；
6. **替换 CSV**：按第 4 节格式导出自己的 D-1 情景与 T+1 实际；
7. **跑 `--check-config`**：来源缺失、单位不一致、SOC 窗口非法会直接报错；
8. **跑一次全流程**：看申报摘要、情景 CVaR、差异桥残差是否为 0。

## 6. 运行与产物

```bash
# 只校验配置，打印来源表与警告
python skills/spot-bidding-quant/instances/shandong-storage-2026-11/run.py --check-config

# 用自带 D 级合成数据跑全流程
python skills/spot-bidding-quant/instances/shandong-storage-2026-11/run.py --demo

# 用自己的数据
python skills/spot-bidding-quant/instances/shandong-storage-2026-11/run.py \
  --d1 /path/to/d1.csv --t1 /path/to/t1.csv --out /path/to/out

# 山西 288 点 / 5 分钟实例
python skills/spot-bidding-quant/instances/shanxi-storage-2026-11/run.py --demo

# 山东光储联合 96 点实例
python skills/spot-bidding-quant/instances/shandong-pv-storage-2026-11/run.py --demo

# 山东煤电/热电 96 点实例
python skills/spot-bidding-quant/instances/shandong-thermal-2026-11/run.py --demo

# 蒙西风电 96 点实例（全电量实时结算 + 负价弃风 + CfD）
python skills/spot-bidding-quant/instances/mengxi-wind-spot-2026-11/run.py --demo

# 蒙西风光储联合 288 点实例（联合申报 + 禁放 + 循环上限）
python skills/spot-bidding-quant/instances/mengxi-windsolar-storage-2026-11/run.py --demo

# 山东申报执行流水线 96 点实例（阶梯化 → 校验 → 幂等提交 → 回执对账 → 四表桥）
python skills/spot-bidding-quant/instances/shandong-submission-pipeline-2026-12/run.py --demo

# 同一故障脚本、超时后不查单直接重发（复现重复申报）
python skills/spot-bidding-quant/instances/shandong-submission-pipeline-2026-12/run.py --demo --retry-policy naive

# 必须被拦截的输入（提交前即停，不产生受理记录）
python skills/spot-bidding-quant/instances/shandong-submission-pipeline-2026-12/run.py --demo-blocked
```

产物（默认 `out/<run>/`）：`bid_sheet.csv`（申报表，96 点或 288 点随实例）、`summary.json`（配置、情景、评估摘要）、`bridge.json` / `bridge.csv`（T+1 差异桥）、`review.md`（复核表）。

## 7. 配置校验与实际拦截

`run.py` 的 `validate_instance` 会拒绝：

- 缺 `meta` 必填项、缺 `rules`/`asset`/`policy`/`data_contract`；
- 任一规则块缺 `grade` 或 `source`；
- `points_per_day ≠ 24×60 / market_time_unit_min`；
- 限价不满足 `clear_floor ≤ declare_floor < declare_cap ≤ clear_cap`；
- `usable_energy_mwh ≠ energy_mwh × (soc_max − soc_min)`；
- `soc_min ≥ soc_max` 或 `soc_init` 越界；
- 情景权重之和不为 1、情景列数与权重数不一致；
- 光储联合包额外校验：储能功率 ≤ 光伏容量 × 50%、并网出口 ≤ 出清计划上限（光伏额定容量）、`grid_charge_allowed=false` 时购电上限必须为 0、储能时长 ≥ 2 h、`bid_mode_code` 只能是 `quantity_only` / `price_quote`；
- 合约覆盖超过 1、或合约类型不是 CfD（光储联合包 v1 不接受中长期/CfD 合约，改用中长期持仓实例包）；
- 热电包额外校验：供热最小出力 ≤ 额定功率、调频预留 + 供热最小出力 ≤ 额定功率、辅助服务里程/价格不超上限。

输入数据会拒绝：多交易日、缺时段、重复点、价格越界、充放电同时为正、电量超过功率上限。

## 8. 验收标准

| 项 | 标准 |
|---|---|
| 填写时间 | 熟悉规则的人 ~30 分钟；只需改 JSON 与 CSV |
| 运行时间 | 5 情景 × 96 点 DP，单机 < 1 分钟；288 点约为其 3 倍 |
| 非法配置 | 明确报错并指出字段路径，不静默降级 |
| 规则溯源 | 每个规则块有 `grade` + `source`，未核实项写 `status` |
| 差异桥 | 残差 < 1e-6 CNY，科目可分 |
| 数据本地 | 真实资产/合约/计量数据不上传，仓库只存结构与 D 级样例 |
| 验收口径 | **不看样本内 PnL**；看流程是否跑通、口径是否可复现、差异是否可归因 |

## 9. 数据安全边界

- 仓库内的 `data/*.csv` 是 `make_demo.py` 生成的合成数据（D 级），不代表任何真实电站；
- 真实数据用 `--d1/--t1/--out` 指向仓库外路径，或放本地被 `.gitignore` 覆盖的目录；
- 不要把真实成本、合约价、计量曲线、检修计划写进 `instance.json` 后提交；
- 实例包只记录"方法与结构"，不记录"商业项目溯源"。

## 10. 新增实例

1. 选一个**已正式运行、规则版本稳定**的省份与主体；
2. 复制最接近的现有实例（现货电能量型复制山东储能，光储联合复制山东光储，热电型复制山东煤电，机制电价型复制甘肃，5 分钟型复制山西），保留 `run.py` 的校验骨架，改省份规则、资产与复核表标题；
3. 新建 `instance.json`，六个块齐全，规则值全部带来源级别；
4. 在 `pitfalls.md` 写本省易错点（限价正负号、口径混用、批次混用、草案当现行）；
5. 跑 `--check-config` 与 `--demo`，把关键输出写进实例 `README.md`；
6. 不改知识库计数，不改 `knowledge/`；实例是技能目录内的配置层。

已落地的其他主体层：售电侧见 [`skills/retail-electricity-risk/instances/`](../../retail-electricity-risk/instances/README.md)（广东 2026、江苏 2027），VPP 侧见 [`skills/virtual-power-plant/instances/`](../../virtual-power-plant/instances/README.md)（上海、浙江、江苏快响），储能投资侧见 [`skills/storage-investment-operations/instances/`](../../storage-investment-operations/instances/README.md)（安徽、广东），电费侧见 [`skills/tariff-bill-optimization/instances/`](../../tariff-bill-optimization/instances/README.md)（江苏工商业）。再往后才是配置向导与匿名复盘库。
