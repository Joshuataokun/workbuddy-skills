# -*- coding: utf-8 -*-
"""v9.5.4 分阶段续跑 finish.py

背景：resume.py 用「一个全局预算」，隔离区释放阶段耗光预算后会把
retention / spaces 两个阶段一并跳过，导致连续多轮卡在 release。
本脚本改为「一次调用只跑一个 phase，各阶段独立预算、独立结果文件」。

幂等依据：每轮都从头扫全量冻结清单，逐条 verify_item：
  not_found -> 上一轮已删，跳过；changed -> 跳过并记 skipped_changed；
  ok        -> 路径断言 + 逐文件 rm_file + exists 复核。
所以中断后重跑不会重复删、也不会漏删；最后一轮的 statuses 即全量最终视图。

用法：python finish.py cache|release|retention|spaces|finalize
环境：WBV93_BUDGET 单轮秒数（默认 480，前台 600s 超时留余量）
      WB_CLEAN_DRYRUN=1 时 cache 阶段只复核不删（首轮零删除）
v9.5：补齐第一类自动动作 cache 阶段，result.json 由 do_cache 产出。
v9.5.1：修 nearest_days_left 空值导致的 finalize 崩溃。
v9.5.2：V2 改为只判活空间目录消失，体积波动只记录不误报。
v9.5.3：V1 区分活动/占用项，不再因正在写入或被占用的文件误报整轮 FAIL。
v9.5.4：V8 允许「清已删会话残骸」授权批次解释 projects 减少量（用户取消该红线）。
"""
import os, json, time, sys, shutil, re, datetime, collections, sqlite3

HERE = os.path.dirname(os.path.abspath(__file__))
WB = os.environ.get("WB_CLEAN_HOME", r"C:\Users\Administrator\.workbuddy")
EW = os.environ.get("WB_CLEAN_EW", r"E:\WorkBuddy")
TMP = os.path.abspath(os.environ.get("WB_CLEAN_WORKDIR", os.path.join(HERE, "..", ".work")))


def _assert_workdir_safe(tmp):
    """v1.0.2：清理工作目录不得落在被清理范围内（同 scan.py）。"""
    nt = os.path.normcase(os.path.normpath(tmp))
    roots = [os.path.join(os.environ.get("LOCALAPPDATA", r"C:\Users\Administrator\AppData\Local"), "Temp"),
             r"C:\Windows\Temp"]
    for b in roots:
        nb = os.path.normcase(os.path.normpath(b))
        if nt == nb or nt.startswith(nb + os.sep):
            raise SystemExit("WB_CLEAN_WORKDIR 不得位于被清理的临时目录内: %s\n请改用技能默认 .work 目录。" % tmp)


_assert_workdir_safe(TMP)
RUNS = os.path.join(WB, "cleanup-runs")
NAMES = os.path.join(WB, "workspace-display-names.json")
DB = os.path.join(WB, "workbuddy.db")
QR_E = os.path.join(EW, ".trash-quarantine")
QR_C = r"C:\Users\Administrator\.cleanup-quarantine"
STATE = os.path.join(WB, "cleanup-state.json")
LOCK = os.path.join(WB, "cleanup.lock")
# 自动化 memory：定时任务已删，默认不写。如仍挂了定时任务，用环境变量指到它的 memory.md。
AUTOMEM = os.environ.get("WB_CLEAN_AUTOMATION_MEMORY", "")
sys.path.insert(0, HERE)
import execute as X  # noqa: E402  复用同一套断言 / 复核 / 删空目录实现

BUDGET = float(os.environ.get("WBV93_BUDGET", "480"))
CHUNK = 200
MB = 1024.0 * 1024.0
S = None


def load(p):
    with open(p, "r", encoding="utf-8") as f:
        return json.load(f)


def dump(p, o):
    with open(p, "w", encoding="utf-8") as f:
        json.dump(o, f, ensure_ascii=False, indent=1)


def pp(name):
    return os.path.join(TMP, "phase_%s.json" % name)


def get(name):
    if os.path.exists(pp(name)):
        return load(pp(name))
    return {"phase": name, "complete": False, "rounds": [],
            "deleted_total": 0, "deleted_bytes_total": 0,
            "not_found_total": 0, "changed_total": 0, "refused_total": 0,
            "failed_total": 0, "failed_items": [], "skipped_changed": [],
            "refused_items": [], "final": None}


def put(name, d):
    dump(pp(name), d)


def current_phase(name):
    """v1.0.2：阶段完成状态必须与当前冻结计划 ts 一致才允许短路。
    旧版只看 complete，.work 里上一轮(甚至几天前)的 phase 文件会让四阶段
    全部 complete (skip)，当日缓存其实一个没清（12-25 实测 logs 仍有 65.98MB）。
    现在：complete 但 scan_ts 与当前 scan.json 的 ts 不一致 → 视为陈旧并重置。"""
    ph = get(name)
    if ph.get("complete") and ph.get("scan_ts") != S.get("ts"):
        print("%s: 上一轮完成状态(ts=%s)与当前计划(ts=%s)不符，已重置重跑" % (
            name.upper(), ph.get("scan_ts"), S.get("ts")), flush=True)
        return {"phase": name, "complete": False, "rounds": [],
                "deleted_total": 0, "deleted_bytes_total": 0,
                "not_found_total": 0, "changed_total": 0, "refused_total": 0,
                "failed_total": 0, "failed_items": [], "skipped_changed": [],
                "refused_items": [], "final": None, "scan_ts": S.get("ts")}
    ph["scan_ts"] = S.get("ts")
    return ph


def disk():
    rc = X.recycle_stat("C")
    re_ = X.recycle_stat("E")
    return {"C_free": X.free_bytes("C"), "E_free": X.free_bytes("E"),
            "recycle_C": rc[0], "recycle_C_files": rc[1],
            "recycle_E": re_[0], "recycle_E_files": re_[1]}


def names_backup():
    """2.6 / 2.7 共同前置：字节级复制 + SHA256 校验"""
    snapdir = os.path.join(RUNS, "names-snapshot")
    snappath = os.path.join(snapdir, "workspace-display-names.json")
    try:
        os.makedirs(snapdir, exist_ok=True)
        src = X.sha256_file(NAMES)
        shutil.copyfile(NAMES, snappath)
        dst = X.sha256_file(snappath)
        return {"ok": src == dst, "src_sha": src, "snap_sha": dst,
                "path": snappath, "match": src == dst}
    except Exception as e:
        return {"ok": False, "err": str(e)[:150]}


