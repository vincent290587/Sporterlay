@echo off
rem Windows: runs bare_trees.py in the Unreal editor Sporterlay finds. Close the world first.
rem "bare_trees.bat undo" puts the original models back.
setlocal
cd /d "%~dp0..\..\.."
if /i "%~1"=="undo" set BARE_UNDO=1
set "UE="
for /f "usebackq delims=" %%p in (`.venv\Scripts\python -c "from sporterlay.world import find_unreal; print(find_unreal('') or '')"`) do set "UE=%%p"
if not defined UE (
    echo No Unreal editor found. Has Sporterlay been started from this folder with run.bat once?
    pause
    exit /b 1
)
echo Using %UE%
echo Swapping the leafless trees' models. The window stays quiet; this can take some minutes...
"%UE%" "%CD%\world\unreal\SporterlayWorld\SporterlayWorld.uproject" -ExecutePythonScript="%CD%\world\unreal\tools\bare_trees.py" -RenderOffscreen -unattended -nosplash -nosound -abslog="%CD%\world\unreal\SporterlayWorld\Saved\Logs\bare_trees.log"
echo.
findstr /c:"[bare]" /c:"no voxels" "world\unreal\SporterlayWorld\Saved\Logs\bare_trees.log"
if errorlevel 1 echo The script did not run: see world\unreal\SporterlayWorld\Saved\Logs\bare_trees.log
pause
