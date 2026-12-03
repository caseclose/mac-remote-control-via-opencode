# Mac App Profiles & Remote Control Notes

## 1. Permissions Matrix

- **Accessibility (`AXIsProcessTrusted`)**: Required for reading UI text, finding input boxes, clicking, typing, and pressing buttons. Works even when Screen Recording is off and even when a target app window is behind other windows.
- **Screen Recording (`CGPreflightScreenCaptureAccess`)**: Required only for `screenshot` (`screencapture`) and Apple Vision OCR. If disabled, `read-app` and `ax-tree` still work for Electron/Web/Native apps via `AXManualAccessibility`.
  - To enable: **System Settings → Privacy & Security → Screen Recording** → toggle on **OpenCode** (and **Terminal** if invoked from CLI).

## 2. Target Apps on This Mac

| User refers to | App / Localized Name | Bundle ID | Notes |
|---|---|---|---|
| Cursor / Grok Build | `Grok Build` (`/Applications/Cursor.app`) | `com.todesktop.230313mzl4w4u92` | Main composer input is `AXTextArea` (`desc="Prompt"`). Sidebar thread buttons can be switched via `ax-press`. Helper window titled `"Window"` is ignored automatically. |
| ChatGPT / Codex | `ChatGPT` (`/Applications/ChatGPT.app`) | `com.openai.codex` | Composer is `AXTextArea` (`title="和 Codex 一起工作"`). Turns are delimited by `AXHeading("你说：")`, `AXHeading("ChatGPT 说：")`, and `AXHeading("最新一条回复")`. |
| Grok Bot | `Grok Bot` (`/Applications/Grok Bot.app`) | `com.anysphere.sand` | May sit on another Space or hide its window; `read-app` auto-activates it when `AXWindows` is empty. |
| WorkBuddy | `WorkBuddy` (`/Applications/WorkBuddy.app`) | `com.tencent.workbuddy.mac` | Uses generic adapter; exposes threads, status (`WorkBuddy 操作中`), and composer `AXTextArea`. |
| DeepSeek Harness | `DeepSeek Harness` | `com.deepseek.dsh` | May sit on another Space; `read-app` auto-activates if needed. |
| Chrome / WeChat / Feishu | `Google Chrome` / `WeChat` / `Feishu` | standard | Generic adapter extracts inputs, buttons, coordinates, and `AXStaticText`. |

## 3. Switching Threads / Clicking Controls

Use `ax-tree` to discover buttons/threads and `ax-press` to click them:

```bash
python3 scripts/mac_cu.py ax-tree --app "Grok Build" --roles AXButton --limit 60
python3 scripts/mac_cu.py ax-press --app "Grok Build" --match "New Chat"
```

## 4. Long-Running Tasks (Important for Mobile OpenCode)

- Grok Build / Cursor agents and ChatGPT Deep Research can run for minutes.
- Never block a single `send` call with a huge `--wait` (keep `--wait` ≤ `15` seconds).
- After sending a long prompt, report immediately that the instruction was submitted, and let the user ask for progress later (or poll briefly with `read-app`).

## 5. Safety Boundaries

Ask for explicit confirmation from the user before clicking/confirming:
- Destructive shell commands, force pushes, file deletions, or `rm` dialogs
- Sending external messages in WeChat / Feishu / Email / Slack unless the user explicitly requested sending that exact message
- Payment, account, or system-security password prompts
