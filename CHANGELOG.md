# Changelog

## 0.3.0 — 2026-12-22
- Added a small invented sample. `python -m carbon_intelligence demo`, or `start-demo.bat` on Windows, opens all six pages without any download.
- The sample is kept in its own database. Screens, briefs and CSV files made from it say that the data is invented and name no real source.

## 0.2.0 — 2026-12-22
- Added `tools/check_post_figures.py`: verifies every figure in a post draft against a source-reference list, with tests.
- Added a workflow that runs the tests on Linux and Windows after every change, with read-only access.
- Added `SECURITY.md`: how to report a problem and what must never be stored here.
- Every brief states the version of the code that made it.
- Added the MIT license.
- Added `docs/SOURCE_TERMS.md` (source terms and workflow permissions) and `CONTRIBUTING.md`.

## 0.1.0
- Initial public release: evidence-first carbon research tool (ingest, check, brief), sample evidence ledger, test suite.
