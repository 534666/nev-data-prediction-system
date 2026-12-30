# -*- coding: utf-8 -*-
"""
多模型对比实验：在同一数据集、同一训练/测试划分下公平对比 5 种预测模型

模型：
  1. MA(3)       —— 三期移动平均（基准模型）
  2. LinearReg   —— 多元线性回归
  3. ARIMA       —— 差分自回归移动平均（经典时间序列）
  4. GBDT        —— 梯度提升决策树（sklearn）
  5. XGBoost     —— 极端梯度提升（本系统主模型）

公平性保证：
  - 全部使用同一份全国月度产量数据（54 期）
  - 全部采用前 80% 训练、后 20% 测试的相同划分
  - 统一用 MAE / RMSE / MAPE 三个指标评估
  - 测试集真值完全相同

产出：output/model_comparison.csv（对比表）
      output/model_comparison.json（供可视化与大屏读取）
      output/model_pred_curves.csv（各模型测试集预测曲线，供画图）

运行：python model_comparison.py
"""
import csv, json, os
import numpy as np
import pandas as pd
from sklearn.linear_model import LinearRegression
from sklearn.ensemble import GradientBoostingRegressor
from xgboost import XGBRegressor
from sklearn.metrics import mean_absolute_error, mean_squared_error

BASE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(BASE))
OUT = os.path.join(BASE, "output")
os.makedirs(OUT, exist_ok=True)


def load_national():
    """读取全国月度产量清洗数据。"""
    path = os.path.join(BASE, "..", "01_ingest", "cleaned", "nev_monthly_national.csv")
    rows = []
    with open(path, encoding="utf-8") as f:
        for r in csv.DictReader(f):
            v = r["nev_output"].strip()
            if v:
                rows.append((r["period"], float(v)))
    rows.sort(key=lambda x: x[0])
    return [d for d, _ in rows], [v for _, v in rows]


def build_supervised(values, dates):
    """构造滞后特征监督样本：lag1/2/3、ma3、month 预测当期。"""
    X, y, ds = [], [], []
    for i in range(3, len(values)):
        lag1, lag2, lag3 = values[i-1], values[i-2], values[i-3]
        ma3 = (lag1 + lag2 + lag3) / 3.0
        month = int(dates[i].split("-")[1])
        X.append([lag1, lag2, lag3, ma3, month])
        y.append(values[i])
        ds.append(dates[i])
    return np.array(X), np.array(y), ds


def metrics(y_true, y_pred):
    y_true, y_pred = np.array(y_true), np.array(y_pred)
    return {
        "MAE": round(float(mean_absolute_error(y_true, y_pred)), 3),
        "RMSE": round(float(np.sqrt(mean_squared_error(y_true, y_pred))), 3),
        "MAPE": round(float(np.mean(np.abs((y_true - y_pred) / y_true)) * 100), 2),
    }


