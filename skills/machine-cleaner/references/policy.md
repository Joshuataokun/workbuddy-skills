# cleanup-policy.json 字段说明

> 唯一策略源：`C:\Users\Administrator\.workbuddy\cleanup-policy.json`。
> **改这里等于改行为，不用改技能或脚本。期限数字一律从策略读，绝不写死在代码里。**
> v9.5 起本文件的表格是人工速查，真值以策略为准；改完策略或文档跑
> `python scripts/policy_check.py` 做漂移检测（发现失效字段/旧版本即报错）。

## 一、开关字段（真开关，代码必须读）

| 路径 | 当前值 | 作用 |
|---|---|---|
| `quarantine.autoRelease` | `true` | 隔离区到期是否自动释放（第二类自动动作总开关） |
| `retention.enabled` | `true` | 第三类（回滚/备份）总开关；false 整节跳过 |
| `spaceQuarantine.enabled` | `true` | 第四类（已删空间）总开关；false 整节跳过 |
| `retention.guards.noAutoEmptyRecycleBin` | `true` | 禁止自动清空回收站（红线，保持 true） |
| `spaceQuarantine.noDirectDelete` | `true` | 已删空间只移不删（红线，保持 true） |
| `spaceQuarantine.dbSync.enabled` | `true` | v9.4 起授权：空间移入隔离区后同步删 `workspaces` 表行（3a）。`noDbWrite` 字段已移除，不再是红线。 |

## 二、期限字段（数字，读出来算到期）

| 路径 | 当前值 | 作用 |
|---|---|---|
| `autoDeleteWhitelist[].ttlHours` | 24 / 168 / 720 | 各缓存规则的保留小时数（日志 24h、剪贴板 168h、审计 720h） |
| `crashLogKeep` | `3` | 崩溃包只留最近 3 个 |
| `quarantine.ttlDays` | `7` | 隔离批次到期天数；到期时间取「目录名日期 00:00」与 `manifest.createdAt` 中**较晚**者 |
| `retention.classes[].ttlDays` | 三类均 `7` | sessionRollback / backupSnapshots / editHistoryIndexes 各自期限 |
| `spaceQuarantine.ttlDays` | `7` | 已删空间移入隔离区后多久由 2.5 释放 |
| `guards.activeHours` / `retention.guards.activeHours` | `24` | 活动守卫：24h 内有写入的一律不动 |
| `quarantine.releaseRecentWriteGuardHours` | `24` | 隔离批次内 24h 有写入 → 延后释放 |
| `spaceQuarantine.candidateRule.excludeIfWrittenWithinHours` | `24` | 空间目录 24h 有写入 → 排除候选 |

## 三、范围字段

| 路径 | 当前值 | 作用 |
|---|---|---|
| `autoDeleteWhitelist[].path` | logs / traces / shell-snapshots 等 | 缓存白名单，只有这些路径可自动删 |
| `quarantine.roots` | `E:\WorkBuddy\.trash-quarantine`、`C:\Users\Administrator\.cleanup-quarantine` | 只有这两个隔离根可自动释放 |
| `retention.classes[].root` / `.roots` | `workspace\sessions`、`backups`、5 类索引 | 只有这些具名路径可自动清 |
| `retention.classes.sessionRollback.scope` | modify_backup / snapfile / .modify_backup_meta | 会话下**只有这三个子目录**可删 |
| `retention.exclusions` | `[]` | 永久保留白名单（sid 前 8 位）；口令「保留回滚」写入这里 |
| `spaceQuarantine.candidateRule.requireDeadSessionsMin` | `1` | v9.4 起：至少 1 条软删会话才证明用户已删。`maxDirMB` 体积上限已移除，带文件空间照样入选。 |
| `spaceQuarantine.candidateRule.excludeDirNames` | `[".trash-quarantine"]` | 目录名黑名单 |
| `spaceQuarantine.quarantineRoot` | `E://WorkBuddy//.trash-quarantine` | 已删空间固定移到 E 盘隔离根（同盘） |
| `neverTouch` | binaries / plugins / workbuddy.db 等 16 项 | 红线清单，一个字节不许动（**不含 `projects`**；v9.5.4 起软删会话残骸已解禁，见 `deadSessionResidue`） |
| `deadSessionResidue` | v9.5.4 新增 | 软删会话残骸清理的授权开关与范围；用户 2026-12-21 取消相关红线后启用 |

## 四、注释字段（**不是开关，代码不许读成开关**）

这些字段只是给人看的说明或授权记录，代码里**不得**拿它们作条件判断：

- 顶层 `note`
- `quarantine.note` / `quarantine.rule`
- `retention.note` / `retention.authorizedBy` / `retention.exclusionNote` / `retention.actionNote`
- `retention.guards.requireFreeSpaceIncrease`（策略里写了 true，但实测删除仍进回收站——不能据此以为空间真释放，必须三段对账，见 pitfalls A4）
- `spaceQuarantine.note` / `spaceQuarantine.authorizedBy` / `spaceQuarantine.guardNote` / `spaceQuarantine.firstRun`
- `candidateRule.note` / `guards.note` / `neverTouchNote`

**规则**：字段值来自用户授权的**历史记录**，不是运行时开关。运行时开关只有第一节那 7 个。

## 五、报告控制

| 路径 | 当前值 | 作用 |
|---|---|---|
| `report.topSpaceDirs` | `8` | 占用地图最多列 8 个目录 |
| `report.topSessionBackups` | `5` | 回滚备份 Top 5 会话 |
| `report.maxLines` | `48` | 报告总行数上限 |

## 六、状态文件（不是策略，但配套）

`$WB\cleanup-state.json` 记录上次运行结果：`lastRunAt` / `lastStatus` / `lastFreedMB` / `lastReleasedMB` / `lastRetentionMB` / `lastSpaceQuarantineMB` / `lastSpaceMap` / `quarantine.batches` / `retention.nextDue` / `spaceQuarantine.nextDue` / `history`（保留 26 条）。

注意：`cleanup-state.json` 的 `note` 只是上次运行的说明文本，不是开关。判断权限一律以 `cleanup-policy.json` 的开关字段为准，不要被 state 里的说明文字误导。


---

## 2026-12-23 v10 增量（machine-cleaner 合并版，严格口径）

以下为**有效开关**，不是注释：

| 字段 | 当前值 | 含义 |
|---|---|---|
| `quarantine.ttlDays` | `0` | 带合法 manifest 的隔离批次到期即释放，不再保留 7 天；`releaseRecentWriteGuardHours=24` 仍保留 |
| `spaceQuarantine.ttlDays` | `0` | 已删空间移入隔离区后按同一规则到期即释放 |
| `deadSessionResidue.ttlDays` | `0` | 软删会话残骸同样不再保留 7 天 |
| `spaceQuarantine.candidateRule.requireNoDisplayName` | `false` | 曾命名但 0 活会话的空间同样算已删空间；`displayName` 写入候选，执行前一次性报给用户 |
| `quarantine.roots` | C/D/E/F 四根 | 每卷一个隔离根，按源文件所在盘选同盘根，保证 Move 是元数据改名 |
| `machineCleaner` | 对象 | 合并来源、卷配置指针、L0/L1/L2 分级、无用判据、`noEntityBackup`（只留 manifest 不留实体副本）、保留红线 |

判定仍然有效的候选条件：在 `workspaces` 表、0 活会话、至少 1 条软删会话、24h 内无写入、无体积上限。
`scan.py` 里对应实现为 `sq_require_no_name = bool(cr.get("requireNoDisplayName", True))`，默认 `True` 以兼容旧策略；只有本文件显式写 `false` 才启用严格口径。
