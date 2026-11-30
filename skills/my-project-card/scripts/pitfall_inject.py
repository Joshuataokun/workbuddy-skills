#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""SessionStart hook：注入坑提醒 ＋ 交接摘要 ＋ 记忆预算 ＋ 主动调研规则。

设计约束：
- 只依赖标准库；任何异常静默退出（exit 0），绝不阻塞会话启动
- 坑索引前 N 条（约 700 字符）＋ 交接摘要（≤220 字符），总量可控
- 预算预警（v2.3.0）只在用户级/空间级 MEMORY.md 超 80% 时加一行，只读、不阻断
- 主动调研规则（v2.4.0）读 references/research-trigger.md 的 inject 块并注入；
  规则主本同时在资料库（随账号），本机副本供 hook 读取，避免依赖插件版本哈希路径
- 上次未收敛的待查项从 <空间>/.workbuddy/research-pending.json 读出并注入，随后清除
- **不读 stdin**（避免阻塞会话启动）；工作区用 os.getcwd()，与 Stop hook 的 cwd 一致
- 数据源：references/pitfalls-INDEX.md；条目数由 <!-- inject: N --> 控制
- 交接摘要来自 ~/.workbuddy/handoff-active.json 指向的 HANDOVER.md（7 天过期）
- 输出统一走 stdout.buffer 显式 UTF-8（Windows 管道默认 cp936 会乱码，2026-11-08 实测）
- 每次运行写一行日志到 ~/.workbuddy/pitfalls/inject.log
"""
import io
import os
import re
import sys
import datetime

try:
    HOME = os.path.expanduser("~")
    IDX = os.path.join(HOME, ".workbuddy", "skills", "my-project-card", "references", "pitfalls-INDEX.md")
    LOG = os.path.join(HOME, ".workbuddy", "pitfalls", "inject.log")

    RULE = os.path.join(HOME, ".workbuddy", "skills", "my-project-card", "references", "research-trigger.md")

    parts = []
    n_pit = 0
    n_hand = 0
    n_bud = 0
    n_rule = 0
    n_pending = 0
    n_goal = 0

    # ---- 1. 坑提醒 ----
    if os.path.isfile(IDX):
        text = io.open(IDX, encoding="utf-8").read()
        m = re.search(r"<!--\s*inject:\s*(\d+)\s*-->", text)
        limit = int(m.group(1)) if m else 8
        blocks = re.findall(r"###\s*\[([^\]]+)\]\s*(\S[^\n]*)\n((?:[-*][^\n]*\n?)+)", text)
        lines = []
        for cat, name, body in blocks[:limit]:
            act = ""
            for ln in body.splitlines():
                if ln.strip().startswith(("- 做法", "* 做法")):
                    act = ln.split("：", 1)[-1].split(":", 1)[-1].strip()
                    break
            if not act:
                for ln in body.splitlines():
                    if ln.strip().startswith("-"):
                        act = ln.strip().lstrip("-* ").strip()
                        break
            act = re.sub(r"\s+", " ", act)[:64]
            lines.append("[%s] %s——%s" % (cat, name.strip(), act))
        if lines:
            n_pit = len(lines)
            parts.append(
                "<pitfall-reminder>\n开工先查坑（跨空间高危，出处 卡片技能 references/pitfalls-INDEX.md，涉及对应场景必须先遵守）：\n"
                + "\n".join("%d. %s" % (i + 1, ln) for i, ln in enumerate(lines))
                + "\n</pitfall-reminder>")

    # ---- 2. 交接摘要（复用 handoff.py，import 失败不影响坑提醒）----
    try:
        sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
        import handoff
        p = handoff.active_pointer()
        if p:
            sec = handoff.parse_sections(io.open(p, encoding="utf-8").read())
            goal = " ".join(sec.get("目标", "").split())[:52]
            nxt = " ".join(sec.get("下一步", "").split())[:72]
            pending = sec.get("未决问题", "").strip()
            n_pending = 0 if pending in ("", "无") else len(
                [x for x in pending.splitlines() if x.strip().startswith(("-", "*", "1", "2", "3"))]) or 1
            s = ("<handoff>\n上次交接：%s\n下一步：%s\n未决：%d 项｜全文 %s\n</handoff>"
                 % (goal, nxt, n_pending, p.replace("/", "\\")))
            if len(s) > handoff.SUMMARY_LIMIT:
                s = s[:handoff.SUMMARY_LIMIT - 12] + "\n</handoff>"
            parts.append(s)
            n_hand = 1
    except Exception:
        pass  # 静默：交接是增强项，失败不阻塞

    # ---- 3. 记忆预算预警（v2.3.0，复用现有 hook，不新增 Stop 条目）----
    try:
        here = os.path.dirname(os.path.abspath(__file__))
        if here not in sys.path:
            sys.path.insert(0, here)
        import memory_check
        warn, txt = memory_check.budget_status()
        if warn:
            parts.append("<memory-budget>\n" + txt + "\n</memory-budget>")
            n_bud = 1
    except Exception:
        pass  # 静默：预算预警是增强项，失败不阻塞坑提醒

    # ---- 4. 主动调研规则（v2.4.0，从唯一主本正文抽取，不另存一份）----
    # 读本机副本，不碰资料库 API：插件脚本带版本哈希，升级后路径会变。
    try:
        if os.path.isfile(RULE):
            txt = io.open(RULE, encoding="utf-8").read()
            m = re.search(r"##\s*每轮收尾写自评块(.*?)##\s*本机机制", txt, re.S)
            if m:
                # 只抽「要做的事」，跳过字段定义与解释性长句
                keep = ("【自评】", "收敛=否", "先查再答", "查现成解法", "查工具",
                        "查方法论", "当场查", "查不到", "换词再搜", "不按年龄")
                lines = []
                for ln in m.group(1).splitlines():
                    s = ln.strip()
                    if not s or s.startswith(("#", ">", "```", "阈值")):
                        continue
                    s = re.sub(r"^[-*]\s*", "", s)
                    s = s.replace("`", "").replace("**", "")
                    s = re.sub(r"\s+", " ", s)
                    if len(s) < 6 or not any(k in s for k in keep):
                        continue
                    lines.append(s[:130])
                body = "\n".join(lines[:9])
                if body:
                    parts.append("<research-rule>\n" + body + "\n</research-rule>")
                    n_rule = 1
        else:
            # 主本缺失＝换机/升级后没跑恢复，确定性提示一次
            parts.append("<research-rule-missing>\n"
                         "主动调研规则主本缺失。跑一次 git clone + restore.sh + register_hooks.py 恢复，"
                         "云端主本在资料库《【常驻规则】困难与反复踩坑时主动调研》。\n"
                         "</research-rule-missing>")
    except Exception:
        pass

    # ---- 4b. hook 层技能自检：另两个 Stop 脚本是否还在 ----
    # 换机/升级后可能只装回部分脚本，这里在会话开头确定性提示一次（不阻断）。
    try:
        here = os.path.dirname(os.path.abspath(__file__))
        gone = [n for n in ("stop_guard.py", "wrap_cleanup.py", "goal_check.py")
                if not os.path.isfile(os.path.join(here, n))]
        if gone:
            parts.append("<hook-scripts-missing>\n缺失：%s。"
                         "跑 restore.sh + register_hooks.py 恢复；详见仓库《换机清单.md》。\n"
                         "</hook-scripts-missing>" % "、".join(gone))
    except Exception:
        pass

    # ---- 4c. 目标锁状态（2.5.0：只读注入，不清状态；五轮提醒由 Stop 累计）----
    try:
        here = os.path.dirname(os.path.abspath(__file__))
        if here not in sys.path:
            sys.path.insert(0, here)
        import goal_state
        gs_text = goal_state.inject_text(goal_state.load(os.getcwd()))
        if gs_text:
            parts.append(gs_text)
            n_goal = 1
    except Exception:
        pass  # 静默：目标锁是增强项，失败不阻塞坑提醒

    # ---- 5. 上次未收敛的待查项（方案 B 状态回注，读出即清）----
    try:
        here = os.path.dirname(os.path.abspath(__file__))
        if here not in sys.path:
            sys.path.insert(0, here)
        import research_state
        pend = research_state.read_pending(os.getcwd())
        s = research_state.inject_text(pend)
        if s:
            parts.append(s)
            n_pending = 1
            research_state.clear_pending(os.getcwd())
    except Exception:
        pass  # 静默：状态回注是增强项，失败不阻塞坑提醒

    if parts:
        out = "\n".join(parts) + "\n"
        buf = getattr(sys.stdout, "buffer", None)
        if buf is not None:
            buf.write(out.encode("utf-8"))
            buf.flush()
        else:
            sys.stdout.write(out)

    try:
        if os.path.isfile(LOG) and os.path.getsize(LOG) > 20000:
            os.remove(LOG)
        with io.open(LOG, "a", encoding="utf-8") as f:
            f.write("%s injected=%d handoff=%d budget=%d rule=%d pending=%d goal=%d\n" % (
                datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                n_pit, n_hand, n_bud, n_rule, n_pending, n_goal))
    except Exception:
        pass
except Exception:
    pass  # 静默失败：hook 绝不能阻塞会话
sys.exit(0)
