#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
深圳充电需求时序数据预处理
数据源：ST-EVCDP (UrbanEV), GitHub: XUE-SI-HUI/ST-EVCDP
原始文件：data/raw_shenzhen/{occupancy,information,stations,time}.csv

功能：
1. 宽表转长表：occupancy 宽表(时刻×网格) → 长表(timestamp, grid_id, occupied)
2. 关联网格属性(information)：坐标、快慢桩数、是否CBD、动态定价
3. 生成时间特征：小时、星期、是否工作日、时段划分
4. 输出规整 CSV 到 01_ingest/cleaned/，供 Spark/Hive 与预测模块使用

输出：
- shenzhen_charging_demand.csv  充电需求时序明细(约213万行)
- shenzhen_grid_info.csv        网格属性表(247行)
- shenzhen_stations.csv         充电站点位表(1706行)
"""
import csv
import os
import sys

BASE = os.path.dirname(os.path.abspath(__file__))
NEV = os.path.dirname(BASE)
ROOT = os.path.dirname(NEV)
RAW = os.path.join(ROOT, "data", "raw_shenzhen")
OUT = os.path.join(BASE, "cleaned")
os.makedirs(OUT, exist_ok=True)


def load_time_axis():
    """读取时间轴：8640 个 5 分钟粒度时间点。返回按行号索引的 (year,month,day,hour,minute)"""
    times = []
    path = os.path.join(RAW, "time.csv")
    with open(path, encoding="utf-8-sig") as f:
        for r in csv.DictReader(f):
            times.append({
                "year": int(r["year"]),
                "month": int(r["month"]),
                "day": int(r["day"]),
                "hour": int(r["hour"]),
                "minute": int(r["minute"]),
            })
    return times


def build_datetime(t):
    """把时间字典转成 'YYYY-MM-DD HH:MM' 与派生特征"""
    dt = f'{t["year"]:04d}-{t["month"]:02d}-{t["day"]:02d} {t["hour"]:02d}:{t["minute"]:02d}'
    # Python weekday(): 0=周一 ... 6=周日
    import datetime
    d = datetime.date(t["year"], t["month"], t["day"])
    wd = d.weekday()
    is_weekend = 1 if wd >= 5 else 0
    h = t["hour"]
    if 7 <= h < 10:
        period = "早高峰"
    elif 10 <= h < 17:
        period = "日间"
    elif 17 <= h < 21:
        period = "晚高峰"
    else:
        period = "夜间"
    return dt, wd, is_weekend, period


def load_grid_info():
    """网格属性表。information.csv 列：num,grid,count,fast_count,slow_count,area,lon,la,CBD,dynamic_pricing"""
    info = {}
    path = os.path.join(RAW, "information.csv")
    with open(path, encoding="utf-8-sig") as f:
        for r in csv.DictReader(f):
            gid = r["grid"].strip()
            info[gid] = {
                "grid_id": gid,
                "pile_count": int(float(r["count"])),
                "fast_count": int(float(r["fast_count"])),
                "slow_count": int(float(r["slow_count"])),
                "area_km2": float(r["area"]),
                "lon": float(r["lon"]),
                "lat": float(r["la"]),
                "cbd": int(float(r["CBD"])),
                "dynamic_pricing": int(float(r["dynamic_pricing"])),
            }
    return info


def wide_to_long(info):
    """occupancy 宽表转长表，输出充电需求明细。"""
    times = load_time_axis()
    out_path = os.path.join(OUT, "shenzhen_charging_demand.csv")
    n_out = 0
    with open(os.path.join(RAW, "occupancy.csv"), encoding="utf-8-sig") as f, \
         open(out_path, "w", newline="", encoding="utf-8") as g:
        reader = csv.reader(f)
        header = next(reader)
        grid_ids = header[1:]  # 247 个网格
        w = csv.writer(g)
        w.writerow(["ts_index", "datetime", "hour", "weekday", "is_weekend",
                    "period", "grid_id", "occupied", "pile_count", "utilization",
                    "cbd", "dynamic_pricing"])
        for i, row in enumerate(reader):
            if i >= len(times):
                break
            t = times[i]
            dt, wd, is_we, period = build_datetime(t)
            for j, gid in enumerate(grid_ids):
                raw = row[j + 1]
                try:
                    occ = int(float(raw))
                except (ValueError, TypeError):
                    continue
                gi = info.get(gid, {})
                pile = gi.get("pile_count", 0)
                util = round(occ / pile, 4) if pile > 0 else 0.0
                w.writerow([i, dt, t["hour"], wd, is_we, period, gid, occ,
                            pile, util, gi.get("cbd", 0), gi.get("dynamic_pricing", 0)])
                n_out += 1
    return out_path, n_out


def write_grid_info(info):
    out_path = os.path.join(OUT, "shenzhen_grid_info.csv")
    cols = ["grid_id", "pile_count", "fast_count", "slow_count", "area_km2",
            "lon", "lat", "cbd", "dynamic_pricing"]
    with open(out_path, "w", newline="", encoding="utf-8") as g:
        w = csv.DictWriter(g, fieldnames=cols)
        w.writeheader()
        for gid in sorted(info, key=lambda x: int(x)):
            w.writerow(info[gid])
    return out_path


def write_stations():
    src = os.path.join(RAW, "stations.csv")
    dst = os.path.join(OUT, "shenzhen_stations.csv")
    if not os.path.exists(src):
        return None
    with open(src, encoding="utf-8-sig") as f, open(dst, "w", newline="", encoding="utf-8") as g:
        for line in f:
            g.write(line)
    return dst


def write_zenodo_load():
    """规整 Zenodo 七城市每日充电负荷：宽表转长表。
    列格式：<空>,车型_功率_工作日/周末 ... 289行(0~288天)"""
    src = os.path.join(ROOT, "data", "raw_zenodo",
                       "Fig3-2.Daily charging load from electric vehicles across different vehicle types and power level.csv")
    dst = os.path.join(OUT, "zenodo_city_charging_load.csv")
    if not os.path.exists(src):
        return None, 0
    n = 0
    with open(src, encoding="utf-8-sig") as f, open(dst, "w", newline="", encoding="utf-8") as g:
        reader = csv.reader(f)
        header = next(reader)
        cols = header[1:]
        w = csv.writer(g)
        w.writerow(["day_index", "vehicle_type", "power_level", "day_kind", "load_kwh"])
        for i, row in enumerate(reader):
            for j, col in enumerate(cols):
                val = row[j + 1] if j + 1 < len(row) else ""
                try:
                    v = float(val)
                except (ValueError, TypeError):
                    continue
                parts = col.rsplit("_", 2)
                if len(parts) != 3:
                    continue
                vt, pl, dk = parts
                w.writerow([i, vt, pl, dk, round(v, 2)])
                n += 1
    return dst, n


def main():
    print("=" * 60)
    print("深圳充电需求时序数据预处理")
    print("=" * 60)
    info = load_grid_info()
    print(f"[1] 网格属性: {len(info)} 个")
    p1 = write_grid_info(info)
    print(f"    -> {os.path.basename(p1)}")

    p2, n = wide_to_long(info)
    print(f"[2] 充电需求长表: {n:,} 行")
    print(f"    -> {os.path.basename(p2)}")

    p3 = write_stations()
    if p3:
        with open(p3, encoding="utf-8-sig") as f:
            n3 = sum(1 for _ in csv.reader(f)) - 1
        print(f"[3] 充电站点位: {n3:,} 行 -> {os.path.basename(p3)}")

    p4, n4 = write_zenodo_load()
    if p4:
        print(f"[4] 七城市充电负荷长表: {n4:,} 行")
        print(f"    -> {os.path.basename(p4)}")

    print("=" * 60)
    print("完成。输出目录:", OUT)
    total = n + n4
    print(f"新增规整数据合计: {total:,} 行")


if __name__ == "__main__":
    main()
