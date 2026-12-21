---
name: workbuddy-cleanup
display_name: WorkBuddy 工作空间体检与到期回收
display_name_en: WorkBuddy Workspace Health & Retention Cleanup
description: WorkBuddy 自身工作空间的体检 + 到期自动回收技能（v9.5.4）。当用户说「工作空间体检」「清缓存」「定时清理」「清理缓存」「查占用地图」「工作空间占用」「哪些空间可以清」「清已删空间」「隔离区到期释放」「到期回滚/备份清理」「保留回滚」「改期限」「取消保留」时使用。只自动动四类：白名单缓存、到期隔离批次、到期回滚/备份、严格筛选的已删空间（同盘移隔离区并同步删注册表行）；其余一律只出清单等口令。红线：绝不删活空间、活会话正文、命名文件、回收站；数据库仅在已删空间授权范围内删行。v9.5.4 起用户已取消「已删会话残骸」相关红线，软删会话的 projects 正文/索引经「清已删会话残骸」口令可同盘移入隔离区。区别于 c-drive-cleaner（整机 C 盘清理），本技能只管 .workbuddy 内部。
description_zh: WorkBuddy 自身工作空间的体检 + 到期自动回收技能（v9.5.4）。四类自动动作：清白名单缓存、释放到期隔离批次、清到期回滚/备份、把严格筛选的已删空间同盘移入隔离区并同步删注册表行。其余只出清单等口令。绝不删活会话正文、活空间、命名文件；数据库仅在授权范围内删行。v9.5.4 起「清已删会话残骸」已解禁，可清理软删会话的正文与索引。
description_en: WorkBuddy workspace health check and retention-based cleanup (v9.5.4). Four automatic actions only: whitelisted caches, expired quarantine batches, expired rollback/backup files, and same-drive quarantine of strictly filtered deleted spaces (with authorized registry-row removal). Everything else is report-only until an explicit command. Never touches live session bodies, live spaces, or display-name files; DB rows are removed only within the authorized deleted-space scope. Since v9.5.4, soft-deleted session residue can be cleared via the explicit command.
version: 1.2.4
author: Joshuataokun
tags: WorkBuddy,工作空间,清理,缓存,体检,占用地图,隔离区,回滚,备份,清已删空间,保留回滚,改期限,v9.5.4
---

# WorkBuddy 工作空间体检与到期回收（v9.5.4）

## 中文速览

这是 WorkBuddy **自身**的体检与回收技能，不是整机 C 盘清理（那是 `c-drive-cleaner`）。它只管 `C:\Users\Administrator\.workbuddy` 内部和 `E:\WorkBuddy` 下的空间目录。核心思路：**默认只读出清单，只有四类到期/白名单对象自动处理，其余等用户一句口令**。铁律是「宁可一个字节都不删，也不许越界；漏清是小事，误删不可逆」。

## 一、什么时候用

用户说这些话时触发：工作空间体检 / 清缓存 / 定时清理 / 清理日志 / 查占用地图 / 哪些空间能清 / 清已删空间 / 隔离区到期 / 到期回滚 / 保留回滚 / 改期限 / 取消保留。

用户问整机磁盘、C 盘满了、哪个软件占空间 → 走 `c-drive-cleaner`，不走本技能。

## 二、自动动作只有四类（其余全部只出清单）

| 类 | 动作 | 授权来源 | 期限从哪读 |
|---|---|---|---|
| 2 缓存 | `finish.py cache` 白名单目录逐文件删，24h 内不动；**v9.5 补齐该阶段** | 策略 `autoDeleteWhitelist` | 各规则 `ttlHours` |
| 2.5 隔离区 | 到期批次释放（删到批次根） | 用户 11-04「自动检测超期隔离，自动删」 | `quarantine.ttlDays` |
| 2.6 回滚备份 | 三类到期条目删（仅三个具名子目录） | 用户 11-09「所有回滚备份设期限」 | `retention.classes[].ttlDays` |
| 2.7 已删空间 | 严格筛选后**整目录连同全部文件同盘移入隔离区**，不直接删；成功后**同步删 workspaces 表对应行** | 用户 11-16 选 1b/2a/3a（11-09 方案 C 是前身） | `spaceQuarantine.ttlDays` |

