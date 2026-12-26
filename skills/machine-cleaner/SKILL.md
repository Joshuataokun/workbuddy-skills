---
name: machine-cleaner
display_name: 本机全盘清理与 WorkBuddy 回收
display_name_en: Machine-wide Disk & WorkBuddy Cleanup
description: 本机全盘与 WorkBuddy 空间的诊断及受控清理技能。当用户说 C 盘满了、D 盘满了、E 盘满了、磁盘空间不足、清理不动、查大文件或隐藏占用、哪个软件占空间、清缓存、清垃圾、工作空间体检、查占用地图、清已删空间、清已删会话残骸、隔离区到期、到期回滚、保留回滚、改期限、取消保留时使用。覆盖本机全部固定本地卷 C/D/E/F，含 WorkBuddy 内部回收。默认只读出清单，白名单缓存与中间产物自动清，已删除或已归档的空间与任务按无用处理不再保留 7 天隔离，其余对象一句口令整批清。绝不碰系统核心、活会话正文、活空间与用户文档。
description_en: Diagnose and clean every fixed local volume (C/D/E/F) plus WorkBuddy's own workspace data. Use when the user reports a full disk, asks what eats space, wants caches or intermediate files removed, or asks for workspace health checks, deleted-space cleanup, quarantine release or retention changes. Read-only by default; whitelisted caches are cleaned automatically, deleted or archived spaces are treated as useless with no 7-day grace, everything else waits for one explicit command.
version: 1.0.2
author: Joshuataokun
tags: 磁盘清理,全盘,C盘,D盘,缓存,中间产物,工作空间体检,隔离区,回滚,清已删空间,WorkBuddy
---

# 本机全盘清理与 WorkBuddy 回收

## 中文速览

本技能由两个旧技能合并而来（2026-12-23）：`c-drive-cleaner` 的整机扫描与白名单清理，`workbuddy-cleanup` 的 WorkBuddy 内部到期回收。**范围不再局限于 C 盘，本机全部固定本地卷（实测 C/D/E/F）都纳入**；可移动盘连接时只读分析，网络映射盘不自动清。

两条引擎各管一摊，**一个路径只认一个属主**，绝不重复删除。铁律不变：宁可一个字节都不删，也不许越界。

## 一、什么时候用

- 整机：C/D/E/F 盘满了、可用空间不涨、查大文件、哪个软件在吃盘、缓存反复长回来。
- WorkBuddy：工作空间体检、查占用地图、清缓存、清已删空间、清已删会话残骸、隔离区到期、改期限、保留回滚。

## 二、两条引擎与归属表

| 引擎 | 入口 | 管什么 |
|---|---|---|
| PowerShell | `analyze.ps1` / `scan-volume.ps1` / `clean.ps1` | 本机各卷的应用缓存、临时文件、大文件、更新残留；`clean.ps1` 是整机侧**唯一删除入口** |
| Python | `scripts/scan.py` / `status.py` / `finish.py` | `~/.workbuddy` 与 `E:\WorkBuddy` 内部的缓存、隔离区、回滚、已删空间与已删会话残骸 |

归属表（改白名单前先看）：

- `~/.workbuddy/logs`、`~/.workbuddy/traces` → **只归 Python 引擎**（24h TTL 自动清），已从 PS 白名单移除，避免两套口径重复删。
- `%LOCALAPPDATA%\@genieworkbuddy-desktop-updater` → 归 PS 引擎 apps 组（Python 不覆盖）。
- 其余卷的缓存目标 → 归 PS 引擎，必须先进 `safety/allowed-targets.json` 白名单。

## 三、严格清理口径（2026-12-23 用户定）

- **L0 自动清**：签名库命中且可重建的缓存/日志/中间产物，白名单驱动，按卷执行，24h 活动守卫保留。
- **L1 一句口令整批清**：已删除或已归档的空间与任务残骸（含曾命名但 0 活会话者）、孤儿 jsonl、无引用上传图、索引残留、tool-results、更新残留、到期回滚与隔离批次、各卷回收站。默认全列入清单，一句「按清单清」即执行，不再逐个问。
- **L2 只出证据**：活空间内部大目录、不常用软件、大文件、VSS/页面文件/WinSxS。须逐项点名才动。

「确定无用」只认四类客观判据：`sessions.deleted_at` 非空且该 cwd 0 活会话；在用户归档清单内；签名库命中且可重建；构建/临时/更新残留。**仅凭「看着像没用、很久没写」一律只进 L2**，不许模型自主判定后删除。

