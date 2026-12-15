# @file run_eden.ps1
# @brief 星庭离线样件、UE 5.9 副本制作或独立单人试走，永不接管已打开的编辑器。
param(
    [Parameter(Mandatory=$true)][ValidateSet('Study','Build','Walk','Measure','Wade','Environment','CrownCost','Pond','Detail','Botany','Forest','Diagnose','Shadows','Timing','Pacing','Queue','Route','Game','Residency','WaterCheck','LightCheck','Duel','DuelStill','Lighting','CrownShadows','Ground','Field','PlantUV','Sward','FieldView','Landmarks','Spires','Water','Load','Entry','Inherit','GardenLayer','GardenBake','MeadowPatch','Firs','FirShade','Banks','Foreshore','WildGrass','CrownShade','WaterPlants','LilyShade','Reeds','ReedView','LilyView','FirView')][string]$Mode,
    [switch]$PondMotion,
    [switch]$ShorePan,
    [switch]$ForeshorePan,
    [switch]$InspectBanks,
    [switch]$InspectCaustics,
    [switch]$DuelOpening,
    [switch]$GameDuel,
    [switch]$AsyncEncounter,
    [switch]$DuelApproach,
    [switch]$ShortSlice,
    [switch]$LoadingThread,
    [switch]$EdenProfile,
    [switch]$GradeOnly,
    [switch]$CancelPreload,
    [switch]$TraceOpening,
    [ValidateSet('Idle','Flame')][string]$OpeningLead,
    [switch]$RefreshPondMask,
    [switch]$RefreshCaustics,
    [switch]$RefreshTreeline,
    [switch]$CanopyMotion,
    [switch]$BotanyMotion,
    [switch]$WadeMotion,
    [switch]$SwapChain,
    [switch]$GrassCost,
    [switch]$LeafViews,
    [switch]$DetailViews,
    [switch]$BoundaryTurns,
    [switch]$RefreshBower,
    [ValidateSet('Default','Incremental','Streamed','Soft')][string]$CollectionStudy,
    [switch]$FarOnly,
    [string]$Engine='F:/UE5.9/UE_5.9',
    [string]$Blender='F:/SteamLibrary/steamapps/common/Blender/blender.exe',
    [ValidateRange(-1,65536)][int]$PrecacheKB=-1,
    [ValidateRange(-1,1)][int]$SyncHeader=-1
)
$ErrorActionPreference='Stop'
$root=(Resolve-Path (Join-Path $PSScriptRoot '../../../..')).Path
if ($FarOnly -and $Mode -ne 'FieldView') { throw '最远层标色只适用于 FieldView' }
if ($SwapChain -and $Mode -notin @('Game','LightCheck','Residency','Route','Duel','DuelStill')) { throw '交换链对照只用于独立游戏、试走或临时战斗' }
if ($GrassCost -and ($Mode -ne 'Game' -or $CollectionStudy)) { throw '野草对照只用于独立游戏固定镜位' }
if ($LeafViews -and ($Mode -ne 'Game' -or $GrassCost -or $CollectionStudy)) { throw '神树特写只用于独立游戏固定镜位' }
if ($DetailViews -and ($Mode -ne 'Game' -or $GrassCost -or $LeafViews -or $CollectionStudy)) { throw '远山与神树同镜位对照须单独使用 Game' }
if ($BoundaryTurns -and $Mode -ne 'Residency') { throw '反复跨预载边界只用于独立游戏分区测试' }
if ($Mode -eq 'LightCheck' -and !$SwapChain) { throw '战区角色取景需要原生窗口' }
if ($GradeOnly -and $Mode -ne 'Lighting') { throw '暗部与薄雾单独制作需选 Lighting' }
if ($CollectionStudy -in @('Streamed','Soft') -and $Mode -ne 'Residency') { throw '流送回收对照只用于独立游戏分区测试' }
if ($RefreshBower -and $Mode -ne 'CrownShade') { throw '只在神树材质制作时更新叶簇与静态倒影' }
if ($CollectionStudy -and $Mode -notin @('Game','Route','Residency')) { throw '回收对照仅限独立取景、分区往返及路线试走' }
if ($WadeMotion -and $Mode -ne 'Wade') { throw '涉水录像仅适用于 Wade' }
if ($BotanyMotion -and $Mode -ne 'Botany') { throw '草甸拉远实拍需单独使用 Botany' }
if ($CanopyMotion -and ($Mode -ne 'Route' -or $PondMotion)) { throw '树冠实拍需单独使用 Route' }
if ($PondMotion -and $Mode -notin @('Pond','Route','Forest')) { throw '连续水面读回只适用于 Pond、Route 和 Forest' }
if ($ShorePan -and ($Mode -ne 'Pond' -or $PondMotion)) { throw '池岸横移需单独使用 Pond' }
if ($ForeshorePan -and ($Mode -ne 'Pond' -or $PondMotion -or $ShorePan)) { throw '湿岸录像需单独使用 Pond' }
if ($PrecacheKB -ge 0 -and $Mode -ne 'Entry') { throw '预读量对照仅供 Entry 使用' }
if ($SyncHeader -ge 0 -and $Mode -notin @('Entry','Duel')) { throw '读包头对照仅供 Entry 和 Duel 使用' }
if ($PrecacheKB -gt 0 -and $SyncHeader -ne 0) { throw '测试异步预读量时必须加 -SyncHeader 0' }
if ($InspectBanks -and $Mode -ne 'WaterCheck') { throw '南池交界拆分只用于 WaterCheck' }
if ($InspectCaustics -and ($Mode -ne 'WaterCheck' -or $InspectBanks)) { throw '同帧焦散对照单独使用 WaterCheck' }
if ($Mode -eq 'Study') {
    $out=Join-Path $root ('Saved/Codex/Eden/Study_'+(Get-Date -Format yyyyMMdd_HHmmssfff))
    New-Item -ItemType Directory -Path $out | Out-Null
    $log=Join-Path $out 'study.log'
    Write-Output $out
    & $Blender -b --factory-startup -t 6 --python-exit-code 1 --python (Join-Path $PSScriptRoot 'study_eden_meadow.py') -- $out *> $log
    if ($LASTEXITCODE -ne 0 -or !(Select-String -LiteralPath $log -Pattern 'EDEN_STUDY_OK' -Quiet)) {
        throw "离线样件生成失败，请查看 $log"
    }
    return
}
$project=Join-Path $root 'GGYGO.uproject'
if ((Get-Content -Raw -LiteralPath $project | ConvertFrom-Json).EngineAssociation -ne '5.9') { throw '仅限 5.9 工程' }
$duel=$Mode -in @('Duel','DuelStill')
if ($AsyncEncounter -and !$GameDuel) { throw '遭遇异步对照仅用于独立游戏首战' }
if ($DuelApproach -and (!$GameDuel -or $OpeningLead)) { throw '连续进场需要独立游戏，不能混用分段准备' }
if ($DuelApproach -and $TraceOpening -and !$AsyncEncounter) { throw '连续进场的跟踪只用于过门异步加载' }
if ($ShortSlice -and (!$DuelApproach -or !$AsyncEncounter)) { throw '加载时间片对照只用于连续异步进场' }
if (($LoadingThread -or $EdenProfile) -and !$GameDuel -and $Mode -notin @('Residency','Game','LightCheck')) { throw '加载设置只用于独立游戏进程' }
if ($EdenProfile -and ($LoadingThread -or $CollectionStudy)) { throw '测星庭配置时不能再覆盖加载或回收设置' }
if ($CancelPreload -and !($EdenProfile -and $AsyncEncounter -and $DuelApproach)) { throw '预载取消复验需要星庭配置及过门异步进场' }
if ($GameDuel) {
    if (!$duel -or !$SwapChain) { throw '独立游戏首战需要 Duel 或 DuelStill 与原生窗口' }
    $DuelOpening=$true
}
$measure=$duel -or $Mode -in @('Measure','Wade','Environment','CrownCost','Pond','Detail','Botany','Forest','Diagnose','Shadows','Timing','Pacing','Queue','Route')
$map=Join-Path $root 'Content/Map/Eden/L_Eden.umap'
if ($Mode -eq 'Build' -and (Test-Path -LiteralPath $map)) { throw '星庭地图已经存在，拒绝覆盖' }
if (($measure -or $Mode -in @('Walk','Game','Residency','WaterCheck','LightCheck','Lighting','CrownShadows','Load','Entry','Inherit','GardenLayer','GardenBake','MeadowPatch')) -and !(Test-Path -LiteralPath $map)) { throw '星庭尚未制作' }
if (Test-Path -LiteralPath (Join-Path $Engine '.egstore/.lock')) { throw 'Epic 安装器正在占用引擎' }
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
$opts=@(('"'+$project+'"'),'-unattended','-NoEpicPortal','-NoSplash','-NoLiveCoding','-SCCProvider=None','-notraceserver','-traceautostart=0','-NoSound',
    ('-UserDir="'+$root+'/Saved/Codex/Eden/Session"'),('-AbsLog="'+$log+'"'),'-d3d12',
    '-ini:EditorPerProjectUserSettings:[/Script/UnrealEd.EditorLoadingSavingSettings]:LoadLevelAtStartup=None',
    '-ini:EditorPerProjectUserSettings:[/Script/UnrealEd.EditorLoadingSavingSettings]:bAutoSaveEnable=False')
