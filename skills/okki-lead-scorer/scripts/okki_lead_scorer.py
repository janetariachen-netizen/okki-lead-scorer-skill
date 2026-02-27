#!/usr/bin/env python3
"""
OKKI CRM 潜客评分工具

功能：
- 读取 CSV / XLSX / XLS（通过 pandas）文件
- 尝试读取 Numbers（若安装 numbers-parser）
- 根据表头语义自动推断字段含义
- 对每一行客户数据输出 OKKI CRM 购买潜力概率、等级、解释逻辑
- 导出评分结果和规则说明
"""

from __future__ import annotations

import argparse
import json
import math
import re
import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Tuple

CURRENT_DIR = Path(__file__).resolve().parent
LOCAL_VENDOR = CURRENT_DIR / ".vendor"
if LOCAL_VENDOR.exists():
    sys.path.insert(0, str(LOCAL_VENDOR))

import pandas as pd


SUPPORTED_SUFFIXES = {".csv", ".xlsx", ".xls", ".numbers"}


HEADER_PATTERNS: Dict[str, List[str]] = {
    "company_name": [
        "公司", "企业", "客户名称", "公司名称", "企业名称", "company", "account", "organization", "org",
    ],
    "contact_name": [
        "联系人", "姓名", "负责人", "contact", "name", "owner",
    ],
    "phone": [
        "手机", "电话", "联系电话", "座机", "phone", "mobile", "tel", "telephone",
    ],
    "email": [
        "邮箱", "邮件", "email", "mail", "e-mail",
    ],
    "website": [
        "官网", "网址", "网站", "web", "website", "url", "domain",
    ],
    "industry": [
        "行业", "赛道", "industry", "sector", "vertical",
    ],
    "employee_count": [
        "员工", "人数", "团队规模", "employee", "staff", "headcount", "team size",
    ],
    "annual_revenue": [
        "营收", "年营收", "销售额", "收入", "revenue", "gmv", "turnover", "sales",
    ],
    "country_region": [
        "国家", "地区", "区域", "country", "region", "market", "location",
    ],
    "export_business": [
        "外贸", "出口", "国际业务", "海外客户", "跨境", "export", "overseas", "international",
    ],
    "sales_team": [
        "销售团队", "销售人数", "业务员", "销售", "sales team", "sales rep", "salesperson", "bd",
    ],
    "crm_usage": [
        "crm", "系统", "客户管理系统", "软件", "saas", "工具使用",
    ],
    "lead_source": [
        "线索来源", "渠道", "source", "channel", "来源",
    ],
    "pain_points": [
        "痛点", "需求", "问题", "挑战", "pain", "need", "issue", "challenge",
    ],
    "digitization": [
        "信息化", "数字化", "系统化", "digital", "digit", "automation", "自动化",
    ],
    "followup_frequency": [
        "跟进频率", "联系频率", "follow", "followup", "touch", "触达",
    ],
    "purchase_timeframe": [
        "采购周期", "采购时间", "上线时间", "计划时间", "timeframe", "timeline", "go-live",
    ],
    "budget": [
        "预算", "budget", "费用", "采购预算",
    ],
}


POSITIVE_KEYWORDS = {
    "crm_usage_need": [
        "excel", "表格", "微信", "whatsapp", "邮件管理混乱", "跟进混乱", "客户分散", "需要crm", "crm需求",
        "manual", "messy", "inefficient", "lost leads", "need crm",
    ],
    "digitalization_high": [
        "数字化", "自动化", "saas", "系统化", "流程化", "data-driven", "automation", "integration",
    ],
    "timeframe_soon": [
        "本月", "下月", "一个月", "1个月", "两周", "2周", "尽快", "asap", "this month", "next month", "q1",
    ],
    "budget_positive": [
        "有预算", "预算已批", "approved", "budget confirmed", "已立项",
    ],
    "export_yes": [
        "是", "有", "出口", "外贸", "海外", "跨境", "yes", "y", "true",
    ],
}