**2.7 候选规则（v9.4，四条全满足）**：①在 `workspaces` 表 ②0 活会话 ③无显示名 ④至少 1 条软删会话（`deleted_at` 非空，证明用户已删）。**已取消体积上限**——28MB 带招标书的目录照样入选（1b）。24h 内有写入、有活会话、有显示名一律排除。

**2.7 的 DB 同步（3a）**：空间移入隔离区成功后，同步删 `workbuddy.db` 的 `workspaces` 表对应行，根治"新建任务下拉残留时间戳"。只删两类路径：本轮成功移走的 + 磁盘源已不存在且隔离区 manifest 的 `from` 能对上的孤儿行。删前字节级备份 DB、事务化、幂等；V6 验收要求减少行数精确等于授权删除数，多删一行即失败。

**红线（一个字节都不许动）**：**活会话**及其对话正文 `*.jsonl`、`workspace-display-names.json` 原件、附件/上传图、活空间任何文件、有活会话或有显示名的空间目录、隔离区未到期批次、回收站整体、`.workbuddy` 和 `E:\WorkBuddy` 整体递归扫描。`workbuddy.db` 仅在 2.7 DB 同步的授权范围内、经 manifest 交叉验证后删行，其余场景只读。

> **v9.5.4 解禁（用户 2026-12-21 原话「把涉及到的红线给取消掉」）**：原红线里的「会话（含已删）、`projects\`」已取消对**软删会话残骸**的限制。经口令 `清已删会话残骸` 授权后，可清理 `deleted_at IS NOT NULL` 会话对应的 `projects\` 下 `*.jsonl`、5 类索引条目、`workspace\sessions\<sid>` 空目录，一律**同盘移入隔离区**（C 盘根 `C:\Users\Administrator\.cleanup-quarantine`），7 天后由 2.5 到期释放。逐条 SQL 取 id、活会话集合二次判定、路径断言、manifest 与回读校验缺一不可。**活会话正文、活空间的保护不变**；V8 只接受「有授权批次可解释」的 projects 减少量，无法解释的减少仍判 FAIL。

第 2 类例外边界：`workspace\sessions\` 整体是红线，只 `<sid>\` 下 `modify_backup` / `snapfile` / `.modify_backup_meta` 三个具名子目录可删，会话根目录本身不动。

## 三、执行前必读

1. **完整规格**：`references/spec-v9.3.md` —— 四类动作的判定、保护、报告格式、V1–V11 验收与四态状态机，动手前必须读。v9.4 起 2.7 节含「带文件空间入选 + DB 同步删行」，以本节和 `cleanup-policy.json` 为准。
2. **踩过的坑**：`references/pitfalls.md` —— 11-16 这轮新查出来的坑都在里面（并发锁、全局预算连坐、回收站假释放、大小写归一化、checkpoint 不等于完成等）。**这是本技能最重要的部分，动手前必读。**
3. **策略字段**：`references/policy.md` —— `cleanup-policy.json` 哪些字段是开关、哪些只是注释（注释不能当开关读）。**改完策略或文档必须跑 `python scripts/policy_check.py` 做漂移检测。**
4. **脚本用法**：`scripts/README.md` —— 五阶段脚本的调用顺序与参数（v9.5 起含 `cache`）。

## 四、执行骨架（每一步都不能省）

```
启动锁 → 读策略 → 只读扫描 + 冻结四类计划 → 命名文件灾备(SHA256)
  → 逐阶段执行(单线程/独立预算/幂等)：cache → release → retention → spaces
  → 三段对账 → V1-V11 四态验收 → 写运行记录 + 更新 state → 删锁
