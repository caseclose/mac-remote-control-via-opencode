# Mac Remote Control via OpenCode

[English](#english)

通过手机端或远程 **OpenCode** 会话，使用 macOS 辅助功能（`AXUIElement`）与 Computer Use（无阴影单窗口 `screencapture` + Apple Vision OCR + `CGEvent` 键鼠控制）实时查看并操控本机桌面应用，并以结构化纯文字回传结果。

针对 **Cursor（Grok Build）**、**ChatGPT（Codex Desktop）**、**WorkBuddy**、**OpenCode** 等 AI 客户端做了专用结构化解析（自动去重并还原 Markdown 表格、动态适配侧栏与预览窗格边界），也兼容 Chrome、微信、企业微信、飞书、豆包及任意 macOS GUI 软件。

## 核心能力

| 环节 | 做法 |
| --- | --- |
| 无损读取（优先） | `read-app --no-activate` 通过 `AXManualAccessibility` 后台无损读取对话正文、Markdown 表格、运行状态（`idle`/`running`）、待审批按钮和会话列表，不抢前台焦点，也无需屏幕录制权限 |
| 稳定性等待 | `wait` 轮询应用状态与输出文本指纹，自动检测锁屏，输出稳定或超时后返回结构化结果；超长任务建议配合 OpenCode `automation` |
| 指令发送与验证 | `send` 激活窗口、精准定位输入框、安全粘贴多行中英文文本（保护剪贴板）、触发发送，并通过 `verified` 字段自检是否真正发出 |
| 控件与会话操作 | `ax-tree` / `ax-press` 列出并点击侧边栏会话、`New Chat`、`Review` 等控件（支持 `--no-activate` 后台 `AXPress` 与 `--index`） |
| 视觉与 OCR 兜底 | `screenshot --app <name> --ocr` 后台截取无阴影单窗口（`-o -l`）并跑 Apple Vision 中英文 OCR，返回可直接用于 `click` 的屏幕逻辑坐标 |

## 安装

放到支持 `SKILL.md` 的 Agent 技能目录即可（OpenCode 默认自动发现 `~/.agents/skills/` 和 `~/.config/opencode/skills/`）：

```bash
git clone https://github.com/caseclose/mac-remote-control-via-opencode.git ~/.agents/skills/mac-remote-control-via-opencode
```

装好后 OpenCode 支持热加载，手机端直接发自然语言指令即可触发，也可使用 `@mac-remote-control-via-opencode` 显式调用。

## 系统要求与权限

- **macOS** + 系统自带 `/usr/bin/python3`（使用原生 PyObjC `AppKit` / `ApplicationServices` / `Quartz` / `Vision`，**零第三方依赖**）
- **辅助功能（必需）**：系统设置 → 隐私与安全性 → 辅助功能 → 勾选 **OpenCode**（或运行终端）
- **屏幕录制（截图与 OCR 可选）**：系统设置 → 隐私与安全性 → 屏幕录制 → 勾选 **OpenCode**（未授权时 `read-app` / `wait` / `send` / `ax-tree` / `ax-press` 仍可正常工作）
- **升级提示**：OpenCode 自动更新重启后若出现 `ax_trusted: false`，在系统设置中将 OpenCode 权限开关先关再开即可刷新 macOS TCC 信任。

## CLI 常用命令

```bash
# 1. 环境、锁屏与权限体检
python3 scripts/mac_cu.py doctor

# 2. 查看运行中的应用与窗口（获取多窗口 window_id）
python3 scripts/mac_cu.py apps

# 3. 后台无损读取最新输出与状态（不抢焦点）
python3 scripts/mac_cu.py read-app --app "Grok Build" --tail 2 --no-activate
python3 scripts/mac_cu.py read-app --app "ChatGPT" --tail 2 --no-activate
python3 scripts/mac_cu.py read-app --app "WorkBuddy" --tail 2 --no-activate

# 4. 等待输出稳定
python3 scripts/mac_cu.py wait --app "Grok Build" --interval 3 --stable 2 --max-wait 20

# 5. 输入并执行指令（支持多行/中文，自动校验是否发出）
python3 scripts/mac_cu.py send --app "Grok Build" --wait 6 --file - <<'EOF'
检查一下刚才的测试结果
EOF

# 6. 后台截取单窗口并执行 Apple Vision OCR（返回屏幕逻辑坐标）
python3 scripts/mac_cu.py screenshot --app "ChatGPT" --ocr
```

## 与 `mac-remote-control-via-wb` 的区别

- **`mac-remote-control-via-opencode`**（本仓库）：面向 **OpenCode** 远程会话，自带零依赖 `mac_cu.py`，以 `AXUIElement` 辅助功能直读为主、视觉截图与 OCR 为辅。
- **[`mac-remote-control-via-wb`](https://github.com/caseclose/mac-remote-control-via-wb)**：面向 **WorkBuddy** 远程会话，编排 `workbuddy-computer-use` 纯后台动作引擎与 `watch_window.py` 单窗口视觉轮询。

## 安全边界

- 只读查询无需确认；删除数据、破坏性命令、外发微信/企业微信/飞书/邮件等操作需先在手机端二次确认。
- 金融支付、密码/账号安全变更、系统密码弹窗等一律拒绝自动执行。
- 锁屏时立即停止并如实回报；不向聊天回显密钥、Token 或 Cookie。

## 文件结构

```text
mac-remote-control-via-opencode/
├── SKILL.md
├── references/
│   ├── app-profiles.md
│   └── remote-protocol.md
├── scripts/
│   └── mac_cu.py
├── README.md
├── LICENSE
└── .gitignore
```

## English

**Mac Remote Control via OpenCode** lets a mobile or remote OpenCode session inspect and control macOS desktop apps—including Cursor (`Grok Build`), ChatGPT (`Codex`), WorkBuddy, OpenCode, Chrome, WeChat, WeCom, and Feishu—and return concise, structured plain-text updates.

It ships a zero-dependency macOS CLI (`scripts/mac_cu.py`) built on PyObjC (`ApplicationServices`, `Quartz`, `AppKit`, `Vision`):
- **Accessibility-first reads (`read-app --no-activate`, `wait`)**: lossless UTF-8 extraction with Chromium/Electron `AXTable` deduplication into Markdown tables, dynamic `AXSplitter` pane detection, status & pending-action detection, and lock-screen checks.
- **Verified prompt delivery (`send`)**: clipboard-safe UTF-8/CJK pasting with delivery verification (`verified` + `verify_reason`).
- **Background visual fallback (`screenshot --ocr`)**: shadowless single-window capture (`screencapture -x -o -l`) and Apple Vision OCR returning screen-space coordinates directly usable by `click`.

Requires macOS Accessibility permission (Screen Recording is optional for screenshots/OCR). See `SKILL.md` for full workflows and safety boundaries.
