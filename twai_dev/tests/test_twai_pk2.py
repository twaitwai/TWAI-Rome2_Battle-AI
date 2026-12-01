"""test_twai_pk2.py - PK2: pikes pinned by a free own unit standing in front of them (twai_pikepin.py, hooks in
twai_pikes, twai_cavspear, twai_forecast). Synthetic states (positions in metres, bearing 0 = facing +z), unit types from
the real twai_units.json. Start: python twai_dev/tests/test_twai_pk2.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import copy
import math
import os
import subprocess
import sys

import twai_cavspear as CSP
import twai_forecast as FC
import twai_pikepin as PP
import twai_pikes as PK
import twai_tactics as T

PK.PK1_ON = PP.PK2_ON = True   # the package test pins the switches on
HERE = os.path.dirname(os.path.abspath(__file__))
MOD_CODE = os.path.dirname(os.path.abspath(__import__("twai_paths").__file__))   # runtime code (twai_mod/code)
DB = T.UnitDB(os.path.join(MOD_CODE, "twai_units.json"))
fails = []


def check(name, ok, info=""):
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  " + str(info)))
    if not ok:
        fails.append(name)


TYPES = {"A1.1": ("Rom_General", "cav"), "A1.2": ("Rom_Pedites_Extraordinarii_Early_Allied", "inf"),
         "A1.3": ("Rom_Hastati", "inf"), "A1.4": ("Rom_Hastati", "inf"), "A1.5": ("Rom_Equites", "cav"),
         "E1.1": ("Gre_Royal_Cav", "cav"), "E1.2": ("Gre_Bronze_Shield_Pike", "inf"), "E1.3": ("Gre_Hoplites", "inf"),
         "E1.4": ("Rom_Hastati", "inf")}
POS = {"A1.1": (0, -150, 0), "A1.2": (0, 20, 0), "A1.3": (300, 5, 0), "A1.4": (-300, -20, 0), "A1.5": (-250, -60, 0),
       "E1.1": (0, 450, 180), "E1.2": (0, 100, 180), "E1.3": (200, 100, 180), "E1.4": (-200, 300, 180)}
IDS = ["A1.1", "A1.2", "E1.1", "E1.2", "E1.3"]


def unit(uid, x, z, b, routing=False):
    typ, kind = TYPES[uid]
    return {"id": uid, "side": uid[0], "type": typ, "kind": kind, "x": float(x), "z": float(z), "bearing": b,
            "men": 150, "routing": routing, "moving": False, "visible": True, "ammo": None, "general": uid == "A1.1",
            "width": 40.0, "hidden": False, "under_fire": False, "range": None, "idle": False, "ctl": True,
            "spear": False}


def scene(tick, ids, **mv):
    us = [unit(u, *mv.get(u.replace(".", "_"), POS[u]), routing=u in mv.get("routing", ())) for u in ids]
    return {"tick": tick, "phase": "battle", "units": us, "by_id": {u["id"]: u for u in us}, "buildings": {}}


def tactician(logs, roles=None):
    t = T.Tactician(DB, log=logs.append)
    t.anchor, t.face = (0.0, -60.0), (0.0, 300.0)
    t.plan = {"intent": "x", "posture": "attack", "min_reserve": 0}
    t.roles = roles or {"A1.1": "general", "A1.2": "line1"}
    t.phase, t.phase_since = "engage", 0
    return t


def att(uid, tgt, **kw):
    g = {"name": "Line 1 %s" % uid, "units": [uid], "task": "attack", "target": tgt, "run": True}
    g.update(kw)
    return g


def run(t, ticks, mk, groups):
    out = None
    for k in ticks:
        st = mk(k)
        t.tick = st["tick"]
        t.observe(st)
        gs = copy.deepcopy(groups)
        PK.apply(t, st, gs, t.foes(st))
        out = ({u: g for g in gs for u in g["units"]}, gs, st)
    return out


def state(t, eid="E1.2"):
    return (t.__dict__.get("_pk1") or {}).get("P", {}).get(eid) or {}


HOLD_C = T.CONTACT + PP.PK2_OFF_M   # holder centre distance (47 m)

# --- 1. constants and the hold spot
check("constants: PK2_ON, PK1_PIN_M 25 (owner), hold gap 22 m beyond contact inside the pin gap",
      PP.PK2_ON and PP.PK1_PIN_M == 25.0 and PP.off() == 22.0 < PP.PK1_PIN_M and HOLD_C - T.CONTACT * 1.4 > 0,
      (PP.PK1_PIN_M, PP.off()))
L = []
t = tactician(L)
gof, gs, st = run(t, range(1, 4), lambda k: scene(k, IDS), [att("A1.2", "E1.2")])
g, to = gof["A1.2"], gof["A1.2"].get("to") or [0, 0]
check("lone frontal attack: HOLD, move 47 m (centre) in front facing the pikes, walks, no engage, log 22 m",
      g["task"] == "move" and abs(math.hypot(to[0], to[1] - 100) - HOLD_C) < 1 and not g.get("run")
      and not g.get("engage_within_m") and state(t)["st"] == "HOLD" and any("holds 22 m off" in x for x in L), (g, L))
gof, gs, st = run(t, (4,), lambda k: scene(k, IDS, A1_2=(0, 100 - HOLD_C, 0)), [att("A1.2", "E1.2")])
check("holder at its spot: st[pk1_pinned] = {E1.2: A1.2}, not touching the pikes, executor engage reflex blocked",
      st.get("pk1_pinned") == {"E1.2": "A1.2"} and not T.Tactician.contacts(t, st["by_id"]["A1.2"], [st["by_id"]["E1.2"]])
      and not PK.may_engage(st["by_id"]["A1.2"], st["by_id"]["E1.2"], st), st.get("pk1_pinned"))

# --- 2. no PIN: flanker near, stuck
R = {"A1.1": "general", "A1.2": "line1", "A1.5": "hammer_left"}
IDS2 = IDS + ["A1.5"]
L = []
t = tactician(L, R)
run(t, (1,), lambda k: scene(k, IDS2), [att("A1.2", "E1.2"), {"name": "Hammer left waits", "units": ["A1.5"],
                                                               "task": "move", "to": [-250, -60]}])
seen = []
for k in range(2, 8):
    gof = run(t, (k,), lambda k: scene(k, IDS2, A1_5=(-60, 90, 90), A1_2=(0, 53, 0)), [att("A1.2", "E1.2")])[0]
    seen.append((state(t)["st"], gof["A1.2"]["task"]))
check("flanker near (old 5 s PIN window): A1.2 stays HOLD with a move, never attacks the front",
      all(s == ("HOLD", "move") for s in seen) and state(t).get("f") == "A1.5" and not any(": PIN" in x for x in L),
      seen)
check("note for Claude with a flanker: pins from the front, never fights the front",
      "never fights" in t.notes.get("A1.2", ""), t.notes.get("A1.2"))
L = []
t = tactician(L)
seen = []
for k in range(1, 11):
    gof, gs, st = run(t, (k,), lambda k: scene(k, IDS, A1_2=(0, 64, 0)), [att("A1.2", "E1.2")])
    seen.append((state(t)["st"], gof["A1.2"]["task"], bool(gof["A1.2"].get("run")), "A1.2" in t.pk1_free))
check("pikes press (gap under 15 m for 3 s): BACK, runs, pk1_free, never PIN or an attack",
      seen[-1] == ("BACK", "move", True, True) and all(s[0] in ("HOLD", "BACK") and s[1] == "move" for s in seen), seen)
pk = [x for x in L if x.startswith("PK1: A1.2 on the pikes") or x.startswith("PK2:")]
check("10 ticks of pressing: at most 2 state log lines (no HOLD/BACK flapping)", len(pk) <= 2 and len(pk) >= 1, pk)
gof = run(t, (11, 12), lambda k: scene(k, IDS, A1_2=(0, 100 - HOLD_C, 0)), [att("A1.2", "E1.2")])[0]
back = [x for x in L if x.startswith("PK2: A1.2 holds in front")]
check("gap restored: HOLD again (pins), logged once", state(t)["st"] == "HOLD" and len(back) == 1
      and gof["A1.2"]["task"] == "move", (state(t), back))
gof = run(t, (13,), lambda k: scene(k, IDS, A1_2=(0, 100 - HOLD_C, 0), E1_2=(0, 100, 90)), [att("A1.2", "E1.2")])[0]
check("the pikes turn away: SIDE attack as in PK1", state(t)["st"] == "SIDE" and gof["A1.2"]["task"] == "attack",
      (state(t), gof["A1.2"]))

# --- 3. the pinned map (pure geometry)
t = tactician([])
pin = lambda **mv: PP.compute(scene(1, IDS + ["A1.3", "A1.4", "E1.4"], **mv), t)   # noqa: E731
cases = [("gap 24 m in front", pin(A1_2=(0, 100 - T.CONTACT - 24, 0)).get("E1.2") == "A1.2"),
         ("gap 27 m in front", "E1.2" not in pin(A1_2=(0, 100 - T.CONTACT - 27, 0))),
         ("49 m beside (outside the 60 deg cone)", "E1.2" not in pin(A1_2=(45, 80, 0))),
         ("routing", "E1.2" not in pin(A1_2=(0, 55, 0), routing=("A1.2",))),
         ("busy with another enemy", "E1.2" not in pin(A1_2=(0, 55, 0), E1_4=(0, 35, 180)))]
check("free front pinner only within PK1_PIN_M beyond contact, in the cone, not routing, not in melee elsewhere",
      all(c[1] for c in cases), cases)
sp = pin(A1_3=(220, 100, 270), A1_2=(0, 55, 0))
sp2 = pin(A1_3=(200, 55, 0))
check("spears: hoplites in melee from the side, or faced by a free unit 45 m off, are pinned; cavalry is not",
      sp.get("E1.3") == "A1.3" and sp2.get("E1.3") == "A1.3" and "E1.1" not in pin(A1_2=(0, 410, 0)), (sp, sp2))
both = pin(A1_2=(0, 55, 0), A1_5=(5, 80, 0))
check("foot preferred over a rider as the pinner", both.get("E1.2") == "A1.2", both)

# --- 4. SP2 (and GN1 through CSP.engaged)
st = scene(1, IDS + ["A1.5"], A1_2=(0, 55, 0), A1_5=(-80, 100, 90))
t = tactician([])
CSP.apply(t, st, [], t.foes(st))
P, rider = st["by_id"]["E1.2"], st["by_id"]["A1.5"]
check("SP2 apply publishes st[pk1_pinned] before PK1 runs (same tick)", st.get("pk1_pinned", {}).get("E1.2") == "A1.2",
      st.get("pk1_pinned"))
check("SP2 engaged: pinned pikes count as engaged for another rider, not for the pinner, not for its own group",
      CSP.engaged(P, rider, st) and not CSP.engaged(P, st["by_id"]["A1.2"], st)
      and not CSP.engaged(P, rider, st, {"A1.2"}), st.get("pk1_pinned"))
st0 = dict(st)
st0.pop("pk1_pinned")
check("SP2 engaged without a pinned map: old 35 m rule (holder 45 m off is not melee)", not CSP.engaged(P, rider, st0))

# --- 5. forecast weights
t = tactician([])
st = scene(1, ["A1.1", "A1.2", "A1.5", "E1.2", "E1.3", "E1.4"], A1_5=(-80, 100, 90), A1_2=(0, 55, 0),
           E1_3=(-80, 130, 180), E1_4=(30, 100, 180), A1_1=(40, 120, 0))
t.observe(st)
st["pk1_pinned"] = PP.compute(st, t)
own, u, x = t.own(st), st["by_id"]["A1.5"], st["by_id"]["E1.2"]
w = {f: FC._weight(t, st, u, x, st["by_id"][f], own, st["pk1_pinned"]) for f in ("E1.2", "E1.3", "E1.4")}
check("forecast: pinned pike hit in the side 0.5, busy helper (melee with A1.1) 0.3",
      w["E1.2"] == FC.FC_PIN_HIT_W == 0.5 and w["E1.4"] == FC.FC_BUSY_W == 0.3, w)
st["by_id"]["E1.3"].update(x=60.0, z=105.0)
far = FC._weight(t, st, u, x, st["by_id"]["E1.3"], own, st["pk1_pinned"])
near = FC._weight(t, st, u, x, dict(st["by_id"]["E1.3"], x=-90.0, z=60.0), own, st["pk1_pinned"])
front = FC._weight(t, st, dict(u, x=0.0, z=40.0), x, x, own, st["pk1_pinned"])
check("forecast: far side 0.3, near side 1.0, pinned pike hit from its front 1.0",
      far == FC.FC_FAR_W == 0.3 and near == 1.0 and front == 1.0, (far, near, front))
units = [x, st["by_id"]["E1.4"]]
on = FC._enemy(t, st, u, x, units, own)
PP.PK2_ON = False
off = FC._enemy(t, st, u, x, units, own)
PP.PK2_ON = True
t.siege_def = lambda: True
sg = FC._enemy(t, st, u, x, units, own)
check("forecast enemy sum: weighted on the field; switch off and siege: plain power as before",
      on < off and abs(off - FC.power(t, units)) < 1e-9 and abs(sg - off) < 1e-9, (on, off, sg))
st1 = scene(1, IDS, A1_2=(0, 55, 0))
PP.publish(t, st1)
check("siege: no pinned map is published, pinned() empty", "pk1_pinned" not in st1 and PP.pinned(st1, t) == {})

# --- 6. switch off, robustness
PP.PK2_ON = False
st2 = scene(1, IDS, A1_2=(0, 55, 0))
t2 = tactician([])
PP.publish(t2, st2)
off_ok = "pk1_pinned" not in st2 and PP.pinned(st2, t2) == {} and PP.off() == PK.PK1_OFF_M \
    and not CSP.engaged(st2["by_id"]["E1.2"], st2["by_id"]["A1.1"], dict(st2, pk1_pinned={"E1.2": "A1.2"}))
PP.PK2_ON = True
code = ("import sys, runpy; sys.path.insert(0, %r); import _twaipath; import twai_pikepin as PP; PP.PK2_ON = False; "
        "sys.argv = ['test_twai_pk1.py']; runpy.run_path(%r, run_name='__main__')"
        % (HERE, os.path.join(HERE, "test_twai_pk1.py")))
r = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, cwd=HERE)
last = (r.stdout.strip().splitlines() or ["?"])[-1]
check("switch off: no pinned map, PK1 hold gap 30 m, SP2 rule as before; test_twai_pk1 passes unchanged (%s)" % last,
      off_ok and r.returncode == 0 and last.endswith(" 0 failed"), (off_ok, r.returncode, last))
L = []
t = tactician(L)
bad = scene(1, IDS)
del bad["units"][1]["x"]
errs = PP.pinned(bad, t) == {}
PP.publish(t, bad)
check("never raises: a broken unit gives an empty pinned map and one log line, PK1 apply goes on",
      errs and bad.get("pk1_pinned") == {} and any("PK2: pinned set failed" in x for x in L), L)

if fails:
    print("RESULT pk2: %d FAILED: %s" % (len(fails), "; ".join(fails)))
    raise SystemExit(len(fails))
print("RESULT pk2: OK (0 errors)")
