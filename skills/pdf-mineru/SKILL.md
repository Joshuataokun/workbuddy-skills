---
name: pdf-mineru
description: 用本机 MinerU 把 PDF/扫描件/图片解析成可核对的 Markdown + 结构化 JSON（含页码、表格、图片）。当用户要「解析/识别/提取/读取 PDF、合同、招标文件、投标文件、扫描件、报价清单、图纸文字」，或要「把 PDF 转 markdown、提取表格、提取关键数字、核对金额/运距/合计、页码追溯」时使用。核心特点：全程本地不上传（涉密合同安全）、standard 档还原表格行列与阅读顺序、每个内容块带 page_idx 可定位页码、附核对脚本按关键数字反查页码。区别于 workbuddy-pdf（只读/摘要/问答，不产出结构化 JSON）、TextIn xParse（云端）；凡是要「产出可交叉核对的解析结果」就用本技能。触发词：解析PDF、识别PDF、PDF转markdown、提取PDF表格、合同交底核对、投标核对、扫描件识别、页码追溯、关键金额核对、MinerU。不适用：纯 DOCX/HTML 轻量转换、只想问 PDF 某句话（用 workbuddy-pdf）。
version: 1.3.0
author: Joshuataokun
agent_created: true
tags: PDF解析,MinerU,合同核对,表格提取,页码追溯,扫描件OCR,本地解析
---

# MinerU 本地 PDF 解析

> 一句话：把 PDF 解析成 markdown + middle_json + structured_content 三件套，关键数字能反查页码，全程本地不上传。

## 何时用 / 何时不用

**用**：要把 PDF（尤其合同、招标文件、扫描件、报价清单）转成可核对的结构化文本；要提取表格行列；要按关键金额/工程量反查它在第几页。

**不用**：纯 DOCX/HTML 想快速转文字（用更轻的方式）；只想问"这份 PDF 讲了什么"（用 `workbuddy-pdf`）；明确要求走云端 AI 解析。

**红线**：涉密合同全程本地，**绝不加 `--remote`**（会上传 mineru.net）。

## 环境（换机后可能变路径，先按「首次核验」确认）

| 项 | 本机值（2026-12-26 实测，MinerU 4.5.3） |
|---|---|
| 程序 | `E:\AI\mineru\venv\Scripts\mineru-kit.exe` |
| Python | `E:\AI\mineru\venv\Scripts\python.exe`（3.11.18） |
| 模型 | `E:\AI\mineru\models`（standard 档：`MinerU-4.5_models_onnx` 0.40GB + GGUF 1.2GB） |
| 配置 | `E:\AI\mineru\config.yaml`（无 BOM，base_dir 指 E 盘） |
| 核对脚本 | 本技能 `scripts/mineru_verify.py` |

**首次核验**（换机/升级后，或报"命令找不到"时）：
```powershell
Test-Path 'E:\AI\mineru\venv\Scripts\mineru-kit.exe'
& 'E:\AI\mineru\venv\Scripts\mineru-kit.exe' version
& 'E:\AI\mineru\venv\Scripts\mineru-kit.exe' models verify --tier standard
```
三条全绿才继续；否则走 `references/install.md` 重装。
**注意**：`mineru-kit` 命令必须先设 `$env:MINERU_HOME='E:\AI\mineru'`，裸跑会读默认 `~/.mineru` 并把 `models verify` 误报成「缺少关键路径」。

## 标准调用（PowerShell 5.1，可直接复制）

```powershell
chcp 65001 | Out-Null
$env:PYTHONIOENCODING='utf-8'
$env:MINERU_HOME='E:\AI\mineru'
$env:MINERU_MODEL_SOURCE='modelscope'
$env:NO_PROXY='modelscope.cn,www.modelscope.cn,localhost,127.0.0.1,::1'
$KIT='E:\AI\mineru\venv\Scripts\mineru-kit.exe'
& $KIT parse "输入.pdf" -o "E:\AI\mineru\out\结果.zip" -f zip --tier standard -p all -v
```

- 出**三件套**用 `-f zip`：`markdown.md` + `middle_json.json` + `structured_content.json` + 图片。
- `-p all` 必须显式写；大文件（271 页约 11 秒/页）用 `-p 1-100`、`-p 101-200` 分片，防单次超时。
- **不要用 `mineru parse`**：那是 doclib 服务客户端，默认只前 10 页且只出 .md。
- 原 PDF 若被 WPS 打开会锁，先复制到短 ASCII 路径再解析。

## 核对（把关键数字反查到页码）

```powershell
$PY='E:\AI\mineru\venv\Scripts\python.exe'
& $PY 'C:\Users\Administrator\.workbuddy\skills\pdf-mineru\scripts\mineru_verify.py' `
  --input "E:\AI\mineru\out\结果.zip" --expect '金额1;金额2;工程量3' `
  --json-out "E:\AI\mineru\out\verify.json"
```
输出每个数字的命中页码（1 基）+ 上下文；未命中退出码 1。页码只在 JSON 的 `page_idx`，markdown 里没有。
关键数字取法写死：**合同总价/合计金额、工程量或运距、单价或税率**——原件必有且最易 OCR 错。

## 验收（逐条可判定）

1. zip 内含三件套且 > 0 字节；
2. 核对脚本报 `未命中项 : 0`，退出码 0；
3. 页码与原件逐一相等（人工抽 1 页）；
4. 抽查 1 张表的行列与原表一致。

工具输出与原件不符时**以原件为准**，该页单独 `-p N` 复解析一次，仍错则记为该工具在本文件的已知限制。

## 完整命令、安装步骤、五个坑

见 `references/call-guide.md`（含代理 NO_PROXY、BOM、控制台编码、后台 120 秒超时、断点续下等实测细节）与 `references/install.md`（重装流程）。