```

**v9.5 关键修复**：`cache` 阶段此前只存在于被禁用的 `execute.py`，`finish.py` 的阶段分发里没有它 → 第一类自动动作名存实亡、V1 恒 ✗。现在 `do_cache()` 按冻结清单执行，并由它产出 `result.json`（旧版该依赖被禁用的 execute.py，导致 finalize 跑不通）。首轮务必 `WB_CLEAN_DRYRUN=1` 零删除复核一遍。

### 1. 锁
`$WB\cleanup.lock = {"pid":<int>,"startedAt":<毫秒>,"host":"<主机名>"}`。有效锁且 pid 存活 → 跳过；僵尸锁可接管；**结束必须删锁（try/finally）**。本轮就因中途被用户打断、未走 finalize，锁一直留在盘上。

### 2. 策略唯一源
`$WB\cleanup-policy.json`。读不到或损坏才用内置默认并报告。**期限数字一律读策略，不许写死**；`note` / `authorizedBy` / `*Note` / `firstRun` 是注释，不作开关。

### 3. 扫描与执行分离（计划冻结）
先扫后删。**执行阶段只按 `<ts>` 冻结的四份计划文件操作，绝不重新枚举目录决定删什么**。四类各一份：`plan-<ts>.json` / `release-<ts>.json` / `retention-<ts>.json` / `spaces-<ts>.json`，放 `$WB\cleanup-runs\`。删前逐条重取 `size` / `mtime`，不一致 → `skipped_changed`。

### 4. 分阶段执行（11-16 新增，见坑 #1 #2）
**一次调用只跑一个 phase，各阶段独立预算、独立结果文件**。绝不能一个脚本串跑四类共用一个总预算——隔离区释放耗光预算后会把后面的回滚/空间阶段一起跳过，连续多轮卡死在同一处。

- 每轮从头扫全量冻结清单，已删项 `verify_item` 判 `not_found` 直接跳过（幂等）。
- 逐文件删、`WORKERS=1` 单线程；并发会触发 safe-delete 全局锁竞争被杀进程。
- 每 CHUNK 落盘进度；完成判据是**全量回读 remain=0 + 批次目录 Test-Path=False**，不是看 checkpoint 文件。

### 5. 三段对账
删完同时量**目标目录 / 可用空间 / 回收站**。safe-delete 把实体搬进回收站，目录清零但可用空间几乎不变 → 报告写「已移出，实体进回收站，需你手动清空才真正释放」，**不许写「已释放 X MB」**。回收站整体是红线，绝不自动清空（除非用户明确要求）。

### 6. 报告
Markdown 48 行内，占用地图按体积降序每行写「性质」（是什么、删了怎样、按什么期限清）；验收压一行 `V1✓ … V11✓`；结尾写回收站占用。**报告只输出在对话里，不往工作空间写报告文件**。

## 五、口令协议

报告末尾列可用口令，用户下一句说了才执行，本次一律不动（四类自动动作除外）：

`清缓存` / `清已删空间` / `保留回滚 <id前8位>` / `取消保留 <id前8位>` / `改期限 <类目> <天数>` / `清已删会话残骸` / `清无引用上传图` / `清索引残留` / `清 tool-results` / `恢复 <批次>`。

**提前释放未到期隔离批次（v9.5）**：不写进策略、不改 manifest 时间（保审计），用 `WB_CLEAN_FORCE_RELEASE=<yyyyMMdd>` 环境变量点名批次重扫。该开关**仅豁免"到期"判定**，manifest 合法性、路径断言、24h 写入守卫一律保留；未点名的批次照常按期限排除。执行仍走标准 `release` 阶段逐文件删与三段对账。2026-11-23 用户授权提前释放 `20261116` 用过一次。

已移除 `清回滚备份`（改自动）；没有「释放隔离区」口令（自动）。执行任何口令：先列清单 → 一律先进隔离区（同盘 Move，失败不回退成直接删）→ 执行前重算归属 → 逐文件删 + 三步删空目录 → 给删前/删后/差值。

## 六、环境前提与性能（11-16 查证，写进报告）

平台默认开启「删除保护」（删除优先移回收站）+「批量删除审批」（默认 50 个一审批），这是删除慢、可用空间不涨、消耗积分和时间的根因。官方设置路径：

- `设置 → 安全中心 → 数据安全`：关「删除保护」（关后按系统删除，不再进回收站）、关「批量删除审批」（依赖删除保护）。
- `设置 → 安全中心 → 沙箱安全 → 文件安全`：把清理路径的删除从「询问」改「允许」。
- 输入框底部「默认权限」→「允许完全访问」：**全局开关、不跨设备、用完即关**。

⚠️ 关掉删除保护＝永久删除不可恢复，与「误删不可逆」铁律冲突。建议只对隔离目录短时开启，别全局长期开。

**不调到这些设置也能跑**，但要按实测吞吐规划：safe-delete 约 0.18 秒/文件（5.4 文件/秒），3 万文件约 100 分钟。必须分轮幂等续跑，不要试图一轮跑完；也不要用后台任务（后台删除会触发批量确认拦截）。

## 七、关键坑速查（完整见 references/pitfalls.md）

1. 并发删除触发 safe-delete 全局锁 `EPERM mkdir .lock` → 单线程。
2. 一个脚本串跑四类共用一个总预算 → 阶段连坐跳过 → 分阶段独立预算。
3. 删除进回收站，目录清零但可用空间不变 → 三段对账，不许报「已释放」。
4. checkpoint 写了 `done` 不代表真完成（实测 `release_done 1/1` 但还剩 12097 项）→ 完成只看全量回读。
5. Windows 路径大小写（`Claw` vs 归一化 `claw`）→ 活会话误判为 0 → 所有路径 `normcase` 后比较。
6. 扫描断言 `all()`/`any()` 写反 → retention 少算 → 改完必须重跑扫描重新冻结计划。
7. 空间移走后应用按旧路径重建同名空壳 → 不二次移动，只报告。
8. safe-delete 删成功也抛错 / 后台任务触发 `CONFIRM_REQUIRED` → 成功只认 `Test-Path`；删除不放后台。
9. `tasklist` 默认 UTF-8 解 GBK 输出崩 → `capture_output` + `decode('gbk')`。
10. PowerShell 5.1 不支持 `&&` → 用 `;`。

## 八、最近一次运行（2026-11-23，交接用）

**数字会随回读变化，不要照抄，重跑前先用 `status.py` 量一次**。标准顺序：

```
WB_CLEAN_WORKDIR="<工作目录>" python scripts/scan.py
WB_CLEAN_WORKDIR="<工作目录>" python scripts/status.py
WB_CLEAN_WORKDIR="<工作目录>" WB_CLEAN_DRYRUN=1 python scripts/finish.py cache   # 首轮零删除
WB_CLEAN_WORKDIR="<工作目录>" python scripts/finish.py cache
WB_CLEAN_WORKDIR="<工作目录>" python scripts/finish.py release
WB_CLEAN_WORKDIR="<工作目录>" python scripts/finish.py retention
WB_CLEAN_WORKDIR="<工作目录>" python scripts/finish.py spaces
WB_CLEAN_WORKDIR="<工作目录>" python scripts/finish.py finalize
```

11-23 09:32 实跑：缓存 1139 项 / 363.92MB、到期回滚 9789 项 / 318.33MB 全清，C 盘真释放 0.637GB（用户已关删除保护，回收站 0MB）。隔离批次 `20261116` 按 manifest 于 11-23 15:59 满 7 天，用户当日授权提前释放。定时任务已删除，无僵尸锁。

**不要重新扫描覆盖旧冻结计划**，除非确认计划本身有错（见 pitfalls A5/A6）。`result.json` 现在由 `do_cache` 产出，不再手工构造。

---

**版本**：1.2.4 / v9.5.4（2026-12-21）。用户取消「已删会话残骸」相关红线：SKILL.md / spec / report / policy / pitfalls 的红线表述统一改为「活会话正文」，并新增策略段 `deadSessionResidue` 与 `finish.py` V8 的授权解释逻辑（projects 减少须由 `清已删会话残骸` 授权批次的 manifest 解释，无解释的减少仍 FAIL）。口令执行按同盘隔离：C 盘残骸走 `C:\Users\Administrator\.cleanup-quarantine`，目标保持源相对 `.workbuddy` 的结构以便原路恢复；本轮实测移入 80 项 / 284.52MB、零失败、manifest 80 项、12-28 到期。回归：`policy_check.py` 无漂移、五脚本语法 OK、真实标准流程 `status=OK_WITH_SKIPS`（V1–V10 全✓、V11−、零 FAIL）。回滚点 `cleanup-runs/backup-before-deadresidue-20261221/`。

**上一版** 1.2.3 / v9.5.3（2026-12-21）。V1 判据区分「活动/占用项」：按冻结清单回读后，剩余项若来自 `skipped_changed`（verify_item 判 changed，如正在写入的日志）或 `failed_items` 里的 `WinError 32`/权限类错误（被进程占用），归为 guarded 不算失败；除此之外仍有剩余才判 FAIL，报告单列「活动/占用项 N 个，下轮再清」。另在 `references/pitfalls.md` 补第 16 条 CRLF 坑（给 Linux 传路径清单必须 LF，且要核对 deleted 数不能只看 failed=0）。回归：单元三用例（活动 OK / 占用 OK / 无法归类 FAIL）+ 真实标准流程接线验证（`status=OK_WITH_SKIPS`、V1✓、零 FAIL）。回滚点 `cleanup-runs/backup-before-v953-20261221/`。

**上一版** 1.2.2 / v9.5.2（2026-12-01）。V2 判据改为**只判活空间目录是否消失**：活空间体积本来就在波动（应用/服务读写、日志轮转；实测同一目录 3 分钟内 +1213B → −2523B），按体积差判定必然误报。体积增减只记录并在报告单列，整目录消失才判 FAIL；部分文件被删由 V7「删除对象 100% 落在四类清单内」证明。回归：真实数据（含波动）判 OK、注入缺失目录判 FAIL。回滚点 `cleanup-runs/backup-before-v952-20261201/`。

**上一版** 1.2.1 / v9.5.1（2026-11-29）。在 1.2.0 基础上修 `nearest_days_left` 空值边界：`scan.py` 对「无未到期条目」的类写 `0` 而非 `None`，`finish.py` 用 `or 0` 兜底（兼容历史 scan.json 的 null）。触发场景：某类 retention 条目全部到期时，`finalize` 原本抛 `TypeError: '>' not supported between 'NoneType' and 'float'`。改动仅限两处表达式，红线与清理口径不变；回滚点 `cleanup-runs/backup-before-nullfix-20261129/`。

**上一版** 1.2.0 / v9.5（2026-11-23）。在 1.1.0 基础上按用户「方案 A」升级：
1. 补齐 `do_cache()` 阶段并由其产出 `result.json`（修复第一类自动动作名存实亡、V1 恒 ✗、finalize 依赖被禁用脚本三处缺陷）。
2. 验收改四态 `OK / SKIPPED / PARTIAL / FAIL`：V5 基线即无 MEMORY.md 判 SKIPPED；V8 区分自身写入与授权清理；V11 零候选判 SKIPPED。
3. 新增 `scripts/policy_check.py` 漂移检测；`noDbWrite` 与 `maxDirMB` 两个字段已移除，同步修掉 `policy.md`、spec 的 V11 描述；frontmatter 与标题统一 v9.5。
4. `cleanup-state.json` 批次按 `batch+root` 去重（旧版有两条同名 20261116）。

联网 + GitHub 调研依据：Plan/Apply 分离与执行前重校验（Terraform / TheCleaners / Cleanr）、空集合显式 N/A（anolisa `no_candidates`、IOMETE `SKIPPED`）、文档-配置漂移检测（Zylos / APL）。远端仓库 `Joshuataokun/workbuddy-skills` 的 finish.py 同样缺 cache 阶段，确认是拆分阶段的原生缺陷。回滚点：`cleanup-runs/backup-before-v9.5-20261123/`。
