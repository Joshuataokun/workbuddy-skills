#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""主动调研规则（方案 B）回归验收 · 整场跑在临时空间，不碰真实记忆与 hooks。"""
from __future__ import annotations

import datetime as dt
import io
import json
import os
import subprocess
import sys
import tempfile
import uuid

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCRIPTS = os.path.join(ROOT, "scripts")
sys.path.insert(0, SCRIPTS)
import research_state as rs  # noqa: E402

BASE = os.path.join(tempfile.gettempdir(), "research-accept-" + uuid.uuid4().hex[:8])
WS = os.path.join(BASE, "ws")
os.makedirs(os.path.join(WS, ".workbuddy"), exist_ok=True)
PASS = FAIL = 0


def chk(name, cond, extra=""):
    global PASS, FAIL
    if cond:
        PASS += 1
        print("  PASS  " + name)
    else:
        FAIL += 1
        print("  FAIL  " + name + ("  " + str(extra)[:160] if extra else ""))


def transcript(assistant_text):
    """造一份最小 transcript：一条 user + 一条 assistant 带自评。"""
    p = os.path.join(BASE, "t-" + uuid.uuid4().hex[:6] + ".jsonl")
    rows = [
        {"type": "message", "role": "user", "timestamp": 1795940000000,
         "content": [{"type": "text", "text": "帮我改这个"}]},
        {"type": "message", "role": "assistant", "timestamp": 1795940001000,
         "content": [{"type": "text", "text": assistant_text}]},
    ]
    with io.open(p, "w", encoding="utf-8", newline="\n") as f:
        f.write("\n".join(json.dumps(r, ensure_ascii=False) for r in rows) + "\n")
    return p


print("[1] 自评解析与阈值")
low = "做完了。\n【自评】收敛=否 把握度=0.42 理由=同一个报错第三次出现"
a = rs.parse_self_assessment(transcript(low))
chk("低把握度解析出 converged=False", a is not None and a["converged"] is False, a)
chk("把握度数值正确", a is not None and abs(a["confidence"] - 0.42) < 1e-6, a)
chk("理由保留", a is not None and "第三次" in a["reason"], a)
chk("低把握度触发", rs.is_low(a))

high = "完成。\n【自评】收敛=是 把握度=0.91 理由=测试全过"
b = rs.parse_self_assessment(transcript(high))
chk("高把握度不触发", b is not None and not rs.is_low(b), b)

c = rs.parse_self_assessment(transcript("完成。\n【自评】收敛=是 把握度=0.65 理由=还有未决"))
chk("收敛=是但把握度<0.7 仍触发", rs.is_low(c), c)

d = rs.parse_self_assessment(transcript("完成，没有自评块。"))
chk("无自评块返回 None", d is None and not rs.is_low(d), d)

e = rs.parse_self_assessment(transcript("【自评】收敛=否 把握度=abc 理由=坏格式"))
chk("坏格式不崩且返回 None", e is None, e)

p_none = os.path.join(BASE, "不存在.jsonl")
chk("transcript 不存在不崩", rs.parse_self_assessment(p_none) is None)

print("[2] 状态文件写读清与过期")
chk("写状态成功", rs.write_pending(WS, {"confidence": 0.42, "converged": False, "reason": "反复报错"}))
got = rs.read_pending(WS)
chk("读回内容一致", got is not None and abs(got["confidence"] - 0.42) < 1e-6, got)
chk("注入文本含待查提示", "先联网/GitHub 查" in rs.inject_text(got), rs.inject_text(got))
chk("空状态注入为空", rs.inject_text(None) == "")

old = rs.state_path(WS)
d0 = json.loads(io.open(old, encoding="utf-8").read())
d0["t"] = (dt.datetime.now() - dt.timedelta(days=9)).strftime("%Y-%m-%dT%H:%M:%S")
io.open(old, "w", encoding="utf-8", newline="\n").write(json.dumps(d0, ensure_ascii=False))
chk("超 7 天过期不读", rs.read_pending(WS) is None)
io.open(old, "w", encoding="utf-8", newline="\n").write("坏 JSON")
chk("状态损坏不崩", rs.read_pending(WS) is None)
rs.clear_pending(WS)
chk("清除后无文件", not os.path.isfile(old))