NEGATIVE_KEYWORDS = {
    "timeframe_late": [
        "明年", "半年后", "暂无", "不急", "长期", "明年再看", "next year", "later", "no plan",
    ],
    "budget_negative": [
        "无预算", "预算不足", "没有预算", "not approved", "no budget",
    ],
    "crm_competitor_locked": [
        "正在使用salesforce", "正在使用hubspot", "已上线crm", "替换意愿低", "locked in", "happy with current crm",
    ],
}


EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
URL_RE = re.compile(r"^(https?://)?[A-Za-z0-9.-]+\.[A-Za-z]{2,}")
NUMBER_RE = re.compile(r"[-+]?\d[\d,]*(?:\.\d+)?")


@dataclass
class FeatureEvidence:
    weight: float
    reason: str
    value: Any = None


@dataclass
class ScoreResult:
    raw_score: float
    probability: float
    level: str
    evidences: List[FeatureEvidence] = field(default_factory=list)


def normalize_text(value: Any) -> str:
    if value is None:
        return ""
    text = str(value).strip().lower()
    text = re.sub(r"\s+", " ", text)
    return text


def normalize_header(header: Any) -> str:
    text = normalize_text(header)
    text = text.replace("_", " ").replace("-", " ")
    return text


def contains_any(text: str, keywords: Iterable[str]) -> bool:
    return any(k.lower() in text for k in keywords)


def extract_number(value: Any) -> Optional[float]:
    if value is None:
        return None
    if isinstance(value, (int, float)) and not pd.isna(value):
        return float(value)
    text = str(value).strip().lower()
    if not text or text in {"nan", "none", "null", "-"}:
        return None

    multiplier = 1.0
    if "亿" in text:
        multiplier = 100_000_000
    elif "万" in text:
        multiplier = 10_000
    elif "k" in text:
        multiplier = 1_000
    elif "m" in text and "mm" not in text:
        multiplier = 1_000_000

    match = NUMBER_RE.search(text.replace(",", ""))
    if not match:
        return None
    try:
        return float(match.group(0)) * multiplier
    except ValueError:
        return None


def logistic(x: float) -> float:
    return 1.0 / (1.0 + math.exp(-x))


def probability_to_level(p: float) -> str:
    if p >= 0.75:
        return "高潜力"
    if p >= 0.45:
        return "中潜力"
    return "低潜力"


def infer_header_mapping(columns: List[str]) -> Tuple[Dict[str, str], Dict[str, List[Dict[str, Any]]]]:
    normalized = {col: normalize_header(col) for col in columns}
    mapping: Dict[str, str] = {}
    diagnostics: Dict[str, List[Dict[str, Any]]] = {}

    for semantic_name, patterns in HEADER_PATTERNS.items():
        scored_candidates: List[Tuple[str, float, List[str]]] = []
        for col, norm in normalized.items():
            hits = [p for p in patterns if p.lower() in norm]
            if not hits:
                continue
            score = len(hits)
            if norm == semantic_name.replace("_", " "):
                score += 2
            if any(norm.startswith(h.lower()) for h in hits):
                score += 0.5
            scored_candidates.append((col, score, hits))

        scored_candidates.sort(key=lambda x: x[1], reverse=True)
        diagnostics[semantic_name] = [
            {"column": c, "score": s, "hits": h} for c, s, h in scored_candidates[:5]
        ]
        if scored_candidates:
            mapping[semantic_name] = scored_candidates[0][0]

    return mapping, diagnostics


