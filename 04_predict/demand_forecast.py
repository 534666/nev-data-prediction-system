# -*- coding: utf-8 -*-
"""
第 4 步：XGBoost 新能源汽车产量需求预测

方法：把时间序列转成监督学习——用前几个月的产量预测下个月。
特征：滞后1/2/3月、移动平均、同比、月份（捕捉季节性）。
数据：全国月度产量 54 期（国家统计局）。
产出：output/forecast_result.csv、output/forecast_metrics.json、output/forecast_curve.csv

运行：python demand_forecast.py
"""
import csv, json, os, math
from datetime import datetime

BASE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(BASE))
OUT = os.path.join(BASE, "output")
os.makedirs(OUT, exist_ok=True)

import pandas as pd
import numpy as np
from xgboost import XGBRegressor
from sklearn.metrics import mean_absolute_error, mean_squared_error


def load_series(path, value_col):
    rows = []
    with open(path, encoding="utf-8-sig") as f:
        for r in csv.DictReader(f):
            v = r[value_col].strip()
            if v:
                rows.append((r["报告期"], float(v)))
    # 广东数据的报告期是长文本，需在调用处传规范化的 csv
    rows.sort(key=lambda x: x[0])
    return rows


def build_features(values, dates):
    """把序列构造成监督学习样本：用前 lag 期预测当前期。"""
    X, y, ds = [], [], []
    n = len(values)
    has_yoy = n >= 24  # 样本不足24期时无可靠同比
    for i in range(3, n):
        lag1, lag2, lag3 = values[i-1], values[i-2], values[i-3]
        ma3 = (lag1 + lag2 + lag3) / 3.0
        yoy = values[i-12] if (has_yoy and i >= 12) else ma3
        month = int(dates[i].split("-")[1])
        X.append([lag1, lag2, lag3, ma3, yoy, month])
        y.append(values[i])
        ds.append(dates[i])
    cols = ["lag1", "lag2", "lag3", "ma3", "yoy", "month"]
    return pd.DataFrame(X, columns=cols), np.array(y), ds, has_yoy


def forecast(name, csv_path, value_col, periods=3):
    series = load_series(csv_path, value_col)
    dates = [d for d, _ in series]
    values = [v for _, v in series]

    X, y, ds, has_yoy = build_features(values, dates)
    short = len(values) < 24  # 短序列去掉月份/同比特征，避免误导
    if short:
        X = X.iloc[:, :4]
    split = max(1, int(len(X) * 0.8))  # 前80%训练，后20%测试
    X_train, X_test = X.iloc[:split], X.iloc[split:]
    y_train, y_test = y[:split], y[split:]

    model = XGBRegressor(n_estimators=100, max_depth=2, learning_rate=0.10,
                         subsample=0.8, colsample_bytree=0.8, reg_lambda=5,
                         objective="reg:squarederror", random_state=42)
    model.fit(X_train, y_train)

    # 测试集评估
    pred_test = model.predict(X_test)
    mae = float(mean_absolute_error(y_test, pred_test))
    rmse = float(np.sqrt(mean_squared_error(y_test, pred_test)))
    mape = float(np.mean(np.abs((y_test - pred_test) / y_test)) * 100)

    # 用全部数据重训，预测未来
    model_all = XGBRegressor(n_estimators=100, max_depth=2, learning_rate=0.10,
                             subsample=0.8, colsample_bytree=0.8, reg_lambda=5,
                             objective="reg:squarederror", random_state=42)
    model_all.fit(X, y)

    future_rows = []
    hist = list(values)
    base_lags = (values[-1], values[-2], values[-3])
    ma3_base = sum(base_lags) / 3.0
    yoy_base = values[-12] if (has_yoy and len(values) >= 12) else ma3_base
    ly, lm = dates[-1].split("-")[:2]
    for step in range(1, periods + 1):
        # 预测下一个月
        nm = int(lm) % 12 + 1
        ny = int(ly) + (1 if int(lm) == 12 else 0)
        pdate = f"{ny:04d}-{nm:02d}"
        lm, ly = f"{nm:02d}", str(ny)  # 推进到下个月
        nm_model = 2 if nm == 1 else nm  # 统计局1月并入2月，模型按2月处理
        feat = [base_lags[0], base_lags[1], base_lags[2], ma3_base, yoy_base, nm_model]
        if short:
            feat = feat[:4]
        Xn = pd.DataFrame([feat], columns=X.columns)
        pv = float(model_all.predict(Xn)[0])
        future_rows.append({"series": name, "period": pdate,
                            "predicted": round(max(pv, 0), 2), "type": "forecast"})
    return {
        "name": name, "mae": mae, "rmse": rmse, "mape": mape,
        "train_n": int(split), "test_n": int(len(y_test)),
        "future": future_rows,
        "history": [{"period": d, "value": v} for d, v in zip(dates, values)],
        "fitted_test": [{"period": d, "actual": float(a), "pred": float(p)}
                        for d, a, p in zip(ds[split:], y_test, pred_test)],
    }


