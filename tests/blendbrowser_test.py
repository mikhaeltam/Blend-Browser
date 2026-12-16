# Headless checks for the blendbrowser module (as the BlendBrowser add-on, and bundled in another add-on).
# Usage: python tests/blendbrowser_test.py <path to blendbrowser/__init__.py>   (bpy as a module)
import sys, os, json, types, importlib.util
import bpy

path = os.path.abspath(sys.argv[-1])
res, checks = {}, {}


def load(name, version=None, pkg=None):
    spec = importlib.util.spec_from_file_location(name, path, submodule_search_locations=[os.path.dirname(path)])
    m = importlib.util.module_from_spec(spec)
    sys.modules[name] = m
    spec.loader.exec_module(m)
    if version:
        m.VERSION = version
        m.BUILD = {(0, 9, 0): 0, (9, 9, 9): 999}[version]
    return m


def tree_count():
    return sum(1 for c in bpy.types.NodeTree.__subclasses__()
               if getattr(c, "bl_idname", None) == "BlendBrowserTree" and getattr(c, "is_registered", False))


# 1. a copy bundled in another add-on runs it
at = load("bundled_blendbrowser")
res["start_at"] = at.start("other_addon", "/tmp/bb_bundled_profile")
res["after_at"] = (at.active(), tree_count())
# 2. an older standalone copy waits
old = load("bb_standalone_old", version=(0, 9, 0))
res["old_yields"] = old.start("blendbrowser", "/tmp/bb_profile")
res["after_old"] = (at.active()[0], tree_count(), sorted(at.R.waiting))
old.stop("blendbrowser")
res["old_gone"] = sorted(at.R.waiting)
# 3. a newer standalone copy takes over, and hands back when it stops
new = load("bb_standalone_new", version=(9, 9, 9))
res["new_takes"] = new.start("blendbrowser", "/tmp/bb_profile")
res["after_new"] = (new.active(), tree_count(), new.profile(), sorted(new.R.waiting))
new.stop("blendbrowser")
res["back_to_at"] = (at.active(), tree_count(), at.profile())
# 4. online access / platform messages
res["problem"] = at.problem()
# 5. the add-on entry points (preferences + start/stop)
at.stop("other_addon")
res["none_running"] = (at.active(), tree_count())
pkg = load("blendbrowser_pkg")
pkg.BlendBrowserPreferences.bl_idname = "blendbrowser_pkg"
pkg.register()
res["addon"] = (pkg.active(), tree_count())
pkg.unregister()
res["addon_off"] = (pkg.active(), tree_count())

V = tuple(at.VERSION)
checks["bundled_copy_runs_it"] = res["start_at"] is True and res["after_at"] == (("other_addon", V), 1)
checks["older_copy_waits"] = res["old_yields"] is False and res["after_old"] == ("other_addon", 1, ["blendbrowser"]) \
    and res["old_gone"] == []
