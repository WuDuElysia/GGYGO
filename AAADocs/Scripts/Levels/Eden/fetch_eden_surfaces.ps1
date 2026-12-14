# @file fetch_eden_surfaces.ps1
# @brief 在星庭的 FBX 源目录补齐两套 Poly Haven CC0 扫描。保留已有同名文件，不下载可执行内容。
param([string]$Directory = "$PSScriptRoot/../../../../Saved/Codex/Eden/FBX")

$ErrorActionPreference = 'Stop'
[void][IO.Directory]::CreateDirectory($Directory)
$headers = @{ 'User-Agent' = 'GGYGO-Eden-level-art/1.0' }
foreach ($pair in @(@('Willow', 'bark_willow'), @('Gneiss', 'rock_face_03'))) {
    $name, $id = $pair
    $source = Invoke-RestMethod -Uri "https://api.polyhaven.com/files/$id" -Headers $headers -TimeoutSec 30
    foreach ($slot in @(@('BC', 'Diffuse', 'jpg'), @('N', 'nor_dx', 'png'), @('ARM', 'arm', 'png'))) {
        $suffix, $channel, $ext = $slot
        $item = $source.$channel.'2k'.$ext
        $path = Join-Path $Directory "T_Eden${name}_$suffix.$ext"
        if (!$item.url.StartsWith("https://dl.polyhaven.org/file/ph-assets/Textures/$ext/2k/$id/")) {
            throw "意外的纹理来源 $id $channel"
        }
        if (!(Test-Path -LiteralPath $path)) {
            $temp = $path + '.download'
            if (Test-Path -LiteralPath $temp) { throw "先核实未完成的下载 $temp" }
            Invoke-WebRequest -Uri $item.url -OutFile $temp -TimeoutSec 120 -MaximumRetryCount 2
            if ((Get-Item -LiteralPath $temp).Length -ne $item.size) { throw "纹理下载不完整 $temp" }
            Move-Item -LiteralPath $temp -Destination $path
        }
        if ((Get-Item -LiteralPath $path).Length -ne $item.size) { throw "现有纹理与来源大小不同 $path" }
        Write-Output "$name $suffix $($item.size)"
    }
}
