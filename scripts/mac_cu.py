#!/usr/bin/env python3
"""
mac_cu.py - Unified macOS Accessibility + Computer Use CLI for remote control via OpenCode.

Supports:
  - doctor: check Accessibility, Screen Recording, lock status, and running AI/chat apps
  - apps: list running GUI apps and windows
  - read-app: extract live status, conversation turns, and composer state (Grok Build/Cursor, ChatGPT, WorkBuddy, generic)
  - send: focus app/input box, paste UTF-8 text reliably, submit, and verify
  - screenshot: capture full screen or app window + optional Apple Vision OCR
  - click / key / type / scroll / ax-tree / ax-press: low-level Computer Use primitives
"""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import tempfile
import time
from typing import Any, Dict, List, Optional, Tuple

import AppKit
import ApplicationServices as AS
import Quartz
from Foundation import NSURL

# App alias map -> candidate localized names / bundle IDs / launch names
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
        "bundles": ["com.openai.codex"],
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
    "chrome": {
        "names": ["Google Chrome"],
        "bundles": ["com.google.Chrome"],
        "launch": "Google Chrome",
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
    "feishu": {
        "names": ["Feishu", "飞书", "Lark"],
        "bundles": ["com.electron.lark", "com.bytedance.feishu"],
        "launch": "Feishu",
        "kind": "generic",
    },
    "飞书": {
        "names": ["Feishu", "飞书", "Lark"],
        "bundles": ["com.electron.lark", "com.bytedance.feishu"],
        "launch": "Feishu",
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


def ax_center(el: Any) -> Optional[Tuple[float, float]]:
    r = ax_rect(el)
    if not r or r[2] <= 0 or r[3] <= 0:
        return None
    return (r[0] + r[2] / 2.0, r[1] + r[3] / 2.0)


def resolve_app(query: str) -> Tuple[Optional[AppKit.NSRunningApplication], str, str]:
    """Return (NSRunningApplication | None, adapter_kind, launch_name)."""
    q = query.strip().lower()
    alias = APP_ALIASES.get(q)
    ws = AppKit.NSWorkspace.sharedWorkspace()
    running = list(ws.runningApplications())

    if alias:
        for app in running:
            if (app.bundleIdentifier() or "") in alias["bundles"]:
                return app, alias["kind"], alias["launch"]
        for app in running:
            if (app.localizedName() or "") in alias["names"]:
                return app, alias["kind"], alias["launch"]
        return None, alias["kind"], alias["launch"]

    # Direct or partial match
    for app in running:
        name = (app.localizedName() or "").lower()
        bid = (app.bundleIdentifier() or "").lower()
        if q == name or q == bid:
            kind = infer_kind(app)
            return app, kind, app.localizedName() or query

    for app in running:
        name = (app.localizedName() or "").lower()
        bid = (app.bundleIdentifier() or "").lower()
        if q in name or q in bid:
            kind = infer_kind(app)
            return app, kind, app.localizedName() or query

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
    return "generic"


def activate_app(app: Optional[AppKit.NSRunningApplication], launch_name: str, wait_sec: float = 0.4) -> Optional[AppKit.NSRunningApplication]:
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
    el = AS.AXUIElementCreateApplication(app.processIdentifier())
    AS.AXUIElementSetAttributeValue(el, "AXManualAccessibility", True)
    AS.AXUIElementSetAttributeValue(el, "AXEnhancedUserInterface", True)
    win = pick_main_window(el)
    if win is not None:
        AS.AXUIElementPerformAction(win, "AXRaise")
        time.sleep(0.15)
    return app


def get_app_ax(app: AppKit.NSRunningApplication) -> Any:
    el = AS.AXUIElementCreateApplication(app.processIdentifier())
    AS.AXUIElementSetAttributeValue(el, "AXManualAccessibility", True)
    AS.AXUIElementSetAttributeValue(el, "AXEnhancedUserInterface", True)
    return el


def pick_main_window(app_ax: Any) -> Optional[Any]:
    wins = ax_attr(app_ax, "AXWindows") or []
    best = None
    best_score = -1.0
    for w in wins:
        title = ax_attr(w, "AXTitle") or ""
        subrole = ax_attr(w, "AXSubrole") or ""
        r = ax_rect(w)
        area = (r[2] * r[3]) if r else 0.0
        score = area
        if subrole == "AXStandardWindow":
            score += 1e7
        if title and title != "Window":
            score += 1e5
        if score > best_score:
            best_score = score
            best = w
    return best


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
    prev = pb.stringForType_(AppKit.NSPasteboardTypeString) if preserve_clipboard else None
    pb.clearContents()
    pb.setString_forType_(text, AppKit.NSPasteboardTypeString)
    time.sleep(0.05)
    cg_key("cmd+v")
    time.sleep(0.22)
    if preserve_clipboard and prev is not None:
        pb.clearContents()
        pb.setString_forType_(prev, AppKit.NSPasteboardTypeString)


# ---------------- AX traversal & adapters ----------------

def walk_elements(el: Any, out: List[Dict[str, Any]], max_depth: int = 45, depth: int = 0) -> None:
    if depth > max_depth:
        return
    role = ax_attr(el, "AXRole") or ""
    if role == "AXMenuBar":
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
    children = ax_attr(el, "AXChildren") or []
    for c in children:
        walk_elements(c, out, max_depth=max_depth, depth=depth + 1)


def join_inline_fragments(frags: List[str]) -> str:
    """Join inline AXStaticText fragments cleanly while keeping paragraph breaks readable."""
    if not frags:
        return ""
    lines: List[str] = []
    cur = ""
    punct_no_space_before = set("，。、；：！？）】》,.!?;:)]}>")
    punct_no_space_after = set("（【《([<{/“")
    for f in frags:
        s = f.strip()
        if not s:
            continue
        if not cur:
            cur = s
            continue
        # Heuristic: keep short inline tokens (code, numbers, punctuation) inline;
        # start new line if previous ended with sentence punctuation or item looks like a new sentence/paragraph > 35 chars
        if s[0] in punct_no_space_before or cur[-1] in punct_no_space_after:
            cur += s
        elif len(s) <= 28 and not cur.endswith(("。", "！", "？", "：", ".", "!", "?", ":")):
            # inline code/token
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


def parse_grok_build(win: Any, tail: int = 2) -> Dict[str, Any]:
    nodes: List[Dict[str, Any]] = []
    walk_elements(win, nodes)

    window_title = ax_attr(win, "AXTitle") or ""
    inputs = [n for n in nodes if n["role"] in ("AXTextArea", "AXTextField", "AXComboBox")]
    prompt_input = next((n for n in inputs if n["desc"] == "Prompt"), None)
    if prompt_input is None:
        text_areas = [n for n in inputs if n["role"] == "AXTextArea"]
        prompt_input = text_areas[-1] if text_areas else None

    buttons = [n for n in nodes if n["role"] == "AXButton"]
    btn_labels = [n["desc"] or n["title"] for n in buttons if (n["desc"] or n["title"])]

    # Detect status
    stop_btns = [b for b in buttons if any(k in (b["title"] + " " + b["desc"]).lower() for k in ("stop", "cancel", "abort", "停止"))]
    status = "running" if stop_btns else "idle"

    # Extract sidebar thread buttons (left area x < 350, y > 150)
    threads = []
    for n in buttons:
        lbl = n["title"] or n["desc"]
        r = n["rect"]
        if lbl and r and r[0] < 360 and r[1] > 180 and lbl not in ("New Chat", "Automations", "Customize", "Projects", "New Project", "Repositories"):
            if lbl not in threads:
                threads.append(lbl)

    # Extract conversation tokens using markers (exclude left sidebar x < 350)
    tokens: List[Tuple[str, str]] = []
    for n in nodes:
        r = n["role"]
        rect = n["rect"]
        if rect and rect[0] + rect[2] < 365:
            continue
        lbl = n["desc"] or n["title"]
        if r == "AXButton":
            if lbl in ("Copy message", "Fork chat", "Restore Checkpoint", "Review", "Scroll to bottom"):
                tokens.append(("MARK", lbl))
            elif lbl.startswith(("Worked for", "To-do summary")):
                tokens.append(("META", lbl))
        elif r == "AXStaticText":
            v = n["value"].strip()
            if v:
                tokens.append(("TEXT", v))

    # Split into turns around Copy message / Fork chat / Restore Checkpoint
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
            # skip noisy timestamp tokens right after Fork chat like '1h ago', '50m ago'
            if not buf and (val.endswith(" ago") or val in ("Worked", "Finished", "6 background tasks") or val.startswith("for ") and val.endswith("s")):
                if val.endswith(" ago") or val == "7 files changed":
                    continue
            buf.append(val)

    if buf and not seen_scroll_bottom:
        turns.append({"role": "assistant_partial", "meta": metas[:], "text": join_inline_fragments(buf)})
    elif buf:
        # Check if trailing buffer before Scroll to bottom is changed files or active streaming output
        joined = join_inline_fragments(buf)
        if joined and "files changed" not in joined:
            turns.append({"role": "tail_or_streaming", "meta": metas[:], "text": joined})

    return {
        "app": "Grok Build (Cursor)",
        "window_title": window_title,
        "status": status,
        "input": {
            "found": prompt_input is not None,
            "value": prompt_input["value"] if prompt_input else "",
            "rect": prompt_input["rect"] if prompt_input else None,
        },
        "threads": threads[:15],
        "recent_turns": turns[-max(1, tail * 2):],
        "tail_buttons": btn_labels[-15:],
    }


def parse_chatgpt(win: Any, tail: int = 2) -> Dict[str, Any]:
    nodes: List[Dict[str, Any]] = []
    walk_elements(win, nodes)

    window_title = ax_attr(win, "AXTitle") or ""
    inputs = [n for n in nodes if n["role"] in ("AXTextArea", "AXTextField")]
    composer = next((n for n in inputs if any(k in (n["title"] + n["desc"]) for k in ("Codex", "ChatGPT", "发送", "Ask", "Message"))), None)
    if composer is None and inputs:
        composer = inputs[-1]

    buttons = [n for n in nodes if n["role"] == "AXButton"]
    stop_btns = [b for b in buttons if any(k in (b["title"] + " " + b["desc"]).lower() for k in ("停止", "stop", "cancel"))]
    status = "running" if stop_btns else "idle"

    turns: List[Dict[str, Any]] = []
    cur_role: Optional[str] = None
    cur_frags: List[str] = []
    cur_meta: List[str] = []
    pending_meta: List[str] = []

    def flush():
        nonlocal cur_role, cur_frags, cur_meta
        if cur_role and cur_frags:
            turns.append({
                "role": cur_role,
                "meta": cur_meta[:],
                "text": join_inline_fragments(cur_frags),
            })
        cur_frags = []
        cur_meta = []

    for n in nodes:
        r = n["role"]
        t = n["title"]
        if r == "AXHeading":
            if t == "你说：":
                flush()
                cur_role = "user"
                continue
            elif t == "ChatGPT 说：":
                flush()
                cur_role = "assistant"
                cur_meta = pending_meta[:]
                pending_meta = []
                continue
            elif t == "最新一条回复":
                flush()
                cur_role = None
                break
        if cur_role is not None:
            if r == "AXButton":
                if t.startswith("用时 "):
                    pending_meta.append(t)
                continue
            if r == "AXStaticText":
                v = n["value"].strip()
                if v and v not in ("你说：", "ChatGPT 说：", "最新一条回复"):
                    cur_frags.append(v)

    flush()
    # If streaming and no 复制 button on last assistant turn, mark status running
    if turns and turns[-1]["role"] == "assistant":
        # Check if last heading wasn't closed by 最新一条回复
        pass

    return {
        "app": "ChatGPT",
        "window_title": window_title,
        "status": status,
        "input": {
            "found": composer is not None,
            "title": composer["title"] if composer else "",
            "value": composer["value"] if composer else "",
            "rect": composer["rect"] if composer else None,
        },
        "recent_turns": turns[-max(1, tail * 2):],
    }


def parse_generic(win: Any, app_name: str, tail: int = 30) -> Dict[str, Any]:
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
    texts = [n["value"].strip() for n in nodes if n["role"] == "AXStaticText" and n["value"].strip()]
    return {
        "app": app_name,
        "window_title": window_title,
        "inputs": inputs[:10],
        "buttons": buttons[:40],
        "tail_texts": texts[-tail:],
    }


def read_app_state(app_query: str, tail: int = 2, auto_activate: bool = True) -> Dict[str, Any]:
    app, kind, launch_name = resolve_app(app_query)
    if app is None:
        return {"error": f"App {app_query!r} is not running. Pass --launch or open {launch_name} first."}

    app_ax = get_app_ax(app)
    win = pick_main_window(app_ax)
    if win is None and auto_activate:
        app = activate_app(app, launch_name)
        if app is not None:
            app_ax = get_app_ax(app)
            win = pick_main_window(app_ax)

    if win is None:
        return {
            "app": app.localizedName(),
            "pid": app.processIdentifier(),
            "error": "No accessible AXWindow found (app may be minimized, menu-bar only, or on another Space).",
            "cg_windows": cg_windows_for_pid(app.processIdentifier()),
        }

    if kind == "grok_build":
        res = parse_grok_build(win, tail=tail)
    elif kind == "chatgpt":
        res = parse_chatgpt(win, tail=tail)
    else:
        res = parse_generic(win, app.localizedName() or app_query, tail=max(20, tail * 15))
    res["pid"] = app.processIdentifier()
    res["bundle_id"] = app.bundleIdentifier()
    return res


def find_target_input(win: Any, kind: str) -> Optional[Dict[str, Any]]:
    nodes: List[Dict[str, Any]] = []
    walk_elements(win, nodes)
    inputs = [n for n in nodes if n["role"] in ("AXTextArea", "AXTextField", "AXComboBox") and n["rect"]]
    if not inputs:
        return None
    if kind == "grok_build":
        for n in inputs:
            if n["desc"] == "Prompt":
                return n
    elif kind == "chatgpt":
        for n in inputs:
            if any(k in (n["title"] + n["desc"]) for k in ("Codex", "ChatGPT", "发送", "Ask", "Message")):
                return n
    # Prefer AXTextArea with largest width / lowest y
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

def run_vision_ocr(image_path: str) -> List[Dict[str, Any]]:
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

    # Get image dimensions to map normalized bottom-left coords -> top-left image pixels
    img = AppKit.NSImage.alloc().initWithContentsOfFile_(image_path)
    w_px = img.size().width if img else 1.0
    h_px = img.size().height if img else 1.0

    lines: List[Dict[str, Any]] = []
    for obs in (req.results() or []):
        cand = obs.topCandidates_(1)
        if not cand:
            continue
        text = str(cand[0].string())
        bb = obs.boundingBox()
        cx = (bb.origin.x + bb.size.width / 2.0) * w_px
        cy = (1.0 - (bb.origin.y + bb.size.height / 2.0)) * h_px
        lines.append({
            "text": text,
            "cx": round(cx, 1),
            "cy": round(cy, 1),
            "conf": round(float(cand[0].confidence()), 3),
        })
    lines.sort(key=lambda r: (round(r["cy"] / 14.0), r["cx"]))
    return lines


# ---------------- Subcommands ----------------

def cmd_doctor(args: argparse.Namespace) -> int:
    sess = Quartz.CGSessionCopyCurrentDictionary() or {}
    bounds = Quartz.CGDisplayBounds(Quartz.CGMainDisplayID())
    targets = []
    for key in ("Grok Build", "ChatGPT", "Grok Bot", "WorkBuddy", "DeepSeek Harness", "Google Chrome", "WeChat", "Feishu"):
        app, kind, _ = resolve_app(key)
        if app:
            targets.append({
                "query": key,
                "name": app.localizedName(),
                "pid": app.processIdentifier(),
                "bundle_id": app.bundleIdentifier(),
                "active": bool(app.isActive()),
                "windows": cg_windows_for_pid(app.processIdentifier()),
            })
    info = {
        "ax_trusted": bool(AS.AXIsProcessTrusted()),
        "screen_recording_granted": bool(Quartz.CGPreflightScreenCaptureAccess()),
        "screen_locked": bool(sess.get("CGSSessionScreenIsLocked", False)),
        "on_console": bool(sess.get("kCGSSessionOnConsoleKey", True)),
        "display": {"w": float(bounds.size.width), "h": float(bounds.size.height)},
        "running_targets": targets,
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
            "pid": pid,
            "bundle_id": app.bundleIdentifier(),
            "active": bool(app.isActive()),
            "hidden": bool(app.isHidden()),
            "windows": cg_windows_for_pid(pid),
        })
    print(json.dumps(items, ensure_ascii=False, indent=2))
    return 0


def cmd_read_app(args: argparse.Namespace) -> int:
    res = read_app_state(args.app, tail=args.tail, auto_activate=not args.no_activate)
    print(json.dumps(res, ensure_ascii=False, indent=2))
    return 0 if "error" not in res else 1


def cmd_send(args: argparse.Namespace) -> int:
    text = args.text
    if args.file:
        if args.file == "-":
            text = sys.stdin.read()
        else:
            with open(args.file, "r", encoding="utf-8") as f:
                text = f.read()
    if text is None:
        print(json.dumps({"error": "Provide --text or --file"}, ensure_ascii=False))
        return 2

    app, kind, launch_name = resolve_app(args.app)
    if app is None and not args.launch:
        print(json.dumps({"error": f"App {args.app!r} not running. Re-run with --launch to open it."}, ensure_ascii=False))
        return 1

    app = activate_app(app, launch_name, wait_sec=args.activate_wait)
    if app is None:
        print(json.dumps({"error": f"Failed to launch/activate {launch_name}"}, ensure_ascii=False))
        return 1

    app_ax = get_app_ax(app)
    win = pick_main_window(app_ax)
    if win is None:
        print(json.dumps({"error": "No accessible window after activation"}, ensure_ascii=False))
        return 1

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
            # Self-verify: if input box still has text and there is an enabled Send button, click it
            target_after = find_target_input(win, kind)
            if target_after and target_after["value"].strip():
                btn = find_send_button(win)
                if btn and btn["rect"]:
                    br = btn["rect"]
                    cg_click(br[0] + br[2] / 2.0, br[1] + br[3] / 2.0)

    if args.wait > 0:
        deadline = time.time() + args.wait
        time.sleep(min(1.5, args.wait))
        while time.time() < deadline:
            state = read_app_state(args.app, tail=2, auto_activate=False)
            if state.get("status") == "idle":
                break
            time.sleep(1.5)

    final_state = read_app_state(args.app, tail=2, auto_activate=False)
    out = {
        "ok": True,
        "clicked": [round(cx, 1), round(cy, 1)],
        "submitted": submitted,
        "state": final_state,
    }
    print(json.dumps(out, ensure_ascii=False, indent=2))
    return 0


def cmd_screenshot(args: argparse.Namespace) -> int:
    if not Quartz.CGPreflightScreenCaptureAccess():
        print(json.dumps({
            "error": "Screen Recording permission is not granted (CGPreflightScreenCaptureAccess=False).",
            "how_to_fix": "Open System Settings -> Privacy & Security -> Screen Recording and enable OpenCode (or Terminal).",
            "fallback": "Use `read-app --app <name>` which works via Accessibility without Screen Recording.",
        }, ensure_ascii=False, indent=2))
        return 1

    os.makedirs(DEFAULT_TMP_DIR, exist_ok=True)
    out_path = args.out or os.path.join(DEFAULT_TMP_DIR, f"screen_{int(time.time())}.png")
    cmd = ["screencapture", "-x"]
    if args.app:
        app, _, launch_name = resolve_app(args.app)
        if app:
            activate_app(app, launch_name, wait_sec=0.25)
            wins = cg_windows_for_pid(app.processIdentifier())
            if wins:
                main_w = max(wins, key=lambda w: w["bounds"]["w"] * w["bounds"]["h"])
                cmd.extend(["-l", str(main_w["id"])])
    cmd.append(out_path)
    proc = subprocess.run(cmd, capture_output=True, text=True)
    if proc.returncode != 0 or not os.path.exists(out_path) or os.path.getsize(out_path) == 0:
        print(json.dumps({"error": "screencapture failed", "stderr": proc.stderr.strip()}, ensure_ascii=False))
        return 1

    res: Dict[str, Any] = {"ok": True, "path": out_path, "bytes": os.path.getsize(out_path)}
    if args.ocr:
        res["ocr_lines"] = run_vision_ocr(out_path)
    print(json.dumps(res, ensure_ascii=False, indent=2))
    return 0


def cmd_click(args: argparse.Namespace) -> int:
    if args.app:
        app, _, launch_name = resolve_app(args.app)
        if app:
            activate_app(app, launch_name, wait_sec=0.25)
    cg_click(args.x, args.y, button=args.button, double=args.double)
    print(json.dumps({"ok": True, "x": args.x, "y": args.y, "button": args.button, "double": args.double}))
    return 0


def cmd_key(args: argparse.Namespace) -> int:
    if args.app:
        app, _, launch_name = resolve_app(args.app)
        if app:
            activate_app(app, launch_name, wait_sec=0.2)
    cg_key(args.combo)
    print(json.dumps({"ok": True, "combo": args.combo}))
    return 0


def cmd_type(args: argparse.Namespace) -> int:
    if args.app:
        app, _, launch_name = resolve_app(args.app)
        if app:
            activate_app(app, launch_name, wait_sec=0.2)
    paste_text(args.text, preserve_clipboard=not args.no_preserve_clipboard)
    print(json.dumps({"ok": True, "chars": len(args.text)}))
    return 0


def cmd_scroll(args: argparse.Namespace) -> int:
    if args.app:
        app, _, launch_name = resolve_app(args.app)
        if app:
            activate_app(app, launch_name, wait_sec=0.2)
    cg_scroll(args.x, args.y, dy=args.dy, dx=args.dx)
    print(json.dumps({"ok": True, "x": args.x, "y": args.y, "dy": args.dy, "dx": args.dx}))
    return 0


def cmd_ax_tree(args: argparse.Namespace) -> int:
    app, _, launch_name = resolve_app(args.app)
    if app is None:
        print(json.dumps({"error": f"App {args.app!r} not running"}))
        return 1
    app_ax = get_app_ax(app)
    win = pick_main_window(app_ax)
    if win is None:
        app = activate_app(app, launch_name)
        if app:
            app_ax = get_app_ax(app)
            win = pick_main_window(app_ax)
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
    app, _, launch_name = resolve_app(args.app)
    if app is None:
        print(json.dumps({"error": f"App {args.app!r} not running"}))
        return 1
    app = activate_app(app, launch_name, wait_sec=0.3)
    if app is None:
        print(json.dumps({"error": "Failed to activate app"}))
        return 1
    app_ax = get_app_ax(app)
    win = pick_main_window(app_ax)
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

    lbl, target = candidates[0]
    err = AS.AXUIElementPerformAction(target["el"], "AXPress")
    method = "AXPress"
    if err != 0 and target["rect"]:
        r = target["rect"]
        cg_click(r[0] + r[2] / 2.0, r[1] + r[3] / 2.0)
        method = "cg_click"
    print(json.dumps({"ok": True, "matched": lbl, "method": method, "candidates_count": len(candidates)}, ensure_ascii=False))
    return 0


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(description="macOS Accessibility + Computer Use helper")
    sub = p.add_subparsers(dest="cmd", required=True)

    sub.add_parser("doctor", help="Check permissions and running AI apps")

    p_apps = sub.add_parser("apps", help="List running apps and windows")
    p_apps.add_argument("--all", action="store_true", help="Include background/helper apps")

    p_read = sub.add_parser("read-app", help="Read live state & latest conversation from an app")
    p_read.add_argument("--app", required=True)
    p_read.add_argument("--tail", type=int, default=2, help="Number of recent conversation pairs")
    p_read.add_argument("--no-activate", action="store_true")

    p_send = sub.add_parser("send", help="Focus app input box, paste text, and submit")
    p_send.add_argument("--app", required=True)
    p_send.add_argument("--text", default=None)
    p_send.add_argument("--file", default=None, help="Read text from file path or '-' for stdin")
    p_send.add_argument("--clear", action="store_true", help="Clear existing input before pasting")
    p_send.add_argument("--no-submit", action="store_true", help="Paste without pressing Enter/Send")
    p_send.add_argument("--submit-key", default="return", help="return | cmd+return | button")
    p_send.add_argument("--wait", type=float, default=0.0, help="Seconds to wait/poll for response")
    p_send.add_argument("--activate-wait", type=float, default=0.35)
    p_send.add_argument("--launch", action="store_true", help="Launch app if not running")
    p_send.add_argument("--no-preserve-clipboard", action="store_true")
    p_send.add_argument("--x", type=float, default=None)
    p_send.add_argument("--y", type=float, default=None)

    p_ss = sub.add_parser("screenshot", help="Capture screen or app window (+ optional Vision OCR)")
    p_ss.add_argument("--app", default=None)
    p_ss.add_argument("--out", default=None)
    p_ss.add_argument("--ocr", action="store_true")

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
    p_ax.add_argument("--filter", default=None)
    p_ax.add_argument("--roles", default=None)
    p_ax.add_argument("--limit", type=int, default=80)

    p_press = sub.add_parser("ax-press", help="Press an AX button/item matching label")
    p_press.add_argument("--app", required=True)
    p_press.add_argument("--match", required=True)
    p_press.add_argument("--exact", action="store_true")

    return p


def main() -> int:
    parser = build_parser()
    args = parser.parse_args()
    dispatch = {
        "doctor": cmd_doctor,
        "apps": cmd_apps,
        "read-app": cmd_read_app,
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
