# 第 2 步：Spark MLlib 充电桩空间聚类

把 16.6 万个充电桩按经纬度聚成 8 个区域，找出全国充电基础设施的密集区。
这是论文"空间聚类分析"一章的核心，也是系统里最能体现机器学习工作量的模块。

## 产出

| 文件 | 用途 |
|---|---|
| HDFS `ads/evcs_cluster` | 聚类结果表（每条点位打上簇标签） |
| `output/elbow_curve.csv` | 肘部法 WCSS 曲线 → 论文里证明 K=8 的取值依据 |
| `output/cluster_summary.csv` | 每簇中心点、点数、占比 → 论文表格 + 可视化气泡 |
| `output/cluster_sample.csv` | 3000 个采样点位 → ECharts 散点分布图 |

## 运行（WSL2，沿用上次已启动的 Hadoop）

```bash
cd /mnt/c/Users/32589/WorkBuddy/2026-12-15-15-00-02/nev_system/02_analysis
spark-submit --master 'local[*]' kmeans_clustering.py
```

> 单节点伪分布式用 `local[*]` 即可跑满 CPU 核数。16.6 万点聚类约 2-5 分钟。

## 输出示例

跑完会打印：

```
[1/5] 读取充电桩点位：166769 条
[2/5] 特征构造完成（经纬度标准化）
      肘部 k=3  WCSS=...
      ...
[5/5] 聚类结果已写入 HDFS: /user/hive/warehouse/nev.db/ads/evcs_cluster
聚类完成！各簇规模（按点数降序）：
簇  中心纬度  中心经度  点数     占比%
...
轮廓系数：0.xxxx
```

## 关键概念（答辩会问）

- **肘部法（Elbow Method）**：K 从 3 试到 10，WCSS 随 K 增大而下降，下降变缓的"拐点"就是合适的 K。这里结合业务含义（全国八大地理区域）取 K=8。
- **标准化（StandardScaler）**：经纬度量纲不同（纬度 16-52、经度 75-134），标准化后聚类不被经度主导。
- **轮廓系数（Silhouette）**：衡量聚类好坏，取值 -1~1，越接近 1 说明簇内紧密、簇间分离越好。

## 常见问题

- **`ModuleNotFoundError: pyspark`**：用 `spark-submit` 运行（它自带 PySpark），不要用 `python3 kmeans_clustering.py`。
- **内存不足**：在 `spark-submit` 后加 `--driver-memory 2g`。
- **读不到 dwd_evcs_points**：确认第 1 步的建表已成功，且 Hadoop 正在运行（`jps` 有 NameNode）。