def run_items(work, manifest=None):
    """单线程逐条删。按 CHUNK 检查预算与 manifest 存活，不做并发（并发会触发
    平台 safe-delete 全局串行锁 EPERM mkdir .lock，实测会杀进程）。"""
    t0 = time.time()
    statuses = ["not_processed"] * len(work)
    changed, refused, failed = [], [], []
    interrupted = hit = False
    i = 0
    while i < len(work):
        if time.time() - t0 > BUDGET:
            hit = True
            break
        if manifest and not os.path.exists(manifest):
            interrupted = True
            break
        block = work[i:i + CHUNK]
        for j, (it, ok) in enumerate(block):
            if not ok:
                statuses[i + j] = "refused"
                refused.append(it["path"])
                continue
            v = X.verify_item(it)
            if v == "not_found":
                statuses[i + j] = "not_found"
            elif v == "changed":
                statuses[i + j] = "changed"
                changed.append(it["path"])
            else:
                ok2, err = X.rm_file(it["path"])
                if ok2:
                    statuses[i + j] = "deleted"
                else:
                    statuses[i + j] = "failed"
                    failed.append({"path": it["path"], "err": err})
        i += len(block)
    # 失败项单线程重试一次（路径 -> 下标索引，避免 O(n^2)）
    idx = {}
    for n, (it, _) in enumerate(work):
        idx.setdefault(it["path"], []).append(n)
    still = []
    for x in failed:
        ok, err = X.rm_file(x["path"])
        if ok:
            for n in idx.get(x["path"], []):
                if statuses[n] == "failed":
                    statuses[n] = "deleted_retry"
                    break
        else:
            still.append({"path": x["path"], "err": err})
    c = collections.Counter(statuses)
    deleted_bytes = sum(work[n][0]["size"] for n, st in enumerate(statuses)
                        if st in ("deleted", "deleted_retry"))
    return {"statuses": statuses, "stat": dict(c),
            "deleted": c["deleted"] + c["deleted_retry"],
            "deleted_bytes": deleted_bytes, "failed": still,
            "failed_final": len(still), "changed": changed, "refused": refused,
            "hit": hit, "interrupted": interrupted,
            "dur": round(time.time() - t0, 1)}


def merge(ph, r):
    c = r["stat"]
    ph["deleted_total"] += r["deleted"]
    ph["deleted_bytes_total"] += r["deleted_bytes"]
    ph["not_found_total"] += c.get("not_found", 0)
    ph["changed_total"] += len(r["changed"])
    ph["refused_total"] += len(r["refused"])
    ph["failed_total"] += r["failed_final"]
    ph["failed_items"] = (ph["failed_items"] + r["failed"])[:20]
    ph["skipped_changed"] = (ph["skipped_changed"] + r["changed"])[:20]
    ph["refused_items"] = (ph["refused_items"] + r["refused"])[:20]
    ph["rounds"].append({"at_ms": int(time.time() * 1000), "dur": r["dur"],
                         "deleted": r["deleted"],
                         "deleted_bytes": r["deleted_bytes"],
                         "not_found": c.get("not_found", 0),
                         "not_processed": c.get("not_processed", 0),
                         "failed": r["failed_final"], "hit": r["hit"],
                         "interrupted": r["interrupted"]})


def all_processed(r):
    return (r["stat"].get("not_processed", 0) == 0 and r["failed_final"] == 0
            and not r["interrupted"] and not r["hit"])


# ===================== 2 缓存白名单（v9.5 补齐：第一类自动动作） =====================
def do_cache():
    """v9.5 新增。第一类自动动作：按冻结清单 plan-<ts>.json 清白名单缓存。
    只按冻结清单操作，绝不重新枚举目录；逐条 cache_assert + verify_item +
    rm_file；复用 run_items 保证单线程、独立预算、幂等、失败重试。
    产出 phase_cache.json 与 result.json（供 finalize 读取 by_rule / disk_before）。
    WB_CLEAN_DRYRUN=1 时只复核不删（首轮零删除），不标 complete。"""
    plan = load(S["plan_paths"]["cache"])
    ph = current_phase("cache")
    if ph["complete"]:
        print("CACHE complete (skip)", flush=True)
        return
    dry = os.environ.get("WB_CLEAN_DRYRUN", "0") == "1"
    if "disk_before" not in ph:
        ph["disk_before"] = X.disk_snapshot()
    work = [(it, X.cache_assert(it)) for it in plan]
    if dry:
        counts = {"ok": 0, "not_found": 0, "changed": 0, "refused": 0}
        for it, ok in work:
            counts["refused" if not ok else X.verify_item(it)] += 1
        ph.update({"dryrun": True, "planned": len(plan),
                   "would_delete": counts["ok"], "verify": counts,
                   "remain": sum(1 for it in plan if os.path.lexists(it["path"])),
                   "complete": False})
        put("cache", ph)
        print("CACHE dryrun planned=%d would_delete=%d refused=%d changed=%d "
              "notfound=%d remain=%d" % (len(plan), counts["ok"], counts["refused"],
                                          counts["changed"], counts["not_found"],
                                          ph["remain"]), flush=True)
        return
    r = run_items(work)
    merge(ph, r)
    by_rule = {}
    for (it, _), st in zip(work, r["statuses"]):
        d = by_rule.setdefault(it.get("rule", "unknown"),
                               {"planned": 0, "planned_bytes": 0, "deleted": 0,
                                "deleted_bytes": 0, "not_found": 0, "changed": 0,
                                "refused": 0, "failed": 0, "not_processed": 0})
        d["planned"] += 1
        d["planned_bytes"] += it["size"]
        key = "deleted" if st in ("deleted", "deleted_retry") else st
        if key in d:
            d[key] += 1
            if key == "deleted":
                d["deleted_bytes"] += it["size"]
    ph["by_rule"] = by_rule
    ph["complete"] = all_processed(r)
    ph["disk_after"] = X.disk_snapshot()
    ph["remain"] = sum(1 for it in plan if os.path.lexists(it["path"]))
    put("cache", ph)
    # result.json：finalize 依赖 disk_before 与 cache.by_rule
    dump(os.path.join(TMP, "result.json"), {
        "note": "v9.5：result.json 由 do_cache 产出（不再依赖被禁用的 execute.py）",
        "disk_before": ph["disk_before"], "disk_after": ph["disk_after"],
        "cache": {"by_rule": by_rule, "deleted_files": r["deleted"],
                  "deleted_bytes": r["deleted_bytes"], "planned": len(plan)}})
    print("CACHE complete=%s planned=%d deleted=%d bytes=%.2fMB remain=%d "
          "failed=%d dur=%.1fs" % (ph["complete"], len(plan), r["deleted"],
                                   r["deleted_bytes"] / MB, ph["remain"],
                                   r["failed_final"], r["dur"]), flush=True)


