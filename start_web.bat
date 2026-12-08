@echo off
chcp 65001 >nul
echo =========================================================
echo   PHAN MEM QUAN LY KY THUAT LUOI DIEN - DIEN LUC BINH LUC
echo =========================================================
echo Dang khoi dong may chu web cuc bo tai http://localhost:8088 ...
start "" http://localhost:8088
python -m http.server 8088
pause
