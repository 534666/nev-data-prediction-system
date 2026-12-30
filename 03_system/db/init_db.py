# -*- coding: utf-8 -*-
"""
系统数据库初始化：把各分析模块产出的数据导入持久化数据库

默认使用 SQLite（零配置、答辩现场一定能跑）；
如需 MySQL，设置环境变量 NEV_DB_TYPE=mysql 并配置连接参数。

数据表：
  dim_date          时间维表
  fact_nev_output   新能源汽车产量事实表（全国+广东）
  fact_model_sales  车型销量事实表
  dim_charging_cluster  充电桩聚类簇画像表
  fact_forecast     需求预测结果表
  fact_model_compare 多模型对比实验表

运行：python init_db.py
"""
import csv, json, os, sys

BASE = os.path.dirname(os.path.abspath(__file__))          # .../03_system/db
SYS = os.path.dirname(os.path.dirname(BASE))               # .../nev_system
ROOT = os.path.dirname(SYS)                                # .../工作区根目录
DB_TYPE = os.environ.get("NEV_DB_TYPE", "sqlite").lower()
DB_PATH = os.path.join(BASE, "nev_system.db")

if DB_TYPE == "mysql":
    import pymysql
    from pymysql.converters import escape_string
    CONN = pymysql.connect(
        host=os.environ.get("NEV_DB_HOST", "localhost"),
        user=os.environ.get("NEV_DB_USER", "root"),
        password=os.environ.get("NEV_DB_PWD", "root"),
        database=os.environ.get("NEV_DB_NAME", "nev_system"),
        charset="utf8mb4")
    CUR = CONN.cursor()
    PH = "%s"  # 参数占位符
    def esc(x):
        return escape_string(str(x)) if isinstance(x, str) else x
else:
    import sqlite3
    CONN = sqlite3.connect(DB_PATH)
    CUR = CONN.cursor()
    PH = "?"
    def esc(x):
        return x


def q(sql, params=()):
    CUR.execute(sql, tuple(esc(p) for p in params))


def ddl():
    """建表（先删后建，可重复执行）。"""
    tables = [
        "fact_model_compare", "fact_forecast", "dim_charging_cluster",
        "fact_model_sales", "fact_nev_output", "dim_date"]
    for t in tables:
        CUR.execute(f"DROP TABLE IF EXISTS {t}")

    if DB_TYPE == "mysql":
        CUR.execute("""CREATE TABLE dim_date(
            period VARCHAR(7) PRIMARY KEY, year INT, month INT) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4""")
        CUR.execute("""CREATE TABLE fact_nev_output(
            id INT AUTO_INCREMENT PRIMARY KEY, period VARCHAR(7), region VARCHAR(20),
            nev_output DOUBLE, auto_output DOUBLE) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4""")
        CUR.execute("""CREATE TABLE fact_model_sales(
            id INT AUTO_INCREMENT PRIMARY KEY, month VARCHAR(7), rank_no INT,
            model VARCHAR(100), brand VARCHAR(100), sales INT, rank_change INT) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4""")
        CUR.execute("""CREATE TABLE dim_charging_cluster(
            cluster_id INT PRIMARY KEY, city_group VARCHAR(50), nearest_city VARCHAR(50),
            center_lat DOUBLE, center_lon DOUBLE, point_count INT, pct DOUBLE,
            region VARCHAR(100), insight TEXT) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4""")
        CUR.execute("""CREATE TABLE fact_forecast(
            id INT AUTO_INCREMENT PRIMARY KEY, series VARCHAR(20), period VARCHAR(7),
            predicted DOUBLE, ptype VARCHAR(20)) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4""")
        CUR.execute("""CREATE TABLE fact_model_compare(
            id INT AUTO_INCREMENT PRIMARY KEY, model_name VARCHAR(50), mae DOUBLE,
            rmse DOUBLE, mape DOUBLE, rank_no INT) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4""")
    else:
        CUR.execute("""CREATE TABLE dim_date(period TEXT PRIMARY KEY, year INT, month INT)""")
        CUR.execute("""CREATE TABLE fact_nev_output(id INTEGER PRIMARY KEY AUTOINCREMENT,
            period TEXT, region TEXT, nev_output REAL, auto_output REAL)""")
        CUR.execute("""CREATE TABLE fact_model_sales(id INTEGER PRIMARY KEY AUTOINCREMENT,
            month TEXT, rank_no INT, model TEXT, brand TEXT, sales INT, rank_change INT)""")
        CUR.execute("""CREATE TABLE dim_charging_cluster(cluster_id INT PRIMARY KEY,
            city_group TEXT, nearest_city TEXT, center_lat REAL, center_lon REAL,
            point_count INT, pct REAL, region TEXT, insight TEXT)""")
        CUR.execute("""CREATE TABLE fact_forecast(id INTEGER PRIMARY KEY AUTOINCREMENT,
            series TEXT, period TEXT, predicted REAL, ptype TEXT)""")
        CUR.execute("""CREATE TABLE fact_model_compare(id INTEGER PRIMARY KEY AUTOINCREMENT,
            model_name TEXT, mae REAL, rmse REAL, mape REAL, rank_no INT)""")
    CONN.commit()
    print("[DDL] 数据表已重建")


