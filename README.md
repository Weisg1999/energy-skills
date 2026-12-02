<p align="center">
  <img src="knowledge/assets/logo-book.svg" alt="Energy Skills 标识" width="88">
</p>

<h1 align="center">Energy Skills</h1>

<p align="center">
  <strong>把电力市场知识变成 AI 可执行的判断</strong><br>
  9 份领域技能 · 151 个知识模块 · 32 个可运行实例包 · 13 个内容分区
</p>

<p align="center">
  <a href="CHANGELOG.md"><img alt="version v2.9" src="knowledge/assets/badge-version.svg"></a>&nbsp;
  <a href="knowledge/index.html"><img alt="151 knowledge modules" src="knowledge/assets/badge-modules.svg"></a>&nbsp;
  <a href="更新清单.md"><img alt="data cutoff 2026-12-02" src="knowledge/assets/badge-cutoff.svg"></a>&nbsp;
  <a href="LICENSE"><img alt="license CC BY-NC 4.0" src="knowledge/assets/badge-license.svg"></a>
</p>

<p align="center">
  <a href="https://weisg1999.github.io/energy-skills/"><strong>在线知识库</strong></a> ·
  <a href="knowledge/instances.html">实例包矩阵</a> ·
  <a href="knowledge/黄金问答集-2026-11.md">黄金问答</a> ·
  <a href="CHANGELOG.md">更新记录</a> ·
  <a href="README_EN.md">English</a>
</p>

Energy Skills 是一套面向 AI 助手的电力领域知识与执行库：用 `SKILL.md` 约束模型的角色、口径与推理路径，用知识模块提供事实与规则，用实例包把“规则”跑成“结果”。

当前版本 **v2.9**，数据截止 **2026-12-02**，正文 77,442 行。知识中心、151 个阅读页、技能页、检索索引与可信度文件均由脚本生成。

> **v2.9 更新**：新增年度复盘、规则条款库、VPP 聚合商运营、绿电直连、核电、南方区域、氢能、海上风电、韩国市场与 2026-12 增量调研；黄金问答集扩至 **106 问**。回填 814 号 VPP 指引、2027 机制电价与容量电价。详见 [CHANGELOG](CHANGELOG.md)。

---

## 为什么值得用

- **可注入**：9 份技能都是完整 Markdown 手册，直接作为系统提示或上下文使用，不需要先搭应用。
- **可运行**：32 个实例包覆盖配置校验、申报、出清、结算与差异桥，演示数据统一标为 D 级合成。
- **可核查**：关键数字标来源级别与数据时点；草案、公示值、正式结果和“待核实”严格分开。
- **可维护**：frontmatter、更新台账、构建校验与 Python 自测共同约束内容，不靠人工记忆同步。

## 60 秒开始

### 1. 只想查资料

