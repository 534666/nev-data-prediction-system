# -*- coding: utf-8 -*-
"""
数据预处理：把 data/ 下的 4 类原始数据规整成"干净、规范、可直接入库"的 CSV。
输出目录：cleaned/

处理内容：
1. 去掉 UTF-8 BOM（销量表、全国产量表首列带 BOM，会导致列名乱码）
2. 中文列名 -> 英文字段名（Hive/Spark 用英文列更稳，中文含义写进 DDL 注释）
3. 广东"报告期"长文本 -> 提取为规范月份 yyyy-MM
4. 数值字段强制转数字，过滤非法行
5. 统一 UTF-8 无 BOM 编码输出

运行：python preprocess.py
"""
import csv
import os
import re

BASE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(BASE))  # 项目根目录
DATA = os.path.join(ROOT, "data")
OUT = os.path.join(BASE, "cleaned")
os.makedirs(OUT, exist_ok=True)


def read_csv(path):
    """utf-8-sig 会自动吃掉 BOM。"""
    with open(path, "r", encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


def write_csv(path, header, rows):
    with open(path, "w", encoding="utf-8", newline="") as f:
        w = csv.writer(f)
        w.writerow(header)
        w.writerows(rows)
    print(f"  -> {os.path.basename(path)}  共 {len(rows)} 行")


# ---------- 1. 充电桩点位 ----------
def clean_evcs():
    rows = read_csv(os.path.join(DATA, "china_evcs_points.csv"))
    out = []
    for r in rows:
        try:
            pid = int(float(r["ID"]))
            lat = float(r["lat"])
            lon = float(r["lon"])
            # 过滤明显非法坐标
            if 15 < lat < 55 and 70 < lon < 140:
                out.append([pid, lat, lon])
        except (ValueError, KeyError, TypeError):
            continue
    write_csv(os.path.join(OUT, "evcs_points.csv"),
              ["id", "lat", "lon"], out)
    return len(out)


# ---------- 2. 车型销量 ----------
def clean_sales():
    rows = read_csv(os.path.join(DATA, "nev_model_sales.csv"))
    out = []
    for r in rows:
        try:
            out.append([
                r["月份"].strip(),
                int(float(r["排名"])),
                r["车型"].strip(),
                r["品牌"].strip(),
                int(float(r["销量_辆"])),
                int(float(r["排名变化"])) if r["排名变化"] not in ("", "-", None) else 0,
            ])
        except (ValueError, KeyError, TypeError):
            continue
    write_csv(os.path.join(OUT, "model_sales.csv"),
              ["month", "rank", "model", "brand", "sales", "rank_change"], out)
    return len(out)


# ---------- 3. 全国月度产量 ----------
def clean_national():
    rows = read_csv(os.path.join(DATA, "china_nev_monthly.csv"))
    out = []
    for r in rows:
        try:
            period = r["报告期"].strip()
            if not re.match(r"^\d{4}-\d{2}$", period):
                continue
            nev_out = float(r["新能源汽车产量_万辆"])
            # 个别期"汽车产量"对照字段为空（如 2025-07），用 0 占位，
            # 保留该期新能源产量；DWS 层算渗透率时会跳过 auto_output=0 的行
            auto_out = float(r["汽车产量_万辆"]) if r["汽车产量_万辆"].strip() else 0.0
            out.append([
                period,
                nev_out,
                auto_out,
                r.get("文件", "").strip(),
            ])
        except (ValueError, KeyError, TypeError):
            continue
    write_csv(os.path.join(OUT, "nev_monthly_national.csv"),
              ["period", "nev_output", "auto_output", "source_file"], out)
    return len(out)


# ---------- 4. 广东月度产量（长文本日期 -> yyyy-MM） ----------
def clean_guangdong():
    rows = read_csv(os.path.join(DATA, "guangdong_nev_clean.csv"))
    out = []
    for r in rows:
        try:
            text = r["报告期"].strip()
            m = re.search(r"(\d{4})年1-(\d{1,2})月", text)
            if not m:
                continue
            year, end_month = int(m.group(1)), int(m.group(2))
            period = f"{year:04d}-{end_month:02d}"
            out.append([
                period,
                year,
                end_month,
                float(r["当月产量_万辆"]),
                float(r["累计产量_万辆"]),
                float(r["当月同比_%"]),
                float(r["累计同比_%"]),
            ])
        except (ValueError, KeyError, TypeError):
            continue
    # 按时间正序排列，方便时间序列建模
    out.sort(key=lambda x: x[0])
    write_csv(os.path.join(OUT, "nev_monthly_guangdong.csv"),
              ["period", "year", "end_month", "month_output", "cum_output",
               "month_yoy", "cum_yoy"], out)
    return len(out)


if __name__ == "__main__":
    print("=" * 50)
    print("数据预处理开始")
    print("=" * 50)
    n1 = clean_evcs()
    n2 = clean_sales()
    n3 = clean_national()
    n4 = clean_guangdong()
    print("=" * 50)
    print(f"完成：充电桩 {n1} / 销量 {n2} / 全国产量 {n3} / 广东产量 {n4}")
    print(f"合计 {n1 + n2 + n3 + n4} 行，输出目录：{OUT}")
