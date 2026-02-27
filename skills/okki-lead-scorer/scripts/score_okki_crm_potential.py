#!/usr/bin/env python3
"""
OKKI CRM 潜力评分脚本

- 支持输入 CSV / XLSX
- 清洗数值与日期字段
- 生成 0-100 潜力分、Tier 分层、可解释原因与风险标记
- 导出全量评分与 TopN 名单
"""

from __future__ import annotations

import argparse
import math
import re
import sys
from pathlib import Path
from typing import Dict, List, Tuple

import numpy as np
import pandas as pd


NA_TOKENS = {"", "nan", "none", "null", "-", "--", "?", "？", "无", "暂无"}

REQUIRED_COLUMNS = [
    "admin_mbr_id",
    "公司名称",
    "一级类目中文",
    "二级类目中文",
    "到期月yyyymm01",
    "预测星等级",
    "情况",
    "联系时间",
    "计划",
    "独立站A版",
    "最近一份合同okki金额",
    "财年小满金额",
    "是否金品含金品未开通",
    "近2年投资金额",
    "近90日L1及以上买家数",
    "近半年gmv",
    "区域",
    "org_or_partner_comp",
    "最后一次上门回访时间",
    "签单月份",
    "错失L3买家近90天GMV_脱敏",
    "店铺URL",
    "三级类目中文",
    "最近一次上门日期",
    "最近一次活动日期",
    "活动名称",
    "近90日L3及以上买家数",
    "近30天UV",
    "近1年投资金额",
    "最近一份合同金额",
    "最近一份合同品牌广告金额",
    "财年订单金额",
    "近30天商机数",
    "当月累计p4p消耗",
]

NUMERIC_ZERO_FILL_COLUMNS = [
    "最近一份合同okki金额",
    "财年小满金额",
    "近2年投资金额",
    "近90日L1及以上买家数",
    "近半年gmv",
    "错失L3买家近90天GMV_脱敏",
    "近90日L3及以上买家数",
    "近30天UV",
    "近1年投资金额",
    "最近一份合同金额",
    "最近一份合同品牌广告金额",
    "财年订单金额",
    "近30天商机数",
    "当月累计p4p消耗",
]

DATE_COLUMNS = [
    "最后一次上门回访时间",
    "最近一次上门日期",
    "最近一次活动日期",
    "联系时间",
    "签单月份",
    "到期月yyyymm01",
]


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="OKKI CRM 潜力评分")
    parser.add_argument("--input", required=True, help="输入文件路径（csv/xlsx）")
    parser.add_argument("--sheet", default=0, help="xlsx 的 sheet 名称或索引，默认 0")
    parser.add_argument("--top-n", type=int, default=100, help="TopN 名单数量，默认 100")
    parser.add_argument(
        "--winsorize",
        action="store_true",
        help="启用 99 分位封顶（opp_30d/uv_30d/investment_2y/gmv_6m）",
    )
    parser.add_argument(
        "--high-threshold",
        type=float,
        default=80.0,
        help="高潜阈值（仅用于统计提示，默认 80）",
    )
    return parser.parse_args()


def read_input(input_path: Path, sheet) -> pd.DataFrame:
    suffix = input_path.suffix.lower()
    if suffix == ".csv":
        try:
            return pd.read_csv(input_path, low_memory=False)
        except UnicodeDecodeError:
            return pd.read_csv(input_path, encoding="gb18030", low_memory=False)
    if suffix in {".xlsx", ".xls"}:
        return pd.read_excel(input_path, sheet_name=sheet)
    raise ValueError(f"不支持的输入格式: {suffix}, 仅支持 csv/xlsx/xls")


def is_na_token(value) -> bool:
    if value is None:
        return True
    if isinstance(value, float) and math.isnan(value):
        return True
    s = str(value).strip().lower()
    return s in NA_TOKENS


