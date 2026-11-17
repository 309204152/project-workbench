@echo off
chcp 65001 >nul
setlocal
cd /d "%~dp0"

echo ============================================
echo   项目管理工作台 - 打包脚本
echo ============================================
echo.

where python >nul 2>nul
if errorlevel 1 (
    echo [错误] 未找到 python，请先安装 Python 3.11 并加入 PATH
    pause
    exit /b 1
)

echo [1/3] 检查依赖...
python -c "import PyInstaller, PIL, openpyxl" >nul 2>nul
if errorlevel 1 (
    echo      正在安装 pyinstaller / pillow / openpyxl...
    python -m pip install pyinstaller pillow openpyxl
)

echo [2/3] 生成图标...
if not exist "assets\app.ico" python scripts\make_icon.py

echo [3/3] 开始打包...
python -m PyInstaller --noconfirm --onefile --windowed ^
    --name "项目管理工作台" ^
    --icon "%CD%\assets\app.ico" ^
    --add-data "%CD%\assets;assets" ^
    --distpath "%CD%\dist" --workpath "%CD%\build\work" --specpath "%CD%\build" ^
    "%CD%\main.py"

if errorlevel 1 (
    echo.
    echo [失败] 打包过程出错，请查看上方日志
    pause
    exit /b 1
)

echo.
echo ============================================
echo   打包完成: dist\项目管理工作台.exe
echo ============================================
pause
