#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""目标锁（my-project-card 2.5.0）回归 · 全部跑在临时空间，不碰真实状态与 hooks。"""
from __future__ import annotations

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
import goal_state as gs  # noqa: E402

BASE = os.path.join(tempfile.gettempdir(), "goal-accept-" + uuid.uuid4().hex[:8])
WS = os.path.join(BASE, "ws")
os.makedirs(os.path.join(WS, ".workbuddy"), exist_ok=True)
os.makedirs(os.path.join(BASE, ".workbuddy"), exist_ok=True)
PASS = FAIL = 0


def chk(name, cond, extra=""):
    global PASS, FAIL
    if cond:
        PASS += 1
        print("  PASS  " + name)
    else:
        FAIL += 1
        print("  FAIL  " + name + ("  " + str(extra)[:160] if extra else ""))


print("[1] 目标锁只读与作废链")
chk("首次写入目标", gs.set_goal(WS, "  浏览器多端进同一局一起玩  "))
chk("原话已去多余空格", gs.load(WS)["core_goal"] == "浏览器多端进同一局一起玩")
chk("相同目标重复写不报错", gs.set_goal(WS, "浏览器多端进同一局一起玩"))
chk("不同目标直接覆盖被拒", not gs.set_goal(WS, "改成串流"))
chk("原目标未被污染", "串流" not in gs.load(WS)["core_goal"])
chk("作废链写入新目标", gs.supersede_goal(WS, "旧", "只做 PC 和手机两端", reason="用户改主意"))
chk("旧目标进撤回表", any(r.get("status") == "withdrawn" for r in gs.load(WS)["requirements"]))
chk("新目标生效", gs.load(WS)["core_goal"] == "只做 PC 和手机两端")

print("[2] 验收清单")
chk("加验收项", gs.add_acceptance(WS, "真机双端进同一局"))
chk("重复验收项拒绝", not gs.add_acceptance(WS, "真机双端进同一局"))
chk("空验收拒绝", not gs.add_acceptance(WS, "   "))
chk("标记完成带证据", gs.mark_acceptance(WS, "真机双端进同一局", "用户截图 12-01"))
d = gs.load(WS)
chk("状态变 done", d["acceptance"][0]["status"] == "done")
chk("证据留存", "12-01" in d["acceptance"][0]["evidence"])
chk("未验收声称判定", gs.claim_done_without_acceptance({"acceptance": [
    {"text": "A", "status": "done"}, {"text": "B", "status": "pending"}]}))
chk("全验收不误报", not gs.claim_done_without_acceptance({"acceptance": [
    {"text": "A", "status": "done"}]}))

print("[3] 撤回与纠正")
chk("撤回写入", gs.withdraw(WS, "控制台手机端也进"))
chk("撤回状态正确", any(r.get("text") == "控制台手机端也进"
                        and r.get("status") == "withdrawn"
                        for r in gs.load(WS)["requirements"]))
chk("纠正词识别-不是这个", gs.is_correction("不是这个，我说的是网页"))
chk("纠正词识别-偏了", gs.is_correction("方向偏了"))
chk("纠正词识别-改成", gs.is_correction("改成方案B"))
chk("普通陈述不误判", not gs.is_correction("继续按原计划做"))
gs.bump_turn(WS)
gs.bump_turn(WS)
gs.add_correction(WS, "不是这个，我说的是网页")
chk("纠正后轮数归零", gs.load(WS)["turns"] == 0)
chk("纠正原文留存", any("网页" in x for x in gs.load(WS)["corrections"]))

print("[4] 五轮复述触发")
tmpws = os.path.join(BASE, "ws2")
os.makedirs(os.path.join(tmpws, ".workbuddy"), exist_ok=True)
gs.set_goal(tmpws, "目标")
gs.withdraw(tmpws, "旧的控制台端")
for _ in range(4):
    gs.bump_turn(tmpws)
chk("四轮不触发", not gs.needs_review(gs.load(tmpws)))
gs.bump_turn(tmpws)
chk("五轮触发", gs.needs_review(gs.load(tmpws)))
txt = gs.inject_text(gs.load(tmpws))
chk("注入含原话目标", "目标" in txt)
chk("注入含复述提醒", "未复述目标" in txt)
chk("注入含撤回要求", "已撤回" in txt)
chk("无目标会话注入为空", gs.inject_text(gs.empty()) == "")

print("[5] goal_check hook 静默协议")
gs.add_acceptance(WS, "用户真机点清重进确认")  # 留一条 pending，验证未验收声称提醒
p = os.path.join(BASE, "t-" + uuid.uuid4().hex[:6] + ".jsonl")
rows = [
    {"type": "message", "role": "user", "timestamp": 1795940000000,
     "content": [{"type": "text", "text": "继续"}]},
    {"type": "message", "role": "assistant", "timestamp": 1795940001000,
     "content": [{"type": "text", "text": "已全部完成"}]},
]
with io.open(p, "w", encoding="utf-8", newline="\n") as f:
    f.write("\n".join(json.dumps(r, ensure_ascii=False) for r in rows) + "\n")
env = dict(os.environ)
env["GOAL_CHECK_HOME"] = BASE
r = subprocess.run([sys.executable, os.path.join(SCRIPTS, "goal_check.py")],
                   input=json.dumps({"cwd": WS, "transcript_path": p}),
                   capture_output=True, text=True, encoding="utf-8", env=env)
chk("hook 退出码 0", r.returncode == 0, r.stderr)
chk("hook stdout 为空", r.stdout.strip() == "", r.stdout[:200])
chk("轮数被累加", gs.load(WS)["turns"] > 0, gs.load(WS)["turns"])
lg = os.path.join(BASE, ".workbuddy", "pitfalls", "goal-check.log")
chk("日志写 unverified-claim", os.path.isfile(lg) and "unverified-claim" in io.open(lg, encoding="utf-8").read())

off = os.path.join(BASE, ".workbuddy", ".goal-check-off")
with io.open(off, "w", encoding="utf-8") as f:
    f.write("")
before = gs.load(WS)["turns"]
r2 = subprocess.run([sys.executable, os.path.join(SCRIPTS, "goal_check.py")],
                    input=json.dumps({"cwd": WS, "transcript_path": p}),
                    capture_output=True, text=True, encoding="utf-8", env=env)
chk("停用开关生效", gs.load(WS)["turns"] == before)

print("[6] 目标文件安全")
chk("状态文件只在 .workbuddy 下", gs.path_of(WS).endswith(os.path.join(".workbuddy", "goal-state.json")))
chk("不存在的工作区返回空", gs.load(os.path.join(BASE, "nope"))["core_goal"] == "")

print("\n=== 目标锁回归：%d PASS / %d FAIL ===" % (PASS, FAIL))
sys.exit(1 if FAIL else 0)
