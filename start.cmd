@echo off
setlocal
cd /d "%~dp0"
if not exist .venv\Scripts\python.exe (
  py -3.12 -m venv .venv
  if errorlevel 1 goto fail
)
.venv\Scripts\python.exe -m pip install -r requirements.txt
if errorlevel 1 goto fail
if not defined TESSERACT_CMD if exist "C:\Program Files\Tesseract-OCR\tesseract.exe" set "TESSERACT_CMD=C:\Program Files\Tesseract-OCR\tesseract.exe"
echo Open http://127.0.0.1:8010 in a browser
.venv\Scripts\python.exe -m uvicorn app.main:app --port 8010
if errorlevel 1 goto fail
exit /b 0
:fail
pause
exit /b 1
