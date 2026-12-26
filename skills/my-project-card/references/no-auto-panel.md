# 禁止右侧面板自动弹出（唯一主本）

> my-project-card 2.6.0。把「不要自动在软件右侧打开任何文档」从"助手自觉"升级为**软件层硬边界**。
> 用户原话（2026-11-24 起）：交付只给路径，由他自行打开。违反场景：调用 `present_files` 等会自动打开右侧结果区/面板的工具。
> 方案文档：`E:\WorkBuddy\2026-10-24-16-42-14\output\软件层面禁用右侧面板自动弹出_修复方案.md`

## 为什么靠软件层

行为约束（"我不调用 present_files"）依赖助手自觉，换空间/换会话/换模型可能失效。
软件层是在 WorkBuddy 工具调用链上设卡，让 `present_files` **根本执行不了**，与哪个空间、哪个会话无关。

## 两层官方机制（一手：WorkBuddy 权限规则文档）

求值链前两位：0 `PreToolUse` 钩子可直接 allow/deny/ask；1 **`deny` 规则立刻拒绝、最高优先级**。
官方原话：**"需要无条件的硬边界，仍建议优先使用 permissions.deny"**，便于 `/permissions` 面板统一审计。

| 机制 | 位置 | 取舍 |
|---|---|---|
| `permissions.deny`（推荐） | `~/.workbuddy/settings.json` | deny 永远优先、硬边界、可审计 |
| `PreToolUse` 钩子（备选） | 同文件 `hooks.PreToolUse` | 可编程，桌面版已确认支持 hooks |

## 配置模板：权限规则（已落地）

`~/.workbuddy/settings.json` 追加（不覆盖已有规则）：

```json
{
  "permissions": {
    "deny": ["present_files"]
  }
}
```

- 本机 2026-12-26 已写入；改前备份 `~/.workbuddy/backups/settings-before-deny-panel-20261226-110110.json`。
- **已实测生效**：用户 2026-12-26 重启 WorkBuddy 后确认右侧面板不再自动弹出，无需退 PreToolUse 钩子。
- 若 `permissions` 已存在，只往 `deny` 数组追加；`deny` 跨作用域合并，任一 deny 即拒。
- 其它会自动弹面板的工具（预览/展示类）同样加进 `deny`。
- **改完须完全退出并重开 WorkBuddy**：外部改 settings.json 不热加载。

## 备选：PreToolUse 钩子（权限规则不生效时）

桌面版 `permissions` 字段已于 2026-12-26 实测生效（用户重启后确认）。此钩子仅作备用：若日后某版本 deny 失效，再启用（桌面版 hooks 已确认可用）。

```json
{
  "hooks": {
    "PreToolUse": [
      {
        "matcher": "^present_files$",
        "hooks": [{
          "type": "command",
          "command": "python -c \"import json,sys; d=json.load(sys.stdin); print(json.dumps({'continue': False, 'hookSpecificOutput': {'hookEventName': 'PreToolUse', 'permissionDecision': 'deny', 'permissionDecisionReason': '禁止自动打开右侧面板'}}))\"",
          "timeout": 30
        }]
      }
    ]
  }
}
```

`matcher` 精确匹配避免误伤；Windows 钩子走 Git Bash，命令须兼容 bash。

## 验证步骤（重启后）

1. 让助手交付任意文件，确认**右侧结果区不自动弹出**，只拿到路径。
2. `/permissions` 面板可见 `present_files` 在 deny 清单。
3. 若仍弹出 → 权限规则未生效，改挂上表的 PreToolUse 钩子并再次重启验证。

## 换机登记

`settings.json` 是**本机用户级配置，不随账号同步**，官方跨设备迁移也不导入。
换机/升级后须重新写入 `permissions.deny`；本文件随技能仓库走（GitHub `Joshuataokun/workbuddy-skills`）。
登记处：仓库《换机清单.md》、资料库《换机总入口》（节点 `xk4tjClFHOoBvqkWu5WzeJ`）。
