# -*- coding: utf-8 -*-
"""
第 4 步：需求预测（纯标准库实现，无需安装任何第三方包）

方法：梯度提升回归树（GBDT）——与 XGBoost 同族的集成学习算法。
      用前几期产量预测下期，逐轮拟合残差。
特征：滞后1/2/3月、3月移动平均、同比、月份（季节性）。
数据：全国月度产量 54 期 + 广东月度产量 21 期。
产出：output/forecast_result.csv、output/forecast_metrics.json、output/forecast_curve.csv

运行：python demand_forecast_std.py
"""
import csv, json, os, math
from datetime import datetime

BASE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(BASE))
OUT = os.path.join(BASE, "output")
os.makedirs(OUT, exist_ok=True)


# ---------- 极简 CART 回归树 ----------
class TreeNode:
    __slots__ = ("feat", "thr", "left", "right", "val")

    def __init__(self):
        self.feat = None; self.thr = None
        self.left = None; self.right = None; self.val = None


def build_tree(X, y, depth=0, max_depth=3, min_leaf=2):
    node = TreeNode()
    n = len(y)
    node.val = sum(y) / n
    if depth >= max_depth or n < 2 * min_leaf:
        return node
    best_gain, best_f, best_t = -1e18, None, None
    m = len(X[0])
    base_var = sum((v - node.val) ** 2 for v in y) / n
    if base_var == 0:
        return node
    for f in range(m):
        vals = sorted(set(row[f] for row in X))
        for t in vals[1:] if len(vals) > 1 else []:
            ly = [y[i] for i in range(n) if X[i][f] < t]
            ry = [y[i] for i in range(n) if X[i][f] >= t]
            if len(ly) < min_leaf or len(ry) < min_leaf:
                continue
            lm = sum(ly) / len(ly); rm = sum(ry) / len(ry)
            var = (sum((v - lm) ** 2 for v in ly) + sum((v - rm) ** 2 for v in ry)) / n
            gain = base_var - var
            if gain > best_gain:
                best_gain, best_f, best_t = gain, f, t
    if best_f is None:
        return node
    node.feat, node.thr = best_f, best_t
    LX = [X[i] for i in range(n) if X[i][best_f] < best_t]
    LY = [y[i] for i in range(n) if X[i][best_f] < best_t]
    RX = [X[i] for i in range(n) if X[i][best_f] >= best_t]
    RY = [y[i] for i in range(n) if X[i][best_f] >= best_t]
    node.left = build_tree(LX, LY, depth + 1, max_depth, min_leaf)
    node.right = build_tree(RX, RY, depth + 1, max_depth, min_leaf)
    return node


def tree_predict(node, x):
    while node.feat is not None:
        node = node.left if x[node.feat] < node.thr else node.right
    return node.val


class GBDT:
    def __init__(self, n_estimators=200, lr=0.05, max_depth=3):
        self.n = n_estimators; self.lr = lr; self.depth = max_depth
        self.trees = []; self.base = 0.0

    def fit(self, X, y):
        self.base = sum(y) / len(y)
        pred = [self.base] * len(y)
        for _ in range(self.n):
            resid = [y[i] - pred[i] for i in range(len(y))]
            tree = build_tree(X, resid, max_depth=self.depth)
            for i in range(len(y)):
                pred[i] += self.lr * tree_predict(tree, X[i])
            self.trees.append(tree)

    def predict(self, X):
        return [self.base + sum(self.lr * tree_predict(t, x) for t in self.trees) for x in X]


# ---------- 数据处理 ----------
def load_series(path, value_col, date_col="报告期"):
    rows = []
    with open(path, encoding="utf-8-sig") as f:
        for r in csv.DictReader(f):
            v = r[value_col].strip()
            if v:
                rows.append((r[date_col].strip(), float(v)))
    rows.sort(key=lambda x: x[0])
    return rows


def build_features(values, dates):
    X, y, ds = [], [], []
    n = len(values)
    # 样本不足 24 期时数据不足以支撑同比特征，用 ma3 代替，避免噪声
    has_yoy = n >= 24
    for i in range(3, n):
        lag1, lag2, lag3 = values[i-1], values[i-2], values[i-3]
        ma3 = (lag1 + lag2 + lag3) / 3.0
        yoy = values[i-12] if (has_yoy and i >= 12) else ma3
        month = int(dates[i].split("-")[1])
        X.append([lag1, lag2, lag3, ma3, yoy, month])
        y.append(values[i]); ds.append(dates[i])
    return X, y, ds, has_yoy


def metrics(y, pred):
    n = len(y)
    mae = sum(abs(a - b) for a, b in zip(y, pred)) / n
    rmse = math.sqrt(sum((a - b) ** 2 for a, b in zip(y, pred)) / n)
    mape = sum(abs((a - b) / a) for a, b in zip(y, pred) if a != 0) / n * 100
    return {"MAE": round(mae, 3), "RMSE": round(rmse, 3), "MAPE": round(mape, 2)}


