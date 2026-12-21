#Requires -Version 5.1
<#
    scan-driverstore.ps1 — 驱动存储多版本分析与可回收量核算（纯只读）

    只调用 pnputil /enum-drivers 与目录枚举，不删除、不修改任何内容。

    用法：
      .\scan-driverstore.ps1                     # 控制台输出
      .\scan-driverstore.ps1 -OutputFormat markdown
      .\scan-driverstore.ps1 -SkipSize           # 跳过体积核算，秒出
#>
[CmdletBinding()]
param(
    [ValidateSet('console', 'markdown')]
    [string]$OutputFormat = 'console',
    [switch]$SkipSize
)

$ErrorActionPreference = 'Continue'
$RepoPath = 'C:\Windows\System32\DriverStore\FileRepository'

function Format-Size {
    param([double]$Bytes)
    if ($Bytes -ge 1073741824) { return ('{0:N2} GB' -f ($Bytes / 1GB)) }
    if ($Bytes -ge 1048576) { return ('{0:N1} MB' -f ($Bytes / 1MB)) }
    return ('{0:N0} KB' -f ($Bytes / 1KB))
}

# ---------- 1. 取驱动清单 ----------

Write-Host ''
Write-Host '========================================' -ForegroundColor Cyan
Write-Host '  DriverStore 多版本分析（只读）' -ForegroundColor Cyan
Write-Host '========================================' -ForegroundColor Cyan
Write-Host ''

# ---------- 1-2. 优先结构化对象，避开 pnputil 文本输出的本地化差异 ----------
# 中文系统 pnputil /enum-drivers 输出是「发布名称/原始名称」而不是
# "Published Name/Original Name"，按英文标签解析会一个包都解析不到（12-19 实测）。
# Get-WindowsDriver -Online 返回 DISM 结构化对象，与系统显示语言无关。
$records = New-Object System.Collections.ArrayList
$source = ''
try {
    $drv = @(Get-WindowsDriver -Online -ErrorAction Stop)
    foreach ($d in $drv) {
        $origName = ''
        try { $origName = Split-Path -Leaf $d.OriginalFileName } catch { }
        $dt = $null
        try { if ($d.Date) { $dt = [datetime]$d.Date } } catch { }
        [void]$records.Add([PSCustomObject]@{
            Published   = [string]$d.Driver
            Original    = $origName
            Provider    = [string]$d.ProviderName
            Class       = [string]$d.ClassName
            Date        = $dt
            Version     = [string]$d.Version
            DateSuspect = ($null -eq $dt)
        })
    }
    if ($records.Count -gt 0) { $source = 'Get-WindowsDriver -Online（结构化，语言无关）' }
} catch { $records.Clear() }

if ($records.Count -eq 0) {
    # 回退：pnputil 文本解析，字段名中英双语兼容
    if (-not (Test-Path 'C:\Windows\System32\pnputil.exe')) {
        Write-Host 'Get-WindowsDriver 与 pnputil.exe 均不可用，退出。' -ForegroundColor Red
        exit 2
    }
    $raw = & "$env:SystemRoot\System32\pnputil.exe" /enum-drivers 2>&1 | Out-String
    $raw | Out-File (Join-Path $env:TEMP 'driver-inventory-raw.txt') -Encoding UTF8
    $blocks = @($raw -split "(?
){2,}" | Where-Object { $_ -match '(Published Name|发布名称)' -and $_ -match 'oem\d+\.inf' })
    if ($blocks.Count -eq 0) {
        Write-Host '解析不到驱动包，pnputil 输出格式可能变了，原始输出已存到 TEMP\driver-inventory-raw.txt' -ForegroundColor Red
        exit 1
    }
    foreach ($b in $blocks) {
        $o = [PSCustomObject]@{ Published = ''; Original = ''; Provider = ''; Class = ''; Date = $null; Version = ''; DateSuspect = $false }
        foreach ($line in ($b -split "`r?`n")) {
            if ($line -match '(Published Name|Microsoft PnP 工具发布名称|发布名称):\s*(\S+)') { $o.Published = $Matches[2] }
            elseif ($line -match '(Original Name|原始名称):\s*(\S+)') { $o.Original = $Matches[2] }
            elseif ($line -match '(Provider Name|提供程序名称):\s*(.+?)\s*$') { $o.Provider = $Matches[2] }
            elseif ($line -match '(Class Name|类名):\s*(.+?)\s*$') { $o.Class = $Matches[2] }
            elseif ($line -match '(Driver Version|驱动程序版本):\s*(\S+)\s+(.+?)\s*$') {
                $o.Version = $Matches[3]
                $d = $Matches[2]
                if ($d -match '^(\d{2})/(\d{2})/(\d{4})$') {
                    try {
                        $tmp = [datetime]::new([int]$Matches[3], [int]$Matches[1], [int]$Matches[2])
                        if ($tmp.Year -lt 2000) { $o.DateSuspect = $true } else { $o.Date = $tmp }
                    } catch { $o.DateSuspect = $true }
                } else { $o.DateSuspect = $true }
            }
        }
        if ($o.Published) { [void]$records.Add($o) }
    }
    $source = 'pnputil /enum-drivers（文本回退，中英双语）'
}

