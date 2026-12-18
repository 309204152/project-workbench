@echo off
chcp 65001 >nul
setlocal
cd /d "%~dp0"

echo ============================================
echo   项目管理工作台 - 安装包制作
echo ============================================
echo.

set "ISCC=%LOCALAPPDATA%\Programs\Inno Setup 6\ISCC.exe"
if not exist "%ISCC%" set "ISCC=%ProgramFiles(x86)%\Inno Setup 6\ISCC.exe"
if not exist "%ISCC%" set "ISCC=%ProgramFiles%\Inno Setup 6\ISCC.exe"
if not exist "%ISCC%" (
    echo [错误] 未找到 Inno Setup 6 编译器 ISCC.exe
    echo        请先安装：https://jrsoftware.org/isdl.php
    pause
    exit /b 1
)

REM 使用带 tkinter 的 Python 3.11（默认 python 3.13 无 tkinter，不能用于打包）
set "PY=%LOCALAPPDATA%\Programs\Python311\python.exe"
if not exist "%PY%" set "PY=python"

echo [1/3] 检查依赖...
"%PY%" -c "import PyInstaller, PIL, openpyxl" >nul 2>nul
if errorlevel 1 (
    echo       正在安装 pyinstaller / pillow / openpyxl...
    "%PY%" -m pip install pyinstaller pillow openpyxl
)

echo       清理旧的构建缓存...
if exist "%CD%\build_app\work" rmdir /s /q "%CD%\build_app\work"

echo [2/3] 打包目录版程序...
"%PY%" -m PyInstaller --noconfirm --onedir --windowed ^
    --name "项目管理工作台" ^
    --icon "%CD%\assets\app.ico" ^
    --add-data "%CD%\assets;assets" ^
    --specpath "%CD%\build_app" --distpath "%CD%\dist_app" --workpath "%CD%\build_app\work" ^
    "%CD%\main.py"
if errorlevel 1 goto fail

echo [3/3] 编译安装包...
"%ISCC%" "%CD%\installer\setup.iss"
if errorlevel 1 goto fail

echo.
echo ============================================
echo   完成: dist_setup\ProjectWorkbench-v1.1.14-Setup.exe
echo   目录版（免安装）: dist_app\项目管理工作台\
echo ============================================
pause
exit /b 0

:fail
echo.
echo [失败] 打包过程出错，请查看上方日志
pause
exit /b 1
