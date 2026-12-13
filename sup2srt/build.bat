@echo off
rem ============================================================
rem  sup2srt 一键构建脚本 (Windows x64)
rem  依赖: Python 3.10+ 与下方固定版本的虚拟环境
rem  产出: dist\sup2srt.exe (CLI) 与 dist\sup2srt-gui.exe (图形界面)
rem ============================================================
setlocal
cd /d "%~dp0"

if not exist .venv (
    echo [1/4] 创建虚拟环境...
    python -m venv .venv || goto :err
)

echo [2/4] 安装依赖 (paddlepaddle 必须为 3.2.2, 3.3.x 在 CPU 上有已知崩溃)...
.venv\Scripts\python.exe -m pip install --upgrade pip >nul
.venv\Scripts\python.exe -m pip install -r requirements.txt || goto :err

echo [3/4] 准备离线模型 (models/)...
if not exist models\PP-OCRv5_mobile_det\inference.pdmodel (
    .venv\Scripts\python.exe tools\fetch_models.py || goto :err
)

echo [4/4] PyInstaller 打包...
.venv\Scripts\python.exe -m PyInstaller sup2srt.spec --noconfirm || goto :err

echo.
echo 构建完成:
echo   dist\sup2srt.exe      命令行: sup2srt.exe 文件.sup [文件2.sup ...] [-o 输出]
echo   dist\sup2srt-gui.exe  双击打开图形界面
exit /b 0

:err
echo 构建失败, 请查看上方报错。
exit /b 1