@echo off
setlocal
cd /d "%~dp0"
cls
echo ======================================================
echo   CEDA INNOVATE - FIRST-TIME WINDOWS INSTALLATION
echo ======================================================
echo.
echo Start MySQL Server and make sure Python 3.11+ is installed.
echo The installer creates a SEPARATE database; nothing is migrated.
echo.
where py >nul 2>nul
if errorlevel 1 (
 echo Python launcher not found. Install Python 3.11 or newer.
 pause
 exit /b 1
)
if not exist .venv\Scripts\python.exe (
 py -m venv .venv
 if errorlevel 1 goto :error
)
.venv\Scripts\python.exe -m pip install -r requirements.txt
if errorlevel 1 goto :error
if not exist .env (
 .venv\Scripts\python.exe -m scripts.setup_local
 if errorlevel 1 goto :error
)
.venv\Scripts\python.exe -m scripts.seed
if errorlevel 1 goto :error
.venv\Scripts\python.exe -m scripts.verify_installation
if errorlevel 1 goto :error
echo.
echo One-time login credentials are in instance\INITIAL_ACCOUNTS.txt
echo Open http://127.0.0.1:8000 when the server starts.
echo.
call START_WINDOWS.bat
exit /b %errorlevel%
:error
echo.
echo Installation stopped. Review the error messages above.
pause
exit /b 1
