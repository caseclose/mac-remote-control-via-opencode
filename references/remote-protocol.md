# Remote Control Protocol (Mobile OpenCode)

## 1. Mobile-Friendly Plain-Text Report Template

Remote/mobile users cannot see the Mac screen and read on small displays. Every response must be self-contained and follow this concise structure (reply in the user's language):

```text
【目标】{App Name} / {Active Thread or Window Title}
【动作】{仅读取 | 已发送：<prompt summary> | 已执行：<action>}
【状态】{idle（已完成） | running（生成中） | 报错 | 发送未确认 | 待确认 | 不可读}
【采样】{YYYY-MM-DD HH:MM:SS}（轮询时附：第 N 轮 · 耗时 Xs）
【最新输出】
<Latest reply / logs / errors / file changes verbatim for numbers, paths, and error text>
【待确认】<无 / pending approval buttons or actions awaiting user confirmation>
```

Formatting rules:
- **Never omit `【最新输出】`**. If unreadable, state clearly why (e.g., screen locked, missing Accessibility grant, empty canvas) and never fabricate text.
- **Preserve critical details verbatim**: file paths, commit hashes, metrics, exit codes, and error messages.
- **Error priority**: if an error is present, place the exact error message at the top of `【最新输出】`.
- **Long outputs**: keep the latest complete reply and key conclusions; mark omitted middle sections explicitly (e.g., `…（省略 N 字）…`) and cap file lists to ~10 items unless asked for more.

## 2. Polling & Long-Running Task Matrix

| Scenario | Command / Parameters | Timeout Handling |
| --- | --- | --- |
| Quick confirmation (check if sent / brief reply) | `send --wait 5` or `wait --interval 2 --stable 1 --max-wait 10` | Report latest state immediately |
| Standard AI reply | `wait --interval 3 --stable 2 --max-wait 20` | Report intermediate progress + `running（仍在生成）` |
| Long agent / build / deep research | Do **not** block in one turn | Submit with `send --wait 5`, confirm submitted, and suggest checking back later or creating an OpenCode `automation` |

## 3. Safety & Confirmation Tiers

Apply these rules **before** invoking `send`, `ax-press`, `click`, `key`, or `type`:

| Tier | Actions | Handling |
| --- | --- | --- |
| **Direct (no extra prompt)** | Read-only inspection (`doctor`, `apps`, `read-app`, `wait`, `ax-tree`, single-window `screenshot`); sending a prompt the user explicitly provided into an AI chat box | Execute directly and report verified outcome |
| **Confirm on mobile first** | Deleting files/data; destructive shell commands (`rm`, `git push --force`, `reset --hard`); sending external messages/emails in WeChat / WeCom / Feishu / Slack / Mail (unless user explicitly instructed to send that exact message to that recipient); changing system settings; approving agent tool prompts that modify production or remote state | Summarize exact target & action, wait for explicit user approval before clicking/sending |
| **Refuse (never automate)** | Payments, transfers, financial transactions; changing passwords/2FA/account security bindings; typing system/keychain passwords; unauthorized public posting | Refuse clearly and briefly; ask the user to perform it directly on the Mac |

Privacy rules:
- Prefer single-window capture (`screenshot --app <name>`) over full-screen capture to avoid exposing unrelated apps.
- Never echo secrets, API tokens, cookies, or passwords back into chat history (replace with `[redacted]`).

## 4. Failure & Fallback Matrix

| Symptom | Diagnosis & Action | What to Report |
| --- | --- | --- |
| `screen_locked: true` | Stop immediately; do not send clicks/keys | Inform user the Mac is locked and must be unlocked locally first |
| `ax_trusted: false` | Stop; do not retry in a loop | Ask user to enable **Accessibility** for OpenCode (toggle OFF → ON if OpenCode just updated/restarted) |
| `screen_recording_granted: false` on `screenshot` | Switch to `read-app --no-activate` / `ax-tree` | Deliver AX text if readable; only ask for Screen Recording if visual layout is strictly needed |
| `No accessible AXWindow found` | Window is minimized, hidden, or on another Space; check `cg_windows` | Retry `read-app` without `--no-activate` (if focusing is acceptable) or capture via `screenshot --window-id <id> --ocr` |
| `verified: false` after `send` | Input box was not cleared and app did not enter `running` or update output | Report `发送未确认`, include current composer value, and ask whether to retry (never blindly resend) |
| Multiple matching buttons in `ax-press` | Inspect candidates with `ax-tree --filter <label>` | Re-run `ax-press` with `--exact` and explicit `--index` (e.g. `-1` for newest) |
| Electron/Web canvas hides text from AX | Run `screenshot --app <name> --ocr` and inspect image with `read` | Transcribe visual output cleanly; note OCR/visual fallback used |
