# 山东申报执行流水线 · 2026-12 样板实例

> 把「意图曲线 → 阶梯化 → 申报包 → 提交前校验 → 幂等提交 → 回执对账 → 四表差异桥」跑成一条可复现的执行流水线：虚拟时钟 + 确定性故障脚本，同一 seed 必然复现同一轨迹。
>
> 所有演示数据为 **D 级合成数据**，不代表任何真实主体、真实接口或真实申报；未核实的规则值一律留 `null` 并标注待核实。

## 1. 一条命令

```bash
# 配置校验 + 来源表 + 未核实项
python skills/spot-bidding-quant/instances/shandong-submission-pipeline-2026-12/run.py --check-config

# 全流程：阶梯化 → 校验 → 提交 → 回执对账 → 四表差异桥 → 不变量检查
python skills/spot-bidding-quant/instances/shandong-submission-pipeline-2026-12/run.py --demo

# 同一个故障脚本，但超时后不查单直接重发（用来复现重复申报）
python skills/spot-bidding-quant/instances/shandong-submission-pipeline-2026-12/run.py --demo --retry-policy naive

# 必须被拦截的输入：提交前就停，不产生任何受理记录
python skills/spot-bidding-quant/instances/shandong-submission-pipeline-2026-12/run.py --demo-blocked

# 重试耗尽后的人工处置留痕
python skills/spot-bidding-quant/instances/shandong-submission-pipeline-2026-12/run.py \
  --demo --max-attempts 1 --disposition "转人工通道，按未申报登记"
```

合成数据可重新生成：

```bash
python skills/spot-bidding-quant/instances/shandong-submission-pipeline-2026-12/make_demo.py
```

## 2. 交付物

| 文件 | 内容 |
|---|---|
| `instance.json` | 唯一配置入口：`meta` / `rules` / `execution` / `gateway` / `faults` / `data_contract` |
| `data/curve_demo.csv` | 96 点 × 3 段意图曲线（合成，含 3 处待修复的量化/单调/越限瑕疵） |
| `data/curve_blocked_demo.csv` | 必须被拦截的曲线（4 条 BLOCK） |
| `data/clearing_demo.csv` / `data/meter_demo.csv` | 出清表与计量表（分方向） |
| `out/demo/declaration.json` | 申报包 + 规范化哈希 + 是否允许提交 |
| `out/demo/repair_report.csv` | 逐段修复记录：原始值、修复后值、动作与原因 |
| `out/demo/validation.csv` | V001–V016 逐条结论（BLOCK / WARN / INFO / SKIPPED / NOT_APPLICABLE） |
| `out/demo/state_log.csv` | 状态机迁移日志（虚拟时钟、原因码、尝试次数） |
| `out/demo/accepted_records.csv` / `receipts.csv` | 网关受理记录与原始回执流（含重复、乱序、孤儿） |
| `out/demo/bridge.csv` / `bridge.json` | 四表差异桥：执行层 / 市场层 / 计量层，残差为 0 |
| `out/demo/invariants.csv` | 五条不变量的检查结果 |
| `out/demo/review.md` | 复核表：来源、修复、校验、状态机、对账、差异桥、不变量、三个复核问题 |
| `pitfalls.md` | 执行层 10 条易错点 |

## 3. 运行逻辑

1. **配置校验**：七个块齐全；每个规则块有 `grade` + `source`；96 点与 15 分钟一致；限价满足 `clear_floor ≤ declare_floor < declare_cap ≤ clear_cap`；`null` 字段逐条列为待核实警告，不填估算值。
2. **阶梯化三步**（顺序不能换）：先量化 → 再修单调 → 最后裁剪越限。裁剪是单调变换，因此不会破坏已修好的单调性。
   - 量化：量 0.1 MW、价格 0.01 CNY/MWh（D 级占位）。
   - 单调：放电侧价格随累计量**非增**，充电侧**非减**；违反幅度 ≤ 容差才修复，超出容差直接留给 V014 拦截。
   - 越限：只有「越界幅度 ≤ 量化步长」才裁剪到限价；原始意图越限按 V003 拦截，**不默认强提**。
   - 量越限不裁剪：裁剪量会改变意图与能量平衡，必须退回重算。
3. **申报包与规范化哈希**：价量一律用十进制字符串、固定小数位；哈希只覆盖业务报文，不含 trace_id 与尝试次数等易变元数据。
4. **提交前校验**：V001–V016 逐条判定；`BLOCK` 或未确认的 `WARN` 一律不提交。V005/V007 标 NOT_APPLICABLE，V006 标 SKIPPED（限值待核实，不估算）。
5. **幂等提交**：业务键唯一约束 + 请求哈希冲突检测 + 租约；**超时先进 RETRY 并按业务键查单，查不到才重发**；退避抖动由业务键与尝试次数的哈希决定，不用随机数发生器。
6. **回执对账**：按受理号与内容哈希去重；乱序回执按状态迁移条件处理；业务键无法匹配的按孤儿登记，不当作本方申报。
7. **四表差异桥**：申报 → 受理 → 出清 → 计量，三个桶相加等于总差异，残差必须为 0。
8. **不变量检查**：同一业务键至多一笔有效申报、ACKED 不可回退、结果未知不得计入已申报、限额账本恒等式、账本已提交量等于网关受理量。

