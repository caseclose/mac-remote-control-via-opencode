#!/usr/bin/env python3
"""
mac_cu.py - Unified macOS Accessibility + Computer Use CLI for remote control via OpenCode.

Supports:
  - doctor: check Accessibility, Screen Recording, lock status, frontmost app, and running targets
  - apps: list running GUI apps and windows
  - read-app: extract live status, active thread, conversation turns (with clean Markdown tables),
              and composer state (Grok Build/Cursor, ChatGPT/Codex, WorkBuddy, OpenCode, generic)
  - wait: poll an app until its status becomes idle and output stabilizes (or timeout / screen_locked)
  - send: focus app input box, paste UTF-8 text reliably, submit, and verify delivery
  - screenshot: background shadowless single-window or full-screen capture + optional Apple Vision OCR
                with screen-space coordinates directly usable by `click`
  - click / key / type / scroll / ax-tree / ax-press: low-level Computer Use primitives
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import subprocess
import sys
import tempfile
import time
from datetime import datetime
from typing import Any, Dict, List, Optional, Tuple

import AppKit
import ApplicationServices as AS
import Quartz
from Foundation import NSURL

# App alias map -> candidate localized names / bundle IDs / launch names / parser kind
APP_ALIASES: Dict[str, Dict[str, Any]] = {
    "grok build": {
        "names": ["Grok Build", "Cursor"],
        "bundles": ["com.todesktop.230313mzl4w4u92"],
        "launch": "Cursor",
        "kind": "grok_build",
    },
    "cursor": {
        "names": ["Grok Build", "Cursor"],
        "bundles": ["com.todesktop.230313mzl4w4u92"],
        "launch": "Cursor",
        "kind": "grok_build",
    },
    "grok-build": {
        "names": ["Grok Build", "Cursor"],
        "bundles": ["com.todesktop.230313mzl4w4u92"],
        "launch": "Cursor",
        "kind": "grok_build",
    },
    "chatgpt": {
        "names": ["ChatGPT", "Codex"],
        "bundles": ["com.openai.codex", "com.openai.chat"],
        "launch": "ChatGPT",
        "kind": "chatgpt",
    },
    "codex": {
        "names": ["ChatGPT", "Codex"],
        "bundles": ["com.openai.codex", "com.openai.chat"],
        "launch": "ChatGPT",
        "kind": "chatgpt",
    },
    "grok bot": {
        "names": ["Grok Bot"],
        "bundles": ["com.anysphere.sand"],
        "launch": "Grok Bot",
        "kind": "generic",
    },
    "grok-bot": {
        "names": ["Grok Bot"],
        "bundles": ["com.anysphere.sand"],
        "launch": "Grok Bot",
        "kind": "generic",
    },
    "workbuddy": {
        "names": ["WorkBuddy"],
        "bundles": ["com.tencent.workbuddy.mac"],
        "launch": "WorkBuddy",
        "kind": "workbuddy",
    },
    "wb": {
        "names": ["WorkBuddy"],
        "bundles": ["com.tencent.workbuddy.mac"],
        "launch": "WorkBuddy",
        "kind": "workbuddy",
    },
    "opencode": {
        "names": ["OpenCode"],
        "bundles": ["ai.opencode.desktop"],
        "launch": "OpenCode",
        "kind": "opencode",
    },
    "deepseek": {
        "names": ["DeepSeek Harness"],
        "bundles": ["com.deepseek.dsh"],
        "launch": "DeepSeek Harness",
        "kind": "generic",
    },
    "deepseek harness": {
        "names": ["DeepSeek Harness"],
        "bundles": ["com.deepseek.dsh"],
        "launch": "DeepSeek Harness",
        "kind": "generic",
    },
    "claude": {
        "names": ["Claude"],
        "bundles": ["com.anthropic.claudefordesktop"],
        "launch": "Claude",
        "kind": "generic",
    },
    "doubao": {
        "names": ["豆包", "Doubao"],
        "bundles": ["com.bot.pc.doubao"],
        "launch": "Doubao",
        "kind": "generic",
    },
    "豆包": {
        "names": ["豆包", "Doubao"],
        "bundles": ["com.bot.pc.doubao"],
        "launch": "Doubao",
        "kind": "generic",
    },
    "chrome": {
        "names": ["Google Chrome"],
        "bundles": ["com.google.Chrome"],
        "launch": "Google Chrome",
        "kind": "generic",
    },
    "safari": {
        "names": ["Safari", "Safari浏览器"],
        "bundles": ["com.apple.Safari"],
        "launch": "Safari",
        "kind": "generic",
    },
    "vscode": {
        "names": ["Code", "Visual Studio Code"],
        "bundles": ["com.microsoft.VSCode"],
        "launch": "Visual Studio Code",
        "kind": "generic",
    },
    "wechat": {
        "names": ["WeChat", "微信"],
        "bundles": ["com.tencent.xinWeChat"],
        "launch": "WeChat",
        "kind": "generic",
    },
    "微信": {
        "names": ["WeChat", "微信"],
        "bundles": ["com.tencent.xinWeChat"],
        "launch": "WeChat",
        "kind": "generic",
    },
    "wecom": {
        "names": ["企业微信", "WeCom"],
        "bundles": ["com.tencent.WeWorkMac"],
        "launch": "WeCom",
        "kind": "generic",
    },
    "企业微信": {
        "names": ["企业微信", "WeCom"],
        "bundles": ["com.tencent.WeWorkMac"],
        "launch": "WeCom",
        "kind": "generic",
    },
    "feishu": {
        "names": ["Feishu", "飞书", "Lark"],
        "bundles": ["com.bytedance.macos.feishu", "com.electron.lark", "com.bytedance.feishu"],
        "launch": "Feishu",
        "kind": "generic",
    },
    "飞书": {
        "names": ["Feishu", "飞书", "Lark"],
        "bundles": ["com.bytedance.macos.feishu", "com.electron.lark", "com.bytedance.feishu"],
        "launch": "Feishu",
        "kind": "generic",
    },
    "terminal": {
        "names": ["Terminal", "终端"],
        "bundles": ["com.apple.Terminal"],
        "launch": "Terminal",
        "kind": "generic",
    },
    "终端": {
        "names": ["Terminal", "终端"],
        "bundles": ["com.apple.Terminal"],
        "launch": "Terminal",
        "kind": "generic",
    },
    "iterm": {
        "names": ["iTerm2", "iTerm"],
        "bundles": ["com.googlecode.iterm2"],
        "launch": "iTerm",
        "kind": "generic",
    },
    "finder": {
        "names": ["Finder", "访达"],
        "bundles": ["com.apple.finder"],
        "launch": "Finder",
        "kind": "generic",
    },
}

KEYCODES: Dict[str, int] = {
    "return": 36,
    "enter": 36,
    "tab": 48,
    "space": 49,
    "delete": 51,
    "backspace": 51,
    "escape": 53,
    "esc": 53,
    "forwarddelete": 117,
    "left": 123,
    "right": 124,
    "down": 125,
    "up": 126,
    "home": 115,
    "end": 119,
    "pageup": 116,
    "pagedown": 121,
    "a": 0, "s": 1, "d": 2, "f": 3, "h": 4, "g": 5, "z": 6, "x": 7,
    "c": 8, "v": 9, "b": 11, "q": 12, "w": 13, "e": 14, "r": 15,
    "y": 16, "t": 17, "1": 18, "2": 19, "3": 20, "4": 21, "6": 22,
    "5": 23, "=": 24, "9": 25, "7": 26, "-": 27, "8": 28, "0": 29,
    "]": 30, "o": 31, "u": 32, "[": 33, "i": 34, "p": 35, "l": 37,
    "j": 38, "'": 39, "k": 40, ";": 41, "\\": 42, ",": 43, "/": 44,
    "n": 45, "m": 46, ".": 47, "`": 50,
}

DEFAULT_TMP_DIR = os.environ.get("OPENCODE_TMP_DIR") or os.path.join(tempfile.gettempdir(), "opencode")

GROK_SIDEBAR_SKIP = {
    "New Chat", "Automations", "Customize", "Projects", "New Project",
    "Repositories", "More", "Show more", "Less", "Settings", "Search",
    "Home", "Inbox", "Archive", "Upgrade", "Help",
}

CHATGPT_SIDEBAR_SKIP_EXACT = {
    "首页", "资料空间", "定时任务", "插件", "代码审查", "站点", "图像",
    "新聊天", "置顶", "项目", "最近", "展开显示", "收起显示", "隐藏侧边栏",
    "显示侧边栏", "返回", "前进", "添加新项目", "取消置顶聊天", "置顶聊天",
    "归档聊天", "删除聊天", "重命名", "Home", "Library", "Projects", "Recent",
    "New chat", "Pinned", "Search", "Settings", "Back", "Forward",
    "Hide sidebar", "Show sidebar", "Show more", "Show less",
}

WORKBUDDY_SIDEBAR_SKIP_EXACT = {
    "收起侧边栏", "展开侧边栏", "搜索", "筛选", "消息中心", "新建对话",
    "新对话", "设置", "技能", "插件", "任务", "首页",
}

PENDING_ACTION_KEYWORDS = (
    "approve", "allow", "confirm", "accept", "run command", "review",
    "批准", "允许", "确认执行", "同意", "继续执行", "审查",
)


def now_str() -> str:
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def is_screen_locked() -> bool:
    sess = Quartz.CGSessionCopyCurrentDictionary() or {}
    return bool(sess.get("CGSSessionScreenIsLocked", False))


def ax_permission_error() -> Optional[Dict[str, Any]]:
    if bool(AS.AXIsProcessTrusted()):
        return None
    return {
        "error": "Accessibility permission is not granted (AXIsProcessTrusted=False).",
        "ax_trusted": False,
        "how_to_fix": (
            "Open System Settings -> Privacy & Security -> Accessibility and enable OpenCode (or Terminal). "
            "If OpenCode just updated/restarted, toggle OpenCode OFF and back ON (or remove and re-add it) to refresh macOS TCC trust."
        ),
    }


def ax_attr(el: Any, attr: str) -> Any:
    try:
        err, val = AS.AXUIElementCopyAttributeValue(el, attr, None)
        return val if err == 0 else None
    except Exception:
        return None


def ax_rect(el: Any) -> Optional[Tuple[float, float, float, float]]:
    p = ax_attr(el, "AXPosition")
    s = ax_attr(el, "AXSize")
    if p is None or s is None:
        return None
    ok1, pt = AS.AXValueGetValue(p, AS.kAXValueCGPointType, None)
    ok2, sz = AS.AXValueGetValue(s, AS.kAXValueCGSizeType, None)
    if ok1 and ok2:
        return (float(pt.x), float(pt.y), float(sz.width), float(sz.height))
    return None


def ax_window_number(win: Any) -> Optional[int]:
    try:
        fn = getattr(AS, "_AXUIElementGetWindow", None)
        if fn is not None:
            err, wid = fn(win, None)
            if err == 0 and wid:
                return int(wid)
    except Exception:
        pass
    return None


def resolve_app(query: str) -> Tuple[Optional[AppKit.NSRunningApplication], str, str]:
    """Return (NSRunningApplication | None, adapter_kind, launch_name)."""
    q = query.strip().lower()
    alias = APP_ALIASES.get(q)
    ws = AppKit.NSWorkspace.sharedWorkspace()
    running = list(ws.runningApplications())

    if alias:
        for bid in alias["bundles"]:
            for app in running:
                if (app.bundleIdentifier() or "") == bid:
                    return app, alias["kind"], alias["launch"]
        for name in alias["names"]:
            for app in running:
                if (app.localizedName() or "") == name:
                    return app, alias["kind"], alias["launch"]
        return None, alias["kind"], alias["launch"]

    # Direct exact match
    for app in running:
        name = (app.localizedName() or "").lower()
        bid = (app.bundleIdentifier() or "").lower()
        if q == name or q == bid:
            return app, infer_kind(app), app.localizedName() or query

    # Partial match (prefer regular GUI apps over background helpers)
    partials = []
    for app in running:
        name = (app.localizedName() or "").lower()
        bid = (app.bundleIdentifier() or "").lower()
        if q in name or q in bid:
            is_reg = app.activationPolicy() == AppKit.NSApplicationActivationPolicyRegular
            partials.append((0 if is_reg else 1, app))
    if partials:
        partials.sort(key=lambda pair: pair[0])
        app = partials[0][1]
        return app, infer_kind(app), app.localizedName() or query

    return None, "generic", query


def infer_kind(app: AppKit.NSRunningApplication) -> str:
    bid = (app.bundleIdentifier() or "").lower()
    name = (app.localizedName() or "").lower()
    if bid == "com.todesktop.230313mzl4w4u92" or "grok build" in name or name == "cursor":
        return "grok_build"
    if bid in ("com.openai.codex", "com.openai.chat") or "chatgpt" in name:
        return "chatgpt"
    if bid == "com.tencent.workbuddy.mac" or "workbuddy" in name:
        return "workbuddy"
    if bid == "ai.opencode.desktop" or "opencode" in name:
        return "opencode"
    return "generic"


def get_app_ax(app: AppKit.NSRunningApplication) -> Any:
    el = AS.AXUIElementCreateApplication(app.processIdentifier())
    AS.AXUIElementSetAttributeValue(el, "AXManualAccessibility", True)
    AS.AXUIElementSetAttributeValue(el, "AXEnhancedUserInterface", True)
    return el


def pick_main_window(app_ax: Any, window_id: Optional[int] = None) -> Optional[Any]:
    wins = ax_attr(app_ax, "AXWindows") or []
    if not wins:
        return None

    if window_id is not None:
        # Match by AXWindowNumber if available, otherwise match CGWindow bounds/title
        for w in wins:
            wid = ax_window_number(w)
            if wid == window_id:
                return w
        cg_wins = Quartz.CGWindowListCopyWindowInfo(
            Quartz.kCGWindowListOptionIncludingWindow, window_id
        ) or []
        if cg_wins:
            target_b = cg_wins[0].get("kCGWindowBounds") or {}
            target_title = cg_wins[0].get("kCGWindowName") or ""
            for w in wins:
                r = ax_rect(w)
                t = ax_attr(w, "AXTitle") or ""
                if target_title and t == target_title:
                    return w
                if r and abs(r[0] - float(target_b.get("X", -9999))) < 5 and abs(r[2] - float(target_b.get("Width", -9999))) < 5:
                    return w

    best = None
    best_score = -1.0
    for w in wins:
        title = ax_attr(w, "AXTitle") or ""
        subrole = ax_attr(w, "AXSubrole") or ""
        minimized = bool(ax_attr(w, "AXMinimized"))
        r = ax_rect(w)
        area = (r[2] * r[3]) if r else 0.0
        score = area
        if subrole == "AXStandardWindow":
            score += 1e7
        if title and title != "Window":
            score += 1e5
        if minimized:
            score -= 5e6
        if score > best_score:
            best_score = score
            best = w
    return best


def activate_app(
    app: Optional[AppKit.NSRunningApplication],
    launch_name: str,
    wait_sec: float = 0.4,
    window_id: Optional[int] = None,
) -> Optional[AppKit.NSRunningApplication]:
    if app is None:
        subprocess.run(["open", "-a", launch_name], check=False)
        deadline = time.time() + 6.0
        while time.time() < deadline:
            found, _, _ = resolve_app(launch_name)
            if found is not None:
                app = found
                break
            time.sleep(0.3)
        if app is None:
            return None

    flags = AppKit.NSApplicationActivateAllWindows | AppKit.NSApplicationActivateIgnoringOtherApps
    app.activateWithOptions_(flags)
    time.sleep(wait_sec)
    el = get_app_ax(app)
    win = pick_main_window(el, window_id=window_id)
    if win is not None:
        AS.AXUIElementPerformAction(win, "AXRaise")
        time.sleep(0.15)
    return app


def cg_windows_for_pid(pid: int) -> List[Dict[str, Any]]:
    wins = Quartz.CGWindowListCopyWindowInfo(Quartz.kCGWindowListOptionAll, Quartz.kCGNullWindowID) or []
    out = []
    for w in wins:
        if w.get("kCGWindowOwnerPID") == pid and w.get("kCGWindowLayer") == 0:
            b = w.get("kCGWindowBounds") or {}
            if b.get("Width", 0) > 50 and b.get("Height", 0) > 50:
                out.append({
                    "id": int(w.get("kCGWindowNumber")),
                    "title": w.get("kCGWindowName") or "",
                    "onscreen": bool(w.get("kCGWindowIsOnscreen")),
                    "bounds": {
                        "x": float(b.get("X", 0)),
                        "y": float(b.get("Y", 0)),
                        "w": float(b.get("Width", 0)),
                        "h": float(b.get("Height", 0)),
                    },
                })
    return out


def pick_best_cg_window(wins: List[Dict[str, Any]], window_id: Optional[int] = None) -> Optional[Dict[str, Any]]:
    if not wins:
        return None
    if window_id is not None:
        for w in wins:
            if w["id"] == window_id:
                return w
    def score(w: Dict[str, Any]) -> Tuple[int, int, float]:
        has_title = 1 if (w["title"] and w["title"] != "Window") else 0
        onscreen = 1 if w["onscreen"] else 0
        area = w["bounds"]["w"] * w["bounds"]["h"]
        return (has_title, onscreen, area)
    return max(wins, key=score)


# ---------------- Low-level input ----------------

def cg_click(x: float, y: float, button: str = "left", double: bool = False) -> None:
    pt = Quartz.CGPoint(x, y)
    if button == "right":
        down_t, up_t, btn = Quartz.kCGEventRightMouseDown, Quartz.kCGEventRightMouseUp, Quartz.kCGMouseButtonRight
    else:
        down_t, up_t, btn = Quartz.kCGEventLeftMouseDown, Quartz.kCGEventLeftMouseUp, Quartz.kCGMouseButtonLeft

    move = Quartz.CGEventCreateMouseEvent(None, Quartz.kCGEventMouseMoved, pt, btn)
    Quartz.CGEventPost(Quartz.kCGHIDEventTap, move)
    time.sleep(0.03)

    clicks = 2 if double else 1
    for i in range(clicks):
        down = Quartz.CGEventCreateMouseEvent(None, down_t, pt, btn)
        up = Quartz.CGEventCreateMouseEvent(None, up_t, pt, btn)
        Quartz.CGEventSetIntegerValueField(down, Quartz.kCGMouseEventClickState, i + 1)
        Quartz.CGEventSetIntegerValueField(up, Quartz.kCGMouseEventClickState, i + 1)
        Quartz.CGEventPost(Quartz.kCGHIDEventTap, down)
        time.sleep(0.03)
        Quartz.CGEventPost(Quartz.kCGHIDEventTap, up)
        time.sleep(0.04)


def cg_key(combo: str) -> None:
    parts = [p.strip().lower() for p in combo.split("+") if p.strip()]
    if not parts:
        raise ValueError("Empty key combo")
    key_name = parts[-1]
    mods = parts[:-1]
    if key_name not in KEYCODES:
        raise ValueError(f"Unknown key name: {key_name!r}")
    kc = KEYCODES[key_name]
    flags = 0
    for m in mods:
        if m in ("cmd", "command", "super"):
            flags |= Quartz.kCGEventFlagMaskCommand
        elif m in ("ctrl", "control"):
            flags |= Quartz.kCGEventFlagMaskControl
        elif m in ("opt", "option", "alt"):
            flags |= Quartz.kCGEventFlagMaskAlternate
        elif m == "shift":
            flags |= Quartz.kCGEventFlagMaskShift
        else:
            raise ValueError(f"Unknown modifier: {m!r}")

    down = Quartz.CGEventCreateKeyboardEvent(None, kc, True)
    up = Quartz.CGEventCreateKeyboardEvent(None, kc, False)
    if flags:
        Quartz.CGEventSetFlags(down, flags)
        Quartz.CGEventSetFlags(up, flags)
    Quartz.CGEventPost(Quartz.kCGHIDEventTap, down)
    time.sleep(0.03)
    Quartz.CGEventPost(Quartz.kCGHIDEventTap, up)
    time.sleep(0.04)


def cg_scroll(x: float, y: float, dy: int = -5, dx: int = 0) -> None:
    move = Quartz.CGEventCreateMouseEvent(None, Quartz.kCGEventMouseMoved, Quartz.CGPoint(x, y), Quartz.kCGMouseButtonLeft)
    Quartz.CGEventPost(Quartz.kCGHIDEventTap, move)
    time.sleep(0.03)
    ev = Quartz.CGEventCreateScrollWheelEvent(None, Quartz.kCGScrollEventUnitLine, 2, int(dy), int(dx))
    Quartz.CGEventPost(Quartz.kCGHIDEventTap, ev)
    time.sleep(0.05)


def paste_text(text: str, preserve_clipboard: bool = True) -> None:
    pb = AppKit.NSPasteboard.generalPasteboard()
    prev_text = None
    if preserve_clipboard:
        types = list(pb.types() or [])
        # Only attempt simple restoration when clipboard held plain text (avoid clobbering images/files)
        if AppKit.NSPasteboardTypeString in types and AppKit.NSPasteboardTypeTIFF not in types:
            prev_text = pb.stringForType_(AppKit.NSPasteboardTypeString)
    pb.clearContents()
    pb.setString_forType_(text, AppKit.NSPasteboardTypeString)
    time.sleep(0.06)
    cg_key("cmd+v")
    time.sleep(0.28)
    if preserve_clipboard and prev_text is not None:
        pb.clearContents()
        pb.setString_forType_(prev_text, AppKit.NSPasteboardTypeString)


# ---------------- AX traversal & Markdown table reconstruction ----------------

def walk_elements(
    el: Any,
    out: List[Dict[str, Any]],
    max_depth: int = 45,
    depth: int = 0,
    parent_role: str = "",
) -> None:
    if depth > max_depth:
        return
    role = ax_attr(el, "AXRole") or ""
    # Skip menu bars and AXColumn (AXColumn in Chromium/Electron AXTable duplicates AXRow content)
    if role in ("AXMenuBar", "AXColumn"):
        return
    children = ax_attr(el, "AXChildren") or []
    # Inside an AXTable, skip the trailing AXGroup header mirror (direct AXCell children, no AXRow),
    # while keeping <thead> wrapper AXGroups whose children are AXRow nodes.
    if parent_role == "AXTable" and role == "AXGroup":
        child_roles = [ax_attr(c, "AXRole") or "" for c in children]
        if "AXRow" not in child_roles:
            return

    subrole = ax_attr(el, "AXSubrole") or ""
    title = ax_attr(el, "AXTitle") or ""
    desc = ax_attr(el, "AXDescription") or ""
    placeholder = ax_attr(el, "AXPlaceholderValue") or ""
    val = ax_attr(el, "AXValue")
    val_s = val if isinstance(val, str) else ""
    enabled = ax_attr(el, "AXEnabled")
    rect = ax_rect(el)
    out.append({
        "el": el,
        "depth": depth,
        "role": role,
        "subrole": subrole,
        "title": title,
        "desc": desc,
        "placeholder": placeholder,
        "value": val_s,
        "enabled": bool(enabled) if enabled is not None else True,
        "rect": rect,
    })
    for c in children:
        walk_elements(c, out, max_depth=max_depth, depth=depth + 1, parent_role=role)


def join_inline_fragments(frags: List[str]) -> str:
    """Join inline AXStaticText fragments cleanly while preserving explicit block items."""
    if not frags:
        return ""
    lines: List[str] = []
    cur = ""
    punct_no_space_before = set("，。、；：！？）】》,.!?;:)]}>%")
    punct_no_space_after = set("（【《([<{/“‘")
    for raw in frags:
        if raw.startswith("\n") or raw.startswith("| ") or raw.startswith("### "):
            if cur:
                lines.append(cur)
                cur = ""
            lines.append(raw.strip("\n"))
            continue
        s = raw.strip()
        if not s:
            continue
        if not cur:
            cur = s
            continue
        if s[0] in punct_no_space_before or cur[-1] in punct_no_space_after:
            cur += s
        elif len(s) <= 28 and not cur.endswith(("。", "！", "？", "：", ".", "!", "?", ":")):
            need_space = cur[-1].isascii() and s[0].isascii() and cur[-1].isalnum() and s[0].isalnum()
            cur += (" " if need_space else "") + s
        elif cur.endswith(("。", "！", "？", ".", "!", "?")) or len(s) > 40:
            lines.append(cur)
            cur = s
        else:
            need_space = cur[-1].isascii() and s[0].isascii()
            cur += (" " if need_space else "") + s
    if cur:
        lines.append(cur)
    return "\n".join(lines)


def format_table_from_nodes(nodes: List[Dict[str, Any]], start_idx: int) -> Tuple[str, int]:
    """Reconstruct a Markdown table starting at an AXTable node and return (markdown, next_idx)."""
    table_depth = nodes[start_idx]["depth"]
    rows: List[List[str]] = []
    cur_row: Optional[List[str]] = None
    cur_cell_frags: List[str] = []
    in_cell = False
    cell_depth = -1

    i = start_idx + 1
    while i < len(nodes) and nodes[i]["depth"] > table_depth:
        n = nodes[i]
        r = n["role"]
        d = n["depth"]

        if in_cell and d <= cell_depth:
            if cur_row is not None:
                cell_txt = join_inline_fragments(cur_cell_frags).replace("\n", " ").replace("|", "\\|").strip()
                cur_row.append(cell_txt)
            cur_cell_frags = []
            in_cell = False
            cell_depth = -1

        if r == "AXRow":
            if cur_row is not None and any(c for c in cur_row):
                rows.append(cur_row)
            cur_row = []
        elif r == "AXCell":
            if cur_row is None:
                cur_row = []
            in_cell = True
            cell_depth = d
            cur_cell_frags = []
        elif in_cell and r == "AXStaticText":
            v = n["value"].strip()
            if v:
                cur_cell_frags.append(v)
        i += 1

    if in_cell and cur_row is not None:
        cell_txt = join_inline_fragments(cur_cell_frags).replace("\n", " ").replace("|", "\\|").strip()
        cur_row.append(cell_txt)
    if cur_row is not None and any(c for c in cur_row):
        rows.append(cur_row)

    if not rows:
        return "", i

    col_count = max(len(r) for r in rows)
    md_lines: List[str] = []
    for r_idx, row in enumerate(rows):
        padded = row + [""] * (col_count - len(row))
        md_lines.append("| " + " | ".join(padded) + " |")
        if r_idx == 0 and len(rows) > 1:
            md_lines.append("| " + " | ".join(["---"] * col_count) + " |")
    return "\n" + "\n".join(md_lines) + "\n", i


def detect_pane_splitters(win: Any, nodes: List[Dict[str, Any]]) -> Tuple[float, Optional[float]]:
    """Return (left_sidebar_max_x, right_pane_min_x | None) using AXSplitter positions."""
    win_rect = ax_rect(win)
    win_x = win_rect[0] if win_rect else 0.0
    win_w = win_rect[2] if win_rect else 1440.0

    left_candidates: List[float] = []
    right_candidates: List[float] = []
    for n in nodes:
        if n["role"] != "AXSplitter" or not n["rect"]:
            continue
        x, _y, w, h = n["rect"]
        # Only vertical full-height splitters
        if h < 200 or w > 40:
            continue
        rel_x = x - win_x
        desc = (n["desc"] + " " + n["title"]).lower()
        if any(k in desc for k in ("sidebar", "导航", "侧边栏")):
            left_candidates.append(x + w)
        elif any(k in desc for k in ("右栏", "right", "preview", "inspector")):
            right_candidates.append(x)
        elif 120 <= rel_x <= win_w * 0.45:
            left_candidates.append(x + w)
        elif win_w * 0.52 <= rel_x <= win_w * 0.92:
            right_candidates.append(x)

    left_x = min(left_candidates) if left_candidates else (win_x + min(340.0, win_w * 0.25))
    right_x = min(right_candidates) if right_candidates else None
    return left_x, right_x


def truncate_text(text: str, max_chars: int) -> Tuple[str, bool]:
    if max_chars <= 0 or len(text) <= max_chars:
        return text, False
    head_len = max(300, int(max_chars * 0.35))
    tail_len = max(500, max_chars - head_len)
    omitted = len(text) - head_len - tail_len
    if omitted <= 40:
        return text, False
    return f"{text[:head_len]}\n\n…（省略中间 {omitted} 字符，可传 --max-chars 0 读取全文）…\n\n{text[-tail_len:]}", True


def detect_pending_actions(buttons: List[Dict[str, Any]], min_x: float = 0.0, max_x: Optional[float] = None) -> List[str]:
    found: List[str] = []
    for b in buttons:
        if not b["enabled"]:
            continue
        r = b["rect"]
        if r:
            if r[0] < min_x:
                continue
            if max_x is not None and r[0] > max_x:
                continue
        lbl = (b["title"] or b["desc"] or "").strip()
        if not lbl or len(lbl) > 40:
            continue
        low = lbl.lower()
        if any(k == low or low.startswith(k + " ") for k in PENDING_ACTION_KEYWORDS):
            if lbl not in found:
                found.append(lbl)
    return found[:8]


# ---------------- App-specific parsers ----------------

def parse_grok_build(win: Any, tail: int = 2, max_chars: int = 8000) -> Dict[str, Any]:
    nodes: List[Dict[str, Any]] = []
    walk_elements(win, nodes)

    window_title = ax_attr(win, "AXTitle") or ""
    left_x, right_x = detect_pane_splitters(win, nodes)

    inputs = [n for n in nodes if n["role"] in ("AXTextArea", "AXTextField", "AXComboBox")]
    prompt_input = next((n for n in inputs if n["desc"] == "Prompt"), None)
    if prompt_input is None:
        text_areas = [n for n in inputs if n["role"] == "AXTextArea" and (not n["rect"] or n["rect"][0] >= left_x - 20)]
        prompt_input = text_areas[-1] if text_areas else None

    buttons = [n for n in nodes if n["role"] == "AXButton"]
    btn_labels = [n["desc"] or n["title"] for n in buttons if (n["desc"] or n["title"])]

    # Detect status
    stop_btns = [
        b for b in buttons
        if b["enabled"]
        and (not b["rect"] or b["rect"][0] >= left_x - 20)
        and any(k in (b["title"] + " " + b["desc"]).lower() for k in ("stop", "cancel", "abort", "停止"))
    ]
    status = "running" if stop_btns else "idle"

    # Active thread from hidden heading like "Chat: xxx"
    active_thread = ""
    for n in nodes:
        if n["role"] == "AXHeading" and n["title"].startswith("Chat:"):
            active_thread = n["title"].split("Chat:", 1)[1].strip()
            break

    # Sidebar thread buttons
    threads: List[str] = []
    for n in buttons:
        lbl = (n["title"] or n["desc"]).strip()
        r = n["rect"]
        if not lbl or not r:
            continue
        if r[0] < left_x - 10 and r[1] > 140 and lbl not in GROK_SIDEBAR_SKIP:
            if not re.match(r"^\d+[smhd]$", lbl) and lbl not in threads:
                threads.append(lbl)

    # Extract conversation tokens strictly inside main chat pane (x >= left_x)
    tokens: List[Tuple[str, str]] = []
    i = 0
    while i < len(nodes):
        n = nodes[i]
        r = n["role"]
        rect = n["rect"]
        if rect and rect[0] + rect[2] <= left_x + 2:
            i += 1
            continue
        if right_x is not None and rect and rect[0] >= right_x:
            i += 1
            continue

        if r == "AXTable":
            md_table, next_i = format_table_from_nodes(nodes, i)
            if md_table:
                tokens.append(("TEXT", md_table))
            i = next_i
            continue

        lbl = (n["desc"] or n["title"]).strip()
        if r == "AXButton":
            if lbl in ("Copy message", "Fork chat", "Restore Checkpoint", "Review", "Scroll to bottom"):
                tokens.append(("MARK", lbl))
            elif lbl.startswith(("Worked for", "To-do summary", "Thought for")):
                tokens.append(("META", lbl))
        elif r == "AXHeading":
            t = n["title"].strip()
            if t.startswith("Chat:"):
                i += 1
                continue
        elif r == "AXStaticText":
            v = n["value"].strip()
            if v:
                if active_thread and v == f"Chat: {active_thread}":
                    i += 1
                    continue
                tokens.append(("TEXT", v))
        i += 1

    # Split into turns around Restore Checkpoint / Copy message
    turns: List[Dict[str, Any]] = []
    buf: List[str] = []
    metas: List[str] = []
    seen_scroll_bottom = False
    for kind, val in tokens:
        if kind == "MARK" and val == "Scroll to bottom":
            seen_scroll_bottom = True
            break
        if kind == "MARK" and val == "Restore Checkpoint":
            if buf:
                turns.append({"role": "user", "text": join_inline_fragments(buf)})
                buf = []
                metas = []
            continue
        if kind == "MARK" and val == "Copy message":
            if buf:
                turns.append({"role": "assistant", "meta": metas[:], "text": join_inline_fragments(buf)})
                buf = []
                metas = []
            continue
        if kind == "MARK" and val in ("Fork chat", "Review"):
            continue
        if kind == "META":
            metas.append(val)
            continue
        if kind == "TEXT":
            if not buf and (val.endswith(" ago") or re.match(r"^\d+ files? changed$", val)):
                continue
            # Avoid duplicating meta label like "Worked for 15h 51m" if already captured as META
            if not buf and metas and val in metas:
                continue
            buf.append(val)

    changed_files: List[str] = []
    if buf and not seen_scroll_bottom:
        turns.append({"role": "assistant_streaming", "meta": metas[:], "text": join_inline_fragments(buf)})
    elif buf:
        joined = join_inline_fragments(buf)
        # Trailing file-diff summary items like "foo.py+123" or "bar.sh +12 -3" belong in changed_files
        parts = joined.split()
        if parts and all(re.match(r"^[\w./\-]+(?:[+-]\d+)+$", w) or re.match(r"^[+-]\d+$", w) for w in parts):
            changed_files = parts
        elif joined and not re.search(r"\bfiles? changed\b", joined):
            turns.append({"role": "tail_or_streaming", "meta": metas[:], "text": joined})

    recent = turns[-max(1, tail * 2):]
    any_truncated = False
    for t in recent:
        t["text"], was_trunc = truncate_text(t["text"], max_chars)
        any_truncated = any_truncated or was_trunc

    return {
        "app": "Grok Build (Cursor)",
        "window_title": window_title,
        "active_thread": active_thread,
        "status": status,
        "pending_actions": detect_pending_actions(buttons, min_x=left_x, max_x=right_x),
        "input": {
            "found": prompt_input is not None,
            "value": (prompt_input["value"] if prompt_input else "").strip("\n"),
            "rect": prompt_input["rect"] if prompt_input else None,
        },
        "threads": threads[:15],
        "recent_turns": recent,
        "changed_files": changed_files,
        "truncated": any_truncated,
        "tail_buttons": btn_labels[-15:],
    }


def parse_chatgpt(win: Any, tail: int = 2, max_chars: int = 8000) -> Dict[str, Any]:
    nodes: List[Dict[str, Any]] = []
    walk_elements(win, nodes)

    window_title = ax_attr(win, "AXTitle") or ""
    left_x, right_x = detect_pane_splitters(win, nodes)

    inputs = [n for n in nodes if n["role"] in ("AXTextArea", "AXTextField")]
    composer = next(
        (
            n for n in inputs
            if any(k in (n["title"] + " " + n["desc"]) for k in ("Codex", "ChatGPT", "发送", "Ask", "Message"))
        ),
        None,
    )
    if composer is None and inputs:
        composer = inputs[-1]

    buttons = [n for n in nodes if n["role"] == "AXButton"]
    stop_btns = [
        b for b in buttons
        if b["enabled"]
        and (not b["rect"] or b["rect"][0] >= left_x - 20)
        and any(k in (b["title"] + " " + b["desc"]).lower() for k in ("停止", "stop", "cancel", "中断"))
    ]
    status = "running" if stop_btns else "idle"

    # Extract sidebar threads (x < left_x)
    threads: List[str] = []
    for n in buttons:
        lbl = (n["title"] or n["desc"]).strip()
        r = n["rect"]
        if not lbl or not r or r[0] >= left_x - 10 or r[1] < 160:
            continue
        if lbl in CHATGPT_SIDEBAR_SKIP_EXACT or lbl.startswith("在 ") and lbl.endswith("中开始新聊天"):
            continue
        if lbl not in threads:
            threads.append(lbl)

    user_headings = {"你说：", "You said:"}
    assistant_headings = {"ChatGPT 说：", "ChatGPT said:", "Codex 说：", "Codex said:"}
    end_headings = {"最新一条回复", "Latest response"}
    all_headings = user_headings | assistant_headings | end_headings

    turns: List[Dict[str, Any]] = []
    cur_role: Optional[str] = None
    cur_frags: List[str] = []
    cur_meta: List[str] = []
    pending_meta: List[str] = []
    saw_end_heading = False

    def flush() -> None:
        nonlocal cur_frags, cur_meta
        if cur_role and cur_frags:
            turns.append({
                "role": cur_role,
                "meta": cur_meta[:],
                "text": join_inline_fragments(cur_frags),
            })
        cur_frags = []
        cur_meta = []

    i = 0
    while i < len(nodes):
        n = nodes[i]
        r = n["role"]
        t = n["title"].strip()

        if r == "AXHeading":
            if t in user_headings:
                flush()
                cur_role = "user"
                i += 1
                continue
            elif t in assistant_headings:
                flush()
                cur_role = "assistant"
                cur_meta = pending_meta[:]
                pending_meta = []
                i += 1
                continue
            elif t in end_headings:
                flush()
                cur_role = None
                saw_end_heading = True
                break

        if cur_role is not None:
            if r == "AXTable":
                md_table, next_i = format_table_from_nodes(nodes, i)
                if md_table:
                    cur_frags.append(md_table)
                i = next_i
                continue
            if r == "AXButton":
                if t.startswith(("用时 ", "Thought for ", "Worked for ", "Reasoned for ")):
                    if cur_role == "assistant":
                        cur_meta.append(t)
                    else:
                        pending_meta.append(t)
                i += 1
                continue
            if r == "AXStaticText":
                v = n["value"].strip()
                if v and v not in all_headings:
                    cur_frags.append(v)
        i += 1

    flush()
    if status == "idle" and turns and turns[-1]["role"] == "assistant" and not saw_end_heading:
        last_txt = turns[-1]["text"]
        if any(k in last_txt[-120:] for k in ("正在运行", "正在思考", "Thinking", "Searching")):
            status = "running"

    recent = turns[-max(1, tail * 2):]
    any_truncated = False
    for turn in recent:
        turn["text"], was_trunc = truncate_text(turn["text"], max_chars)
        any_truncated = any_truncated or was_trunc

    return {
        "app": "ChatGPT",
        "window_title": window_title,
        "active_thread": window_title,
        "status": status,
        "pending_actions": detect_pending_actions(buttons, min_x=left_x, max_x=right_x),
        "input": {
            "found": composer is not None,
            "title": composer["title"] if composer else "",
            "value": (composer["value"] if composer else "").strip("\n"),
            "rect": composer["rect"] if composer else None,
        },
        "threads": threads[:15],
        "recent_turns": recent,
        "truncated": any_truncated,
    }


def parse_workbuddy(win: Any, tail: int = 2, max_chars: int = 8000) -> Dict[str, Any]:
    nodes: List[Dict[str, Any]] = []
    walk_elements(win, nodes)

    window_title = ax_attr(win, "AXTitle") or ""
    left_x, right_x = detect_pane_splitters(win, nodes)
    win_rect = ax_rect(win)
    chat_max_x = right_x if right_x is not None else ((win_rect[0] + win_rect[2]) if win_rect else 2000.0)

    # Composer lives in the middle chat pane (NOT the right artifact preview pane!)
    composer_candidates = [
        n for n in nodes
        if n["role"] in ("AXTextArea", "AXTextField")
        and n["rect"]
        and left_x - 20 <= n["rect"][0] < chat_max_x - 20
        and n["rect"][3] > 10
    ]
    composer = None
    if composer_candidates:
        composer_candidates.sort(key=lambda n: (n["rect"][1] + n["rect"][3], n["rect"][2]), reverse=True)
        composer = composer_candidates[0]

    buttons = [n for n in nodes if n["role"] == "AXButton"]
    stop_btns = [
        b for b in buttons
        if b["enabled"]
        and b["rect"]
        and left_x - 20 <= b["rect"][0] < chat_max_x
        and any(k in (b["title"] + " " + b["desc"]).lower() for k in ("停止", "stop", "取消", "中断"))
    ]
    status = "running" if stop_btns else "idle"

    # Left sidebar threads
    threads: List[str] = []
    for n in buttons:
        lbl = (n["title"] or n["desc"]).strip()
        r = n["rect"]
        if not lbl or not r or r[0] >= left_x - 10 or r[1] < 100:
            continue
        if lbl in WORKBUDDY_SIDEBAR_SKIP_EXACT or lbl.startswith("查看更多"):
            continue
        if lbl not in threads:
            threads.append(lbl)

    # Extract middle-pane conversation text cleanly (skipping right preview pane & composer placeholder)
    active_thread = ""
    composer_y = composer["rect"][1] if (composer and composer["rect"]) else 99999.0
    tokens: List[Tuple[str, str]] = []
    i = 0
    while i < len(nodes):
        n = nodes[i]
        r = n["role"]
        rect = n["rect"]
        if not rect or rect[0] < left_x - 5 or rect[0] >= chat_max_x - 5:
            i += 1
            continue
        if rect[1] >= composer_y - 5:
            i += 1
            continue

        if r == "AXTable":
            md_table, next_i = format_table_from_nodes(nodes, i)
            if md_table:
                tokens.append(("TEXT", md_table))
            i = next_i
            continue

        lbl = (n["title"] or n["desc"]).strip()
        if r == "AXStaticText":
            v = n["value"].strip()
            if not v:
                i += 1
                continue
            if not active_thread and rect[1] < 90:
                active_thread = v
                i += 1
                continue
            if v in ("WorkBuddy", "过程消息"):
                tokens.append(("ASSISTANT_MARK", v))
            elif v.startswith("WorkBuddy 操作中"):
                status = "running"
                tokens.append(("META", v))
            elif v.startswith("已完成 "):
                tokens.append(("META", v))
            else:
                tokens.append(("TEXT", v))
        elif r == "AXButton":
            if lbl in ("将对话及产物回退到此消息前", "编辑"):
                tokens.append(("USER_END", lbl))
            elif lbl in ("点赞", "点踩"):
                tokens.append(("ASSISTANT_END", lbl))
        i += 1

    # Segment middle-pane tokens into turns
    turns: List[Dict[str, Any]] = []
    buf: List[str] = []
    metas: List[str] = []
    cur_hint: Optional[str] = None
    for kind, val in tokens:
        if kind == "USER_END":
            if buf:
                turns.append({"role": "user", "text": join_inline_fragments(buf)})
                buf = []
                metas = []
                cur_hint = None
        elif kind == "ASSISTANT_MARK":
            if buf and cur_hint != "assistant":
                turns.append({"role": "user", "text": join_inline_fragments(buf)})
                buf = []
                metas = []
            cur_hint = "assistant"
        elif kind == "ASSISTANT_END":
            if buf:
                turns.append({"role": "assistant", "meta": metas[:], "text": join_inline_fragments(buf)})
                buf = []
                metas = []
                cur_hint = None
        elif kind == "META":
            metas.append(val)
        elif kind == "TEXT":
            buf.append(val)

    if buf:
        tail_joined = join_inline_fragments(buf)
        if not tail_joined.startswith("共消耗"):
            turns.append({"role": cur_hint or "tail", "meta": metas[:], "text": tail_joined})

    recent = turns[-max(1, tail * 2):]
    any_truncated = False
    for turn in recent:
        turn["text"], was_trunc = truncate_text(turn["text"], max_chars)
        any_truncated = any_truncated or was_trunc

    composer_val = (composer["value"] if composer else "").lstrip("\ufeff").strip()
    if composer_val.startswith("今天帮你做些什么"):
        composer_val = ""

    return {
        "app": "WorkBuddy",
        "window_title": window_title,
        "active_thread": active_thread or window_title,
        "status": status,
        "pending_actions": detect_pending_actions(buttons, min_x=left_x, max_x=chat_max_x),
        "input": {
            "found": composer is not None,
            "value": composer_val,
            "rect": composer["rect"] if composer else None,
        },
        "threads": threads[:15],
        "recent_turns": recent,
        "truncated": any_truncated,
    }


def parse_opencode(win: Any, tail: int = 2, max_chars: int = 8000) -> Dict[str, Any]:
    nodes: List[Dict[str, Any]] = []
    walk_elements(win, nodes)

    window_title = ax_attr(win, "AXTitle") or ""
    inputs = [n for n in nodes if n["role"] in ("AXTextArea", "AXTextField")]
    composer = next((n for n in inputs if any(k in (n["desc"] + n["title"]).lower() for k in ("提示词", "prompt"))), None)
    if composer is None and inputs:
        composer = inputs[-1]

    buttons = [n for n in nodes if n["role"] == "AXButton"]
    stop_btns = [
        b for b in buttons
        if b["enabled"] and (b["title"] or b["desc"]).strip().lower() in ("停止", "stop", "abort", "cancel")
    ]
    status = "running" if stop_btns else "idle"

    active_thread = ""
    for n in nodes:
        if n["role"] == "AXHeading" and n["title"].strip():
            active_thread = n["title"].strip()
            break

    composer_y = composer["rect"][1] if (composer and composer["rect"]) else 99999.0
    frags: List[str] = []
    i = 0
    while i < len(nodes):
        n = nodes[i]
        r = n["role"]
        rect = n["rect"]
        if r == "AXTable":
            md_table, next_i = format_table_from_nodes(nodes, i)
            if md_table:
                frags.append(md_table)
            i = next_i
            continue
        if r == "AXStaticText":
            v = n["value"].strip().strip("\u200b")
            if v and (not rect or rect[1] < composer_y - 5):
                frags.append(v)
        i += 1

    joined = join_inline_fragments(frags)
    joined, was_trunc = truncate_text(joined, max_chars)
    composer_val = (composer["value"] if composer else "").strip().strip("\u200b")

    return {
        "app": "OpenCode",
        "window_title": window_title,
        "active_thread": active_thread or window_title,
        "status": status,
        "pending_actions": detect_pending_actions(buttons),
        "input": {
            "found": composer is not None,
            "desc": composer["desc"] if composer else "",
            "value": composer_val,
            "rect": composer["rect"] if composer else None,
        },
        "tail_text": joined,
        "truncated": was_trunc,
    }


def parse_generic(win: Any, app_name: str, tail: int = 30, max_chars: int = 8000) -> Dict[str, Any]:
    nodes: List[Dict[str, Any]] = []
    walk_elements(win, nodes)
    window_title = ax_attr(win, "AXTitle") or ""
    inputs = [
        {
            "role": n["role"],
            "title": n["title"],
            "desc": n["desc"],
            "value": n["value"][:200],
            "rect": n["rect"],
        }
        for n in nodes
        if n["role"] in ("AXTextArea", "AXTextField", "AXComboBox")
    ]
    buttons = [
        {
            "label": n["title"] or n["desc"],
            "rect": n["rect"],
            "enabled": n["enabled"],
        }
        for n in nodes
        if n["role"] == "AXButton" and (n["title"] or n["desc"])
    ]
    texts: List[str] = []
    i = 0
    while i < len(nodes):
        n = nodes[i]
        if n["role"] == "AXTable":
            md_table, next_i = format_table_from_nodes(nodes, i)
            if md_table:
                texts.append(md_table.strip())
            i = next_i
            continue
        if n["role"] == "AXStaticText":
            v = n["value"].strip()
            if v:
                texts.append(v)
        i += 1

    tail_joined = "\n".join(texts[-tail:])
    tail_joined, was_trunc = truncate_text(tail_joined, max_chars)

    return {
        "app": app_name,
        "window_title": window_title,
        "inputs": inputs[:10],
        "buttons": buttons[:40],
        "tail_texts": texts[-tail:],
        "tail_text": tail_joined,
        "truncated": was_trunc,
    }


def read_app_state(
    app_query: str,
    tail: int = 2,
    auto_activate: bool = True,
    window_id: Optional[int] = None,
    max_chars: int = 8000,
) -> Dict[str, Any]:
    if is_screen_locked():
        return {"error": "macOS screen is locked; unlock the Mac before inspecting or controlling GUI apps.", "screen_locked": True}
    ax_err = ax_permission_error()
    if ax_err is not None:
        return ax_err

    app, kind, launch_name = resolve_app(app_query)
    if app is None:
        return {"error": f"App {app_query!r} is not running. Pass --launch or open {launch_name} first."}

    app_ax = get_app_ax(app)
    win = pick_main_window(app_ax, window_id=window_id)
    if win is None and auto_activate:
        app = activate_app(app, launch_name, window_id=window_id)
        if app is not None:
            app_ax = get_app_ax(app)
            win = pick_main_window(app_ax, window_id=window_id)

    if win is None:
        return {
            "app": app.localizedName(),
            "pid": app.processIdentifier(),
            "error": "No accessible AXWindow found (app may be minimized, menu-bar only, or on another Space).",
            "cg_windows": cg_windows_for_pid(app.processIdentifier()),
        }

    if kind == "grok_build":
        res = parse_grok_build(win, tail=tail, max_chars=max_chars)
    elif kind == "chatgpt":
        res = parse_chatgpt(win, tail=tail, max_chars=max_chars)
    elif kind == "workbuddy":
        res = parse_workbuddy(win, tail=tail, max_chars=max_chars)
    elif kind == "opencode":
        res = parse_opencode(win, tail=tail, max_chars=max_chars)
    else:
        res = parse_generic(win, app.localizedName() or app_query, tail=max(20, tail * 15), max_chars=max_chars)

    res["pid"] = app.processIdentifier()
    res["bundle_id"] = app.bundleIdentifier()
    res["sampled_at"] = now_str()
    return res


def state_output_fingerprint(state: Dict[str, Any]) -> str:
    payload: Any
    if "recent_turns" in state:
        payload = state["recent_turns"]
    elif "tail_text" in state:
        payload = state["tail_text"]
    else:
        payload = state.get("tail_texts", [])
    raw = json.dumps(payload, ensure_ascii=False, sort_keys=True)
    return hashlib.sha1(raw.encode("utf-8", errors="ignore")).hexdigest()[:16]


def find_target_input(win: Any, kind: str) -> Optional[Dict[str, Any]]:
    nodes: List[Dict[str, Any]] = []
    walk_elements(win, nodes)
    inputs = [n for n in nodes if n["role"] in ("AXTextArea", "AXTextField", "AXComboBox") and n["rect"] and n["rect"][2] > 20 and n["rect"][3] > 8]
    if not inputs:
        return None
    if kind == "grok_build":
        for n in inputs:
            if n["desc"] == "Prompt":
                return n
    elif kind == "chatgpt":
        for n in inputs:
            if any(k in (n["title"] + " " + n["desc"]) for k in ("Codex", "ChatGPT", "发送", "Ask", "Message")):
                return n
    elif kind == "workbuddy":
        left_x, right_x = detect_pane_splitters(win, nodes)
        win_rect = ax_rect(win)
        chat_max_x = right_x if right_x is not None else ((win_rect[0] + win_rect[2]) if win_rect else 2000.0)
        mid_inputs = [n for n in inputs if left_x - 20 <= n["rect"][0] < chat_max_x - 20]
        if mid_inputs:
            mid_inputs.sort(key=lambda n: (n["rect"][1] + n["rect"][3], n["rect"][2]), reverse=True)
            return mid_inputs[0]
    elif kind == "opencode":
        for n in inputs:
            if any(k in (n["desc"] + " " + n["title"]).lower() for k in ("提示词", "prompt")):
                return n

    text_areas = [n for n in inputs if n["role"] == "AXTextArea"]
    pool = text_areas if text_areas else inputs
    pool.sort(key=lambda n: (n["rect"][1] + n["rect"][3], n["rect"][2]), reverse=True)
    return pool[0]


def find_send_button(win: Any) -> Optional[Dict[str, Any]]:
    nodes: List[Dict[str, Any]] = []
    walk_elements(win, nodes)
    for n in nodes:
        if n["role"] == "AXButton" and n["enabled"] and n["rect"]:
            lbl = (n["title"] or n["desc"]).strip().lower()
            if lbl in ("send", "submit", "发送", "提交", "send message", "发送消息"):
                return n
    return None


# ---------------- Vision OCR & Screenshot ----------------

def cleanup_old_files(directory: str, prefix: str = "screen_", max_age_sec: int = 86400) -> None:
    if not os.path.isdir(directory):
        return
    cutoff = time.time() - max_age_sec
    try:
        for name in os.listdir(directory):
            if name.startswith(prefix) and name.endswith(".png"):
                full = os.path.join(directory, name)
                try:
                    if os.path.getmtime(full) < cutoff:
                        os.unlink(full)
                except OSError:
                    pass
    except OSError:
        pass


def run_vision_ocr(
    image_path: str,
    offset_x: float = 0.0,
    offset_y: float = 0.0,
    logical_size: Optional[Tuple[float, float]] = None,
) -> List[Dict[str, Any]]:
    import Vision

    url = NSURL.fileURLWithPath_(os.path.abspath(image_path))
    req = Vision.VNRecognizeTextRequest.alloc().init()
    req.setRecognitionLanguages_(["zh-Hans", "en-US"])
    req.setRecognitionLevel_(Vision.VNRequestTextRecognitionLevelAccurate)
    req.setUsesLanguageCorrection_(True)
    handler = Vision.VNImageRequestHandler.alloc().initWithURL_options_(url, None)
    ok, err = handler.performRequests_error_([req], None)
    if not ok:
        raise RuntimeError(f"Vision OCR failed: {err}")

    if logical_size is not None:
        w_pt, h_pt = logical_size
    else:
        img = AppKit.NSImage.alloc().initWithContentsOfFile_(image_path)
        w_pt = float(img.size().width) if img else 1.0
        h_pt = float(img.size().height) if img else 1.0

    lines: List[Dict[str, Any]] = []
    for obs in (req.results() or []):
        cand = obs.topCandidates_(1)
        if not cand:
            continue
        text = str(cand[0].string())
        bb = obs.boundingBox()
        local_cx = (bb.origin.x + bb.size.width / 2.0) * w_pt
        local_cy = (1.0 - (bb.origin.y + bb.size.height / 2.0)) * h_pt
        lines.append({
            "text": text,
            "cx": round(offset_x + local_cx, 1),
            "cy": round(offset_y + local_cy, 1),
            "conf": round(float(cand[0].confidence()), 3),
        })
    lines.sort(key=lambda r: (round(r["cy"] / 14.0), r["cx"]))
    return lines


# ---------------- Subcommands ----------------

def cmd_doctor(args: argparse.Namespace) -> int:
    sess = Quartz.CGSessionCopyCurrentDictionary() or {}
    bounds = Quartz.CGDisplayBounds(Quartz.CGMainDisplayID())
    ws = AppKit.NSWorkspace.sharedWorkspace()
    front = ws.frontmostApplication()

    ax_ok = bool(AS.AXIsProcessTrusted())
    sr_ok = bool(Quartz.CGPreflightScreenCaptureAccess())
    locked = bool(sess.get("CGSSessionScreenIsLocked", False))

    targets = []
    seen_pids = set()
    for key in (
        "Grok Build", "ChatGPT", "Grok Bot", "WorkBuddy", "OpenCode",
        "DeepSeek Harness", "Claude", "Google Chrome", "WeChat", "WeCom", "Feishu", "Doubao",
    ):
        app, kind, _ = resolve_app(key)
        if app and app.processIdentifier() not in seen_pids:
            seen_pids.add(app.processIdentifier())
            targets.append({
                "query": key,
                "name": app.localizedName(),
                "kind": kind,
                "pid": app.processIdentifier(),
                "bundle_id": app.bundleIdentifier(),
                "active": bool(app.isActive()),
                "windows": cg_windows_for_pid(app.processIdentifier()),
            })

    recommendations: List[str] = []
    if locked:
        recommendations.append("macOS screen is locked; ask the user to unlock this Mac before GUI control.")
    if not ax_ok:
        recommendations.append(
            "Enable Accessibility for OpenCode/Terminal in System Settings -> Privacy & Security -> Accessibility "
            "(if OpenCode just updated/restarted, toggle it OFF then ON to refresh macOS TCC trust)."
        )
    if not sr_ok:
        recommendations.append(
            "Screen Recording is disabled; AX commands (read-app, send, ax-tree, ax-press) still work once Accessibility is granted. "
            "Enable Screen Recording (or toggle OFF/ON after an update) only if screenshot/OCR is needed."
        )

    info = {
        "sampled_at": now_str(),
        "ax_trusted": ax_ok,
        "screen_recording_granted": sr_ok,
        "screen_locked": locked,
        "on_console": bool(sess.get("kCGSSessionOnConsoleKey", True)),
        "frontmost_app": {
            "name": front.localizedName() if front else None,
            "bundle_id": front.bundleIdentifier() if front else None,
            "pid": front.processIdentifier() if front else None,
        },
        "display": {"w": float(bounds.size.width), "h": float(bounds.size.height)},
        "running_targets": targets,
        "recommendations": recommendations,
    }
    print(json.dumps(info, ensure_ascii=False, indent=2))
    return 0


def cmd_apps(args: argparse.Namespace) -> int:
    ws = AppKit.NSWorkspace.sharedWorkspace()
    items = []
    for app in ws.runningApplications():
        if not args.all and app.activationPolicy() != AppKit.NSApplicationActivationPolicyRegular:
            continue
        pid = app.processIdentifier()
        items.append({
            "name": app.localizedName(),
            "kind": infer_kind(app),
            "pid": pid,
            "bundle_id": app.bundleIdentifier(),
            "active": bool(app.isActive()),
            "hidden": bool(app.isHidden()),
            "windows": cg_windows_for_pid(pid),
        })
    print(json.dumps(items, ensure_ascii=False, indent=2))
    return 0


def cmd_read_app(args: argparse.Namespace) -> int:
    res = read_app_state(
        args.app,
        tail=args.tail,
        auto_activate=not args.no_activate,
        window_id=args.window_id,
        max_chars=args.max_chars,
    )
    print(json.dumps(res, ensure_ascii=False, indent=2))
    return 0 if "error" not in res else 1


def poll_until_stable(
    app_query: str,
    interval: float,
    stable_rounds: int,
    max_wait: float,
    tail: int = 2,
    window_id: Optional[int] = None,
    max_chars: int = 8000,
    prev_fp: Optional[str] = None,
) -> Dict[str, Any]:
    started = time.time()
    deadline = started + max(0.0, max_wait)
    last_fp = prev_fp
    quiet = 0
    rounds = 0
    state: Dict[str, Any] = {}
    wait_status = "timeout"

    while True:
        if is_screen_locked():
            return {
                "wait_status": "screen_locked",
                "rounds": rounds,
                "elapsed_sec": round(time.time() - started, 1),
                "error": "macOS screen is locked.",
            }
        rounds += 1
        state = read_app_state(
            app_query,
            tail=tail,
            auto_activate=False,
            window_id=window_id,
            max_chars=max_chars,
        )
        if "error" in state:
            return {
                "wait_status": "error",
                "rounds": rounds,
                "elapsed_sec": round(time.time() - started, 1),
                "state": state,
            }

        fp = state_output_fingerprint(state)
        status = state.get("status", "idle")
        if status == "idle":
            if last_fp is not None and fp == last_fp:
                quiet += 1
            else:
                quiet = 1 if prev_fp is not None and fp != prev_fp and stable_rounds <= 1 else 0
            if quiet >= stable_rounds:
                wait_status = "stable"
                break
        else:
            quiet = 0

        last_fp = fp
        remaining = deadline - time.time()
        if remaining <= 0:
            wait_status = "running" if status == "running" else "timeout"
            break
        time.sleep(min(max(interval, 0.5), remaining))

    return {
        "wait_status": wait_status,
        "rounds": rounds,
        "elapsed_sec": round(time.time() - started, 1),
        "state": state,
    }


def cmd_wait(args: argparse.Namespace) -> int:
    res = poll_until_stable(
        args.app,
        interval=args.interval,
        stable_rounds=args.stable,
        max_wait=args.max_wait,
        tail=args.tail,
        window_id=args.window_id,
        max_chars=args.max_chars,
    )
    print(json.dumps(res, ensure_ascii=False, indent=2))
    return 0 if res.get("wait_status") in ("stable", "timeout", "running") else 1


def cmd_send(args: argparse.Namespace) -> int:
    if is_screen_locked():
        print(json.dumps({"error": "macOS screen is locked; cannot focus or send text.", "screen_locked": True}, ensure_ascii=False))
        return 1
    ax_err = ax_permission_error()
    if ax_err is not None:
        print(json.dumps(ax_err, ensure_ascii=False, indent=2))
        return 1

    text = args.text
    if args.file:
        if args.file == "-":
            text = sys.stdin.read()
        else:
            with open(args.file, "r", encoding="utf-8") as f:
                text = f.read()
    if text is None or text == "":
        print(json.dumps({"error": "Provide non-empty --text or --file"}, ensure_ascii=False))
        return 2

    app, kind, launch_name = resolve_app(args.app)
    if app is None and not args.launch:
        print(json.dumps({"error": f"App {args.app!r} not running. Re-run with --launch to open it."}, ensure_ascii=False))
        return 1

    app = activate_app(app, launch_name, wait_sec=args.activate_wait, window_id=args.window_id)
    if app is None:
        print(json.dumps({"error": f"Failed to launch/activate {launch_name}"}, ensure_ascii=False))
        return 1

    app_ax = get_app_ax(app)
    win = pick_main_window(app_ax, window_id=args.window_id)
    if win is None:
        print(json.dumps({"error": "No accessible window after activation"}, ensure_ascii=False))
        return 1

    before_state = read_app_state(args.app, tail=2, auto_activate=False, window_id=args.window_id, max_chars=2000)
    before_fp = state_output_fingerprint(before_state) if "error" not in before_state else None

    if args.x is not None and args.y is not None:
        cx, cy = float(args.x), float(args.y)
    else:
        target = find_target_input(win, kind)
        if target is None or not target["rect"]:
            print(json.dumps({"error": "Could not locate input box via AX; pass --x and --y manually"}, ensure_ascii=False))
            return 1
        r = target["rect"]
        cx, cy = r[0] + r[2] / 2.0, r[1] + r[3] / 2.0
        AS.AXUIElementSetAttributeValue(target["el"], "AXFocused", True)

    cg_click(cx, cy)
    time.sleep(0.12)
    if args.clear:
        cg_key("cmd+a")
        time.sleep(0.05)
        cg_key("delete")
        time.sleep(0.05)

    paste_text(text, preserve_clipboard=not args.no_preserve_clipboard)

    submitted = False
    if not args.no_submit:
        if args.submit_key == "button":
            btn = find_send_button(win)
            if btn and btn["rect"]:
                br = btn["rect"]
                cg_click(br[0] + br[2] / 2.0, br[1] + br[3] / 2.0)
                submitted = True
        else:
            cg_key(args.submit_key)
            submitted = True
            time.sleep(0.35)
            target_after = find_target_input(win, kind)
            if target_after and target_after["value"].strip():
                btn = find_send_button(win)
                if btn and btn["rect"]:
                    br = btn["rect"]
                    cg_click(br[0] + br[2] / 2.0, br[1] + br[3] / 2.0)

    wait_info: Optional[Dict[str, Any]] = None
    if args.wait > 0:
        time.sleep(min(1.5, args.wait))
        remaining = max(0.0, args.wait - 1.5)
        if remaining > 0:
            wait_info = poll_until_stable(
                args.app,
                interval=2.0,
                stable_rounds=2,
                max_wait=remaining,
                tail=2,
                window_id=args.window_id,
                max_chars=args.max_chars,
                prev_fp=before_fp,
            )
            final_state = wait_info.get("state", {})
        else:
            final_state = read_app_state(args.app, tail=2, auto_activate=False, window_id=args.window_id, max_chars=args.max_chars)
    else:
        time.sleep(0.3)
        final_state = read_app_state(args.app, tail=2, auto_activate=False, window_id=args.window_id, max_chars=args.max_chars)

    # Verify delivery
    verified = False
    verify_reason = "unverified"
    after_fp = state_output_fingerprint(final_state) if "error" not in final_state else None
    input_val = (final_state.get("input") or {}).get("value", "").strip()
    snippet = text.strip().splitlines()[0][:24] if text.strip() else ""

    if args.no_submit:
        if snippet and snippet in input_val:
            verified = True
            verify_reason = "draft_present_in_input"
    else:
        if final_state.get("status") == "running":
            verified = True
            verify_reason = "app_entered_running_state"
        elif before_fp is not None and after_fp is not None and after_fp != before_fp:
            verified = True
            verify_reason = "conversation_output_changed"
        elif not input_val and submitted:
            verified = True
            verify_reason = "input_cleared_after_submit"
        else:
            verify_reason = "input_still_nonempty_or_no_state_change"

    out: Dict[str, Any] = {
        "ok": True,
        "clicked": [round(cx, 1), round(cy, 1)],
        "submitted": submitted,
        "verified": verified,
        "verify_reason": verify_reason,
        "state": final_state,
    }
    if wait_info is not None:
        out["wait"] = {
            "wait_status": wait_info.get("wait_status"),
            "rounds": wait_info.get("rounds"),
            "elapsed_sec": wait_info.get("elapsed_sec"),
        }
    print(json.dumps(out, ensure_ascii=False, indent=2))
    return 0


def cmd_screenshot(args: argparse.Namespace) -> int:
    if is_screen_locked():
        print(json.dumps({"error": "macOS screen is locked; cannot capture unlocked desktop.", "screen_locked": True}, ensure_ascii=False))
        return 1

    if not Quartz.CGPreflightScreenCaptureAccess():
        print(json.dumps({
            "error": "Screen Recording permission is not granted (CGPreflightScreenCaptureAccess=False).",
            "how_to_fix": (
                "Open System Settings -> Privacy & Security -> Screen Recording and enable OpenCode (or Terminal). "
                "If OpenCode just updated/restarted, toggle it OFF and back ON to refresh macOS TCC trust."
            ),
            "fallback": "Use `read-app --app <name>` which works via Accessibility without Screen Recording.",
        }, ensure_ascii=False, indent=2))
        return 1

    os.makedirs(DEFAULT_TMP_DIR, exist_ok=True)
    cleanup_old_files(DEFAULT_TMP_DIR, prefix="screen_", max_age_sec=86400)
    out_path = args.out or os.path.join(DEFAULT_TMP_DIR, f"screen_{os.getpid()}_{int(time.time())}.png")

    cmd = ["screencapture", "-x"]
    window_bounds: Optional[Dict[str, float]] = None
    captured_wid: Optional[int] = None

    if args.window_id is not None:
        cmd.extend(["-o", "-l", str(args.window_id)])
        captured_wid = args.window_id
        cg_wins = Quartz.CGWindowListCopyWindowInfo(Quartz.kCGWindowListOptionIncludingWindow, args.window_id) or []
        if cg_wins:
            b = cg_wins[0].get("kCGWindowBounds") or {}
            window_bounds = {
                "x": float(b.get("X", 0)),
                "y": float(b.get("Y", 0)),
                "w": float(b.get("Width", 0)),
                "h": float(b.get("Height", 0)),
            }
    elif args.app:
        app, _, launch_name = resolve_app(args.app)
        if app is None:
            print(json.dumps({"error": f"App {args.app!r} is not running."}, ensure_ascii=False))
            return 1
        if args.activate:
            activate_app(app, launch_name, wait_sec=0.25)
        wins = cg_windows_for_pid(app.processIdentifier())
        main_w = pick_best_cg_window(wins)
        if main_w is None:
            print(json.dumps({"error": f"No capturable window found for {args.app!r}."}, ensure_ascii=False))
            return 1
        captured_wid = main_w["id"]
        window_bounds = main_w["bounds"]
        cmd.extend(["-o", "-l", str(captured_wid)])

    cmd.append(out_path)
    proc = subprocess.run(cmd, capture_output=True, text=True)
    if proc.returncode != 0 or not os.path.exists(out_path) or os.path.getsize(out_path) == 0:
        print(json.dumps({"error": "screencapture failed", "stderr": proc.stderr.strip()}, ensure_ascii=False))
        return 1

    res: Dict[str, Any] = {
        "ok": True,
        "path": out_path,
        "bytes": os.path.getsize(out_path),
        "window_id": captured_wid,
        "window_bounds": window_bounds,
        "sampled_at": now_str(),
    }
    if args.ocr:
        ox = window_bounds["x"] if window_bounds else 0.0
        oy = window_bounds["y"] if window_bounds else 0.0
        lsize = (window_bounds["w"], window_bounds["h"]) if window_bounds else None
        res["ocr_lines"] = run_vision_ocr(out_path, offset_x=ox, offset_y=oy, logical_size=lsize)
    print(json.dumps(res, ensure_ascii=False, indent=2))
    return 0


def cmd_click(args: argparse.Namespace) -> int:
    if is_screen_locked():
        print(json.dumps({"error": "macOS screen is locked.", "screen_locked": True}))
        return 1
    ax_err = ax_permission_error()
    if ax_err is not None:
        print(json.dumps(ax_err, ensure_ascii=False, indent=2))
        return 1
    if args.app:
        app, _, launch_name = resolve_app(args.app)
        if app:
            activate_app(app, launch_name, wait_sec=0.25)
    cg_click(args.x, args.y, button=args.button, double=args.double)
    print(json.dumps({"ok": True, "x": args.x, "y": args.y, "button": args.button, "double": args.double}))
    return 0


def cmd_key(args: argparse.Namespace) -> int:
    if is_screen_locked():
        print(json.dumps({"error": "macOS screen is locked.", "screen_locked": True}))
        return 1
    ax_err = ax_permission_error()
    if ax_err is not None:
        print(json.dumps(ax_err, ensure_ascii=False, indent=2))
        return 1
    if args.app:
        app, _, launch_name = resolve_app(args.app)
        if app:
            activate_app(app, launch_name, wait_sec=0.2)
    cg_key(args.combo)
    print(json.dumps({"ok": True, "combo": args.combo}))
    return 0


def cmd_type(args: argparse.Namespace) -> int:
    if is_screen_locked():
        print(json.dumps({"error": "macOS screen is locked.", "screen_locked": True}))
        return 1
    ax_err = ax_permission_error()
    if ax_err is not None:
        print(json.dumps(ax_err, ensure_ascii=False, indent=2))
        return 1
    if args.app:
        app, _, launch_name = resolve_app(args.app)
        if app:
            activate_app(app, launch_name, wait_sec=0.2)
    paste_text(args.text, preserve_clipboard=not args.no_preserve_clipboard)
    print(json.dumps({"ok": True, "chars": len(args.text)}))
    return 0


def cmd_scroll(args: argparse.Namespace) -> int:
    if is_screen_locked():
        print(json.dumps({"error": "macOS screen is locked.", "screen_locked": True}))
        return 1
    ax_err = ax_permission_error()
    if ax_err is not None:
        print(json.dumps(ax_err, ensure_ascii=False, indent=2))
        return 1
    if args.app:
        app, _, launch_name = resolve_app(args.app)
        if app:
            activate_app(app, launch_name, wait_sec=0.2)
    cg_scroll(args.x, args.y, dy=args.dy, dx=args.dx)
    print(json.dumps({"ok": True, "x": args.x, "y": args.y, "dy": args.dy, "dx": args.dx}))
    return 0


def cmd_ax_tree(args: argparse.Namespace) -> int:
    ax_err = ax_permission_error()
    if ax_err is not None:
        print(json.dumps(ax_err, ensure_ascii=False, indent=2))
        return 1
    app, _, launch_name = resolve_app(args.app)
    if app is None:
        print(json.dumps({"error": f"App {args.app!r} not running"}))
        return 1
    app_ax = get_app_ax(app)
    win = pick_main_window(app_ax, window_id=args.window_id)
    if win is None and not args.no_activate:
        app = activate_app(app, launch_name, window_id=args.window_id)
        if app:
            app_ax = get_app_ax(app)
            win = pick_main_window(app_ax, window_id=args.window_id)
    if win is None:
        print(json.dumps({"error": "No accessible window"}))
        return 1

    nodes: List[Dict[str, Any]] = []
    walk_elements(win, nodes)
    roles_filter = set(r.strip() for r in args.roles.split(",") if r.strip()) if args.roles else None
    flt = args.filter.lower() if args.filter else None

    items = []
    for n in nodes:
        if roles_filter and n["role"] not in roles_filter:
            continue
        label = n["title"] or n["desc"] or n["value"][:80]
        if not label and n["role"] not in ("AXTextArea", "AXTextField", "AXComboBox"):
            continue
        if flt and flt not in (label + " " + n["role"] + " " + n["desc"]).lower():
            continue
        r = n["rect"]
        cx = round(r[0] + r[2] / 2.0, 1) if r else None
        cy = round(r[1] + r[3] / 2.0, 1) if r else None
        items.append({
            "role": n["role"],
            "title": n["title"],
            "desc": n["desc"],
            "value": n["value"][:120],
            "center": [cx, cy] if cx is not None else None,
            "rect": [round(v, 1) for v in r] if r else None,
            "enabled": n["enabled"],
        })
        if len(items) >= args.limit:
            break
    print(json.dumps(items, ensure_ascii=False, indent=2))
    return 0


def cmd_ax_press(args: argparse.Namespace) -> int:
    if is_screen_locked():
        print(json.dumps({"error": "macOS screen is locked.", "screen_locked": True}))
        return 1
    ax_err = ax_permission_error()
    if ax_err is not None:
        print(json.dumps(ax_err, ensure_ascii=False, indent=2))
        return 1
    app, _, launch_name = resolve_app(args.app)
    if app is None:
        print(json.dumps({"error": f"App {args.app!r} not running"}))
        return 1

    if not args.no_activate:
        app = activate_app(app, launch_name, wait_sec=0.3, window_id=args.window_id)
        if app is None:
            print(json.dumps({"error": "Failed to activate app"}))
            return 1

    app_ax = get_app_ax(app)
    win = pick_main_window(app_ax, window_id=args.window_id)
    if win is None:
        print(json.dumps({"error": "No accessible window"}))
        return 1

    nodes: List[Dict[str, Any]] = []
    walk_elements(win, nodes)
    q = args.match.lower()
    candidates = []
    for n in nodes:
        if n["role"] in ("AXButton", "AXMenuItem", "AXLink", "AXRadioButton", "AXCheckBox", "AXTabButton"):
            lbl = (n["title"] or n["desc"] or "").strip()
            if not lbl:
                continue
            ok = (lbl.lower() == q) if args.exact else (q in lbl.lower())
            if ok:
                candidates.append((lbl, n))

    if not candidates:
        print(json.dumps({"error": f"No clickable AX element matching {args.match!r}"}, ensure_ascii=False))
        return 1

    idx = args.index
    if idx < -len(candidates) or idx >= len(candidates):
        print(json.dumps({"error": f"Index {idx} out of range for {len(candidates)} matched elements"}, ensure_ascii=False))
        return 1

    lbl, target = candidates[idx]
    err = AS.AXUIElementPerformAction(target["el"], "AXPress")
    method = "AXPress"
    if err != 0 and target["rect"]:
        if args.no_activate:
            activate_app(app, launch_name, wait_sec=0.25, window_id=args.window_id)
        r = target["rect"]
        cg_click(r[0] + r[2] / 2.0, r[1] + r[3] / 2.0)
        method = "cg_click"
    print(json.dumps({
        "ok": True,
        "matched": lbl,
        "index": idx,
        "method": method,
        "candidates_count": len(candidates),
    }, ensure_ascii=False))
    return 0


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(description="macOS Accessibility + Computer Use helper")
    sub = p.add_subparsers(dest="cmd", required=True)

    sub.add_parser("doctor", help="Check permissions, lock status, and running target apps")

    p_apps = sub.add_parser("apps", help="List running apps and windows")
    p_apps.add_argument("--all", action="store_true", help="Include background/helper apps")

    p_read = sub.add_parser("read-app", help="Read live state & latest conversation from an app")
    p_read.add_argument("--app", required=True)
    p_read.add_argument("--tail", type=int, default=2, help="Number of recent conversation pairs")
    p_read.add_argument("--window-id", type=int, default=None, help="Optional CGWindowNumber for multi-window apps")
    p_read.add_argument("--max-chars", type=int, default=8000, help="Max chars per turn/output (0 = unlimited)")
    p_read.add_argument("--no-activate", action="store_true", help="Do not bring app to foreground if window is hidden")

    p_wait = sub.add_parser("wait", help="Poll an app until idle and output stabilizes")
    p_wait.add_argument("--app", required=True)
    p_wait.add_argument("--interval", type=float, default=3.0, help="Seconds between polls")
    p_wait.add_argument("--stable", type=int, default=2, help="Consecutive unchanged idle polls required")
    p_wait.add_argument("--max-wait", type=float, default=20.0, help="Max total wait seconds")
    p_wait.add_argument("--tail", type=int, default=2)
    p_wait.add_argument("--window-id", type=int, default=None)
    p_wait.add_argument("--max-chars", type=int, default=8000)

    p_send = sub.add_parser("send", help="Focus app input box, paste text, submit, and verify")
    p_send.add_argument("--app", required=True)
    p_send.add_argument("--text", default=None)
    p_send.add_argument("--file", default=None, help="Read text from file path or '-' for stdin")
    p_send.add_argument("--window-id", type=int, default=None)
    p_send.add_argument("--clear", action="store_true", help="Clear existing input before pasting")
    p_send.add_argument("--no-submit", action="store_true", help="Paste without pressing Enter/Send")
    p_send.add_argument("--submit-key", default="return", help="return | cmd+return | button")
    p_send.add_argument("--wait", type=float, default=0.0, help="Seconds to poll for initial response (keep <= 15s)")
    p_send.add_argument("--activate-wait", type=float, default=0.35)
    p_send.add_argument("--launch", action="store_true", help="Launch app if not running")
    p_send.add_argument("--no-preserve-clipboard", action="store_true")
    p_send.add_argument("--max-chars", type=int, default=8000)
    p_send.add_argument("--x", type=float, default=None)
    p_send.add_argument("--y", type=float, default=None)

    p_ss = sub.add_parser("screenshot", help="Capture screen or single window (+ optional Vision OCR)")
    p_ss.add_argument("--app", default=None)
    p_ss.add_argument("--window-id", type=int, default=None)
    p_ss.add_argument("--out", default=None)
    p_ss.add_argument("--ocr", action="store_true")
    p_ss.add_argument("--activate", action="store_true", help="Bring app to foreground before capturing")

    p_click = sub.add_parser("click", help="Click screen coordinates")
    p_click.add_argument("--x", type=float, required=True)
    p_click.add_argument("--y", type=float, required=True)
    p_click.add_argument("--button", choices=["left", "right"], default="left")
    p_click.add_argument("--double", action="store_true")
    p_click.add_argument("--app", default=None)

    p_key = sub.add_parser("key", help="Send key or hotkey combo")
    p_key.add_argument("--combo", required=True)
    p_key.add_argument("--app", default=None)

    p_type = sub.add_parser("type", help="Paste UTF-8 text at current focus")
    p_type.add_argument("--text", required=True)
    p_type.add_argument("--app", default=None)
    p_type.add_argument("--no-preserve-clipboard", action="store_true")

    p_scroll = sub.add_parser("scroll", help="Scroll at screen coordinates")
    p_scroll.add_argument("--x", type=float, required=True)
    p_scroll.add_argument("--y", type=float, required=True)
    p_scroll.add_argument("--dy", type=int, default=-5)
    p_scroll.add_argument("--dx", type=int, default=0)
    p_scroll.add_argument("--app", default=None)

    p_ax = sub.add_parser("ax-tree", help="Inspect AX UI elements and coordinates")
    p_ax.add_argument("--app", required=True)
    p_ax.add_argument("--window-id", type=int, default=None)
    p_ax.add_argument("--filter", default=None)
    p_ax.add_argument("--roles", default=None)
    p_ax.add_argument("--limit", type=int, default=80)
    p_ax.add_argument("--no-activate", action="store_true")

    p_press = sub.add_parser("ax-press", help="Press an AX button/item matching label")
    p_press.add_argument("--app", required=True)
    p_press.add_argument("--match", required=True)
    p_press.add_argument("--window-id", type=int, default=None)
    p_press.add_argument("--index", type=int, default=0, help="Candidate index (supports negative index e.g. -1)")
    p_press.add_argument("--exact", action="store_true")
    p_press.add_argument("--no-activate", action="store_true", help="Try background AXPress without stealing focus")

    return p


def main() -> int:
    parser = build_parser()
    args = parser.parse_args()
    dispatch = {
        "doctor": cmd_doctor,
        "apps": cmd_apps,
        "read-app": cmd_read_app,
        "wait": cmd_wait,
        "send": cmd_send,
        "screenshot": cmd_screenshot,
        "click": cmd_click,
        "key": cmd_key,
        "type": cmd_type,
        "scroll": cmd_scroll,
        "ax-tree": cmd_ax_tree,
        "ax-press": cmd_ax_press,
    }
    return dispatch[args.cmd](args)


if __name__ == "__main__":
    sys.exit(main())
