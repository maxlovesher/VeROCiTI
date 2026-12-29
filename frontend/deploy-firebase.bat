@echo off
title VeROCiTI - Firebase Hosting Deployer
color 0a
echo ================================================================
echo            VEROCITI - DEPLOY TO FIREBASE HOSTING
echo ================================================================
echo.

if exist "%~dp0frontend\package.json" (
    cd /d "%~dp0frontend"
) else (
    cd /d "%~dp0"
)

echo [1/3] Building latest production code...
rem Firebase serves the dashboard without a backend, so this build has no sign-in screen.
set VITE_STATIC_DEMO=1
call npm run build

echo.
echo [2/3] Connecting to Firebase account...
echo A browser window will open. Click "Allow" with your Google account
echo (the one you have open in Chrome with "VeROCiTI").
echo.
call firebase login --reauth

echo.
echo [3/3] Deploying files to https://your-firebase-project.web.app ...
call firebase deploy --only hosting

echo.
echo ================================================================
echo   DEPLOYMENT FINISHED!
echo   Open: https://your-firebase-project.web.app
echo ================================================================
echo.
pause
