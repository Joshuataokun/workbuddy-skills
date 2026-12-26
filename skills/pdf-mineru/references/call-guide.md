# MinerU 调用详解（实测 2026-12-02）

## 命令参数（官方源码核实）

`mineru-kit parse` 的完整参数（`typer.Option` 定义）：
- `inputs`：输入文件或目录（位置参数）
- `-o` / `--output`：输出路径，必填
- `-p` / `--pages`：页码范围，如 `1-5,8`、`r3-r1`（倒数）、`all`；默认 all
- `-f` / `--format`：`markdown` | `middle_json` | `zip`；默认 markdown
- `-v` / `--verbose`：详细输出
- `--tier`：`flash` | `basic` | `standard` | `advanced`；PDF/image 不传时默认 standard
- `--remote` / `--remote-url` / `--api-key`：远程模式（**涉密件禁用**）
- `--ocr-mode`：`auto` | `txt` | `ocr`
- `--disable-image-analysis`

`models` 子命令：
- `models download --tier standard --vlm-engine llama-cpp --source modelscope -v`
- `models verify --tier standard`
- `models show`（打印配置来源、有效后端、每档仓库就绪状态）

`standard` 档只需两个仓库：`MinerU-4_models_onnx`（0.80G）+ `MinerU2.5-Pro-2605-1.2B-GGUF`（1.16G）。**不要再单独下 basic**——standard 已含 onnx 小模型。

## 三件套结构

zip 包内（单文件 zip 模式）：
- `markdown.md` —— 正文，带标题层级；**无页码**
- `middle_json.json` —— 逐块 `page_idx`（0 基）+ `bbox`，核对脚本用它
- `structured_content.json` —— 结构化内容
- `images/` —— 图片素材（有图时）

## 实测基线（JX 鱼道真实文件）

| 文件 | 页数 | 耗时 | 结果 |
|---|---|---|---|
| 招标文件（文本型） | 前 3 页 | 11.2 秒/页 | 标题/目录/页码完整还原 |
| 包2支护标合同清单（扫描件） | 3 页 | 28.6 秒 | 10 个表格块完整（编号/项目/单位/数量/单价/合价/备注） |
| 同上，关键金额核对 | — | — | 12800.00 / 2050650.00 / 387100.00 均命中第 2 页，未命中 0/3 |

结论：standard 档在 RTX 4060 Laptop 8G（Vulkan/CPU 推理）可用；本机 Windows 轮子只有 `ggml-cpu.dll` + `ggml-vulkan.dll`，无 CUDA，**不要装 torch/CUDA**（会白装 120MB CPU 版 torch）。

### 4.4.0 升级记录（2026-12-09，本机已升）

从 4.3.0 原地升级到 **4.4.0**：`uv pip install --upgrade 'mineru==4.4.0'`（tuna 源）。
- 模型仓库、CLI 参数、config 字段、三件套结构**全部未变**，2GB 模型不用重下、调用命令不用改。
- 唯一硬性变化：`docvortex` 0.7.2 → **0.8.2**（4.4.0 要求 `>=0.8.1,<0.9`）。实测 `--upgrade` 会连带升 16 个包（cryptography/fastapi/huggingface-hub 等），仍**无 torch**、onnxruntime-directml 1.24.4 与 mineru-llama-cpp 0.2.3 不变。
- 回归（合同清单 3 页）：10 表格块、3 金额均命中第 2 页、`未命中 0/3`、退出码 0；正文 8136 字（4.3.0 为 8133），表格与页码无退化。

**长页分页（4.4.0 新增，默认 auto）**：页面渲染高度 > 3400px 时会切成多页，`page_idx` 指向切分后的页，结果包多出 `pagination/source.pdf` 与 `pagination/plan.json`，可能让金额页码与原件对不上。本机实测样本均为 A4 595×842pt，**不触发**。遇到网页长截图、超长图纸且要做页码核对时，显式关闭：

```powershell
$env:MINERU_LONG_PAGE_PAGINATION='off'
```

阈值可改 `MINERU_LONG_PAGE_MAX_HEIGHT_PX`（默认 3400，须 ≥64）。开关源码在 `mineru/parser/pagination.py`。日常合同/招标文件保持默认 auto 即可。

### 4.4.6 升级记录（2026-12-16，本机已升）

从 4.4.0 原地升级到 **4.4.6**（跨 4.4.1~4.4.6 共 6 版，全 bugfix+渲染改进，无破坏性变更）：`uv pip install --upgrade 'mineru==4.4.6'`（tuna 源）。
- 4.4.0 与 4.4.6 的 `registry.py`、`parse.py`、`models.py`、`parser/base.py` **逐字相同** → 2GB 模型、CLI 参数、三件套、核对脚本、config 全部不用动。
- 唯一硬性变化 `docvortex` 0.8.2 → **0.8.9**（4.4.6 要求 `>=0.8.8,<0.9`）。实测 `--upgrade` 连带升 **18 个包**（含新增 `meteorjson==3.13.0`、gradio 6.33.1、mineru-vl-utils 2.1.0、fastapi 0.168.1 等），仍**无 torch**；onnxruntime-directml 1.24.4 与 mineru-llama-cpp 0.2.3 未变。
- 这串修复对合同/招标文件有用：字体 Unicode 映射错字（4.4.3/4.4.4）、代码块缩进丢失、长页分页遇异常 PDF 失败（4.4.2）。
- 4.4.6 新增**小尺寸 PDF 放大**：200DPI 下长边 <1600px 等比放大到 1600px。本机 A4 842pt → 2339px，**不触发**；长页分页开关与 3400px 阈值逐字未变。`MINERU_PDF_MAX_UPSCALE_DPI` / `DOCVORTEX_PDF_MAX_UPSCALE_DPI` 已失效（本机从未用过）。
- 回归（合同清单 3 页）：正文 8136 字、10 表格块、3 金额均命中第 2 页、`未命中 0/3`、退出码 0，ZIP 1531646 字节与 4.4.0 基线**逐字节一致**。首次解析 43.6 秒属冷启动，复跑推理 20.0 秒（比 4.4.0 的 24.2 秒更快），性能无退化。
- **新坑**：裸跑 `mineru-kit models verify --tier standard` 不带 `MINERU_HOME` 会读默认 `~/.mineru` 并误报「缺少关键路径」；所有命令先设 `$env:MINERU_HOME='E:\AI\mineru'`。