def load_numbers_file(path: Path) -> pd.DataFrame:
    try:
        from numbers_parser import Document  # type: ignore
    except Exception as exc:  # pragma: no cover
        raise RuntimeError(
            "读取 .numbers 需要安装 numbers-parser（当前环境未安装）。请先在 Numbers 导出为 CSV/XLSX 后再运行。"
        ) from exc

    doc = Document(str(path))
    for sheet in doc.sheets:
        for table in sheet.tables:
            rows = table.rows(values_only=True)
            if not rows:
                continue
            header = [str(c) if c is not None else "" for c in rows[0]]
            data_rows = rows[1:]
            if any(h.strip() for h in header):
                return pd.DataFrame(data_rows, columns=header)
    raise ValueError(f"未在 {path} 中找到可读取的数据表")


def load_dataframe(path: Path, sheet_name: Optional[str] = None) -> pd.DataFrame:
    suffix = path.suffix.lower()
    if suffix not in SUPPORTED_SUFFIXES:
        raise ValueError(f"不支持的文件格式: {suffix}，支持 {sorted(SUPPORTED_SUFFIXES)}")
    if suffix == ".csv":
        try:
            return pd.read_csv(path)
        except UnicodeDecodeError:
            return pd.read_csv(path, encoding="gb18030")
    if suffix in {".xlsx", ".xls"}:
        return pd.read_excel(path, sheet_name=sheet_name or 0)
    if suffix == ".numbers":
        return load_numbers_file(path)
    raise ValueError(f"不支持的文件格式: {suffix}")


def safe_get(row: pd.Series, col: Optional[str]) -> Any:
    if not col:
        return None
    return row.get(col, None)


