# macOS App Profiles & Known Quirks

Always prefer live runtime discovery (`python3 scripts/mac_cu.py apps` or `doctor`) over hardcoded window titles or window IDs. The table below documents built-in aliases, bundle IDs, and parser behavior in `scripts/mac_cu.py`.

## 1. Built-in App Profiles

| User refers to | Localized / Display Name | Bundle ID(s) | Parser Kind | Notes & UI Specifics |
| --- | --- | --- | --- | --- |
| Cursor / Grok Build | `Grok Build` / `Cursor` | `com.todesktop.230313mzl4w4u92` | `grok_build` | Composer is `AXTextArea` (`desc="Prompt"`). Sidebar width is detected dynamically via `AXSplitter`; threads are clickable with `ax-press`. Helper window titled `"Window"` is ignored. |
| ChatGPT / Codex | `ChatGPT` / `Codex` | `com.openai.codex`, `com.openai.chat` | `chatgpt` | Supports both Chinese (`你说：` / `ChatGPT 说：` / `最新一条回复`) and English (`You said:` / `ChatGPT said:` / `Latest response`) headings. Composer matches `Codex`/`ChatGPT`/`Ask`/`Message`. |
| WorkBuddy / WB | `WorkBuddy` | `com.tencent.workbuddy.mac` | `workbuddy` | Uses left & right `AXSplitter` bounds to isolate the middle chat pane so right-hand artifact/Markdown preview `AXTextArea` nodes are never mistaken for the chat input box. |
| OpenCode | `OpenCode` | `ai.opencode.desktop` | `opencode` | Composer matches `desc="提示词"` or `Prompt`. Detects active `停止` / `Stop` button for `running` state. |
| Grok Bot | `Grok Bot` | `com.anysphere.sand` | `generic` | Distinct app from Cursor/Grok Build. May sit on another Space or hide its window; retry without `--no-activate` if `AXWindows` is empty. |
| DeepSeek Harness | `DeepSeek Harness` | `com.deepseek.dsh` | `generic` | May sit on another Space; check `cg_windows` in `apps` if `AXWindows` is empty. |
| Claude | `Claude` | `com.anthropic.claudefordesktop` | `generic` | Standard Electron app; `AXManualAccessibility` exposes inputs, buttons, and static texts. |
| Doubao / 豆包 | `豆包` / `Doubao` | `com.bot.pc.doubao` | `generic` | Generic adapter extracts composer, buttons, and trailing text. |
| Google Chrome / Safari | `Google Chrome` / `Safari` | `com.google.Chrome`, `com.apple.Safari` | `generic` | For multi-window browsers, pass `--window-id` from `apps`. Use `key --combo "cmd+l"` for address bar navigation. |
| WeChat / 微信 | `WeChat` / `微信` | `com.tencent.xinWeChat` | `generic` | **Confirm with user before sending messages.** |
| WeCom / 企业微信 | `企业微信` / `WeCom` | `com.tencent.WeWorkMac` | `generic` | **Confirm with user before sending messages.** |
| Feishu / 飞书 / Lark | `飞书` / `Feishu` | `com.bytedance.macos.feishu`, `com.electron.lark`, `com.bytedance.feishu` | `generic` | Note macOS desktop client uses `com.bytedance.macos.feishu`. **Confirm before sending messages.** |
| VS Code / Terminal / iTerm2 / Finder | standard | `com.microsoft.VSCode`, `com.apple.Terminal`, `com.googlecode.iterm2`, `com.apple.finder` | `generic` | Native/Electron controls exposed directly via AX. |

## 2. Permissions Matrix

| Permission | Required For | Notes |
| --- | --- | --- |
| **Accessibility** (`AXIsProcessTrusted`) | `read-app`, `wait`, `send`, `ax-tree`, `ax-press`, `click`, `key`, `type`, `scroll` | Works even when Screen Recording is off and even when target windows are behind other apps. |
| **Screen Recording** (`CGPreflightScreenCaptureAccess`) | `screenshot` (`screencapture`) and Apple Vision OCR | Optional if AX text is sufficient. Required for visual inspection of charts, images, or non-AX canvases. |

**Important macOS TCC gotcha (after app updates):**
When OpenCode Desktop auto-updates and restarts, its code signature changes and macOS silently invalidates previous Accessibility / Screen Recording grants (`ax_trusted` flips to `false` even though the switch still looks ON). Fix: open **System Settings → Privacy & Security → Accessibility** (and **Screen Recording**), toggle **OpenCode** OFF and back ON (or remove with `-` and re-add).

## 3. Known Technical Quirks (Handled by `mac_cu.py`)

- **Chromium / Electron `AXTable` duplication**: macOS exposes every HTML table three times in AX (`AXRow` → `AXCell`, `AXColumn` → `AXCell`, and a trailing header `AXGroup`). `mac_cu.py` skips `AXColumn` and the duplicate header `AXGroup` and reconstructs clean Markdown tables (`| col1 | col2 |`).
- **Dynamic sidebar / preview pane widths**: Resizing sidebars breaks hardcoded pixel cutoffs. `mac_cu.py` inspects vertical `AXSplitter` elements dynamically to separate sidebar threads, chat history, and artifact preview panes.
- **Shadowless single-window screenshots & OCR coordinates**: `screencapture -x -o -l <window_id>` strips the ~34pt window drop shadow and runs in the background without stealing focus. `mac_cu.py screenshot --ocr` adds the window's `(x, y)` origin so returned `cx, cy` are screen-space logical points directly usable by `click --x --y`.
- **Clipboard preservation**: `paste_text` waits ~280ms after `Cmd+V` before restoring previous plain-text clipboard contents, and avoids clobbering image/binary pasteboards.
- **Zero-width spaces in web editors**: Lexical/ProseMirror editors (OpenCode, WorkBuddy, Cursor) often contain `\n`, `\u200b`, or `\ufeff` in an "empty" composer; `mac_cu.py` strips these when checking draft state and delivery verification.
