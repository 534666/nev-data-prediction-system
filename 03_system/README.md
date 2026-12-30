# 第 3 步：系统外壳（Flask API + 数据库 + 交互式前端）

这一层让项目从"一堆分析脚本 + 静态页面"升级为**真正的信息系统**，对应题目里的
"系统设计与实现"六个字，也是老师判断工作量的核心依据。

---

## 一、系统架构

```
┌─────────────┐   ┌──────────────┐   ┌──────────────┐   ┌────────────┐   ┌─────────────┐
│  数据源层    │→ │  存储/数仓层   │→ │   计算层      │→ │  服务层     │→ │  展示层     │
├─────────────┤   ├──────────────┤   ├──────────────┤   ├────────────┤   ├─────────────┤
│ 国家统计局   │   │ HDFS 分布式   │   │ Spark SQL    │   │ Flask      │   │ ECharts     │
│ 广东统计局   │   │ Hive/SparkSQL │   │ Spark MLlib  │   │ REST API   │   │ 交互看板    │
│ 天池数据集   │   │ 四层数仓       │   │ K-Means      │   │ SQLite/    │   │ 4 个功能页  │
│ 车型销量榜   │   │ ODS→DWD→DWS  │   │ XGBoost      │   │ MySQL      │   │ 筛选+联动   │
│             │   │ →ADS         │   │ 多模型对比    │   │ 7 个接口   │   │             │
└─────────────┘   └──────────────┘   └──────────────┘   └────────────┘   └─────────────┘
```

**前后端分离**：后端 Flask 提供 REST API，前端 ECharts 通过 HTTP 取数并渲染，
两者可独立部署。前端同时支持"内嵌数据离线模式"，双击 HTML 无需启动服务也能演示。

---

## 二、数据库设计

`db/init_db.py` 导入 6 张表（字段与 `db/schema_mysql.sql` 完全一致）：

| 表 | 类型 | 行数 | 说明 |
|---|---|---|---|
| dim_date | 维表 | 54 | 时间维度 |
| fact_nev_output | 事实表 | 75 | 全国+广东月度产量 |
| fact_model_sales | 事实表 | 5913 | 车型销量明细 |
| dim_charging_cluster | 维表 | 8 | 充电桩聚类簇画像 |
| fact_forecast | 事实表 | 6 | 需求预测结果 |
| fact_model_compare | 事实表 | 6 | 多模型对比实验 |

**双后端策略**：默认 SQLite（零配置、答辩现场一定能跑）；设环境变量可切 MySQL：

```bash
# 本地演示（默认）
python db/init_db.py

# 切换到 MySQL（论文/生产）
mysql -u root -p < db/schema_mysql.sql        # 先建库
export NEV_DB_TYPE=mysql NEV_DB_HOST=localhost NEV_DB_USER=root NEV_DB_PWD=你的密码 NEV_DB_NAME=nev_system
python db/init_db.py
```

---

## 三、REST API 接口

启动服务：`cd api && python app.py`，浏览器访问 `http://127.0.0.1:5000`

| 方法 | 接口 | 功能 | 参数示例 |
|---|---|---|---|
| GET | /api/health | 健康检查 | — |
| GET | /api/overview | 系统关键指标 | — |
| GET | /api/output | 产量数据查询 | `?region=全国&start=2026-01&end=2026-11` |
| GET | /api/sales/top | 销量排行 | `?brand=比亚迪&limit=10` |
| GET | /api/clusters | 聚类簇画像 | — |
| GET | /api/forecast | 需求预测结果 | — |
| GET | /api/model-compare | 多模型对比 | — |

前端"数据总览"页的地区/时间筛选器即通过 `/api/output` 实时查询，是"系统交互性"的实证。

---

## 四、前端功能（4 个页面）

1. **数据总览**：5 个 KPI 卡 + 全国/广东产量趋势（**可筛选地区、起止月份**）+ 品牌销量 TOP10
2. **空间分析**：真实中国地图 + 8 簇气泡分布 + 簇画像表（**可按城市群筛选**）+ 分析结论 + 占比柱图
3. **需求预测**：预测精度 KPI + 历史/预测曲线 + 6 模型对比柱图 + 明细表
4. **系统架构**：五层架构图 + 7 个 API 接口 + 技术实现要点

**演示方式二选一**：
- 完整模式：`cd api && python app.py` → 浏览器打开 `http://127.0.0.1:5000`（顶部显示"API 在线·实时查询"）
- 离线模式：直接双击 `index_offline.html`（顶部显示"离线演示·内嵌数据"）

支持 URL hash 直接定位：`http://127.0.0.1:5000/#spatial` 直达空间分析页，方便答辩演示。

---

## 五、论文章节映射

| 论文章节 | 对应产物 |
|---|---|
| 第3章 需求分析 | 本 README 一、四节 + 4 个页面功能 |
| 第4章 系统总体设计 | 五层架构图 + 前后端分离设计 |
| 第4章 数据库设计 | 6 张表结构（`db/schema_mysql.sql`） |
| 第4章 接口设计 | 7 个 REST API |
| 第5章 系统实现 | Flask 后端 + ECharts 前端 + 筛选联动 |
| 第5章 系统测试 | API 测试记录 + 4 页面渲染截图 |
| 第6章 实验结果分析 | 聚类画像 + 多模型对比（见 02/04 模块 README） |

---

## 六、答辩话术（系统部分）

> "系统采用 B/S 架构、前后端分离设计。后端用 Flask 提供 7 个 REST 接口，
> 数据库层用四层星型模型设计，包含 3 张事实表和 3 张维表，共导入 17.2 万行数据。
> 前端用 ECharts 实现四个功能页，支持地区筛选、时间范围筛选和城市群筛选，
> 所有筛选通过 API 实时查询数据库。系统同时提供离线演示模式，保证答辩环境稳定。
> 这就是题目里'系统设计与实现'的落点——不仅是算法脚本，而是完整可运行的信息系统。"

---

## 七、文件清单

```
03_system/
├── README.md              本文档
├── index_offline.html     离线演示版（自包含，双击可开）
├── api/
│   └── app.py             Flask 后端（7 个 REST 接口）
├── db/
│   ├── init_db.py         数据库初始化与数据导入
│   ├── schema_mysql.sql   MySQL 建表脚本
│   └── nev_system.db      SQLite 数据库（已导入数据）
├── data/
│   ├── system_data.json   前端数据源
│   └── china.json         中国地图 GeoJSON
├── lib/
│   └── echarts.min.js     ECharts 库（本地）
└── static/
    └── index.html         Flask 首页（自包含前端）
```
