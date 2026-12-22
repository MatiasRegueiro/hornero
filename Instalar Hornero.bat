@echo off
setlocal
cd /d "%~dp0"
title Hornero - instalacion
rem Instalador de Hornero: busca Python 3.15, prepara todo y crea el icono en el Escritorio.
rem Este archivo esta guardado en CP850 con finales de linea CRLF (asi lo lee bien cmd.exe).
set "PYTHON_MANAGER_CONFIRM=false"
echo.
echo  ==============================================================
echo    Hornero - practic  antes de invertir
echo    Instalaci¢n. La primera vez tarda entre 10 y 20 minutos.
echo  ==============================================================
echo.
echo  Buscando Python 3.15...
set "PYEXE="
set "PYARGS="
for %%P in ("%LOCALAPPDATA%\Python\pythoncore-3.15-64\python.exe" "%LOCALAPPDATA%\Programs\Python\Python315\python.exe" "%ProgramFiles%\Python315\python.exe") do if not defined PYEXE if exist "%%~P" set "PYEXE=%%~P"
if defined PYEXE goto found
py -V:3.15 -c "import sys" <nul >nul 2>nul
if not errorlevel 1 (set "PYEXE=py" & set "PYARGS=-V:3.15" & goto found)
py -3.15 -c "import sys" <nul >nul 2>nul
if not errorlevel 1 (set "PYEXE=py" & set "PYARGS=-3.15" & goto found)
python -c "import sys; sys.exit(sys.version_info[:2] != (3, 15))" <nul >nul 2>nul
if not errorlevel 1 (set "PYEXE=python" & goto found)
goto nopython

:found
echo  Uso: %PYEXE% %PYARGS%
echo.
"%PYEXE%" %PYARGS% -m iolsim.instalar
if errorlevel 1 goto failed
exit /b 0

:nopython
echo.
echo  No encontr‚ Python 3.15 en esta PC.
echo   1. Instalalo desde https://www.python.org/downloads/ (te abro la p gina).
echo      Si us s el administrador de Python, en una terminal escrib¡:  py install 3.15
echo   2. Cuando termine, volv‚ a abrir este archivo.
echo.
start "" "https://www.python.org/downloads/"
pause
exit /b 1

:failed
echo.
echo  La instalaci¢n no termin¢ bien. El detalle qued¢ en la carpeta logs
echo  (instalacion.log y pip.log). Revis  la conexi¢n a internet y volv‚ a intentar.
echo.
pause
exit /b 1
