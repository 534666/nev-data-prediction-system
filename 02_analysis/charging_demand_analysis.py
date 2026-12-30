#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
深圳充电需求时序分析与预测
数据：ST-EVCDP 深圳 247 网格 × 8640 时刻(5分钟粒度, 2022-06-19 ~ 07-18)

分析内容：
1. 时序规律：24 小时充电需求曲线、工作日/周末对比
2. 空间规律：网格利用率排名、CBD vs 非 CBD、快充 vs 慢充
3. 需求预测：XGBoost 预测下一时段各网格占用数，评估 MAE/RMSE/MAPE

输出：output/charging_demand.json  (供可视化与论文使用)
"""
import csv
import json
import os
from collections import defaultdict

BASE = os.path.dirname(os.path.abspath(__file__))
NEV = os.path.dirname(BASE)
ROOT = os.path.dirname(NEV)
RAW = os.path.join(ROOT, "data", "raw_shenzhen")
OUT = os.path.join(BASE, "output")
os.makedirs(OUT, exist_ok=True)


def load_data():
    """加载占用矩阵、时间轴、网格属性。返回 occupancy[ts][grid], times, info"""
    with open(os.path.join(RAW, "time.csv"), encoding="utf-8-sig") as f:
        times = list(csv.DictReader(f))
    with open(os.path.join(RAW, "information.csv"), encoding="utf-8-sig") as f:
        info = {r["grid"]: r for r in csv.DictReader(f)}
    occ = []
    grid_ids = []
    with open(os.path.join(RAW, "occupancy.csv"), encoding="utf-8-sig") as f:
        r = csv.reader(f)
        header = next(r)
        grid_ids = header[1:]
        for row in r:
            occ.append([int(float(v)) for v in row[1:]])
    return occ, times, grid_ids, info


def temporal_patterns(occ, times):
    """24小时平均需求 + 工作日/周末对比"""
    hour_sum = defaultdict(float)
    hour_cnt = defaultdict(int)
    type_sum = defaultdict(float)
    type_cnt = defaultdict(int)
    import datetime
    for i, t in enumerate(times):
        h = int(t["hour"])
        d = datetime.date(int(t["year"]), int(t["month"]), int(t["day"]))
        wd = d.weekday()
        typ = "周末" if wd >= 5 else "工作日"
        total = sum(occ[i])
        hour_sum[h] += total
        hour_cnt[h] += 1
        type_sum[typ] += total
        type_cnt[typ] += 1
    hourly = [round(hour_sum[h] / hour_cnt[h], 1) for h in range(24)]
    bytype = {k: round(type_sum[k] / type_cnt[k], 1) for k in type_sum}
    # 峰值时段
    peak_h = max(range(24), key=lambda h: hourly[h])
    trough_h = min(range(24), key=lambda h: hourly[h])
    return {
        "hourly_demand": hourly,
        "by_daytype": bytype,
        "peak_hour": peak_h,
        "trough_hour": trough_h,
        "peak_value": hourly[peak_h],
        "trough_value": hourly[trough_h],
    }


def spatial_patterns(occ, grid_ids, info):
    """网格利用率排名 + CBD/非CBD、快充/慢充对比"""
    # 每个网格的平均占用
    grid_avg = {}
    for j, gid in enumerate(grid_ids):
        col = [row[j] for row in occ]
        grid_avg[gid] = sum(col) / len(col)
    ranked = sorted(grid_avg.items(), key=lambda x: -x[1])
    top10 = []
    for gid, avg in ranked[:10]:
        gi = info.get(gid, {})
        top10.append({
            "grid": gid,
            "avg_occupied": round(avg, 1),
            "pile_count": int(float(gi.get("count", 0))),
            "cbd": int(float(gi.get("CBD", 0))),
            "lat": float(gi.get("la", 0)),
            "lon": float(gi.get("lon", 0)),
        })
    # CBD vs 非CBD 利用率
    cbd_utils, noncbd_utils = [], []
    for gid, gi in info.items():
        if gid not in grid_avg:
            continue
        pile = int(float(gi.get("count", 0)))
        if pile <= 0:
            continue
        util = grid_avg[gid] / pile
        if int(float(gi.get("CBD", 0))) == 1:
            cbd_utils.append(util)
        else:
            noncbd_utils.append(util)
    # 快充占比 vs 利用率的相关性（分组）
    fast_groups = {"高快充(>50%)": [], "低快充(<=50%)": []}
    for gid, gi in info.items():
        if gid not in grid_avg:
            continue
        pile = int(float(gi.get("count", 0)))
        if pile <= 0:
            continue
        fast_ratio = int(float(gi.get("fast_count", 0))) / pile
        util = grid_avg[gid] / pile
        key = "高快充(>50%)" if fast_ratio > 0.5 else "低快充(<=50%)"
        fast_groups[key].append(util)
    return {
        "top10_grids": top10,
        "cbd_avg_util": round(sum(cbd_utils) / len(cbd_utils), 4) if cbd_utils else 0,
        "noncbd_avg_util": round(sum(noncbd_utils) / len(noncbd_utils), 4) if noncbd_utils else 0,
        "cbd_grids": len(cbd_utils),
        "fast_group_util": {k: round(sum(v) / len(v), 4) if v else 0 for k, v in fast_groups.items()},
    }


def forecast(occ, times):
    """XGBoost 预测下一时刻总需求。用前若干时刻的总需求 + 时间特征"""
    try:
        from xgboost import XGBRegressor
        from sklearn.metrics import mean_absolute_error, mean_squared_error
    except ImportError:
        return {"available": False, "reason": "xgboost/sklearn 未安装"}
    import datetime
    # 目标：每个时刻的全市总占用数
    series = [sum(row) for row in occ]
    # 构造特征：lag1/2/3/6/12, 滑动均值, 小时, 是否周末
    X, y = [], []
    for i in range(12, len(series)):
        h = int(times[i]["hour"])
        d = datetime.date(int(times[i]["year"]), int(times[i]["month"]), int(times[i]["day"]))
        is_we = 1 if d.weekday() >= 5 else 0
        feats = [
            series[i-1], series[i-2], series[i-3], series[i-6], series[i-12],
            sum(series[i-6:i]) / 6,
            h, is_we,
        ]
        X.append(feats)
        y.append(series[i])
    split = int(len(X) * 0.8)
    Xtr, Xte, ytr, yte = X[:split], X[split:], y[:split], y[split:]
    model = XGBRegressor(n_estimators=150, max_depth=4, learning_rate=0.08,
                         subsample=0.85, colsample_bytree=0.85, reg_lambda=5,
                         objective="reg:squarederror", random_state=42)
    model.fit(Xtr, ytr)
    pred = model.predict(Xte)
    mae = mean_absolute_error(yte, pred)
    rmse = mean_squared_error(yte, pred) ** 0.5
    mape = sum(abs((a - b) / a) for a, b in zip(yte, pred) if a != 0) / len(yte) * 100
    # 输出预测曲线（测试集）
    curve = [[round(float(a), 1), round(float(b), 1)] for a, b in zip(yte, pred)]
    return {
        "available": True,
        "model": "XGBoost",
        "train_size": len(Xtr),
        "test_size": len(Xte),
        "MAE": round(float(mae), 2),
        "RMSE": round(float(rmse), 2),
        "MAPE": round(float(mape), 2),
        "curves": curve[:200],
    }


def main():
    print("=" * 60)
    print("深圳充电需求时序分析与预测")
    print("=" * 60)
    occ, times, grid_ids, info = load_data()
    print(f"数据: {len(occ)} 时刻 × {len(grid_ids)} 网格 = {len(occ)*len(grid_ids):,} 数据点")

    print("[1] 时序规律分析...")
    temporal = temporal_patterns(occ, times)
    print(f"    峰值 {temporal['peak_hour']}:00 (需求 {temporal['peak_value']})")
    print(f"    谷值 {temporal['trough_hour']}:00 (需求 {temporal['trough_value']})")
    print(f"    工作日 {temporal['by_daytype'].get('工作日')} vs 周末 {temporal['by_daytype'].get('周末')}")

    print("[2] 空间规律分析...")
    spatial = spatial_patterns(occ, grid_ids, info)
    print(f"    CBD 利用率 {spatial['cbd_avg_util']} vs 非CBD {spatial['noncbd_avg_util']}")
    print(f"    最忙网格: {spatial['top10_grids'][0]['grid']} (均值{spatial['top10_grids'][0]['avg_occupied']})")

    print("[3] XGBoost 需求预测...")
    fc = forecast(occ, times)
    if fc["available"]:
        print(f"    MAE {fc['MAE']}  RMSE {fc['RMSE']}  MAPE {fc['MAPE']}%")
    else:
        print("    跳过:", fc["reason"])

    result = {
        "meta": {
            "source": "ST-EVCDP (UrbanEV) 深圳充电数据集",
            "period": "2022-06-19 ~ 2022-07-18",
            "granularity": "5分钟",
            "n_timestamps": len(occ),
            "n_grids": len(grid_ids),
            "n_datapoints": len(occ) * len(grid_ids),
        },
        "temporal": temporal,
        "spatial": spatial,
        "forecast": fc,
    }
    out_path = os.path.join(OUT, "charging_demand.json")
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(result, f, ensure_ascii=False)
    print("=" * 60)
    print("结果已保存:", out_path)


if __name__ == "__main__":
    main()
