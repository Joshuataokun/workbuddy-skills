---
name: my-project-card
display_name: 我的项目卡片
display_name_en: My Project Card
description: 项目空间卡片（用户口语：空间卡片、技能卡片、项目卡、状态板）。一个工作空间或一个长期项目建一张卡，记目标、口径、已排除方案、进度、待办和踩过的坑；每条工作线一本分册，多个会话同时干活不会互相覆盖。用户说"更新空间技能卡片""更新空间卡片""更新卡片""卡里记一下""记到卡片""读卡""接着上次""上次做到哪了""继续上次的活""重开会话接着干""新会话继续""这个空间干到哪了""开个分册"时使用。每轮收尾自动补卡、按白名单清中间产物和测试文件、把可复用成果登记到公共区；用户说"收敛""收尾""清理中间产物""清垃圾""空间整理""交接""读交接"时同样走这套收尾。不用每次单独说一句更新卡片。用户说"压缩记忆""记忆体检""记忆预算""整理记忆"时做只读体检，出带编号的待整合清单（只出提案、不自动删，细则见 references/memory-budget.md）；会话启动时记忆超 80% 会自动提示。遇到困难、反复踩坑、把握度低时按 research-trigger.md 主动联网与 GitHub 调研，每轮末尾写自评块；会话开头由 SessionStart 注入规则与上次待查项。用户说"目标跑偏了""方向不对""验收标准不对""按原话目标来"时用 goal-lock.md 目标锁：原话只读、改口径作废旧链、先列验收清单、改主意划掉旧要求、每五轮复述。用户说"别自动打开右侧面板""不要自动打开文档"时按 no-auto-panel.md 配 permissions.deny。这是写卡片和空间收尾，不改技能文件。
description_zh: 项目空间卡片（用户口语：空间卡片、技能卡片、项目卡、状态板）。一个工作空间或一个长期项目建一张卡，记目标、口径、已排除方案、进度、待办和踩过的坑；每条工作线一本分册，多个会话同时干活不会互相覆盖。用户说"更新空间技能卡片""更新空间卡片""更新卡片""卡里记一下""记到卡片""读卡""接着上次""上次做到哪了""继续上次的活""重开会话接着干""新会话继续""这个空间干到哪了""开个分册"时使用。每轮收尾自动补卡、按白名单清中间产物和测试文件、把可复用成果登记到公共区；用户说"收敛""收尾""清理中间产物""清垃圾""空间整理""交接""读交接"时同样走这套收尾。不用每次单独说一句更新卡片。用户说"压缩记忆""记忆体检""记忆预算""整理记忆"时做只读体检，出带编号的待整合清单（只出提案、不自动删，细则见 references/memory-budget.md）；会话启动时记忆超 80% 会自动提示。遇到困难、反复踩坑、把握度低时按 research-trigger.md 主动联网与 GitHub 调研，每轮末尾写自评块；会话开头由 SessionStart 注入规则与上次待查项。用户说"目标跑偏了""方向不对""验收标准不对""按原话目标来"时用 goal-lock.md 目标锁：原话只读、改口径作废旧链、先列验收清单、改主意划掉旧要求、每五轮复述。用户说"别自动打开右侧面板""不要自动打开文档"时按 no-auto-panel.md 配 permissions.deny。这是写卡片和空间收尾，不改技能文件。
description_en: Project-space card for one workspace or long project - goal, constraints, rejected approaches, progress, todo, pitfalls; one sub-card per workstream so concurrent sessions never collide. Use when the user says update/read the space card, note it, resume from last time or a fresh session, or create a sub-card. Each turn a Stop guard prompts a card update, cleans temp artifacts from an allowlist, and registers reusable outputs. Also triggered by converge, wrap up, clean junk, handoff, compress memory or memory audit - those run a read-only MEMORY.md budget check (memory-budget.md). When stuck or low confidence, SessionStart injects proactive research and a self-assessment block (research-trigger.md). When the user says the goal drifted or acceptance is wrong, use goal-lock.md: immutable wording, supersede chain, acceptance checklist, withdraw stale requests, re-narrate every five turns. To block the right panel auto-opening, set permissions.deny present_files (no-auto-panel.md). Writes cards, not skill files.
version: 2.6.0
author: Joshuataokun
tags: 项目卡片,空间卡片,技能卡片,项目卡,状态板,主卡,分册,接着上次,跨会话,多会话,进度延续,工作面,踩过的坑,收敛,收尾,清理中间产物,交接,公共区,压缩记忆,记忆体检,记忆预算,主动调研,自评,换机恢复,目标锁,验收清单,方向跑偏,对齐目标
---