## 4. 合成演示的基准输出（交付日 2026-12-10）

| 项目 | 值 |
|---|---:|
| 阶梯段数 | 96 点 × 3 段 = 288 段 |
| 修复动作 | 量化 1 处、单调修复 1 处、价裁剪 1 处 |
| 提交前校验 | BLOCK 0 / WARN 0 / INFO 13 |
| 网关调用 | 提交 2 次、查单 4 次 |
| 终态 | ACKED（受理记录 1 条） |
| 回执 | ACK 一致 1、重复 1、孤儿 1、字段不符 0 |
| 申报 → 受理 → 出清 → 计量 | 962.500 → 962.500 → 951.300 → 950.416 MWh |
| 差异桶 | 执行层 0.000、市场层 −11.200、计量层 −0.884 MWh |
| 差异桥残差 | 0.000 MWh |
| 不变量 | 五条全部通过 |

同一个故障脚本换成 `--retry-policy naive`（超时后不查单直接重发）：

| 项目 | 值 |
|---|---:|
| 受理记录 | **2 条**（同一业务键、同一请求哈希） |
| 执行层差异桶 | **+962.500 MWh** |
| 不变量 | **INV-1 违反**（两笔有效申报）、**INV-5 违反**（账本已提交 ≠ 网关受理） |

`--demo-blocked` 的输入在提交前即被拦下，不产生任何受理记录：

| 规则 | 原因码 | 触发点 |
|---|---|---|
| V003 | PRICE_OUT_OF_RANGE | 20:00 报价 1350，超出申报上限且越界大于量化步长 |
| V004 | VOLUME_OUT_OF_RANGE | 17:30 累计 120 MW 超上限；22:30 量化后段量为 0 低于下限 |
| V010 | LOOKAHEAD_DETECTED | slot 5 的 `published_at` 晚于决策时点 |
| V014 | CURVE_INVALID | 15:00 单调性违反 20 CNY/MWh，超出容差 |

## 5. 参数状态：已核实 / 待核实

| 参数 | 值 | 级别 | 状态 |
|---|---|---|---|
| 现货申报限价 | −80 ~ 1,300 CNY/MWh | B/C | 已核实（当前执行） |
| 申报粒度 | 96 点 × 15 分钟 | B/C | 已核实 |
| 阶梯段数上限 | `null` | — | **待核实**；本包固定 3 段仅作演示 |
| 单调性要求 | `null` | — | **待核实**；本包按「放电非增、充电非减」演示 |
| 价量精度 | `null` | — | **待核实**；本包用 0.01 / 0.1 占位 |
| 申报截止时刻 | `null` | — | **待核实**；`execution.demo_deadline_local` 为 D 级占位 |
| 改单 / 撤销语义 | `null` | — | **待核实**；本包不实现改单 |
| 机构侧幂等语义 | `null` | — | **待核实**；模拟网关按「不按业务键去重」的最坏情形运行 |
| 回执格式与查单能力 | `null` | — | **待核实**；本包回执为合成结构 |
| 爬坡限值 | `null` | — | **待核实**；V006 标 SKIPPED，不估算 |
| 主体 / 资源 / 批次 / 审批 / 限额 | — | D | 合成占位 |

未核实项不会被估算或编造：配置校验逐条打印警告，复核表第 1 节列出全部 `null` 字段。

## 6. 依赖与边界

- **依赖**：仅 Python 标准库；金额与电量全程用 `Decimal`，不用二进制浮点。
- **确定性**：虚拟时钟 + 显式故障脚本 + 哈希抖动；不读系统时钟，不用随机数发生器。同一输入重跑，产物逐字节一致。
- **纳入**：阶梯化与修复、申报包与规范化哈希、提交前校验、幂等状态机与租约、回执对账、四表差异桥、不变量检查。
- **未纳入**：策略优化与 SOC 能量平衡（见 `shandong-storage-2026-11`）、出清仿真、辅助服务、中长期分解、改单与撤销、结算科目分解。
- **不是**：不是实盘下单工具，不是交易中心结算的替代品，不是投资建议。
- 真实数据放在仓库外，用 `--curve/--clearing/--meter/--out` 指向本地路径；仓库内只保留 D 级合成样例。

## 7. 相关入口

- 实例层 schema 与填写流程：[`../README.md`](../README.md)
- 执行层方法：[`../../../../knowledge/电力交易自动化与AI Agent-2026-12.md`](../../../../knowledge/电力交易自动化与AI Agent-2026-12.md) §7A–§7C
- 策略层实例（同一省份、同一主体类型）：[`../shandong-storage-2026-11/README.md`](../shandong-storage-2026-11/README.md)
- 执行层易错点：[`pitfalls.md`](pitfalls.md)
- 山东市场规则背景：[`../../../../knowledge/山东电力市场-2026-11.md`](../../../../knowledge/山东电力市场-2026-11.md)
