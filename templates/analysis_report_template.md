# OKKI CRM Potential Analysis Report (Template)

## 1. Run Metadata

- version: `{{version}}`
- run_datetime: `{{yyyy-mm-dd hh:mm:ss}}`
- input_file_name: `{{input_file_name_only}}`
- input_rows: `{{row_count}}`
- input_columns: `{{column_count}}`

## 2. Data Quality Summary

- missing_ratio_overall: `{{overall_missing_ratio}}`
- key_missing_fields:
  - `{{field_1}}`: `{{missing_ratio_1}}`
  - `{{field_2}}`: `{{missing_ratio_2}}`
  - `{{field_3}}`: `{{missing_ratio_3}}`
- abnormal_value_rows: `{{abnormal_rows}}`

## 3. Scoring Summary

- score_min: `{{score_min}}`
- score_p25: `{{score_p25}}`
- score_p50: `{{score_p50}}`
- score_p75: `{{score_p75}}`
- score_max: `{{score_max}}`
- score_mean: `{{score_mean}}`

## 4. Tier Distribution

- S: `{{tier_s_count}}`
- A: `{{tier_a_count}}`
- B: `{{tier_b_count}}`
- C: `{{tier_c_count}}`

## 5. Top Follow-up List Snapshot

| rank | company_name | potential_score | tier | top_reasons |
|---|---|---:|---|---|
| 1 | `{{company_1}}` | `{{score_1}}` | `{{tier_1}}` | `{{reasons_1}}` |
| 2 | `{{company_2}}` | `{{score_2}}` | `{{tier_2}}` | `{{reasons_2}}` |
| 3 | `{{company_3}}` | `{{score_3}}` | `{{tier_3}}` | `{{reasons_3}}` |

## 6. Risk Flags Summary

- `{{risk_flag_1}}`: `{{count_1}}`
- `{{risk_flag_2}}`: `{{count_2}}`
- `{{risk_flag_3}}`: `{{count_3}}`

## 7. Output Files

- full_scored_csv: `okki_crm_potential_scored.csv`
- top_n_csv: `okki_crm_top{{N}}.csv`

## 8. Notes

- This template must not include raw customer identifiers in repository commits.
- Keep only schema-level and aggregate-level information in shared artifacts.
