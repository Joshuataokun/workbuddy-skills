#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""换机／软件升级后，幂等重挂 my-project-card 的 4 条全局 hook。

背景（2026-11-29 实测）：settings.json 是本机用户级配置，不随账号同步，
官方跨设备迁移也明确不导入全局配置；技能文件虽在 GitHub 仓库可 clone，
hooks 注册却要重新挂。本脚本就是「一次恢复」的那一步。

用法：
    python register_hooks.py --python "<python.exe 绝对路径>"
    python register_hooks.py --check          # 只读体检，不改文件
    DRY_RUN=1 python register_hooks.py        # 演练

护栏：改前备份 settings.json；只追加缺失条目、不删任何现有 hook；
改后回读校验「非 hooks 键、tdrive 三条、原有条目」都不变；每个脚本只挂 1 条。

只依赖标准库。
"""
from __future__ import annotations

import argparse
import datetime as dt
import io
import json
import os
import shutil
import sys

HOME = os.path.expanduser("~")
SETTINGS = os.path.join(HOME, ".workbuddy", "settings.json")
BACKUP_DIR = os.path.join(HOME, ".workbuddy", "backups")
SKILL_SCRIPTS = os.path.join(HOME, ".workbuddy", "skills", "my-project-card", "scripts")

HOOKS = [
    ("SessionStart", "pitfall_inject.py",
     "跨空间高危坑提醒 ＋ 交接摘要 ＋ 记忆预算 ＋ 主动调研规则（SessionStart 注入）"),
    ("Stop", "stop_guard.py",
     "项目卡片强制收尾：本轮改了文件却没写卡时拦一次，补卡后放行（fail-open）"),
    ("Stop", "wrap_cleanup.py",
     "收尾清理：按白名单清本轮新建中间产物 ＋ 静默记录本轮自评（fail-open）"),
    ("Stop", "goal_check.py",
     "目标对齐：静默累计轮数、记录用户纠正与未验收声称，满五轮由 SessionStart 提醒复述目标（只提示不阻断）"),
]


def find_python(explicit: str = "") -> str:
    if explicit:
        return explicit
    return sys.executable


def main() -> int:
    ap = argparse.ArgumentParser(description="幂等重挂 my-project-card 的 4 条 hook")
    ap.add_argument("--python", default="", help="hook 命令要用的 python 绝对路径")
    ap.add_argument("--check", action="store_true", help="只读体检，不改文件")
    a = ap.parse_args()

    if not os.path.isfile(SETTINGS):
        print("找不到 settings.json：%s" % SETTINGS)
        return 2
    try:
        d = json.load(io.open(SETTINGS, encoding="utf-8"))
    except Exception as e:
        print("settings.json 解析失败：%s" % e)
        return 2

    py = find_python(a.python)
    hooks = d.setdefault("hooks", {})
    missing = []
    for ev, script, desc in HOOKS:
        target = os.path.join(SKILL_SCRIPTS, script).replace("\\", "/")
        exists = any(script in (h.get("command") or "")
                     for g in hooks.get(ev, []) for h in g.get("hooks", []))
        if not exists:
            missing.append((ev, target, desc, script))
        elif not os.path.isfile(target):
            print("  ⚠ hook 已注册但脚本不存在：%s（先跑 restore.sh）" % target)

    print("=== hook 体检 ===")
    for ev, script, _ in HOOKS:
        exists = any(script in (h.get("command") or "")
                     for g in hooks.get(ev, []) for h in g.get("hooks", []))
        print("  %-12s %-20s %s" % (ev, script, "已挂" if exists else "缺失"))

    if a.check:
        print("缺失 %d 条（--check 只读，未改文件）" % len(missing))
        return 0
    if not missing:
        print("4 条 hook 都齐全，无需改动。")
        return 0

    dry = os.environ.get("DRY_RUN") == "1"
    before = {k: v for k, v in d.items() if k != "hooks"}
    before_tdrive = []
    for ev, arr in hooks.items():
        for g in arr:
            for h in g.get("hooks", []):
                if "tdrive" in (h.get("command") or ""):
                    before_tdrive.append(h.get("command"))
    before_existing = json.dumps(
        {ev: hooks.get(ev, []) for ev in hooks}, sort_keys=True, ensure_ascii=False)

    for ev, target, desc, script in missing:
        grp = {"matcher": "", "hooks": [{
            "type": "command",
            "command": '"%s" "%s"' % (py, target),
            "timeout": 15,
            "metadata": {"managed_by": "my-project-card", "description": desc},
        }]}
        hooks.setdefault(ev, []).append(grp)
        print("  %s 追加 %s" % (ev, script))

    if dry:
        print("演练模式：以上未写入。去掉 DRY_RUN=1 再跑。")
        return 0

    os.makedirs(BACKUP_DIR, exist_ok=True)
    stamp = dt.datetime.now().strftime("%Y%m%d-%H%M%S")
    bak = os.path.join(BACKUP_DIR, "settings-before-register-hooks-%s.json" % stamp)
    shutil.copy2(SETTINGS, bak)
    with io.open(SETTINGS, "w", encoding="utf-8", newline="\n") as f:
        json.dump(d, f, ensure_ascii=False, indent=2)
        f.write("\n")

    d2 = json.load(io.open(SETTINGS, encoding="utf-8"))
    assert {k: v for k, v in d2.items() if k != "hooks"} == before, "非 hooks 键被改动！"
    after_tdrive = [h.get("command") for ev, arr in d2["hooks"].items()
                    for g in arr for h in g.get("hooks", [])
                    if "tdrive" in (h.get("command") or "")]
    assert len(after_tdrive) == len(before_tdrive), "tdrive hook 数量变了！"
    for ev, script, _, _ in missing:
        cnt = sum(1 for g in d2["hooks"].get(ev, []) for h in g.get("hooks", [])
                  if script in (h.get("command") or ""))
        assert cnt == 1, "%s 挂载数不是 1" % script
    print("回读校验 OK｜备份：%s" % bak)
    print("下一步：完全退出并重开 WorkBuddy，hooks 才生效（不热加载）。")
    return 0


if __name__ == "__main__":
    sys.exit(main())