**已删即无用**：`quarantine.ttlDays = 0`，带合法 manifest 的批次到期即释放，不再保留 7 天；24h 写入守卫默认仍保留；要当轮释放用 `WB_CLEAN_FORCE_RELEASE=<yyyyMMdd>` 重扫，它会同时豁免到期与 24h 写入守卫（manifest 与路径断言不豁免）。确定无用的对象**只留 manifest（路径/大小/sha256），不留实体副本**——留副本等于不释放空间。

**曾命名空间也算已删**：`spaceQuarantine.candidateRule.requireNoDisplayName = false`。显示名不再一票否决，但会写进候选（`displayName`），执行前一次性报给用户。实测「网游单机／学习咸鱼」36 个会话全软删，旧规则被名字挡住，现按已删空间处理。

## 四、卷模型（全盘化的唯一口径）

- 卷清单来自 `Win32_LogicalDisk DriveType=3`，配置在 `safety/volumes.json`（include/exclude、每卷隔离根、全卷禁止后缀）。
- 每卷独立：回收站 `$Recycle.Bin`、可用空间、隔离根（同盘 Move 才是元数据改名，跨盘是复制+删除）。
- 清理守卫第 1 条改为「必须落在已登记固定卷，且不得是卷根」；其余守卫（absolute_deny、protected_roots、reparse 祖先、真实存在、白名单）一条不放宽。**junction 可跨本机卷，reparse 祖先检查必须保留**。
- 系统卷专属扫描（WinSxS、DriverStore、hiberfil、pagefile、Windows Update 残留、$WinREAgent、盲区脚本）仍只做 C:，不复制到其它卷；通用账（容量、回收站、一级目录大户、根目录大文件、白名单目标）走 `scan-volume.ps1` 按卷出。

## 五、常用命令

本机 PowerShell 执行策略为 Restricted，不要改系统策略，每条命令前跑：

```powershell
Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass -Force
Set-Location "$env:USERPROFILE\.workbuddy\skills\machine-cleaner"
```

```powershell
# 全盘快账（只读）：每卷容量、回收站、白名单内可清目标
.\scan-volume.ps1
# 加 -Deep 才逐目录统计体积，大卷需数分钟；可用 -Volumes D,E 限定
.\scan-volume.ps1 -Deep -Volumes E

# 系统卷 23 类深度分析（只读）
.\analyze.ps1 -Categories "B,D,C,F,WU" -OutputFormat markdown
# 盲区核查（NVIDIA OTA / SleepStudy / DriverStore，仅 C:）
.\scan-blindspots.ps1

# 整机清理：先预览，拿到明确同意后才加 -ReallyDelete
.\clean.ps1 -Profile tier1,apps
.\clean.ps1 -Profile tier1,apps -ReallyDelete -EmptyTrash
# 只清本次目标卷的回收站；要清其它卷须显式点名（v1.0.2）
.\clean.ps1 -Profile tier1,apps -ReallyDelete -EmptyTrash -EmptyTrashVolumes D,F
# 隔离而非删除：隔离根自动选目标所在卷
.\clean.ps1 -Profile browser -ReallyDelete -Quarantine
```

```bash
# WorkBuddy 回收：首轮必须重扫并零删除复核，不续跑旧冻结计划
cd ~/.workbuddy/skills/machine-cleaner/scripts
python scan.py            # 只读扫描 + 冻结四类计划
python status.py          # 只读对账
WB_CLEAN_DRYRUN=1 python finish.py cache
python finish.py cache    # 白名单缓存
python finish.py release  # 到期隔离批次（ttlDays=0）
python finish.py release-now  # 强制重跑到期释放（新批次先重跑 scan.py）
python finish.py retention
python finish.py spaces   # 已删空间（含曾命名，先报 displayName）
python finish.py finalize # V1–V11 四态验收
python policy_check.py    # 改策略或文档后必跑
```

## 六、红线（严格口径也不许越）

系统核心（WinSxS/System32/Program Files/驱动库实体）、活会话正文与活空间整体、用户文档/桌面/下载（除非逐项点名）、`workspace-display-names.json` 原件、`workbuddy.db` 仅在授权范围删行、网络映射盘不自动清、隔离区只能走到期释放。回收站默认只报体积，清空须单独口令。

报告口径不变：目录占用 ≠ 可清理额度；可回收 / 需确认 / 只能走厂商 / 仅信息四层；父子目录去重；报告只出在对话，不写进被清理的工作空间。

