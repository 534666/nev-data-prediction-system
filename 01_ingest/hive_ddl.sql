-- ============================================================
-- 新能源汽车多源数据处理与需求预测系统  数据仓库分层 DDL
-- 分层：ODS(原始层) -> DWD(明细层) -> DWS(汇总层) -> ADS(应用层)
-- 运行：spark-sql -f hive_ddl.sql
--       所有表均为 EXTERNAL TABLE 且显式指定 HDFS LOCATION，
--       数据统一落在 /user/hive/warehouse/nev.db/ 下。
--       未安装 Hive 时用 Spark SQL 即可，语法完全兼容。
-- ============================================================

CREATE DATABASE IF NOT EXISTS nev;
USE nev;

-- ############################################################
-- ODS 层：原始数据，字段全部 STRING，忠实映射清洗后的 CSV
-- ############################################################

DROP TABLE IF EXISTS ods_evcs_points;
CREATE EXTERNAL TABLE ods_evcs_points (
  id    STRING COMMENT '点位ID',
  lat   STRING COMMENT '纬度',
  lon   STRING COMMENT '经度'
)
ROW FORMAT DELIMITED FIELDS TERMINATED BY ','
STORED AS TEXTFILE
LOCATION '/user/hive/warehouse/nev.db/ods/evcs_points'
TBLPROPERTIES ('skip.header.line.count'='1');

DROP TABLE IF EXISTS ods_model_sales;
CREATE EXTERNAL TABLE ods_model_sales (
  month       STRING COMMENT '月份 yyyy-MM',
  rank        STRING COMMENT '当月排名',
  model       STRING COMMENT '车型',
  brand       STRING COMMENT '品牌',
  sales       STRING COMMENT '销量(辆)',
  rank_change STRING COMMENT '排名变化'
)
ROW FORMAT DELIMITED FIELDS TERMINATED BY ','
STORED AS TEXTFILE
LOCATION '/user/hive/warehouse/nev.db/ods/model_sales'
TBLPROPERTIES ('skip.header.line.count'='1');

DROP TABLE IF EXISTS ods_nev_monthly_national;
CREATE EXTERNAL TABLE ods_nev_monthly_national (
  period      STRING COMMENT '报告期 yyyy-MM',
  nev_output  STRING COMMENT '新能源汽车产量(万辆)',
  auto_output STRING COMMENT '汽车总产量(万辆)',
  source_file STRING COMMENT '来源文件'
)
ROW FORMAT DELIMITED FIELDS TERMINATED BY ','
STORED AS TEXTFILE
LOCATION '/user/hive/warehouse/nev.db/ods/nev_monthly_national'
TBLPROPERTIES ('skip.header.line.count'='1');

DROP TABLE IF EXISTS ods_nev_monthly_guangdong;
CREATE EXTERNAL TABLE ods_nev_monthly_guangdong (
  period       STRING COMMENT '报告期 yyyy-MM',
  year         STRING COMMENT '年份',
  end_month    STRING COMMENT '累计截止月',
  month_output STRING COMMENT '当月产量(万辆)',
  cum_output   STRING COMMENT '累计产量(万辆)',
  month_yoy    STRING COMMENT '当月同比(%)',
  cum_yoy      STRING COMMENT '累计同比(%)'
)
ROW FORMAT DELIMITED FIELDS TERMINATED BY ','
STORED AS TEXTFILE
LOCATION '/user/hive/warehouse/nev.db/ods/nev_monthly_guangdong'
TBLPROPERTIES ('skip.header.line.count'='1');


-- ############################################################
-- DWD 层：清洗后的明细数据，字段强类型，列式存储 Parquet
-- ############################################################

DROP TABLE IF EXISTS dwd_evcs_points;
CREATE EXTERNAL TABLE dwd_evcs_points (
  id  INT,
  lat DOUBLE,
  lon DOUBLE
)
STORED AS PARQUET
LOCATION '/user/hive/warehouse/nev.db/dwd/evcs_points';
INSERT OVERWRITE TABLE dwd_evcs_points
SELECT CAST(id AS INT), CAST(lat AS DOUBLE), CAST(lon AS DOUBLE)
FROM ods_evcs_points
WHERE CAST(id AS INT) IS NOT NULL
  AND lat IS NOT NULL AND lon IS NOT NULL
  AND CAST(lat AS DOUBLE) BETWEEN 15 AND 55
  AND CAST(lon AS DOUBLE) BETWEEN 70 AND 140;

DROP TABLE IF EXISTS dwd_model_sales;
CREATE EXTERNAL TABLE dwd_model_sales (
  month       STRING,
  rank        INT,
  model       STRING,
  brand       STRING,
  sales       INT,
  rank_change INT
)
STORED AS PARQUET
LOCATION '/user/hive/warehouse/nev.db/dwd/model_sales';
INSERT OVERWRITE TABLE dwd_model_sales
SELECT month, CAST(rank AS INT), model, brand,
       CAST(sales AS INT), CAST(rank_change AS INT)
FROM ods_model_sales
WHERE month IS NOT NULL AND month RLIKE '^[0-9]{4}-[0-9]{2}$'
  AND CAST(sales AS INT) IS NOT NULL;

