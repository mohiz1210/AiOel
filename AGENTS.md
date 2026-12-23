# Project instructions

This is a Python 3.12 CS-370 OEL project for generated instance 79d1e83c.

- Run `.venv\Scripts\python.exe -m pytest -q` for functional correctness.
- Run `.venv\Scripts\python.exe run_all.py` to regenerate all data, figures, and IEEEtran PDF. It takes several minutes; do not replace results with invented or cached placeholder values.
- Use `--artifacts-only` to rebuild figures/report from existing recorded measurements.
- Launch the UI with `.venv\Scripts\python.exe -m streamlit run app.py`.
- `engine.py` owns the model and from-scratch searches; `run_all.py` owns measured experiments; `reporting.py` owns report/table/figure rendering; `oel_instance.py` is the unchanged instructor generator.
- All coordinates are zero-based (row, column); flattened cells are row*width+column.
- Wind drift and teleport tunnels are assigned. Wind drift is enabled, tunnel routing is pending, and rush-hour costs are optional. See `instance/rules.json` and `docs/MODELLING.md`.
- The express permit is a proposed third twist. Never claim instructor approval or uniqueness. Keep it disabled in the primary benchmark until approval is actually supplied.
- Every plot/table/CSV/log/UI output must retain full member names and CMS IDs through `STAMP` from the instructor's `stamp()` helper.
- Retain failures with their actual statuses; missing solution costs are not zero. Report memory as peak traced Python search allocations, not RSS, and state setup exclusions.
- `pytest.ini` limits OEL test discovery to `tests/`; the semester project has its own dependencies and test suite. `ui/app.py` is a compatibility launcher for the existing Streamlit Community Cloud entry point.
- Report PDF and source are `output/pdf/oel_report.pdf` and `report/oel_report.tex`. A real Tectonic/IEEEtran build is required. The first build may download TeX resources into `tmp/tectonic-cache/`.

The report builder also creates and CRC-checks `output/oel_submission.zip`. It excludes caches, virtual environments, intermediate logs and the archived demo. `docs/VERIFICATION.md` records the completed checks; keep it accurate when behavior or measured outputs change. Rendering uses the recorded scenario-zero snapshot rather than live edited rules.
