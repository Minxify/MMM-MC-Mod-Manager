@echo off
:: Windows EXE Builder for MC Mod Manager
:: Place this .bat file in the folder containing main.py
:: Run on Windows with: cscript //Nologo build_windows_exe.bat

echo Building MC Mod Manager Windows EXE...
echo.

:: Navigate to directory containing main.py
:: Change this path if main.py is in a subdirectory
cd /d "%~dp0"

echo Current directory: %cd%
echo.

:: Step 1: Install Node.js and pkg if not already installed
echo Checking for pkg...
where pkg >nul 2>&1
if %errorlevel% neq 0 (
    echo pkg not found - installing...
    npm install -g pkg@latest 2>&1
    if %errorlevel% neq 0 (
        echo.
        echo ERROR: Could not install pkg automatically.
        echo Please install Node.js and npm first, then run: npm install -g pkg
        pause
        exit /b 1
    )
)
echo pkg found/installation complete.
echo.

:: Step 2: Build Windows EXE with pkg
echo Building Windows EXE (node18-win-x64)...
echo This may take 2-5 minutes...
pkg --target node18-win-x64 --out mc-mod-manager-prototype main.py 2>&1
set build_result=%errorlevel%
echo.
echo Build completed with exit code: %build_result%

:: Step 3: Results
if %build_result% equ 0 (
    echo.
    echo SUCCESS! Windows EXE created.
    echo.
    echo Output file: mc-mod-manager-prototype.exe
    echo Location: %cd%\mc-mod-manager-prototype.exe
    echo.
    echo You can now distribute this Windows executable.
    pause
) else (
    echo.
    echo Build had issues - see output above for details.
    echo The EXE may still be partially created.
    echo.
    pause
)
