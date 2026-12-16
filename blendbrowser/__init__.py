# BlendBrowser: a real web browser inside Blender (Windows).
#
# Pick "Browser" as an area's editor type and a real, ordinary Chrome (or Edge) appears in that
# area, with its normal tabs and address bar. It's the browser itself, not a picture of one: it
# has its own profile (separate from your everyday browser), nothing about it is hidden or renamed,
# and sites such as YouTube work as usual. Its windows belong to Blender's window, so they stay on
# top of it, follow their areas when you resize or switch workspaces, and minimise with Blender.
#
# One browser window per Browser area. Drag a tab out of the browser and it floats; the circle
# button in the area's header (or dropping the window onto the area: the magnet) docks it, and the
# window that was there floats instead. A Hide button; Paste Image as Reference (copy an image in
# the browser, paste it into the 3D Viewport); the browser reopens the last tabs when it starts.
#
# Two ways to run it:
#   * as the BlendBrowser add-on: Blender calls register() / unregister() below;
#   * bundled inside another add-on, which calls start() / stop() itself.
# When several copies are installed only one runs: whichever has the highest BUILD (the runtime
# below is shared between them).
#
# Copyright (C) 2026 monkibizniz
#
# This program is free software: you can redistribute it and/or modify it under the terms of the
# GNU General Public License as published by the Free Software Foundation, either version 3 of the
# License, or (at your option) any later version. It is distributed WITHOUT ANY WARRANTY; see the
# LICENSE file or https://www.gnu.org/licenses/gpl-3.0.html for details.
# SPDX-License-Identifier: GPL-3.0-or-later
import math
import bpy
import os
import sys
import json
import time
import types
import traceback

VERSION = (1, 0, 0)        # the public version (BlendBrowser's first release is 1.0)
BUILD = 8                   # decides which copy runs when several are installed: higher wins.
                            # Bump it with every change. Copies from before BUILD existed rank by version (_rank).


def _rank(build, version):
    if build is not None:
        return build
    return {(1, 0, 0): 1, (1, 1, 0): 2}.get(tuple(version or ()), 0)
TREE = "BlendBrowserTree"
HOME = "https://www.youtube.com"
STORE_SUPERHIVE = "https://superhivemarket.com/creators/monkibizniz"
STORE_GUMROAD = "https://monkibizniz.gumroad.com/"
TICK = 0.05
MAGNET = 0.35          # a floating window docks when this much of it is over a Browser area on release

# Shared between every copy of this module in the Blender session (standalone and bundled), and
# kept across reloads, so the browser process and its windows are never lost or doubled.
R = sys.modules.get("_blendbrowser_runtime")
if R is None:
    R = types.ModuleType("_blendbrowser_runtime")
    sys.modules["_blendbrowser_runtime"] = R
for _k, _v in (("owner", None), ("version", None), ("api", None), ("profile", None), ("home", HOME),
               ("prefer", "AUTO"), ("classes", []), ("draw_h", None), ("tick", None), ("configured", set()),
               ("atexit", False), ("w32", None), ("waiting", {}), ("handoff", 0.0), ("last_launch", 0.0),
               ("proc", None), ("t0", 0.0), ("wins", {}), ("known", set()), ("pending", []), ("last_req", 0.0),
               ("hidden", set()), ("magnet", None), ("last_float", None), ("header_fn", None), ("ever_window", False), ("build", None), ("header_orig", None),
               ("released", set()), ("press", None), ("aside", None), ("aside_wait", None),
               ("btn", False), ("log", []), ("unanswered", 0), ("floats_min", set()), ("idle_close", 0), ("unused_since", None), ("closing", None)):
    if not hasattr(R, _k):
        setattr(R, _k, _v)
if getattr(R, "dock", None):          # 1.0.0 kept one window in R.dock: carry it over
    _d = R.dock
    R.proc = _d.get("proc")
    if _d.get("hwnd"):
        R.wins[_d["hwnd"]] = {"area": None, "state": "spare", "last": None, "shown": False, "orig": None, "parent": None}
        R.known.add(_d["hwnd"])
        R.ever_window = True
    R.dock = None


# ---- finding and starting the browser ------------------------------------------------------------
def find_exe(prefer=None):
    """Chrome or Edge on this computer (Windows), or None."""
    if sys.platform != "win32":
        return None
    prefer = (prefer or R.prefer or "AUTO").upper()
    chrome = (r"Google\Chrome\Application\chrome.exe",)
    edge = (r"Microsoft\Edge\Application\msedge.exe",)
    order = chrome + edge
    if prefer == "CHROME":
        order = chrome
    elif prefer == "EDGE":
        order = edge
    for rel in order:
        for root in (os.environ.get("PROGRAMFILES"), os.environ.get("PROGRAMFILES(X86)"), os.environ.get("LOCALAPPDATA")):
            if root:
                p = os.path.join(root, rel)
                if os.path.isfile(p):
                    return p
    return None


def online_ok():
    """Blender's Preferences > System > Network > Allow Online Access (Blender 4.2+)."""
    return bool(getattr(bpy.app, "online_access", True))


def problem():
    """Why the browser can't show, or None."""
    if sys.platform != "win32":
        return "BlendBrowser is Windows-only for now"
    if not online_ok():
        return "Online access is off: Preferences > System > Network > Allow Online Access"
    if not find_exe():
        return "Chrome or Edge wasn't found on this computer"
    if R.handoff and time.time() - R.handoff < 10:
        return "This browser profile is open in another window: close that window and it will open here"
    return None


def _restore_last_tabs():
    """Chrome's own "Continue where you left off" for the Browser's profile (user: reopen the last
    tabs). Written while the browser is closed; on the very first start there's nothing to restore."""
    path = os.path.join(R.profile, "Default", "Preferences")
    if not os.path.isfile(path):
        return False
    try:
        with open(path, encoding="utf-8") as f:
            prefs = json.load(f)
        if prefs.get("session", {}).get("restore_on_startup") != 1:
            prefs.setdefault("session", {})["restore_on_startup"] = 1
            with open(path, "w", encoding="utf-8") as f:
                json.dump(prefs, f)
        return True
    except Exception:
        traceback.print_exc()
        return False


