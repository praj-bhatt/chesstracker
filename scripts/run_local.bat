@echo off
rem Daily local fetch of the Chess.com puzzle rating.
rem Runs from the laptop because Chess.com blocks GitHub's servers (HTTP 403).
rem Log: %USERPROFILE%\chesstracker.log

cd /d "%~dp0.."
set LOG=%USERPROFILE%\chesstracker.log
echo ===== %date% %time% ===== >> "%LOG%"

git pull --rebase >> "%LOG%" 2>&1 || exit /b 1
python scripts\update_tracker.py >> "%LOG%" 2>&1 || exit /b 1

git add data assets >> "%LOG%" 2>&1
git diff --cached --quiet && exit /b 0
git commit -m "Update Chess.com puzzle rating history (local)" >> "%LOG%" 2>&1
git push >> "%LOG%" 2>&1
