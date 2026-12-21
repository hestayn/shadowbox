@echo off
cd /d "%~dp0"
if exist python\pythonw.exe (start "" python\pythonw.exe app.py & exit /b)
where py >nul 2>nul && (set PY=py -3) || (set PY=python)
%PY% -c "import numpy, scipy, PIL" >nul 2>nul || (echo Ilk acilis: gerekli paketler kuruluyor... & %PY% -m pip install --user numpy scipy pillow)
%PY% -c "import numpy, scipy, PIL" >nul 2>nul || (echo. & echo Acilamadi. python.org adresinden Python kurun, kurarken "Add to PATH" kutusunu isaretleyin. & pause & exit /b 1)
where pyw >nul 2>nul && (start "" pyw -3 app.py) || (start "" pythonw app.py)