def parse_numeric_value(value):
    if is_na_token(value):
        return np.nan
    if isinstance(value, (int, float)) and not pd.isna(value):
        return float(value)

    s = str(value).strip().lower()
    s = s.replace(",", "").replace("，", "")
    s = s.replace("¥", "").replace("￥", "").replace("$", "")

    scale = 1.0
    if "亿" in s:
        scale = 1e8
    elif "万" in s:
        scale = 1e4
    elif "千" in s:
        scale = 1e3
    elif re.search(r"\bk\b", s):
        scale = 1e3
    elif re.search(r"\bm\b", s):
        scale = 1e6
    elif re.search(r"\bb\b", s):
        scale = 1e9

    nums = re.findall(r"[-+]?\d+(?:\.\d+)?", s)
    if not nums:
        return np.nan

    # 区间文本如 "5-20万"，取均值；其它取首个数值
    if re.search(r"[-~到至]", s) and len(nums) >= 2:
        val = (float(nums[0]) + float(nums[1])) / 2.0
    else:
        val = float(nums[0])
    return val * scale


def parse_date_value(value):
    if is_na_token(value):
        return pd.NaT
    s = str(value).strip()
    s = s.replace(".0", "")
    s = s.replace("/", "-")

    # YYYYMMDD
    if re.fullmatch(r"\d{8}", s):
        try:
            return pd.to_datetime(s, format="%Y%m%d", errors="coerce")
        except Exception:
            pass
    # YYYYMM
    if re.fullmatch(r"\d{6}", s):
        try:
            return pd.to_datetime(s + "01", format="%Y%m%d", errors="coerce")
        except Exception:
            pass
    return pd.to_datetime(s, errors="coerce")


def column_missing_summary(df: pd.DataFrame, cols: List[str]) -> pd.DataFrame:
    rows = []
    total = len(df)
    for col in cols:
        if col not in df.columns:
            rows.append({"column": col, "missing_count": None, "missing_ratio": None, "status": "MISSING_COLUMN"})
            continue
        miss = df[col].apply(is_na_token).sum()
        rows.append(
            {
                "column": col,
                "missing_count": int(miss),
                "missing_ratio": float(miss / total) if total else 0.0,
                "status": "OK",
            }
        )
    return pd.DataFrame(rows)


def winsorize_series(s: pd.Series, q: float = 0.99) -> pd.Series:
    cap = s.quantile(q)
    return s.clip(upper=cap)


def continuous_segment_score(
    value: float,
    t1: float,
    t2: float,
    t3: float,
    high_ref: float,
    s1: float = 10.0,
    s2: float = 18.0,
    s3: float = 22.0,
    top: float = 25.0,
) -> float:
    """
    连续评分：低段按规则区间插值，高段（>=t3）再做 log 细分，降低大量同分。
    """
    if pd.isna(value):
        return 0.0
    v = float(value)
    if v < t1:
        return 0.0
    if t1 <= v < t2:
        return s1 + (v - t1) * (s2 - s1) / max(t2 - t1, 1e-9)
    if t2 <= v < t3:
        return s2 + (v - t2) * (s3 - s2) / max(t3 - t2, 1e-9)
    # >= t3：从 s3 -> top 的对数映射（按分位上限拉开）
    ref = max(float(high_ref), t3 * 1.01)
    if ref <= t3:
        return top
    frac = (math.log1p(v) - math.log1p(t3)) / max(math.log1p(ref) - math.log1p(t3), 1e-9)
    frac = max(0.0, min(1.0, frac))
    return s3 + frac * (top - s3)


