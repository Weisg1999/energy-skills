<p align="center">
  <img src="knowledge/assets/logo-book.svg" alt="Energy Skills 标识" width="88">
</p>

<h1 align="center">Energy Skills</h1>

<p align="center">
  <strong>电力领域知识库 · AI 技能 · 可运行实例</strong><br>
  197 个知识模块 · 13 份领域技能 · 34 个可运行实例包 · 16 个内容分区
</p>

<p align="center">
  <a href="CHANGELOG.md"><img alt="version v2.27" src="knowledge/assets/badge-version.svg"></a>&nbsp;
  <a href="knowledge/index.html"><img alt="197 knowledge modules" src="knowledge/assets/badge-modules.svg"></a>&nbsp;
  <a href="更新清单.md"><img alt="data cutoff 2026-12-29" src="knowledge/assets/badge-cutoff.svg"></a>&nbsp;
  <a href="LICENSE"><img alt="license CC BY-NC 4.0" src="knowledge/assets/badge-license.svg"></a>
</p>

<p align="center">
  <a href="https://weisg1999.github.io/energy-skills/"><strong>在线知识库</strong></a> ·
  <a href="knowledge/instances.html">实例包矩阵</a> ·
  <a href="knowledge/黄金问答集-2026-11.md">黄金问答</a> ·
  <a href="CHANGELOG.md">更新记录</a> ·
  <a href="README_EN.md">English</a>
</p>

Energy Skills 是一套电力领域知识库与 AI 技能库：知识模块提供事实、规则与口径，`SKILL.md` 约束模型的角色与推理路径，实例包把“规则”跑成可复核的“结果”。

当前版本 **v2.27**，数据截止 **2026-12-29**，正文 96,073 行。知识中心、197 个阅读页、13 份技能页、34 个实例包、检索索引与可信度文件均由脚本生成。

> **v2.27 更新**：按《更新清单》执行 2026-12-29 P0 事件复核——**江苏**电力现货 12-24 转正式运行（2025-09-01 起连续 479 天），2027 增量竞价 12-28/29 公示光伏+陆上风电 0.3588 元/kWh、131.14 亿 kWh、110,934 项；**广东** 2026 机制电价 2304 号正式 0.300 元/kWh、79.35 亿 kWh；**西藏** 2025-12-29/2026-03-27 正式细则与 2027 年度方案（直接交易约 80 亿 kWh、代理购电约 98 亿 kWh，2027-01-01 取消工商业目录电价）；国家现货/零售规则、法国 PL-4、西班牙首拍、日本 LTDA、德国 StromVKG、天津等开放项复核记录同步。版本 v2.25 → v2.27，数据截止 2026-12-24 → 2026-12-29，正文 95,994 → 96,044 行、更新记录 159 → 160 条。详见 [CHANGELOG](CHANGELOG.md)。

> **12 月复核更新**：12-14 批次回填 9 省 2027 年度方案与 12 月新规（山东 868 号、山西 174/243 号、浙江 243 号与细则 4.0、甘肃 2027 年度交易、蒙西 305 号、福建 2027 方案、陕西 1621/1554 号、湖北 277 号、上海迎峰度冬），并改用国家能源局 10 月底装机（41.6 亿 kW）；12-22 批次回填 7 省 136 结果（河北南网、冀北、重庆已正式公布；上海、湖北、四川、山西公示）、安徽 2027 年中长期指南、江苏分布式聚合新规与国家能源局 11 月用电量（1—11 月 98,162 亿 kWh、+3.7%）；12-23 批次加厚储能与 EMS 三篇（集控 EMS 架构、EMS 数据接口参考架构、储能 EMS 网络安全与云边协同），补控制权限矩阵、群级优化模型、量化时延预算、字段契约/报文示例/非功能契约、远程运维工单与审批矩阵、断云 30 分钟状态机、多租户越权审计清单及 3 个 D 级可复算算例；12-24 批次加厚储能交易、碳管理、预测与海外市场共 24 篇，补完整交易日/两充两放/固定租金/调频收益/保本电价/收入栈/分配三准则/漂绿自检/盈亏平衡减排量/电气化耦合/误差表/PICP-PINAW/影子运行等算例与模板，术语字典增 §6A 储能交易与 EMS 口径 17 条，并完成 7 项 P0 触发项复核（均未检得可销项正式结果，保持开放）。详见 [CHANGELOG](CHANGELOG.md)。

