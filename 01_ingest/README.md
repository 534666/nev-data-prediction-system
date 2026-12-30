# 第 1 步：数据上云与数仓建表

这是系统实现的第一块，目标是打通"本地数据 → HDFS → 四层数仓(ODS/DWD/DWS/ADS)"这条底座链路。
后面所有分析、预测、可视化都建立在这条链路上，论文里对应"数据存储设计"一章。

> **重要：不用装 Hive。** 本环境只装了 Hadoop + Spark，没有安装 Hive。
> 建表统一用 **Spark SQL**（`spark-sql`）执行，语法与 Hive DDL 完全兼容，
> 数据同样落在 HDFS 的 `/user/hive/warehouse/nev.db/` 下，论文表述不受影响。
> 论文技术栈里写"Hive 数仓"指的是**分层数仓思想**（ODS/DWD/DWS/ADS），
> 用 Spark SQL 实现该分层是业界常见做法，答辩时这样解释即可。

## 文件说明

| 文件 | 作用 |
|---|---|
| `preprocess.py` | 预处理：去 BOM、中文字段英文化、广东日期规范化、过滤脏数据 |
| `cleaned/` | 预处理输出的 4 个干净 CSV（上云用） |
| `upload_to_hdfs.sh` | 一键上传干净数据到 HDFS 对应目录 |
| `hive_ddl.sql` | Hive 四层建表 + 数据装载（ODS→DWD→DWS→ADS） |

## 运行顺序（在 WSL2 Ubuntu 中执行）

### 0. 前置：启动 Hadoop（每次重开 WSL 都要做一次）

**这一步不能跳过！** 报错 `Connection refused ... localhost:9000` 就是因为 Hadoop 没启动。

```bash
source ~/.bashrc
start-dfs.sh
start-yarn.sh
jps          # 确认看到 NameNode / DataNode / ResourceManager / NodeManager 四个进程
```

只有 `jps` 看到这四个进程，才能往下走。若 `jps` 里没有，先回头排查 Hadoop 配置。

### 1. 进入项目目录

Windows 上的项目在 WSL 里通常挂在 `/mnt/c/Users/32589/WorkBuddy/2026-12-15-15-00-02`：

```bash
cd /mnt/c/Users/32589/WorkBuddy/2026-12-15-15-00-02/nev_system/01_ingest
```

### 2. 本地预处理

```bash
python3 preprocess.py
```

预期输出类似：

```
完成：充电桩 166769 / 销量 5913 / 全国产量 54 / 广东产量 21
合计 172757 行
```

> 如果提示 `No module named pandas` 之类的不用管，本脚本只用标准库，不需要额外安装包。

### 3. 上传到 HDFS

```bash
bash upload_to_hdfs.sh
```

### 4. 执行建表（用 Spark SQL，不用 hive）

```bash
spark-sql -f hive_ddl.sql
```

跑完会打印出各表行数统计。若最后输出正常，说明四层表都建好并装载完成。

### 5. 验收

看到最后一张表统计结果，且数量对得上，就成功了：

| 表 | 预期行数 |
|---|---|
| ods_evcs_points | 166769 |
| dwd_evcs_points | 166769（坐标过滤后可能有极少差异） |
| dwd_model_sales | 5913 |
| dws_brand_monthly | 品牌×月份组合数 |

## 常见问题

- **`Connection refused ... localhost:9000`**：Hadoop 没启动。回到第 0 步 `start-dfs.sh` + `start-yarn.sh`，用 `jps` 确认四个进程都在。
- **`hive: command not found`**：正常，本环境没装 Hive。用 `spark-sql -f hive_ddl.sql` 代替。
- **上传后表查不到数据**：目录路径必须和 DDL 里的 LOCATION 完全一致。脚本里已对齐，别手动改。
- **查询中文乱码**：DDL 里字段已改英文名，不会有这个问题；中文注释只在 `DESCRIBE` 时显示。
- **重复运行**：upload 脚本用了 `-f` 覆盖，DDL 用了 `DROP TABLE IF EXISTS`，可安全重复执行。

## 完成标志

```bash
spark-sql -e "USE nev; SELECT COUNT(*) FROM dwd_evcs_points;"
```
返回 16 万级数字，就说明第 1 步跑通，可以进入第 2 步（Spark 分布式清洗 + 分析）。
