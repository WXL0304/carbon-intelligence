@echo off
setlocal
cd /d "%~dp0"
set "PY=py -3"
where py >nul 2>nul || set "PY=python"
%PY% -c "import sys; sys.exit(sys.version_info < (3, 11))" || (echo Python 3.11 or newer is needed: https://www.python.org/downloads/ & goto fail)
if not exist .venv\Scripts\python.exe (
  echo First start: setting up. This can take a few minutes.
  %PY% -m venv .venv || goto fail
)
if not exist .venv\ready.txt (
  .venv\Scripts\python.exe -m pip install --disable-pip-version-check duckdb pandas openpyxl pdfplumber python-calamine streamlit plotly pytest || goto fail
  echo ok> .venv\ready.txt
)
echo Opening http://127.0.0.1:8501 - keep this window open. Close it to stop.
if /i "%~1"=="demo" (
  .venv\Scripts\python.exe -m carbon_intelligence demo
) else (
  .venv\Scripts\python.exe -m streamlit run app.py
)
goto end
:fail
echo STOPPED. Read the message above.
:end
pause