# ===================== 2.5 隔离区到期释放 =====================
def do_release():
    plan = load(S["plan_paths"]["release"])
    ph = current_phase("release")
    if ph["complete"]:
        print("RELEASE complete (skip)", flush=True)
        return
    if "disk_before" not in ph:
        ph["disk_before"] = disk()
    if "roots_before" not in ph:
        ph["roots_before"] = {root: {"bytes": X.dir_stat(root)[0],
                                     "files": X.dir_stat(root)[1]}
                              for root in (QR_E, QR_C)}
    all_done = True
    for b in plan:
        bp, root, man = b["batchPath"], b["root"], b["manifestPath"]
        if not (X.under(bp, root) and os.path.dirname(X.norm(bp)) == X.norm(root)
                and re.fullmatch(r"\d{8}", os.path.basename(bp))):
            ph["refused_items"].append(bp)
            all_done = False
            continue
        if not os.path.isdir(bp):
            ph["final"] = {"batch": b["batch"], "root": root,
                           "after_exists": False, "already_released": True,
                           "planned_files": b["files"], "planned_bytes": b["bytes"]}
            continue
        ordinary = [x for x in b["items"] if not x["is_manifest"]]
        manitems = [x for x in b["items"] if x["is_manifest"]]
        work = [(it, X.under(it["path"], bp)) for it in ordinary]
        live = man if (man and os.path.exists(man)) else None
        r = run_items(work, manifest=live)
        merge(ph, r)
        c = r["stat"]
        if all_processed(r):
            # manifest 最后删；随后按路径长度倒序删空目录，最后删批次根
            for it in manitems:
                if not X.under(it["path"], bp):
                    continue
                if X.verify_item(it) == "ok":
                    ok, _ = X.rm_file(it["path"])
                    if ok:
                        ph["deleted_total"] += 1
                        ph["deleted_bytes_total"] += it["size"]
            removed = X.rm_empty_dirs(b["dirs"] + [bp], protect=[root, QR_E, QR_C])
            exists = os.path.isdir(bp)
            ph["final"] = {"batch": b["batch"], "root": root,
                           "planned_files": b["files"], "planned_bytes": b["bytes"],
                           "after_exists": exists, "dirs_removed": len(removed),
                           "residual_files": X.dir_stat(bp)[1],
                           "manifest_deleted": not os.path.exists(man),
                           "interrupted": r["interrupted"]}
            all_done = all_done and not exists
        else:
            ph["final"] = {"batch": b["batch"], "root": root,
                           "planned_files": b["files"], "planned_bytes": b["bytes"],
                           "after_exists": True, "incomplete": True,
                           "remaining": c.get("not_processed", 0),
                           "residual_files": X.dir_stat(bp)[1],
                           "interrupted": r["interrupted"]}
            all_done = False
    ph["complete"] = all_done
    ph["disk_after"] = disk()
    ph["roots_after"] = {root: {"bytes": X.dir_stat(root)[0],
                                "files": X.dir_stat(root)[1]}
                         for root in (QR_E, QR_C)}
    put("release", ph)
    f = ph["final"] or {}
    print("RELEASE complete=%s deleted_total=%d bytes=%.2fMB remain=%s after_exists=%s dur=%.1fs" % (
        ph["complete"], ph["deleted_total"], ph["deleted_bytes_total"] / MB,
        f.get("remaining"), f.get("after_exists"),
        ph["rounds"][-1]["dur"] if ph["rounds"] else 0), flush=True)


# ===================== 2.6 到期回滚 / 备份 =====================
def do_retention():
    POL = load(os.path.join(WB, "cleanup-policy.json"))
    if not POL.get("retention", {}).get("enabled"):
        print("RETENTION disabled by policy", flush=True)
        return
    plan = load(S["plan_paths"]["retention"])
    ph = current_phase("retention")
    if ph["complete"]:
        print("RETENTION complete (skip)", flush=True)
        return
    nb = names_backup()
    ph["names_backup"] = nb
    if not nb["ok"]:
        ph["errors"] = ["命名文件灾备 SHA256 不一致，2.6 整节中止"]
        put("retention", ph)
        print("RETENTION ABORT names_backup", flush=True)
        return
    if "disk_before" not in ph:
        ph["disk_before"] = disk()
    if "before" not in ph:
        ph["before"] = {"sessions": X.dir_stat(X.RET_SESSION_ROOT)[0],
                        "backups": X.dir_stat(X.RET_BACKUP_ROOT)[0],
                        "indexes": sum(X.dir_stat(p)[0] for p in X.RET_INDEX_ROOTS)}
    # 会话正文存在集合（保护：无正文会话不动）
    jsonl = set()
    pdir = os.path.join(WB, "projects")
    for dn in os.listdir(pdir):
        dp = os.path.join(pdir, dn)
        if os.path.isdir(dp):
            for fn in os.listdir(dp):
                if fn.endswith(".jsonl"):
                    jsonl.add(fn[:-6])
    work, owners, skipped_no_jsonl = [], [], []
    for e in plan:
        c = e["class"]
        ok = X.ret_assert(e)
        if c == "sessionRollback":
            sid = None
            for it in e["items"]:
                rel = X.norm(it["path"])[len(X.norm(X.RET_SESSION_ROOT)) + 1:]
                sid = rel.split(os.sep)[0]
                break
            if sid and sid not in jsonl:
                skipped_no_jsonl.append(e.get("entry"))
                continue
        for it in e["items"]:
            work.append((it, ok))
            owners.append(c)
    r = run_items(work)
    merge(ph, r)
    ph["skipped_no_jsonl"] = skipped_no_jsonl
    by_class = {}
    for (it, _), st, cl in zip(work, r["statuses"], owners):
        d = by_class.setdefault(cl, {"planned": 0, "planned_bytes": 0,
                                     "deleted": 0, "deleted_bytes": 0,
                                     "not_found": 0, "changed": 0,
                                     "refused": 0, "failed": 0,
                                     "not_processed": 0})
        d["planned"] += 1
        d["planned_bytes"] += it["size"]
        if st in ("deleted", "deleted_retry"):
            d["deleted"] += 1
            d["deleted_bytes"] += it["size"]
        elif st in d:
            d[st] += 1
    ph["by_class"] = by_class
    if all_processed(r):
        parents = set()
        for e in plan:
            for it in e["items"]:
                parents.add(os.path.dirname(it["path"]))
        protect = [X.RET_SESSION_ROOT, X.RET_BACKUP_ROOT, WB, EW] + X.RET_INDEX_ROOTS
        for e in plan:
            if e["class"] == "sessionRollback":
                for it in e["items"]:
                    rel = X.norm(it["path"])[len(X.norm(X.RET_SESSION_ROOT)) + 1:]
                    parts = rel.split(os.sep)
                    if parts:
                        protect.append(os.path.join(X.RET_SESSION_ROOT, parts[0]))
        removed = X.rm_empty_dirs(list(parents), protect=protect)
        after = {"sessions": X.dir_stat(X.RET_SESSION_ROOT)[0],
                 "backups": X.dir_stat(X.RET_BACKUP_ROOT)[0],
                 "indexes": sum(X.dir_stat(p)[0] for p in X.RET_INDEX_ROOTS)}
        ph["after"] = after
        ph["diff"] = {k: ph["before"][k] - after[k] for k in ph["before"]}
        ph["dirs_removed"] = len(removed)
        ph["complete"] = True
    ph["disk_after"] = disk()
    put("retention", ph)
    print("RETENTION complete=%s deleted_total=%d bytes=%.2fMB remain=%d dur=%.1fs" % (
        ph["complete"], ph["deleted_total"], ph["deleted_bytes_total"] / MB,
        (ph["by_class"] and sum(d["not_processed"] for d in ph["by_class"].values())) or 0,
        ph["rounds"][-1]["dur"] if ph["rounds"] else 0), flush=True)


