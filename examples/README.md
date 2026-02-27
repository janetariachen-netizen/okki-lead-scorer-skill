# Examples

本目录提供一个脱敏模板，帮助你快速准备可评分的客户数据表。

## 文件说明

- `customer_template.csv.example`：示例表头和 2 行虚拟数据（不含真实客户信息）

## 使用方法

1. 复制模板并改名（例如 `my_customers.csv`）
2. 替换为你的真实客户数据
3. 运行评分脚本：

```bash
python3 ../okki_lead_scorer.py ./my_customers.csv -o ./my_customers_okki_scored.csv
```

## 注意

- 仓库默认会忽略 `*.csv / *.xlsx / *.numbers`，避免误提交真实客户数据
- 示例模板后缀为 `.csv.example`，方便被 Git 跟踪
