# Changelog

## 1.2.0 - 2026-02-27

- Added `score_okki_crm_potential.py` with:
  - deterministic cleaning rules for numeric/date fields
  - explainable A/B/C/D scoring and tier segmentation
  - hard-gate handling via score capping
  - TopN export and summary output
- Added release packaging script: `scripts/package_release.sh`
- Added sanitized analysis output templates under `templates/`
- Added repository version file: `VERSION`
- Updated README and skill docs for release workflow and template usage
