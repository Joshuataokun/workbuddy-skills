# WorkBuddy 内部分册（Python 回收引擎）

本册对应原 `workbuddy-cleanup` 1.2.4 / v9.5.4，2026-12-23 起并入 `machine-cleaner`，策略升级为 v10 严格口径。只管 `C:\Users\Administrator\.workbuddy` 内部和 `E:\WorkBuddy` 下的空间目录。

## 四类自动动作（其余只出清单等口令）

| 类 | 动作 | 期限来源 |
|---|---|---|
| 缓存 | `finish.py cache` 白名单目录逐文件删，24h 内不动 | `autoDeleteWhitelist[].ttlHours` |
| 隔离区 | 到期批次释放（删到批次根） | `quarantine.ttlDays`，**现为 0** |
| 回滚备份 | 三类到期条目删（仅 `modify_backup`/`snapfile`/`.modify_backup_meta` 等具名范围） | `retention.classes[].ttlDays` |
| 已删空间 | 严格筛选后同盘移入隔离区并同步删 `workspaces` 表对应行 | `spaceQuarantine.ttlDays`，**现为 0** |

已删空间候选（v10）：①在 `workspaces` 表 ②0 活会话 ③至少 1 条软删会话 ④24h 内无写入。**显示名不再排除**，但 `displayName` 会写进候选，执行前一次性报给用户。无体积上限。

已删会话残骸：`deleted_at IS NOT NULL` 会话对应的 `projects\*.jsonl`、5 类索引条目、`workspace\sessions\<sid>` 空目录，经口令「清已删会话残骸」授权后同盘移入隔离区。活会话正文与活空间保护不变。

## v10 严格口径相对旧版的变化

- `quarantine.ttlDays = 0`：到期即释放，不再保留 7 天；`releaseRecentWriteGuardHours = 24` 默认仍保留；`WB_CLEAN_FORCE_RELEASE=<yyyyMMdd>` 重扫会同时豁免到期与该写入守卫（v10.0.1，manifest 与路径断言不豁免），release 阶段已 complete 时需先重扫纳入新批次再续跑。
- `spaceQuarantine.candidateRule.requireNoDisplayName = false`：曾命名但 0 活会话的空间同样入选。
- 确定无用的对象只留 manifest（路径/大小/sha256），**不留实体副本**。
- `quarantine.roots` 扩到 C/D/E/F 四个固定卷，按源文件所在盘选同盘隔离根。
- WorkBuddy `logs`/`traces` 只归本引擎，PS 侧白名单已移除，避免重复删。

## 执行骨架（每一步都不能省）

```
启动锁 → 读策略 → 只读扫描 + 冻结四类计划 → 命名文件灾备(SHA256)
  → 逐阶段执行(单线程/独立预算/幂等)：cache → release → retention → spaces
  → 三段对账 → V1-V11 四态验收 → 写运行记录 + 更新 state → 删锁
```

**合并后首轮必须重跑 `scan.py` 重新冻结计划，并用 `WB_CLEAN_DRYRUN=1` 零删除复核，不续跑 `cleanup-runs/` 里的旧计划**（改过扫描断言沿用旧计划会删错对象）。

- 锁：`$WB\cleanup.lock`，有效锁且 pid 存活则跳过，僵尸锁可接管，结束必须删锁。
- 策略唯一源 `~/.workbuddy/cleanup-policy.json`；期限数字一律读策略，不许写死；`note`/`authorizedBy`/`*Note`/`firstRun` 是注释不是开关。
- 执行阶段只按冻结的计划文件操作，删前逐条重取 size/mtime，不一致记 `skipped_changed`。
- 一次调用只跑一个 phase，各阶段独立预算；逐文件删、`WORKERS=1`；完成判据是全量回读 remain=0 + 批次目录 Test-Path=False，不是 checkpoint。
- 三段对账：目标目录 / 可用空间 / 回收站。删除进回收站时不许报「已释放」；回收站不自动清空，除非用户明确要求。

## 口令协议

`清缓存` / `清已删空间` / `保留回滚 <id前8位>` / `取消保留 <id前8位>` / `改期限 <类目> <天数>` / `清已删会话残骸` / `清无引用上传图` / `清索引残留` / `清 tool-results` / `恢复 <批次>`；严格口径下「按清单清」= 把 L1 清单整批执行一次，不逐个问。

## 环境前提与性能

平台默认开「删除保护」（删除优先进回收站）与「批量删除审批」，是删除慢、可用空间不涨的根因。设置路径见原说明；关掉删除保护等于永久删除不可恢复，建议只对隔离目录短时开启。safe-delete 约 0.18 秒/文件，3 万文件约 100 分钟，必须分轮幂等续跑，不要用后台任务跑删除。

## 关键坑速查（完整见 `pitfalls.md`）

并发删除触发 safe-delete 全局锁 → 单线程；一个脚本串跑四类共用预算 → 阶段连坐；删除进回收站 → 三段对账；checkpoint done 不等于完成 → 看回读；Windows 路径大小写 → 全部 normcase 后比较；扫描断言写反 → 改完必须重跑重冻结；空间移走后应用重建空壳 → 不二次移动只报告；safe-delete 删成功也抛错 → 成功只认 Test-Path；`tasklist` 输出按 GBK 解码；PowerShell 5.1 不支持 `&&`。

## 验收

注意（v10.0.1 实跑）：V5 已豁免本轮 2.7 移走的空间；**重扫后再 finalize 时 V6/V11 会误报**——基线被重扫刷新，授权删除数与「目标路径存在」判定仍取自旧阶段结果。二次验收以首次运行记录和 DB/目录实况为准，该缺陷列入待改。

V1–V11 四态 `OK / SKIPPED / PARTIAL / FAIL`，整轮取最差；V2/V4/V6/V8/V10/V11 是「没碰你东西」的证明，任一 FAIL 整轮 FAIL 并置顶。改完策略或文档必须跑 `python scripts/policy_check.py`。