def score_row(row: pd.Series, mapping: Dict[str, str]) -> ScoreResult:
    evidences: List[FeatureEvidence] = []
    score = -0.25  # baseline prior: 默认偏保守

    def add(weight: float, reason: str, value: Any = None) -> None:
        nonlocal score
        score += weight
        evidences.append(FeatureEvidence(weight=weight, reason=reason, value=value))

    company = safe_get(row, mapping.get("company_name"))
    contact = safe_get(row, mapping.get("contact_name"))
    phone = safe_get(row, mapping.get("phone"))
    email = safe_get(row, mapping.get("email"))
    website = safe_get(row, mapping.get("website"))
    industry = safe_get(row, mapping.get("industry"))
    employee_count = safe_get(row, mapping.get("employee_count"))
    annual_revenue = safe_get(row, mapping.get("annual_revenue"))
    export_business = safe_get(row, mapping.get("export_business"))
    sales_team = safe_get(row, mapping.get("sales_team"))
    crm_usage = safe_get(row, mapping.get("crm_usage"))
    pain_points = safe_get(row, mapping.get("pain_points"))
    digitization = safe_get(row, mapping.get("digitization"))
    followup_frequency = safe_get(row, mapping.get("followup_frequency"))
    purchase_timeframe = safe_get(row, mapping.get("purchase_timeframe"))
    budget = safe_get(row, mapping.get("budget"))
    country_region = safe_get(row, mapping.get("country_region"))

    # 数据完整度（可触达性）
    if company and normalize_text(company):
        add(0.15, "有公司名称，基础信息完整度较好", company)
    if contact and normalize_text(contact):
        add(0.12, "有联系人字段，后续销售跟进可执行", contact)
    if phone and normalize_text(phone):
        add(0.18, "有电话号码，可直接触达", phone)
    if email and EMAIL_RE.match(str(email).strip()):
        add(0.18, "邮箱格式有效，适合 CRM 跟进与营销自动化", email)
    if website and URL_RE.match(str(website).strip()):
        add(0.10, "有官网/域名，企业线索质量通常更高", website)

    # 企业规模（适中偏加分）
    emp_num = extract_number(employee_count)
    if emp_num is not None:
        if 5 <= emp_num <= 20:
            add(0.18, "员工规模在 5-20，常见于开始系统化销售管理阶段", employee_count)
        elif 21 <= emp_num <= 200:
            add(0.30, "员工规模在 21-200，较可能需要 CRM 协同与流程管理", employee_count)
        elif 201 <= emp_num <= 2000:
            add(0.22, "员工规模较大，CRM 需求通常较明确", employee_count)
        elif emp_num < 5:
            add(-0.12, "员工规模较小，短期采购 CRM 概率可能偏低", employee_count)

    sales_num = extract_number(sales_team)
    if sales_num is not None:
        if sales_num >= 3:
            add(0.32, "销售团队人数>=3，多人协同更容易产生 CRM 需求", sales_team)
        elif 1 <= sales_num < 3:
            add(0.08, "有专门销售角色，但协同复杂度有限", sales_team)

    revenue_num = extract_number(annual_revenue)
    if revenue_num is not None:
        if revenue_num >= 10_000_000:
            add(0.25, "营收规模较高，软件采购能力通常更强", annual_revenue)
        elif revenue_num >= 1_000_000:
            add(0.12, "营收达到一定规模，存在系统化管理动机", annual_revenue)

    # 行业 / 区域 / 外贸属性（OKKI 场景通常偏外贸 B2B）
    industry_text = normalize_text(industry)
    if industry_text:
        if contains_any(industry_text, ["外贸", "进出口", "跨境", "制造", "贸易", "b2b", "批发", "industrial", "manufacturing", "export"]):
            add(0.22, "行业特征与 OKKI CRM 常见目标客户更匹配", industry)
        if contains_any(industry_text, ["零售门店", "餐饮", "c端", "个人工作室", "retail store", "restaurant"]):
            add(-0.18, "行业场景与典型 B2B CRM 需求匹配度较低", industry)

    country_text = normalize_text(country_region)
    if country_text and contains_any(country_text, ["海外", "国际", "多国", "global", "overseas", "us", "eu", "middle east"]):
        add(0.10, "存在海外/多区域业务线索，跨区域客户管理需求更强", country_region)

    export_text = normalize_text(export_business)
    if export_text:
        if contains_any(export_text, POSITIVE_KEYWORDS["export_yes"]):
            add(0.32, "存在外贸/出口业务，和 OKKI CRM 目标场景高度相关", export_business)
        elif contains_any(export_text, ["否", "无", "国内", "no", "false"]):
            add(-0.05, "无明显外贸业务信息，OKKI 场景匹配度略降", export_business)

    # 数字化程度 / 当前 CRM 情况 / 痛点
    crm_text = normalize_text(crm_usage)
    if crm_text:
        if contains_any(crm_text, NEGATIVE_KEYWORDS["crm_competitor_locked"]):
            add(-0.30, "已稳定使用其他 CRM 且替换意愿低，转化概率下降", crm_usage)
        elif contains_any(crm_text, POSITIVE_KEYWORDS["crm_usage_need"]):
            add(0.38, "现有客户管理方式混乱或仍靠表格，CRM 需求明确", crm_usage)
        elif contains_any(crm_text, ["未使用crm", "没有crm", "none", "no crm"]):
            add(0.18, "尚未使用 CRM，存在首次采购机会", crm_usage)

    pain_text = normalize_text(pain_points)
    if pain_text:
        if contains_any(pain_text, POSITIVE_KEYWORDS["crm_usage_need"]):
            add(0.35, "痛点描述直接指向 CRM 价值（跟进、客户沉淀、协同）", pain_points)
        if contains_any(pain_text, ["报价", "询盘", "客户分级", "跟进提醒", "销售协同", "线索分配"]):
            add(0.22, "业务痛点与 CRM 核心能力高度匹配", pain_points)

    digital_text = normalize_text(digitization)
    if digital_text:
        if contains_any(digital_text, POSITIVE_KEYWORDS["digitalization_high"]):
            add(0.18, "企业具备数字化意识，CRM 采纳阻力通常更低", digitization)
        elif contains_any(digital_text, ["低", "无", "传统", "很少系统"]):
            add(-0.08, "数字化基础较弱，采购与落地周期可能更长", digitization)

    # 采购意愿强度：时间 + 预算
    timeframe_text = normalize_text(purchase_timeframe)
    if timeframe_text:
        if contains_any(timeframe_text, POSITIVE_KEYWORDS["timeframe_soon"]):
            add(0.30, "采购/上线时间明确且较近，转化窗口较强", purchase_timeframe)
        elif contains_any(timeframe_text, NEGATIVE_KEYWORDS["timeframe_late"]):
            add(-0.20, "采购时间较远或不明确，短期转化概率较低", purchase_timeframe)

    budget_text = normalize_text(budget)
    if budget_text:
        if contains_any(budget_text, POSITIVE_KEYWORDS["budget_positive"]):
            add(0.28, "预算状态积极，采购落地条件较好", budget)
        elif contains_any(budget_text, NEGATIVE_KEYWORDS["budget_negative"]):
            add(-0.28, "预算受限，转化难度上升", budget)
        else:
            budget_num = extract_number(budget)
            if budget_num is not None and budget_num > 0:
                add(0.16, "存在明确预算金额，采购意愿通常更真实", budget)

    follow_text = normalize_text(followup_frequency)
    if follow_text:
        if contains_any(follow_text, ["每日", "每周", "频繁", "daily", "weekly", "high"]):
            add(0.14, "跟进频率较高，客户管理复杂度更可能需要 CRM", followup_frequency)

    # 数据缺失惩罚
    core_fields = [company, contact, phone, email]
    missing_core = sum(1 for v in core_fields if not normalize_text(v))
    if missing_core >= 3:
        add(-0.25, "核心联系信息缺失较多，短期可转化性偏低", missing_core)

    prob = logistic(score)
    return ScoreResult(
        raw_score=round(score, 4),
        probability=round(prob, 4),
        level=probability_to_level(prob),
        evidences=evidences,
    )


