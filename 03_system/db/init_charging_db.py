#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
增量脚本：把深圳充电需求数据追加到现有系统数据库
不重建已有 6 张表，只新增：
- dim_charging_grid   网格属性表(247)
- fact_city_demand    全市小时需求表(720)

运行前先运行 init_db.py 建好基础库。
"""
import csv
import os
import sqlite3

BASE = os.path.dirname(os.path.abspath(__file__))
NEV = os.path.dirname(os.path.dirname(BASE))
CLEANED = os.path.join(NEV, "01_ingest", "cleaned")
DB_PATH = os.path.join(BASE, "nev_system.db")


def main():
    conn = sqlite3.connect(DB_PATH)
    cur = conn.cursor()

    # 1. 网格属性表
    cur.execute("DROP TABLE IF EXISTS dim_charging_grid")
    cur.execute("""CREATE TABLE dim_charging_grid(
        grid_id TEXT PRIMARY KEY, pile_count INT, fast_count INT, slow_count INT,
        area_km2 REAL, lon REAL, lat REAL, cbd INT, dynamic_pricing INT)""")
    n_grid = 0
    with open(os.path.join(CLEANED, "shenzhen_grid_info.csv"), encoding="utf-8") as f:
        for r in csv.DictReader(f):
            cur.execute("INSERT INTO dim_charging_grid VALUES(?,?,?,?,?,?,?,?,?)", (
                r["grid_id"], int(float(r["pile_count"])), int(float(r["fast_count"])),
                int(float(r["slow_count"])), float(r["area_km2"]), float(r["lon"]),
                float(r["lat"]), int(float(r["cbd"])), int(float(r["dynamic_pricing"]))))
            n_grid += 1

    # 2. 全市小时需求表
    cur.execute("DROP TABLE IF EXISTS fact_city_demand")
    cur.execute("""CREATE TABLE fact_city_demand(
        id INTEGER PRIMARY KEY AUTOINCREMENT, hour_ts TEXT, city_demand REAL,
        day_type TEXT, period TEXT)""")
    n_demand = 0
    with open(os.path.join(CLEANED, "shenzhen_city_hourly_demand.csv"), encoding="utf-8") as f:
        for r in csv.DictReader(f):
            cur.execute("INSERT INTO fact_city_demand(hour_ts,city_demand,day_type,period) VALUES(?,?,?,?)", (
                r["hour_ts"], float(r["city_demand"]), r["day_type"], r["period"]))
            n_demand += 1

    conn.commit()
    print("[OK] 充电需求数据已追加到数据库")
    print(f"  dim_charging_grid: {n_grid} 行")
    print(f"  fact_city_demand:  {n_demand} 行")
    # 验证
    cur.execute("SELECT COUNT(*) FROM dim_charging_grid")
    print("  验证 grid:", cur.fetchone()[0])
    cur.execute("SELECT COUNT(*) FROM fact_city_demand")
    print("  验证 demand:", cur.fetchone()[0])
    conn.close()


if __name__ == "__main__":
    main()