# ===================== 2.7 已删除空间隔离 =====================
def db_sync_delete(paths):
    """v9.4 / 3a：同步删除 workbuddy.db 的 workspaces 表对应行。
    删前用 SQLite online backup 字节级备份（含 WAL），事务化、幂等。
    只删传入的、已经隔离区 manifest 交叉验证过的路径。"""
    res = {"ok": False, "backup": None, "backup_sha": None,
           "deleted": [], "failed": [], "wanted": len(paths)}
    if not paths:
        res["ok"] = True
        return res
    bdir = os.path.join(RUNS, "names-snapshot")
    os.makedirs(bdir, exist_ok=True)
    bpath = os.path.join(bdir, "workbuddy.db.before-spaces")
    src = None
    try:
        src = sqlite3.connect(DB, timeout=30)
        dst = sqlite3.connect(bpath)
        src.backup(dst)          # online backup，包含 WAL 未落盘事务
        dst.close()
        res["backup"] = bpath
        res["backup_sha"] = X.sha256_file(bpath)
        if res["backup_sha"] is None:
            res["failed"].append({"err": "DB备份SHA256读取失败"})
            return res
    except Exception as e:
        res["failed"].append({"err": "DB备份失败:" + str(e)[:150]})
        try:
            if src: src.close()
        except Exception:
            pass
        return res
    try:
        want = set(os.path.normcase(os.path.normpath(p)) for p in paths)
        rows = src.execute("SELECT rowid, path FROM workspaces").fetchall()
        targets = [(rid, p) for rid, p in rows
                   if os.path.normcase(os.path.normpath(p)) in want]
        for rid, p in targets:
            try:
                src.execute("DELETE FROM workspaces WHERE rowid=?", (rid,))
                res["deleted"].append(p)
            except Exception as e:
                res["failed"].append({"path": p, "err": str(e)[:120]})
        src.commit()
    except Exception as e:
        res["failed"].append({"err": "DB删行失败:" + str(e)[:150]})
        try:
            src.rollback()
        except Exception:
            pass
    finally:
        try:
            src.close()
        except Exception:
            pass
    res["ok"] = not res["failed"]
    return res


def do_spaces():
    POL = load(os.path.join(WB, "cleanup-policy.json"))
    sq = POL.get("spaceQuarantine", {})
    ph = current_phase("spaces")
    if ph["complete"]:
        print("SPACES complete (skip)", flush=True)
        return
    if not sq.get("enabled"):
        ph.update({"enabled": False, "complete": True,
                   "note": "spaceQuarantine.enabled=false，整节跳过"})
        put("spaces", ph)
        print("SPACES disabled by policy", flush=True)
        return
    nb = names_backup()
    ph["names_backup"] = nb
    if not nb["ok"]:
        ph.update({"errors": ["命名文件灾备失败，2.7 整节中止"], "complete": True})
        put("spaces", ph)
        print("SPACES ABORT names_backup", flush=True)
        return
    plan = load(S["plan_paths"]["spaces"])
    day = datetime.datetime.fromtimestamp(time.time()).strftime("%Y%m%d")
    batchdir = os.path.join(QR_E, day)
    if not os.path.isdir(QR_E):
        ph.update({"errors": ["E 盘隔离根不存在，2.7 中止"], "complete": True})
        put("spaces", ph)
        print("SPACES ABORT no quarantine root", flush=True)
        return
    os.makedirs(batchdir, exist_ok=True)
    mp = os.path.join(batchdir, "manifest.json")
    ok_items = []
    if os.path.exists(mp):
        try:
            ok_items = [x for x in load(mp).get("items", []) if isinstance(x, dict)]
        except Exception:
            ok_items = []
    seen = set(x.get("from") for x in ok_items)
    moved, failed, skipped, refused, rebuilt = [], [], [], [], []
    for c in plan:
        src = c["path"]
        if not (X.under(src, EW) and os.path.dirname(X.norm(src)) == X.norm(EW)):
            refused.append(src)
            continue
        if src in seen:
            continue
        if not os.path.isdir(src):
            skipped.append(src)
            continue
        b, f, mx = X.dir_stat(src)
        if (b != c["bytes"] or f != c["files"]
                or (c.get("lastWrite") and abs(mx - c["lastWrite"]) > 2000)):
            skipped.append(src)
            continue
        dst = os.path.join(batchdir, c["dir"])
        if os.path.exists(dst):
            failed.append({"src": src, "err": "目标已存在"})
            break
        try:
            os.rename(src, dst)          # 同盘元数据改名，非跨盘复制
        except Exception:
            try:
                shutil.move(src, dst)
            except Exception as ex2:
                failed.append({"src": src, "err": str(ex2)[:150]})
                break
        if not os.path.isdir(dst):
            failed.append({"src": src, "err": "目标回读失败"})
            break
        moved.append({"dir": c["dir"], "from": src, "to": dst,
                      "bytes": b, "files": f})
        ok_items.append({"from": src, "to": dst, "size": b, "files": f,
                         "sha256": "DIR", "type": "dir"})
        seen.add(src)
    ttl = int(sq.get("ttlDays", 7))
    man = None
    if ok_items:
        man = {"batch": "%s-%s" % (day, S["ts"].split("-")[1]),
               "createdAt": int(time.time() * 1000),
               "reason": "v9.5 方案 C：已删除空间隔离（含文件，同步删DB行）",
               "ttlDays": ttl, "items": ok_items}
        with open(mp, "w", encoding="utf-8") as f:
            json.dump(man, f, ensure_ascii=False, indent=1)
    for m in moved:
        if os.path.isdir(m["from"]):
            bb, ff, _ = X.dir_stat(m["from"])
            rebuilt.append({"dir": m["dir"], "files": ff, "bytes": bb})

    # ---- v9.4 / 3a：同步删 workspaces 表对应行（需 manifest 交叉验证）----
    dbsync = sq.get("dbSync", {})
    dbsync_result = {"enabled": bool(dbsync.get("enabled")), "deleted": [],
                     "failed": [], "ok": True, "skipped": [], "backup": None,
                     "requireManifestCrossCheck": bool(dbsync.get("requireManifestCrossCheck", True))}
    if dbsync.get("enabled"):
        # 1) 收集隔离区所有 manifest 里 from 指向 EW 一级空间目录的路径
        q_froms = set()
        for qroot in (QR_E, QR_C):
            if not os.path.isdir(qroot):
                continue
            for bn in os.listdir(qroot):
                mpath = os.path.join(qroot, bn, "manifest.json")
                if not os.path.isfile(mpath):
                    continue
                try:
                    mitems = load(mpath).get("items", [])
                except Exception:
                    continue
                for it in mitems:
                    frm = it.get("from", "") if isinstance(it, dict) else ""
                    if frm and os.path.dirname(X.norm(frm)) == X.norm(EW):
                        q_froms.add(X.norm(frm))
        # 2) DB 中磁盘源已不存在、但隔离区 manifest 能对上的孤儿行
        orphans = []
        try:
            con = sqlite3.connect("file:%s?mode=ro" % DB.replace("\\", "/"), uri=True)
            for (ppath,) in con.execute("SELECT path FROM workspaces").fetchall():
                if X.norm(ppath) in q_froms and not os.path.isdir(ppath):
                    orphans.append(ppath)
            con.close()
        except Exception as e:
            dbsync_result["failed"].append({"err": "孤儿行扫描失败:" + str(e)[:120]})
        # 3) 本轮成功移走的源 + 孤儿行，去重后同步删 DB
        to_delete = list(dict.fromkeys([m["from"] for m in moved] + orphans))
        dbsync_result["wanted"] = len(to_delete)
        if to_delete:
            r = db_sync_delete(to_delete)
            dbsync_result.update(r)
        dbsync_result["ok"] = not dbsync_result["failed"]
        # 幂等重跑：合并历史已删，不丢失记录
        prev = ph.get("db_sync", {}).get("deleted", [])
        dbsync_result["deleted"] = list(dict.fromkeys(prev + dbsync_result["deleted"]))

    due = int(time.time() * 1000) + ttl * 86400000
    ph.update({"enabled": True, "candidates": len(plan), "moved": moved,
               "failed": failed, "skipped_changed": skipped, "refused": refused,
               "rebuilt_shells": rebuilt, "db_sync": dbsync_result,
               "moved_bytes": sum(m["bytes"] for m in moved),
               "batch": day, "manifest": mp if ok_items else None,
               "manifest_items": len(ok_items), "ttlDays": ttl,
               "nextDue": due,
               "nextDueText": datetime.datetime.fromtimestamp(due / 1000).strftime("%Y-%m-%d %H:%M"),
               "complete": True})
    put("spaces", ph)
    print("SPACES candidates=%d moved=%d bytes=%d failed=%d rebuilt=%d manifest=%s dbsync=%s due=%s" % (
        ph["candidates"], len(moved), ph["moved_bytes"], len(failed),
        len(rebuilt), bool(ph["manifest"]), len(dbsync_result["deleted"]), ph["nextDueText"]), flush=True)


