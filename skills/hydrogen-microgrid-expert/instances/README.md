# 氢能与微电网实例层：一省一微网的配置切片

> 目录定位：`skills/hydrogen-microgrid-expert/instances/` 是氢能与微电网技能的**样板实例层**，不是知识模块，不改变知识库的分区/模块计数。每个子目录是"一省 + 一类微网 + 一套规则/参数"的配置包；用户只改 `instance.json` 与 CSV，不改代码。

## 1. 为什么有这一层

引擎层（`SKILL.md` 与知识库 11 篇）回答"氢在微网里怎么选型、怎么定容、怎么算 LCOH/IRR、怎么保供与验收"；实例层回答"**这个省、这个风光储氢配置、这组电价与氢价，LCOH/IRR 是多少、敏感性往哪走**"。两层分工：

| 层 | 输入 | 输出 | 是否入库 |
|---|---|---|---|
| 技能层 | 11 篇知识模块 + 口径规则 | 判断树、公式、边界、检查清单 | 是，`SKILL.md` / `SKILL_EN.md` |
| 实例层 | 本省参数 + 24 h 代表日曲线 + 设备/财务假设 | 调度、LCOH、IRR/NPV、敏感性、复核表 | 是，本目录（D 级合成） |

## 2. 目录结构

```
instances/
├── README.md                                    # 本文件：schema、运行、边界
└── mengxi-20mw-hydrogen-microgrid-2026-12/      # 蒙西 20 MW 风光储氢微网（D 级合成）
    ├── instance.json                            # 唯一配置入口
    ├── run.py                                   # 校验 → 24 h 调度 → 年化 → LCOH/IRR → 敏感性
    ├── make_demo.py                             # 生成 24 h 合成曲线
    ├── README.md                                # 使用说明与基准输出
    ├── pitfalls.md                              # 8 条易错点
    ├── data/profile_demo.csv                    # 24 h 风光/负荷/电价
    └── out/demo/                                # dispatch/lcoh/sensitivity/summary/review
```

## 3. `instance.json` 五个块

| 块 | 用途 | 关键字段 |
|---|---|---|
| `meta` | 身份与边界 | `instance_id`、`province`、`market`、`entity_type`、`rule_version`、`data_cutoff`、`grade`、`scope`、`disclaimer` |
| `rules` | 设备与财务规则 | `electrolyzer`（电耗/最低负荷/CAPEX/O&M）、`storage`（储氢/FC）、`finance`（折现/寿命/氢价/机会电费）、`grid`（价格源） |
| `asset` | 微网规模 | 风电/光伏/负荷/电解槽/储氢/FC/电池 MW、MWh、t |
| `policy` | 敏感性网格 | 电价、氢价、CAPEX 倍数 |
| `data_contract` | 数据契约 | 代表日 CSV 路径与必需列 |

> 每个 `rules.*` 块必须带 `grade` 与 `source`，缺一个 `run.py` 就拒绝运行；`meta.grade = D` 表示合成样板。

## 4. 运行与验收

```bash
# 配置校验
python skills/hydrogen-microgrid-expert/instances/mengxi-20mw-hydrogen-microgrid-2026-12/run.py --check-config

# 全流程（D 级合成）
python skills/hydrogen-microgrid-expert/instances/mengxi-20mw-hydrogen-microgrid-2026-12/run.py --demo

# 重新生成合成曲线
python skills/hydrogen-microgrid-expert/instances/mengxi-20mw-hydrogen-microgrid-2026-12/make_demo.py
```

验收要点：
- `run.py --check-config` 退出码 0，打印 provenance 与资产/规则检查；
- `out/demo/summary.json` 存在且含 `annual`、`lcoh`、`finance`、`provenance`；
- `dispatch.csv` 24 行、小时 0–23 连续、逐时功率平衡；
- 两种 LCOH 边界（仅电解槽 / 含储氢+FC）分别输出，不混用；
- 所有输出标 D 级合成，不得直接用于真实可研、报价或合同。

## 5. 边界

- 代表日 ×365 年化，未计季节、检修、衰减、电堆更换与极端天气；真实项目应换 8,760 h 数据并做压力测试。
- 未计储运、合成氨/甲醇、认证、补贴、绿证/碳、辅助服务/需求响应与融资结构。
- 本层不替代安全评价、并网测试、消防设计或法律意见；相关要求见知识库《氢微网安全标准与验收-2026-12》。
