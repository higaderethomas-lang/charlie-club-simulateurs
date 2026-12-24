@echo off
rem Double-cliquez sur ce fichier pour lancer les calculateurs (Windows).
chcp 65001 >nul
cd /d "%~dp0"

where node >nul 2>nul
if errorlevel 1 goto sansnode
node -e "process.exit(Number(process.versions.node.split('.')[0]) < 20 ? 1 : 0)"
if errorlevel 1 goto sansnode

node lancer.mjs %*
if errorlevel 1 pause
exit /b

:sansnode
echo.
echo Il manque Node.js, version 20 ou plus recente.
echo Telechargez la version LTS sur https://nodejs.org/fr/download et installez-la.
echo Relancez ensuite ce fichier.
start "" "https://nodejs.org/fr/download"
pause
exit /b 1
