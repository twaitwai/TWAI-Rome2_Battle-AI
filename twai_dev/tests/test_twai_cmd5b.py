"""test_twai_cmd5b.py - CMD5b (twai_cmdassign.py): the commander assigns help, scenes of Plan_CMD5b.md section 5.
Real Tactician and unit json, the real CMD1 board (twai_command.build) with a hand-set goal, the CMD5a book
(twai_cmdhelp.update) and hand-built writer stores (SU1, H4). The hooks are driven through the writers' own functions
(SU1 _end_why, H4 _run_jobs and choose_foot, CMD6a flank_pool). Line faces +z from the anchor (0, 0).
Start: python twai_dev\tests\test_twai_cmd5b.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import os

import twai_bindfirst as BF
import twai_cmdassign as CA
import twai_cmdhelp as H
import twai_cmdline as CL
import twai_command as CMD
import twai_relief2 as R2
import twai_support as SU
import twai_tactics as T

MOD_CODE = os.path.dirname(os.path.abspath(__import__("twai_paths").__file__))   # runtime code (twai_mod/code)
DB = T.UnitDB(os.path.join(MOD_CODE, "twai_units.json"))
SAVE = (H.CMD5A_ON, CA.CMD5B_ON, CA.CMD5B_REROUTE)
H.CMD5A_ON = CA.CMD5B_ON = True
T.H1_ON = False
fails, N = [], [0]


def check(name, ok, info=""):
    N[0] += 1
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  <- " + str(info)))
    if not ok:
        fails.append(name)


# A1.1 general; A1.2, A1.3 principes line 1; A1.4 Equites (shock); A1.6 Campanian javelin riders; A1.7 principes
# line 2; A1.8, A1.9 principes reserve. E1.2 hoplites in contact with A1.2, E1.3 principes in contact with A1.3,
# E1.4 principes far left.
TYPES = {"A1.1": ("Rom_General", "cav"), "A1.2": ("Rom_Principes_Early_Allied", "inf"),
         "A1.3": ("Rom_Principes_Early_Allied", "inf"), "A1.4": ("Rom_Equites", "cav"),
         "A1.6": ("AOR_9_Campanian_Cav", "cav"), "A1.7": ("Rom_Principes_Early_Allied", "inf"),
         "A1.8": ("Rom_Principes_Early_Allied", "inf"), "A1.9": ("Rom_Principes_Early_Allied", "inf"),
         "E1.2": ("Gre_Hoplites", "inf"), "E1.3": ("Rom_Principes_Early_Allied", "inf"),
         "E1.4": ("Rom_Principes_Early_Allied", "inf")}
MEN = {"A1.1": 60, "A1.2": 150, "A1.3": 150, "A1.4": 100, "A1.6": 100, "A1.7": 150, "A1.8": 150, "A1.9": 150,
       "E1.2": 120, "E1.3": 150, "E1.4": 150}
ROLES = {"A1.1": "general", "A1.2": "line1", "A1.3": "line1", "A1.4": "hammer_left", "A1.6": "hammer_right",
         "A1.7": "line2", "A1.8": "reserve", "A1.9": "reserve"}
BASE = {"A1.1": (0, -150), "A1.2": (-40, 0), "A1.3": (40, 0), "A1.4": (-300, -100), "A1.6": (200, -60),
        "A1.7": (-40, -60), "A1.8": (0, -110), "A1.9": (60, -110), "E1.2": (-40, 20), "E1.3": (40, 22),
        "E1.4": (-400, 200)}
GOAL = {"army": "attack", "main": "right", "why": "x", "sectors": {"left": "hold", "centre": "pin", "right": "break"},
        "formations": {"line2": "support", "cavalry": "wait", "reserve": "wait", "line1": "attack"}}


def unit(uid, x, z, **kw):
    typ, kind = TYPES[uid]
    u = {"id": uid, "side": uid[0], "type": typ, "kind": kind, "x": float(x), "z": float(z),
         "bearing": 0.0 if uid[0] == "A" else 180.0, "men": MEN[uid], "routing": False, "moving": False,
         "visible": True, "ammo": 100.0 if uid == "A1.6" else None, "general": uid == "A1.1",
         "width": None, "hidden": False, "under_fire": False, "range": None, "idle": False, "ctl": True, "spear": False}
    u.update(kw)
    return u


def scene(tick, pos=None, kw=None, drop=()):
    pos, kw = dict(BASE, **(pos or {})), kw or {}
    us = [unit(k, *v, **kw.get(k, {})) for k, v in pos.items() if k not in drop]
    return {"tick": tick, "phase": "battle", "units": us, "by_id": {u["id"]: u for u in us}, "buildings": {}}


class H1:
    def level(self, uid):
        return None


def tactician(logs):
    t = T.Tactician(DB, log=logs.append)
    t.anchor, t.face = (0.0, 0.0), (0.0, 300.0)
    t.plan = {"intent": "x", "posture": "attack", "min_reserve": 1}
    t.roles = dict(ROLES)
    t.phase, t.phase_since, t.step_since = "engage", 0, 0
    t.battle = {"kind": "field", "ai": "attacker"}
    t.init_men = dict(MEN)
    t.h1 = H1()
    t.su1 = SU.Support()
    return t


def tick(t, st, goal=None, lines=None):
    """One board time: CMD1 board, CMD5a book, CMD5b decisions (as twai_command.update does)."""
    t.tick = st["tick"]
    b = CMD.build(t, st)
    b["goal"] = dict(goal or GOAL)
    if lines is not None:
        b["lines"] = lines
    b["msgs"] = {"requests": [], "offers": []}
    t.board = b
    H.update(t, st, b)
    CA.update(t, st, b)
    return b


def logb(logs, word="CMD5b"):
    return [x for x in logs if x.startswith(word)]


# ---- 1. order by V: line 1 first, then urgency
logs = []
t = tactician(logs)
st = scene(10)
tick(t, st)
by = st["by_id"]
sp = [{"u": by["A1.7"], "fl": [], "t_left": 10.0}, {"u": by["A1.2"], "fl": [], "t_left": 10.0}]
o1 = [s["u"]["id"] for s in CA.order(t, st, sp, "SU1")]
sp2 = [{"u": by["A1.2"], "fl": [], "t_left": 20.0}, {"u": by["A1.7"], "fl": [(4.0, by["E1.2"])], "t_left": 30.0}]
o2 = [s["u"]["id"] for s in CA.order(t, st, sp2, "SU1")]
check("1a order: at equal harm the line 1 unit A1.2 goes first (stake 1.5)", o1 == ["A1.2", "A1.7"], o1)
check("1b order: a flanker hit in 4 s (A1.7) goes before line 1 with 20 s left; H4 order_units line 1 first",
      o2 == ["A1.7", "A1.2"] and [u["id"] for u in CA.order_units(t, st, [by["A1.7"], by["A1.2"]], "H4")]
      == ["A1.2", "A1.7"], o2)

# ---- 2. swap: A1.9 stands in the main sector (right, break) near contact: +20 s; the writer takes A1.8 instead
logs = []
t = tactician(logs)
pos2 = {"A1.9": (90, -10), "E1.3": (90, 22), "A1.3": (60, 0)}
st = scene(20, pos2)
b = tick(t, st)
by = st["by_id"]
c9 = CA.lend_cost(t, st, by["A1.9"], by["A1.2"], "H4", 5.0)
c8 = CA.lend_cost(t, st, by["A1.8"], by["A1.2"], "H4", 12.0)
sec9 = CMD.sector_of((90, -10), (0.0, 0.0), (1.0, 0.0), tuple(b["band"]))
check("2a lend_cost: main sector winner A1.9 +20 s (plus reserve 15), A1.8 in the centre reserve 15 only",
      sec9 == "right" and c9 == 35.0 and c8 == 15.0, (sec9, c9, c8, b["sectors"]["right"]))
R2._mem(t)["jobs"]["A1.2"] = {"rel": "A1.8", "foe": "E1.2", "t0": 20, "cav": False}
tick(t, st)
check("2b swap log: A1.8 swaps in for A1.9 to help A1.2 (A1.9 wins the main, +20 s)",
      any("CMD5b: A1.8 swaps in for A1.9 to help A1.2 (A1.9 wins the main, +20 s)" == x for x in logs), logb(logs))

# ---- 3. deny: taking A1.9 out of the right (contact) drops it below 0.9; same sector: no term
logs = []
t = tactician(logs)
pos3 = {"A1.9": (90, 10), "E1.3": (90, 30), "A1.3": (120, 0), "E1.4": (125, 25), "A1.6": (-200, -60)}
st = scene(30, pos3)
b = tick(t, st)
by = st["by_id"]
S = b["sectors"]["right"]
deny = CA.lend_cost(t, st, by["A1.9"], by["A1.2"], "SU1")
same = CA.lend_cost(t, st, by["A1.9"], by["A1.3"], "SU1")
check("3a deny: right ratio %.2f, without A1.9 below 0.9: INF for a request in another sector" % (S["ratio"] or 0),
      deny == CA.INF and S["contact"] > 0, (deny, S))
check("3b no deny inside the own sector (A1.9 helps A1.3 in the right)", same != CA.INF, same)

# ---- 4. re-route: A1.7 on an SU1 loan to A1.3 (E1.3); H4 request A1.2 vs E1.2 unanswered
POS4 = {"E1.3": (300, 22), "A1.3": (300, 0)}


def setup4(logs, tick0=10, now=20, pos=None, h_new=None):
    t = tactician(logs)
    t.su1.jobs["A1.7"] = {"spot": "A1.3", "foe": "E1.3", "kind": "relief", "t0": tick0, "seen": tick0, "rear": False}
    tick(t, scene(tick0, POS4))
    t.su1.tleft = {"A1.3": 30.0}
    st = scene(now, dict(POS4, **(pos or {})))
    mem = R2._mem(t)
    mem["said"].add(("A1.2", "none"))
    return t, st


def ratio_h(t, st, ratio):
    """Harm of A1.2 that gives V_new / V_old = ratio for helper A1.7."""
    by, b = st["by_id"], t.board
    mem = H._members(b)
    v_old = H._value(t, st, b, mem, by["A1.7"], "A1.3", "E1.3", by)
    fit = H._fit(t, st, by["A1.7"], by["E1.2"])
    return H.CMD5_STAKE * min(fit, 2.0) / (ratio * v_old)


logs = []
t, st = setup4(logs)
t.su1.tleft["A1.2"] = ratio_h(t, st, 2.01)
tick(t, st)
rr = (t._cmd5.get("reroute") or {}).get("A1.7")
check("4a re-route at V ratio 2.0 after 10 s: A1.7 to A1.2 for H4, logged",
      rr is not None and rr["to"] == "A1.2" and rr["writer"] == "H4" and rr["old"] == "SU1"
      and any(x.startswith("CMD5b: A1.7 re-routed from A1.3 to A1.2 (V ") for x in logs), (rr, logb(logs)))
logs1 = []
t1, st1 = setup4(logs1)
t1.su1.tleft["A1.2"] = ratio_h(t1, st1, 1.9)
tick(t1, st1)
check("4b no re-route at V ratio 1.9", not (t1._cmd5.get("reroute") or {}), t1._cmd5.get("reroute"))
logs2 = []
t2, st2 = setup4(logs2, pos={"A1.7": (300, 40)})
t2.su1.tleft["A1.2"] = ratio_h(t2, st2, 3.0)
tick(t2, st2)
logs3 = []
t3, st3 = setup4(logs3)
t3.su1.tleft["A1.2"] = ratio_h(t3, st3, 3.0)
t3._bf1 = {"cases": {"E1.3": {"b": "A1.7", "f": [], "e": "E1.3"}}}
keep_bf, BF.BF1_ON = BF.BF1_ON, True
tick(t3, st3)
BF.BF1_ON = keep_bf
check("4c no re-route for a helper touching an enemy (A1.7 next to E1.3)", not (t2._cmd5.get("reroute") or {}),
      logb(logs2))
check("4d no re-route for a core (BF1 binder A1.7)", not (t3._cmd5.get("reroute") or {}), logb(logs3))

# ---- 5. execution: SU1 ends the old job, H4 takes A1.7 for A1.2 (pull), other requests see INF
st5 = scene(21, POS4)
foes5 = t.foes(st5)
why_su1 = t.su1._end_why(t, st5, {e["id"] for e in foes5}, set(), t.su1.jobs["A1.7"], "A1.7", 21)
t.tick = 21
del t.su1.jobs["A1.7"]
c_other = CA.lend_cost(t, st5, st5["by_id"]["A1.7"], st5["by_id"]["A1.3"], "SU1")
pick = R2.choose_foot(t, st5, foes5, R2._mem(t), set(), st5["by_id"]["A1.2"], st5["by_id"]["E1.2"], 21)
check("5a SU1 ends the old job 're-routed by CMD5'; for any other request A1.7 is INF",
      why_su1 == "re-routed by CMD5" and c_other == CA.INF, (why_su1, c_other))
tick(t, st5)
st6 = scene(22, POS4)
t.tick = 22
pick = R2.choose_foot(t, st6, t.foes(st6), R2._mem(t), set(), st6["by_id"]["A1.2"], st6["by_id"]["E1.2"], 22)
check("5b the book rests A1.7 10 s, yet it passes for H4 (rr_pass) and H4 picks it for A1.2 (pull -1000)",
      H._now(t) == 21 and t._cmd5["rest"].get("A1.7", 0) > 22 and pick is not None and pick[1]["id"] == "A1.7"
      and not H.refuse(t, st6, st6["by_id"]["A1.7"], "H4") and H.refuse(t, st6, st6["by_id"]["A1.7"], "SU1"),
      (pick, t._cmd5["rest"]))
mem = R2._mem(t)
mem["jobs"]["A1.3"] = {"rel": "A1.8", "foe": "E1.3", "t0": 12, "cav": False}
t._cmd5["reroute"]["A1.8"] = {"to": "A1.2", "threat": "E1.2", "writer": "SU1", "old": "H4", "t0": 12, "from": "A1.3",
                              "since": 22, "until": 27, "v_new": 1.0, "v_old": 0.1}
R2._run_jobs(t, st6, t.foes(st6), mem, set(), 22, [])
check("5c H4 ends its relief job of A1.8 're-routed by CMD5'",
      "A1.3" not in mem["jobs"] and any("H4: relief of A1.3 by A1.8 ended (re-routed by CMD5)" in x for x in logs),
      [x for x in logs if x.startswith("H4")])

# ---- 6. not twice in 20 s
logs = []
t, st = setup4(logs)
t.su1.tleft["A1.2"] = ratio_h(t, st, 3.0)
tick(t, st)
first = dict(t._cmd5.get("reroute") or {})
t.su1.tleft["A1.2"] = ratio_h(t, scene(30, POS4), 3.0)
tick(t, scene(30, POS4))
check("6a not twice in 20 s: the record lapsed at 25, no new re-route of A1.7 at 30",
      "A1.7" in first and not t._cmd5.get("reroute") and len([x for x in logs if "re-routed from" in x]) == 1,
      (first, logb(logs)))

# ---- 7. a rider goes only to an H4 rear charge, never to an SU1 relief
logs = []
t = tactician(logs)
t.su1.jobs["A1.6"] = {"spot": "A1.3", "foe": "E1.3", "kind": "relief", "t0": 10, "seen": 10, "rear": True}
tick(t, scene(10, POS4))
st = scene(20, POS4)
check("7a rider A1.6: no SU1 relief window (_fit_su1 None)",
      CA._fit_su1(t, st, st["by_id"]["A1.6"], st["by_id"]["E1.2"], 99.0, 20) is None)

# ---- 8. Free flank asks the book
logs = []
t = tactician(logs)
t.su1.jobs["A1.7"] = {"spot": "A1.3", "foe": "E1.3", "kind": "relief", "t0": 10, "seen": 10, "rear": False}
st = scene(12, POS4)
tick(t, st)
check("8a Free flank: the lent A1.7 gets no flank pool, logged",
      CL.flank_pool(t, st, st["by_id"]["A1.7"], [st["by_id"]["E1.4"]], "line2") == []
      and any(x.startswith("CMD5b: Free flank may not take A1.7 (on loan SU1 to A1.3") for x in logs), logb(logs))

# ---- 9. book fields kept for CMD8a
logs = []
t, st = setup4(logs)
t.su1.tleft["A1.2"] = ratio_h(t, st, 3.0)
tick(t, st)
rec = t._cmd5["loans"].get("A1.7") or {}
check("9a book: CMD5a fields kept, rr and v_new added, board loans is the same book",
      {"unit", "from", "task", "to", "threat", "src", "since", "until", "end", "v", "rr", "v_new"} <= set(rec)
      and rec["rr"] == "A1.2" and t.board["loans"] is t._cmd5["loans"], rec)
check("9b reroute record fields (to, threat, writer, since, until = since + 5)",
      {"to", "threat", "writer", "since", "until"} <= set(t._cmd5["reroute"]["A1.7"])
      and t._cmd5["reroute"]["A1.7"]["until"] == t._cmd5["reroute"]["A1.7"]["since"] + 5, t._cmd5["reroute"])

# ---- 10. off, logs, error once
st = scene(20, POS4)
by = st["by_id"]
CA.CMD5B_ON = False
off_ok = (CA.lend_cost(t, st, by["A1.7"], by["A1.2"], "H4") == 0.0 and not CA.rerouted(t, "A1.7", "SU1")
          and not CA.rr_pass(t, "A1.7", "H4") and not CA.flank_refuse(t, st, by["A1.7"]))
sp = [{"u": by["A1.7"], "fl": [], "t_left": 10.0}, {"u": by["A1.2"], "fl": [], "t_left": 10.0}]
off_ok = off_ok and CA.order(t, st, sp, "SU1") is sp
CA.update(t, st, t.board)
check("10a switch off: costs 0, no re-route, order unchanged, no reroute key", off_ok and "reroute" not in t._cmd5)
logs_off = []
t_off, st_off = setup4(logs_off)
t_off.su1.tleft["A1.2"] = ratio_h(t_off, st_off, 3.0)
tick(t_off, st_off)
CA.CMD5B_ON = True
check("10b switch off: no CMD5b line and no re-route in the same scene", not logb(logs_off)
      and "reroute" not in t_off._cmd5, logb(logs_off))
check("10c logs: one re-route line, English, 'CMD5b:' prefix", all(x.startswith("CMD5b: ") for x in logb(logs))
      and len([x for x in logs if "re-routed from" in x]) == 1, logb(logs))
logs = []
t = tactician(logs)
tick(t, scene(10))
bad = [{"u": None}, {"u": None}]
r1 = CA.order(t, scene(10), bad, "SU1")
r2 = CA.order(t, scene(10), bad, "SU1")
check("10d error: input returned, one 'CMD5b error' line", r1 is bad and r2 is bad
      and len([x for x in logs if x.startswith("CMD5b error")]) == 1, logs)

H.CMD5A_ON, CA.CMD5B_ON, CA.CMD5B_REROUTE = SAVE
print("RESULT: %s (%d of %d checks)" % ("OK" if not fails else "FAILED (%d)" % len(fails), N[0] - len(fails), N[0]))
raise SystemExit(len(fails))
