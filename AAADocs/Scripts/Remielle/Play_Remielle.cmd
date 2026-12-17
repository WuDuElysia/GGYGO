@echo off
setlocal
set "Editor=F:\UE5.9\UE_5.9\Engine\Binaries\Win64\UnrealEditor.exe"
if not exist "%Editor%" exit /b 2
for %%i in ("%~dp0..\..\..\GGYGO.uproject") do set "Project=%%~fi"
if not exist "%Project%" exit /b 3
start "Remielle" "%Editor%" "%Project%" "/Game/Map/L_Movement_Test?game=/Game/Characters/Player/Remielle/BP_RemielleGameMode.BP_RemielleGameMode_C" -game -d3d12 -windowed -ResX=1600 -ResY=900 -NoLiveCoding -nosplash
