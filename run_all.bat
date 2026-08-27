@echo off
REM ===================================================================
REM  FVPD analysis pipeline - Windows
REM
REM    run_all.bat                        uses the synthetic dataset
REM    run_all.bat myfile.csv             uses your own single file
REM    run_all.bat feats.xlsx traits.xlsx uses two files
REM ===================================================================
setlocal

set FEATURES=%~1
set PERSONALITY=%~2

if "%FEATURES%"=="" (
    set FEATURES=data\synthetic_FVPD.csv
    if not exist "data\synthetic_FVPD.csv" (
        echo Generating the synthetic dataset...
        python src\make_synthetic.py
    )
)

if not exist "%FEATURES%" (
    echo ERROR: file not found: %FEATURES%
    exit /b 1
)

echo ===================================================================
echo Input: %FEATURES%
echo ===================================================================

if "%PERSONALITY%"=="" (
    python src\run_analysis.py --features "%FEATURES%"
    if errorlevel 1 exit /b 1
    python src\make_figures.py --features "%FEATURES%"
    if errorlevel 1 exit /b 1
) else (
    python src\run_analysis.py --features "%FEATURES%" --personality "%PERSONALITY%"
    if errorlevel 1 exit /b 1
    python src\make_figures.py --features "%FEATURES%" --personality "%PERSONALITY%"
    if errorlevel 1 exit /b 1
)

echo.
echo Done. See the outputs folder.
endlocal