## 七、坑（完整见 references）

- 新增或修改 `.ps1` 必须存 **UTF-8 with BOM**，否则 PS5.1 按 GBK 解码报错。
- 本机删除常进回收站，目录清零但可用空间不变；`Clear-RecycleBin` 会抛假异常但操作已完成，**只以各卷回收站体积判定**，现已支持 `-DriveLetter` 传整个卷数组。
- 改了扫描断言必须重跑 `scan.py` 重新冻结计划，不续跑 `cleanup-runs/` 里的旧计划。
- 分阶段独立预算、单线程逐文件删、完成只看全量回读，不看 checkpoint。
- `_common.ps1` 里上游遗留的 `Remove-SafeFile` / `Remove-Directory`（含 robocopy /MIR）已删除：只读扫描脚本不得持有可写函数。

### 1.0.2 实跑修正（2026-12-26）

- **A1 回收站清空范围收敛（最高优先，已造成过不可逆后果）**：`clean.ps1 -EmptyTrash` 旧版默认 `Clear-RecycleBin -DriveLetter <全部固定卷>`，12-25 把 D 盘 `D:\TTT` 的工作文档一并清空、只剩 `$I` 元数据。现改为**只清本次 plan 涉及的目标卷**（通常 C:），其它卷只报体积；要清其它卷必须显式 `-EmptyTrashVolumes D,F`。
- **A2 阶段完成状态绑定冻结计划 ts**：phase 文件新增 `scan_ts`，短路条件从 `ph["complete"]` 改为 `complete 且 scan_ts==当前ts`，不一致则**重置重跑**而非 `complete (skip)`。12-25 实测旧 phase（12-23 complete=True）让四阶段全短路、当日 logs 仍有 65.98MB，finalize 还误报 V1/V6/V11 FAIL。
- **A3 工作目录安全校验**：`scan.py`/`finish.py` 启动即检查 `WB_CLEAN_WORKDIR`，落在 Temp / Windows Temp 内直接拒绝并提示改用 `.work`。12-25 实测工作目录放 Temp 被 tier1 连带清掉。
- **B1 回收站「只报体积」与「清空」分离**：L1 清单里回收站只列体积与原始路径，清空走 A1 的显式卷点名。
- **B3 新增 `release-now` 子命令**：强制重跑到期释放，不受 complete 短路影响；新批次先重跑 `scan.py` 纳入计划再用。

### 1.0.1 实跑修正（2026-12-23）

- V5 验收此前把「本轮授权移走的已删空间」的 MEMORY.md 消失判 FAIL，现已与 V2 一样按 `moved_dirs` 豁免，判 SKIPPED。
- `WB_CLEAN_FORCE_RELEASE` 此前只豁免到期，新批次因 24h 写入守卫永远当轮释放不了，现已同时豁免该守卫；`release` 阶段 `complete=True` 会短路跳过，对新批次续跑需重扫纳入计划（后续优化见工作日志，待加 `release-now` 子命令）。
- **重扫后再 finalize 的口径缺陷（待改）**：重扫会刷新基线，而 V6/V11 仍用旧阶段的授权删除数与「目标路径必须存在」判定，会把已正确完成的清理误报为 FAIL。二次验收前先看 `cleanup-runs/` 首次记录与 DB/目录实况，别只信最后一次 FAIL。

## 八、references（按需各读一份，不必全读）

- `references/整机磁盘.md` — PS 引擎：类别表、盲区、白名单与守卫、全盘命令、DISM 与再生
- `references/workbuddy内部.md` — Python 引擎：四类自动动作、口令协议、执行骨架、V1–V11、环境前提
- `references/policy.md` — 策略字段说明，含 v10 严格口径增量
- `references/pitfalls.md` — 回收引擎踩过的坑，动手前必读
- `references/spec-v9.3.md` — 回收引擎历史规格（V1–V11 原始判据）
- `references/never-delete.md` — 看着大但不能删的目录，报建议前先读
- 其余上游文档（driverstore、vendor caches、space accounting 等）保留作判定口径参考

## 上游与许可

整机扫描器上游 [niuhai/skill-c-cleaner](https://github.com/niuhai/skill-c-cleaner)（CleanSight，MIT）。上游明确拒绝非 C 卷、多盘符支持仍在规划中，本技能的全盘化与严格口径是本地增量，未照搬上游；`LICENSE` 必须保留。回收引擎为本机自建。