def main():
    print("=" * 55)
    print("XGBoost 新能源汽车产量需求预测")
    print("=" * 55)

    results = {}
    results["全国"] = forecast(
        "全国", os.path.join(ROOT, "data", "china_nev_monthly.csv"),
        "新能源汽车产量_万辆", periods=3)

    # 广东：用已经规范化日期的 cleaned 文件
    gd_clean = os.path.join(ROOT, "nev_system", "01_ingest", "cleaned",
                            "nev_monthly_guangdong.csv")
    if os.path.exists(gd_clean):
        # 该文件首列 period，需转成通用格式
        tmp = os.path.join(OUT, "_gd_tmp.csv")
        with open(gd_clean, encoding="utf-8") as f, open(tmp, "w", encoding="utf-8", newline="") as g:
            rd = csv.DictReader(f)
            w = csv.writer(g)
            w.writerow(["报告期", "当月产量_万辆"])
            for r in rd:
                w.writerow([r["period"], r["month_output"]])
        results["广东"] = forecast("广东", tmp, "当月产量_万辆", periods=3)
        os.remove(tmp)

    # 保存指标
    metrics = {}
    all_rows = []
    curve_rows = []
    for name, r in results.items():
        metrics[name] = {"MAE": round(r["mae"], 3), "RMSE": round(r["rmse"], 3),
                         "MAPE": round(r["mape"], 2), "训练样本": r["train_n"],
                         "测试样本": r["test_n"]}
        all_rows.extend(r["future"])
        for h in r["history"]:
            curve_rows.append([name, h["period"], h["value"], "actual"])
        for f in r["future"]:
            curve_rows.append([name, f["period"], f["predicted"], "forecast"])

        print(f"\n【{name}】 XGBoost 预测结果")
        print(f"  测试集 MAE  = {r['mae']:.3f} 万辆")
        print(f"  测试集 RMSE = {r['rmse']:.3f} 万辆")
        print(f"  测试集 MAPE = {r['mape']:.2f}%")
        print("  未来3期预测：")
        for f in r["future"]:
            print(f"    {f['period']}  预测 {f['predicted']} 万辆")

    with open(os.path.join(OUT, "forecast_metrics.json"), "w", encoding="utf-8") as f:
        json.dump(metrics, f, ensure_ascii=False, indent=2)
    with open(os.path.join(OUT, "forecast_result.csv"), "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=["series", "period", "predicted", "type"])
        w.writeheader()
        w.writerows(all_rows)
    with open(os.path.join(OUT, "forecast_curve.csv"), "w", newline="", encoding="utf-8") as g:
        w = csv.writer(g)
        w.writerow(["series", "period", "value", "type"])
        w.writerows(curve_rows)

    print("\n" + "=" * 55)
    print("结果已保存到 output/")
    print("=" * 55)


if __name__ == "__main__":
    main()