def build_top_reasons(row: pd.Series) -> str:
    reasons = []
    reasons.append((row["score_A_assets"], f"L1买家{int(row['buyer_L1_90d'])}"))
    reasons.append((row["score_A_assets"] * 0.8, f"L3买家{int(row['buyer_L3_90d'])}"))
    reasons.append((row["score_B_flow"], f"30天商机{int(row['opp_30d'])}"))
    reasons.append((row["score_B_flow"] * 0.8, f"30天UV{int(row['uv_30d'])}"))
    reasons.append((row["score_C_budget"], f"2年投资{int(row['investment_2y'])}"))
    reasons.append((row["score_C_budget"] * 0.8, f"广告投入{int(row['p4p_spend'] + row['brand_ad_amt'])}"))
    if not row["has_okki_contract"]:
        reasons.append((row["score_D_uplift"], "未买OKKI"))
    if row["has_xiaoman_spend"]:
        reasons.append((2.0, "已有小满投入"))
    if (pd.notna(row["days_since_visit"]) and row["days_since_visit"] <= 30) or (
        pd.notna(row["days_since_activity"]) and row["days_since_activity"] <= 30
    ):
        reasons.append((3.0, "近期触达窗口"))

    reasons = sorted(reasons, key=lambda x: x[0], reverse=True)
    top = [r[1] for r in reasons[:3]]
    return ";".join(top)


def build_risk_flags(row: pd.Series) -> str:
    flags = []
    if row["opp_30d"] < 100:
        flags.append("需补充公司人数")
    if row["buyer_L1_90d"] < 500:
        flags.append("L1买家规模不足")
    if row.get("gate_l1_fail", False):
        flags.append("门槛分数封顶60")
    if pd.isna(row["days_since_visit"]) and pd.isna(row["days_since_activity"]):
        flags.append("日期缺失")
    if row["numeric_anomaly"]:
        flags.append("数值异常")
    return "/".join(flags)


