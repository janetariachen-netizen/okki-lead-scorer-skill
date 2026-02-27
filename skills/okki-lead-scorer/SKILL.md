---
name: okki-lead-scorer
description: Score customer rows from Excel/CSV/Numbers for OKKI CRM purchase potential with explainable probability and header semantic inference.
metadata:
  short-description: Explainable OKKI CRM lead scoring from spreadsheets
---

# OKKI Lead Scorer

根据客户数据表（`Excel / CSV / Numbers`）自动推断字段含义，输出每一行客户购买 OKKI CRM 的潜力概率、分级，以及可解释的判断逻辑。

这个 skill 适合在你拿到一份客户表后，快速做第一轮筛选和优先级排序。

## When to use

- 用户要从表格里筛选更可能购买 OKKI CRM 的客户
- 用户要“自动判断 + 概率 + 解释逻辑”
- 用户数据字段命名不统一，需要基于表头语义推断

## What it does

- 支持 `csv/xlsx/xls`
- 支持 `.numbers`（需安装 `numbers-parser`）
- 自动推断表头（如公司名、联系人、电话、邮箱、行业、预算、采购时间等）
- 输出：
  - `*_okki_scored.csv`
  - `*_okki_scored_logic.json`
- 默认不暴露完整本地路径（仅显示文件名；`logic.json` 默认也不写绝对路径）

## Folder layout (inside this skill)

- `SKILL.md`：Skill 使用说明（本文件）
- `scripts/okki_lead_scorer.py`：实际执行评分的脚本
- `scripts/score_okki_crm_potential.py`：固定表头版评分脚本（0-100 + Tier + TopN）

## Script

主脚本：
- `scripts/okki_lead_scorer.py`
- `scripts/score_okki_crm_potential.py`

## How to use in Codex (recommended flow)

1. 让用户提供客户数据文件路径（`csv/xlsx/xls/numbers`）
2. 优先把输出写到当前工作区（避免权限问题）
3. 运行脚本生成：
   - `*_okki_scored.csv`
   - `*_logic.json`
4. 给用户汇总：
   - 总行数
   - 高/中/低潜力数量
   - 平均概率
   - 关键表头映射是否正确

## Commands

常用命令（本地路径示例）：

```bash
python3 scripts/okki_lead_scorer.py /path/to/customers.xlsx
```

固定表头版（更适合批量运营）：

```bash
python3 scripts/score_okki_crm_potential.py --input /path/to/customers.csv --top-n 100 --winsorize
```

指定输出路径（建议输出到工作区）：

```bash
python3 scripts/okki_lead_scorer.py /path/to/customers.xlsx -o ./customers_okki_scored.csv
```

读取 `.numbers` 文件（可选依赖）：

```bash
python3 -m pip install numbers-parser
python3 scripts/okki_lead_scorer.py /path/to/customers.numbers -o ./customers_okki_scored.csv
```

如果用户明确需要保留完整本地路径（默认不建议）：

```bash
python3 scripts/okki_lead_scorer.py /path/to/customers.xlsx --expose-paths
```

## Input tips (for better scoring)

如果表里包含以下字段，评分会更有区分度：

- 公司名称
- 联系人 / 电话 / 邮箱
- 行业
- 员工人数 / 销售人数
- 外贸/出口业务标签
- 当前 CRM 使用情况
- 痛点 / 需求描述
- 采购时间 / 预算

字段名不必完全一致，脚本会尝试按语义自动识别。

## Notes

- 当前是启发式规则模型（可解释、便于快速落地）
- 如果用户有历史成交标签，可进一步升级为监督学习模型
