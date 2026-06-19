@echo off
setlocal enabledelayedexpansion
chcp 65001 >nul
cd /d "%~dp0"

set "DIR="

if not "%~1"=="" (
    set "DIR=%~1"
    goto MENU
)

:ASK
echo.
echo  Drag mods folder here, or type path:
echo.
set /p "DIR= Path: "
if "!DIR!"=="" (
    echo No path entered.
    pause
    exit /b
)
goto MENU

:MENU
cls
echo.
echo  ========================================
echo    mcctl - MC Server Mod Manager
echo  ========================================
echo.
echo  Folder: !DIR!
echo.
echo   1. Scan
echo   2. List mods
echo   3. Check updates
echo   4. Export report (MD)
echo   5. Register mod
echo   6. Register all
echo   7. Install mod
echo   8. Update mod (single)
echo   9. Update all mods
echo  10. Remove mod
echo  11. Rollback mod
echo  12. List backups
echo  13. Crash list
echo  14. Crash analyze
echo  15. Change folder
echo   0. Quit
echo.
set /p "CHOICE= Pick: "

if "!CHOICE!"=="1" goto SCAN
if "!CHOICE!"=="2" goto LIST
if "!CHOICE!"=="3" goto CHECKUPDATE
if "!CHOICE!"=="4" goto REPORT
if "!CHOICE!"=="5" goto REGONE
if "!CHOICE!"=="6" goto REGALL
if "!CHOICE!"=="7" goto INSTALL
if "!CHOICE!"=="8" goto UPDATEONE
if "!CHOICE!"=="9" goto UPDATEALL
if "!CHOICE!"=="10" goto REMOVE
if "!CHOICE!"=="11" goto ROLLBACK
if "!CHOICE!"=="12" goto BACKUPS
if "!CHOICE!"=="13" goto CRASHLIST
if "!CHOICE!"=="14" goto CRASHANALYZE
if "!CHOICE!"=="15" goto CHANGEDIR
if "!CHOICE!"=="0" goto END
goto MENU

:SCAN
echo.
echo Scanning...
python -m mcctl.cli scan "!DIR!"
echo.
pause
goto MENU

:LIST
echo.
echo Listing mods...
python -m mcctl.cli mod list "!DIR!"
echo.
pause
goto MENU

:CHECKUPDATE
echo.
echo Checking updates (1-2 min)...
python -m mcctl.cli mod check-update "!DIR!"
echo.
pause
goto MENU

:REPORT
echo.
echo Generating update report (1-2 min)...
python -m mcctl.cli mod report "!DIR!"
echo.
pause
goto MENU

:REGONE
echo.
set /p "MODNAME= Mod name (or part of filename): "
if "!MODNAME!"=="" goto MENU
echo Registering...
python -m mcctl.cli mod register "!DIR!" "!MODNAME!"
echo.
pause
goto MENU

:REGALL
echo.
echo Registering all unregistered jars...
python -m mcctl.cli mod register "!DIR!"
echo.
pause
goto MENU

:INSTALL
echo.
set /p "MODNAME= Mod name: "
if "!MODNAME!"=="" goto MENU
echo Installing...
python -m mcctl.cli mod install "!DIR!" "!MODNAME!"
echo.
pause
goto MENU

:UPDATEONE
echo.
set /p "MODNAME= Mod name: "
if "!MODNAME!"=="" goto MENU
echo Updating...
python -m mcctl.cli mod update "!DIR!" "!MODNAME!"
echo.
pause
goto MENU

:UPDATEALL
echo.
echo Updating all mods (may take several min)...
python -m mcctl.cli mod update "!DIR!"
echo.
pause
goto MENU

:REMOVE
echo.
set /p "MODNAME= Mod name: "
if "!MODNAME!"=="" goto MENU
echo Removing...
python -m mcctl.cli mod remove "!DIR!" "!MODNAME!"
echo.
pause
goto MENU

:ROLLBACK
echo.
set /p "MODNAME= Mod name: "
if "!MODNAME!"=="" goto MENU
set /p "VERSION= Version (blank=latest backup): "
if "!VERSION!"=="" (
    python -m mcctl.cli mod rollback "!DIR!" "!MODNAME!"
) else (
    python -m mcctl.cli mod rollback "!DIR!" "!MODNAME!" "!VERSION!"
)
echo.
pause
goto MENU

:BACKUPS
echo.
echo Listing backups...
python -m mcctl.cli mod backups "!DIR!"
echo.
pause
goto MENU

:CRASHLIST
echo.
echo Listing crashes...
python -m mcctl.cli crash list "!DIR!"
echo.
pause
goto MENU

:CRASHANALYZE
echo.
echo Analyzing crash...
python -m mcctl.cli crash analyze "!DIR!"
echo.
pause
goto MENU

:CHANGEDIR
echo.
set /p "NEWDIR= New path (drag folder): "
if not "!NEWDIR!"=="" set "DIR=!NEWDIR!"
goto MENU

:END
endlocal