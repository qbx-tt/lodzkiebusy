@echo off
setlocal
rem ====== USTAWIENIA: edytuj tylko te trzy linie (albo podaj je jako parametry) ======
set ZIP=GTFS_Builder_Template_v1A.zip
set XLSX=GTFS_Builder_Template_v1A.xlsx
set URL=https://qbx-tt.github.io/lodzkiebusy
rem NOINDEX=1 -> strona ukryta przed wyszukiwarkami (testy); ustaw na puste, gdy strona ma byc publiczna
set NOINDEX=1
rem =====================================================================================
if not "%~1"=="" set ZIP=%~1
if not "%~2"=="" set XLSX=%~2
if not "%~3"=="" set URL=%~3
pushd "%~dp0"
set PY=py
where py >nul 2>nul || set PY=python
echo Buduje strone z plikow: %ZIP% oraz %XLSX%
%PY% generuj_dane.py "%ZIP%" "%XLSX%" docs --rejestr slugi.json --raporty raporty
if errorlevel 1 goto blad
set OPT=
if not "%NOINDEX%"=="" set OPT=--noindex
if "%URL%"=="" (
  %PY% generuj_strone.py docs %OPT%
) else (
  %PY% generuj_strone.py docs --url "%URL%" %OPT%
)
if errorlevel 1 goto blad
echo.
echo GOTOWE. Raport kontrolny: raporty\raport.xlsx
echo Podglad: uruchom podglad.bat, potem otworz http://localhost:8000
goto koniec
:blad
echo.
echo BLAD - przewin okno w gore i sprawdz komunikat.
:koniec
popd
pause