def main():
    print("=" * 64)
    print("多模型对比实验 —— 全国新能源汽车月度产量预测")
    print("=" * 64)

    dates, values = load_national()
    X, y, ds = build_supervised(values, dates)
    split = int(len(X) * 0.8)
    Xtr, Xte, ytr, yte = X[:split], X[split:], y[:split], y[split:]
    dte = ds[split:]
    print(f"数据: {len(values)} 期  |  监督样本 {len(X)}  |  训练 {split} / 测试 {len(yte)}")
    print(f"测试集区间: {dte[0]} ~ {dte[-1]}\n")

    preds = {}

    # 1) MA(3) 基准：用最近3期均值预测当期（测试集输入用真实滞后值）
    ma_pred = []
    for i in range(split, len(X)):
        # X[i] 的前三个特征即 lag1/2/3
        ma_pred.append(np.mean(X[i][:3]))
    preds["MA(3)移动平均"] = np.array(ma_pred)

    # 2) 多元线性回归
    lr = LinearRegression().fit(Xtr, ytr)
    preds["多元线性回归"] = lr.predict(Xte)

    # 3) ARIMA —— 在原始序列上滚动一步预测测试集
    try:
        from statsmodels.tsa.arima.model import ARIMA
        train_raw = np.array(values[:3 + split])  # 与监督样本对齐的训练段真值
        arima_pred = []
        history = list(train_raw)
        for i in range(len(yte)):
            model = ARIMA(history, order=(2, 1, 1)).fit()
            nxt = model.forecast(steps=1)[0]
            arima_pred.append(float(nxt))
            history.append(float(yte[i]))  # 滚动喂入真实值，一步预测
        preds["ARIMA(2,1,1)"] = np.array(arima_pred)
    except Exception as e:
        print(f"  [ARIMA 不可用] {type(e).__name__}: {e}")

    # 4) GBDT
    gbdt = GradientBoostingRegressor(n_estimators=200, max_depth=2,
                                     learning_rate=0.05, subsample=0.8,
                                     random_state=42)
    gbdt.fit(Xtr, ytr)
    preds["GBDT梯度提升树"] = gbdt.predict(Xte)

    # 5) XGBoost（与主脚本一致的参数）
    xgb = XGBRegressor(n_estimators=100, max_depth=2, learning_rate=0.10,
                       subsample=0.8, colsample_bytree=0.8, reg_lambda=5,
                       objective="reg:squarederror", random_state=42)
    xgb.fit(Xtr, ytr)
    preds["XGBoost"] = xgb.predict(Xte)

    # 6) 改进模型：线性趋势 + XGBoost 残差修正
    #    思路——纯树模型无法外推持续增长趋势；用线性模型捕捉趋势基线，
    #    再用 XGBoost 拟合线性模型的残差（非线性部分），两者相加得到最终预测。
    lr_base = LinearRegression().fit(Xtr, ytr)
    resid = ytr - lr_base.predict(Xtr)
    xgb_res = XGBRegressor(n_estimators=150, max_depth=2, learning_rate=0.05,
                           subsample=0.8, colsample_bytree=0.8, reg_lambda=5,
                           objective="reg:squarederror", random_state=42)
    xgb_res.fit(Xtr, resid)
    preds["线性+XGBoost组合(改进)"] = lr_base.predict(Xte) + xgb_res.predict(Xte)

    # 统一评估
    result_rows = []
    curve_rows = []
    for name, p in preds.items():
        m = metrics(yte, p)
        result_rows.append({"模型": name, **m})
        for d, a, pr in zip(dte, yte, p):
            curve_rows.append([name, d, round(float(a), 3), round(float(pr), 3)])
        print(f"  {name:<18} MAE={m['MAE']:>7.3f}  RMSE={m['RMSE']:>7.3f}  MAPE={m['MAPE']:>6.2f}%")

    # 按 MAPE 排序（越低越好）
    result_rows.sort(key=lambda r: r["MAPE"])

    # 保存对比表 CSV
    cmp_csv = os.path.join(OUT, "model_comparison.csv")
    with open(cmp_csv, "w", newline="", encoding="utf-8-sig") as f:
        w = csv.DictWriter(f, fieldnames=["模型", "MAE", "RMSE", "MAPE"])
        w.writeheader()
        w.writerows(result_rows)

    # 保存预测曲线 CSV
    curve_csv = os.path.join(OUT, "model_pred_curves.csv")
    with open(curve_csv, "w", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f)
        w.writerow(["模型", "period", "actual", "pred"])
        w.writerows(curve_rows)

    # 保存 JSON（供大屏读取）
    payload = {
        "test_period": f"{dte[0]}~{dte[-1]}",
        "train_n": split, "test_n": len(yte),
        "models": result_rows,
        "curves": {name: [{"period": d, "actual": round(float(a), 3),
                           "pred": round(float(pr), 3)}
                          for d, a, pr in zip(dte, yte, p)]
                   for name, p in preds.items()},
    }
    with open(os.path.join(OUT, "model_comparison.json"), "w", encoding="utf-8") as f:
        json.dump(payload, f, ensure_ascii=False, indent=2)

    print("\n" + "-" * 64)
    print("排名（MAPE 由低到高）：")
    for i, r in enumerate(result_rows, 1):
        print(f"  {i}. {r['模型']:<18} MAPE {r['MAPE']}%")
    print("-" * 64)
    print(f"对比表已保存: {cmp_csv}")
    print(f"预测曲线已保存: {curve_csv}")


if __name__ == "__main__":
    main()