checks["newer_copy_takes_over"] = res["new_takes"] is True and res["after_new"] == (("blendbrowser", (9, 9, 9)), 1, "/tmp/bb_profile", ["other_addon"])
checks["hands_back"] = res["back_to_at"] == (("other_addon", V), 1, "/tmp/bb_bundled_profile")
checks["problem_message"] = bool(res["problem"]) and ("Windows" in res["problem"] or "Online" in res["problem"] or "found" in res["problem"])
checks["stops_cleanly"] = res["none_running"] == (None, 0)
checks["addon_register"] = res["addon"] == (("blendbrowser", V), 1) and res["addon_off"] == (None, 0)
# 6. which window goes to which area (pure)
P = at.plan
A, B, C = 101, 202, 303
w, pend, ask = P([A], {}, [], [], {A})                                   # first area asks for a window
res["p_first"] = (w, pend, ask)
w, pend, ask = P([A], {}, [11], [A], {A})                                 # it arrives and docks there
res["p_arrive"] = (w, pend, ask)
w2, pend, ask = P([A, B], w, [], pend, {A, B})                           # a second area asks for its own
res["p_second"] = (w2[11]["area"], pend, ask)
w3, pend, ask = P([A, B], w2, [12, 13], [B], {A, B})                    # its window + one the user opened
res["p_user_float"] = (w3[12], w3[13])
w4, pend, ask = P([B], w3, [], [], {B})                                   # area A is gone: its window waits
res["p_spare"] = w4[11]["state"]
w5, pend, ask = P([B, C], w4, [], [], {B, C})                            # a new area takes the spare, not the user's
res["p_reuse"] = (w5[11], w5[13]["state"], ask)
w6, pend, ask = P([B, C], w5, [], [], {B, C})                            # nothing else changes
res["p_stable"] = (w6 == w5, ask)
w7, pend, ask = P([B, C], {13: {"area": None, "state": "float"}}, [], [], {B, C}, {B, C})   # both dragged out: wait
res["p_released"] = (ask, pend)
checks["plan_windows_per_area"] = res["p_first"] == ({}, [A], [A]) and res["p_arrive"] == ({11: {"area": A, "state": "docked"}}, [], []) \
    and res["p_second"] == (A, [B], [B]) and res["p_user_float"] == ({"area": B, "state": "docked"}, {"area": None, "state": "float"}) \
    and res["p_spare"] == "spare" and res["p_reuse"] == ({"area": C, "state": "docked"}, "float", []) and res["p_stable"] == (True, [])
checks["released_areas_wait"] = res["p_released"] == ([], [])
checks["cursor_inside"] = at._inside((5, 5), (0, 0, 10, 10)) and not at._inside((10, 5), (0, 0, 10, 10))
checks["close_when_unused_pref"] = "idle_close" in at.BlendBrowserPreferences.__annotations__
checks["store_links"] = at.STORE_SUPERHIVE.startswith("https://superhivemarket.com/") and at.STORE_GUMROAD.startswith("https://monkibizniz.gumroad.com")
hd = load("bb_header_check")
def orig_draw(self, context):
    return "orig"
def other_addon(self, context):
    return "other"
class FakeHeader:                                      # stands in for NODE_HT_header (Blender's append mechanics)
    draw = staticmethod(lambda self, context: None)
    funcs = [orig_draw, other_addon]
    @classmethod
    def _dyn_ui_initialize(cls):
        return cls.funcs
real = bpy.types.NODE_HT_header if hasattr(bpy.types, "NODE_HT_header") else None
bpy.types.NODE_HT_header = FakeHeader
hd._header_install()
installed = FakeHeader.funcs[0] is hd._header_draw and FakeHeader.funcs[1] is other_addon
hd._header_remove()
res["header_swap"] = (installed, [f.__name__ for f in FakeHeader.funcs])
if real is not None:
    bpy.types.NODE_HT_header = real
checks["header_own_draw"] = res["header_swap"] == (True, ["orig_draw", "other_addon"])
checks["rank_legacy"] = hd._rank(None, (1, 1, 0)) == 2 and hd._rank(None, (1, 0, 0)) == 1 and hd._rank(3, (1, 0, 0)) == 3 and hd.BUILD >= 3
class FakeU:
    def GetWindowTextW(self, h, b, n):
        b.value = "New tab - Personal - Microsoft\u200b Edge"
at.R.w32 = FakeU()
checks["edge_titles"] = at._title(1).endswith(at.NORMAL_TITLES)
at.R.w32 = None
checks["header_buttons"] = all(hasattr(at, n) for n in ("BLENDBROWSER_OT_dock", "BLENDBROWSER_OT_hide", "BLENDBROWSER_OT_paste_reference"))
checks["overlap"] = at._overlap((0, 0, 10, 10), (5, 0, 20, 10)) == 0.5 and at._overlap((0, 0, 10, 10), (20, 20, 30, 30)) == 0
out = {"ok": all(checks.values()), "checks": checks, "res": json.loads(json.dumps(res, default=str))}
print(json.dumps(out, indent=1))