# 我的项目卡片

给**同一个项目的几条工作线**用的共享状态板。解决的不是"我一个人记不住"，而是"同时开着三个会话，A 不知道 B 刚改了什么、C 不知道 A 踩过哪个坑"。

## 一、什么时候该建卡

三条**同时**满足才建，缺一条就别建：

1. **跨会话**——这件事会持续两周以上，不是一次问完就结束；
2. **多工作面**——至少两条独立工作线（比如网页端、AI 侧、素材）；
3. **会忘**——两周后回来看，不记就想不起来当初为什么这么定。

只做一次的任务、单文件的小改动、纯问答，都不建卡。建了反而多一道动作。

## 二、结构

```
~/.workbuddy/cards/<slug>/
├── context-card.md        主卡：目标 / 口径 / 已排除方案 / 已完成 / 进度 / 待确认 / 关键位置
├── books/<工作面>.md       分册：职责 / 口径 / 已完成 / 待办 / 踩过的坑 / 关键位置
├── sessions.json          谁正在动哪个工作面（带心跳）
├── journal/YYYY-MM.ndjson 事件流：谁在什么时候记了什么，只追加不改写
└── backups/               每次写入前的快照，统一放这里
<工作区>/.workbuddy/PROJECT_CONTEXT.md   自动生成的简报，只读
~/.workbuddy/cards/.stop-guard.log      守卫判定日志（不属于任何一张卡）
~/.workbuddy/cards/.stop-guard-off      守卫总开关，文件存在即停用
~/.workbuddy/shared/INDEX.md            跨空间可复用成果索引（不重复下载）
~/.workbuddy/bin/                      跨空间可执行工具
```

**拆分口诀**：换一个工作面就说不通 → 进分册；放哪儿都成立 → 留主卡。

## 三、命令

```bash
CARD=~/.workbuddy/skills/my-project-card/card.py

# 建卡（可同时建分册，绑定工作区后自动生成简报）
python $CARD init --project "斗三张扑克" --slug poker-game \
  --books web ai assets --workspace "E:/WorkBuddy/2026-10-12-10-32-31"

# 开工：先读简报（默认四十行内，--full 看全文）
python $CARD resume --slug poker-game --workspace "<当前工作区>"

# 声明要动哪个工作面（可选，add 会自动登记，claim 用于提前打招呼）
python $CARD claim --slug poker-game --book web --note "在改发牌动画"
python $CARD release --slug poker-game

# 记一条（默认主卡；--book 写分册；--pending 进待确认）
python $CARD add --slug poker-game --section 进度 --text "258 项测试全过" \
  --quote "改完就跑一遍" --workspace "<当前工作区>"
python $CARD add --slug poker-game --book web --section 坑 \
  --text "ffmpeg 转 WebP 丢透明通道，要加 -pix_fmt"

# 改口径（旧条目自动标失效，不用手改文件）
python $CARD revise --slug poker-game --id a1b2 --text "发布改走 appId wx999"

# 补救：新条目替代某条旧记录
python $CARD add --slug poker-game --section 口径 --text "..." --supersede a1b2

# 查旧事 / 体检 / 列卡 / 建分册 / 清备份
python $CARD search --slug poker-game --keyword 透明通道
python $CARD check --slug poker-game
python $CARD list
python $CARD book --slug poker-game --name release
python $CARD gc --slug poker-game --keep 40

# 查漏：谁读过卡却没写卡 / Stop 守卫拦了几次、有没有补上
python $CARD audit
python $CARD audit --slug poker-game
```

`add` 一条命令内部依次完成：锁 → 查重 → 备份 → 写入 → 更新事件流 → 刷简报 → 打印计数。**不需要读任何报告文件。**

改了这个技能的引擎代码，跑一遍 `python scripts/acceptance.py`（含八进程并发写同一分册、Stop 守卫放行/拦截回归）。

## 四、条目标记（唯一硬规则）

```
- 【确认·YYYY-MM-DD·"用户原话"】#id 正文
- 【待确认】#id 正文
- 【已失效·YYYY-MM-DD·被 #id 替代】#id 正文
```

`#id` 由命令自动生成，用来引用和作废，不要自己编。

- 标【确认】却含推测词（应该／大概／估计／可能是／大概率…）→ 直接拒绝写入
- 明文密码／密钥／token → 拒绝，只记"凭据在哪"
- 日期在未来 → 拒绝
- 与同段已有条目几乎一字不差 → 拒绝（要保留就加 `--force`）
- 任何拒绝都**不改动文件**，原样保留，退出码非 0

