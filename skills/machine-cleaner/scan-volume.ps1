#Requires -Version 5.1
<#
    scan-volume.ps1 - machine-cleaner 通用全盘只读扫描

    与 analyze.ps1 的分工：analyze.ps1 的 24 个上游扫描器以系统卷(C:)为主，
    本脚本负责"每一卷都一样"的通用账：容量、回收站、一级目录大户、根目录散落大文件、
    白名单内可清目标。只读，不删除、不移动、不写报告文件到被扫的盘。

    用法：
      .\scan-volume.ps1                      # 快账：卷概况 + 回收站 + 白名单目标（默认）
      .\scan-volume.ps1 -Deep                # 加算一级目录体积与根目录大文件（慢，按卷可等数分钟）
      .\scan-volume.ps1 -Volumes D,E -Deep   # 只看指定卷
      .\scan-volume.ps1 -OutputFormat markdown
#>
[CmdletBinding()]
param(
    [string[]]$Volumes = @(),
    [switch]$Deep,
    [int]$TopN = 10,
    [ValidateSet('console', 'markdown')][string]$OutputFormat = 'console'
)

$ErrorActionPreference = 'Continue'
$SkillRoot = $PSScriptRoot
. (Join-Path $SkillRoot '_common.ps1')
. (Join-Path $SkillRoot 'volumes.ps1')

function Format-Size {
    param([double]$Bytes)
    if ($Bytes -ge 1073741824) { return ('{0:N2} GB' -f ($Bytes / 1GB)) }
    if ($Bytes -ge 1048576) { return ('{0:N1} MB' -f ($Bytes / 1MB)) }
    if ($Bytes -ge 1024) { return ('{0:N0} KB' -f ($Bytes / 1KB)) }
    return ('{0:N0} B' -f $Bytes)
}

function Get-FullPath {
    param([string]$Path)
    if ([string]::IsNullOrWhiteSpace($Path)) { return '' }
    $full = [System.IO.Path]::GetFullPath($Path)
    if ($full.Length -gt 3) { $full = $full.TrimEnd('\') }
    return $full
}

function Get-DirBytes {
    param([string]$Path)
    $bytes = 0L; $files = 0
    Get-ChildItem -LiteralPath $Path -Recurse -File -Force -ErrorAction SilentlyContinue |
        ForEach-Object { $bytes += [long]$_.Length; $files++ }
    return [PSCustomObject]@{ Bytes = $bytes; Files = $files }
}

$vols = @(Get-CleanerVolumes)
if ($Volumes.Count -gt 0) {
    $want = @($Volumes | ForEach-Object { ($_ -replace '[:\\]', '').ToUpper() })
    $vols = @($vols | Where-Object { $want -contains $_.Letter })
}
if ($vols.Count -eq 0) { Write-Host '没有匹配的已登记固定卷。' -ForegroundColor Yellow; exit 1 }

$wl = $null
$wlPath = Join-Path $SkillRoot 'safety\allowed-targets.json'
if (Test-Path -LiteralPath $wlPath) { $wl = Get-Content -LiteralPath $wlPath -Raw -Encoding UTF8 | ConvertFrom-Json }

$md = @()
if ($OutputFormat -eq 'markdown') { $md += '# 本机全盘只读扫描' ; $md += '' ; $md += ('扫描时间 ' + (Get-Date -Format 'yyyy-MM-dd HH:mm:ss') + '；只读，未删除任何对象。') ; $md += '' }

foreach ($v in $vols) {
    $rb = Get-VolumeRecycleBinBytes -Drive $v.Letter
    $line = ('{0}: 容量 {1} GB / 可用 {2} GB / {3} / 卷标「{4}」 / 回收站 {5}' -f `
        $v.Letter, $v.SizeGB, $v.FreeGB, $v.FileSystem, $v.Label, (Format-Size $rb))
    Write-Host '' ; Write-Host $line -ForegroundColor Cyan
    if ($OutputFormat -eq 'markdown') { $md += ('## ' + $v.Letter + ': ' + $v.SizeGB + ' GB，可用 ' + $v.FreeGB + ' GB') ; $md += '' ; $md += ('- 回收站 ' + (Format-Size $rb) + '（清空须单独口令，不自动）') }

    # 白名单内属于本卷的目标：这是"确定可清"的部分，不含任何主观判定
    if ($wl) {
        foreach ($prop in $wl.profiles.PSObject.Properties) {
            foreach ($t in $prop.Value.targets) {
                $p = Get-FullPath ([Environment]::ExpandEnvironmentVariables([string]$t.path))
                if (-not $p.StartsWith($v.Root, [StringComparison]::OrdinalIgnoreCase)) { continue }
                if (-not (Test-Path -LiteralPath $p)) { continue }
                $s = Get-DirBytes -Path $p
                Write-Host ('    白名单[{0}] {1}  {2}  {3}' -f $prop.Name, $t.name, (Format-Size $s.Bytes), $p) -ForegroundColor White
                if ($OutputFormat -eq 'markdown') { $md += ('- 白名单[' + $prop.Name + '] ' + $t.name + ' ' + (Format-Size $s.Bytes) + ' `' + $p + '`') }
            }
        }
    }

    if ($Deep) {
        Write-Host '    一级目录体积 TOP:' -ForegroundColor DarkCyan
        $rows = @()
        $dirs = Get-ChildItem -LiteralPath $v.Root -Directory -Force -ErrorAction SilentlyContinue
        foreach ($d in $dirs) {
            if ($d.Name -in @('$Recycle.Bin', 'System Volume Information')) { continue }
            $s = Get-DirBytes -Path $d.FullName
            $rows += [PSCustomObject]@{ Name = $d.Name; Bytes = $s.Bytes; Files = $s.Files }
        }
        $rows | Sort-Object Bytes -Descending | Select-Object -First $TopN | ForEach-Object {
            Write-Host ('      {0,10}  {1,7} 个文件  {2}' -f (Format-Size $_.Bytes), $_.Files, $_.Name)
            if ($OutputFormat -eq 'markdown') { $md += ('- 目录 ' + $_.Name + ' ' + (Format-Size $_.Bytes) + '，' + $_.Files + ' 个文件') }
        }
        Write-Host '    根目录散落大文件 TOP:' -ForegroundColor DarkCyan
        $files = Get-ChildItem -LiteralPath $v.Root -File -Force -ErrorAction SilentlyContinue | Sort-Object Length -Descending | Select-Object -First $TopN
        foreach ($f in $files) {
            Write-Host ('      {0,10}  {1}' -f (Format-Size $f.Length), $f.Name)
            if ($OutputFormat -eq 'markdown') { $md += ('- 文件 ' + $f.Name + ' ' + (Format-Size $f.Length)) }
        }
        if ($OutputFormat -eq 'markdown') { $md += '' }
    } else {
        Write-Host '    （快账未枚举目录体积；加 -Deep 才逐目录统计，大卷需数分钟）' -ForegroundColor DarkGray
    }
}

if ($OutputFormat -eq 'markdown') {
    Write-Host ''
    $md | ForEach-Object { Write-Host $_ }
}
Write-Host ''
Write-Host '口径：目录占用不等于可清理额度；回收站、System Volume Information、卷影与页面文件只进"仅信息"层。' -ForegroundColor DarkGray
