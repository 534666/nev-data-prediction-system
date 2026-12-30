# 新能源汽车多源数据处理与需求预测系统设计与实现

面向新能源汽车行业的全链路数据分析与预测系统：整合充电桩点位、车型销量、月度产量与充电需求时序等多源数据，基于 Hadoop / Spark 构建分层数仓，完成空间聚类、需求预测与交互式可视化。

## 技术栈

| 层次 | 技术 |
|---|---|
| 数据采集与接入 | 公开数据爬取 / Flume + Kafka（接入方案） |
| 分布式存储与数仓 | Hadoop 3.3.6（HDFS）、Spark SQL 实现 ODS / DWD / DWS / ADS 四层数仓 |
| 分布式计算与建模 | Spark 3.5.10（Spark SQL / Spark MLlib）、K-Means、XGBoost、ARIMA 等 6 种模型对比 |
| 数据库与后端 | MySQL / SQLite（双后端）、Flask REST API（9 个接口） |
| 可视化 | ECharts（5 个页面、15+ 图表，支持离线打开） |
| 运行环境 | WSL2 Ubuntu |

> 说明：本环境未单独安装 Hive 服务，四层数仓采用与 Hive DDL 完全兼容的 Spark SQL 建表（`01_ingest/hive_ddl.sql`），数据落在 HDFS `/user/hive/warehouse/nev.db/` 下。

## 数据概况

| 数据 | 规模 |
|---|---|
| 数据源 | 6 类（国家统计局、广东省统计局、车型销量、深圳 ST-EVCDP、Zenodo 七城市负荷等公开数据） |
| 总数据量 | 约 231 万行（124MB） |
| 充电桩点位 | 166,769 条 |
| 车型销量 | 5,913 条 |
| 深圳充电需求时序 | 2,134,080 条 |

原始数据与安装包因体积较大未纳入本仓库，运行前请按 `01_ingest/README.md` 中说明准备数据；各阶段 `output/` 下保留了小体积实验结果供直接查阅。

## 核心结果

- **空间聚类**：Spark MLlib K-Means 对 16.6 万充电桩点位聚类，肘部法确定 K=8，轮廓系数 **0.658**；产出 8 个城市群画像。
- **时序需求预测**：XGBoost 对深圳网格充电需求建模，MAPE **0.56%**。
- **产量组合预测**：线性趋势 + XGBoost 残差修正组合模型，MAPE **5.81%**；对比 MA / 线性回归 / ARIMA / GBDT / XGBoost 等 6 种模型。
- **系统实现**：Flask 提供 9 个 REST 接口，MySQL/SQLite 8 张业务表，ECharts 实现 5 个页面、15+ 图表看板。

## 目录结构

```text
.
├── 01_ingest/        # 数据预处理、HDFS 上传、四层数仓建表 DDL
├── 02_analysis/      # K-Means 聚类、充电需求时序分析、簇画像
├── 03_system/        # Flask API、MySQL/SQLite 建表、交互式前端
├── 04_predict/       # 多模型对比、XGBoost 需求预测
├── 05_visual/        # ECharts 可视化看板（双击 index.html 可离线演示）
├── docs/             # 环境搭建手册、工作量清单
└── .gitignore
```

## 快速开始

1. **环境搭建**：参考 `Hadoop-Spark搭建手册.md` 配置 WSL2 + Hadoop 3.3.6 + Spark 3.5.10，启动 `start-dfs.sh` / `start-yarn.sh` 并用 `jps` 确认四个进程。
2. **数据入库**：在 `01_ingest/` 执行 `python3 preprocess.py`、`bash upload_to_hdfs.sh`，再用 `spark-sql -f hive_ddl.sql` 建表装载。
3. **空间聚类**：在 `02_analysis/` 执行 `spark-submit --master 'local[*]' kmeans_clustering.py`。
4. **需求预测**：在 `04_predict/` 执行 `python3 model_comparison.py` 与 `python3 demand_forecast.py`。
5. **系统演示**：
   - 离线看板：直接双击 `05_visual/index.html`；
   - API 模式：在 `03_system/` 执行 `python3 db/init_db.py` 后启动 `python3 api/app.py`，访问 `http://127.0.0.1:5000`。

数据库账号密码通过环境变量配置（见 `03_system/README.md`），仓库中不含真实凭据。

## 各阶段详细说明

- `01_ingest/README.md` — 数据预处理与数仓建表
- `02_analysis/README.md` — Spark MLlib 聚类与簇画像
- `03_system/README.md` — 系统架构、数据库与 REST 接口
- `04_predict/README.md` — 模型设计、调参与评估结果
- `05_visual/README.md` — 看板模块与业务解读