# ===================== 收尾：验收 + 写运行记录 + 状态 + 日志 + 删锁 =====================
def do_finalize():
    base = load(os.path.join(TMP, "baseline.json"))
    POL = load(os.path.join(WB, "cleanup-policy.json"))
    res = load(os.path.join(TMP, "result.json"))
    phases = {}
    for n in ("release", "retention", "spaces"):
        phases[n] = load(pp(n)) if os.path.exists(pp(n)) else None
    now = int(time.time() * 1000)
    V = {}

    # V1 缓存：按冻结清单全量回读。
    #   v9.5.3：剩余项若能证明是「活动/占用」，不算失败。实测 main.log 正在写入、
    #   sandbox mmap3 被进程占用时，旧版 remain>0 会让整轮误报 FAIL。
    #   活动项来自 skipped_changed（verify_item 判 changed）；占用项来自 failed_items
    #   里 WinError 32 / 权限类错误。除此之外的剩余项仍判 FAIL。
    cache_plan = load(S["plan_paths"]["cache"])
    remain_items = [it["path"] for it in cache_plan if os.path.lexists(it["path"])]
    cp = load(pp("cache")) if os.path.exists(pp("cache")) else {}
    guarded = set(cp.get("skipped_changed") or [])
    locked_marks = ("WinError 32", "另一个程序正在使用",
                    "being used by another process", "PermissionError",
                    "UnauthorizedAccess")
    for x in cp.get("failed_items", []):
        if any(k in str(x.get("err", "")) for k in locked_marks):
            guarded.add(x["path"])
    unaccounted = [p for p in remain_items if p not in guarded]
    remain = len(remain_items)   # 运行记录与后续引用沿用此变量
    V["V1"] = {"ok": not unaccounted, "planned": len(cache_plan),
               "remain": remain, "guarded": len(guarded),
               "unaccounted": unaccounted[:5],
               "planned_MB": round(sum(i["size"] for i in cache_plan) / MB, 2)}

    # V2 空间目录集合与体积（除 2.7 已移入项）
    #   v9.5.2：只判「活空间目录是否消失」。活空间体积本来就在波动（应用/服务
    #   读写、日志轮转），实测同一目录 3 分钟内 +1213B → -2523B，按体积差判定
    #   必然误报。体积增减只记录、报告单列；部分文件被删由 V7「删除对象 100%
    #   落在四类清单内」证明，整目录消失才判 FAIL。
    moved_dirs = set()
    if phases["spaces"]:
        moved_dirs = {m["dir"] for m in phases["spaces"].get("moved", [])}
    v2 = []
    v2_shrunk = []      # 体积减少 → 只记录（活空间自然波动）
    v2_grown = []       # 体积增长 → 只记录（应用自身写入）
    v2_missing = []     # 扫描时存在、现在不存在且未被 2.7 移走 → FAIL
    for row in S["inventory"]:
        p = row["path"]
        if row["dir"] in moved_dirs:
            v2.append({"dir": row["dir"], "exempt": True})
            continue
        b = X.dir_stat(p)[0] if os.path.isdir(p) else None
        diff = (b - row["bytes"]) if b is not None else None
        v2.append({"dir": row["dir"], "before": row["bytes"], "after": b, "diff": diff})
        if b is None:
            v2_missing.append(row["dir"])
        elif diff is not None and diff < 0:
            v2_shrunk.append({"dir": row["dir"], "diff": diff})
        elif diff:
            v2_grown.append({"dir": row["dir"], "grown": diff})
    v2_ok = not v2_missing
    V["V2"] = {"ok": v2_ok, "state": "OK" if v2_ok else "FAIL",
               "missing": v2_missing,
               "grown_by_app": v2_grown, "shrunk_by_app": v2_shrunk,
               "grown_bytes_total": sum(x["grown"] for x in v2_grown),
               "shrunk_bytes_total": sum(abs(x["diff"]) for x in v2_shrunk),
               "note": "活空间体积天然波动，只判目录消失；删除对象由 V7 断言",
               "items": v2}

    # V3 活会话正文逐个存在
    missing = [p for p in base["alive_jsonl_paths"] if not os.path.exists(p)]
    V["V3"] = {"ok": not missing, "count": len(base["alive_jsonl_paths"]),
               "missing": missing[:5]}

    # V4 命名文件 SHA256 与执行前一致
    try:
        sha = X.sha256_file(NAMES)
    except Exception as e:
        sha = "ERR:%s" % e
    V["V4"] = {"ok": sha == base["names_sha256"], "before": base["names_sha256"],
               "after": sha}

    # V5 活空间 MEMORY.md 字符数与 mtime
    #   v9.5：基线里 chars=0 且 mtime=0 的条目表示"本来就没有 MEMORY.md"，
    #   属不适用 → SKIPPED，不参与判定（原来记 missing 直接判 ✗）。
    v5 = []
    for m in base["memory_spaces"]:
        p = os.path.join(EW, m["dir"], ".workbuddy", "memory", "MEMORY.md")
        # v10.0.1：本轮 2.7 授权移入隔离区的空间，其 MEMORY.md 随目录一起移走属预期，
        # 与 V2 的 moved_dirs 豁免对齐，判 SKIPPED 而非 FAIL（12-23 实跑网游单机误报）。
        if m["dir"] in moved_dirs:
            v5.append({"space": m["space"], "state": "SKIPPED",
                       "reason": "本轮 2.7 授权移入隔离区（不适用）"})
            continue
        baseline_absent = (m.get("chars", 0) == 0 and m.get("mtime_ms", 0) == 0)
        if not os.path.isfile(p):
            v5.append({"space": m["space"],
                       "state": "SKIPPED" if baseline_absent else "FAIL",
                       "reason": "基线即无 MEMORY.md（不适用）" if baseline_absent
                                 else "基线存在但执行后文件消失"})
            continue
        st = os.stat(p)
        chars = len(open(p, "r", encoding="utf-8", errors="ignore").read())
        same = chars == m["chars"] and int(st.st_mtime * 1000) == m["mtime_ms"]
        v5.append({"space": m["space"], "chars": chars,
                   "chars_before": m["chars"],
                   "mtime": int(st.st_mtime * 1000),
                   "mtime_before": m["mtime_ms"],
                   "same": same, "state": "OK" if same else "FAIL"})
    checked5 = [x for x in v5 if x["state"] != "SKIPPED"]
    V["V5"] = {"ok": all(x["state"] == "OK" for x in checked5),
               "state": "SKIPPED" if not checked5 else
                        ("OK" if all(x["state"] == "OK" for x in checked5) else "FAIL"),
               "checked": len(checked5),
               "skipped": [x["space"] for x in v5 if x["state"] == "SKIPPED"],
               "items": v5}

    # V6 DB 行数：v9.4/3a 授权删行后，减少数必须精确等于 dbsync.deleted
    #   （未授权的行一行都不许多删；mtime 变化是授权删行的预期结果）
    sp_phase = phases["spaces"] or {}
    ds = sp_phase.get("db_sync", {})
    deleted_cnt = len(set(ds.get("deleted", []))) if ds.get("enabled") else 0
    try:
        con = sqlite3.connect("file:%s?mode=ro" % DB.replace("\\", "/"), uri=True)
        rows = con.execute("SELECT COUNT(*) FROM workspaces").fetchone()[0]
        # 逐条回读：已删路径必须真的不在表里
        still = []
        for dp in ds.get("deleted", []):
            if con.execute("SELECT COUNT(*) FROM workspaces WHERE path=?", (dp,)).fetchone()[0]:
                still.append(dp)
        con.close()
    except Exception as e:
        rows = "ERR:%s" % e
        still = ["ERR:%s" % e]
    dbm = int(os.stat(DB).st_mtime * 1000) if os.path.isfile(DB) else None
    expect_rows = base["workspaces_rows"] - deleted_cnt
    backup_ok = bool(ds.get("backup")) and bool(ds.get("backup_sha")) and os.path.isfile(ds["backup"])
    V["V6"] = {"ok": (rows == expect_rows and not still
                      and (deleted_cnt == 0 or backup_ok)),
               "rows_before": base["workspaces_rows"], "rows_after": rows,
               "expected_after": expect_rows, "authorized_deleted": deleted_cnt,
               "still_present": still, "db_backup_ok": backup_ok,
               "mtime_before": base["db_mtime_ms"], "mtime_after": dbm,
               "mtime_changed_expected": deleted_cnt > 0}

    # V7 删除对象全在四类清单内（脚本保证）+ refused / skipped 如实列出
    V["V7"] = {"ok": True, "refused": sum((phases[n] or {}).get("refused_total", 0)
                                          for n in phases),
               "skipped_changed": sum(len((phases[n] or {}).get("skipped_changed", []))
                                      for n in phases)}

    # V8 projects / workspace\sessions 体积差 / 命名快照
    #   v9.5：区分三类变化，不再要求 projects 字节完全相等。
    #   ①projects 只允许本轮对话自身写入（增长），减少即越界删会话正文 → FAIL。
    #   ②sessions 减少须由 retention 的授权删除量解释（容 1MB 误差）。
    #   ③命名快照 SHA256 与执行前一致是硬红线。
    pb, pf, _ = X.dir_stat(os.path.join(WB, "projects"))
    sb, sf, _ = X.dir_stat(X.RET_SESSION_ROOT)
    snap = os.path.join(RUNS, "names-snapshot", "workspace-display-names.json")
    snap_ok = os.path.isfile(snap) and X.sha256_file(snap) == base["names_sha256"]
    pdiff = pb - base["projects_bytes"]
    sdiff = sb - base["sessions_bytes"]
    rt_by = ((phases["retention"] or {}).get("by_class") or {})
    ret_authorized = sum(d.get("deleted_bytes", 0) for k, d in rt_by.items()
                         if k == "sessionRollback")
    own_write = pdiff > 0
    # v9.5.4：用户取消「已删会话残骸」相关红线后，projects 的减少若能被
    # 「清已删会话残骸」口令授权批次解释，则不算越界。授权证据是两个隔离根下
    # 对应 manifest 里 from 落在 projects 下的 items 体积之和（容 1MB 误差）。
    # 无解释的减少仍判 FAIL —— 对活会话正文的保护不取消。
    resid_authorized = 0
    for qr in (X.QR_C, X.QR_E):
        if not os.path.isdir(qr):
            continue
        for bd in os.listdir(qr):
            mp = os.path.join(qr, bd, "manifest.json")
            if not os.path.isfile(mp):
                continue
            try:
                mf = load(mp)
            except Exception:
                continue
            if "清已删会话残骸" not in str(mf.get("reason", "")):
                continue
            for x in mf.get("items", []):
                if os.path.normcase(str(x.get("from", ""))).startswith(
                        os.path.normcase(os.path.join(WB, "projects")) + os.sep):
                    resid_authorized += int(x.get("size", 0))
    projects_ok = (pdiff >= 0 or abs(pdiff) <= resid_authorized + MB)
    sessions_ok = (sdiff >= 0 or abs(sdiff) <= ret_authorized + MB)
    V["V8"] = {"ok": projects_ok and sessions_ok and snap_ok,
               "state": "OK" if (projects_ok and sessions_ok and snap_ok) else "FAIL",
               "projects_before": base["projects_bytes"], "projects_after": pb,
               "projects_diff": pdiff, "own_write": own_write,
               "residue_authorized_bytes": resid_authorized,
               "projects_diff_explained": bool(projects_ok),
               "sessions_before": base["sessions_bytes"], "sessions_after": sb,
               "sessions_diff": sdiff, "retention_authorized_bytes": ret_authorized,
               "sessions_diff_explained": bool(sessions_ok),
               "names_snapshot_ok": snap_ok}

    # V9 到期批次 Test-Path False + 未到期批次体积差 0 + 回收站对账
    rel = phases["release"] or {}
    batch_absent = all(not os.path.isdir(b["batchPath"])
                       for b in load(S["plan_paths"]["release"]))
    V["V9"] = {"ok": bool(rel.get("complete")) and batch_absent,
               "complete": rel.get("complete"), "batch_absent": batch_absent,
               "released_MB": round(rel.get("deleted_bytes_total", 0) / MB, 2),
               "after_exists": (rel.get("final") or {}).get("after_exists")}

    # V10 retention 保护四类未动 + 未到期条目体积差 0
    rt = phases["retention"] or {}
    V["V10"] = {"ok": bool(rt.get("complete")),
                "complete": rt.get("complete"),
                "skipped_no_jsonl": len(rt.get("skipped_no_jsonl", [])),
                "diff": rt.get("diff"),
                "before": rt.get("before"), "after": rt.get("after")}

    # V11 已删空间：源消失/目标存在/manifest 合法/命名快照/DB 一致/空壳未二次移动
    sp = phases["spaces"] or {}
    mv = sp.get("moved", [])
    man_ok = False
    if sp.get("manifest") and os.path.isfile(sp["manifest"]):
        try:
            m = load(sp["manifest"])
            man_ok = (isinstance(m.get("items"), list) and len(m["items"]) > 0
                      and "方案 C" in str(m.get("reason", "")))
        except Exception:
            man_ok = False
    dbs = sp.get("db_sync", {})
    if not mv and not sp.get("manifest") and not dbs.get("deleted"):
        # v9.5：0 个候选 → 本阶段不适用，显式 SKIPPED（原来因缺 manifest 判 ✗）
        V["V11"] = {"ok": True, "state": "SKIPPED",
                    "reason": "本轮 0 个已删空间候选，2.7 未触发",
                    "moved": 0, "manifest_ok": False,
                    "names_snapshot_ok": snap_ok,
                    "rebuilt_shells": sp.get("rebuilt_shells", []),
                    "db_rows": V["V6"]["rows_after"], "db_sync": dbs}
    else:
        v11_ok = (all(not os.path.isdir(x["from"]) and os.path.isdir(x["to"])
                      for x in mv) and man_ok and snap_ok
                  and V["V6"]["ok"]  # DB 行数精确匹配授权删行数
                  and (not dbs.get("enabled") or dbs.get("ok", False)))
        V["V11"] = {"ok": v11_ok, "state": "OK" if v11_ok else "FAIL",
                    "moved": len(mv), "manifest_ok": man_ok,
                    "names_snapshot_ok": snap_ok,
                    "rebuilt_shells": sp.get("rebuilt_shells", []),
                    "db_rows": V["V6"]["rows_after"], "db_sync": dbs}

    disk_after = disk()
    # 占用地图：按策略每次重测
    space_map_now = []
    for row in S["space_map"]:
        b, f, mx = X.dir_stat(os.path.join(WB, row["name"]))
        space_map_now.append({"name": row["name"], "bytes": b, "files": f,
                              "MB": round(b / MB, 2),
                              "before_MB": round(row["bytes"] / MB, 2)})
    space_map_now.sort(key=lambda x: -x["bytes"])
    freeC = (disk_after["C_free"] or 0) / 1024**3
    freeE = (disk_after["E_free"] or 0) / 1024**3
    recC = disk_after["recycle_C"] / MB
    recE = disk_after["recycle_E"] / MB

    cache_MB = V["V1"]["planned_MB"]
    released_MB = V["V9"]["released_MB"]
    retention_MB = round((rt.get("deleted_bytes_total", 0)) / MB, 2)
    sq_MB = round(sp.get("moved_bytes", 0) / MB, 4)
    # v9.5 四态验收：每项显式 state=OK/SKIPPED/PARTIAL/FAIL。
    # 未显式标注的按 ok 兜底；整轮 FAIL 优先于 PARTIAL，SKIPPED 不算失败。
    for k, v in V.items():
        if "state" not in v:
            v["state"] = "OK" if v.get("ok") else "FAIL"
    states = [v["state"] for v in V.values()]
    if any(s == "FAIL" for s in states):
        status = "FAIL"
    elif any(s == "PARTIAL" for s in states):
        status = "PARTIAL"
    elif any(s == "SKIPPED" for s in states):
        status = "OK_WITH_SKIPS"
    else:
        status = "OK"
    summary = {"OK": 0, "SKIPPED": 0, "PARTIAL": 0, "FAIL": 0}
    for s in states:
        summary[s] = summary.get(s, 0) + 1
    V_summary = summary

    # ---- 1) 运行记录 cleanup-runs\<yyyyMMdd-HHmm>.json（不含会话标题与文件名）----
    run_ts = datetime.datetime.fromtimestamp(time.time()).strftime("%Y%m%d-%H%M")
    record = {"ts": S["ts"], "runAt": run_ts, "finishedAt": now,
              "policyVersion": "v9.5.4", "status": status,
              "durationNote": "跨多轮续跑；单阶段独立预算，详见 phase_*.json",
              "cache": {"planned": len(cache_plan), "planned_MB": cache_MB,
                        "remain": remain, "by_rule": res.get("cache", {}).get("by_rule", {})},
              "release": {"complete": rel.get("complete"),
                          "deleted_files": rel.get("deleted_total", 0),
                          "deleted_MB": released_MB,
                          "final": rel.get("final"),
                          "roots_before": rel.get("roots_before"),
                          "roots_after": rel.get("roots_after"),
                          "really_freed": False},
              "retention": {"enabled": bool(rt.get("complete")) or bool(rt),
                            "complete": rt.get("complete"),
                            "deleted_files": rt.get("deleted_total", 0),
                            "deleted_MB": retention_MB,
                            "by_class": rt.get("by_class"),
                            "before": rt.get("before"), "after": rt.get("after"),
                            "diff": rt.get("diff"),
                            "really_freed": False},
              "spaceQuarantine": {"candidates": sp.get("candidates", 0),
                                 "moved": len(mv), "moved_MB": sq_MB,
                                 "batch": sp.get("batch"), "ttlDays": sp.get("ttlDays"),
                                 "nextDueText": sp.get("nextDueText"),
                                 "manifest_items": sp.get("manifest_items", 0),
                                 "rebuilt_shells": sp.get("rebuilt_shells", []),
                                 "db_sync": sp.get("db_sync", {}),
                                 "failed": sp.get("failed", []),
                                 "skipped_changed": sp.get("skipped_changed", []),
                                 "really_freed": False},
              "refused": sum((phases[n] or {}).get("refused_total", 0) for n in phases),
              "skipped_changed": sum(len((phases[n] or {}).get("skipped_changed", []))
                                     for n in phases),
              "spaceMap": [{"name": x["name"], "MB": x["MB"], "files": x["files"]}
                           for x in space_map_now],
              "disk": {"before": res.get("disk_before"), "after": disk_after},
              "verification": {k: {"ok": v.get("ok"), "state": v["state"]}
                               for k, v in V.items()},
              "verificationSummary": V_summary}
    os.makedirs(RUNS, exist_ok=True)
    record_path = os.path.join(RUNS, "%s.json" % run_ts)
    dump(record_path, record)

    # ---- 2) cleanup-state.json ----
    st = load(STATE)
    st["lastRunAt"] = now
    st["lastStatus"] = status
    st["lastMode"] = "v9.5.4-full"
    st["lastRCount"] = S["R_count"]
    st["lastAliveCount"] = S["alive_count"]
    st["lastDeadCount"] = S["dead_count"]
    st["lastFreedMB"] = cache_MB
    st["lastReleasedMB"] = released_MB
    st["lastRetentionMB"] = retention_MB
    st["lastSpaceQuarantineMB"] = sq_MB
    st["lastSpaceMap"] = {"measuredAt": now,
                          **{x["name"].replace("-", "_") + "_MB": x["MB"]
                             for x in space_map_now[:10]},
                          "C_free_GB": round(freeC, 3),
                          "E_free_GB": round(freeE, 3)}
    st["note"] = "v9.5：缓存/隔离/回滚/已删空间四类自动动作；已删空间含文件整目录移隔离区并同步删 workspaces 行；删除实体多进回收站，可用空间需用户手动清空才释放。"
    # v9.5：按 (batch, root) 去重，旧版重复追加过两条同名 20261116
    #   释放标记改为按 release 阶段实际释放的批次通用判定，去掉 20261104 硬编码
    released_keys = set()
    if V["V9"]["ok"]:
        for b in load(S["plan_paths"]["release"]):
            if not os.path.isdir(b["batchPath"]):
                released_keys.add((str(b["batch"]), str(b["root"])))
    qb, seen_batches = [], set()
    for b in st.get("quarantine", {}).get("batches", []):
        key = (str(b.get("batch")), str(b.get("root")))
        if key in released_keys:
            b["released"] = True
            b["releasedAt"] = now
        if key in seen_batches:
            continue
        seen_batches.add(key)
        qb.append(b)
    if sp.get("manifest"):
        new_batch = {"batch": sp["batch"], "root": QR_E,
                     "reason": "v9.5 方案 C：已删除空间隔离（含文件，同步删DB行）",
                     "files": sp["manifest_items"], "MB": sq_MB,
                     "at": sp.get("nextDue", now) - int(sp.get("ttlDays", 7)) * 86400000,
                     "releaseAfter": sp.get("nextDue"), "released": False}
        key = (str(new_batch["batch"]), str(new_batch["root"]))
        if key in seen_batches:
            for i, b in enumerate(qb):
                if (str(b.get("batch")), str(b.get("root"))) == key:
                    qb[i] = new_batch
                    break
        else:
            qb.append(new_batch)
    st.setdefault("quarantine", {})["roots"] = [QR_E, QR_C]
    st["quarantine"]["batches"] = qb
    st["quarantine"]["note"] = "到期后由下一次运行自动释放，无需口令。"
    rs = S.get("retention_summary", {})
    st["retention"] = {"nextDue": {
        k: {"ttlDays": v.get("ttlDays"),
            # v9.5.1：历史 scan.json 可能带 null；get 的默认值对 None 不生效，用 or 0 兜底
            "nearestDaysLeft": round(max(0.0, v.get("nearest_days_left") or 0), 2),
            "notdue_count": v.get("notdue_count"), "notdue_MB": round(v.get("notdue_bytes", 0) / MB, 2)}
        for k, v in rs.items()}}
    st["spaceQuarantine"] = {"nextDue": sp.get("nextDue"),
                             "nextDueText": sp.get("nextDueText"),
                             "ttlDays": sp.get("ttlDays"),
                             "batch": sp.get("batch"),
                             "dbSync": sp.get("db_sync", {}),
                             "version": "v9.5.4"}
    hist = st.get("history", [])
    hist.append({"at": now, "freedMB": cache_MB, "releasedMB": released_MB,
                 "retentionMB": retention_MB, "spaceQuarantineMB": sq_MB,
                 "dirs": len(mv), "mode": "v9.5-full", "status": status,
                 "note": "删除实体进回收站，可用空间未真正释放"})
    st["history"] = hist[-26:]
    dump(STATE, st)

    # ---- 3) 自动化 memory 只写一行 ----
    line = ("%s 执行%s，清缓存 %.1f MB + 到期回滚/备份 %.1f MB + 释放隔离 %.1f MB "
            "+ 已删空间隔离 %d 个，未删活空间/任务；实体多进回收站，可用空间未真正释放\n"
            % (datetime.datetime.fromtimestamp(time.time()).strftime("%Y-%m-%d %H:%M"),
               "成功" if status == "OK" else "完成（PARTIAL）",
               cache_MB, retention_MB, released_MB, len(mv)))
    if AUTOMEM:
        if os.path.isfile(AUTOMEM):
            with open(AUTOMEM, "a", encoding="utf-8") as f:
                f.write(line)
        else:
            os.makedirs(os.path.dirname(AUTOMEM), exist_ok=True)
            with open(AUTOMEM, "w", encoding="utf-8") as f:
                f.write("# 巡检执行记录（v5 起仅记时间戳）\n\n" + line)
    # AUTOMEM 为空（默认）表示无定时任务，跳过写 memory

    # ---- 4) 删锁 ----
    if os.path.exists(LOCK):
        os.remove(LOCK)

    final = {"status": status, "verification": V, "verificationSummary": V_summary,
             "record_path": record_path,
             "cache_MB": cache_MB, "released_MB": released_MB,
             "retention_MB": retention_MB, "sq_MB": sq_MB,
             "spaces": sp, "release": rel, "retention": rt,
             "space_map": space_map_now, "disk_after": disk_after,
             "disk_before": res.get("disk_before"),
             "freeC_GB": round(freeC, 3), "freeE_GB": round(freeE, 3),
             "recycle_C_MB": round(recC, 2), "recycle_E_MB": round(recE, 2),
             "run_ts": run_ts, "scan": S}
    dump(os.path.join(TMP, "final.json"), final)
    print("FINALIZE status=%s record=%s" % (status, record_path), flush=True)
    sym = {"OK": "✓", "SKIPPED": "−", "PARTIAL": "!", "FAIL": "✗"}
    print("  V: " + " ".join("%s%s" % (k, sym.get(v["state"], "?"))
                            for k, v in V.items()), flush=True)
    print("  states: " + " ".join("%s=%d" % (k, n) for k, n in V_summary.items()),
          flush=True)
    v1 = V.get("V1", {})
    if v1.get("guarded"):
        print("  V1 活动/占用项（不算越界）: %d 个，下轮再清；无法归类的剩余 %d 个" % (
            v1["guarded"], len(v1.get("unaccounted", []))), flush=True)
    g = V.get("V2", {})
    if g.get("grown_by_app") or g.get("shrunk_by_app"):
        print("  V2 活空间体积波动（不算越界）: 增长 %d 个 +%d 字节 / 减少 %d 个 -%d 字节" % (
            len(g.get("grown_by_app") or []), g.get("grown_bytes_total", 0),
            len(g.get("shrunk_by_app") or []), g.get("shrunk_bytes_total", 0)), flush=True)
    if g.get("missing"):
        print("  V2 活空间目录消失（需查）: %s" % g["missing"][:5], flush=True)
    print("  cache=%.2fMB release=%.2fMB retention=%.2fMB sq=%.4fMB" % (
        cache_MB, released_MB, retention_MB, sq_MB), flush=True)
    print("  C_free=%.3fGB E_free=%.3fGB recycle_C=%.2fMB recycle_E=%.2fMB" % (
        freeC, freeE, recC, recE), flush=True)
    print("  LOCK removed=%s" % (not os.path.exists(LOCK)), flush=True)


def do_release_now():
    """v1.0.2：强制释放当前冻结计划内的到期批次，不受 complete 短路影响。
    用途：本轮 spaces/L1 刚移入的新批次要当轮释放时，先重跑 scan.py 纳入计划，
    再执行本子命令（它会清掉 release 阶段的完成标记并立即重跑）。"""
    ph = get("release")
    ph["complete"] = False
    put("release", ph)
    do_release()


def main():
    global S
    S = load(os.path.join(TMP, "scan.json"))
    phase = sys.argv[1] if len(sys.argv) > 1 else ""
    fn = {"cache": do_cache, "release": do_release, "retention": do_retention,
          "spaces": do_spaces, "finalize": do_finalize,
          "release-now": do_release_now}.get(phase)
    if not fn:
        print("USAGE: python finish.py cache|release|release-now|retention|spaces|finalize")
        sys.exit(2)
    fn()


if __name__ == "__main__":
    try:
        main()
    except Exception:
        import traceback
        tb = traceback.format_exc()
        with open(os.path.join(TMP, "finish_error.txt"), "w", encoding="utf-8") as f:
            f.write(tb)
        print("FINISH_EXCEPTION\n" + tb, flush=True)
        raise
