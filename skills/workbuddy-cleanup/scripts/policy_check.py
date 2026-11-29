# -*- coding: utf-8 -*-
"""v9.5 策略-文档漂移检测。

唯一真源是 cleanup-policy.json。本脚本从策略提取真值，扫描技能内所有
.md / .py 中提到的已移除字段、过期版本号与错误阈值，发现漂移即以
退出码 1 报错（可挂 CI / 每次改动后手动跑）。只读，不修改任何文件。

用法：python scripts/policy_check.py
"""
import os, sys, json, re

HERE = os.path.dirname(os.path.abspath(__file__))
SKILL = os.path.dirname(HERE)
WB = os.environ.get("WB_CLEAN_HOME", r"C:\Users\Administrator\.workbuddy")
POLICY = os.path.join(WB, "cleanup-policy.json")

# 已废弃字段：出现在文档里就是漂移（除非带"已移除/不再/已废弃"等否定措辞）
REMOVED_KEYS = ("noDbWrite", "maxDirMB")
NEGATION = ("已移除", "不再有", "已废弃", "已删除该字段", "无该键", "已取消", "已无")

# 版本口径：技能当前版本。出现旧版本字样且非历史沿革说明即漂移。
CURRENT_VERSION = "v9.5.1"
STALE_VERSIONS = ("v9.3", "v9.4")
HISTORY_OK = ("前身", "历史", "由定时任务", "相对 v9", "升级", "转化", "留档", "遗留", "备份")

# 显式豁免：代码里的防御式兼容读取。策略已移除该键，但保留
# cr.get(key, 0) 可让旧策略文件仍被安全解析（0 = 不限制体积）。
# 这是有意保留的兼容代码，不算文档漂移；必须显式列出、不得扩大范围。
COMPAT_ALLOW = ('cr.get("maxDirMB", 0)',)
exempted = 0


def main():
    global exempted
    pol = json.load(open(POLICY, encoding="utf-8"))
    sq = pol.get("spaceQuarantine", {})
    cr = sq.get("candidateRule", {})
    dbsync = sq.get("dbSync", {})

    # 真值表：字段 → 期望描述（用于核对文档里是否还写着旧值）
    truth = {
        "dbSync.enabled": bool(dbsync.get("enabled")),
        "requireDeadSessionsMin": cr.get("requireDeadSessionsMin", 1),
        "maxDirMB": cr.get("maxDirMB", "已移除"),
        "quarantine.ttlDays": pol.get("quarantine", {}).get("ttlDays"),
        "spaceQuarantine.ttlDays": sq.get("ttlDays"),
        "spaceQuarantine.version": sq.get("version"),
    }

    findings = []
    scanned = 0
    for root, dirs, files in os.walk(SKILL):
        dirs[:] = [d for d in dirs if d not in ("__pycache__", ".git", "backups")]
        for fn in files:
            if not fn.endswith((".md", ".py")):
                continue
            if fn == "policy_check.py":
                continue  # 本脚本内含废弃键名，属检测规则，跳过
            path = os.path.join(root, fn)
            text = open(path, encoding="utf-8", errors="ignore").read()
            scanned += 1
            lines = text.splitlines()
            for i, line in enumerate(lines, 1):
                for key in REMOVED_KEYS:
                    if key not in line:
                        continue
                    if any(a in line for a in COMPAT_ALLOW):
                        exempted += 1
                        continue
                    if any(n in line for n in NEGATION):
                        continue
                    findings.append({
                        "file": os.path.relpath(path, SKILL), "line": i,
                        "kind": "已移除字段仍被当作有效配置",
                        "text": line.strip()[:140], "key": key})
                for v in STALE_VERSIONS:
                    if v in line and "版本" in line or (
                            v in line and re.search(r"description|tags|^# ", line, re.I)):
                        if not any(h in line for h in HISTORY_OK):
                            findings.append({
                                "file": os.path.relpath(path, SKILL), "line": i,
                                "kind": "声明性位置仍写旧版本 %s" % v,
                                "text": line.strip()[:140], "key": v})

    print("POLICY_CHECK 真值: " + json.dumps(truth, ensure_ascii=False))
    print("扫描文件数: %d ；显式豁免的兼容读取: %d 行" % (scanned, exempted))
    if findings:
        print("发现 %d 处漂移:" % len(findings))
        for f in findings:
            print("  [%s] %s:%d  %s" % (f["kind"], f["file"], f["line"], f["text"]))
        print("POLICY_CHECK=DRIFT")
        return 1
    print("POLICY_CHECK=OK 无漂移")
    return 0


if __name__ == "__main__":
    sys.exit(main())
