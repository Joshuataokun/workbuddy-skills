#!/usr/bin/env bash
# 技能恢复脚本（macOS / Linux / Windows 的 Git Bash）
# 用法：bash restore.sh            正式恢复
#      DRY_RUN=1 bash restore.sh   只演练
#      TARGET=/custom/path bash restore.sh
set -euo pipefail

TARGET="${TARGET:-$HOME/.workbuddy/skills}"
SRC="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)/skills"
DRY="${DRY_RUN:-0}"
STAMP="$(date +%Y%m%d-%H%M%S)"
BACKUP="${TMPDIR:-/tmp}/wb_skills_replaced_${STAMP}"

echo "=== WorkBuddy 技能恢复 ==="
echo "来源: $SRC"
echo "目标: $TARGET"
[ "$DRY" = "1" ] && echo "模式: 演练（不写文件）"
echo

[ -d "$SRC" ] || { echo "找不到 skills 目录"; exit 1; }
[ "$DRY" = "1" ] || mkdir -p "$TARGET"

n=0
for d in "$SRC"/*/; do
  name="$(basename "$d")"
  dest="$TARGET/$name"
  if [ -e "$dest" ]; then
    if [ "$DRY" = "1" ]; then
      echo "  [演练] 已存在，将备份后覆盖: $name"
    else
      mkdir -p "$BACKUP"
      mv "$dest" "$BACKUP/$name"
      echo "  已备份旧版: $name -> $BACKUP"
    fi
  fi
  if [ "$DRY" != "1" ]; then
    cp -R "$d" "$dest"
    echo "  已安装: $name"
  fi
  n=$((n+1))
done

echo
echo "完成: $n 个技能"
echo "已装技能数校验: $(find "$TARGET" -maxdepth 2 -name SKILL.md 2>/dev/null | wc -l) 个 SKILL.md"

if command -v npm >/dev/null 2>&1 && [ "$DRY" != "1" ]; then
  for pkg in "$TARGET"/*/package.json; do
    [ -f "$pkg" ] || continue
    d="$(dirname "$pkg")"
    echo "安装 $(basename "$d") 依赖..."
    ( cd "$d" && npm install --omit=dev --no-audit --no-fund >/dev/null 2>&1 && echo "  完成" ) || echo "  npm install 失败，需手动处理"
  done
fi

echo
echo "=== hook 注册体检（换机/升级后必做）==="
# settings.json 不随账号同步，官方跨设备迁移也不导入全局配置；
# 3 条 my-project-card hook 必须重新挂，否则技能装回来了也不执行。
REG="$TARGET/my-project-card/scripts/register_hooks.py"
PYBIN=""
for c in "$HOME/.workbuddy/binaries/python/versions/3.13.12/python.exe" python3 python py; do
  if command -v "$c" >/dev/null 2>&1 || [ -x "$c" ]; then PYBIN="$c"; break; fi
done
if [ -f "$REG" ] && [ -n "$PYBIN" ]; then
  if [ "$DRY" = "1" ]; then
    echo "  [演练] 将执行: register_hooks.py --check"
  else
    "$PYBIN" "$REG" --python "$PYBIN" 2>&1 | sed 's/^/  /'
  fi
else
  echo "  ⚠ 没找到 register_hooks.py 或 python，请手动重挂 3 条 hook（见 换机清单.md）"
fi

echo
echo "=== pdf-mineru 提示（技能文件已恢复，本体需另装）==="
if [ -f "$TARGET/pdf-mineru/references/install.md" ]; then
  echo "  MinerU 程序 + 模型不在仓库里（约 3.5 GB），换机后按 install.md 重装："
  echo "  $TARGET/pdf-mineru/references/install.md"
  echo "  核验: Test-Path E:\\AI\\mineru\\venv\\Scripts\\mineru-kit.exe（PS 里执行）"
else
  echo "  ⚠ 未找到 pdf-mineru/references/install.md，换机清单.md 里有说明"
fi

echo
echo "下一步：完全退出并重开 WorkBuddy，技能列表与 hooks 才刷新。"
[ -d "$BACKUP" ] && echo "旧版备份: $BACKUP"
