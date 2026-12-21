# scan-blindspots.ps1 — 只读盲区核查（PowerShell 5.1）
# 本脚本只枚举与统计，不含任何删除/修改语句。
# 用途：analyze.ps1 的签名库覆盖不到三处大户，这里补上体积与可回收线索。
#   - NVIDIA App OTA 下载缓存（官方 bug：旧安装包不自动清理）
#   - SleepStudy 历史 .etl（Modern Standby 诊断）
#   - DriverStore 多版本（用 Get-WindowsDriver -Online 结构化对象，不受系统语言影响）
# 输出：控制台 Markdown 表 + 可选 -OutputFile。unreadable 显式计数，绝不把
#       "读不了" 当成 0 字节（避免静默低估）。
param(
    [string]$OutputFile = ''
)

$ErrorActionPreference = 'SilentlyContinue'

function Get-DirStat {
    param([string]$Path)
    $bytes = 0L; $files = 0; $unreadable = 0; $mtime = $null
    if (-not (Test-Path -LiteralPath $Path -PathType Container)) {
        return [PSCustomObject]@{ Exists=$false; Bytes=0L; Files=0; Unreadable=0; LastWrite='-'; Note='路径不存在' }
    }
    # 用 ErrorVariable 精确捕获枚举错误：只有真的读不了才计入不可读；
    # 空目录/只有空子目录不算（NVIDIA OTA 自清后就属于这种）。
    $enumErrors = New-Object System.Collections.ArrayList
    $children = @(Get-ChildItem -LiteralPath $Path -Recurse -File -Force -ErrorAction SilentlyContinue -ErrorVariable +enumErrors)
    foreach ($f in $children) {
        try {
            $bytes += $f.Length
            $files++
            if ($null -eq $mtime -or $f.LastWriteTime -gt $mtime) { $mtime = $f.LastWriteTime }
        } catch { $unreadable++ }
    }
    $unreadable += $enumErrors.Count
    $lastWriteText = '-'
    if ($mtime) { $lastWriteText = $mtime.ToString('yyyy-MM-dd HH:mm') }
    $noteText = '统计完整'
    if ($unreadable -gt 0) { $noteText = '存在不可读项，统计为下限' }
    return [PSCustomObject]@{
        Exists=$true; Bytes=$bytes; Files=$files; Unreadable=$unreadable
        LastWrite = $lastWriteText
        Note = $noteText
    }
}

function Format-GB { param([double]$B) return ('{0:N2} GB' -f ($B / 1GB)) }

$ota   = 'C:\ProgramData\NVIDIA Corporation\NVIDIA app\UpdateFramework\ota-artifacts'
$sleep = 'C:\Windows\System32\SleepStudy'
$rows  = New-Object System.Collections.ArrayList

$s = Get-DirStat -Path $ota
[void]$rows.Add([PSCustomObject]@{ 类别='NVIDIA OTA 缓存'; 路径=$ota; 体积=(Format-GB $s.Bytes); 文件数=$s.Files; 不可读=$s.Unreadable; 最后写入=$s.LastWrite; 备注=$s.Note })

# OTA 子目录明细：区分「解压缓存 post-processing」与「最新驱动安装包」，避免误删新包
if ($s.Exists) {
    foreach ($d in @(Get-ChildItem -LiteralPath $ota -Directory -Force -ErrorAction SilentlyContinue)) {
        $x = Get-DirStat -Path $d.FullName
        if ($x.Bytes -gt 10MB) {
            [void]$rows.Add([PSCustomObject]@{ 类别='  └ ' + $d.Name; 路径=$d.FullName; 体积=(Format-GB $x.Bytes); 文件数=$x.Files; 不可读=$x.Unreadable; 最后写入=$x.LastWrite; 备注=$x.Note })
        }
    }
}

$s2 = Get-DirStat -Path $sleep
$oldEtl = @(Get-ChildItem -LiteralPath $sleep -Filter '*.etl' -File -Force -ErrorAction SilentlyContinue |
            Where-Object { $_.LastWriteTime -lt (Get-Date).AddDays(-3) })
$oldBytes = 0L; foreach ($e in $oldEtl) { $oldBytes += $e.Length }
[void]$rows.Add([PSCustomObject]@{ 类别='SleepStudy (>3天 .etl)'; 路径=$sleep; 体积=(Format-GB $oldBytes); 文件数=$oldEtl.Count; 不可读=$s2.Unreadable; 最后写入=$s2.LastWrite; 备注='只统计3天前历史文件，当天与占用中的保留' })

# DriverStore 多版本：结构化对象，避开 pnputil 文本解析的语言差异
$driverNote = 'Get-WindowsDriver -Online 不可用'
$multiCount = 0
try {
    $drv = @(Get-WindowsDriver -Online -ErrorAction Stop)
    $groups = @{}
    foreach ($d in $drv) {
        $orig = Split-Path -Leaf $d.OriginalFileName
        if (-not $groups.ContainsKey($orig)) { $groups[$orig] = @() }
        $groups[$orig] += $d
    }
    $multiCount = @($groups.GetEnumerator() | Where-Object { $_.Value.Count -gt 1 }).Count
    $driverNote = ('共 {0} 包，多版本组 {1}（0 表示无可回收的旧版本）' -f $drv.Count, $multiCount)
} catch { $driverNote = 'Get-WindowsDriver -Online 失败: ' + $_.Exception.Message }
[void]$rows.Add([PSCustomObject]@{ 类别='DriverStore 多版本'; 路径='C:\Windows\System32\DriverStore\FileRepository'; 体积='-'; 文件数='-'; 不可读=0; 最后写入='-'; 备注=$driverNote })

$lines = New-Object System.Collections.ArrayList
[void]$lines.Add('# c-drive-cleaner 盲区核查（只读）')
[void]$lines.Add('')
[void]$lines.Add('> 本脚本只统计不删除。analyze.ps1 的 Safe to clean 是下限，不含这些大户。')
[void]$lines.Add('')
[void]$lines.Add('| 类别 | 体积 | 文件数 | 不可读 | 最后写入 | 备注 |')
[void]$lines.Add('|---|---:|---:|---:|---|---|')
foreach ($r in $rows) {
    [void]$lines.Add(('| {0} | {1} | {2} | {3} | {4} | {5} |' -f $r.类别, $r.体积, $r.文件数, $r.不可读, $r.最后写入, $r.备注))
}
[void]$lines.Add('')
[void]$lines.Add('路径明细：')
foreach ($r in $rows) { [void]$lines.Add(('- {0}: `{1}`' -f $r.类别.Trim(), $r.路径)) }
[void]$lines.Add('')
[void]$lines.Add('不可读项 >0 时体积为下限，不能据此判断目录为空；需人工核对权限或 reparse point。')

$text = $lines -join "`n"
Write-Output $text
if ($OutputFile) {
    $text | Out-File -LiteralPath $OutputFile -Encoding UTF8
    Write-Output ("`n报告已写入: {0}" -f $OutputFile)
}