def build_logic_report(mapping: Dict[str, str], header_diagnostics: Dict[str, List[Dict[str, Any]]]) -> Dict[str, Any]:
    scoring_dimensions = [
        {"dimension": "可触达性", "examples": ["联系人/电话/邮箱/官网完整度"], "impact": "正向"},
        {"dimension": "企业规模", "examples": ["员工数、销售团队人数、营收"], "impact": "正向为主"},
        {"dimension": "OKKI 场景匹配", "examples": ["外贸/出口/跨境、B2B、制造/贸易"], "impact": "正向"},
        {"dimension": "CRM 需求强度", "examples": ["用表格管理、跟进混乱、客户沉淀问题"], "impact": "强正向"},
        {"dimension": "采购窗口", "examples": ["采购时间、预算状态"], "impact": "强正向/负向"},
        {"dimension": "负向因素", "examples": ["已稳定使用其他 CRM、无预算、时间较远"], "impact": "负向"},
    ]
    return {
        "version": "1.0",
        "model_type": "rules + weighted logistic score",
        "header_mapping": mapping,
        "header_inference_candidates": header_diagnostics,
        "score_to_probability": "probability = 1 / (1 + exp(-raw_score))",
        "levels": {
            "高潜力": "p >= 0.75",
            "中潜力": "0.45 <= p < 0.75",
            "低潜力": "p < 0.45",
        },
        "dimensions": scoring_dimensions,
        "note": "该工具为启发式规则模型，适合作为销售筛选与优先级排序，不应替代人工判断。",
    }


def ensure_dataframe(df: pd.DataFrame) -> pd.DataFrame:
    if df is None or df.empty:
        raise ValueError("输入文件没有可用数据")
    df = df.copy()
    df.columns = [str(c).strip() if c is not None else "" for c in df.columns]
    unnamed_cols = [c for c in df.columns if not c or c.lower().startswith("unnamed")]
    if len(unnamed_cols) == len(df.columns):
        raise ValueError("未识别到表头，请确认第一行是字段名")
    return df


