"""test_twai_ge1.py - GE1: the general's escape from riders as fast as he (to own foot, else he fights back), short
Z13z10 legs in the field, no GN1 fight when worn, DG1 repeats for a losing general, GN1 before SU1, forecast joiners,
fresh pinned map for GN1's pike rule (twai_genescape.py; hooks in twai_tactics, twai_genplus, twai_forecast,
twai_disengage). Game test 20261118_080532: A1.1 died in all 3 battles. Synthetic scenes (positions in metres, types
from twai_units.json). Siege unchanged. H1 is a stub. Start: python test_twai_ge1.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
__import__("twai_strength").STR1_ON = False   # STR1 07.12.: measures the old cost forecast ratios (re-baseline in STR1b)
import math
import os
import types

import twai_disengage as DG
import twai_disengage2 as DG2
DG2.DG1B_ON = False   # DG1b pin (owner 23.11.: the last 20 m of a leave are repeated): the old 'at its target' end is checked here
import twai_exec as X
import twai_forecast as FC
import twai_genescape as GE
import twai_genfight as GX   # GE2 18.11.
import twai_general2 as G2
import twai_genplus as GNP
import twai_genradius as GR
import twai_pikepin as PP
import twai_support as SU
import twai_tactics as T
import twai_exitpoint as EP  # noqa: E402
__import__("twai_gen4").GEN4_ON = False   # GEN4 F6 (27.11.) holds the pull out of spear reach (levies E1.3):
#   the old GE1 legs are checked here, GEN4 in test_twai_gen4.py

MOD_CODE = os.path.dirname(os.path.abspath(__import__("twai_paths").__file__))   # runtime code (twai_mod/code)
DB = T.UnitDB(os.path.join(MOD_CODE, "twai_units.json"))
fails = []
T.H1_ON = False           # the stub below stands in for tac.h1
SWITCH = GE.GE1_ON        # the regression may run this file with the switch off: the package checks pin it on
GE.GE1_ON = True
SWITCH2 = GX.GE2_ON       # GE2 18.11.: pinned on here, restored at the end
GX.GE2_ON = True
GNP.GN1_ON = True
CHECKS = [0]


def check(name, ok, info=""):
    CHECKS[0] += 1
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  " + str(info)))
    if not ok:
        fails.append(name)


TYPES = {"A1.1": ("Rom_General", "cav"), "A1.2": ("Rom_Pedites_Extraordinarii_Early_Allied", "inf"),
         "A1.3": ("Rom_Principes_Early_Allied", "inf"), "A1.4": ("Gal_Axewarriors", "inf"),
         "A1.7": ("3c_Sas_Armoured_Indian_War_Elephants", "other"),
         "A1.5": ("AOR_9_Campanian_Cav", "cav"), "A1.6": ("Rom_Equites", "cav"),
         "E1.1": ("Gre_Royal_Cav", "cav"), "E1.2": ("Gre_Bronze_Shield_Pike", "inf"),
         "E1.3": ("Syr_Greek_Levies", "inf"), "E1.6": ("Gre_Light_Cav", "cav")}
# the general at (60, -120); the spears A1.3 130 m south of him; the pikes A1.2 232 m away; enemies far north
BASE = {"A1.1": (60, -120, 75), "A1.2": (-150, -20, 150), "A1.3": (60, -250, 150), "A1.5": (-100, -120, 75),
        "E1.1": (-300, 300, 75), "E1.2": (-150, 300, 192), "E1.3": (-220, 300, 214)}


def unit(uid, x, z, men, **kw):
    typ, kind = TYPES[uid]
    u = {"id": uid, "side": uid[0], "type": typ, "kind": kind, "x": float(x), "z": float(z), "bearing": 0.0 if
         uid[0] == "A" else 180.0, "men": men, "routing": False, "moving": False, "visible": True, "ammo": None,
         "general": uid in ("A1.1", "E1.1"), "width": None, "hidden": False, "under_fire": False, "range": None,
         "idle": False, "ctl": True, "spear": False}
    u.update(kw)
    return u


def scene(tick, pos=None, kw=None, drop=()):
    pos, kw = dict(BASE, **(pos or {})), kw or {}
    us = [unit(k, *v, **kw.get(k, {})) for k, v in pos.items() if k not in drop]
    return {"tick": tick, "phase": "battle", "units": us, "by_id": {u["id"]: u for u in us}, "buildings": {}}


class H1:
    def __init__(self, levels=None):
        self.levels = levels or {}

    def score(self, uid):
        return None

    def level(self, uid):
        return self.levels.get(uid)

    def facts(self, uid):
        return {}

    def note(self, uid):
        return ""


def tactician(logs=None, levels=None):
    t = T.Tactician(DB, log=(logs.append if logs is not None else None))
    t.anchor, t.face = (20.0, -60.0), (20.0, 300.0)
    t.plan = {"intent": "x", "posture": "attack"}
    t.roles = {"A1.1": "general", "A1.2": "line1", "A1.3": "line1", "A1.5": "hammer_left"}
    t.phase, t.phase_since = "engage", 0
    t.gabil.avail, t.gabil.known = {}, True
    t.h1 = H1(levels)
    return t


def esc(t, st):
    t.tick = st["tick"]
    t.observe(st)
    return t.general_escape(st, st["by_id"]["A1.1"], t.foes(st))


def gg(t, st):
    t.tick = st["tick"]
    t.observe(st)
    return next((x for x in t.general_groups(st, t.foes(st), t.with_role(st, "line1"), t.anchor, *t.axes(), set())
                 if "A1.1" in x["units"]), None)


def name(g):
    return (g or {}).get("name")


def behind(a, c, m=GE.GE1_BEHIND_M):
    vx, vz = a[0] - c[0], a[1] - c[1]
    n = math.hypot(vx, vz)
    return (a[0] + vx / n * m, a[1] + vz / n * m)


def near(p, q, tol=1.0):
    return p is not None and math.hypot(p[0] - q[0], p[1] - q[1]) <= tol


# ---- 2. escape from a rider as fast as he (E1.1 royal cavalry 6.5 = general 6.5; E1.6 light cavalry 7.5)
# GE2 18.11.: with GE2 on a rider in contact means "he stays in melee" (rule 3c, test_twai_ge2). These checks pin GE1's
# foot choice, ride and help, which GE2 uses for rule 3a and which come back with GE2 off.
GX.GE2_ON = False
ON = {"E1.1": (60, -105, 75)}
s0 = scene(0, ON)
check("speed from the unit data: E1.1 (6.5) and E1.6 (7.5) catch the general (6.5), the levies E1.3 do not",
      GE.catches(tactician(), s0["by_id"]["A1.1"], s0["by_id"]["E1.1"])
      and GE.catches(tactician(), s0["by_id"]["A1.1"], scene(0)["by_id"]["E1.2"]) is False
      and GE.catches(tactician(), s0["by_id"]["A1.1"], unit("E1.6", 0, 0, 100))
      and not GE.catches(tactician(), s0["by_id"]["A1.1"], s0["by_id"]["E1.3"]))
logs = []
t = tactician(logs)
g0 = esc(t, s0)
check("E1.1 on him (15 m): GE1 escape at a run to 25 m behind the spears A1.3 (130 m), away from E1.1, logged",
      name(g0) == "General escapes GE1" and g0["run"] and near(g0["to"], behind((60, -250), (60, -105)))
      and any(x.startswith("GE1: general A1.1 rides from E1.1 (as fast as he) to own foot A1.3") for x in logs),
      (g0, logs))
g1 = esc(t, scene(1, {"A1.1": (60, -150, 75), "E1.1": (40, -140, 75)}))
check("next tick E1.1 22 m away (no longer 'on him') and moved: the ride goes on, re-aimed behind A1.3 from E1.1",
      name(g1) == "General escapes GE1" and near(g1["to"], behind((60, -250), (40, -140))) and not t.gen_esc, g1)
g2 = esc(tactician(), scene(0, {"E1.6": (60, -105, 120)}))
check("the faster light rider E1.6 on him: GE1 escape too", name(g2) == "General escapes GE1", g2)
_EP0, EP.ARB7C_MODE = EP.ARB7C_MODE, "off"   # ARB7c pin: GE1's foot choice is under test (live rides round A1.4 first)
pick = [esc(tactician(), scene(0, dict(ON, **{"A1.4": (60, -200, 120)}))),
        esc(tactician(), scene(0, dict(ON, **{"A1.4": (60, -160, 120)})))]
EP.ARB7C_MODE = _EP0   # end of the ARB7c pin
check("spears preferred: axemen A1.4 80 m away lose to the spears A1.3 at 130 m; at 40 m (60 m nearer) A1.4 wins",
      near(pick[0]["to"], behind((60, -250), (60, -105))) and near(pick[1]["to"], behind((60, -160), (60, -105))), pick)
gt = esc(tactician(), scene(0, {"E1.1": (60, -135, 75)}))
gr = esc(tactician(), scene(0, dict(ON, **{"A1.7": (60, -160, 20)}), {"A1.3": {"routing": True}}))
check("E1.1 stands between him and A1.3: A1.3 skipped, the pikes A1.2 taken; A1.3 routing and an own elephant 40 m "
      "away (no foot): A1.2 taken",
      near(gt["to"], behind((-150, -20), (60, -135))) and near(gr["to"], behind((-150, -20), (60, -105))), (gt, gr))
logs = []
t = tactician(logs)
far = {"A1.2": (-300, 300, 150), "A1.3": (-400, 300, 150)}
gf = esc(t, scene(0, dict(ON, **far)))
gf2 = esc(t, scene(1, ON))
FB = "General escapes GE1: fights back"
check("no own foot within 250 m (GENERAL_ALONE_M): he fights back against E1.1 (logged); foot back in reach while "
      "E1.1 still touches him: he keeps fighting", name(gf) == FB and gf["target"] == "E1.1"
      and gf["task"] == "attack" and name(gf2) == FB
      and any("no own foot within 250 m: he fights back" in x for x in logs), (gf, gf2, logs))
logs = []
t = tactician(logs)
esc(t, s0)
ge = esc(t, scene(1, {"A1.1": (60, -275, 75), "E1.1": (60, -228, 75)}))
check("E1.1 caught by the spears A1.3 (22 m), he 47 m away: escape over (logged), his spot keeps away from E1.1",
      ge is None and any("GE1: general A1.1 escape from E1.1 over (E1.1 caught by A1.3)" in x for x in logs)
      and t.gen_esc_last[0] == "E1.1" and GE.job(t) is None, (ge, logs))
t = tactician(logs)
esc(t, s0)
sh = scene(1, {"A1.1": (60, -230, 75), "E1.1": (60, -200, 75)})
used = set()
hg = GE.help_groups(t, sh, t.foes(sh), used)
hn = GE.help_groups(t, scene(1, {"E1.1": (60, -120, 75)}), t.foes(sh), set())
hu = GE.help_groups(t, sh, t.foes(sh), {"A1.3"})
check("help: E1.1 50 m from A1.3: A1.3 attacks E1.1 and is used; E1.1 130 m away or A1.3 used: no help",
      len(hg) == 1 and hg[0]["units"] == ["A1.3"] and hg[0]["target"] == "E1.1" and "A1.3" in used
      and hn == [] and hu == [], (hg, hn, hu))
t_fb = tactician()
esc(t_fb, scene(0, dict(ON, **far)))
t_sg = tactician()
esc(t_sg, s0)
t_sg.siege_def = lambda: True
check("shield (fix 19.11., H2/H2b busy): the ride to A1.3 runs: {A1.3}; job not seen for 5 s, he fights back, or a "
      "siege: empty", GE.shield(t, 1) == {"A1.3"} and GE.shield(t, 5) == set() and GE.shield(t_fb, 0) == set()
      and GE.shield(t_sg, 0) == set(), (GE.shield(t, 1), GE.shield(t_fb, 0), GE.shield(t_sg, 0)))
GX.GE2_ON = True   # GE2 18.11.

# ---- slower enemies: the old Z13z10 legs, field 3 s and 12 m
SLOW = {"E1.3": (60, -110, 214)}
leg = {}
for on in (True, False):
    GE.GE1_ON = on
    logs = []
    t = tactician(logs)
    a = esc(t, scene(0, SLOW))
    esc(t, scene(3, SLOW))
    n3 = sum("runs 30 m away" in x for x in logs)
    t2 = tactician()
    b = esc(t2, scene(0, SLOW))
    c = esc(t2, scene(1, {"A1.1": (b["to"][0] + 8, b["to"][1], 75), "E1.3": (b["to"][0] + 8, b["to"][1] + 12, 214)}))
    leg[on] = (name(a), n3, c["to"] != b["to"])
GE.GE1_ON = True
check("levies E1.3 (slower) on him: old 'General escapes' leg; a new leg after 3 s (off: 10 s) and 8 m before the "
      "leg end (off: 6 m)", leg[True] == ("General escapes", 2, True) and leg[False] == ("General escapes", 1, False),
      leg)

# ---- 1. worn general: no GN1 fight; a running job ends and he rides off without the stop-and-go legs
SW_GN2 = GR.GN2_ON
# old GN1/SU1 reach, GN2 (owner 21.11.) limits it
GR.GN2_ON = False
duel = {"E1.1": (60, -60, 30)}
w = [name(gg(tactician(), scene(0, duel))), name(gg(tactician(levels={"A1.1": 4}), scene(0, duel)))]
GE.GE1_ON = False
w.append(name(gg(tactician(levels={"A1.1": 4}), scene(0, duel))))
GE.GE1_ON = True
check("duel on E1.1 (30 men): fresh general attacks; at H1 level 4 no GN1 start (switch off: he still attacks)",
      w[0] == w[2] == "General GN1 enemy general" and w[1] != "General GN1 enemy general", w)
end = {}
for on in (True, False):
    GE.GE1_ON = on
    logs = []
    t = tactician(logs)
    a = gg(t, scene(0, {"E1.1": (60, -105, 30)}))
    t.h1.levels["A1.1"] = 4
    b = gg(t, scene(1, {"E1.1": (60, -105, 30)}))
    end[on] = (name(a), name(b), any("ends his strike on E1.1 (the general is worn)" in x for x in logs))
GE.GE1_ON = True
check("GN1 duel on E1.1 running, he is worn: the job ends as before, then he stays in melee with the rider (GE2 18.11.; "
      "switch off: old 30 m leg)",
      end[True] == ("General GN1 enemy general", "General GE2 stays in melee", True)
      and end[False] == ("General GN1 enemy general", "General escapes", True), end)
t = tactician(levels={"A1.1": 4})
st = scene(0, {"E1.1": (60, -60, 30)})
t.observe(st)
o, g, e = {"why": "cav"}, st["by_id"]["A1.1"], st["by_id"]["E1.1"]
cw = GNP.counter_ok(t, st, o, g, e, t.foes(st), t.own(st))
GE.GE1_ON = False
co = GNP.counter_ok(t, st, o, g, e, t.foes(st), t.own(st))
GE.GE1_ON = True
check("F5 turn of the worn general refused (worn: True); switch off: the forecast decides as before",
      GE.worn(t, g) and cw is False and co == FC.decide(t, st, g, e, t.foes(st), t.own(st), who="F5")[0], (cw, co))

# ---- 3. DG1: the general's withdraw goes on at its target while he loses men in contact
def dg1(uid, on, siege=False):
    GE.GE1_ON = on
    tac = tactician()
    if siege:
        tac.siege_def = lambda: True
    logs = []
    com = types.SimpleNamespace(ex=X.Executor(), tac=tac, log=logs.append, _dis_t={}, _dis_n={}, _dis_prev={})
    order = ("move", 0.0, 30.0, "run", 300.0, None)
    sent = []
    for k in range(0, 10):
        z = min(2.5 * k, 22.0)
        us = [dict(unit(uid, 0, z, 75 - 2 * k), general=uid == "A1.1"), unit("E1.1", 0, z - 12, 75)]
        st = {"tick": k, "units": us, "by_id": {u["id"]: u for u in us}, "buildings": {}}
        lines = []
        if k == 0:
            com.ex.last[uid], com.ex.sent[uid] = order, 0
            lines = [X.fmt(uid, order)]
        out = G2.Commander.disengage(com, st, lines)
        sent += [k for l in out if l.startswith("o=%s," % uid)]
    GE.GE1_ON = True
    return [k for k in sent if k >= 4], any("withdraw ended: at its target" in x for x in logs)


dg = [dg1("A1.1", True), dg1("A1.1", False), dg1("A1.3", True), dg1("A1.1", True, siege=True)]
check("DG1: the general within 20 m of his move point, losing men, E1.1 12 m behind: repeats go on; switch off, a "
      "foot unit or a siege: 'at its target' as before", dg[0][0] and not dg[0][1] and dg[1] == ([], True)
      and dg[2] == ([], True) and dg[3] == ([], True), dg)

# ---- 4. GN1 before SU1, forecast joiners, pinned map
B = {"A1.5": (60, -40, 75), "E1.2": (60, -25, 192), "E1.1": (80, -40, 50)}


def order(on, levels=None):
    GE.GE1_ON = on
    t = tactician(levels=levels)
    st = scene(0, B)
    t.observe(st)
    first = GNP.general_group(t, st, st["by_id"]["A1.1"], t.foes(st))
    s = t.su1 = SU.Support()
    s.general = lambda tac, st_, g, foes: {"name": "General SU1 rear strike", "units": ["A1.1"]}
    s._gen_pick = lambda *a: (st["by_id"]["E1.2"], st["by_id"]["A1.5"], "A1.5 flanked")
    st = scene(1, B)
    t.tick = 1
    t.observe(st)
    got = GE.general_group(t, st, st["by_id"]["A1.1"], t.foes(st), True)
    GE.GE1_ON = True
    return name(first), name(got)


od = [order(True), order(False), order(True, {"A1.5": 4})]
check("GN1 2 against 1 running and SU1 wants him: GN1 keeps him; switch off or the covered A1.5 at H1 level 4 "
      "(emergency): SU1 takes him", od[0] == ("General GN1 2 against 1", "General GN1 2 against 1")
      and od[1][1] == od[2][1] == "General SU1 rear strike", od)
GR.GN2_ON = SW_GN2
JOIN = {"A1.6": (60, -40, 75), "E1.1": (80, -40, 75), "A1.1": (60, -100, 75), "A1.5": (40, -60, 75)}


def su1_worn(on, levels, job=None):
    GE.GE1_ON = on
    t = tactician(levels=levels)
    st = scene(0)
    t.observe(st)
    s = t.su1 = SU.Support()
    s.gen = job
    s.general = lambda tac, st_, g, foes: {"name": "General SU1 rear strike", "units": ["A1.1"]}
    got = GE.general_group(t, st, st["by_id"]["A1.1"], t.foes(st), True)
    GE.GE1_ON = True
    return name(got)


sw = [su1_worn(True, {"A1.1": 4}), su1_worn(True, {}), su1_worn(False, {"A1.1": 4}),
      su1_worn(True, {"A1.1": 4}, {"foe": "E1.3", "for": "A1.2", "t0": 0, "d0": 100.0})]
check("fix: a worn general (level 4) gets no SU1 strike; fresh, switch off, or an SU1 job already running (SU1 ends it "
      "by its own worn rule): SU1 is asked", sw[0] != "General SU1 rear strike"
      and sw[1] == sw[2] == sw[3] == "General SU1 rear strike", sw)


def legs(flag, on=True):
    GE.GE1_ON = on
    ex, out = X.Executor(), []
    for k, x in ((1, 0.0), (2, 15.0)):
        st = scene(k, {"A1.1": (0, 0, 75)})
        ex.set_plan({"intent": "t", "groups": [{"name": "General escapes GE1", "units": ["A1.1"], "task": "move",
                                                "to": [x, -100.0], "shape": "free", "run": True, "ge1": flag,
                                                "positions": [{"unit": "A1.1", "x": x, "z": -100.0}]}]}, st)
        out.append([ln for ln in ex.order_lines(st, ex.step(st)) if ln.startswith("o=A1.1,")])
    GE.GE1_ON = True
    return [len(x) for x in out]


lg = [legs(True), legs(False), legs(True, on=False)]
check("fix: two escape legs 15 m apart both reach the game (executor RESEND_MOVE 25 m bypassed); without the ge1 "
      "flag or with the switch off the second leg is filtered as before", lg == [[1, 1], [1, 0], [1, 0]], lg)


def joined(on, levels=None, ammo=0, busy=False):
    GE.GE1_ON = on
    logs = []
    t = tactician(logs, levels)
    if busy:
        t.su1 = SU.Support()
        t.su1.gen = {"foe": "E1.3", "for": "A1.2", "t0": 0, "d0": 100.0}   # an SU1 rear strike elsewhere
    st = scene(0, JOIN, {"A1.5": {"ammo": ammo}}, drop=("E1.2", "E1.3"))
    t.observe(st)
    gn2, GR.GN2_ON = GR.GN2_ON, False   # PT1b 06.12.: E1.1 lies outside the general's GN2 radius here; GE1 joiners only
    FC.decide(t, st, st["by_id"]["A1.6"], st["by_id"]["E1.1"], t.foes(st), t.own(st))
    GE.GE1_ON, GR.GN2_ON = True, gn2
    line = next((x for x in logs if x.startswith("GN1: forecast A1.6 vs E1.1")), "")
    return "(+A1.1 in" in line, "(+A1.5 in" in line


fj = [joined(True), joined(True, {"A1.1": 4}, ammo=5), joined(True, busy=True), joined(False)]
check("forecast: the general and the spent missile rider A1.5 join A1.6's fight on E1.1; not the worn general, not "
      "the general on an SU1 strike, not A1.5 with javelins left (no SK1); switch off: neither",
      fj == [(True, True), (False, False), (False, True), (False, False)], fj)
PIN = {"E1.2": (60, -40, 192), "A1.2": (60, -85, 150)}


def pike(on):
    GE.GE1_ON = on
    logs = []
    t = tactician(logs)
    st = scene(0, PIN)
    t.observe(st)
    t.directives = {"A1.1": ({"action": "attack", "target": "E1.2"}, 45, 0)}
    dg_ = t.directive_groups(st, t.foes(st), set())
    GE.GE1_ON = True
    return bool(dg_), "pk1_pinned" in st, any("refused (not pinned)" in x for x in logs)


pin_map = PP.compute(scene(0, PIN), tactician())
pk = [pike(True), pike(False)]
check("directive A1.1 on the pikes E1.2 that A1.2 pins standing 45 m in front: GE1 publishes the map, the directive "
      "stays; switch off: refused (not pinned) as before", pin_map.get("E1.2") == "A1.2"
      and pk == [(True, True, False), (False, False, True)], (pin_map, pk))

# ---- siege unchanged and switch off
sg = {}
for on in (True, False):
    GE.GE1_ON = on
    logs = []
    t = tactician(logs)
    t.siege_def = lambda: True
    a = esc(t, s0)
    b = esc(t, scene(3, ON))
    sg[on] = (a, b, "ge1" in t.__dict__, [x for x in logs if "GE1" in x])
GE.GE1_ON = True
check("siege defence: general_escape identical with GE1 on and off (old 30 m leg, kept 3 s later), no GE1 memory",
      sg[True] == sg[False] and name(sg[True][0]) == "General escapes" and sg[True][1] == sg[True][0]
      and not sg[True][2], sg)
GE.GE1_ON = False
logs = []
t = tactician(logs, {"A1.1": 4})
off = [name(esc(t, s0)), GE.escape(t, s0, s0["by_id"]["A1.1"], t.foes(s0), [])[1:], GE.help_groups(t, s0, [], set()),
       GE.worn(t, s0["by_id"]["A1.1"]), GE.joiner(t, s0, s0["by_id"]["A1.1"], None), "pk1_pinned" in GE.pins(t, {})]
GE.GE1_ON = True
check("switch off: old escape leg, leg 10 s / 6 m, no help, not worn, no joiner, no pinned map, no tac.ge1, no log",
      off == ["General escapes", (T.GENERAL_ESC_S, 6.0), [], False, False, False] and "ge1" not in t.__dict__
      and not any("GE1" in x for x in logs), off)
logs = []
t = tactician(logs, {"A1.1": 4})
names = []
for k in range(0, 6):
    st = scene(k, {"E1.1": (60, -105 - 8 * k, 75), "A1.1": (60, -120 - 8 * k, 75)})
    t.step(st)
    names.append(sorted(g["name"] for g in t.last_groups if g["name"].startswith(("General escapes GE1", "General GE2",
                                                                                   "Guard general GE1"))))
check("full step with a worn general and E1.1 on him: he stays in melee every tick (GE2 18.11.: defends, no back "
      "turned), no error", all("General GE2 stays in melee" in n for n in names) and not any("error" in x for x in logs),
      (names, [x for x in logs if "error" in x or "GE1" in x]))

GE.GE1_ON, GX.GE2_ON = SWITCH, SWITCH2
print("%d checks, %d failed" % (CHECKS[0], len(fails)))
raise SystemExit(len(fails))
