# 目标锁与会话对齐（唯一主本）

> my-project-card 2.5.0。解决的不是"记性"，是**多轮对话里目标被早期假设污染、用户改主意后旧要求残留、验收只看局部**。
> 一手依据：Laban et al. 2025《LLMs Get Lost In Multi-Turn Conversation》(arXiv:2505.06120，20 万+对话、多轮平均掉 39%、早期假设后走错就不恢复)；
> IntentFlux/StateForge（627 案例，旧信息越多分数 0.476→0.384；显式维护当前有效需求状态升到 0.467，但不完全）；
> Reflexion（arXiv:2303.11366，文字反思写入记忆供后续复用）。

## 为什么必须有这个机制

模型天然在早期轮次做假设并过早给最终答案，之后一路沿用；用户中途改口时，旧要求不会从上下文里消失。
靠"别跑偏"这类话术无效——必须把目标写成**只读状态**、把改口写成**显式作废**、把验收写成**开工前的清单**。

## 一、目标锁（开工第一步）

1. 用户说清要做什么 → 立刻用 `goal_state.set_goal()` 把**原话**写进 `<空间>/.workbuddy/goal-state.json` 的 `core_goal`。
2. `core_goal` 只读：后续任何改口**不得直接覆盖**，必须走 `supersede_goal(old, new, reason)`——旧目标进 `requirements` 标 `withdrawn`，新原话进 `core_goal`。
3. 同一件事不新加一条并列，否则前后两个口径同时生效（与卡片 `revise` 同一条规矩）。
4. SessionStart 由 `goal_state.inject_text()` 把目标置顶注入；**每次动手前先对照这行原话**。

## 二、验收清单（开工第二步，不是收工再补）

1. 开工时就把"什么算做成"写成可验证条目：`add_acceptance(text)`，每条必须是**用户能观察的证据**——
   真机能玩、UI 看到值、用户截图确认；不接受"curl 200""容器 healthy""内部接口 101"这类局部代理指标。
2. 做完一条标一条 `mark_acceptance(text, evidence)`，evidence 写明证据来源与时间。
3. Stop 时若助手说"已完成/验收通过"但清单还有 pending → 记 `unverified-claim` 日志；下次 SessionStart 提醒。
4. **用户没抱怨 ≠ 目标达成**：只有清单全勾且证据到位才算完成。

## 三、需求状态表（用户改口时）

- 用户说"改成 B / 撤回 / 别做那个" → `withdraw()` 把旧要求标 `withdrawn`，写清原因。
- 命中纠正词（不是这个、偏了、我说的是、重来…）→ `add_correction()` 记原话，`turns` 归零，强制重新对齐。
- SessionStart 注入"已撤回要求"段，**明确不得再执行**。

## 四、五轮复述（对抗注意力衰减）

- Stop hook `goal_check.py` 每轮累加 `turns`；满 **5 轮**未复述 → 下次 SessionStart 注入 `⚠ 已 N 轮未复述目标`，
  要求先把原话目标复述一遍、确认方向仍对齐再动手。
- 复述后 `turns` 归零（把复述动作当作一次对齐事件）。

## 五、与现有三件的关系

- **卡片**：`core_goal` 取自卡片主卡"目标"节的第一条原话；`acceptance` 是卡片"待确认/验收"的机器可读副本。
  卡片写结论，goal-state 写当前有效状态；一事实只写一处，改口径两边都要走作废链。
- **Stop 守卫**：补卡拦截照旧；goal_check 不拦、只更新状态与写日志。
- **记忆预算**：状态文件在空间 `.workbuddy/`，不进 MEMORY.md，不吃 3000 字符预算。

## 六、停用与边界

- `<home>/.workbuddy/.goal-check-off` 存在 → goal_check 静默返回。
- 无 `core_goal` 的会话不打扰；个人目录/盘符根不写状态。
- 脚本异常一律 fail-open：stdout 永远为空、exit 0，绝不卡住收工。

## 七、验收脚本

`acceptance_goal.py` 覆盖：目标只读/作废链、验收勾选、撤回、纠正词识别、五轮触发、hook 静默协议。
