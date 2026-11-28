@echo off
setlocal enabledelayedexpansion

if "%1"=="" goto help
if "%1"=="help" goto help
if "%1"=="upgrade-all-safe" goto upgrade-all-safe
if "%1"=="poomsaepro-build" goto poomsaepro-build
if "%1"=="referee-import" goto referee-import
if "%1"=="poomsaepro-build-all" goto poomsaepro-build-all
if "%1"=="dashboard" goto dashboard
if "%1"=="single-elmin" goto single-elmin
if "%1"=="single-elimin" goto single-elmin
if "%1"=="chung-adv" goto chung-adv
if "%1"=="build-forms" goto build-forms

echo Unknown target: %1
echo.
goto help

:help
echo Usage: make.bat ^<target^>
echo.
echo   help                 Show this help message
echo   upgrade-all-safe     Upgrades all Python packages with PIP
echo   poomsaepro-build     Builds Poomsae Pro database
echo   referee-import       Imports Referee data into database from Excel files
echo   poomsaepro-build-all Builds PoomsaePro Database and Imports referee data
echo   dashboard            Runs Referee Analysis Dashboard
echo   single-elmin         Runs Single Elimination Consistency
echo   chung-adv            Runs Chung Sequential Advantage
echo   build-forms          Build all LaTeX forms (TBD)
goto :eof

:upgrade-all-safe
call .venv\Scripts\activate.bat
pip-upgrade-all
goto :eof

:poomsaepro-build
call .venv\Scripts\activate.bat
python PoomsaeProConnector\PoomsaeProConnection.py
echo Running all .py files in PoomsaeProConnector\DataCorrection\ ...
for %%f in (PoomsaeProConnector\DataCorrection\*.py) do (
    echo ────────────────────────────────────────
    echo → %%~nxf
    echo ────────────────────────────────────────
    python "%%f"
    if errorlevel 1 echo (exited with errorlevel !errorlevel!)
    echo.
)
echo ────────────────────────────────────────
echo Done.
echo Running all .py files in PoomsaeProConnector\Custom\ ...
for %%f in (PoomsaeProConnector\Custom\*.py) do (
    echo ────────────────────────────────────────
    echo → %%~nxf
    echo ────────────────────────────────────────
    python "%%f"
    if errorlevel 1 echo (exited with errorlevel !errorlevel!)
    echo.
)
echo ────────────────────────────────────────
echo Done.
python PoomsaeProConnector\PoomsaeProRefereeCreation.py
goto :eof

:referee-import
call .venv\Scripts\activate.bat
python PoomsaeProConnector\PoomsaeProRefereeImport.py
goto :eof

:poomsaepro-build-all
call :poomsaepro-build
call :referee-import
goto :eof

:dashboard
call .venv\Scripts\activate.bat
python -m RefereeAnalysis.dashboard
goto :eof

:single-elmin
call .venv\Scripts\activate.bat
python SingleEliminationConsistency.py
goto :eof

:chung-adv
call .venv\Scripts\activate.bat
python -m ChungSequentialAdvantage.dashboard
goto :eof

:build-forms
echo Build all LaTeX forms (TBD)
goto :eof