print("[3] Stop 静默记录自评（stdout 必须为空）")
tp = transcript("改了文件。\n【自评】收敛=否 把握度=0.3 理由=一直失败")
payload = json.dumps({"cwd": WS, "transcript_path": tp, "stop_hook_active": False,
                      "session_id": "accept"})
env = dict(os.environ, WRAP_CLEANUP_HOME=os.path.join(BASE, "home"))
r = subprocess.run([sys.executable, os.path.join(SCRIPTS, "wrap_cleanup.py")],
                   input=payload, capture_output=True, text=True, encoding="utf-8", env=env)
chk("wrap_cleanup exit=0", r.returncode == 0, r.stderr[:120])
chk("wrap_cleanup stdout 为空", r.stdout == "", repr(r.stdout[:120]))
pend = rs.read_pending(WS)
chk("低把握度写入了待查状态", pend is not None and abs(pend["confidence"] - 0.3) < 1e-6, pend)

# 高把握度不应新增状态
rs.clear_pending(WS)
tp2 = transcript("改好了。\n【自评】收敛=是 把握度=0.95 理由=验证通过")
payload2 = json.dumps({"cwd": WS, "transcript_path": tp2, "stop_hook_active": False})
r2 = subprocess.run([sys.executable, os.path.join(SCRIPTS, "wrap_cleanup.py")],
                    input=payload2, capture_output=True, text=True, encoding="utf-8", env=env)
chk("高把握度不写状态", r2.returncode == 0 and rs.read_pending(WS) is None)

print("[4] SessionStart 注入规则并回注待查")
rs.write_pending(WS, {"confidence": 0.4, "converged": False, "reason": "上次卡住"})
r3 = subprocess.run([sys.executable, os.path.join(SCRIPTS, "pitfall_inject.py")],
                    input="{}", capture_output=True, text=True, encoding="utf-8", cwd=WS)
chk("SessionStart exit=0 且 stderr 空", r3.returncode == 0 and r3.stderr == "", r3.stderr[:120])
chk("注入含 research-rule 块", "<research-rule>" in r3.stdout)
chk("注入含自评格式", "【自评】" in r3.stdout, r3.stdout[:300])
chk("注入含三类调研方向", "GitHub issues" in r3.stdout and "选型" in r3.stdout)
chk("注入含上次待查项", "<research-pending>" in r3.stdout and "上次未收敛" in r3.stdout)
chk("回注后状态已清除", rs.read_pending(WS) is None)

print("[5] 主本 / 换机资产")
rule = os.path.join(ROOT, "references", "research-trigger.md")
txt = io.open(rule, encoding="utf-8").read()
chk("规则主本存在且含阈值 0.7", "0.7" in txt)
chk("规则主本含三类方向", all(k in txt for k in ("上游 issue", "选型", "方法论")))
chk("规则主本写明不沉淀", "当场查、当场用，不沉淀" in txt)
repo = os.path.dirname(os.path.dirname(ROOT))
chk("换机清单存在", os.path.isfile(os.path.join(
    r"E:/WorkBuddy/2026-10-24-16-42-14/workbuddy-skills-repo", "换机清单.md")))
chk("register_hooks.py 存在", os.path.isfile(os.path.join(SCRIPTS, "register_hooks.py")))
restore = io.open(r"E:/WorkBuddy/2026-10-24-16-42-14/workbuddy-skills-repo/restore.sh",
                  encoding="utf-8").read()
chk("restore.sh 含 hook 体检", "register_hooks.py" in restore and "hook 注册体检" in restore)

print("[6] register_hooks 只读体检")
r4 = subprocess.run([sys.executable, os.path.join(SCRIPTS, "register_hooks.py"), "--check"],
                    capture_output=True, text=True, encoding="utf-8")
chk("--check exit=0", r4.returncode == 0, r4.stderr[:120])
chk("--check 报告 3 条齐全", "缺失 0 条" in r4.stdout, r4.stdout[:200])

print("\n结果：%d 通过 / %d 失败" % (PASS, FAIL))
print("临时目录：%s" % BASE)
sys.exit(0 if FAIL == 0 else 1)