## 五、开工与收尾的固定动作

**新会话第一句**（照抄即可，把 <任务> 换成实际要干的事）：

    阅读项目空间卡片，接着执行 <任务>

这句会走 `resume` 读卡 ＋ 自动核对地面真相。**新会话必须选同一个工作区目录**，否则卡片和 HANDOVER 都对不上（最易翻车一步）。

**开工**（每个会话第一件事）：

0. **重开会话 / 压缩后续接**（三步，顺序不能换）：
   ① `resume` 读卡。检测到工作区有 `.workbuddy/HANDOVER.md` 且 7 天内更新过时，简报顶部与 `resume` 输出会**自动**打出「⚠ 重开会话续接」提示（card.py 确定性输出，不靠记规则）；
   ② **读 HANDOVER 全文**——SessionStart 注入的只是 ≤220 字符摘要，HANDOVER 记的是「做到哪 / 下一步 / 未决口头事项」，属会话态，不是卡片里的长期状态；
   ③ **核对地面真相**：相关文件还在不在、`git status`、跑一遍验证，再动手。简报告诉你「当时站在哪」，实测才告诉你「现在实际如何」。
   卡片里**不要重复**抄这些内容；何时压缩、何时重开的判据表见 `references/handoff-guide.md` 第七节（唯一主本）

1. `resume` 看三块：**简报顶部「⚠ 开工先读：坑与已排除方案」**（已从主卡和各分册自动抽取，涉及对应场景必须先遵守）、谁在动哪个工作面、待办与待确认；`resume` 会往事件流写一条 `open` 留痕，不改卡片内容；
2. 简报里显示某个工作面正被别人占着 → 先跟用户说一声，或换一条线；
3. 主卡超过 `--stale-days`（默认 14 天）没更新 → 先核对口径再干，不拿旧卡直接上手。

**收尾**（一次 `add` 一条，别攒）：

1. 做完了什么 → 主卡 `完成`，或对应分册 `已完成`
2. 用户新定的规矩 → 主卡 `口径`；只对某条线成立的进分册
3. 被否的方案、踩过的坑 → 主卡 `排除`（带原因）／分册 `坑`（带现象和解法）。**坑必须带触发场景**——什么情况下该想起它；无场景的坑下个会话接不上当前动作，等于没记
4. 冒出未决问题 → `--pending` 进 `待确认`
5. 走之前 `release`，让别的会话知道这条线空出来了

### 强制收尾（v2.1.0 起，不靠自觉）

`resume` 的 `open` 留痕让用户级 `Stop` 守卫知道「这个会话碰过卡片」。守卫**不依赖技能有没有被触发、也不需要用户说一句「更新卡片」**：只要当前工作区有卡，每次助手答完都会检查，四个条件同时成立才拦一次收工，把可直接执行的补卡命令塞回对话：

1. 当前 `cwd` 能对应到一张已建的卡；
2. 本轮（最后一条用户消息之后）确实动了文件；
3. 本轮这张卡的事件流里没有 `add` / `revise` / `claim`；
4. 本轮还没被拦过（`stop_hook_active` 为 false）。

补完卡后第二次自动放行，最多多一轮，不会卡死。被提醒后仍没补卡的，记一条 `miss`，`audit` 能查出来。

- **查漏**：`python $CARD audit` → 谁读过卡没写、守卫拦了几次、提醒后仍未补卡几次。
- **停用**：在 `~/.workbuddy/cards/` 建一个空的 `.stop-guard-off` 文件，守卫立即静默放行；删掉即恢复。判定日志在 `~/.workbuddy/cards/.stop-guard.log`。
- **fail-open**：找不到卡、没有 transcript、切不出本轮边界、本轮纯只读、脚本自身出错，一律放行。守卫宁可漏拦，绝不把会话卡住。
- **生效前提**：hooks 是用户级全局配置，改完 `settings.json` **不会热加载**，要重启 WorkBuddy 或在 `/hooks` 面板审阅后才生效；本机 5 张卡、所有空间都会受影响。
- **收尾归属**：`references/wrap-routing.md` 是主本——项目状态写卡片，长期口径写空间 `MEMORY.md`，过程写当天日志，中间产物由 Stop hook 的清理脚本处理。**同一件事只写一处**；助手不自己删文件。

## 六、多会话并发的三条硬规矩

