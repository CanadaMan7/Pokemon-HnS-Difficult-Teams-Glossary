@echo off
setlocal
rem Rebuilds index.html from the latest Difficult Teams release.
rem Extra options are passed through, e.g.:  update_guide.bat --force
cd /d "%~dp0"
set PYTHONIOENCODING=utf-8
title HnS Difficult Teams Glossary - Update

git --version >nul 2>nul
if errorlevel 1 goto :nogit

set "PY="
py -3 --version >nul 2>nul
if not errorlevel 1 set "PY=py -3"
if defined PY goto :havepy
python --version >nul 2>nul
if not errorlevel 1 set "PY=python"
if not defined PY goto :nopy
:havepy

%PY% -c "import PIL" >nul 2>nul
if not errorlevel 1 goto :run
echo The Pillow package (used to read the Pokemon icons) is not installed.
choice /c YN /m "Install it now with pip"
if errorlevel 2 goto :end
%PY% -m pip install --user pillow
if errorlevel 1 goto :end

:run
%PY% tools\update_guide.py %*
goto :end

:nogit
echo Git was not found. Install it from https://git-scm.com/download/win and run this again.
goto :end

:nopy
echo Python 3 was not found. Install it from https://www.python.org/downloads/
echo (tick "Add python.exe to PATH" during setup) and run this again.
goto :end

:end
echo.
pause
