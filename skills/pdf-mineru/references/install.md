# MinerU 本机安装 / 重装（换机后照此做）

> 2026-12-02 实跑通过。装到 E 盘，Python 用 uv 内置的 3.11.18，不用系统 Python。

## 前提

- PowerShell 5.1（不是 pwsh 7）
- uv 在 PATH：`C:\Users\Administrator\AppData\Local\Programs\Python\Python314\Scripts\uv.exe`
- uv 内置 Python：`E:\Programs\Tools\uv-python\cpython-3.11.18-windows-x86_64-none\python.exe`
- 代理 `127.0.0.1:10808`，但镜像源要绕过

## 步骤

### 0. 会话基线（每个 PowerShell 调用都是独立进程，要重设）
```powershell
chcp 65001 | Out-Null
$env:PYTHONIOENCODING='utf-8'
$env:MINERU_HOME='E:\AI\mineru'
$env:MINERU_MODEL_SOURCE='modelscope'
$env:HTTP_PROXY='http://127.0.0.1:10808'; $env:HTTPS_PROXY='http://127.0.0.1:10808'
$env:NO_PROXY='modelscope.cn,www.modelscope.cn,pypi.tuna.tsinghua.edu.cn,localhost,127.0.0.1,::1'
$PY311='E:\Programs\Tools\uv-python\cpython-3.11.18-windows-x86_64-none\python.exe'
$VENV='E:\AI\mineru\venv'
$PY="$VENV\Scripts\python.exe"
$KIT="$VENV\Scripts\mineru-kit.exe"
New-Item -ItemType Directory -Force $env:MINERU_HOME,'E:\AI\mineru\out' | Out-Null
```

### 1. 建 venv + 装包
```powershell
uv venv --python $PY311 $VENV
uv pip install --python $PY --index-url https://pypi.tuna.tsinghua.edu.cn/simple 'mineru==4.3.0' 2>&1 | Tee-Object "$env:MINERU_HOME\install.log"
& $KIT version          # 期望 MinerU version: 4.3.0
```
实测 118 个包、约 1.5 GB、**不含 torch**。若日志出现 torch，说明源被别的包带进来，记下来。

### 2. 写无 BOM 配置
```powershell
$cfgText = @"
model:
  base_dir: E:/AI/mineru/models
  source: modelscope
  small_backend: onnx
  onnx_device: auto
  vlm:
    engine: llama-cpp
"@
$cfgPath = Join-Path $env:MINERU_HOME 'config.yaml'
[IO.File]::WriteAllText($cfgPath, $cfgText, (New-Object System.Text.UTF8Encoding($false)))
$b = [IO.File]::ReadAllBytes($cfgPath); ($b[0..2] -join ',')   # 必须 109,111,100
& $KIT models show       # base_dir/source/small_backend/vlm.engine 四项要来自 file/env
```

### 3. 下 standard 模型（**前台跑，给 10 分钟超时**）
```powershell
& $KIT models download --tier standard --vlm-engine llama-cpp --source modelscope -v
& $KIT models verify --tier standard
```
期望 `MinerU-4_models_onnx: ok` 与 `MinerU2.5-Pro-2605-1.2B-GGUF: ok`。
后台跑会被 120 秒硬超时杀掉；中断后重跑可续下（`models verify` 确认完整性）。

### 4. 试跑
复制一份 PDF 到短 ASCII 路径（如 `E:\AI\mineru\sample\sample.pdf`），
按 `SKILL.md` 的标准调用跑 `-p 1-3`，测秒/页；超过 60 秒/页才考虑退 basic。

## 回退（要卸干净时）
```powershell
& "$VENV\Scripts\mineru.exe" server stop 2>$null
uv pip uninstall --python $PY mineru 2>$null
Remove-Item -Recurse -Force 'E:\AI\mineru' -ErrorAction SilentlyContinue
Get-ChildItem 'C:\Users\Administrator\.mineru' -ErrorAction SilentlyContinue   # 若用过默认目录，确认后删
```
系统 Python 未被改动，回退不影响其他项目。