1. **先读后写**。没 `resume` 就 `add`，等于蒙着眼往别人刚写的地方盖字。
2. **一条线一个会话**。两个会话同时改同一本分册，即使不会覆盖，也会互相打乱顺序和口径。
3. **改口不要新加一条**。用 `revise` 或 `--supersede`，旧的自动标失效，历史仍能查。直接再写一条新的，下个会话会同时看到两个互相矛盾的口径。

## 七、常见误区

- **别把细节抄进主卡**。分册里有路径就够，主卡只留指针。主卡的价值与长度反相关。
- **别建"什么都装"的分册**。一本管一条线，超过一屏就该再拆。
- **别在没核对的情况下续用超期卡**。过期地图比没有地图危险。
- **别把推测写成确认**。念一遍：这句话能指回一句用户原话或一份文件吗？指不回就 `--pending`。
- **别手改卡片文件**。要改就走 `revise`，手改会让事件流和失效链断掉。
- **别为应付守卫硬凑条目**。本轮真没产生需要留存的结论，说明理由收工即可；写套话比漏记更坏。

## 八、自动收尾、清理与公共区域（v2.2.0，不用用户开口）

三件事都挂在全局 hooks 上，**不看技能有没有被触发**，用户不必每轮说「更新卡片」：

1. **补卡**：`scripts/stop_guard.py`（Stop）。本轮改了文件且卡片没写入 → 拦一次，把可直接执行的 `add` 命令塞回对话；补完第二次自动放行。纯问答、只读取、查资料不拦，也不硬凑条目。
2. **清垃圾**：`scripts/wrap_cleanup.py`（Stop）。只删本轮新建的白名单垃圾（`__pycache__` 内容、`*.pyc/*.pyo/*.tmp`、`tmp_/test_/parse_/diag_` 前缀的 json/html/xlsx/log/out）；交付物、大文件、被引用、路径越界、个人目录一律 pin。首次强制 dry-run 零删除，之后自动删、单轮 ≤10、删前备份并校验 sha256、写台账。助手**不自己删文件**。
3. **坑与交接注入**：`scripts/pitfall_inject.py`（SessionStart）注入跨空间高危坑 ＋ HANDOVER 摘要，只读注入、不写不删。

**公共区域**（可复用成果不重复下载）：

- 下载的工具放 `~/.workbuddy/bin/`，对话产生的可复用成果放 `~/.workbuddy/shared/`，两者都跨空间共用。
- 收尾时先读 `~/.workbuddy/shared/INDEX.md`：已有同款就直接用，别再下一遍。
- 判定为可复用 → 搬进公共区、在 `INDEX.md` 登记「文件名 / 来源空间 / 用途 / 日期」，并在卡片「关键位置」留一条指针。**一次性产物不进公共区**。
- 清理脚本只删垃圾、不自动搬文件；判定和搬运由助手做，避免把半成品当成果。

删不掉、拿不准、被引用的一律保留。细则与换机重注册见 `references/wrap-routing.md`（唯一主本）。

改完 hooks **不会热加载**，要重启 WorkBuddy 或在 `/hooks` 面板审阅。

## 九、记忆预算与整合（v2.3.0，只出提案不自动删）

用户说「压缩记忆」「记忆体检」「记忆预算」「整理记忆」→ 跑 `scripts/memory_check.py check`，量用户级与空间级 `MEMORY.md` 的字符／行数，出带编号的待整合清单。四类候选：失效标记、重复条目、别处已有、待核实。

- 阈值 3000 字符 / 70 行；超 80% 时由 SessionStart 的 `pitfall_inject.py` 自动提示一行，**不阻断、不新增 hook 条目**。
- `check` **只读**，绝不改文件；要改必须逐条给 `--ids` 并加 `--confirm`，删前备份 + sha256 + 写变更报告。
- **用户级 MEMORY.md 全空间共用，只读体检**；`apply --scope user` 一律拒绝，只有空间级允许 apply。
- 不做日志归档、不按年龄淘汰条目、不把 MEMORY.md 改成索引分层、不自动压缩上下文。
- 命令速查、判据、护栏与出处见 `references/memory-budget.md`（唯一主本）。

## 十、困难与反复踩坑时主动调研（v2.4.0，只提示不阻断）

再先进的大模型也有局限，网络与 GitHub 开源社区的内容是无限的；模型天然不会主动给自己加检查步骤。
所以把「遇到困难先去查」做成**可见动作**，而不是一句靠自觉的话。

