@echo off
chcp 65001 >nul
setlocal EnableExtensions
cd /d "%~dp0"

rem 1) Fast path: local .venv already exists and has PyQt6 installed
if not exist ".venv\Scripts\python.exe" goto find_python
if not exist ".venv\Scripts\pythonw.exe" goto find_python
".venv\Scripts\python.exe" -c "import PyQt6" >nul 2>nul
if errorlevel 1 goto find_python
start "" ".venv\Scripts\pythonw.exe" "main.py" %*
exit /b 0

:find_python
rem 2) Find a real Python 3.10+ interpreter (skips Microsoft Store stub aliases)
set "SYS_PY="
set "SYS_PY_ARGS="

where py >nul 2>nul
if errorlevel 1 goto try_python_cmd
py -3 -c "import sys; raise SystemExit(0 if sys.version_info >= (3, 10) else 2)" >nul 2>nul
if errorlevel 1 goto try_python_cmd
set "SYS_PY=py"
set "SYS_PY_ARGS=-3"
goto python_found

:try_python_cmd
where python >nul 2>nul
if errorlevel 1 goto no_python
python -c "import sys; raise SystemExit(0 if sys.version_info >= (3, 10) else 2)" >nul 2>nul
if errorlevel 1 goto no_python
set "SYS_PY=python"
goto python_found

:no_python
echo.
echo [墩墩鸡] 未检测到可用的 Python 3.10 及以上版本！
echo.
echo 请先安装 Python 3.10+（推荐 3.11 / 3.12）：
echo   https://www.python.org/downloads/
echo 安装时请务必勾选 "Add python.exe to PATH"。
echo 安装完成后，重新双击 start_pet.bat 即可自动完成初始化并启动。
echo.
pause
exit /b 1

:python_found
rem 3) If no local .venv yet, check if global Python already has PyQt6
if exist ".venv\Scripts\python.exe" goto setup_venv
%SYS_PY% %SYS_PY_ARGS% -c "import PyQt6" >nul 2>nul
if errorlevel 1 goto setup_venv

set "GLOBAL_PYW="
for /f "usebackq delims=" %%I in (`%SYS_PY% %SYS_PY_ARGS% -c "import os, sys; w = os.path.join(os.path.dirname(sys.executable), 'pythonw.exe'); print(w if os.path.exists(w) else sys.executable)"`) do set "GLOBAL_PYW=%%I"
if not defined GLOBAL_PYW goto setup_venv
start "" "%GLOBAL_PYW%" "main.py" %*
exit /b 0

:setup_venv
rem 4) First-time setup: create local .venv and install dependencies automatically
echo.
echo [墩墩鸡] 首次运行，正在自动配置运行环境，请稍候...
echo.

if exist ".venv\Scripts\python.exe" goto install_deps
echo [1/2] 正在创建独立虚拟环境 .venv ...
%SYS_PY% %SYS_PY_ARGS% -m venv ".venv"
if not errorlevel 1 goto install_deps
echo.
echo [错误] 创建虚拟环境 .venv 失败，请检查 Python 安装是否完整。
echo.
pause
exit /b 1

:install_deps
echo [2/2] 正在安装依赖（PyQt6）...
".venv\Scripts\python.exe" -m pip install -r requirements.txt
if not errorlevel 1 goto verify_and_launch

echo.
echo [提示] 默认源安装失败，正在尝试使用国内镜像源重新安装...
".venv\Scripts\python.exe" -m pip install -r requirements.txt -i https://pypi.tuna.tsinghua.edu.cn/simple
if not errorlevel 1 goto verify_and_launch

echo.
echo [错误] 依赖安装失败，请检查网络连接后重试。
echo 也可以在当前目录手动执行：
echo   .venv\Scripts\python.exe -m pip install -r requirements.txt
echo.
pause
exit /b 1

:verify_and_launch
".venv\Scripts\python.exe" -c "import PyQt6" >nul 2>nul
if errorlevel 1 goto verify_failed

echo.
echo [墩墩鸡] 环境准备完成，正在启动小鸡宠物...
if exist ".venv\Scripts\pythonw.exe" (
    start "" ".venv\Scripts\pythonw.exe" "main.py" %*
) else (
    start "" ".venv\Scripts\python.exe" "main.py" %*
)
exit /b 0

:verify_failed
echo.
echo [错误] PyQt6 导入验证失败，无法启动墩墩鸡。
echo.
pause
exit /b 1
