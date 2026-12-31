@echo off
setlocal
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
  py -3.12 -m venv .venv
  if errorlevel 1 goto error
)
if not defined TESSERACT_CMD if exist "C:\Program Files\Tesseract-OCR\tesseract.exe" set "TESSERACT_CMD=C:\Program Files\Tesseract-OCR\tesseract.exe"
if not defined TESSERACT_CMD set "TESSERACT_CMD=tesseract"
"%TESSERACT_CMD%" --version
if errorlevel 1 goto ocr
"%TESSERACT_CMD%" --list-langs | findstr /x /c:"eng" >nul
if errorlevel 1 goto ocr
.venv\Scripts\python.exe -m pip install -r requirements.txt
if errorlevel 1 goto error
.venv\Scripts\python.exe -m unittest discover -s tests -v
if errorlevel 1 goto error
echo.
echo Tests passed. Run start.cmd and open http://127.0.0.1:8010/
exit /b 0
:ocr
echo Check TESSERACT_CMD and verify that the English language data is installed.
exit /b 1
:error
echo Check the error above. Use Python 3.12 and a writable project folder.
exit /b 1
