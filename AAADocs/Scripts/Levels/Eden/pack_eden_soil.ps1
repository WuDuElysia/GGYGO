# @file pack_eden_soil.ps1
# @brief 用原始数据通道打包地表纹理。仅处理约定的四套 CC0 素材，输出到星庭现有的导入目录。
# 在 Windows 上用 pwsh 运行。输入目录保留 Poly Haven 的文件名，颜色图不转码。
param([string]$Source = "$PSScriptRoot/../../../../Saved/Codex/Eden/SoilSource")

$ErrorActionPreference = 'Stop'
Add-Type -AssemblyName PresentationCore
Add-Type -TypeDefinition @'
using System;
public static class EdenSoilChannels
{
    // WIC 的 RGB48 为小端，RGB8 解码得到 BGR24。遮蔽、粗糙度和高度均按数值读取，禁止伽马转换。
    public static byte[] Pack(byte[] input, bool wide, byte[] height)
    {
        int count = input.Length / (wide ? 6 : 3);
        if (height != null && height.Length != 2 * count)
            throw new InvalidOperationException("输入分辨率不一致");
        var result = new byte[count * 3];
        for (int i = 0; i < count; ++i)
        {
            int k = i * 3;
            result[k] = wide ? input[2*k+1] : input[k+2];
            result[k+1] = wide ? input[2*k+3] : input[k+1];
            result[k+2] = height != null ? height[2*i+1] : wide ? input[2*k+5] : input[k];
        }
        return result;
    }
}
'@

function Read-EdenSoilData([string]$Path, [int]$Size, [string[]]$Formats) {
    $file = [IO.File]::OpenRead($Path)
    try {
        $flags = [Windows.Media.Imaging.BitmapCreateOptions]::PreservePixelFormat -bor
                 [Windows.Media.Imaging.BitmapCreateOptions]::IgnoreColorProfile
        $frame = [Windows.Media.Imaging.BitmapDecoder]::Create(
            $file, $flags, [Windows.Media.Imaging.BitmapCacheOption]::None).Frames[0]
        $fmt = $frame.Format.ToString()
        if ($frame.PixelWidth -ne $Size -or $frame.PixelHeight -ne $Size -or $fmt -notin $Formats) {
            throw "通道格式或尺寸不符 $Path $fmt"
        }
        $stride = [int]($Size * $frame.Format.BitsPerPixel / 8)
        $data = [byte[]]::new($stride * $Size)
        $frame.CopyPixels($data, $stride, 0)
        return @{ Data = $data; Wide = $fmt -eq 'Rgb48' }
    }
    finally { $file.Dispose() }
}

function Write-EdenSoilData([string]$Path, [int]$Size, [byte[]]$Data) {
    $bitmap = [Windows.Media.Imaging.BitmapSource]::Create(
        $Size, $Size, 96, 96, [Windows.Media.PixelFormats]::Rgb24, $null, $Data, 3 * $Size)
    $png = [Windows.Media.Imaging.PngBitmapEncoder]::new()
    $png.Frames.Add([Windows.Media.Imaging.BitmapFrame]::Create($bitmap))
    $file = [IO.File]::Create($Path)
    try { $png.Save($file) }
    finally { $file.Dispose() }
}

$destination = [IO.Directory]::CreateDirectory("$PSScriptRoot/../../../../Saved/Codex/Eden/FBX").FullName
$layers = [ordered]@{
    Loam = 'forest_ground_04'
    Shingle = 'brown_mud_rocks_01'
    Petals = 'flower_scattered_dirt'
    Sod = 'leafy_grass'
}
foreach ($name in $layers.Keys) {
    $prefix = Join-Path $Source $layers[$name]
    $out = Join-Path $destination "T_Eden$name"
    $size = if ($name -eq 'Loam') { 4096 } else { 2048 }
    $suffix = "$($size / 1024)k"
    $arm = Read-EdenSoilData "$($prefix)_arm_$suffix.png" $size 'Bgr24','Rgb48'
    $height = Read-EdenSoilData "$($prefix)_disp_$suffix.png" $size 'Gray16'
    Write-EdenSoilData "$($out)_ARH.png" $size ([EdenSoilChannels]::Pack($arm.Data, $arm.Wide, $height.Data))
    # BC5 在采样时重建法线的 Z 分量。源文件已有 DirectX 方向，导入时无需再反转绿色通道。
    $normal = Read-EdenSoilData "$($prefix)_nor_dx_$suffix.png" $size 'Bgr24','Rgb48'
    Write-EdenSoilData "$($out)_N.png" $size ([EdenSoilChannels]::Pack($normal.Data, $normal.Wide, $null))
    Copy-Item -LiteralPath "$($prefix)_diff_$suffix.jpg" -Destination "$($out)_BC.jpg"
    Write-Output "EDEN_SOIL $name $size"
}