Write-Host ("解析到驱动包: {0} 个  [来源: {1}]" -f $records.Count, $source) -ForegroundColor White

# ---------- 3. 按 Original Name 分组 ----------

$grouped = @{}
foreach ($r in $records) {
    $key = if ($r.Original) { $r.Original } else { $r.Published }
    if (-not $grouped.ContainsKey($key)) { $grouped[$key] = New-Object System.Collections.ArrayList }
    [void]$grouped[$key].Add($r)
}

$multiKeys = @($grouped.Keys | Where-Object { $grouped[$_].Count -gt 1 })
$oldCount = 0
foreach ($k in $multiKeys) { $oldCount += ($grouped[$k].Count - 1) }

Write-Host ("重复设备组: {0} 组，旧版本包: {1} 个可删候补" -f $multiKeys.Count, $oldCount) -ForegroundColor Yellow

# ---------- 4. 关联 FileRepository 体积 ----------

$dirSizes = @{}
if (-not $SkipSize -and (Test-Path -LiteralPath $RepoPath)) {
    Write-Host '核算 FileRepository 目录体积（908 个目录，约需 30 秒）...' -ForegroundColor DarkGray
    foreach ($dir in (Get-ChildItem -LiteralPath $RepoPath -Directory -Force -ErrorAction SilentlyContinue)) {
        $name = $dir.Name
        if ($name -match '^(.+?\.inf)_') { $base = $Matches[1] } else { $base = $name }
        $sum = 0L
        foreach ($f in (Get-ChildItem -LiteralPath $dir.FullName -Recurse -File -Force -ErrorAction SilentlyContinue)) {
            $sum = $sum + [long]$f.Length
        }
        if (-not $dirSizes.ContainsKey($base)) { $dirSizes[$base] = New-Object System.Collections.ArrayList }
        [void]$dirSizes[$base].Add([PSCustomObject]@{ Dir = $name; Bytes = $sum })
    }
}

# ---------- 5. 输出 ----------

$rows = New-Object System.Collections.ArrayList
$totalReclaim = 0L
foreach ($k in $multiKeys) {
    $g = @($grouped[$k] | Sort-Object { if ($null -eq $_.Date) { [datetime]::MinValue } else { $_.Date } } -Descending)
    $sizes = @()
    if ($dirSizes.ContainsKey($k)) { $sizes = @($dirSizes[$k] | Sort-Object Bytes -Descending) }
    $reclaim = 0L
    if ($sizes.Count -gt 1) {
        for ($i = 1; $i -lt $sizes.Count; $i++) { $reclaim = $reclaim + [long]$sizes[$i].Bytes }
        $totalReclaim = $totalReclaim + $reclaim
    }
    [void]$rows.Add([PSCustomObject]@{
        Device    = $k
        Keep      = $g[0]
        Old       = @($g | Select-Object -Skip 1)
        Reclaim   = $reclaim
        SizeKnown = ($sizes.Count -gt 1)
        AnySuspect = (@($g | Where-Object { $_.DateSuspect }).Count -gt 0)
    })
}