def load_dim_date():
    periods = set()
    p = os.path.join(ROOT, "data", "china_nev_monthly.csv")
    with open(p, encoding="utf-8-sig") as f:
        for r in csv.DictReader(f):
            if r["报告期"].strip():
                periods.add(r["报告期"].strip())
    for pd_ in periods:
        y, m = pd_.split("-")
        q(f"INSERT INTO dim_date VALUES({PH},{PH},{PH})", (pd_, int(y), int(m)))
    CONN.commit()
    print(f"[dim_date] 导入 {len(periods)} 期")


def load_output():
    n = 0
    p = os.path.join(SYS, "01_ingest", "cleaned", "nev_monthly_national.csv")
    with open(p, encoding="utf-8") as f:
        for r in csv.DictReader(f):
            q(f"INSERT INTO fact_nev_output(period,region,nev_output,auto_output) VALUES({PH},{PH},{PH},{PH})",
              (r["period"], "全国", float(r["nev_output"]), float(r["auto_output"])))
            n += 1
    p2 = os.path.join(SYS, "01_ingest", "cleaned", "nev_monthly_guangdong.csv")
    with open(p2, encoding="utf-8") as f:
        for r in csv.DictReader(f):
            q(f"INSERT INTO fact_nev_output(period,region,nev_output,auto_output) VALUES({PH},{PH},{PH},{PH})",
              (r["period"], "广东", float(r["month_output"]), 0.0))
            n += 1
    CONN.commit()
    print(f"[fact_nev_output] 导入 {n} 行")


def load_sales():
    n = 0
    p = os.path.join(SYS, "01_ingest", "cleaned", "model_sales.csv")
    with open(p, encoding="utf-8") as f:
        for r in csv.DictReader(f):
            q(f"INSERT INTO fact_model_sales(month,rank_no,model,brand,sales,rank_change) VALUES({PH},{PH},{PH},{PH},{PH},{PH})",
              (r["month"], int(r["rank"]), r["model"], r["brand"],
               int(float(r["sales"])), int(float(r["rank_change"]))))
            n += 1
    CONN.commit()
    print(f"[fact_model_sales] 导入 {n} 行")


def load_clusters():
    p = os.path.join(SYS, "02_analysis", "output", "cluster_profile.json")
    d = json.load(open(p, encoding="utf-8"))
    for x in d["profiles"]:
        q(f"""INSERT INTO dim_charging_cluster(cluster_id,city_group,nearest_city,center_lat,
              center_lon,point_count,pct,region,insight) VALUES({PH},{PH},{PH},{PH},{PH},{PH},{PH},{PH},{PH})""",
          (x["cluster"], x["city_group"], x["nearest_city"], x["center_lat"],
           x["center_lon"], x["point_count"], x["pct"], x["region"], x["insight"]))
    CONN.commit()
    print(f"[dim_charging_cluster] 导入 {d['n_clusters']} 个簇")


def load_forecast():
    n = 0
    p = os.path.join(SYS, "04_predict", "output", "forecast_result.csv")
    with open(p, encoding="utf-8") as f:
        for r in csv.DictReader(f):
            q(f"INSERT INTO fact_forecast(series,period,predicted,ptype) VALUES({PH},{PH},{PH},{PH})",
              (r["series"], r["period"], float(r["predicted"]), r["type"]))
            n += 1
    CONN.commit()
    print(f"[fact_forecast] 导入 {n} 条预测")


def load_compare():
    p = os.path.join(SYS, "04_predict", "output", "model_comparison.csv")
    n = 0
    with open(p, encoding="utf-8-sig") as f:
        for i, r in enumerate(csv.DictReader(f), 1):
            q(f"INSERT INTO fact_model_compare(model_name,mae,rmse,mape,rank_no) VALUES({PH},{PH},{PH},{PH},{PH})",
              (r["模型"], float(r["MAE"]), float(r["RMSE"]), float(r["MAPE"]), i))
            n += 1
    CONN.commit()
    print(f"[fact_model_compare] 导入 {n} 个模型")


def main():
    print("=" * 55)
    print(f"系统数据库初始化  [后端: {DB_TYPE.upper()}]")
    print("=" * 55)
    ddl()
    load_dim_date()
    load_output()
    load_sales()
    load_clusters()
    load_forecast()
    load_compare()
    # 统计
    print("-" * 55)
    for t in ["dim_date", "fact_nev_output", "fact_model_sales",
              "dim_charging_cluster", "fact_forecast", "fact_model_compare"]:
        CUR.execute(f"SELECT COUNT(*) FROM {t}")
        print(f"  {t:<24} {CUR.fetchone()[0]:>8} 行")
    print("-" * 55)
    print(f"数据库已就绪: {DB_PATH if DB_TYPE=='sqlite' else 'MySQL:'+os.environ.get('NEV_DB_NAME','nev_system')}")
    CONN.close()


if __name__ == "__main__":
    main()
