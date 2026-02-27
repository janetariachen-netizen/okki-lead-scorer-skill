# okki-lead-scorer-skill

一个可复用的 Codex Skill，用于从 `Excel / CSV / Numbers` 客户数据中自动识别字段语义，并给出客户购买 `OKKI CRM` 的潜力概率、分级和可解释判断逻辑。

当前版本：`1.2.0`

适用场景：
- 销售名单筛选（先做优先级排序）
- 存量客户数据清洗与打分
- 缺少统一表头命名时的半自动分析

## Features

- 自动推断表头语义（公司名、联系人、电话、邮箱、行业、预算、采购时间等）
- 输出概率分数（`0~1`）+ 潜力等级（高/中/低）
- 输出逐行判断逻辑（主要加减分原因）
- 支持 `csv / xlsx / xls`
- 支持 `.numbers`（可选依赖 `numbers-parser`）
- 默认隐私友好：不在终端和 `logic.json` 暴露完整本地路径

## Quick Start

### 1. 直接运行脚本（本地）

```bash
python3 okki_lead_scorer.py ./customers.xlsx
```

指定输出文件：

```bash
python3 okki_lead_scorer.py ./customers.xlsx -o ./output/customers_okki_scored.csv
```

指定 Excel 工作表：

```bash
python3 okki_lead_scorer.py ./customers.xlsx --sheet Sheet1
```

### 2. 读取 `.numbers`（可选）

```bash
python3 -m pip install numbers-parser
python3 okki_lead_scorer.py ./customers.numbers -o ./output/customers_okki_scored.csv
```

如果你使用的是本仓库里的本地依赖目录 `.vendor`，脚本会自动加载，无需额外设置环境变量。

### 3. 固定表头版（0-100 分 + Tier + TopN）

```bash
python3 score_okki_crm_potential.py --input ./customers.csv --top-n 100 --winsorize
```

Excel:

```bash
python3 score_okki_crm_potential.py --input ./customers.xlsx --sheet Sheet1 --top-n 100 --winsorize
```

## 输出文件

运行后会生成 2 个文件：

- `*_okki_scored.csv`：原始数据 + 评分结果
- `*_logic.json`：表头推断结果、评分逻辑、阈值说明、汇总统计

新增字段说明：

- `okki_crm_probability`：购买潜力概率（0~1）
- `okki_crm_level`：`高潜力 / 中潜力 / 低潜力`
- `okki_crm_raw_score`：规则加权总分（logistic 转换前）
- `okki_crm_reasoning`：该行判断逻辑（主要特征证据）

## 隐私与安全

- 默认只在结果中保留输入文件名，不写入完整本地路径
- 如确实需要完整路径，可显式开启：

```bash
python3 okki_lead_scorer.py ./customers.xlsx --expose-paths
```

- 仓库 `.gitignore` 已忽略常见客户数据文件与评分输出文件，降低误提交风险

## Repository Layout

```text
.
├── README.md                          # GitHub 仓库说明（你现在看到的文件）
├── VERSION                            # 版本号
├── CHANGELOG.md                       # 版本变更记录
├── okki_lead_scorer.py                # 独立 CLI 脚本（可直接运行）
├── score_okki_crm_potential.py        # 固定表头版潜力评分脚本（0-100）
├── skills/
│   └── okki-lead-scorer/
│       ├── SKILL.md                   # Codex Skill 入口说明
│       └── scripts/
│           ├── okki_lead_scorer.py    # 语义推断版脚本
│           └── score_okki_crm_potential.py # 固定表头版脚本
├── examples/
│   ├── README.md                      # 示例说明
│   └── customer_template.csv.example  # 脱敏模板（示例表头）
├── templates/
│   ├── analysis_report_template.md    # 分析报告模板（脱敏）
│   ├── okki_crm_potential_scored_template.csv.example
│   └── okki_crm_top100_template.csv.example
├── scripts/
│   └── package_release.sh             # 发布打包脚本
└── .gitignore                         # 忽略客户数据、输出结果、本地依赖
```

## 给 Codex 使用（Skill 方式）

如果你希望把这个仓库作为 Codex Skill 安装：

- Skill 路径：`skills/okki-lead-scorer`
- 核心说明文件：`skills/okki-lead-scorer/SKILL.md`

安装后，Codex 可以按 `SKILL.md` 指引调用脚本处理客户数据表。

## 说明与后续升级

- 当前版本为启发式规则模型（强调可解释性和快速落地）
- 如果有历史成交标签（是否签约 OKKI CRM），可升级成监督学习模型，提高概率校准质量

## Release Packaging

打包发布（仅代码和模板，不包含任何客户数据）：

```bash
bash scripts/package_release.sh
```

输出文件：

- `dist/okki-lead-scorer-skill-v<version>.zip`
