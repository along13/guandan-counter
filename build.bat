@echo off
chcp 65001 >nul
cd /d %~dp0
call conda activate poker
python -s -m PyInstaller --noconfirm 掼蛋记牌器.spec
echo.
echo 打包完成：dist\掼蛋记牌器.exe
pause