def score(df: pd.DataFrame, winsorize: bool = False) -> pd.DataFrame:
    out = df.copy()

    # 数值清洗
    for col in NUMERIC_ZERO_FILL_COLUMNS:
        if col in out.columns:
            out[col] = out[col].apply(parse_numeric_value)
            out[col] = out[col].fillna(0.0)
        else:
            out[col] = 0.0

    # 日期清洗
    for col in DATE_COLUMNS:
        if col in out.columns:
            out[col] = out[col].apply(parse_date_value)
        else:
            out[col] = pd.NaT

    # 派生字段
    today = pd.Timestamp.today().normalize()
    out["days_since_visit"] = (today - out["最近一次上门日期"]).dt.days
    out["days_since_activity"] = (today - out["最近一次活动日期"]).dt.days

    out["has_okki_contract"] = out["最近一份合同okki金额"] > 0
    out["has_xiaoman_spend"] = out["财年小满金额"] > 0

    out["investment_2y"] = out["近2年投资金额"]
    out["investment_1y"] = out["近1年投资金额"]
    out["p4p_spend"] = out["当月累计p4p消耗"]
    out["brand_ad_amt"] = out["最近一份合同品牌广告金额"]
    out["buyer_L1_90d"] = out["近90日L1及以上买家数"]
    out["buyer_L3_90d"] = out["近90日L3及以上买家数"]
    out["uv_30d"] = out["近30天UV"]
    out["opp_30d"] = out["近30天商机数"]
    out["gmv_6m"] = out["近半年gmv"]
    out["order_fy"] = out["财年订单金额"]

    # 异常值判断
    out["numeric_anomaly"] = (
        (out["investment_2y"] < 0)
        | (out["buyer_L1_90d"] < 0)
        | (out["buyer_L3_90d"] < 0)
        | (out["uv_30d"] < 0)
        | (out["opp_30d"] < 0)
        | (out["p4p_spend"] < 0)
    )

    if winsorize:
        for col in ["opp_30d", "uv_30d", "investment_2y", "gmv_6m"]:
            out[col] = winsorize_series(out[col], q=0.99)

    # 关键列全空校验
    if out["buyer_L1_90d"].isna().all() or (out["buyer_L1_90d"] == 0).all():
        raise ValueError("关键字段缺失或全空: 近90日L1及以上买家数")
    if out["opp_30d"].isna().all() or (out["opp_30d"] == 0).all():
        raise ValueError("关键字段缺失或全空: 近30天商机数")

    # 分项打分（v2: 连续插值 + 高段细分，减少同分）
    l1_ref = out["buyer_L1_90d"].quantile(0.99)
    l3_ref = out["buyer_L3_90d"].quantile(0.99)
    uv_ref = out["uv_30d"].quantile(0.99)
    opp_ref = out["opp_30d"].quantile(0.99)
    inv_ref = out["investment_2y"].quantile(0.99)
    out["ad_mix"] = out["p4p_spend"] + out["brand_ad_amt"]
    ad_ref = out["ad_mix"].quantile(0.99)

    out["score_A_assets"] = (
        out["buyer_L1_90d"].apply(
            lambda x: continuous_segment_score(x, 500, 1000, 2000, l1_ref, s1=10, s2=18, s3=22, top=25)
        )
        * 0.6
        + out["buyer_L3_90d"].apply(
            lambda x: continuous_segment_score(x, 100, 300, 700, l3_ref, s1=8, s2=16, s3=22, top=25)
        )
        * 0.4
    ).round(2)
    out["score_B_flow"] = (
        out["uv_30d"].apply(
            lambda x: continuous_segment_score(x, 5000, 20000, 50000, uv_ref, s1=10, s2=18, s3=22, top=25)
        )
        + out["opp_30d"].apply(
            lambda x: continuous_segment_score(x, 50, 200, 1000, opp_ref, s1=10, s2=18, s3=22, top=25)
        )
    ).div(2.0).round(2)
    out["score_C_budget"] = (
        out["investment_2y"].apply(
            lambda x: continuous_segment_score(x, 50000, 200000, 800000, inv_ref, s1=10, s2=18, s3=22, top=25)
        )
        + out["ad_mix"].apply(
            lambda x: continuous_segment_score(x, 5000, 20000, 100000, ad_ref, s1=10, s2=18, s3=22, top=25)
        )
    ).div(2.0).round(2)

    def score_d(row):
        # v2: D项更保守，避免“未买即满分”
        d = 0.0
        if (not row["has_okki_contract"]) and row["buyer_L1_90d"] >= 500 and row["opp_30d"] >= 200:
            d = 20.0
        elif row["has_okki_contract"]:
            d = max(0.0, 18.0 - math.log10(row["最近一份合同okki金额"] + 1.0) * 6.0)
        else:
            d = 8.0
            if row["buyer_L1_90d"] >= 500:
                d += 5.0
            if row["opp_30d"] >= 200:
                d += 5.0
        inv_boost = min(3.0, max(0.0, math.log10(row["investment_1y"] + 1.0)))
        d += inv_boost
        if row["has_xiaoman_spend"]:
            d -= 4.0
        if (pd.notna(row["days_since_visit"]) and row["days_since_visit"] <= 30) or (
            pd.notna(row["days_since_activity"]) and row["days_since_activity"] <= 30
        ):
            d += 1.5
        elif (pd.notna(row["days_since_visit"]) and row["days_since_visit"] <= 90) or (
            pd.notna(row["days_since_activity"]) and row["days_since_activity"] <= 90
        ):
            d += 0.5
        return max(0.0, min(25.0, d))

    out["score_D_uplift"] = out.apply(score_d, axis=1).round(2)
    out["potential_score"] = (
        out["score_A_assets"] + out["score_B_flow"] + out["score_C_budget"] + out["score_D_uplift"]
    ).round(2)

    # 硬门槛：v2 改为“封顶60”，不再一刀切到 C
    gate_fail = out["buyer_L1_90d"] < 500
    out["gate_l1_fail"] = gate_fail

    def to_tier(score_value):
        if score_value >= 80:
            return "S"
        if score_value >= 65:
            return "A"
        if score_value >= 50:
            return "B"
        return "C"

    out.loc[gate_fail, "potential_score"] = out.loc[gate_fail, "potential_score"].clip(upper=60.0)
    out["tier"] = out["potential_score"].apply(to_tier)

    out["top_reasons"] = out.apply(build_top_reasons, axis=1)
    out["risk_flags"] = out.apply(build_risk_flags, axis=1)
    return out


