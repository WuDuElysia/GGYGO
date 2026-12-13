# @file run_eden.ps1
# @brief 仅用于获准后的 UE 5.9 副本制作或独立单人试走，永不接管已打开的编辑器。
param(
    [Parameter(Mandatory=$true)][ValidateSet('Build','Walk')][string]$Mode,
    [string]$Engine='F:/UE5.9/UE_5.9'
)
$ErrorActionPreference='Stop'
$root=(Resolve-Path (Join-Path $PSScriptRoot '../../../..')).Path
$project=Join-Path $root 'GGYGO.uproject'
if ((Get-Content -Raw -LiteralPath $project | ConvertFrom-Json).EngineAssociation -ne '5.9') { throw '仅限 5.9 工程' }
$map=Join-Path $root 'Content/Map/Eden/L_Eden.umap'
if ($Mode -eq 'Build' -and (Test-Path -LiteralPath $map)) { throw '星庭地图已经存在，拒绝覆盖' }
if ($Mode -eq 'Walk' -and !(Test-Path -LiteralPath $map)) { throw '星庭尚未制作' }
$busy=Get-CimInstance -ClassName Win32_Process -Filter "Name LIKE 'UnrealEditor%' OR Name LIKE 'GGYGO%' OR Name LIKE 'UnrealBuildTool%' OR Name LIKE 'UnrealHeaderTool%' OR Name LIKE 'LiveCodingConsole%' OR Name LIKE 'ShaderCompileWorker%' OR Name='dotnet.exe'" |
    Where-Object { $_.Name -ne 'dotnet.exe' -or $_.CommandLine -match 'UnrealBuildTool|UnrealHeaderTool' }
if ($busy) { throw "当前 UE 或构建正在占用，保持原进程 $($busy.ProcessId -join ', ')" }
$free=(Get-CimInstance -ClassName Win32_OperatingSystem).FreePhysicalMemory/1MB
Write-Output ('临启动可用物理内存 {0:N2} GiB' -f $free)
if ($free -lt 8) { throw '暂缓启动，物理内存不足。' }
$out=Join-Path $root ('Saved/Codex/Eden/'+$Mode+'_'+(Get-Date -Format yyyyMMdd_HHmmssfff))
New-Item -ItemType Directory -Path $out | Out-Null
$env:GGYGO_EDEN_OUTPUT=$out
$log=Join-Path $out 'editor.log'
$opts=@(('"'+$project+'"'),'-unattended','-NoSplash','-NoLiveCoding','-SCCProvider=None','-notraceserver','-traceautostart=0','-NoSound',
    ('-UserDir="'+$root+'/Saved/Codex/Eden/Session"'),('-AbsLog="'+$log+'"'),'-d3d12','-RenderOffScreen',
    '-ini:EditorPerProjectUserSettings:[/Script/UnrealEd.EditorLoadingSavingSettings]:LoadLevelAtStartup=None',
    '-ini:EditorPerProjectUserSettings:[/Script/UnrealEd.EditorLoadingSavingSettings]:bAutoSaveEnable=False')
if ($Mode -eq 'Build') {
    $bin=Join-Path $Engine 'Engine/Binaries/Win64/UnrealEditor.exe'
    $opts+=@('-ini:Engine:[ConsoleVariables]:Interchange.FeatureFlags.Import.FBX=0',
        ('-ExecCmds="py '+$PSScriptRoot.Replace('\','/')+'/build_eden.py"'))
    $success='EDEN_MAP_OK'
} else {
    $bin=Join-Path $Engine 'Engine/Binaries/Win64/UnrealEditor.exe'
    $opts+=@('/Game/Map/Eden/L_Eden','-ResX=1536','-ResY=864',
        '-ini:EditorPerProjectUserSettings:[/Script/UnrealEd.LevelEditorPlaySettings]:NewWindowWidth=1536',
        '-ini:EditorPerProjectUserSettings:[/Script/UnrealEd.LevelEditorPlaySettings]:NewWindowHeight=864',
        '-ini:EditorPerProjectUserSettings:[/Script/UnrealEd.EditorPerformanceSettings]:bThrottleCPUWhenNotForeground=False',
        '-ini:EditorPerProjectUserSettings:[/Script/UnrealEd.LevelEditorPlaySettings]:LastExecutedPlayModeType=PlayMode_InEditorFloating',
        '-ini:EditorPerProjectUserSettings:[/Script/UnrealEd.LevelEditorPlaySettings]:PlayNetMode=PIE_Standalone',
        '-ini:EditorPerProjectUserSettings:[/Script/UnrealEd.LevelEditorPlaySettings]:PlayNumberOfClients=1',
        ('-ExecCmds="py '+$PSScriptRoot.Replace('\','/')+'/walk_eden.py"'))
    $success='EDEN_WALK_OK'
}
$own=Start-Process -FilePath $bin -ArgumentList $opts -WorkingDirectory $root -WindowStyle Hidden -PassThru
Write-Output "UE PID $($own.Id) $log"
$own.WaitForExit()
if ($own.ExitCode -ne 0 -or !(Select-String -LiteralPath $log -SimpleMatch $success -Quiet)) { throw "未通过，查看 $log" }
Write-Output "$success $log"