# 默认使用离屏纹理。交换链实测必须在独立测试桌面上运行。
if (!$SwapChain) { $opts+='-RenderOffScreen' }
if ($GrassCost) { $opts+='-EdenGrassCost' }
if ($LeafViews) { $opts+='-EdenLeafViews' }
if ($DetailViews) { $opts+='-EdenDetailViews' }
if ($BoundaryTurns) { $opts+='-EdenBoundaryTurns' }
if ($CollectionStudy) {
    # 只影响本次 UE 进程。保留自然回收周期，流送对照仍要求有待释放关卡时立即请求回收。
    $opts+=@('-LogCmds="LogGarbage Log"',("-EdenCollection="+$CollectionStudy))
    if ($CollectionStudy -in @('Incremental','Streamed')) {
        $opts+=@('-ini:Engine:[ConsoleVariables]:gc.AllowIncrementalReachability=1',
                 '-ini:Engine:[ConsoleVariables]:gc.IncrementalReachabilityTimeLimit=0.002')
    }
    # Soft 保留默认的引用遍历，只让清理和销毁跨帧完成。
    if ($CollectionStudy -in @('Streamed','Soft')) {
        $opts+='-ini:Engine:[ConsoleVariables]:s.ForceGCAfterLevelStreamedOut=0'
    }
}
if ($WadeMotion) { $opts+='-EdenWadeMotion' }
if ($CanopyMotion) { $opts+='-EdenCanopyMotion' }
if ($BotanyMotion) { $opts+='-EdenBotanyMotion' }
if ($PondMotion) { $opts+='-EdenPondMotion' }
if ($ShorePan) { $opts+='-EdenShorePan' }
if ($ForeshorePan) { $opts+='-EdenForeshorePan' }
if ($OpeningLead) {
    if (!$duel) { throw '开战前材质准备或等帧对照仅用于临时战斗' }
    $DuelOpening=$true
    $opts+=if ($OpeningLead -eq 'Flame') { '-EdenPrepareOpening' } else { '-EdenWaitOpening' }
}
if ($TraceOpening) {
    if (!$duel) { throw '首次交战跟踪仅用于临时战斗' }
    $DuelOpening=$true
    $opts+=@('-EdenTraceOpening','-statnamedevents')
}
if ($DuelOpening) {
    if (!$duel) { throw '只有实战测量可记录首击开销' }
    $opts+='-EdenDuelOpening'
}
if ($RefreshTreeline) {
    if ($Mode -ne 'Water') { throw '只有水面制作可重导林带透光图' }
    $opts+='-EdenRefreshTreeline'
}
if ($RefreshCaustics) {
    if ($Mode -ne 'Water') { throw '焦散图只随水面制作' }
    $opts+='-EdenRefreshCaustics'
}
if ($RefreshPondMask) {
    if ($Mode -ne 'Water') { throw '只有水面制作可重导浮叶和香蒲的距离场' }
    $opts+='-EdenRefreshPondMask'
}
if ($FarOnly) { $opts+='-EdenFarOnly' }
if ($SyncHeader -ge 0) { $opts+=("-ini:Editor:[ConsoleVariables]:cook.SkipAsyncLoaderForCookedData="+$SyncHeader) }
if ($Mode -eq 'Build') {
    $bin=Join-Path $Engine 'Engine/Binaries/Win64/UnrealEditor.exe'
    $opts+=@('-ini:Engine:[ConsoleVariables]:Interchange.FeatureFlags.Import.FBX=0',
        ('-ExecCmds="py '+$PSScriptRoot.Replace('\','/')+'/build_eden.py"'))
    $success='EDEN_MAP_OK'
} elseif ($GameDuel -or $Mode -in @('Game','Residency','WaterCheck','LightCheck')) {
    $bin=Join-Path $Engine 'Engine/Binaries/Win64/UnrealEditor.exe'
    $opts+=@('/Game/Map/Eden/L_Eden','-game','-ResX=1920','-ResY=1080','-windowed','-ForceRes',
        '-csvGpuStats','-NoVSync','-NoScreenMessages',
        ('-ExecutePythonScript="'+$PSScriptRoot.Replace('\','/')+'/game_eden.py"'))
    if ($InspectBanks) { $opts+='-EdenInspectBanks' }
    if ($InspectCaustics) { $opts+='-EdenInspectCaustics' }
    $success=if ($BoundaryTurns){'EDEN_BOUNDARY_OK'}elseif ($Mode -eq 'Residency'){'EDEN_RESIDENCY_OK'}elseif($Mode -eq 'WaterCheck'){'EDEN_POND_CHECK_OK'}else{'EDEN_GAME_VIEWS_OK'}
    if ($GameDuel) { $opts+='-EdenGameDuel'; $success='EDEN_GAME_DUEL_OK' }
    if ($Mode -eq 'LightCheck') { $success='EDEN_SUBJECT_OK' }
    if ($DuelApproach -and $AsyncEncounter) { $opts+='-LogCmds="LogGGYGONiagaraPreparation Verbose"' }
    if ($AsyncEncounter) { $opts+='-EdenAsyncEncounter' }
    if ($CancelPreload) { $opts+='-EdenCancelPreload' }
    if ($DuelApproach) { $opts+='-EdenDuelApproach' }
    if ($ShortSlice) { $opts+='-EdenShortSlice' }
    if ($LoadingThread) { $opts+='-AsyncLoadingThread' }
    if ($EdenProfile) {
        $opts+='-CustomConfig=Eden'
        # 以同一套断言核实配置读回和自然卸载，不额外覆盖回收变量。
        if ($Mode -eq 'Residency') { $opts+=@('-LogCmds="LogGarbage Log"','-EdenCollection=Soft') }
    }
} elseif ($Mode -in @('Load','Entry')) {
    if ($Mode -eq 'Entry') {
        $env:GGYGO_EDEN_PRECACHE_KB=$PrecacheKB
        $env:GGYGO_EDEN_SYNC_HEADER=$SyncHeader
        if ($PrecacheKB -ge 0) { $opts+=("-ini:Engine:[ConsoleVariables]:s.EditorLoadPrecacheSizeKB="+$PrecacheKB) }
    }
    $bin=Join-Path $Engine 'Engine/Binaries/Win64/UnrealEditor.exe'
    $opts+=@('-ResX=1280','-ResY=720',('-ExecCmds="py '+$PSScriptRoot.Replace('\','/')+'/profile_eden_load.py"'))
    $success=if($Mode -eq 'Entry'){'EDEN_ENTRY_OK'}else{'EDEN_LOAD_OK'}
} elseif ($Mode -in @('Ground','Field','WildGrass','CrownShade','PlantUV','Sward','Landmarks','Spires','Water','Firs','FirShade','Reeds','Banks','Foreshore','WaterPlants','LilyShade')) {
    if ($Mode -in @('Reeds','Banks','Foreshore','WaterPlants','Firs','Spires')) { $opts+='-ini:Engine:[ConsoleVariables]:Interchange.FeatureFlags.Import.FBX=0' }
    if ($RefreshBower) { $opts+=@('-EdenRefreshBower','-ini:Engine:[ConsoleVariables]:Interchange.FeatureFlags.Import.FBX=0') }
    $bin=Join-Path $Engine 'Engine/Binaries/Win64/UnrealEditor.exe'
    $opts+=@('-ResX=1280','-ResY=720',('-ExecCmds="py '+$PSScriptRoot.Replace('\','/')+'/apply_eden_meadow.py"'))
    $success=if($Mode -eq 'CrownShade'){'EDEN_CROWN_SHADE_OK'}elseif($Mode -eq 'WildGrass'){'EDEN_WILD_GRADE_OK'}elseif($Mode -eq 'Foreshore'){'EDEN_FORESHORE_OK'}elseif($Mode -eq 'Banks'){'EDEN_BANKS_OK'}elseif($Mode -in @('Firs','FirShade')){'EDEN_FIRS_OK'}elseif($Mode -in @('WaterPlants','LilyShade')){'EDEN_WATERPLANTS_OK'}elseif($Mode -eq 'Reeds'){'EDEN_REEDS_OK'}elseif($Mode -eq 'PlantUV'){'EDEN_PLANT_UV_OK'}elseif($Mode -eq 'Sward'){'EDEN_SWARD_OK'}elseif($Mode -eq 'Field'){'EDEN_FIELD_OK'}elseif($Mode -eq 'Water'){'EDEN_WATER_OK'}elseif($Mode -eq 'Spires'){'EDEN_SPIRES_OK'}elseif($Mode -eq 'Landmarks'){'EDEN_LANDMARKS_OK'}else{'EDEN_GROUND_OK'}
} elseif ($Mode -in @('GardenBake','MeadowPatch')) {
    if ($Mode -eq 'MeadowPatch') { $opts+='-EdenMeadowPatch' }
    $bin=Join-Path $Engine 'Engine/Binaries/Win64/UnrealEditor.exe'
    $opts+=@('-ResX=1280','-ResY=720',('-ExecCmds="py '+$PSScriptRoot.Replace('\','/')+'/bake_eden_ecology.py"'))
    $success='EDEN_BAKE_OK'
} elseif ($Mode -eq 'GardenLayer') {
    $bin=Join-Path $Engine 'Engine/Binaries/Win64/UnrealEditor.exe'
    $opts+=@('-ResX=1280','-ResY=720',('-ExecCmds="py '+$PSScriptRoot.Replace('\','/')+'/eden_streaming.py"'))
    $success='EDEN_LAYER_OK'
} elseif ($Mode -eq 'Inherit') {
    $bin=Join-Path $Engine 'Engine/Binaries/Win64/UnrealEditor.exe'
    $opts+=@('/Game/Map/Eden/L_Eden','-ResX=1280','-ResY=720',
        ('-ExecCmds="py '+$PSScriptRoot.Replace('\','/')+'/eden_level_mode.py"'))
    $success='EDEN_MODE_OK'
} elseif ($Mode -in @('Lighting','CrownShadows')) {
    $bin=Join-Path $Engine 'Engine/Binaries/Win64/UnrealEditor.exe'
    $opts+=@('/Game/Map/Eden/L_Eden','-ResX=1280','-ResY=720',
        ('-ExecCmds="py '+$PSScriptRoot.Replace('\','/')+'/apply_eden_lighting.py"'))
    if ($Mode -eq 'CrownShadows') {
        $opts+='-EdenCrownShadows'
        $success='EDEN_CROWN_SHADOWS_OK'
    } elseif ($GradeOnly) {
        $opts+='-EdenGradeOnly'
        $success='EDEN_GRADE_OK'
    } else { $success='EDEN_LIGHTING_OK' }
} else {
    $bin=Join-Path $Engine 'Engine/Binaries/Win64/UnrealEditor.exe'
    $walkScript='walk_eden.py'
    $desktop=@('-ResX=1536','-ResY=864')
    if ($measure -or $Mode -in @('FieldView','ReedView','LilyView','FirView')) {
        $walkScript=if($duel){'duel_eden.py'}elseif($Mode -eq 'Wade'){'wade_eden.py'}else{'measure_eden.py'}
        # 离屏虚拟桌面要能容纳 1080p 游戏区和浮窗边框。
        $desktop=@('-ResX=2560','-ResY=1440')
        $opts+=@('-csvGpuStats','-NoVSync','-NoScreenMessages')
    }
    $opts+=@('/Game/Map/Eden/L_Eden')+$desktop+@(
        '-ini:EditorPerProjectUserSettings:[/Script/UnrealEd.LevelEditorPlaySettings]:NewWindowWidth=1536',
        '-ini:EditorPerProjectUserSettings:[/Script/UnrealEd.LevelEditorPlaySettings]:NewWindowHeight=864',
        '-ini:EditorPerProjectUserSettings:[/Script/UnrealEd.EditorPerformanceSettings]:bThrottleCPUWhenNotForeground=False',
        '-ini:EditorPerProjectUserSettings:[/Script/UnrealEd.LevelEditorPlaySettings]:LastExecutedPlayModeType=PlayMode_InEditorFloating',
        '-ini:EditorPerProjectUserSettings:[/Script/UnrealEd.LevelEditorPlaySettings]:PlayNetMode=PIE_Standalone',
        '-ini:EditorPerProjectUserSettings:[/Script/UnrealEd.LevelEditorPlaySettings]:PlayNumberOfClients=1',
        ('-ExecCmds="py '+$PSScriptRoot.Replace('\','/')+'/'+$walkScript+'"'))
    $success=if($duel){'EDEN_DUEL_OK'}else{'EDEN_WALK_OK'}
}
$preview=$null
if ($SwapChain) {
    if (!('EdenPreview' -as [type])) { Add-Type -Path (Join-Path $PSScriptRoot 'EdenPreview.cs') }
    $preview=[EdenPreview]::new()
    $opts+='-EdenPrivateDesktop'
    try { $own=$preview.StartEditor($Engine,($opts -join ' '),$root) }
    catch { $preview.Dispose(); throw }
} else {
    $own=Start-Process -FilePath $bin -ArgumentList $opts -WorkingDirectory $root -WindowStyle Hidden -PassThru
}
Write-Output "UE PID $($own.Id) $log"
if ($Mode -eq 'Entry') {
    $memoryLog=Join-Path $out 'process.log'
    Set-Content -LiteralPath $memoryLog -Encoding utf8 -Value 'UTC WorkingSetMiB PeakWorkingSetMiB PrivateMiB'
    while (!$own.WaitForExit(250)) {
        $own.Refresh()
        if ($own.HasExited) { break }
        $sample='{0:o} {1:F1} {2:F1} {3:F1}' -f [DateTime]::UtcNow,
            ($own.WorkingSet64/1MB),($own.PeakWorkingSet64/1MB),($own.PrivateMemorySize64/1MB)
        Add-Content -LiteralPath $memoryLog -Encoding utf8 -Value $sample
    }
}
if ($measure -or $Mode -in @('Game','Residency')) {
    # 只采本次编辑器 PID 的图形内存。带 UTC 时间，便于与 UE 日志按时段对齐。
    $counters=@()
    try {
        $gpu=[System.Diagnostics.PerformanceCounterCategory]::new('GPU Process Memory')
        $memoryLog=Join-Path $out 'gpu_memory.log'
        while (!$own.WaitForExit(1000)) {
            if (!$counters.Count) {
                $counters=@(foreach ($item in $gpu.GetInstanceNames()) {
                    if ($item -like "pid_$($own.Id)_*") {
                        [System.Diagnostics.PerformanceCounter]::new($gpu.CategoryName,'Dedicated Usage',$item)
                    }
                })
            }
            if ($counters.Count) {
                $bytes=0L
                foreach ($counter in $counters) {$bytes+=$counter.RawValue}
                Add-Content -LiteralPath $memoryLog -Encoding utf8 -Value "$([DateTime]::UtcNow.ToString('o')) $bytes"
            }
        }
    } catch {
        Write-Warning "GPU 进程计数器不可读，本轮显存记录可能不完整。$($_.Exception.Message)"
    } finally {
        foreach ($counter in $counters) { $counter.Dispose() }
    }
}
$own.WaitForExit()
if ($preview) { $preview.Dispose() }
if ($own.ExitCode -ne 0 -or !(Select-String -LiteralPath $log -SimpleMatch $success -Quiet)) { throw "未通过，查看 $log" }
if (($LoadingThread -or $EdenProfile) -and !(Select-String -LiteralPath $log -SimpleMatch 'AsyncLoading2 - Created: Async Loading Thread: true,' -Quiet)) {
    throw "独立加载线程未生效，查看 $log"
}
# 编辑器会临时修补用途，独立游戏则可能回退到默认材质。两种都不能作为正式材质通过。
$usageIssue='M_Eden_.*(needed to set usage flag|missing usage flag|Default Material will be used)|Failed to compile Material .*M_Eden_'
if (Select-String -LiteralPath $log -Pattern $usageIssue -Quiet) { throw "星庭材质用途缺失或编译失败，查看 $log" }
if ($Mode -in @('Residency','WaterCheck','LightCheck') -and (Select-String -LiteralPath $log -SimpleMatch ': Error:' -Quiet)) {
    throw "驻留已测完，运行或退出仍有错误，查看 $log"
}
if ($Mode -in @('FieldView','ReedView','LilyView','FirView') -and !(Select-String -LiteralPath $log -SimpleMatch 'EDEN_FIELD_VIEW_OK' -Quiet)) {
    throw "植被材质标色未完成，查看 $log"
}
if ($BotanyMotion -and !(Select-String -LiteralPath $log -SimpleMatch 'EDEN_BOTANY_MOTION_OK' -Quiet)) {
    throw "草甸拉远实拍未完成，查看 $log"
}
if ($CanopyMotion -and !(Select-String -LiteralPath $log -SimpleMatch 'EDEN_CANOPY_MOTION_OK' -Quiet)) {
    throw "树冠连续读回未完成，查看 $log"
}
if ($ShorePan -and !(Select-String -LiteralPath $log -SimpleMatch 'EDEN_SHORE_MOTION_OK' -Quiet)) {
    throw "池岸横移未完成，查看 $log"
}
if ($ForeshorePan -and !(Select-String -LiteralPath $log -SimpleMatch 'EDEN_FORESHORE_MOTION_OK' -Quiet)) {
    throw "湿岸录像未完成，查看 $log"
}
if ($PondMotion -and !(Select-String -LiteralPath $log -SimpleMatch 'EDEN_POND_MOTION_OK' -Quiet)) {
    throw "水面连续读回未完成，查看 $log"
}
if ($measure -or $Mode -in @('Game','FieldView','ReedView','LilyView','FirView')) {
    & python -B (Join-Path $PSScriptRoot 'eden_capture.py') $out
    if ($LASTEXITCODE -ne 0) { throw "性能样本核对失败，查看 $log" }
}
Write-Output "$success $log"
