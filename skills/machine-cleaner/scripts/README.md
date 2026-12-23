# 脚本用法

四个脚本，对应「扫描 → 对账 → 分阶段执行 → 收尾」。**只读脚本随便跑；执行脚本会真删，务必先只读对账确认。**

## 环境变量

| 变量 | 默认 | 作用 |
|---|---|---|
| `WB_CLEAN_HOME` | `C:\Users\Administrator\.workbuddy` | WorkBuddy 数据根 |
| `WB_CLEAN_EW` | `E:\WorkBuddy` | 空间与 E 盘隔离根所在 |
| `WB_CLEAN_WORKDIR` | `<技能目录>/../.work` | 工作目录（scan.json / 基线 / 冻结计划结果 / phase 快照） |
| `WB_CLEAN_AUTOMATION_MEMORY` | 空（不写） | 定时任务 memory.md 路径；定时任务已删就别设 |
| `WBV93_BUDGET` | `480` | 单阶段单轮预算秒数（前台 600s 超时留余量） |
| `WB_CLEAN_DRYRUN` | `0` | 设为 `1` 时 `cache` 阶段只做路径断言与复核、零删除，不标 complete |
| `WB_CLEAN_FORCE_RELEASE` | 空 | 用户显式授权立即释放的隔离批次，逗号分隔 `yyyyMMdd`，如 `20261223`。v10.0.1 起**同时豁免到期与 24h 写入守卫**，manifest 合法性、路径断言不变；不写进策略文件，用完即止。需重跑 `scan.py` 纳入计划，且 `release` 阶段 `complete=True` 会短路，续跑前须重置该阶段状态 |

续跑 2026-11-16 的半截现场要指向旧工作目录：`export WB_CLEAN_WORKDIR="C:/Users/Administrator/AppData/Local/Temp/wbv93"`（Windows 用 `set` 或 PowerShell `$env:`）。

## 标准顺序

```bash
# 0. 启动锁：扫前写 $WB\cleanup.lock = {"pid":...,"startedAt":...,"host":...}
#    有效锁且 pid 存活 → 跳过；僵尸锁接管；结束必删（finish.py finalize 会删）

# 1. 只读扫描 + 冻结四类计划（绝不删）
python scan.py
#   产出：$WB\cleanup-runs\plan-<ts>.json / release-<ts>.json /
#         retention-<ts>.json / spaces-<ts>.json
#   产出：<workdir>\scan.json / baseline.json
#   注意：改过扫描断言必须重跑本步重新冻结，不能沿用旧计划（pitfalls A5/A6）

# 2. 只读对账（随便跑，确认计划与磁盘一致）
python status.py

# 3. 分阶段执行：一次只跑一个阶段，跑完一个再跑下一个（v9.5 起五阶段）
WB_CLEAN_DRYRUN=1 python finish.py cache    # 首轮零删除复核（强烈建议）
python finish.py cache        # 清白名单缓存，并产出 result.json
python finish.py release      # 可在多轮里反复跑，幂等，每轮独立预算
python finish.py retention
python finish.py spaces
#   每段产出 <workdir>\phase_<name>.json；单线程、逐文件、独立预算
#   完成判据：phase.complete == true（全量回读 remain=0 + 目录 Test-Path=False）
#   result.json 由 cache 阶段产出，finalize 依赖它；不要再手工构造

# 4. 收尾：验收 + 写运行记录 + 更新 state + 删锁
python finish.py finalize
#   产出 <workdir>\final.json；结果在对话里报告，不写报告文件到工作空间
#   验收四态：OK / SKIPPED / PARTIAL / FAIL；SKIPPED 不算失败

# 5. 改过策略或文档后，跑漂移检测（只读）
python policy_check.py
```

## 关键约束（改脚本前先读 pitfalls.md）

- **执行脚本会真删**。动手前先 `status.py` 看 planned/remain/missing，确认没跑偏。
- **单线程**（`WORKERS=1`）：并发会触发 safe-delete 全局锁竞争被杀进程（A1）。
- **一次调用一个阶段**：一个脚本串跑四类共用一个预算会导致后面阶段永远轮不到（A2）。
- **不要后台跑删除**：无人值守会触发 `SAFE_DELETE_BULK_CONFIRM_REQUIRED` 卡住（A8）。
- **完成看回读不看 checkpoint**：checkpoint 的 done 只表示「一批提交完」，不表示全量清零（A3）。
- **删除进回收站，目录清零 ≠ 空间释放**：三段对账，报告不写「已释放 X MB」（A4）。
- **stderr 重定向到文件**，别用 `2>$null`：safe-delete 抛错但已删也算成功，出错时要有据可查（A1/A8）。

## 已知缺口（交接状态）

- `execute.py` 是早期「一次性全执行」版本，保留作函数库（提供 `under/norm/rm_file/verify_item/rm_empty_dirs/dir_stat/disk_snapshot` 等），**不要再直接用它整批执行**——它有全局预算连坐问题（A2）。执行入口统一走 `finish.py`。
- `finish.py` 的 `do_finalize()` 里 V9/V10 验收依赖 phase 完成标志；如果某阶段没跑完就 finalize，对应验收判 `PARTIAL`/`FAIL`，如实报，不要手工改标志。
- **v9.5 已修复**：`cache` 阶段此前缺失导致第一类自动动作不执行、`result.json` 无产出、`finalize` 跑不通；V5/V8/V11 曾把"不适用/自身写入"误判 ✗。详见 SKILL.md 第八节。
- 定时任务已删除，无僵尸锁；最近一次完整运行见 SKILL.md 第八节（2026-11-23）。
