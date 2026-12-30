-- ============================================================
-- 新能源汽车多源数据处理与需求预测系统 —— MySQL 数据库结构
-- 说明：生产环境使用 MySQL；本地演示默认用 SQLite（零配置）
--      两套表结构字段一致，init_db.py 通过 NEV_DB_TYPE 环境变量切换
-- ============================================================
CREATE DATABASE IF NOT EXISTS nev_system DEFAULT CHARSET utf8mb4 COLLATE utf8mb4_unicode_ci;
USE nev_system;

-- 时间维表
DROP TABLE IF EXISTS dim_date;
CREATE TABLE dim_date (
    period  VARCHAR(7) NOT NULL COMMENT '统计月份 yyyy-MM',
    year    INT,
    month   INT,
    PRIMARY KEY (period)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='时间维表';

-- 新能源汽车产量事实表（全国 + 广东）
DROP TABLE IF EXISTS fact_nev_output;
CREATE TABLE fact_nev_output (
    id          INT AUTO_INCREMENT PRIMARY KEY,
    period      VARCHAR(7)  NOT NULL COMMENT '统计月份',
    region      VARCHAR(20) NOT NULL COMMENT '地区：全国/广东',
    nev_output  DOUBLE      COMMENT '新能源汽车产量(万辆)',
    auto_output DOUBLE      COMMENT '汽车总产量(万辆)'
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='新能源汽车产量事实表';

-- 车型销量事实表
DROP TABLE IF EXISTS fact_model_sales;
CREATE TABLE fact_model_sales (
    id          INT AUTO_INCREMENT PRIMARY KEY,
    month       VARCHAR(7)  NOT NULL COMMENT '月份',
    rank_no     INT         COMMENT '销量排名',
    model       VARCHAR(100) COMMENT '车型',
    brand       VARCHAR(100) COMMENT '品牌',
    sales       INT         COMMENT '销量(辆)',
    rank_change INT         COMMENT '排名变化'
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='车型销量事实表';
CREATE INDEX idx_brand ON fact_model_sales(brand);
CREATE INDEX idx_month ON fact_model_sales(month);

-- 充电桩聚类簇画像维表
DROP TABLE IF EXISTS dim_charging_cluster;
CREATE TABLE dim_charging_cluster (
    cluster_id   INT PRIMARY KEY COMMENT '簇ID',
    city_group   VARCHAR(50)  COMMENT '主导城市群',
    nearest_city VARCHAR(50)  COMMENT '最近城市',
    center_lat   DOUBLE       COMMENT '中心纬度',
    center_lon   DOUBLE       COMMENT '中心经度',
    point_count  INT          COMMENT '充电桩点位数',
    pct          DOUBLE       COMMENT '占比(%)',
    region       VARCHAR(100) COMMENT '覆盖区域',
    insight      TEXT         COMMENT '业务解读'
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='充电桩聚类簇画像表';

-- 需求预测结果事实表
DROP TABLE IF EXISTS fact_forecast;
CREATE TABLE fact_forecast (
    id        INT AUTO_INCREMENT PRIMARY KEY,
    series    VARCHAR(20) COMMENT '序列：全国/广东',
    period    VARCHAR(7)  COMMENT '预测月份',
    predicted DOUBLE      COMMENT '预测产量(万辆)',
    ptype     VARCHAR(20) COMMENT '类型：actual/forecast'
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='需求预测结果表';

-- 多模型对比实验表
DROP TABLE IF EXISTS fact_model_compare;
CREATE TABLE fact_model_compare (
    id         INT AUTO_INCREMENT PRIMARY KEY,
    model_name VARCHAR(50) COMMENT '模型名称',
    mae        DOUBLE      COMMENT '平均绝对误差',
    rmse       DOUBLE      COMMENT '均方根误差',
    mape       DOUBLE      COMMENT '平均绝对百分比误差(%)',
    rank_no    INT         COMMENT '排名'
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='多模型对比实验表';

-- ============================================================
-- 切换到 MySQL 的步骤：
-- 1. mysql -u root -p < schema_mysql.sql        # 建库建表
-- 2. 设置环境变量：
--    NEV_DB_TYPE=mysql
--    NEV_DB_HOST=localhost  NEV_DB_USER=root
--    NEV_DB_PWD=你的密码    NEV_DB_NAME=nev_system
-- 3. python db/init_db.py                        # 导入数据
-- 4. python api/app.py                           # 启动服务
-- ============================================================
