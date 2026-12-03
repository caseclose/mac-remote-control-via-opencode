---
name: mac-remote-control-via-opencode
description: >-
  Remotely inspect and control macOS desktop applications (including Cursor / Grok Build, ChatGPT,
  Grok Bot, WorkBuddy, DeepSeek Harness, Chrome, WeChat, Feishu) via Accessibility (AXUIElement)
  and Computer Use (screencapture, Apple Vision OCR, CGEvent mouse/keyboard). Use when the user
  controls this Mac remotely from mobile/OpenCode and asks to check live output/status of a
  desktop app, send/execute prompts in Cursor/Grok Build or ChatGPT, click UI buttons, take
  screenshots, or operate macOS GUI software.
---

# Mac Remote Control via OpenCode

Control this Mac cleanly when the user sends instructions remotely (e.g., from OpenCode mobile).
Resolve `scripts/mac_cu.py` and `references/app-profiles.md` against this skill's base directory.

## Strategy: Accessibility-First + Computer Use Fallback

1. **Prefer `read-app` / `ax-tree` (AXUIElement)** for reading text and locating inputs/buttons:
   - Exact UTF-8 text without OCR errors.
   - Works even if Screen Recording permission is disabled or the app is in another window layer.
2. **Use `screenshot --ocr` + `read` (image)** when visual layout matters, an app hides DOM nodes from AX, or the user asks to see the screen.
3. **Always verify after acting**: after `send`, `click`, or `ax-press`, check the returned state (or run `read-app`) before reporting success.

## Core Workflows

### 1. Pre-flight Check (if something fails or screen looks empty)

```bash
python3 scripts/mac_cu.py doctor
```

- Check `ax_trusted`, `screen_recording_granted`, `screen_locked`, and `running_targets`.
- If `screen_locked` is `true`, GUI actions and screen capture will not reflect unlocked apps; inform the user immediately.
- If `screen_recording_granted` is `false`, `screenshot` cannot capture other windows, **but `read-app`, `send`, `ax-tree`, `ax-press`, `click`, and `key` still work via Accessibility**. Tell the user how to enable Screen Recording only when visual capture is actually needed.

### 2. Read Live Output / Status of an App

```bash
python3 scripts/mac_cu.py read-app --app "Grok Build" --tail 2
python3 scripts/mac_cu.py read-app --app "ChatGPT" --tail 2
```

When summarizing for a mobile user:
- Keep it concise and structured: **App & Thread**, **Status** (`idle` vs `running`), **Latest Reply** (preserve key numbers, file paths, errors, and conclusions verbatim), and **Pending Action** (if the app is waiting for Review/Approval/input).

### 3. Input a Prompt and Execute It

For multi-line or Chinese prompts, pass via `--file -` (stdin) or `--text`:

```bash
python3 scripts/mac_cu.py send \
  --app "Grok Build" \
  --wait 5 \
  --file - <<'EOF'
你的指令内容
EOF
```

Useful flags:
- `--clear`: clear existing draft text in the input box before pasting.
- `--no-submit`: paste into the input box without pressing Enter (for user review).
- `--wait 8`: poll up to 8s for an initial response; never block for minutes on long agent runs.
- `--launch`: launch the app with `open -a` if it is not currently running.

### 4. Switch Threads, Click Buttons, or Operate Any App

```bash
# List clickable controls and coordinates
python3 scripts/mac_cu.py ax-tree --app "ChatGPT" --roles AXButton --limit 60

# Press a button or thread by title/description
python3 scripts/mac_cu.py ax-press --app "Grok Build" --match "New Chat"

# Low-level Computer Use primitives
python3 scripts/mac_cu.py click --x 500 --y 400 --app "Google Chrome"
python3 scripts/mac_cu.py key --combo "cmd+l" --app "Google Chrome"
python3 scripts/mac_cu.py scroll --x 600 --y 500 --dy -8
```

### 5. Visual Screenshot + Vision OCR Fallback

```bash
python3 scripts/mac_cu.py screenshot --app "ChatGPT" --ocr
```

If `screenshot` succeeds, call the `read` tool on the returned `path` to inspect the image directly when visual details (charts, layout, unexposed UI) matter.

## Additional Resources

- App-specific quirks, bundle IDs, and safety rules: [references/app-profiles.md](references/app-profiles.md)