- 每轮回复末尾写 `【自评】收敛=是/否 把握度=0.xx 理由=一句`（纯问答轮可省略）。
- `收敛=否` 或 `把握度 < 0.7` → 下一轮先联网／GitHub 查，再答；不硬试第 3 次。
- 三类方向全覆盖：现成解法看上游 issue／官方文档；选型看仓库活跃度；方法论看一手资料且关键结论换词再搜两次。
- **当场查、当场用、不沉淀**；查不到如实说，不拿通用知识冒充。
- 规则主本 `references/research-trigger.md`（唯一主本），**同一份同时放资料库**（云端、随账号）。
- 机制：`SessionStart` 的 `pitfall_inject.py` 注入规则摘要＋上次待查项；`Stop` 的 `wrap_cleanup.py` 静默读本轮自评、低把握度写 `<空间>/.workbuddy/research-pending.json`（7 天过期），下次会话读出后清除。**stdout 永远为空、不拦截收工**。
- **换机／升级**：规则内容随账号与 GitHub 仓库；本机 hook 注册不随账号，跑一次 `bash restore.sh`（自动调 `register_hooks.py`）再重启 WorkBuddy。3 条 hook 与 tdrive 分工见仓库《换机清单.md》。
- hook 关键路径**不读资料库 API**：插件脚本带版本哈希，软件升级后路径会变，所以只读本机副本。

## 十一、目标锁与会话对齐（v2.5.0，只提示不阻断）

解决「多轮对话方向跑偏、验收标准偏离最初目标」。一手依据：Laban et al. 2025（arXiv:2505.06120，20 万+对话、多轮掉 39%、早期假设错了就不恢复）；IntentFlux/StateForge（旧要求残留、显式维护有效需求状态有效但不完全）。

- **规则主本** `references/goal-lock.md`（唯一主本，含依据与边界），状态落 `<空间>/.workbuddy/goal-state.json`，不进 MEMORY.md。
- **开工两步**：①用 `scripts/goal_state.py` 的 `set_goal()` 把用户**原话**写进只读 `core_goal`；②`add_acceptance()` 列出可验证的验收条目——必须是用户能观察的证据（真机能玩、UI 值、截图确认），**curl 200 / 容器 healthy 不算验收**。
- **改口径必须走作废链**：`supersede_goal(old, new, reason)`，旧目标进撤回表标 `withdrawn`，不许直接覆盖、不许并列新写一条；用户说"改成/撤回/别做"时 `withdraw()` 划掉旧要求。
- **五轮复述**：`Stop` 的 `goal_check.py` 每轮累加，满 5 轮 → 下次 SessionStart 注入 `⚠ 未复述目标`，先复述原话确认方向再动手；用户纠正（不是这个/偏了/重来）自动记原话并归零。
- **未验收声称**：助手说"已完成/验收通过"但清单还有 pending → 写日志，下次会话提醒；**用户没抱怨 ≠ 目标达成**。
- 机制：SessionStart `pitfall_inject.py` 注入目标/撤回/待验收/复述提醒；Stop `goal_check.py` 只更新状态与日志，**stdout 永远为空、exit 0、不拦收工**。停用开关 `~/.workbuddy/.goal-check-off`。
- **换机／升级**：现在共 **4 条 hook**（原 3 条 + goal_check），`restore.sh` 自动调 `register_hooks.py` 幂等重挂；详见仓库《换机清单.md》与资料库《换机总入口》。
- 回归 `acceptance_goal.py` 37 项；原有 41/22/28/34 项全过。

## 十二、禁止右侧面板自动弹出（v2.6.0，软件层硬边界）

用户口径：交付只给路径、由他自行打开，不要自动在软件右侧打开任何文档。违反场景＝调用 `present_files` 等会自动弹右侧面板的工具。

- **主本** `references/no-auto-panel.md`：为什么必须软件层、两层官方机制、配置模板、验证步骤、换机登记。
- **推荐权限规则**：`~/.workbuddy/settings.json` 的 `permissions.deny` 加 `present_files`（deny 永远优先、官方建议硬边界用它）。本机 2026-12-26 已写入并**实测生效**（用户重启后确认面板不再弹出），改前备份在 `~/.workbuddy/backups/`。
- **备选 PreToolUse 钩子**：`matcher ^present_files$` + `permissionDecision=deny`，桌面版 hooks 已确认支持；权限规则不生效时退这条。
- **改 settings.json 前必须备份并征得用户确认**；改完须完全退出并重开 WorkBuddy（不热加载）。
- **换机**：该配置不随账号走，换机后须重写；登记在仓库《换机清单.md》与资料库《换机总入口》。