def _spawn(url=None):
    """Start the browser, or ask the running one for another window (it hands the request over)."""
    import subprocess
    exe = find_exe()
    if not exe or not R.profile:
        return None
    os.makedirs(R.profile, exist_ok=True)
    # an ordinary browser window: its own profile, nothing else changed or hidden
    args = [exe, "--user-data-dir=" + os.path.normpath(R.profile), "--no-first-run", "--no-default-browser-check",
            "--new-window"] + ([url] if url else [])
    return subprocess.Popen(args, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def running():
    return bool(R.proc is not None and R.proc.poll() is None)


def profile():
    return R.profile


def process_id():
    return R.proc.pid if running() else None


# ---- the Browser editor type -----------------------------------------------------------------------
class BlendBrowserTree(bpy.types.NodeTree):
    """A real web browser (Chrome or Edge) in this area"""
    bl_idname = TREE
    bl_label = "Browser"
    bl_icon = "URL"


def _browser_areas():
    """[(window, area)] of every Browser area on screen, main window first."""
    out = []
    for w in bpy.context.window_manager.windows:
        for a in w.screen.areas:
            if a.type == "NODE_EDITOR" and getattr(a.spaces.active, "tree_type", None) == TREE:
                out.append((w, a))
    return out


def find_area():
    """(window, area) of the first Browser area on screen."""
    b = _browser_areas()
    return b[0] if b else (None, None)


def _all_area_keys():
    """Every Browser area in every screen of the file, on screen or not (a workspace you switched
    away from still has its Browser area, and its window waits hidden)."""
    keys = set()
    for scr in bpy.data.screens:
        for a in scr.areas:
            if a.type == "NODE_EDITOR" and getattr(a.spaces.active, "tree_type", None) == TREE:
                keys.add(a.as_pointer())
    return keys


def _log(*a):
    """The last few window events, for bug reports (R.log)."""
    R.log.append("%.2f %s" % (time.time() % 1000, " ".join(str(x) for x in a)))
    del R.log[:-60]


def _text(msg, reg, s, y=None, col=(0.6, 0.66, 0.72, 1)):
    import blf
    blf.size(0, 14 * s)
    blf.color(0, *col)
    tw = blf.dimensions(0, msg)[0]
    blf.position(0, max(10 * s, (reg.width - tw) / 2), reg.height / 2 if y is None else y, 0)
    blf.draw(0, msg)


def _draw_area():
    """Behind the browser window, or instead of it (hidden, can't run); the magnet's highlight."""
    try:
        sp = bpy.context.space_data
        if getattr(sp, "tree_type", None) != TREE:
            return
        import gpu
        from gpu_extras.batch import batch_for_shader
        reg, area = bpy.context.region, bpy.context.area
        s = bpy.context.preferences.system.ui_scale
        sh = gpu.shader.from_builtin("UNIFORM_COLOR")
        sh.bind()
        sh.uniform_float("color", (0.07, 0.08, 0.1, 1.0))
        w, h = reg.width, reg.height
        batch_for_shader(sh, "TRIS", {"pos": [(0, 0), (w, 0), (w, h), (0, 0), (w, h), (0, h)]}).draw(sh)
        key = area.as_pointer()
        if R.magnet and R.magnet[1] == key:
            gpu.state.blend_set("ALPHA")
            gpu.state.line_width_set(4 * s)
            sh.uniform_float("color", (0.25, 0.65, 1.0, 0.95))
            i = 4 * s
            batch_for_shader(sh, "LINE_LOOP", {"pos": [(i, i), (w - i, i), (w - i, h - i), (i, h - i)]}).draw(sh)
            gpu.state.line_width_set(1.0)
            gpu.state.blend_set("NONE")
            _text("Let go to dock the browser here", reg, s, col=(0.55, 0.8, 1.0, 1))
        elif key in R.hidden:
            _text("Browser hidden: press the eye in the header to show it", reg, s)
        elif key in R.released:
            _text("Drag a browser window here to dock it, or press the circle to open one", reg, s)
        else:
            _text(problem() or ("The browser's windows weren't recognised. Try the other browser in BlendBrowser's preferences"
                                if R.unanswered >= 3 else "Opening the browser..."), reg, s)
    except Exception:
        pass


# ---- Win32 -----------------------------------------------------------------------------------------
def _w32():
    import ctypes
    import ctypes.wintypes as W
    if R.w32 is None:
        u = ctypes.WinDLL("user32", use_last_error=True)
        u.GetWindowLongPtrW.restype = ctypes.c_ssize_t
        u.GetWindowLongPtrW.argtypes = [W.HWND, ctypes.c_int]
        u.SetWindowLongPtrW.restype = ctypes.c_ssize_t
        u.SetWindowLongPtrW.argtypes = [W.HWND, ctypes.c_int, ctypes.c_ssize_t]
        u.SetParent.restype = W.HWND
        u.SetParent.argtypes = [W.HWND, W.HWND]
        u.GetForegroundWindow.restype = W.HWND
        R.w32 = u
    return R.w32


def _windows(pid, cls):
    import ctypes
    import ctypes.wintypes as W
    u = _w32()
    out = []
    proc = ctypes.WINFUNCTYPE(W.BOOL, W.HWND, W.LPARAM)

    def cb(h, _l):
        p = W.DWORD()
        u.GetWindowThreadProcessId(h, ctypes.byref(p))
        if p.value != pid:
            return True
        b = ctypes.create_unicode_buffer(256)
        u.GetClassNameW(h, b, 256)
        if b.value != cls:
            return True
        r = W.RECT()
        u.GetClientRect(h, ctypes.byref(r))
        out.append((h, bool(u.IsWindowVisible(h)), r.right, r.bottom))
        return True
    u.EnumWindows(proc(cb), 0)
    return out


def _title(h):
    import ctypes
    b = ctypes.create_unicode_buffer(512)
    _w32().GetWindowTextW(h, b, 512)
    return b.value.replace("\u200b", "")      # Edge writes "Microsoft\u200b Edge"


NORMAL_TITLES = (" - Google Chrome", " - Microsoft Edge", " - Chromium", "Google Chrome", "Microsoft Edge")


def _browser_windows(pid):
    """The browser's normal windows (tabs and address bar), shown or hidden by us. A bare app window
    that Chrome restored from an earlier session doesn't count."""
    out = []
    for h, vis, cw, _ch in _windows(pid, "Chrome_WidgetWin_1"):
        if (vis and cw > 100 or h in R.wins) and _title(h).endswith(NORMAL_TITLES):
            out.append(h)
    return out


def _screen_rect(h):
    import ctypes
    import ctypes.wintypes as W
    r = W.RECT()
    _w32().GetWindowRect(h, ctypes.byref(r))
    return (r.left, r.top, r.right, r.bottom)


def _area_screen_rect(win, area, parent, kind="WINDOW"):
    """The area's WINDOW region (or another region type) in screen pixels, or None."""
    import ctypes
    import ctypes.wintypes as W
    reg = next((r for r in area.regions if r.type == kind and r.width > 1 and r.height > 1), None)
    if reg is None:
        return None
    pt = W.POINT(reg.x, win.height - (reg.y + reg.height))
    _w32().ClientToScreen(parent, ctypes.byref(pt))
    return (pt.x, pt.y, pt.x + reg.width, pt.y + reg.height)


def _overlap(a, b):
    """How much of rectangle a (l, t, r, b) lies inside rectangle b, 0..1."""
    w = max(0, min(a[2], b[2]) - max(a[0], b[0]))
    h = max(0, min(a[3], b[3]) - max(a[1], b[1]))
    area = max(1, (a[2] - a[0]) * (a[3] - a[1]))
    return w * h / float(area)


def _own(h, owner):
    """A borderless window OWNED by Blender's window (as a child window inside Blender it got
    clicks but never the keyboard): it types normally, stays above Blender, minimises with it and
    has no taskbar button."""
    u = _w32()
    W = R.wins.setdefault(h, {"area": None, "state": "docked", "last": None, "shown": False, "orig": None, "parent": None})
    st = u.GetWindowLongPtrW(h, -16)
    if W.get("orig") is None and not st & 0x40000000:
        W["orig"] = (st, u.GetWindowLongPtrW(h, -20))   # to give it back its frame if it floats again
    if st & 0x40000000:
        u.SetParent(h, None)
    st = (st & ~(0x40000000 | 0x00C00000 | 0x00040000 | 0x80000 | 0x20000 | 0x10000)) | 0x80000000 | 0x10000000
    u.SetWindowLongPtrW(h, -16, st)          # WS_POPUP | WS_VISIBLE, no caption, frame or buttons
    ex = u.GetWindowLongPtrW(h, -20)
    u.SetWindowLongPtrW(h, -20, (ex & ~0x40000) | 0x80)   # WS_EX_TOOLWINDOW: no taskbar / Alt+Tab entry
    u.SetWindowLongPtrW(h, -8, owner)        # GWLP_HWNDPARENT on a top-level window = its owner
    u.SetWindowPos(h, 0, 0, 0, 0, 0, 0x1 | 0x2 | 0x10 | 0x20)   # HWND_TOP: shows at once (not behind Blender)
    W["parent"] = owner


def _main_hwnd():
    try:
        return _blender_hwnd(bpy.context.window_manager.windows[0])
    except Exception:
        return None


def _float_owner(h, owner=None):
    """A floating browser window: owned by Blender (always above it), with a taskbar button."""
    u = _w32()
    owner = owner or _main_hwnd()
    if not owner:
        return
    ex = u.GetWindowLongPtrW(h, -20)
    u.SetWindowLongPtrW(h, -20, (ex & ~0x80) | 0x40000)    # not a tool window; WS_EX_APPWINDOW
    u.SetWindowLongPtrW(h, -8, owner)
    W = R.wins.get(h)
    if W is not None:
        W["owner"] = owner


def _float(h, near=None, keep=False):
    """A docked window becomes a normal browser window again (its frame and taskbar button), placed
    beside the Browser area it came from. It stays owned by Blender, so it floats above Blender
    instead of vanishing behind it when Blender is clicked."""
    u = _w32()
    W = R.wins.get(h)
    if W is None or not u.IsWindow(h):
        return
    if W.get("orig"):
        u.SetWindowLongPtrW(h, -16, W["orig"][0] | 0x10000000)
        u.SetWindowLongPtrW(h, -20, W["orig"][1])
    _float_owner(h, W.get("parent"))
    _log("float", h, "keep" if keep else near)
    if keep:                              # dragged out by the user: it stays where they let go
        u.SetWindowPos(h, 0, 0, 0, 0, 0, 0x1 | 0x2 | 0x20 | 0x40)
        W.update(area=None, state="float", last=None, shown=True, parent=None, drag_from=None)
        return
    x, y, w, hh = 120, 120, 1100, 760
    if near:
        x, y = near[0] + 48, near[1] + 48
        w, hh = max(640, near[2] - near[0]), max(480, near[3] - near[1])
    u.SetWindowPos(h, 0, x, y, w, hh, 0x20 | 0x40)    # FRAMECHANGED SHOWWINDOW, top of the stack
    W.update(area=None, state="float", last=None, shown=True, parent=None)


# ---- deciding which window goes where (pure: tested headless) ------------------------------------
def plan(areas, wins, new, pending, all_keys, released=()):
    """One tick's decisions about windows and areas.
    areas: area keys on screen, in order; all_keys: every Browser area in the file;
    wins: {hwnd: {"area", "state"}} with state docked / spare / float; new: windows that appeared
    since last tick; pending: area keys waiting for a window we asked the browser for.
    Returns (wins, pending, ask): ask = area keys to ask the browser for a new window for.
    - a new window goes to the first area waiting for one; otherwise it's the user's (Ctrl+N, a
      tab dragged out) and floats;
    - a window whose area is gone from the file becomes a spare (hidden), used by the next area
      that needs one; user's floating windows are never taken;
    - an area on screen without a window gets a spare, else one window is asked for (one at a time);
      an area whose window the user dragged out (released) stays empty until they dock one there."""
    wins = {h: dict(v) for h, v in wins.items()}
    pending = [k for k in pending if k in all_keys]
    for h in new:
        if h in wins:
            continue
        if pending:
            wins[h] = {"area": pending.pop(0), "state": "docked"}
        else:
            wins[h] = {"area": None, "state": "float"}
    for h, v in wins.items():
        if v["state"] == "docked" and v["area"] not in all_keys:
            v.update(area=None, state="spare")
    have = {v["area"] for v in wins.values() if v["state"] == "docked"}
    ask = []
    for k in areas:
        if k in have or k in pending or k in released:
            continue
        spare = next((h for h, v in wins.items() if v["state"] == "spare"), None)
        if spare is not None:
            wins[spare].update(area=k, state="docked")
            have.add(k)
        elif not pending and not ask:
            ask.append(k)
    return wins, pending + ask, ask


# ---- the tick ----------------------------------------------------------------------------------------
def _step():
    u = _w32()
    shown = _browser_areas()
    if problem():
        for h, v in R.wins.items():
            if v.get("shown"):
                u.ShowWindow(h, 0)
                v["shown"] = False
        return
    # the browser process
    if R.proc is not None and R.proc.poll() is not None:
        if not R.ever_window and time.time() - R.t0 < 8:
            R.handoff = time.time()       # it handed our start to a browser already using this profile
        R.proc, R.wins, R.known, R.pending = None, {}, set(), []
        R.closing, R.released, R.unanswered = None, set(), 0
    if R.proc is None:
        if not shown or time.time() - R.last_launch < 3:
            return
        first = not os.path.isfile(os.path.join(R.profile or "", "Default", "Preferences"))
        if not first:
            _restore_last_tabs()
        R.proc = _spawn(R.home or HOME if first else None)
        if R.proc is None:
            return
        R.t0 = R.last_launch = R.last_req = time.time()
        R.ever_window = False
        R.pending = [shown[0][1].as_pointer()]
        return
    # unused for a while (no Browser area on screen): close it to free its memory, if the user chose so
    if shown:
        R.unused_since = None
    elif R.unused_since is None:
        R.unused_since = time.time()
    if R.closing is not None:
        if time.time() - R.closing > 5:
            try:
                R.proc.terminate()            # it didn't close by itself
            except Exception:
                pass
        return
    if not shown and R.idle_close > 0 and time.time() - R.unused_since > R.idle_close * 60:
        _log("unused for", R.idle_close, "min: closing the browser")
        _close_windows(R.proc.pid)
        R.closing = time.time()
        return
    # windows: what's new, what's gone
    cur = set(_browser_windows(R.proc.pid))
    for h in [h for h in R.wins if h not in cur and not u.IsWindow(h)]:
        R.wins.pop(h, None)
    new = [h for h in cur if h not in R.known and h not in R.wins]
    R.known = cur | set(R.wins)
    if new:
        R.ever_window = True
        R.handoff = 0.0
        R.unanswered = 0
    if R.pending and time.time() - R.last_req > 10:
        R.pending = []                    # an asked-for window never came: ask again
    simple = {h: {"area": v["area"], "state": v["state"]} for h, v in R.wins.items()}
    keys = [a.as_pointer() for _w, a in shown]
    plan_w, R.pending, ask = plan(keys, simple, new, R.pending, _all_area_keys() | set(keys), R.released)
    for h, v in plan_w.items():
        old = R.wins.get(h)
        if old is None:
            R.wins[h] = {"area": v["area"], "state": v["state"], "last": None, "shown": vis_of(h), "orig": None, "parent": None}
            if v["state"] == "float":
                _float_owner(h)           # Ctrl+N, a tab dragged out: above Blender too
        else:
            old.update(area=v["area"], state=v["state"])
    # Close When Unused, one window: an area switched away from Browser leaves its window hidden as a
    # spare; past the limit that window closes and frees its memory (the browser itself keeps
    # running for the areas still on screen; with none left it closes whole, above, tabs kept).
    t = time.time()
    for h, v in list(R.wins.items()):
        if v["state"] != "spare":
            v["spare_since"] = None
        elif v.get("spare_since") is None:
            v["spare_since"] = t
        elif R.idle_close > 0 and t - v["spare_since"] > R.idle_close * 60:
            _log("unused for", R.idle_close, "min: closing window", h)
            u.PostMessageW(h, 0x0010, 0, 0)       # WM_CLOSE, like its X button
            R.wins.pop(h, None)               # stays in R.known while it closes, so it never counts as new
    for k in ask:
        if R.unanswered >= 3:
            # three asks and no window we recognise: stop, or the browser fills the screen with
            # windows (with Edge, unrecognised titles once opened 24 windows)
            R.pending = [x for x in R.pending if x != k]
            continue
        _spawn(R.home or HOME)
        R.unanswered += 1
        R.last_req = time.time()
    # the floating window the user touched last (for Dock This Window), and the magnet
    fg = u.GetForegroundWindow()
    if fg in R.wins and R.wins[fg]["state"] == "float":
        R.last_float = fg
    _menus(shown)
    _magnet(shown)
    # place every docked window over its area, hide the rest of ours
    by_area = {v["area"]: h for h, v in R.wins.items() if v["state"] == "docked"}
    on_screen = set()
    for win, area in shown:
        key = area.as_pointer()
        sp = area.spaces.active
        if sp.show_region_toolbar or sp.show_region_ui:   # the node editor's toolbar and sidebar: no use
            sp.show_region_toolbar = False                # here, always off (T / N would bring them back)
            sp.show_region_ui = False
        h = by_area.get(key)
        if h is None:
            continue
        if key in R.hidden or key == R.aside:
            continue
        parent = _blender_hwnd(win)
        if parent is None:
            continue
        W = R.wins[h]
        if W.get("parent") != parent:
            _own(h, parent)
            W["last"] = None
        if u.IsIconic(h) or u.IsZoomed(h):
            u.ShowWindow(h, 9)            # SW_RESTORE: minimised or maximised with Chrome's own buttons
            W["last"] = None
        rr = _area_screen_rect(win, area, parent)
        if rr is None:
            continue
        r = (rr[0], rr[1], rr[2] - rr[0], rr[3] - rr[1])
        last = W.get("last")
        if last and W.get("shown") and last == r and u.GetAsyncKeyState(0x01) & 0x8000:
            now = _screen_rect(h)
            if abs(now[0] - r[0]) > 6 or abs(now[1] - r[1]) > 6:
                # the user is dragging the docked window out by its tab (a window with one tab moves
                # whole): from now on it's a floating window, and this area waits for one to be docked
                W.update(area=None, state="float", last=None, drag_from=key)
                _log("drag out", h, key)
                R.released.add(key)
                R.last_float = h
                area.tag_redraw()
                continue
        if r != last or not W.get("shown"):
            u.SetWindowPos(h, None, r[0], r[1], r[2], r[3], 0x4 | 0x10 | 0x40)   # NOZORDER NOACTIVATE SHOWWINDOW
            W["last"], W["shown"] = r, True
        on_screen.add(h)
    for h, v in R.wins.items():
        if v["state"] in ("docked", "spare") and h not in on_screen and v.get("shown"):
            u.ShowWindow(h, 0)
            v["shown"] = False


def vis_of(h):
    try:
        return bool(_w32().IsWindowVisible(h))
    except Exception:
        return False


def _blender_hwnd(win):
    best, parent = None, None
    for h, _vis, cw, ch in _windows(os.getpid(), "GHOST_WindowClass"):
        dd = abs(cw - win.width) + abs(ch - win.height)
        if best is None or dd < best:
            best, parent = dd, h
    return parent


def _cursor():
    import ctypes
    import ctypes.wintypes as W
    pt = W.POINT()
    _w32().GetCursorPos(ctypes.byref(pt))
    return pt.x, pt.y


def _inside(pt, r):
    return r[0] <= pt[0] < r[2] and r[1] <= pt[1] < r[3]


def _menus(shown):
    """Blender's menus open inside Blender's window, under the browser. A click on a Browser area's
    editor-type menu, or a right click on its header, moves the browser aside until the next click,
    so the menu can be seen and used."""
    u = _w32()
    down = bool(u.GetAsyncKeyState(0x01) & 0x8000 or u.GetAsyncKeyState(0x02) & 0x8000)
    now = time.time()
    if down and not R.btn:                        # a press
        pt = _cursor()
        hit = None
        for win, area in shown:
            parent = _blender_hwnd(win)
            rr = _area_screen_rect(win, area, parent, "HEADER") if parent else None
            if rr and _inside(pt, rr):
                left = pt[0] - rr[0] < 56 * bpy.context.preferences.system.ui_scale   # the editor-type menu
                if left or u.GetAsyncKeyState(0x02) & 0x8000:                         # or the right-click menu
                    hit = area.as_pointer()
        if hit is not None and hit == R.aside:
            R.aside_wait = ["back", None]         # the editor-type button again: its menu closes
        elif hit is not None:
            R.aside_wait = [hit, None]            # decided on release: our buttons cancel it
        elif R.aside is not None:
            R.aside_wait = ["back", None]         # the menu's choice (or a click away from it)
    elif not down and R.btn and R.aside_wait and R.aside_wait[1] is None:
        R.aside_wait[1] = now                     # the release
    R.btn = down
    if R.aside is not None and u.GetAsyncKeyState(0x1B) & 0x8000:
        R.aside_wait = ["back", now]              # Esc closed the menu
    if R.aside_wait and R.aside_wait[1] is not None and now - R.aside_wait[1] > 0.12:
        k = R.aside_wait[0]
        R.aside_wait = None
        if k == "back":
            if R.aside is not None:
                _log("aside off")
            R.aside = None
        else:
            R.aside = k
            _log("aside", k)
    if R.aside is not None and R.aside not in {a.as_pointer() for _w, a in shown}:
        R.aside = None                            # it became another editor


def _our_button():
    """One of our header buttons ran: the click was ours, not a menu's."""
    R.aside_wait = None
    R.aside = None


def _magnet(shown):
    """Drag a floating browser window and let go with the mouse pointer over a Browser area: it docks
    there. Only while the window is really moving (a click inside a window that floats over an area
    docks nothing), and a window just dragged out of an area must leave it once before it can go back."""
    u = _w32()
    down = bool(u.GetAsyncKeyState(0x01) & 0x8000)
    fg = u.GetForegroundWindow()
    W = R.wins.get(fg)
    moving = None
    if down and W is not None and W["state"] == "float":
        if R.press is None or R.press[0] != fg:
            R.press = (fg, _screen_rect(fg))
        elif _screen_rect(fg)[:2] != R.press[1][:2]:
            moving = fg
    elif not down:
        R.press = None
    hit = None
    if moving is not None:
        pt = _cursor()
        for win, area in shown:
            parent = _blender_hwnd(win)
            ar = _area_screen_rect(win, area, parent) if parent else None
            if ar and _inside(pt, ar):
                hit = (moving, area.as_pointer())
                break
        if W.get("drag_from") is not None and (hit is None or hit[1] != W["drag_from"]):
            W["drag_from"] = None             # it left the area it came from
        if hit and hit[1] == W.get("drag_from"):
            hit = None
    was = R.magnet
    if down:
        R.magnet = hit
    else:
        R.magnet = None
        if was:
            dock(was[0], was[1])
        for h, v in list(R.wins.items()):     # let go elsewhere: dragged-out windows get their frame back
            if v["state"] == "float" and v.get("parent") is not None:
                _float(h, keep=True)
    if was != R.magnet:
        _redraw_browser_areas()


def _redraw_browser_areas():
    try:
        for _w, a in _browser_areas():
            a.tag_redraw()
    except Exception:
        pass


def dock(h, key):
    """Dock browser window h in the Browser area key; the window that was there floats beside it."""
    u = _w32()
    _log("dock", h, key)
    if h not in R.wins or not u.IsWindow(h):
        return False
    old = next((x for x, v in R.wins.items() if v["state"] == "docked" and v["area"] == key and x != h), None)
    near = None
    if old is not None:
        try:
            near = _screen_rect(old)
        except Exception:
            near = None
        _float(old, near)
    R.wins[h].update(area=key, state="docked", last=None, parent=None, drag_from=None)
    R.hidden.discard(key)
    R.released.discard(key)
    if R.last_float == h:
        R.last_float = None
    return True


def _tick():
    if R.api is None or R.tick is not _tick:
        return None                       # another copy took over
    try:
        _step()
    except Exception:
        traceback.print_exc()
    return TICK


def _close_windows(pid):
    """Ask every browser window to close, like its X button (no waiting)."""
    u = _w32()
    for h, _vis, _w, _h in _windows(pid, "Chrome_WidgetWin_1"):
        u.PostMessageW(h, 0x0010, 0, 0)               # WM_CLOSE


def _quit():
    """Close the browser the way its own X button does, so it never thinks it crashed (it would
    then "restore" old windows as a crash); force it only if it doesn't close within 3 s."""
    p = R.proc
    if p is None:
        return
    try:
        if sys.platform == "win32" and p.poll() is None:
            _close_windows(p.pid)
            t0 = time.time()
            while p.poll() is None and time.time() - t0 < 3:
                time.sleep(0.1)
        if p.poll() is None:
            p.terminate()
    except Exception:
        try:
            p.terminate()
        except Exception:
            pass


# ---- the header: Dock This Window (circle), Hide, Paste Image as Reference -------------------------
class BLENDBROWSER_OT_dock(bpy.types.Operator):
    """Dock the browser window you used last here (one dragged out of the browser, or opened with
    Ctrl+N). The window that was here becomes a normal floating window"""
    bl_idname = "blendbrowser.dock"
    bl_label = "Dock This Window"

    def execute(self, context):
        _our_button()
        u = _w32() if sys.platform == "win32" else None
        _log("dock button", context.area.as_pointer(), "last_float", R.last_float,
             {h: v["state"] for h, v in R.wins.items()})
        cand = R.last_float if (R.last_float in R.wins and R.wins[R.last_float]["state"] == "float") else None
        if cand is None and u is not None:
            cand = next((h for h, v in R.wins.items() if v["state"] == "float" and u.IsWindow(h)), None)
        if cand is None:
            k = context.area.as_pointer()
            if k in R.released:               # nothing to dock: open a fresh window here
                R.released.discard(k)
                context.area.tag_redraw()
                return {"FINISHED"}
            self.report({"INFO"}, "No floating browser window to dock (drag the browser out of its area to make one)")
            return {"CANCELLED"}
        dock(cand, context.area.as_pointer())
        return {"FINISHED"}


class BLENDBROWSER_OT_hide(bpy.types.Operator):
    """Hide the browser in this area for a moment (Blender's own menus can't open over it), or show it
    again. With no browser docked here, it minimises the floating browser windows, or brings them back"""
    bl_idname = "blendbrowser.hide"
    bl_label = "Hide / Show Browser"

    def execute(self, context):
        _our_button()
        k = context.area.as_pointer()
        if not _docked_here(k) and k not in R.hidden:
            return self._floats() if sys.platform == "win32" else {"CANCELLED"}
        if k in R.hidden:
            R.hidden.discard(k)
        else:
            R.hidden.add(k)
        context.area.tag_redraw()
        return {"FINISHED"}


    def _floats(self):
        u = _w32()
        mine = [h for h in R.floats_min if h in R.wins and R.wins[h]["state"] == "float" and u.IsIconic(h)]
        if mine:                                  # bring back what the eye minimised
            for h in mine:
                u.ShowWindow(h, 9)                # SW_RESTORE
            R.floats_min = set()
            _log("eye: floating windows back", mine)
        else:
            fl = [h for h, v in R.wins.items() if v["state"] == "float" and u.IsWindow(h) and u.IsWindowVisible(h) and not u.IsIconic(h)]
            if not fl:
                self.report({"INFO"}, "No browser window to hide")
                return {"CANCELLED"}
            for h in fl:
                u.ShowWindow(h, 7)                # SW_SHOWMINNOACTIVE: to the taskbar, Blender keeps focus
            R.floats_min = set(fl)
            _log("eye: floating windows minimised", fl)
        _redraw_browser_areas()
        return {"FINISHED"}


def _docked_here(key):
    return any(v["state"] == "docked" and v["area"] == key for v in R.wins.values())


def _floats_hidden():
    try:
        u = _w32()
        return any(h in R.wins and u.IsIconic(h) for h in R.floats_min)
    except Exception:
        return False


def _clipboard_image():
    """The image on the clipboard as PNG or BMP bytes (Windows), and its extension; or (None, None).
    Chrome's "Copy image" puts a PNG and a bitmap there."""
    import ctypes
    import ctypes.wintypes as W
    u = _w32()
    k = ctypes.WinDLL("kernel32")
    k.GlobalLock.restype = ctypes.c_void_p
    k.GlobalLock.argtypes = [W.HGLOBAL]
    k.GlobalSize.restype = ctypes.c_size_t
    k.GlobalSize.argtypes = [W.HGLOBAL]
    k.GlobalUnlock.argtypes = [W.HGLOBAL]
    u.GetClipboardData.restype = W.HANDLE
    u.RegisterClipboardFormatW.restype = ctypes.c_uint
    png = u.RegisterClipboardFormatW("PNG")
    if not u.OpenClipboard(None):
        return None, None
    try:
        for fmt, ext in ((png, ".png"), (8, ".bmp")):           # PNG, else CF_DIB
            if not u.IsClipboardFormatAvailable(fmt):
                continue
            h = u.GetClipboardData(fmt)
            if not h:
                continue
            p = k.GlobalLock(h)
            try:
                data = ctypes.string_at(p, k.GlobalSize(h))
            finally:
                k.GlobalUnlock(h)
            if ext == ".bmp":                 # a DIB has no file header: add one
                import struct
                hdr_size = struct.unpack_from("<I", data, 0)[0]
                bits, clr_used, compression = struct.unpack_from("<H", data, 14)[0], struct.unpack_from("<I", data, 32)[0], struct.unpack_from("<I", data, 16)[0]
                colors = clr_used or (1 << bits if bits <= 8 else 0)
                off = 14 + hdr_size + colors * 4 + (12 if compression == 3 and hdr_size == 40 else 0)
                data = b"BM" + struct.pack("<IHHI", 14 + len(data), 0, 0, off) + data
            return data, ext
    finally:
        u.CloseClipboard()
    return None, None


def paste_reference(context):
    """Copy an image in the browser (right-click > Copy image), then this puts it in the 3D
    Viewport as a reference image at the 3D cursor, standing upright and facing the X axis (straight on in Right view), packed into the .blend."""
    if sys.platform != "win32":
        return "Paste Image as Reference is Windows-only for now"
    data, ext = _clipboard_image()
    if not data:
        return "No image on the clipboard: right-click an image in the browser and choose Copy image"
    import tempfile
    fd, path = tempfile.mkstemp(prefix="blendbrowser_ref_", suffix=ext)
    with os.fdopen(fd, "wb") as f:
        f.write(data)
    img = bpy.data.images.load(path)
    img.name = "Reference"
    img.pack()
    img.filepath = ""
    try:
        os.remove(path)
    except OSError:
        pass
    obj = bpy.data.objects.new("Reference", None)
    obj.empty_display_type = "IMAGE"
    obj.data = img
    obj.empty_display_size = 2.0
    obj.empty_image_offset = (-0.5, -0.5)
    sc = context.scene
    obj.location = sc.cursor.location
    obj.rotation_euler = (math.radians(90), 0.0, math.radians(90))   # upright, facing +X: straight on in Right view (user)
    (context.collection or sc.collection).objects.link(obj)
    for o in context.selected_objects:
        o.select_set(False)
    obj.select_set(True)
    context.view_layer.objects.active = obj
    return None


class BLENDBROWSER_OT_paste_reference(bpy.types.Operator):
    """Put the image you copied in the browser (right-click > Copy image) into the 3D Viewport as a reference image"""
    bl_idname = "blendbrowser.paste_reference"
    bl_label = "Paste Image as Reference"
    bl_options = {"REGISTER", "UNDO"}

    def execute(self, context):
        _our_button()
        msg = paste_reference(context)
        if msg:
            self.report({"WARNING"}, msg)
            return {"CANCELLED"}
        return {"FINISHED"}


def _header(self, context):
    """Browser areas: the circle (Dock This Window), the eye (Hide) and Paste Image as Reference,
    in the middle of the header."""
    sp = context.space_data
    if getattr(sp, "tree_type", None) != TREE:
        return
    layout = self.layout
    layout.separator_spacer()
    row = layout.row(align=True)
    row.operator("blendbrowser.dock", text="", icon="RADIOBUT_ON")
    key = context.area.as_pointer()
    hidden = key in R.hidden or (not _docked_here(key) and sys.platform == "win32" and _floats_hidden())
    row.operator("blendbrowser.hide", text="", icon="HIDE_ON" if hidden else "HIDE_OFF")
    row.operator("blendbrowser.paste_reference", text="", icon="IMAGE_REFERENCE")
    layout.separator_spacer()


def _header_draw(self, context):
    """The Node Editor header: a Browser area gets only the editor type and our three buttons (the
    node editor's own New / pin / overlay buttons did nothing useful there and, clicked, hid the
    browser). Every other node editor draws exactly as before."""
    if getattr(context.space_data, "tree_type", None) == TREE:
        self.layout.template_header()
        _header(self, context)
        return
    orig = R.header_orig
    if orig is not None:
        orig(self, context)


def _header_install():
    """Swap the header's own draw (the first of its draw functions) for ours; add-ons that appended
    to the header keep their place, before and after (Blender keeps them in draw._draw_funcs)."""
    try:
        funcs = bpy.types.NODE_HT_header._dyn_ui_initialize()
    except Exception:
        traceback.print_exc()
        return
    try:
        funcs.remove(_header)                    # older copies of this module appended to it
    except ValueError:
        pass
    for i, f in enumerate(funcs):
        if getattr(f, "_bb_orig", None) is not None:    # another copy's wrapper (it should be gone)
            funcs[i] = f = f._bb_orig
        if i == 0:
            R.header_orig = f
            _header_draw._bb_orig = f
            funcs[0] = _header_draw
            R.header_fn = _header_draw
            return


def _header_remove():
    try:
        funcs = bpy.types.NODE_HT_header._dyn_ui_initialize()
    except Exception:
        return
    for i, f in enumerate(funcs):
        if getattr(f, "_bb_orig", None) is not None:
            funcs[i] = f._bb_orig
    try:
        funcs.remove(_header)
    except ValueError:
        pass
    R.header_fn = None
    R.header_orig = None


CLASSES = (BlendBrowserTree, BLENDBROWSER_OT_dock, BLENDBROWSER_OT_hide, BLENDBROWSER_OT_paste_reference)


# ---- running it: start() / stop() (bundled), register() / unregister() (the add-on) ---------------
def start(owner, profile_dir, home=None, prefer=None):
    """Run the Browser editor from this copy. Returns True when this copy is the one running. When
    another copy already runs and is at least as new, it keeps running and this returns False."""
    me = sys.modules.get(__name__)
    if R.api is not None and R.api is not me and R.owner != owner:
        if _rank(R.build, R.version) >= BUILD:
            R.waiting[owner] = (me, (owner, profile_dir, home, prefer))   # takes over if that one stops
            return False
        old_owner, old_api = R.owner, R.api
        R.waiting[old_owner] = (old_api, (old_owner, R.profile, R.home, R.prefer))
        old_api._stop_parts()            # an older copy: hand over (the browser process is shared)
    R.waiting.pop(owner, None)
    _stop_parts()
    for c in CLASSES:
        try:
            bpy.utils.register_class(c)
            R.classes.append(c)
        except Exception:
            traceback.print_exc()
    R.owner, R.version, R.build, R.api = owner, VERSION, BUILD, me
    R.profile, R.home = profile_dir, home or R.home or HOME
    R.prefer = (prefer or R.prefer or "AUTO").upper()
    _header_install()
    if not bpy.app.background:
        R.draw_h = bpy.types.SpaceNodeEditor.draw_handler_add(_draw_area, (), "WINDOW", "POST_PIXEL")
        if sys.platform == "win32":
            R.tick = _tick
            bpy.app.timers.register(_tick, first_interval=0.3, persistent=True)
        if not R.atexit:
            import atexit
            atexit.register(lambda: (getattr(sys.modules.get("_blendbrowser_runtime"), "api", None) or sys.modules[__name__])._quit())
            R.atexit = True
    return True


def _stop_parts():
    if R.tick is not None:
        try:
            if bpy.app.timers.is_registered(R.tick):
                bpy.app.timers.unregister(R.tick)
        except Exception:
            pass
        R.tick = None
    if R.draw_h is not None:
        try:
            bpy.types.SpaceNodeEditor.draw_handler_remove(R.draw_h, "WINDOW")
        except Exception:
            pass
        R.draw_h = None
    _header_remove()
    for c in list(R.classes):
        try:
            bpy.utils.unregister_class(c)
        except Exception:
            pass
    R.classes = []


def stop(owner, close=False):
    """Stop running the Browser editor from this owner. The browser keeps running (engine reloads
    shouldn't lose your pages) unless close=True."""
    R.waiting.pop(owner, None)
    if R.owner not in (None, owner):
        return False
    _stop_parts()
    R.owner, R.version, R.build, R.api = None, None, None, None
    if close:
        _quit()
        R.proc, R.wins, R.known, R.pending = None, {}, set(), []
        R.closing, R.released, R.unanswered = None, set(), 0
    if R.waiting:                         # another copy was waiting: it runs the Browser now
        nxt = max(R.waiting.items(), key=lambda kv: _rank(getattr(kv[1][0], "BUILD", None), getattr(kv[1][0], "VERSION", ())))
        mod, args = R.waiting.pop(nxt[0])
        try:
            mod.start(*args)
        except Exception:
            traceback.print_exc()
    return True


def active():
    """(owner, version) of the copy running the Browser editor, or None."""
    return (R.owner, tuple(R.version)) if R.api is not None else None


# ---- the free BlendBrowser add-on ------------------------------------------------------------------
class BlendBrowserPreferences(bpy.types.AddonPreferences):
    bl_idname = __package__ or __name__

    browser: bpy.props.EnumProperty(
        name="Browser", default="AUTO",
        items=[("AUTO", "Automatic", "Chrome if installed, else Edge"), ("CHROME", "Chrome", ""), ("EDGE", "Edge", "")],
        update=lambda self, ctx: setattr(R, "prefer", self.browser))
    home: bpy.props.StringProperty(name="Home page", default=HOME,
                                   update=lambda self, ctx: setattr(R, "home", self.home))
    idle_close: bpy.props.IntProperty(
        name="Close When Unused", default=10, min=0, max=240,
        description="Minutes before an unused browser window closes to free its memory: a window whose area "
                    "was switched to another editor (its tabs close with it), or the whole browser when no Browser "
                    "area is on screen (then your last tabs come back next time). 0 keeps it running",
        update=lambda self, ctx: setattr(R, "idle_close", self.idle_close))

    def draw(self, context):
        col = self.layout.column()
        col.prop(self, "browser")
        col.prop(self, "home")
        col.prop(self, "idle_close", text="Close When Unused (minutes)")
        if self.idle_close == 0:
            col.label(text="0 keeps every browser window running, so switching back to Browser is instant with your tabs.")
        else:
            col.label(text="A window whose area became another editor closes after %d min, with its tabs." % self.idle_close)
            col.label(text="With no Browser area left on screen the whole browser closes, and your last tabs come back next time.")
        msg = problem()
        col.label(text=msg or "Pick Browser as an area's editor type to open it.", icon="ERROR" if msg else "INFO")
        col.label(text="It uses its own browser profile, separate from your everyday browser.")
        box = self.layout.box()
        box.label(text="More add-ons by MonkiBizniz", icon="PACKAGE")
        col = box.column(align=False)              # two separate buttons, one above the other
        col.scale_y = 1.8                          # tall, so they're hard to miss (user)
        col.operator("wm.url_open", text="Superhive", icon="URL").url = STORE_SUPERHIVE
        col.operator("wm.url_open", text="Gumroad", icon="URL").url = STORE_GUMROAD


def register():
    bpy.utils.register_class(BlendBrowserPreferences)
    prefs = bpy.context.preferences.addons.get(BlendBrowserPreferences.bl_idname)
    p = prefs.preferences if prefs else None
    start("blendbrowser", bpy.utils.user_resource("CONFIG", path="blendbrowser/profile", create=True),
          home=getattr(p, "home", None), prefer=getattr(p, "browser", None))
    R.idle_close = getattr(p, "idle_close", 10) if p else 10


def unregister():
    stop("blendbrowser", close=True)
    try:
        bpy.utils.unregister_class(BlendBrowserPreferences)
    except Exception:
        pass