DROP TABLE IF EXISTS dwd_nev_monthly_national;
CREATE EXTERNAL TABLE dwd_nev_monthly_national (
  period      STRING,
  nev_output  DOUBLE,
  auto_output DOUBLE,
  source_file STRING
)
STORED AS PARQUET
LOCATION '/user/hive/warehouse/nev.db/dwd/nev_monthly_national';
INSERT OVERWRITE TABLE dwd_nev_monthly_national
SELECT period, CAST(nev_output AS DOUBLE), CAST(auto_output AS DOUBLE), source_file
FROM ods_nev_monthly_national
WHERE period RLIKE '^[0-9]{4}-[0-9]{2}$';

DROP TABLE IF EXISTS dwd_nev_monthly_guangdong;
CREATE EXTERNAL TABLE dwd_nev_monthly_guangdong (
  period       STRING,
  year         INT,
  end_month    INT,
  month_output DOUBLE,
  cum_output   DOUBLE,
  month_yoy    DOUBLE,
  cum_yoy      DOUBLE
)
STORED AS PARQUET
LOCATION '/user/hive/warehouse/nev.db/dwd/nev_monthly_guangdong';
INSERT OVERWRITE TABLE dwd_nev_monthly_guangdong
SELECT period, CAST(year AS INT), CAST(end_month AS INT),
       CAST(month_output AS DOUBLE), CAST(cum_output AS DOUBLE),
       CAST(month_yoy AS DOUBLE), CAST(cum_yoy AS DOUBLE)
FROM ods_nev_monthly_guangdong
WHERE period RLIKE '^[0-9]{4}-[0-9]{2}$';


-- ############################################################
-- DWS 层：轻度汇总，面向分析主题
-- ############################################################

-- 品牌月度销量汇总（看板：品牌竞争格局）
DROP TABLE IF EXISTS dws_brand_monthly;
CREATE EXTERNAL TABLE dws_brand_monthly (
  month       STRING,
  brand       STRING,
  total_sales BIGINT,
  model_cnt   INT
)
STORED AS PARQUET
LOCATION '/user/hive/warehouse/nev.db/dws/brand_monthly';
INSERT OVERWRITE TABLE dws_brand_monthly
SELECT month, brand, SUM(sales) AS total_sales, COUNT(DISTINCT model) AS model_cnt
FROM dwd_model_sales
GROUP BY month, brand;

-- 全国月度产量 + 渗透率（产量占汽车总产量比重）
DROP TABLE IF EXISTS dws_national_monthly;
CREATE EXTERNAL TABLE dws_national_monthly (
  period      STRING,
  nev_output  DOUBLE,
  auto_output DOUBLE,
  penetration DOUBLE
)
STORED AS PARQUET
LOCATION '/user/hive/warehouse/nev.db/dws/national_monthly';
INSERT OVERWRITE TABLE dws_national_monthly
SELECT period, nev_output, auto_output,
       ROUND(nev_output / auto_output, 4) AS penetration
FROM dwd_nev_monthly_national
WHERE auto_output > 0;

-- 充电桩网格密度（按 0.5 度网格聚合，供空间分布分析）
DROP TABLE IF EXISTS dws_evcs_grid;
CREATE EXTERNAL TABLE dws_evcs_grid (
  lat_grid DOUBLE,
  lon_grid DOUBLE,
  cnt      INT
)
STORED AS PARQUET
LOCATION '/user/hive/warehouse/nev.db/dws/evcs_grid';
INSERT OVERWRITE TABLE dws_evcs_grid
SELECT ROUND(lat * 2) / 2 AS lat_grid,
       ROUND(lon * 2) / 2 AS lon_grid,
       COUNT(1) AS cnt
FROM dwd_evcs_points
GROUP BY ROUND(lat * 2) / 2, ROUND(lon * 2) / 2;


-- ############################################################
-- ADS 层：应用层结果表（后续 Spark 聚类/预测任务写入）
-- ############################################################

DROP TABLE IF EXISTS ads_evcs_cluster;
CREATE EXTERNAL TABLE ads_evcs_cluster (
  id      INT,
  lat     DOUBLE,
  lon     DOUBLE,
  cluster INT
)
STORED AS PARQUET
LOCATION '/user/hive/warehouse/nev.db/ads/evcs_cluster';

DROP TABLE IF EXISTS ads_forecast_result;
CREATE EXTERNAL TABLE ads_forecast_result (
  series      STRING COMMENT '序列名：national/guangdong/brand_xxx',
  period      STRING COMMENT '预测期',
  actual      DOUBLE COMMENT '真实值(有则填)',
  predicted   DOUBLE COMMENT '预测值',
  model_name  STRING COMMENT '模型名'
)
STORED AS PARQUET
LOCATION '/user/hive/warehouse/nev.db/ads/forecast_result';

-- ============================================================
-- 验证
-- ============================================================
SELECT 'ods_evcs_points' AS tbl, COUNT(*) AS cnt FROM ods_evcs_points
UNION ALL SELECT 'dwd_evcs_points', COUNT(*) FROM dwd_evcs_points
UNION ALL SELECT 'dwd_model_sales', COUNT(*) FROM dwd_model_sales
UNION ALL SELECT 'dws_brand_monthly', COUNT(*) FROM dws_brand_monthly
UNION ALL SELECT 'dws_evcs_grid', COUNT(*) FROM dws_evcs_grid;
