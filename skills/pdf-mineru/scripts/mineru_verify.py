# -*- coding: utf-8 -*-
"""MinerU 输出核对器（无第三方依赖，Python 3.9+）。

用途：把 `mineru-kit parse -f zip` 的结果包拆开，报告页数/表格数/图片数，
      并给出每个"待核对关键数字"在原文中出现的页码（1 基），供人工与原件比对。

用法：
  python mineru_verify.py --input OUT.zip --expect "1,234.56;30km;42.5 万元"
  python mineru_verify.py --input DIR_OR_JSON --expect "1234.56" --json-out check.json

退出码：0 = 全部待核对项都命中；1 = 有未命中项（或输入不可读）。
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import tempfile
import zipfile

PAGE_KEYS = ("page_idx", "page_index", "page_no", "page", "page_id", "page_number")
TABLE_HINTS = ("table", "table_body", "table_caption", "表格")


# ---------------------------------------------------------------- 输入装载

def load_json_from_input(path):
    """返回 (工作目录, 主数据 dict, 清单文件名列表)。支持 zip / 目录 / 单个 json。"""
    if os.path.isdir(path):
        names = sorted(os.listdir(path))
        return path, _pick_main_json(path, names), names
    if zipfile.is_zipfile(path):
        tmp = tempfile.mkdtemp(prefix="mineru_verify_")
        with zipfile.ZipFile(path) as zf:
            zf.extractall(tmp)
        names = sorted(os.listdir(tmp))
        return tmp, _pick_main_json(tmp, names), names
    if path.lower().endswith(".json"):
        with open(path, encoding="utf-8") as fh:
            return os.path.dirname(os.path.abspath(path)), json.load(fh), [os.path.basename(path)]
    raise SystemExit("输入既不是 zip、目录，也不是 .json：%s" % path)


def _pick_main_json(root, names):
    """优先 middle_json.json（含 pdf_info 页树），其次 structured_content.json。"""
    preferred = ["middle_json.json", "structured_content.json"]
    candidates = [n for n in names if n.lower().endswith(".json")]
    ordered = [n for n in preferred if n in candidates] + [n for n in candidates if n not in preferred]
    for name in ordered:
        full = os.path.join(root, name)
        try:
            with open(full, encoding="utf-8") as fh:
                data = json.load(fh)
        except (OSError, ValueError, UnicodeDecodeError):
            continue
        if isinstance(data, (dict, list)) and data:
            return data
    raise SystemExit("结果包内没有可解析的 JSON（缺 middle_json.json / structured_content.json）")


# ---------------------------------------------------------------- 页面切分

def split_pages(data):
    """归约成 [(页码0基或None, 该页所有字符串列表)]。

    优先用 MinerU 传统页树 pdf_info/page_info；否则按 page_idx 等键递归收集。
    """
    for key in ("pdf_info", "page_info", "pages"):
        pages = data.get(key) if isinstance(data, dict) else None
        if isinstance(pages, list) and pages:
            out = []
            for i, page in enumerate(pages):
                idx = None
                if isinstance(page, dict):
                    for k in PAGE_KEYS:
                        if isinstance(page.get(k), int):
                            idx = page[k]
                            break
                out.append((idx if idx is not None else i, _collect_text(page)))
            return out

    buckets = {}

    def walk(node, current):
        if isinstance(node, dict):
            nxt = current
            for k in PAGE_KEYS:
                v = node.get(k)
                if isinstance(v, int) and not isinstance(v, bool):
                    nxt = v
                    break
            for v in node.values():
                walk(v, nxt)
        elif isinstance(node, list):
            for v in node:
                walk(v, current)
        elif isinstance(node, str):
            buckets.setdefault(current, []).append(node)

    walk(data, None)
    ordered = sorted(buckets.items(), key=lambda kv: (kv[0] is None, kv[0] if kv[0] is not None else 0))
    return [(idx, texts) for idx, texts in ordered]


def _collect_text(node):
    texts = []
    stack = [node]
    while stack:
        cur = stack.pop()
        if isinstance(cur, dict):
            stack.extend(cur.values())
        elif isinstance(cur, list):
            stack.extend(cur)
        elif isinstance(cur, str):
            texts.append(cur)
    # 逆序恢复为原文档顺序（栈是后进先出）
    texts.reverse()
    return texts


# ---------------------------------------------------------------- 统计

def count_blocks(data):
    """统计表格/图片块数量（按类型字符串粗略计数）。"""
    tables = images = 0
    stack = [data]
    while stack:
        cur = stack.pop()
        if isinstance(cur, dict):
            t = str(cur.get("type") or cur.get("block_type") or "").lower()
            if "table" in t or "表格" in t:
                tables += 1
            elif "image" in t or "figure" in t or "图片" in t:
                images += 1
            stack.extend(cur.values())
        elif isinstance(cur, list):
            stack.extend(cur)
    return tables, images


def _norm_variants(text):
    """数字核对用归一化：全角转半角、去空白、去千分位逗号。"""
    table = {ord("，"): ",", ord("。"): ".", ord("．"): ".", ord("　"): " "}
    for i in range(10):
        table[ord("０") + i] = ord("0") + i
    base = text.translate(table)
    variants = {base, base.replace(",", ""), "".join(base.split()), "".join(base.replace(",", "").split())}
    return variants


def find_token(pages, token):
    """返回 (命中页码列表1基, 每页命中处上下文)。"""
    token_variants = {t for t in _norm_variants(token) if t}
    hits, snippets = [], []
    for idx, texts in pages:
        joined = "\n".join(texts)
        hay = _norm_variants(joined)
        matched = False
        for tv in token_variants:
            for hv in hay:
                pos = hv.find(tv)
                if pos >= 0:
                    matched = True
                    start = max(0, pos - 40)
                    snippets.append(hv[start:pos + len(tv) + 40].replace("\n", " "))
                    break
            if matched:
                break
        if matched:
            hits.append((idx + 1) if isinstance(idx, int) else 1)
    return hits, snippets[:2]


# ---------------------------------------------------------------- 主流程

def main(argv=None):
    ap = argparse.ArgumentParser(description="核对 MinerU 解析结果：页数/表格/关键数字页码")
    ap.add_argument("--input", required=True, help="zip 结果包、解压目录，或 middle_json.json")
    ap.add_argument("--expect", default="", help="待核对关键数字，多个用 ; 分隔")
    ap.add_argument("--json-out", default="", help="把核对结果另存为 JSON")
    args = ap.parse_args(argv)

    root, data, names = load_json_from_input(args.input)
    pages = split_pages(data)
    tables, images = count_blocks(data)
    page_count = len(pages)
    chars = sum(len(t) for _, texts in pages for t in texts)

    tokens = [t.strip() for t in args.expect.replace("；", ";").split(";") if t.strip()]
    results, missing = [], 0
    for token in tokens:
        hits, snippets = find_token(pages, token)
        if not hits:
            missing += 1
        results.append({"token": token, "pages": hits, "snippet": snippets})

    report = {
        "input": os.path.abspath(args.input),
        "files": names,
        "page_count": page_count,
        "char_count": chars,
        "table_blocks": tables,
        "image_blocks": images,
        "checks": results,
    }

    print("输入        : %s" % report["input"])
    print("包内文件    : %s" % ", ".join(names))
    print("页数        : %d" % page_count)
    print("正文总字数  : %d" % chars)
    print("表格块/图片 : %d / %d" % (tables, images))
    print("")
    if tokens:
        print("%-22s %-28s %s" % ("待核对项", "命中页码(1基)", "上下文"))
        for row in results:
            pages_txt = ",".join(str(p) for p in row["pages"]) if row["pages"] else "<未命中>"
            snip = (row["snippet"][0] if row["snippet"] else "")[:48]
            print("%-22s %-28s %s" % (row["token"], pages_txt, snip))
        print("")
        print("未命中项    : %d / %d" % (missing, len(tokens)))

    if args.json_out:
        with open(args.json_out, "w", encoding="utf-8") as fh:
            json.dump(report, fh, ensure_ascii=False, indent=2)
        print("已写出      : %s" % os.path.abspath(args.json_out))

    return 1 if missing else 0


if __name__ == "__main__":
    sys.exit(main())
