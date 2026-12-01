#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""换机/升级后校验：本机技能目录与 manifest.json 是否逐文件一致。

用法：
    python verify_sync.py                 # 默认校验 ~/.workbuddy/skills
    python verify_sync.py --dir D:/x/skills
    python verify_sync.py --repo .        # 校验仓库自身的 skills/

判据（与 sync.sh 生成 manifest 的算法一致）：
  - 技能目录存在
  - 文件数一致
  - 总字节一致
  - SKILL.md 的 sha256 前 16 位一致

退出码：0 = 全部一致；1 = 有差异；2 = manifest 读不到。
"""
import argparse
import hashlib
import json
import os
import sys


def sha16(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()[:16]


def dir_files(root):
    """返回 (文件数, 总字节)。排除规则与 sync.sh 的 tar --exclude 对齐，
    避免本机多出的临时/缓存文件造成误报。"""
    n = total = 0
    skip_dirs = {".git", "node_modules", "__pycache__", "reports", ".work"}
    skip_suffix = (".pyc", ".pyo", ".zip", ".tmp")
    skip_marks = (".bak-",)
    for base, dirs, files in os.walk(root):
        dirs[:] = [d for d in dirs if d not in skip_dirs]
        for fn in files:
            if fn.endswith(skip_suffix) or any(m in fn for m in skip_marks):
                continue
            fp = os.path.join(base, fn)
            try:
                total += os.path.getsize(fp)
                n += 1
            except OSError:
                pass
    return n, total


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dir", default=os.path.expanduser("~/.workbuddy/skills"),
                    help="要校验的技能目录，默认 ~/.workbuddy/skills")
    ap.add_argument("--repo", default=os.path.dirname(os.path.abspath(__file__)),
                    help="包含 manifest.json 的仓库根，默认本脚本所在目录")
    args = ap.parse_args()

    man_path = os.path.join(args.repo, "manifest.json")
    if not os.path.isfile(man_path):
        print("找不到 manifest.json: %s" % man_path)
        return 2
    man = json.load(open(man_path, encoding="utf-8"))

    print("manifest: %s" % man_path)
    print("目标目录: %s" % args.dir)
    print("期望技能数: %s" % man.get("skills_count"))
    print()

    bad = []
    for e in man.get("skills", []):
        name = e["dir"]
        d = os.path.join(args.dir, name)
        if not os.path.isdir(d):
            print("  MISSING  %-28s 目录不存在" % name)
            bad.append(name)
            continue
        n, total = dir_files(d)
        skill_md = os.path.join(d, "SKILL.md")
        h = sha16(skill_md) if os.path.isfile(skill_md) else ""
        problems = []
        if n != e.get("files"):
            problems.append("文件数 %d≠%d" % (n, e.get("files")))
        if total != e.get("bytes"):
            problems.append("字节 %d≠%d" % (total, e.get("bytes")))
        if h != e.get("sha256_of_manifest"):
            problems.append("SKILL.md sha %s≠%s" % (h or "-", e.get("sha256_of_manifest")))
        if problems:
            print("  DIFF     %-28s %s" % (name, "; ".join(problems)))
            bad.append(name)
        else:
            print("  OK       %-28s %d 文件 %d 字节" % (name, n, total))

    print()
    if bad:
        print("不一致 %d 个: %s" % (len(bad), ", ".join(bad)))
        print("处理：重新跑 restore.sh，或从仓库按 manifest 逐文件补齐。")
        return 1
    print("全部一致（%d 个技能）" % len(man.get("skills", [])))
    return 0


if __name__ == "__main__":
    sys.exit(main())
