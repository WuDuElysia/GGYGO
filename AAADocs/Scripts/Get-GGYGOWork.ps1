# 从脚本所在工程读取看板。-Live 只观察当前主机，不授权启动、写包或结束进程。
[CmdletBinding()]
param(
    [Parameter(Position = 0)]
    [ValidateNotNullOrEmpty()]
    [string]$Name,
    [switch]$Live
)

$ErrorActionPreference = 'Stop'
$root = (Get-Item -LiteralPath $PSScriptRoot).Parent.Parent.FullName
$board = Join-Path $root 'AAADocs/Coordination/Board.md'
$lines = Get-Content -LiteralPath $board -Encoding UTF8
$start = [Array]::IndexOf($lines, '## 需求')
$end = [Array]::IndexOf($lines, '## 占用表')
if ($start -lt 0 -or $end -le $start -or $lines -notcontains '| 负责人 | 需求 | 占用内容 | 开始时间 |') {
    throw "看板缺少需求或占用表，请检查 $board"
}

"工程 $root"
if ($Name) {
    $query = $Name.Trim()
    if (-not $query) { throw '请输入有效需求名。' }
    # 只匹配需求名称，避免负责人、状态和链接里的同名词误命中。
    $titles = [ordered]@{}
    foreach ($line in $lines[$start..($end - 1)]) {
        if ($line -match '^\| ([^|]+?) \|') {
            $title = $Matches[1].Trim()
            if ($title -eq '需求' -or $title -match '^-+$') { continue }
            if ($title.IndexOf($query, [StringComparison]::OrdinalIgnoreCase) -ge 0) {
                $titles.Add($title, $line)
            }
        }
    }
    if ($titles.Contains($query)) { $titles[$query] }
    elseif ($titles.Count -eq 1) { $titles[0] }
    elseif ($titles.Count -eq 0) { throw "本工程未找到需求「$query」。请核对工程与名称。" }
    else {
        $examples = $titles.Keys | Select-Object -First 5
        throw "匹配 $($titles.Count) 项，请细化需求名。候选包括 $($examples -join '、')"
    }
}

# 其他需求也可能占用目标资源，保留原始占用行。
$lines[$end..($lines.Count - 1)] | Where-Object { $_ -match '^\| ' -and $_ -notmatch '^\| ---' }
if (-not $Live) { return }

$os = Get-CimInstance -ClassName Win32_OperatingSystem -Property FreePhysicalMemory
if ($null -eq $os.FreePhysicalMemory) { throw '未能读取可用物理内存。' }
# CIM 返回 KiB，换算为 GiB。
'当前可用物理内存 {0:N2} GiB' -f ($os.FreePhysicalMemory / 1MB)
$filter = "Name LIKE 'UnrealEditor%' OR Name = 'UnrealBuildTool.exe' OR Name = 'dotnet.exe' OR Name = 'LiveCodingConsole.exe'"
$processes = Get-CimInstance -ClassName Win32_Process -Filter $filter -Property Name,ProcessId,CommandLine
'主机 UE 和构建进程（归属需核实）'
$projectPath = $root.Replace('\', '/') + '/'
foreach ($process in $processes) {
    $command = $process.CommandLine -replace '\\', '/'
    $app = $process.Name
    if ($app -eq 'dotnet.exe' -and $command) {
        if ($command -notmatch 'UnrealBuildTool\.dll') { continue }
        $app = 'dotnet / UBT'
    }
    # 不打印原始命令行，只显示本工程标记和我方日志相对位置。
    $source = '未定位到本工程'
    if ($command -and $command.IndexOf($projectPath, [StringComparison]::OrdinalIgnoreCase) -ge 0) {
        $source = '本工程'
        if ($command -match 'Saved/Codex/([^"\s]+\.log)\b') { $source += ' ' + $Matches[1] }
    }
    "$($process.ProcessId)  $app  $source"
}