---

## 为什么值得用

- **可注入**：13 份技能都是完整 Markdown 手册，直接作为系统提示或上下文使用，不需要先搭应用。
- **可运行**：34 个实例包覆盖配置校验、申报、出清、结算、调度与差异桥，演示数据统一标为 D 级合成。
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

python skills/hydrogen-microgrid-expert/instances/mengxi-20mw-hydrogen-microgrid-2026-12/run.py --demo
```

这个上海 VPP 实例会依次生成基线、组合申报、情景结算、T+1 响应认定、差异桥与复核表；氢能微网实例会生成 24 h 调度、两种 LCOH 边界、IRR/NPV 与电价×氢价敏感性网格，均输出到实例目录的 `out/demo/`。全部演示数据为合成数据；真实数据通过命令行参数从仓库外传入。

### 4. 按你的角色读

不确定从哪里开始？[guides/](guides/README.md) 提供六份画像阅读指南，每份回答"从哪开始读、按什么顺序读、跑什么实例、注意什么口径"：

| 画像 | 指南 |
|---|---|
| 电力交易员（现货报价、风控、交易台作业） | [电力交易员](guides/电力交易员.md) |
| 售电与能源营销（零售套餐、购电组合、客户方案） | [售电与能源营销](guides/售电与能源营销.md) |
| 产品经理与研发（能源 SaaS/EMS/交易系统） | [产品经理与研发](guides/产品与研发.md) |
| VPP 与聚合商运营（814 号、聚合门槛、结算分成） | [VPP 与聚合商运营](guides/VPP与聚合商运营.md) |
| 场站投资与资产运营（投决、收益测算、容量/机制电价） | [场站投资与资产运营](guides/场站投资与资产运营.md) |
| 政策研究与咨询（查文号、核口径、找条款） | [政策研究与咨询](guides/政策研究与咨询.md) |

## 知识库索引

知识库与技能同等重要：**197 个模块按 16 个分区组织**。下表给出领域级地图和代表入口；完整标题、摘要与正文请到[知识中心](https://weisg1999.github.io/energy-skills/)检索，不必在 README 里维护第二份全文目录。

| 分区 | 模块数 | 覆盖领域与代表入口 |
|---|---:|---|
| 基础 | 11 | 通识 A–I、系统物理、经济学与常规电源资产：[通识 A](knowledge/电力系统通识-A-格局与主体.md) · [通识 B](knowledge/电力系统通识-B-发输配变用.md) · [通识 I](knowledge/电力系统通识-I-相量标幺值与元件参数-2026-12.md) · [经济学原理](knowledge/电力系统经济学原理-主题笔记.md) |
| 现货 | 19 | 现货 101 问、出清与价格、量化风控、月度复盘、交易自动化与 AI Agent：[101 问 A](knowledge/电力现货市场101问-A-基础与价格机制.md) · [现货出清](knowledge/现货出清与价格形成-2026-11.md) · [量化风控](knowledge/量化报价与交易风控-工程化-2026-11.md) · [交易自动化与 AI Agent](knowledge/电力交易自动化与AI Agent-2026-12.md) |
| 预测与气象 | 9 | 气象、负荷、光伏与风电功率预测、AI 与概率预测、电价预测、算法手册、申报闭环、预测经济价值：[气象与电力交易](knowledge/气象与电力交易-2026-11.md) · [负荷预测](knowledge/负荷预测-从母线到系统-2026-12.md) · [光伏功率预测](knowledge/光伏功率预测-2026-12.md) · [风电功率预测](knowledge/风电功率预测-2026-12.md) · [AI 与概率预测](knowledge/AI与概率预测实务-2026-12.md) · [电价预测方法](knowledge/电价预测方法-2026-11.md) · [预测算法手册](knowledge/预测算法手册-2026-12.md) · [预测误差闭环](knowledge/预测误差申报与EMS闭环-2026-11.md) · [预测经济价值](knowledge/预测的经济价值-2026-12.md) |
| 省级市场 | 33 | 33 个省区市场档案、现货状态与省级规则：[状态总表](knowledge/省级市场状态表-2026-11.md) · [广东](knowledge/广东电力市场-2026-11.md) · [山东](knowledge/山东电力市场-2026-11.md) · [甘肃](knowledge/甘肃电力市场-2026-11.md) |
| 海外市场 | 17 | 16 个海外市场档案与海外储能：[海外储能](knowledge/海外储能业务-2026-11.md) · [英国](knowledge/英国电力市场-2026-11.md) · [日本](knowledge/日本电力市场-2026-11.md) · [韩国](knowledge/韩国电力市场-2026-12.md) · [东南亚](knowledge/东南亚电力市场-越南与菲律宾-2026-12.md) · [中东](knowledge/中东电力市场-沙特与阿联酋-2026-12.md) · [印度](knowledge/印度电力市场-2026-12.md) · [巴西](knowledge/巴西电力市场-2026-12.md) |
| 横向专题 | 19 | 容量机制与辅助服务（含国内辅助服务市场）、合同、复盘、绿电直连、核电、区域与氢能：[国内辅助服务市场](knowledge/国内辅助服务市场-2026-12.md) · [辅助服务对照](knowledge/辅助服务与平衡市场对照-2026-11.md) · [绿电直连](knowledge/绿电直连-2026-12.md) · [核电](knowledge/核电参与电力市场-2026-12.md) · [南方区域](knowledge/南方区域电力市场-2026-12.md) · [氢能](knowledge/氢能与电力系统-2026-12.md) |
| 电价 | 4 | 机制谱系、现行政策、历史与国际比较：[机制与管制](knowledge/中国电价制度谱系-2026-11.md) · [现行政策](knowledge/中国电价现行政策与查证-2026-11.md) · [电价史](knowledge/中国电价史-2026-11.md) · [国际比较](knowledge/国际电价比较-方法与模板-2026-11.md) |
| 新能源 | 9 | 开发并网、两个细则与并网测试、无功电能质量、配网承载力、分布式光伏入市、水电/抽蓄与海上风电：[新能源开发并网](knowledge/新能源项目开发与并网-2026-11.md) · [分布式光伏入市](knowledge/分布式光伏入市-2026-12.md) · [水电与抽蓄](knowledge/水电与抽水蓄能-2026-11.md) · [海上风电](knowledge/海上风电-2026-12.md) |
| 储能 | 15 | 技术安全、EMS、SCADA、保护、AGC/AVC、状态估计、场站群控、数据接口与网络安全、选址、电池回收与梯次利用：[技术安全](knowledge/储能技术路线安全与构网型并网-2026-11.md) · [储能 EMS](knowledge/储能EMS优化调度-算法与工程-2026-11.md) · [BMS 边界](knowledge/BMS与储能EMS的状态边界-2026-11.md) · [电池回收与梯次利用](knowledge/储能电池回收与梯次利用-2026-12.md) · [选址定容](knowledge/电网侧储能选址定容与可靠性韧性价值-2026-11.md) |
| 储能交易 | 12 | 现货报价与 SOC、各省规则对照（33 省全量）、收益堆叠、辅助服务交易、运营日课、容量租赁、配储与 136、负价手册、考核风控、工商业储能、投资与数据源：[报价与 SOC](knowledge/储能现货报价与SOC策略-2026-12.md) · [各省规则对照](knowledge/各省独立储能参与现货规则对照-2026-12.md) · [收益堆叠](knowledge/储能收益堆叠实操-容量电价-现货-辅助服务与租赁-2026-12.md) · [辅助服务交易](knowledge/储能辅助服务交易-调频里程与时段分配-2026-12.md) · [运营日课](knowledge/储能运营日课与复盘SOP-2026-12.md) · [容量租赁合同](knowledge/容量租赁与共建合同实务-2026-12.md) · [配储与 136](knowledge/新能源配储与136机制电价-2026-12.md) · [负价手册](knowledge/负价与高波动情景交易手册-2026-12.md) · [考核风控](knowledge/储能考核风控与合规专项-2026-12.md) · [工商业储能](knowledge/工商业储能实务-2026-12.md) · [储能投资](knowledge/储能投资与运营-2026-11.md) · [收益建模与数据源](knowledge/储能收益建模与数据源-2026-11.md) |
| 零碳园区 | 3 | 园区规划、碳核算与降碳路径、综合能源调度、评价验收与直连算账：[综合能源与零碳园区](knowledge/综合能源与零碳园区-2026-11.md) · [园区碳核算与碳管理](knowledge/园区碳核算与碳管理-2026-12.md) · [综合能源与多能互补](knowledge/综合能源与多能互补-2026-12.md) |
| 氢能与微电网 | 11 | 氢在微网中的四个角色、电解槽适配、风光储氢定容、储氢与氢电转换、热电联供、调度、离网与海上制氢、市场与认证、安全验收、灵活负荷与投决复盘：[氢能微电网总览](knowledge/氢能微电网总览-2026-12.md) · [电解槽与微网适配](knowledge/电解槽与微网适配-2026-12.md) · [风光储氢微网定容](knowledge/风光储氢微网定容-2026-12.md) · [储氢与氢电转换](knowledge/储氢与氢电转换-2026-12.md) · [氢热电联供与微网多能互补](knowledge/氢热电联供与微网多能互补-2026-12.md) · [运行调度与能量管理](knowledge/氢微网运行调度与能量管理-2026-12.md) · [离网海岛与海上风电制氢](knowledge/离网海岛与海上风电制氢-2026-12.md) · [市场政策与商业模式](knowledge/氢微网市场政策与商业模式-2026-12.md) · [安全标准与验收](knowledge/氢微网安全标准与验收-2026-12.md) · [灵活负荷与市场参与](knowledge/电解槽灵活负荷与市场参与-2026-12.md) · [项目案例与投决复盘](knowledge/氢微网项目案例与投决复盘-2026-12.md) |
| 碳市场 | 10 | 履约、配额、CCER、CBAM、绿电交易与绿证、产品碳足迹、供应链碳、项目开发、ESG 披露与平台架构：[碳资产实务](knowledge/碳资产实务-2026-11.md) · [中国碳交易](knowledge/中国碳排放权交易实务-主题笔记.md) · [碳管理](knowledge/碳管理-从零通往碳中和-主题笔记.md) · [绿证衔接](knowledge/绿证-CCER-CBAM衔接-2026-11.md) · [绿电交易与绿证市场](knowledge/绿电交易与绿证市场实务-2026-12.md) · [产品碳足迹与 EPD](knowledge/产品碳足迹与EPD-2026-12.md) · [供应链碳数据](knowledge/供应链碳数据与CBAM治理-2026-12.md) · [碳资产项目开发](knowledge/碳资产项目开发全流程-2026-12.md) · [ESG 披露实操](knowledge/ESG与可持续披露实操-2026-12.md) · [碳数据平台架构](knowledge/碳数据平台产品架构-2026-12.md) |
| 虚拟电厂 | 5 | 聚合调度、商业模式、需求响应与聚合商运营：[VPP 聚合与商业模式](knowledge/虚拟电厂聚合调度与商业模式-2026-11.md) · [需求响应](knowledge/需求响应、车网互动与灵活性资源-2026-11.md) · [聚合商运营手册](knowledge/虚拟电厂聚合商运营手册-2026-12.md) |
| 索引与决策 | 9 | 政策、状态、术语、问答、年度复盘与规则条款：[年度复盘](knowledge/2026电力市场年度复盘与2027观察-2026-12.md) · [规则条款库](knowledge/电力市场规则条款库-2026-12.md) · [黄金问答](knowledge/黄金问答集-2026-11.md) · [索引与口径](knowledge/索引与口径-2026-11.md) |
| 调研底稿 | 11 | 电力市场、VPP、碳市场、量化与碳管理厂商：[2026-12 增量](knowledge/调研-电力市场2026-12增量.md) · [量化厂商实践](knowledge/调研-量化报价与厂商实践-2026-11.md) |

> 另有 34 个实例包覆盖 12 个省级地区，见[实例包矩阵](knowledge/instances.html)。每个知识模块都带来源、时点与关联模块，实例包则提供可运行的配置与差异桥。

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
| 查文号、判政策状态、核对数字口径 | [政策研究与口径查证专家](skills/policy-research-compliance/SKILL.md) · [EN](skills/policy-research-compliance/SKILL_EN.md) | 0 |
| 选海外市场、准备并网认证与出口合规 | [海外市场进入专家](skills/intl-market-entry/SKILL.md) · [EN](skills/intl-market-entry/SKILL_EN.md) | 0 |
| 做零碳园区申报、绿电直连模式与算账 | [零碳园区与绿电直连专家](skills/park-green-direct-development/SKILL.md) · [EN](skills/park-green-direct-development/SKILL_EN.md) | 0 |
| 做风光储氢微网选型、定容、LCOH/IRR 与离网保供 | [氢能与微电网专家](skills/hydrogen-microgrid-expert/SKILL.md) · [EN](skills/hydrogen-microgrid-expert/SKILL_EN.md) | 1 |

> 简单选择：规则与结算看交易，报价与回测看现货，聚合与运营看 VPP，项目投决看储能/新能源，逐时段执行看 EMS，账单与套餐看电价/售电。

## 文档导航

README 不再复制完整目录；最新、可检索的内容以知识中心为准。

| 你要找什么 | 推荐入口 |
|---|---|
| 按角色入门（交易员/营销/研发/VPP/投资/研究） | [阅读指南](guides/README.md) |
| 全部知识与全文检索 | [知识中心](https://weisg1999.github.io/energy-skills/) · [仓库内入口](knowledge/index.html) |
| 2026 年发生了什么、2027 年看什么 | [年度复盘与 2027 观察](knowledge/2026电力市场年度复盘与2027观察-2026-12.md) |
| 某省现货状态与单省规则 | [省级市场状态表](knowledge/省级市场状态表-2026-11.md) |
| 政策文号、条款位置与有效状态 | [规则条款库](knowledge/电力市场规则条款库-2026-12.md) · [政策列表](knowledge/政策列表-2026-11.md) |
| 海外市场与英文摘要 | [INDEX_EN](knowledge/INDEX_EN-2026-11.md) |
| 可运行案例 | [实例包矩阵](knowledge/instances.html)（34 包 / 12 个省级地区） |
| 116 个高频问答与回归测试 | [黄金问答集](knowledge/黄金问答集-2026-11.md) |
| 内容时效与复核节奏 | [更新清单](更新清单.md) · [CHANGELOG](CHANGELOG.md) |

## 质量与边界

| 机制 | 约定 |
|---|---|
| 来源分级 | A 官方原文/统计，B 交易中心/央企/协会，C 媒体/研究，D 本库测算；D 级示例明确标“合成” |
| 状态管理 | 现行、即将施行、草案、征求意见稿、公示值与正式结果分别标注，不把草案写成现行 |
| 回归验证 | 116 个黄金问答 + 9 个技能自测 + 仿真实验室 + 电价预测实验；CI 校验结构、链接、版本与数字 |
| 可信度登记 | `credibility.json` 维护 22 项 C 级工单、57 项未定事项、32 条事件日历，可过滤不可引用数字 |
| 生成物管理 | 首页、阅读页、检索索引与可信度文件全部由脚本生成，`--check` 比对，禁止手改 |

截至 **2026-12-24**：814 号 VPP 指引已印发（单个聚合单元 ≥1 MW/1 h、分层注册、同一资源单签约）；1217 号有效期已于 2026-10-15 届满，替代现货规则本库尚未核到正式稿（2026-10-19 征求意见稿拟 2027-01-01 施行）；1656 号自 2026-03-01 施行并废止 889/1123 号。2027 机制电价各省进度与结果以省级公告为准（河北南网/冀北/重庆已正式公布；上海、湖北、四川、山西、陕西、福建为公示值；广东 0.300 仍为公示值且正式结果未出）。引用前仍应回到官方原文。

## 维护与贡献

| 目录 | 职责 |
|---|---|
| `skills/` | 13 份技能、Python 工具、自测与 34 个实例包 |
| `knowledge/` | 197 个知识模块、数据源、模板与生成物 |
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
  <sub>最后更新于 2026-12-24 · <a href="#energy-skills">回到顶部</a></sub>
</p>
