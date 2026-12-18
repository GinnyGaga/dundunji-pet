@echo off
chcp 65001 >nul
setlocal EnableExtensions DisableDelayedExpansion
cd /d "%~dp0"
set "BUILD_PY=.venv-build\Scripts\python.exe"
set "NO_PAUSE="
if /i "%~1"=="--no-pause" set "NO_PAUSE=1"

if not exist "%BUILD_PY%" goto find_python
"%BUILD_PY%" -c "import sys; raise SystemExit(0 if sys.version_info >= (3, 10) else 1)" >nul 2>nul
if not errorlevel 1 goto install_deps
echo [错误] .venv-build 不可用，请移走该目录后重试。
goto failed

:find_python
rem Prefer the project's interpreter, then the Windows launcher and PATH.
set "BUILD_BASE_PY=%CD%\.venv\Scripts\python.exe"
set "BUILD_BASE_ARGS="
if not exist "%BUILD_BASE_PY%" goto try_launcher
"%BUILD_BASE_PY%" -c "import sys; raise SystemExit(0 if sys.version_info >= (3, 10) else 1)" >nul 2>nul
if not errorlevel 1 goto create_venv

:try_launcher
set "BUILD_BASE_PY=py"
set "BUILD_BASE_ARGS=-3"
py -3 -c "import sys; raise SystemExit(0 if sys.version_info >= (3, 10) else 1)" >nul 2>nul
if not errorlevel 1 goto create_venv
set "BUILD_BASE_PY=python"
set "BUILD_BASE_ARGS="
python -c "import sys; raise SystemExit(0 if sys.version_info >= (3, 10) else 1)" >nul 2>nul
if not errorlevel 1 goto create_venv
echo [错误] 请先安装 Python 3.10+，并勾选 Add python.exe to PATH。
goto failed

:create_venv
echo [1/3] 正在创建独立打包环境 .venv-build ...
"%BUILD_BASE_PY%" %BUILD_BASE_ARGS% -m venv ".venv-build"
if errorlevel 1 goto failed

:install_deps
echo [2/3] 正在安装打包依赖 ...
"%BUILD_PY%" -m pip install -r requirements-build.txt
if errorlevel 1 goto failed

echo [3/3] 正在生成单文件 EXE，请稍候 ...
"%BUILD_PY%" -m PyInstaller --noconfirm --clean --onefile --windowed --noupx --name DundunChicken --distpath dist --workpath build\pyinstaller --specpath build main.py
if errorlevel 1 goto failed
if not exist "dist\DundunChicken.exe" goto failed

echo.
echo [完成] "%CD%\dist\DundunChicken.exe"
echo 将此 EXE 发给其他 Windows 用户即可，无需安装 Python。
if not defined NO_PAUSE pause
exit /b 0

:failed
echo.
echo [错误] 打包失败，请查看上方错误信息。若安装依赖失败，请检查网络或配置 pip 镜像后重试。
if not defined NO_PAUSE pause
exit /b 1