def print_columns_and_missing(df: pd.DataFrame) -> None:
    print("=== 识别到的列名 ===")
    for col in df.columns:
        print(col)
    print()

    summary = column_missing_summary(df, list(df.columns))
    print("=== 列缺失情况（全部列） ===")
    for _, row in summary.iterrows():
        if row["status"] != "OK":
            print(f"{row['column']}\t{row['status']}")
        else:
            print(f"{row['column']}\t{int(row['missing_count'])}/{len(df)}\t{row['missing_ratio']:.2%}")
    print()

    req_summary = column_missing_summary(df, REQUIRED_COLUMNS)
    print("=== 关键字段缺失情况（需求列） ===")
    for _, row in req_summary.iterrows():
        if row["status"] != "OK":
            print(f"{row['column']}\t{row['status']}")
        else:
            print(f"{row['column']}\t{int(row['missing_count'])}/{len(df)}\t{row['missing_ratio']:.2%}")
    print()


def save_outputs(scored: pd.DataFrame, top_n: int) -> Tuple[Path, Path]:
    tier_priority = {"S": 0, "A": 1, "B": 2, "C": 3}
    scored = scored.copy()
    scored["tier_priority"] = scored["tier"].map(tier_priority).fillna(9)
    scored_sorted = scored.sort_values(
        by=["tier_priority", "potential_score", "buyer_L3_90d"],
        ascending=[True, False, False],
    )
    top = scored_sorted.head(top_n)

    full_path = Path("okki_crm_potential_scored.csv").resolve()
    top_path = Path(f"okki_crm_top{top_n}.csv").resolve()

    scored.drop(columns=["tier_priority"], errors="ignore").to_csv(full_path, index=False, encoding="utf-8-sig")
    top.drop(columns=["tier_priority"], errors="ignore").to_csv(top_path, index=False, encoding="utf-8-sig")
    return full_path, top_path


def print_summary(scored: pd.DataFrame) -> None:
    print("=== 统计摘要 ===")
    print("Tier 分布:")
    print(scored["tier"].value_counts(dropna=False).to_string())
    print()
    print("分数分布:")
    print(scored["potential_score"].describe().to_string())
    print()
    print("风险标记Top:")
    print(scored["risk_flags"].replace("", "无").value_counts().head(10).to_string())
    print()


def main() -> int:
    args = parse_args()
    input_path = Path(args.input).expanduser().resolve()
    if not input_path.exists():
        print(f"输入文件不存在: {input_path}", file=sys.stderr)
        return 2

    try:
        df = read_input(input_path, args.sheet)
        if not isinstance(df, pd.DataFrame):
            print("输入sheet读取结果不是单表，请指定具体sheet", file=sys.stderr)
            return 2
        print_columns_and_missing(df)
        scored = score(df, winsorize=args.winsorize)
        full_path, top_path = save_outputs(scored, args.top_n)
        print_summary(scored)
        print(f"全量结果: {full_path}")
        print(f"Top名单: {top_path}")

        print("=== Top20 预览 ===")
        preview = (
            scored.assign(
                tier_priority=scored["tier"].map({"S": 0, "A": 1, "B": 2, "C": 3}).fillna(9)
            )
            .sort_values(by=["tier_priority", "potential_score", "buyer_L3_90d"], ascending=[True, False, False])
            .head(20)
        )
        view_cols = ["公司名称", "potential_score", "tier", "top_reasons"]
        existing_cols = [c for c in view_cols if c in preview.columns]
        print(preview[existing_cols].to_string(index=False))
    except Exception as exc:
        print(f"处理失败: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
