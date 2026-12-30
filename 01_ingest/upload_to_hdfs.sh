#!/bin/bash
# ============================================================
# 数据上云脚本：把 cleaned/ 下的干净 CSV 上传到 HDFS 对应目录
# 运行前提：Hadoop 已启动（start-dfs.sh && start-yarn.sh）
# 运行方式：bash upload_to_hdfs.sh
# ============================================================
set -e

HDFS_BASE="/user/hive/warehouse/nev.db/ods"
LOCAL="./cleaned"

echo "=== 1. 创建 HDFS 分层目录 ==="
hdfs dfs -mkdir -p "$HDFS_BASE/evcs_points"
hdfs dfs -mkdir -p "$HDFS_BASE/model_sales"
hdfs dfs -mkdir -p "$HDFS_BASE/nev_monthly_national"
hdfs dfs -mkdir -p "$HDFS_BASE/nev_monthly_guangdong"

echo "=== 2. 上传数据（-f 覆盖已有文件，可重复运行）==="
hdfs dfs -put -f "$LOCAL/evcs_points.csv"          "$HDFS_BASE/evcs_points/"
hdfs dfs -put -f "$LOCAL/model_sales.csv"          "$HDFS_BASE/model_sales/"
hdfs dfs -put -f "$LOCAL/nev_monthly_national.csv" "$HDFS_BASE/nev_monthly_national/"
hdfs dfs -put -f "$LOCAL/nev_monthly_guangdong.csv" "$HDFS_BASE/nev_monthly_guangdong/"

echo "=== 3. 核对上传结果 ==="
hdfs dfs -ls -R "$HDFS_BASE"
echo
echo "=== 4. 各文件行数（本地核对）==="
for f in "$LOCAL"/*.csv; do
  echo "$(wc -l < "$f") 行  $f"
done

echo
echo "数据上云完成！下一步在 Hive 中执行 hive_ddl.sql"
