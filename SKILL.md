---
name: mac-remote-control-via-opencode
description: >-
  Remotely inspect and control macOS desktop applications (Cursor / Grok Build, ChatGPT / Codex,
  WorkBuddy, OpenCode, Grok Bot, DeepSeek Harness, Claude, Chrome, WeChat, WeCom, Feishu, and any
  GUI app) via Accessibility (AXUIElement) and Computer Use (shadowless screencapture, Apple Vision
  OCR, CGEvent input). Use when the user controls a Mac remotely from mobile or another OpenCode
  session and asks to check live output or status of a desktop app, wait for a run to stabilize,
  send and execute prompts in AI desktop clients, switch threads, click UI buttons, or capture
  screenshots. Not for pure local file, shell, or web-search tasks.
---

# Mac Remote Control via OpenCode

Translate natural-language instructions from a remote/mobile OpenCode session into reliable actions on macOS desktop apps, and report **plain-text, self-contained results** back to the user. Because the user cannot see the desktop, bare replies like "Done" or "Sent" are unacceptable—always include the target, status, and actual output read from the UI.

Resolve `scripts/mac_cu.py` and `references/*.md` against this skill's base directory.

## Strategy: Accessibility-First, Background-First, Visual Fallback

1. **Read via `read-app --no-activate` first (AXUIElement)**:
   - Lossless UTF-8 text (automatically deduplicates Electron/Chromium `AXTable` nodes into clean Markdown tables) without OCR typos or stealing foreground focus.
   - Works even when Screen Recording permission is disabled or the window is behind other apps.
2. **Capture via `screenshot --app <name> --ocr` + image `read` as fallback**:
   - Captures a single shadowless window (`-o -l`) in the background without stealing focus.
   - OCR coordinates are returned in screen points, directly usable with `click --x --y`.
3. **Always pre-check safety and post-verify actions**:
   - Check the confirmation tier *before* executing any write/control action.
   - After `send`, verify `verified: true` (and `verify_reason`) before telling the user it was submitted.

## Intent Routing

| Intent | Typical User Request | Execution Path |
| --- | --- | --- |
| **READ** | "Check latest output / is it done / current status" | `read-app --no-activate` → summarize via report template (no GUI writes) |
| **WAIT** | "Wait until it finishes and send me the result" | `wait` (short poll ≤ 20s) → if still running, report progress & offer OpenCode `automation` |
| **SEND** | "Send this prompt to Cursor / ChatGPT and run it" | Safety check → `send` (with `--wait 5`) → check `verified` → report |
| **SEND+WAIT** | "Send it and bring back the answer" | Safety check → `send --wait 10` → optional short `wait` → report |
| **CONTROL** | "Switch thread / click Review / open Chrome URL" | Safety check → `ax-tree` → `ax-press` (prefer `--no-activate`) or `click`/`key` → verify via `read-app` |
| **MONITOR** | "Check every 10 minutes and notify me when done" | Create an OpenCode `automation`; never loop indefinitely inside one turn |

## Core Workflows

### 1. Pre-flight & Diagnostics (when permissions fail, screen is locked, or app name is unclear)

```bash
python3 scripts/mac_cu.py doctor
python3 scripts/mac_cu.py apps
```

- If `screen_locked: true`: stop immediately and tell the user the Mac is locked.
- If `ax_trusted: false`: stop and instruct the user to enable **Accessibility** for OpenCode (if OpenCode recently auto-updated/restarted, toggle it OFF then ON to refresh macOS TCC trust).
- If `screen_recording_granted: false`: `read-app`, `wait`, `send`, `ax-tree`, `ax-press`, `click`, and `key` still work via Accessibility; only mention Screen Recording when `screenshot` is actually required.

### 2. Read Live Output & Status (`READ`)

```bash
python3 scripts/mac_cu.py read-app --app "Grok Build" --tail 2 --no-activate
python3 scripts/mac_cu.py read-app --app "ChatGPT" --tail 2 --no-activate
python3 scripts/mac_cu.py read-app --app "WorkBuddy" --tail 2 --no-activate
```

