# volumes.ps1 - machine-cleaner 卷抽象层（只读）
# 全盘化的唯一口径来源：哪些卷算"本机磁盘"、每卷的隔离区在哪、哪些后缀永不可碰。
# 被 clean.ps1 / analyze.ps1 / scan-volume.ps1 dot-source。
# 设计依据：Win32_LogicalDisk DriveType=3 才是本机固定盘；可移动盘与网络盘不自动清。

function Get-CleanerVolumeConfig {
    $root = Get-SkillRoot
    $cfg = Join-Path $root 'safety\volumes.json'
    if (Test-Path -LiteralPath $cfg) {
        try { return (Get-Content -LiteralPath $cfg -Raw -Encoding UTF8 | ConvertFrom-Json) } catch { }
    }
    return $null
}

function Get-CleanerVolumes {
    <#
    返回本机已登记的固定本地卷。默认只含 DriveType=3（本地磁盘）。
    volumes.json 的 exclude 可摘除某卷；include 非空时只保留列出的卷。
    每个对象：Letter / Root / Label / FileSystem / SizeGB / FreeGB / QuarantineRoot
    #>
    param([switch]$IncludeRemovable)
    $cfg = Get-CleanerVolumeConfig
    $include = @()
    $exclude = @()
    $qmap = @{}
    if ($cfg) {
        if ($cfg.include) { $include = @($cfg.include | ForEach-Object { ([string]$_).ToUpper() }) }
        if ($cfg.exclude) { $exclude = @($cfg.exclude | ForEach-Object { ([string]$_).ToUpper() }) }
        if ($cfg.quarantineRoots) {
            foreach ($p in $cfg.quarantineRoots.PSObject.Properties) { $qmap[$p.Name.ToUpper()] = [Environment]::ExpandEnvironmentVariables([string]$p.Value) }
        }
    }
    $out = @()
    $disks = Get-CimInstance Win32_LogicalDisk -Filter "DriveType=3" -ErrorAction SilentlyContinue
    if ($IncludeRemovable) {
        $disks = Get-CimInstance Win32_LogicalDisk -ErrorAction SilentlyContinue | Where-Object { $_.DriveType -eq 3 -or $_.DriveType -eq 2 }
    }
    foreach ($d in $disks) {
        $letter = ([string]$d.DeviceID).TrimEnd(':').ToUpper()
        if ($include.Count -gt 0 -and $include -notcontains $letter) { continue }
        if ($exclude -contains $letter) { continue }
        $qr = ($letter + ':\.cleanup-quarantine')
        if ($qmap.ContainsKey($letter)) { $qr = $qmap[$letter] }
        $out += [PSCustomObject]@{
            Letter          = $letter
            Root            = ($letter + ':\')
            Label           = [string]$d.VolumeName
            FileSystem      = [string]$d.FileSystem
            SizeGB          = [math]::Round([double]$d.Size / 1GB, 1)
            FreeGB          = [math]::Round([double]$d.FreeSpace / 1GB, 1)
            QuarantineRoot  = $qr
        }
    }
    return $out
}

function Test-IsManagedVolume {
    <# 路径必须落在某个已登记固定卷上，且不得是卷根本身。 #>
    param([string]$Path)
    if ([string]::IsNullOrWhiteSpace($Path)) { return $false }
    if (-not [System.IO.Path]::IsPathRooted($Path)) { return $false }
    $root = [System.IO.Path]::GetPathRoot($Path)
    $trimmed = $Path.TrimEnd('\')
    foreach ($v in (Get-CleanerVolumes)) {
        if ($root.Equals($v.Root, [StringComparison]::OrdinalIgnoreCase)) {
            if ($trimmed.Equals($v.Root.TrimEnd('\'), [StringComparison]::OrdinalIgnoreCase)) { return $false }
            return $true
        }
    }
    return $false
}

function Get-VolumeFreeBytes {
    param([Parameter(Mandatory = $true)][string]$Drive)
    try {
        $d = Get-CimInstance Win32_LogicalDisk -Filter ("DeviceID='" + $Drive.TrimEnd(':').ToUpper() + ":'") -ErrorAction Stop
        return [long]$d.FreeSpace
    } catch { return 0L }
}

function Get-VolumeRecycleBinBytes {
    <# 每卷回收站独立：只统计该卷 $Recycle.Bin 下 $R* 实体文件。判定清空是否生效只看这个数。 #>
    param([Parameter(Mandatory = $true)][string]$Drive)
    $rb = $Drive.TrimEnd(':').ToUpper() + ':\$Recycle.Bin'
    $sum = 0L
    $items = Get-ChildItem -LiteralPath $rb -Recurse -File -Force -ErrorAction SilentlyContinue |
        Where-Object { $_.Name -like '$R*' }
    if ($items) { foreach ($i in $items) { $sum = $sum + [long]$i.Length } }
    return $sum
}

function Get-QuarantineRootForPath {
    <# 同盘隔离：跨盘 Move 是复制+删除，同盘 Move 才是元数据改名。 #>
    param([Parameter(Mandatory = $true)][string]$Path)
    $root = [System.IO.Path]::GetPathRoot($Path)
    foreach ($v in (Get-CleanerVolumes)) {
        if ($root.Equals($v.Root, [StringComparison]::OrdinalIgnoreCase)) { return $v.QuarantineRoot }
    }
    return $null
}