### 4.5.3 升级记录（2026-12-26，本机已升，minor 升级）

从 4.4.6 原地升级到 **4.5.3**（跨 4.5.0~4.5.3）：`uv pip install --upgrade 'mineru==4.5.3'`（tuna 源）。**风险高于前两次**——模型换代 + Windows 后端切换 + 依赖减包。
- **模型改名换代**：`MinerU-4_models_onnx` → **`MinerU-4.5_models_onnx`**（PP-DocLayoutV4 + Plus-M Lite + LynxTSR 表格模型），**小模型必须重下**；GGUF VLM 仓库名不变沿用。新模型 **0.40GB**（比旧 819MB 小一半）。
- **Windows 后端切换**：`onnxruntime-directml` → **`onnxruntime-windowsml`**；`onnx_device` 沿用 auto/cpu/gpu。`auto` 时检测到独立 GPU 会**自动写回 `gpu`**（`confirm_gpu_session` + `only_if_onnx_auto`），所以升级后 config 里 auto 变 gpu 是预期行为，不是被乱改。
- 依赖 **118→100 包**；`docvortex` 0.8.9→**0.9.3**、`llama-cpp` 0.2.3→**0.2.4**、`vl-utils`→2.1.2。仍**无 torch**。
- 新能力：**倾斜/透视校正、折页识别、宽幅小字**；切图默认 **`.webp`**；Middle JSON 新增 `extensions.mineru_source_transforms`（自画框用，CLI 不涉及）。
- 分页开关 `MINERU_LONG_PAGE_PAGINATION`/`MAX_HEIGHT` 未变；Python `>=3.11,<3.15` 不变；`parse.py`/`parser/base.py` 逐字相同 → 调用命令与核对脚本不用改。
- 4.5 起 **WebUI 拆成独立包** `mineru-webui`（需 `mineru[webui]`）；`mineru[full]` 只扩推理。本机只用 CLI，均不装。
- 官方基准：37 页 Basic 强制 OCR，Windows 加速 **2.70~2.84 倍**。
- 回归（合同清单 3 页）：3 金额均命中第 2 页、`未命中 0/3`、退出码 0；**表格结构完整**（编号/项目/单位/数量/单价/合价/备注行列正确，备注如"217根无粘接/岩坡"均在）。正文 8237 字（4.4.6 为 8136）；**表格块 10→7**（新模型把整表合为一块、不再拆子表）、**图片 2→6**（切图改 .webp 后每表每图单独切）。判据是「金额页码一致 + 表格结构完整」，不是逐字节相同。首次推理 27 秒（含新模型加载）。
- 磁盘治理：旧模型 `MinerU-4_models_onnx`（818MB）升级后官方会保留；按用户口径**已删除**，释放 818MB，E 盘空闲 63.4→64.2GB。新模型 + GGUF 校验仍两个 ok。

## 五个坑（都踩过或上游已证）

1. **代理**：本机 `HTTP_PROXY=127.0.0.1:10808`，但 `NO_PROXY` 默认不含 modelscope/tuna → 查索引报 `No matching distribution found`。把 `modelscope.cn`、`pypi.tuna.tsinghua.edu.cn` 加进 `NO_PROXY`（装包同理）。
2. **BOM**：配置必须用 `[IO.File]::WriteAllText($path,$text,(New-Object System.Text.UTF8Encoding($false)))` 写无 BOM；`Set-Content -Encoding UTF8` 在 PS 5.1 带 BOM（前 3 字节 `239,187,191`），mineru 以 `open(encoding="utf-8")` 读后首键变 `\ufeffmodel`，整段配置静默失效。判据：前 3 字节 = `109,111,100`。
3. **控制台乱码**：`chcp 65001` + `$env:PYTHONIOENCODING='utf-8'`，两者都要。
4. **后台任务 120 秒硬超时**：模型下载/大文件解析**不要**放后台，两次都在 2 分 01 秒被杀；改前台 + 10 分钟超时。中断留下半截文件可续下（provider 按 `.mineru_complete` 判断），完成后 `models verify` 确认。
5. **`Add-Type` 被安全策略拦**：查 zip 内容用 Python 标准库 `zipfile`，不要用 `Add-Type -AssemblyName System.IO.Compression.FileSystem`。

## 其它已知边界

- `mineru parse`（非 kit）是 doclib 服务客户端：默认前 10 页、只出 .md，需 `mineru server start`。当主力会同时踩三个坑。
- Office/EPUB/HTML 等非 PDF/image 输入走 `flash` 整篇解析，显式传 `--tier` 会报错。
- 显存不足退 `--tier basic`；仍不行用 `-p` 分页跑后拼接。
- 目录输入只展开一层、不递归；同名输出冲突会整批报错。