- Pass `--window-id <id>` (from `apps`) to target a specific window of a multi-window app.
- Pass `--max-chars 0` only when the user asks for the full untruncated reply (default `8000` protects context).
- If `read-app` returns no accessible window (minimized or on another Space), retry without `--no-activate` only when bringing the window forward is acceptable, or fall back to `screenshot --app <name> --ocr`.

### 3. Wait for Output to Stabilize (`WAIT`)

```bash
python3 scripts/mac_cu.py wait --app "Grok Build" --interval 3 --stable 2 --max-wait 20
```

- Polls `status` and output text fingerprint until `status == "idle"` and unchanged across `--stable` rounds.
- Never block a single turn for minutes: keep `--max-wait <= 20`. If `wait_status` is still `"running"` or `"timeout"`, report the latest intermediate progress immediately and offer an OpenCode `automation` for ongoing checks.

### 4. Send a Prompt and Execute (`SEND` / `SEND+WAIT`)

Check the safety tiers in [references/remote-protocol.md](references/remote-protocol.md) **before** sending. Pass multi-line or CJK prompts via `--file -` (stdin) verbatim—never rewrite the user's prompt:

```bash
python3 scripts/mac_cu.py send \
  --app "Grok Build" \
  --wait 6 \
  --file - <<'EOF'
你的指令原文
EOF
```

Key flags:
- `--clear`: clear existing draft text before pasting.
- `--no-submit`: paste into the composer without pressing Enter (for review/confirmation).
- `--submit-key cmd+return` or `button`: override default `return` submit behavior.
- `--launch`: open the app with `open -a` if not running.
- Check `verified` and `verify_reason` in the JSON result; if `verified: false`, report **submission unconfirmed** instead of claiming success.

### 5. Switch Threads, Click Controls, or Operate Generic Apps (`CONTROL`)

```bash
# Discover buttons, threads, and screen coordinates without stealing focus
python3 scripts/mac_cu.py ax-tree --app "Grok Build" --roles AXButton --limit 60 --no-activate

# Press a matched control (use --index -1 for the last matching control; --no-activate tries background AXPress first)
python3 scripts/mac_cu.py ax-press --app "Grok Build" --match "New Chat" --no-activate

# Low-level Computer Use primitives
python3 scripts/mac_cu.py click --x 500 --y 400 --app "Google Chrome"
python3 scripts/mac_cu.py key --combo "cmd+l" --app "Google Chrome"
python3 scripts/mac_cu.py scroll --x 600 --y 500 --dy -8
```

### 6. Visual Screenshot + Vision OCR Fallback

```bash
python3 scripts/mac_cu.py screenshot --app "ChatGPT" --ocr
```

- Captures a single shadowless window in the background (pass `--activate` only if the window is hidden on another Space).
- When visual details (charts, layout, icons, non-AX canvases) matter, call the `read` tool on the returned `path`, then summarize as plain text for the remote user.

## Mandatory Rules

1. **Always return plain-text content**: use the structured mobile report template in [references/remote-protocol.md](references/remote-protocol.md); never fabricate UI text if unreadable.
2. **Read-only means read-only**: for `READ`/`WAIT`, never invoke `send`, `click`, `key`, `type`, or `ax-press`.
3. **Privacy & safety first**: prefer single-window capture over full-screen capture; never echo secrets/tokens/passwords back to chat; enforce the confirmation tiers in [references/remote-protocol.md](references/remote-protocol.md) before acting.
4. **Honest failure**: on `screen_locked`, `ax_trusted: false`, or `verified: false`, report the exact blocker once—do not blindly retry.

## Additional Resources

- Mobile report template, wait-tuning matrix, safety tiers, and failure fallbacks: [references/remote-protocol.md](references/remote-protocol.md)
- App adapters, bundle IDs, and known macOS/Electron quirks: [references/app-profiles.md](references/app-profiles.md)
