<p align="center"><img src="docs/mark.svg" alt="" width="52"></p>

# 跨境电商需求预测与多仓库存优化

[打开交互看板](https://wboxian.github.io/CrossBorder-Inventory-Planner/)　·　[核对到货前风险](https://wboxian.github.io/CrossBorder-Inventory-Planner/#review)　·　[下载 Power BI](https://wboxian.github.io/CrossBorder-Inventory-Planner/CrossBorder-Inventory.zip)　·　[复算口径](PROTOCOL.md)

英国零售商在欧洲多个市场销售同款商品。如果一地缺货、另一地尚有余货，**不增加采购也能多满足多少需求？** 在四个模拟海外仓、457 个 SKU 的 26 周历史回放中，使用原采购单并允许异地代发，少缺 **10,146 件**，缺货量相对下降 **14.0%**。

> 真实数据是英国零售商的开票销售。用顾客所在国家划分市场，以销量代理需求。爱尔兰、法国、德国、荷兰各设一个模拟仓。库存、在途、交期、仓位和线路均为情景假设，所有改善均来自离线回放。

[![选择仓库或切换采购方式，核对每周满足率与代发流向](assets/overview.png)](https://wboxian.github.io/CrossBorder-Inventory-Planner/)

## 如何取舍

对 2011.06.06 至 2011.12.04 的同一批 **150,772 件**需求回放。入选商品覆盖四国当期销量的 43.7%。主方案与独立仓的起始库存相同，采购提前期为 3 周，现货加在途不超过 41,696 件。开放代发时，全网每周最多代发 1,042 件。

| 策略 | 累计采购 / 件 | 平均现货 / 件 | 缺货 / 件 | 件数满足率 | 订单行足额率 |
| --- | ---: | ---: | ---: | ---: | ---: |
| 8 周移动平均，独立仓 | 98,343 | 29,253 | 72,566 | 51.9% | 42.1% |
| 原采购单，开放代发 | 98,343 | 22,812 | 62,420 | **58.6%** | 58.9% |
| 分层预测，滚动补货与代发 | 119,944 | 26,431 | 49,836 | **66.9%** | 68.3% |

- **只开通代发**　按周、仓和 SKU 原样重放独立仓的采购单。净减少 10,146 件缺货的同时，荷兰市场多缺了 1,508 件。全网改善可能伴随局部恶化。可在地图选择荷兰，核对分仓表现。
- **允许调整采购**　同一库存上限下，累计采购件数增加 22.0%，平均现货减少 9.6%。与相同参数的就近代发相比，最小费用最大流方案多满足 356 件。表中的整体改善包含了补货和代发的共同作用。
- **评估运费**　固定采购时共有 24,832 件跨仓代发。在单件贡献一致、忽略期末库存价值差和持有成本变化的假设下，平均每件代发的增量运费达到单件贡献的 40.9% 时，新增履约贡献被抵消。[切换 27 组参数或试算运费](https://wboxian.github.io/CrossBorder-Inventory-Planner/#simulate)。

## 从交易到补货清单

```mermaid
flowchart LR
  A[UCI 英国电商销售] --> B[DuckDB 清洗与跨表去重]
  B --> C[按周补齐零销量]
  C --> D[前 52 周选品与 ABC / XYZ 分层]
  D --> E[26 周验证 · 比较 10 种预测方法]
  E --> F[冻结预测与安全库存规则]
  F --> G[26 周留出回放]
  G --> H[周初收货并下采购单]
  H --> I[读取当周销量 · 本仓先发]
  I --> J[同款跨仓代发 · 最小费用最大流]
  J --> K[盘点现货与在途]
  K -->|进入下一周| H
  K --> L[汇总履约与补货建议]
  L --> M[网页看板与 CSV]
  L --> N[Power BI]
```

**预测如何选**　先以各市场近 8 周销量估算未来四周总需求，再按近 39 周的商品份额分配。与 8 周移动平均逐品预测相比，23 个滚动窗口的全网单品 WAPE 从 83.0% 降至 77.5%，相对降低 6.6%。窗口有重叠，按绝对误差总和除以实际总量计算。

**哪里不够准**　训练期商品与市场的周记录中有 87.0% 为零销量。逐仓逐品 WAPE 达 109.7%，不宜据此自动执行采购。13 周移动平均在留出期的全网单品 WAPE 为 77.2%，略低于选定方法。沿用[验证期冻结的策略](study-lock.json)，在[预测页](https://wboxian.github.io/CrossBorder-Inventory-Planner/#forecast)可查看全部候选及分层。

**如何落到单品**　以 2011.12.05 的模拟决策为例，荷兰仓 SKU `22629` 目标库存 726 件，扣除现货 143 件和在途 156 件，申请 427 件。全网仅余 2,563 件库存额度，各仓合计申请 23,178 件，按比例分配和最大余数取整后建议采购 47 件。常规新单要三周后到货，按周均需求估算，此前可能缺 50 件，需先核实代发或催交。

[![补货建议、在途明细与到货前缺口](assets/purchase.png)](https://wboxian.github.io/CrossBorder-Inventory-Planner/#orders)

在[补货清单](https://wboxian.github.io/CrossBorder-Inventory-Planner/#orders)按仓、分层和 SKU 筛选，点击商品查看计算依据。另有 55 个组合未分到新增采购量，但在常规到货前有小额缺口，值得核对最小发货单位。[库存助手](https://wboxian.github.io/CrossBorder-Inventory-Planner/#ask)支持本地规则查询。可输入“荷兰仓 22629 为什么补货”，无外部模型、凭据或实际下单操作。

## 本地运行

直接打开 [docs/index.html](docs/index.html) 即可离线使用。Power BI 请完整解压 [ZIP 文件](docs/CrossBorder-Inventory.zip)，用近期 Power BI Desktop 打开 `CrossBorder-Inventory.pbip` 后选择「主页 → 刷新」。报表由 [Power Query 和 DAX](planner/metrics.py) 读取内嵌汇总数据，三个页面分别核对四仓履约、需求预测与采购建议。[Microsoft 项目格式说明](https://learn.microsoft.com/en-us/power-bi/developer/projects/projects-overview)

使用 Python 3.12 在虚拟环境中复算。首次运行自动下载并校验 UCI 原始文件。Windows、Linux 或 macOS 均可先激活环境再运行命令。

```sh
python -m pip install -r requirements-dev.txt
python -m planner
python -m pytest -q
python -m playwright install chromium
python tools/check_site.py
```

- `python -m planner.study` 仅运行验证阶段，核对已冻结的选品与策略。`python -m planner` 先重复核对，再计算留出期、生成报表和网页数据。固定采购组是观察到主方案采购量增加后追加的对照，不参与选型。
- `python -m planner.bi` 从已发布的汇总表单独重建 Power BI 包。`python tools/map.py` 从固定版本的 Natural Earth 边界重建底图。使用已安装的 Chrome 可运行 `python tools/check_site.py --channel chrome`。
- 可直接查看 [SQL](sql)、[需求预测](planner/forecast.py)、[补货](planner/inventory.py)、[代发求解](planner/network.py)、[对照结果](data/mart/results.json)、[分周分仓](data/mart/weekly.csv)、[预测误差](data/mart/forecast.csv)、[情景表](data/mart/scenarios.csv)及[补货清单](data/mart/orders.csv)。

## 数据和参考

- Chen, D. (2012). [Online Retail II](https://doi.org/10.24432/C5CG6D). UCI Machine Learning Repository. [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/)。清洗约 107 万行，筛选市场和商品，聚合并仿真。公开文件不含原始发票、顾客标识或个人地址。
- 地图使用 [Natural Earth](https://www.naturalearthdata.com/about/terms-of-use/) 公有领域边界，裁切简化为欧洲局部图。仓位标记仅供示意。
- 直接使用 [Google OR-Tools](https://github.com/google/or-tools) 求解代发网络。方法参考 [StatsForecast](https://github.com/Nixtla/statsforecast) 的间歇需求模型、[frePPLe](https://github.com/frePPLe/frepple) 的多地库存与配送建模，以及 [Stockpyl](https://github.com/LarrySnyder/stockpyl) 的分期库存仿真。预测与回放代码在本项目中实现。
