@echo off
chcp 65001 >nul
cd /d "%~dp0"

rem === 1. Locate Python automatically (prefer one with deface installed) ===
set "PY="
for %%C in ("py -3" "python" "python3") do (
  if not defined PY (
    for /f "delims=" %%i in ('%%~C -c "import deface,sys;print(sys.executable)" 2^>nul') do set "PY=%%i"
  )
)
if not defined PY (
  for /d %%D in ("%LOCALAPPDATA%\Programs\Python\Python3*") do (
    if not defined PY (
      if exist "%%~D\python.exe" (
        "%%~D\python.exe" -c "import deface" >nul 2>&1 && set "PY=%%~D\python.exe"
      )
    )
  )
)
if not defined PY (
  echo [ERROR] No Python with deface found.
  echo         Install it with:  python -m pip install deface
  pause
  exit /b 1
)

rem === 2. Add that Python's Scripts dir to PATH automatically ===
set "SCRIPTS="
for /f "usebackq delims=" %%i in (`"%PY%" -c "import sysconfig;print(sysconfig.get_path('scripts'))" 2^>nul`) do set "SCRIPTS=%%i"
if defined SCRIPTS set "PATH=%SCRIPTS%;%PATH%"

rem === 3. Encoding config ===
set "CFG={\"codec\":\"libx264\",\"quality\":9,\"pixelformat\":\"yuv420p\",\"macro_block_size\":1,\"ffmpeg_params\":[\"-preset\",\"slow\"]}"

if "%~1"=="" (
  echo Mode: MOVING camera  ^(PTZ / surveillance^)
  echo Params: thresh=0.15  max-miss=5
  echo.
  echo Usage:
  echo   1. Drag video file^(s^) onto this bat
  echo   2. Or run:  run_moving.bat input.mp4
  echo.
  echo Python: %PY%
  echo Output: input_anonymized.mp4  ^(same folder^)
  echo.
  pause
  exit /b 0
)

"%PY%" deface_track.py %* --keep-audio --replacewith mosaic --mosaicsize 16 --mask-scale 1.4 --thresh 0.15 --max-miss 5 --ffmpeg-config "%CFG%"

echo.
echo ===== Finished =====
pause