def format_evidence_list(evidences: List[FeatureEvidence], top_k: int = 8) -> str:
    if not evidences:
        return "无明显特征"
    sorted_evs = sorted(evidences, key=lambda e: abs(e.weight), reverse=True)[:top_k]
    parts = []
    for ev in sorted_evs:
        sign = "+" if ev.weight >= 0 else ""
        parts.append(f"[{sign}{ev.weight:.2f}] {ev.reason}")
    return "；".join(parts)


def run_scoring(
    input_path: Path,
    output_path: Optional[Path],
    sheet_name: Optional[str],
    expose_paths: bool = False,
) -> Tuple[Path, Path]:
    df = ensure_dataframe(load_dataframe(input_path, sheet_name))
    mapping, diagnostics = infer_header_mapping(list(df.columns))

    results: List[ScoreResult] = []
    explain_texts: List[str] = []

    for _, row in df.iterrows():
        result = score_row(row, mapping)
        results.append(result)
        explain_texts.append(format_evidence_list(result.evidences))

    out_df = df.copy()
    out_df["okki_crm_probability"] = [r.probability for r in results]
    out_df["okki_crm_level"] = [r.level for r in results]
    out_df["okki_crm_raw_score"] = [r.raw_score for r in results]
    out_df["okki_crm_reasoning"] = explain_texts

    out_df = out_df.sort_values(by="okki_crm_probability", ascending=False).reset_index(drop=True)

    if output_path is None:
        output_path = input_path.with_name(f"{input_path.stem}_okki_scored.csv")
    output_path.parent.mkdir(parents=True, exist_ok=True)
    out_df.to_csv(output_path, index=False, encoding="utf-8-sig")

    logic_report = build_logic_report(mapping, diagnostics)
    logic_report["input_file_name"] = input_path.name
    if expose_paths:
        logic_report["input_file"] = str(input_path)
    logic_report["rows"] = int(len(df))
    logic_report["summary"] = {
        "high_potential_count": int((out_df["okki_crm_level"] == "高潜力").sum()),
        "medium_potential_count": int((out_df["okki_crm_level"] == "中潜力").sum()),
        "low_potential_count": int((out_df["okki_crm_level"] == "低潜力").sum()),
        "avg_probability": round(float(out_df["okki_crm_probability"].mean()), 4),
    }

    logic_path = output_path.with_name(f"{output_path.stem}_logic.json")
    logic_path.write_text(json.dumps(logic_report, ensure_ascii=False, indent=2), encoding="utf-8")

    return output_path, logic_path


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="根据客户数据自动判断 OKKI CRM 潜在购买概率（含解释逻辑）")
    parser.add_argument("input_file", help="输入文件路径（csv/xlsx/xls/numbers）")
    parser.add_argument("-o", "--output", help="输出评分 CSV 文件路径（默认自动生成）")
    parser.add_argument("--sheet", help="Excel sheet 名称（默认第一个）")
    parser.add_argument(
        "--expose-paths",
        action="store_true",
        help="在控制台输出和 logic.json 中保留完整本地路径（默认仅显示文件名，避免暴露敏感路径）",
    )
    return parser


def main() -> int:
    parser = build_parser()
    args = parser.parse_args()
    input_path = Path(args.input_file).expanduser().resolve()

    if not input_path.exists():
        print(f"输入文件不存在: {input_path}", file=sys.stderr)
        return 2

    try:
        out_csv, out_logic = run_scoring(
            input_path=input_path,
            output_path=Path(args.output).expanduser().resolve() if args.output else None,
            sheet_name=args.sheet,
            expose_paths=args.expose_paths,
        )
    except Exception as exc:
        print(f"处理失败: {exc}", file=sys.stderr)
        return 1

    print("处理完成")
    if args.expose_paths:
        print(f"评分结果: {out_csv}")
        print(f"逻辑说明: {out_logic}")
    else:
        print(f"评分结果文件: {out_csv.name}")
        print(f"逻辑说明文件: {out_logic.name}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
