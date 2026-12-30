# -*- coding: utf-8 -*-
"""
第 2 步：Spark MLlib K-Means 充电桩空间聚类

目标：把 16.6 万个充电桩按经纬度聚成若干区域，找出全国充电基础设施的密集区。
产出：
  1) HDFS  : /user/hive/warehouse/nev.db/ads/evcs_cluster  (id, lat, lon, cluster)
  2) 本地CSV: output/cluster_summary.csv   每个簇的中心、点数、经纬度范围（论文表格 + 可视化）
  3) 本地CSV: output/cluster_sample.csv    采样点位（ECharts 散点图）
  4) 本地CSV: output/elbow_curve.csv       肘部法 WCSS 曲线（确定 K 的依据）

运行：
  spark-submit --master 'local[*]' kmeans_clustering.py
"""
from pyspark.sql import SparkSession
from pyspark.ml.feature import VectorAssembler, StandardScaler
from pyspark.ml.clustering import KMeans
from pyspark.ml.evaluation import ClusteringEvaluator
import os

HDFS_DWD = "/user/hive/warehouse/nev.db/dwd/evcs_points"
HDFS_ADS = "/user/hive/warehouse/nev.db/ads/evcs_cluster"
OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "output")
os.makedirs(OUT, exist_ok=True)

spark = SparkSession.builder.appName("NEV-EVCS-KMeans").getOrCreate()
spark.sparkContext.setLogLevel("WARN")

print("=" * 55)
print("Spark MLlib K-Means 充电桩空间聚类")
print("=" * 55)

# ---------- 1. 读取数据 ----------
df = spark.read.parquet(HDFS_DWD)
total = df.count()
print(f"[1/5] 读取充电桩点位：{total} 条")

# ---------- 2. 特征工程：经纬度 -> 特征向量（标准化） ----------
assembler = VectorAssembler(inputCols=["lat", "lon"], outputCol="raw_features")
va = assembler.transform(df)
scaler = StandardScaler(inputCol="raw_features", outputCol="features",
                        withStd=True, withMean=False)
scaler_model = scaler.fit(va)
feat = scaler_model.transform(va).cache()
print("[2/5] 特征构造完成（经纬度标准化）")

# ---------- 3. 肘部法确定 K（用 10% 采样加速） ----------
sample = feat.sample(False, 0.1, seed=42).cache()
elbow = []
for k in range(3, 11):
    km = KMeans(featuresCol="features", k=k, seed=42, maxIter=20)
    model = km.fit(sample)
    cost = model.summary.trainingCost
    elbow.append((k, cost))
    print(f"      肘部 k={k}  WCSS={cost:.2f}")

with open(os.path.join(OUT, "elbow_curve.csv"), "w", newline="", encoding="utf-8") as f:
    import csv
    w = csv.writer(f)
    w.writerow(["k", "wcss"])
    for k, c in elbow:
        w.writerow([k, round(c, 3)])
print("[3/5] 肘部法完成，曲线已保存 output/elbow_curve.csv")

# ---------- 4. 训练最终模型（K=8，对应全国八大区域） ----------
BEST_K = 8
print(f"[4/5] 训练最终模型 K={BEST_K} ...")
kmeans = KMeans(featuresCol="features", k=BEST_K, seed=42, maxIter=30)
model = kmeans.fit(feat)
centers = model.clusterCenters()

# 轮廓系数评估（采样 5000 点，避免 O(n^2) 过慢）
eval_sample = model.transform(feat.sample(False, 0.03, seed=42))
evaluator = ClusteringEvaluator(featuresCol="features", predictionCol="prediction",
                                metricName="silhouette")
silhouette = evaluator.evaluate(eval_sample)
print(f"      轮廓系数 Silhouette = {silhouette:.4f}")

# ---------- 5. 保存结果 ----------
result = model.transform(feat)
result.select("id", "lat", "lon",
              result.prediction.alias("cluster")) \
      .write.mode("overwrite").parquet(HDFS_ADS)
print(f"[5/5] 聚类结果已写入 HDFS: {HDFS_ADS}")

# 每簇统计：中心、点数、经纬度范围
# 注意：model.clusterCenters() 返回的是标准化空间坐标，不能直接当经纬度用。
#       中心点用簇内真实经纬度的均值计算，保证落在正确地理位置。
import csv
agg = result.groupBy("prediction").agg(
    {"lat": "avg", "lon": "avg", "id": "count"}).collect()
agg_map = {r["prediction"]: r for r in agg}
center_rows = []
for i in sorted(agg_map.keys()):
    r = agg_map[i]
    lat_c, lon_c = r["avg(lat)"], r["avg(lon)"]
    subset = result.filter(result.prediction == i)
    rng = subset.agg({"lat": "min", "lon": "min"}).collect()[0]
    rng2 = subset.agg({"lat": "max", "lon": "max"}).collect()[0]
    cnt = r["count(id)"]
    center_rows.append([
        i, round(lat_c, 4), round(lon_c, 4), cnt,
        round(rng["min(lat)"], 3), round(rng2["max(lat)"], 3),
        round(rng["min(lon)"], 3), round(rng2["max(lon)"], 3),
        round(100.0 * cnt / total, 2),
    ])
center_rows.sort(key=lambda x: -x[3])
with open(os.path.join(OUT, "cluster_summary.csv"), "w", newline="", encoding="utf-8") as f:
    w = csv.writer(f)
    w.writerow(["cluster", "center_lat", "center_lon", "point_count",
                "lat_min", "lat_max", "lon_min", "lon_max", "pct"])
    w.writerows(center_rows)

# 采样点位供散点图（全量抽 3000 点）
pts = result.select("lat", "lon", result.prediction.alias("cluster")) \
            .sample(False, 3000.0 / total, seed=42).collect()
with open(os.path.join(OUT, "cluster_sample.csv"), "w", newline="", encoding="utf-8") as f:
    w = csv.writer(f)
    w.writerow(["lat", "lon", "cluster"])
    for r in pts:
        w.writerow([round(r["lat"], 4), round(r["lon"], 4), r["cluster"]])

print("=" * 55)
print("聚类完成！各簇规模（按点数降序）：")
print(f"{'簇':<4}{'中心纬度':<12}{'中心经度':<12}{'点数':<10}{'占比%':<8}")
for row in center_rows:
    print(f"{row[0]:<4}{row[1]:<12}{row[2]:<12}{row[3]:<10}{row[8]:<8}")
print(f"\n轮廓系数：{silhouette:.4f}")
print(f"输出目录：{OUT}")
print("=" * 55)

spark.stop()
