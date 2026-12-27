@echo off
pushd "%~dp0docs"
echo Serwer podgladu: http://localhost:8000  (zamknij okno, aby zatrzymac)
set PY=py
where py >nul 2>nul || set PY=python
%PY% -m http.server 8000 --bind 0.0.0.0
popd