打开[在线知识库](https://weisg1999.github.io/energy-skills/)，按分类筛选或全文检索；也可以先看：

- [2026 电力市场年度复盘与 2027 观察](knowledge/2026电力市场年度复盘与2027观察-2026-12.md)
- [省级市场状态表](knowledge/省级市场状态表-2026-11.md)
- [电力市场规则条款库](knowledge/电力市场规则条款库-2026-12.md)

### 2. 想让 AI 按专家口径回答

选择下表中的一份技能，把 `skills/<name>/SKILL.md` 注入模型上下文；需要英文时使用同目录的 `SKILL_EN.md`。支持自定义技能的工具可直接注册整个 `skills/<name>/` 目录。

### 3. 想先跑出一个结果

```bash
git clone https://github.com/Weisg1999/energy-skills.git
cd energy-skills

python skills/virtual-power-plant/instances/shanghai-vpp-2026-11/run.py --check-config
python skills/virtual-power-plant/instances/shanghai-vpp-2026-11/run.py --demo
```

这个上海 VPP 实例会依次生成基线、组合申报、情景结算、T+1 响应认定、差异桥与复核表，输出到实例目录的 `out/demo/`。全部演示数据为合成数据；真实数据通过命令行参数从仓库外传入。

## 按任务选技能

| 你要做什么 | 使用哪份技能 | 实例包 |
|---|---|---:|
| 查市场规则、中长期、结算、持仓与风控 | [电力交易专家](skills/electricity-trading-expert/SKILL.md) · [EN](skills/electricity-trading-expert/SKILL_EN.md) | 7 |
| 做负荷/电价预测、报价、回测与 T+1 归因 | [现货报价量化专家](skills/spot-bidding-quant/SKILL.md) · [EN](skills/spot-bidding-quant/SKILL_EN.md) | 8 |
| 做资源聚合、基线、申报、结算与聚合商运营 | [虚拟电厂专家](skills/virtual-power-plant/SKILL.md) · [EN](skills/virtual-power-plant/SKILL_EN.md) | 6 |
| 做零售套餐、客户组合、偏差与批零倒挂分析 | [售电零售与风险专家](skills/retail-electricity-risk/SKILL.md) · [EN](skills/retail-electricity-risk/SKILL_EN.md) | 4 |
| 做储能 LCOS、IRR、容量电价与退化测算 | [储能投资与运营专家](skills/storage-investment-operations/SKILL.md) · [EN](skills/storage-investment-operations/SKILL_EN.md) | 2 |
| 做新能源机制电价、LCOE、并网与项目投决 | [新能源项目开发与并网专家](skills/renewable-project-development/SKILL.md) · [EN](skills/renewable-project-development/SKILL_EN.md) | 1 |
| 做碳履约、CCER、CBAM 与产品碳足迹 | [碳资产管理专家](skills/carbon-asset-expert/SKILL.md) · [EN](skills/carbon-asset-expert/SKILL_EN.md) | 1 |
| 做 96 点调度、SOC、AGC/AVC 与场站控制 | [EMS 优化调度专家](skills/ems-dispatch/SKILL.md) · [EN](skills/ems-dispatch/SKILL_EN.md) | 2 |
| 拆电费单、算需量、分时与零售套餐 | [电价与电费优化专家](skills/tariff-bill-optimization/SKILL.md) · [EN](skills/tariff-bill-optimization/SKILL_EN.md) | 1 |

> 简单选择：规则与结算看交易，报价与回测看现货，聚合与运营看 VPP，项目投决看储能/新能源，逐时段执行看 EMS，账单与套餐看电价/售电。

## 文档导航

README 不再复制完整目录；最新、可检索的内容以知识中心为准。

| 你要找什么 | 推荐入口 |
|---|---|
| 全部知识与全文检索 | [知识中心](https://weisg1999.github.io/energy-skills/) · [仓库内入口](knowledge/index.html) |
| 2026 年发生了什么、2027 年看什么 | [年度复盘与 2027 观察](knowledge/2026电力市场年度复盘与2027观察-2026-12.md) |
| 某省现货状态与单省规则 | [省级市场状态表](knowledge/省级市场状态表-2026-11.md) |
| 政策文号、条款位置与有效状态 | [规则条款库](knowledge/电力市场规则条款库-2026-12.md) · [政策列表](knowledge/政策列表-2026-11.md) |
| 海外市场与英文摘要 | [INDEX_EN](knowledge/INDEX_EN-2026-11.md) |
| 可运行案例 | [实例包矩阵](knowledge/instances.html)（32 包 / 12 个省级地区） |
| 106 个高频问答与回归测试 | [黄金问答集](knowledge/黄金问答集-2026-11.md) |
| 内容时效与复核节奏 | [更新清单](更新清单.md) · [CHANGELOG](CHANGELOG.md) |

## 质量与边界

| 机制 | 约定 |
|---|---|
| 来源分级 | A 官方原文/统计，B 交易中心/央企/协会，C 媒体/研究，D 本库测算；D 级示例明确标“合成” |
| 状态管理 | 现行、即将施行、草案、征求意见稿、公示值与正式结果分别标注，不把草案写成现行 |
| 回归验证 | 106 个黄金问答 + 9 个技能自测 + 仿真实验室 + 电价预测实验；CI 校验结构、链接、版本与数字 |
| 可信度登记 | `credibility.json` 维护 22 项 C 级工单、57 项未定事项、32 条事件日历，可过滤不可引用数字 |
| 生成物管理 | 首页、阅读页、检索索引与可信度文件全部由脚本生成，`--check` 比对，禁止手改 |

截至 **2026-12-02**：814 号 VPP 指引已印发；2026 现货基本规则仍为征求意见稿；2027 机制电价 24 省出细则、11 省公示结果，广东 0.300 仍为公示值。引用前仍应回到官方原文。

## 维护与贡献

| 目录 | 职责 |
|---|---|
| `skills/` | 9 份技能、Python 工具、自测与 32 个实例包 |
| `knowledge/` | 151 个知识模块、数据源、模板与生成物 |
| `scripts/` | 构建、可信度、链接、版本与维护校验 |
| `.github/workflows/` | 一致性检查、Pages 发布与定期维护 |
| `更新清单.md` | P0 月度、P1 季度、P2 半年、P3 年度及事件驱动复核 |

贡献内容时遵循三条规则：

1. **只改源文件**：知识内容改 `knowledge/*.md`，技能改 `SKILL.md` 与 `SKILL_EN.md`，实例改 `instance.json` / CSV；不要手改生成物。
2. **同步台账**：新增或更新模块时同步 `knowledge.config.mjs`、`INDEX_EN`、`更新清单.md` 与相关问答；不要只改单篇正文。
3. **提交前验证**：重建生成物并运行校验。

```bash
node scripts/build-province-matrix.mjs
node scripts/build-knowledge-html.mjs
node scripts/build-province-matrix.mjs --check
node scripts/build-knowledge-html.mjs --check
node scripts/check-consistency.mjs
node scripts/check-maintenance.mjs --check
```

纠错请附模块链接、官方原文与文号；新增实例包请同时提供 README、`pitfalls.md` 和可运行的 `--check-config`。版本发布遵循“一次提交、一个版本”，标题为 `vX.Y：…`。

## 许可与说明

- 内容采用 [CC BY-NC 4.0](LICENSE)：署名后可复制、分发与改编，**不得用于商业用途**。
- 笔记是对原书与公开资料的主题化摘要，不替代原书、政策原文或当地法律/税务意见。
- 价格判断与测算框架仅供学习研究，不构成投资建议；真实项目请使用经核验的数据重新计算。
- 主要参考：《电力现货市场101问》《电力现货市场实务》《电力系统经济学原理》《走近虚拟电厂》《中国碳排放权交易实务》《碳管理：从零通往碳中和》，以及发改委、能源局、交易机构与各省公开文件。

<p align="center">
  <strong>如果这个仓库对你有帮助，欢迎 Star 或分享给电力交易、储能投决与 VPP 同事。</strong><br>
  <sub>最后更新于 2026-12-02 · <a href="#energy-skills">回到顶部</a></sub>
</p>