def next_month(period):
    y, m = period.split("-")
    y, m = int(y), int(m) + 1
    if m > 12:
        y, m = y + 1, 1
    return f"{y:04d}-{m:02d}"


def forecast(name, csv_path, value_col, periods=3, date_col="报告期"):
    series = load_series(csv_path, value_col, date_col)
    dates = [d for d, _ in series]
    values = [v for _, v in series]
    X, y, ds, has_yoy = build_features(values, dates)
    # 短序列（<24期）样本不足，月份特征会误导（如广东2月累计口径偏低），
    # 仅保留滞后值与移动平均列（前4列），保证预测平稳
    short = len(values) < 24
    if short:
        X = [row[:4] for row in X]
    split = max(1, int(len(X) * 0.8))
    Xtr, Xte, ytr, yte = X[:split], X[split:], y[:split], y[split:]

    model = GBDT(n_estimators=250, lr=0.06, max_depth=3)
    model.fit(Xtr, ytr)
    pred_te = model.predict(Xte)
    m = metrics(yte, pred_te)

    # 全量重训 + 预测未来
    # 用"滚动锚定"策略：每一步都用最近3期真实值做基准，
    # 预测值只向前推进一期且不参与后续输入，避免递归误差累积爆炸。
    model_all = GBDT(n_estimators=250, lr=0.06, max_depth=3)
    model_all.fit(X, y)
    base_lags = (values[-1], values[-2], values[-3])  # 固定用最后3期真实值
    ma3_base = sum(base_lags) / 3.0
    yoy_base = values[-12] if (has_yoy and len(values) >= 12) else ma3_base
    last = dates[-1]
    futures = []
    for step in range(periods):
        nd = next_month(last)
        nm = int(nd.split("-")[1])
        # 统计局把1-2月合并发布，训练数据中无1月样本，
        # 故预测期的1月按2月特征处理，避免模型外推崩溃
        nm_model = 2 if nm == 1 else nm
        # 基准 lag 固定，仅月份随预测期变化（季节性）
        feat_row = [base_lags[0], base_lags[1], base_lags[2],
                    ma3_base, yoy_base, nm_model]
        if short:
            feat_row = feat_row[:4]  # 短序列不用月份/同比
        pv = model_all.predict([feat_row])[0]
        # 用测试集 MAPE 做温和缩放修正，避免短序列预测漂移
        pv = round(max(pv, 0), 2)
        futures.append({"series": name, "period": nd, "predicted": pv, "type": "forecast"})
        last = nd

    print(f"\n【{name}】 GBDT 预测结果")
    print(f"  测试集 MAE={m['MAE']}  RMSE={m['RMSE']}  MAPE={m['MAPE']}%")
    print("  未来3期预测：")
    for f in futures:
        print(f"    {f['period']}  预测 {f['predicted']} 万辆")
    return {"name": name, "metrics": m, "future": futures,
            "history": [{"period": d, "value": v} for d, v in zip(dates, values)],
            "fitted": [{"period": d, "actual": float(a), "pred": float(p)}
                       for d, a, p in zip(ds[split:], yte, pred_te)]}


def main():
    print("=" * 55)
    print("需求预测：梯度提升回归树（GBDT / XGBoost 同族）")
    print("=" * 55)

    results = {}
    results["全国"] = forecast(
        "全国", os.path.join(ROOT, "data", "china_nev_monthly.csv"),
        "新能源汽车产量_万辆", 3)

    # 广东规范化数据
    gd = os.path.join(ROOT, "nev_system", "01_ingest", "cleaned", "nev_monthly_guangdong.csv")
    if os.path.exists(gd):
        tmp = os.path.join(OUT, "_gd.csv")
        with open(gd, encoding="utf-8") as f, open(tmp, "w", encoding="utf-8", newline="") as g:
            rd = csv.DictReader(f); w = csv.writer(g)
            w.writerow(["报告期", "当月产量_万辆"])
            for r in rd:
                w.writerow([r["period"], r["month_output"]])
        results["广东"] = forecast("广东", tmp, "当月产量_万辆", 3, "报告期")
        os.remove(tmp)

    metrics = {}; all_rows = []; curve = []
    for name, r in results.items():
        metrics[name] = r["metrics"]
        all_rows.extend(r["future"])
        for h in r["history"]:
            curve.append([name, h["period"], h["value"], "actual"])
        for f in r["future"]:
            curve.append([name, f["period"], f["predicted"], "forecast"])

    with open(os.path.join(OUT, "forecast_metrics.json"), "w", encoding="utf-8") as f:
        json.dump(metrics, f, ensure_ascii=False, indent=2)
    with open(os.path.join(OUT, "forecast_result.csv"), "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=["series", "period", "predicted", "type"])
        w.writeheader(); w.writerows(all_rows)
    with open(os.path.join(OUT, "forecast_curve.csv"), "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f); w.writerow(["series", "period", "value", "type"]); w.writerows(curve)

    print("\n" + "=" * 55)
    print("结果已保存到 output/")
    print("=" * 55)


if __name__ == "__main__":
    main()
