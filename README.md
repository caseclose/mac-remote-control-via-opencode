# Mac Remote Control via OpenCode

通过手机端或远程 OpenCode 会话，使用 macOS 辅助功能（`AXUIElement`）与 Computer Use（`screencapture` + Apple Vision OCR + `CGEvent` 键鼠控制）实时查看并操控本机桌面应用。

针对 **Cursor（Grok Build）**、**ChatGPT（Codex Desktop）**、**WorkBuddy** 等 AI 客户端做了结构化适配，也兼容 Chrome、微信、飞书及任意 macOS GUI 软件。

## 核心能力

- **无损读取实时输出与状态**：通过 `AXManualAccessibility` 直接读取 Electron / Web / 原生应用的最新回复、运行状态（`idle` / `running`）、输入框草稿和会话列表，无需截图 OCR 即可获得精确文本，也不受窗口遮挡影响。
- **输入指令并执行**：自动激活目标窗口、聚焦输入框、通过剪贴板安全粘贴多行中英文文本（可选保留原剪贴板）、触发发送并校验输入已提交。
- **会话与控件操作**：列出并按名称点击侧边栏会话、`New Chat`、`Review` 等按钮。
- **通用 Computer Use**：支持 `screencapture` 窗口/全屏截图、Apple Vision 中英文 OCR（含元素中心坐标），以及 `click` / `key` / `type` / `scroll` 底层操作。

## 安装

放到支持 `SKILL.md` 的 Agent 技能目录即可（OpenCode 默认自动发现 `~/.agents/skills/` 和 `~/.config/opencode/skills/`）：

```bash
git clone https://github.com/caseclose/mac-remote-control-via-opencode.git ~/.agents/skills/mac-remote-control-via-opencode
```

装好后无需重启 OpenCode（支持热加载）；手机端直接发自然语言指令即可触发，也可使用 `@mac-remote-control-via-opencode` 显式调用。

## 系统要求与权限

- macOS（使用系统自带 `/usr/bin/python3` 及 PyObjC `Quartz` / `ApplicationServices` / `Vision`，无需额外安装第三方依赖）
- **辅助功能（必需）**：系统设置 → 隐私与安全性 → 辅助功能 → 勾选 **OpenCode**（或运行该技能的终端）
- **屏幕录制（截图与 OCR 可选）**：系统设置 → 隐私与安全性 → 屏幕录制 → 勾选 **OpenCode**（未授权时 `read-app` / `send` / `ax-tree` 仍可通过辅助功能正常工作）

## CLI 常用命令

```bash
# 1. 环境与权限体检
python3 scripts/mac_cu.py doctor

# 2. 查看运行中的应用与窗口
python3 scripts/mac_cu.py apps

# 3. 读取最新输出与状态
python3 scripts/mac_cu.py read-app --app "Grok Build" --tail 2
python3 scripts/mac_cu.py read-app --app "ChatGPT" --tail 2

# 4. 输入并执行指令（支持多行/中文）
python3 scripts/mac_cu.py send --app "Grok Build" --wait 5 --file - <<'EOF'
检查一下刚才的测试结果
EOF

# 5. 截图并执行 Apple Vision OCR
python3 scripts/mac_cu.py screenshot --app "ChatGPT" --ocr
```

## 文件结构

```text
mac-remote-control-via-opencode/
├── SKILL.md
├── references/
│   └── app-profiles.md
├── scripts/
│   └── mac_cu.py
├── README.md
├── LICENSE
└── .gitignore
```
