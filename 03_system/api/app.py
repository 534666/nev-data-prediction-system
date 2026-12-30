# -*- coding: utf-8 -*-
"""
新能源汽车多源数据处理与需求预测系统 —— Flask REST API 服务

提供标准化 HTTP 接口，供前端可视化大屏调用，实现数据查询、筛选、联动。
数据源：SQLite / MySQL 持久化数据库（由 db/init_db.py 导入）

接口清单：
  GET /api/health              健康检查
  GET /api/overview            系统概览指标
  GET /api/output?region=&start=&end=   产量数据（支持区域/时间筛选）
  GET /api/sales/top?brand=&limit=      车型销量排行（支持品牌筛选）
  GET /api/clusters            充电桩聚类画像
  GET /api/forecast            需求预测结果
  GET /api/model-compare       多模型对比实验
  GET /                        系统前端页面

运行：python app.py   然后浏览器访问 http://127.0.0.1:5000
"""
import os, sys, sqlite3
from flask import Flask, jsonify, request, send_from_directory

BASE = os.path.dirname(os.path.abspath(__file__))
SYS = os.path.dirname(BASE)
DB_PATH = os.path.join(SYS, "db", "nev_system.db")
STATIC = os.path.join(SYS, "static")

app = Flask(__name__, static_folder=STATIC, static_url_path="/static")


def get_conn():
    dbtype = os.environ.get("NEV_DB_TYPE", "sqlite").lower()
    if dbtype == "mysql":
        import pymysql
        conn = pymysql.connect(host=os.environ.get("NEV_DB_HOST", "localhost"),
                               user=os.environ.get("NEV_DB_USER", "root"),
                               password=os.environ.get("NEV_DB_PWD", "root"),
                               database=os.environ.get("NEV_DB_NAME", "nev_system"),
                               charset="utf8mb4", cursorclass=pymysql.cursors.DictCursor)
        return conn, "mysql"
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn, "sqlite"


def rows_to_dict(rows, mode):
    if mode == "sqlite":
        return [dict(r) for r in rows]
    return list(rows)


def query(sql, params=()):
    conn, mode = get_conn()
    cur = conn.cursor()
    cur.execute(sql, params)
    data = rows_to_dict(cur.fetchall(), mode)
    conn.close()
    return data


@app.after_request
def cors(resp):
    resp.headers["Access-Control-Allow-Origin"] = "*"
    return resp


@app.route("/")
def index():
    return send_from_directory(STATIC, "index.html")


@app.route("/charging")
def charging_view():
    """充电需求时序分析看板（深圳新增数据源模块）。"""
    return send_from_directory(os.path.join(SYS, "charging_view"), "index.html")


@app.route("/echarts.min.js")
def charging_echarts():
    """充电看板所需的 ECharts 库。"""
    return send_from_directory(os.path.join(SYS, "charging_view"), "echarts.min.js")


@app.route("/api/health")
def health():
    return jsonify({"status": "ok", "service": "NEV数据预测系统", "version": "1.0"})


@app.route("/api/overview")
def overview():
    """系统概览：从各事实表聚合关键指标。"""
    total_points = query("SELECT SUM(point_count) c FROM dim_charging_cluster")[0]["c"]
    sales_total = query("SELECT SUM(sales) c FROM fact_model_sales")[0]["c"]
    brand_cnt = query("SELECT COUNT(DISTINCT brand) c FROM fact_model_sales")[0]["c"]
    model_cnt = query("SELECT COUNT(DISTINCT model) c FROM fact_model_sales")[0]["c"]
    period_max = query("SELECT MAX(period) p FROM fact_nev_output WHERE region='全国'")[0]["p"]
    best = query("SELECT model_name, mape FROM fact_model_compare ORDER BY mape ASC LIMIT 1")[0]
    return jsonify({
        "charging_points": total_points,
        "sales_total": sales_total,
        "brand_count": brand_cnt,
        "model_count": model_cnt,
        "latest_period": period_max,
        "best_model": best["model_name"],
        "best_mape": best["mape"],
    })


@app.route("/api/output")
def output():
    """产量数据：支持 region 和 start/end 时间筛选。"""
    region = request.args.get("region")
    start = request.args.get("start")
    end = request.args.get("end")
    sql = "SELECT period, region, nev_output, auto_output FROM fact_nev_output WHERE 1=1"
    params = []
    if region:
        sql += " AND region=?"; params.append(region)
    if start:
        sql += " AND period>=?"; params.append(start)
    if end:
        sql += " AND period<=?"; params.append(end)
    sql += " ORDER BY period ASC"
    return jsonify(query(sql, params))


@app.route("/api/sales/top")
def sales_top():
    """车型销量排行：支持 brand 筛选和 limit。"""
    brand = request.args.get("brand")
    limit = int(request.args.get("limit", 10))
    if brand:
        sql = ("SELECT model, brand, SUM(sales) total FROM fact_model_sales "
               "WHERE brand=? GROUP BY model, brand ORDER BY total DESC LIMIT ?")
        data = query(sql, (brand, limit))
    else:
        sql = ("SELECT brand, SUM(sales) total FROM fact_model_sales "
               "GROUP BY brand ORDER BY total DESC LIMIT ?")
        data = query(sql, (limit,))
    return jsonify(data)


@app.route("/api/clusters")
def clusters():
    """充电桩聚类画像。"""
    return jsonify(query("SELECT * FROM dim_charging_cluster ORDER BY pct DESC"))


@app.route("/api/forecast")
def forecast():
    """需求预测结果。"""
    return jsonify(query("SELECT series, period, predicted, ptype FROM fact_forecast ORDER BY series, period"))


@app.route("/api/model-compare")
def model_compare():
    """多模型对比实验。"""
    return jsonify(query("SELECT model_name, mae, rmse, mape, rank_no FROM fact_model_compare ORDER BY rank_no ASC"))


@app.route("/api/charging-demand")
def charging_demand():
    """深圳充电需求时序分析结果（时段规律/空间规律/预测指标）。"""
    import json
    p = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))),
                     "02_analysis", "output", "charging_demand.json")
    if not os.path.exists(p):
        return jsonify({"error": "charging_demand.json 不存在"}), 404
    with open(p, encoding="utf-8") as f:
        return jsonify(json.load(f))


@app.route("/api/city-demand")
def city_demand():
    """全市小时级充电需求时序（720点），支持 day_type 筛选。"""
    day_type = request.args.get("day_type")
    if day_type:
        data = query("SELECT hour_ts, city_demand, day_type, period FROM fact_city_demand "
                     "WHERE day_type=? ORDER BY hour_ts", (day_type,))
    else:
        data = query("SELECT hour_ts, city_demand, day_type, period FROM fact_city_demand ORDER BY hour_ts")
    return jsonify(data)


if __name__ == "__main__":
    print("=" * 55)
    print("新能源汽车多源数据处理与需求预测系统 —— API 服务")
    print("=" * 55)
    print(f"数据库: {DB_PATH}")
    print("访问地址: http://127.0.0.1:5000")
    print("按 Ctrl+C 停止服务")
    print("=" * 55)
    app.run(host="127.0.0.1", port=5000, debug=False)