$rows = @($rows | Sort-Object Reclaim -Descending)

if ($OutputFormat -eq 'console') {
    Write-Host ''
    foreach ($row in $rows) {
        $keepDate = if ($row.Keep.Date) { $row.Keep.Date.ToString('yyyy-MM-dd') } else { '未知' }
        $sizeText = if ($row.SizeKnown) { Format-Size $row.Reclaim } else { '未核算' }
        Write-Host ("  {0}" -f $row.Device) -ForegroundColor White
        Write-Host ("    保留 {0}  ({1})   [可回收 {2}]" -f $row.Keep.Published, $keepDate, $sizeText) -ForegroundColor Green
        foreach ($o in $row.Old) {
            $od = if ($o.Date) { $o.Date.ToString('yyyy-MM-dd') } else { '未知' }
            Write-Host ("    可删 {0}  ({1})" -f $o.Published, $od) -ForegroundColor DarkYellow
        }
        if ($row.AnySuspect) {
            Write-Host '    ⚠ 本组含日期无效/占位的包（早于 2000 年），"保留哪个"不可靠，请人工比对版本号后再删' -ForegroundColor Red
        }
        Write-Host ''
    }
    Write-Host '----------------------------------------' -ForegroundColor Cyan
    Write-Host ("  合计可回收（估算）: {0}" -f (Format-Size $totalReclaim)) -ForegroundColor Cyan
    if ($SkipSize) { Write-Host '  （-SkipSize 已跳过体积核算）' -ForegroundColor DarkGray }
    Write-Host '  删除命令: pnputil /delete-driver oemXX.inf   ← 不加 /force，在用包会被系统拒绝' -ForegroundColor Yellow
    Write-Host '  执行前请建系统还原点，详见 references\driverstore-cleanup.md' -ForegroundColor Yellow
    Write-Host ''
}

if ($OutputFormat -eq 'markdown') {
    $md = New-Object System.Collections.ArrayList
    [void]$md.Add('# DriverStore 多版本分析')
    [void]$md.Add('')
    [void]$md.Add("> 生成时间: $(Get-Date -Format 'yyyy-MM-dd HH:mm:ss')｜驱动包 $($records.Count) 个｜重复组 $($multiKeys.Count) 组")
    [void]$md.Add('')
    [void]$md.Add('| 设备 | 保留 | 日期 | 可删 | 回收 |')
    [void]$md.Add('|---|---|---|---|---:|')
    foreach ($row in $rows) {
        $keepDate = if ($row.Keep.Date) { $row.Keep.Date.ToString('yyyy-MM-dd') } else { '未知' }
        $oldList = (@($row.Old | ForEach-Object { $_.Published }) -join '、')
        $sizeText = if ($row.SizeKnown) { Format-Size $row.Reclaim } else { '未核算' }
        [void]$md.Add("| $($row.Device) | $($row.Keep.Published) | $keepDate | $oldList | $sizeText |")
    }
    [void]$md.Add('')
    [void]$md.Add("**合计可回收（估算）：$(Format-Size $totalReclaim)**")
    [void]$md.Add('')
    [void]$md.Add('删除命令 `pnputil /delete-driver oemXX.inf`，**不加 /force**——在用包会被系统拒绝，删不掉就是还在用。')
    $reportDir = Join-Path $PSScriptRoot 'reports'
    if (-not (Test-Path $reportDir)) { New-Item -ItemType Directory -Path $reportDir -Force | Out-Null }
    $out = Join-Path $reportDir ("driverstore-{0}.md" -f (Get-Date -Format 'yyyyMMdd-HHmmss'))
    $md | Out-File $out -Encoding UTF8
    Write-Host ("Markdown 报告: {0}" -f $out) -ForegroundColor Green
}
