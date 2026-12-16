"""test_twai_cmd3_solved_1512.py - CMD3 fix 15.12. (game test 20261215_083702, village battle): a request is solved by the
unit's state, and every request gets an answer.
Case: "CMD3: request A1.8 (lost 12 men/10 s, E1.32) missiles right, harm 120 s", 41 offer lines, 4 s later "request A1.8
solved" (the loss window rolled over the burst, 164 to 163 men), nobody came, A1.8 went 163 men -> routing at 08:45:14
-> 30 men. The routing unit would also have been logged "solved".
Fix: twai_cmdboard (switch CMD3S_ON): a request that stops matching the trigger is HELD (board msgs "held", not in
"requests") until the unit is calm (under CMD3_CALM_MEN men lost in CMD3_LOSS_S s) for CMD3_LOSS_S s (attacker gone or
held by own units) or CMD3_SOLVE_S s (alone under the hit); routing or dead = "failed", held over CMD3_HOLD_MAX_S =
"dropped". twai_gencover (switch CMD3G_ALL_ON): every unanswered request older than CMD5_IDLE_S (and every one we took,
until the board solves it) gets helpers: riders offered to the ARB5 rider owner, foot "Help CMD3 <uid>" groups
(not the emergency class of "Guard general").
Scenes: a fake tactician for the board rules, the full Tactician.step for the answer (numbers chosen).
Run the file with the argument "off": every guard fails with the switches off.
Start: python twai_dev\\tests\\test_twai_cmd3_solved_1512.py [off]"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import copy
import os
import sys

import twai_cmdboard as CB
import twai_cmdhelp as CH
import twai_gencover as GC
import twai_tactics as T

SWITCH = "off" not in sys.argv[1:]
OLD = (CB.CMD3S_ON, GC.CMD3G_ALL_ON, CB.CMD3_ON)
CB.CMD3S_ON = GC.CMD3G_ALL_ON = SWITCH
CB.CMD3_ON = True
fails, N = [], [0]
T.H1_ON = False


def check(name, ok, info=""):
    N[0] += 1
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  <- " + str(info)[:300]))
    if not ok:
        fails.append(name)


# ---------------------------------------------------------------- board rules, fake tactician
class DB:
    def get(self, typ):
        return {"speed_run": 5.0}

    def role_of(self, u):
        return "melee_inf"


class Tac:
    def __init__(self):
        self.db, self.anchor, self.logs = DB(), (0.0, 0.0), []

    def alive(self, u):
        return u["men"] > 0 and not u.get("routing")

    def is_general(self, u):
        return bool(u.get("general"))

    def axes(self):
        return (0.0, 1.0), (1.0, 0.0)

    def log(self, s):
        self.logs.append(s)


def U(uid, x, z, men, **kw):
    u = {"id": uid, "side": uid[0], "type": "inf", "kind": "inf", "x": float(x), "z": float(z), "men": men,
         "routing": False, "general": False, "width": None}
    u.update(kw)
    return u


def board(us):
    forms = {f: {"members": [], "units": {}} for f in ("line1", "line2", "reserve", "cavalry", "missiles", "general")}
    for u in us:
        if u["side"] == "A":
            forms["line1"]["members"].append(u["id"])
            forms["line1"]["units"][u["id"]] = {"sector": "right", "men": u["men"], "contact": False, "owner": "line",
                                                "target": None}
    return {"tick": 0, "sectors": {s: {"free_riders": []} for s in ("left", "centre", "right")}, "formations": forms}


def run(t, ticks, mk):
    """mk(tick) -> units; returns the msgs of every tick."""
    out = []
    for k in ticks:
        us = mk(k)
        b = board(us)
        CB.update(t, {"tick": k, "units": us}, b)
        out.append(b.get("msgs") or {})
    return out


def lines(t, word):
    return [l for l in t.logs if l.startswith("CMD3: request") and word in l]


def men_burst(k):
    """A1.8 as in the game: a burst of 12 men in 4 s, then 1 man in 6 s, then 6, 10, 5, 8 men in 5 s steps."""
    seq = {100: 164, 102: 160, 104: 152, 106: 152, 112: 151, 117: 145, 122: 135, 127: 130, 132: 122}
    cur = 164
    for tk in sorted(seq):
        if k >= tk:
            cur = seq[tk]
    return cur


tA = Tac()
msgs = run(tA, range(100, 133), lambda k: [U("A1.8", 0, 0, men_burst(k)), U("E1.32", 0, 20, 200),
                                           U("A1.9", 0, -300, 200)])
rq = [i for i, m in enumerate(msgs) if m["requests"]]
hd = [i for i, m in enumerate(msgs) if m.get("held")]
check("1 defaults: CMD3S_ON and CMD3G_ALL_ON on, held list exists", CB.CMD3S_ON and GC.CMD3G_ALL_ON and
      all("held" in m for m in msgs), msgs[0].keys())
check("2 the burst opens a request (12 men in 10 s)", len(rq) > 0 and msgs[rq[0]]["requests"][0]["unit"] == "A1.8", rq)
check("3 the window rolls over the burst: the request is HELD, not solved (the 4 s case of the game)",
      bool(hd) and not lines(tA, "solved"), (hd, lines(tA, "solved")))
check("4 held request: fields of a request, held True, enemies, the age counts on from the first tick",
      (not hd) or (msgs[hd[0]]["held"][0]["enemies"] == ["E1.32"] and msgs[hd[0]]["held"][0]["held"] is True and
                   msgs[hd[0]]["held"][0]["age"] >= 4 and msgs[hd[0]]["held"][0]["unit"] == "A1.8"), msgs[hd[0]] if hd else 0)
check("5 a held request is no entry of msgs requests (the readers of that list are unchanged)",
      all(not (m["requests"] and m.get("held")) for m in msgs), 0)
check("6 the unit goes on losing: it stays open to the end (never solved)", bool(msgs[-1]["requests"] or msgs[-1].get("held"))
      and not lines(tA, "solved"), msgs[-1])

# routing: failed, not solved
tB = Tac()
msgs = run(tB, range(100, 125), lambda k: [U("A1.8", 0, 0, men_burst(k) if k < 117 else 30, routing=k >= 117),
                                           U("E1.32", 0, 20, 200)])
check("7 the unit routs: 'failed: unit routing', and no 'solved' line", bool(lines(tB, "failed: unit routing")) and
      not lines(tB, "solved"), [l for l in tB.logs if "A1.8 " in l and "request" in l])
check("8 failed once (no repeat per tick)", len(lines(tB, "failed")) <= 1, lines(tB, "failed"))
check("9 after failed, nothing is held", not msgs[-1].get("held") and not msgs[-1]["requests"], msgs[-1])

# dead unit
tC = Tac()
msgs = run(tC, range(100, 112), lambda k: [U("A1.8", 0, 0, men_burst(k) if k < 106 else 0), U("E1.32", 0, 20, 200)])
check("10 a dead unit: 'failed: unit gone'", bool(lines(tC, "failed: unit gone")), tC.logs[-3:])

# attacker gone, calm
tD = Tac()
msgs = run(tD, range(100, 135), lambda k: [U("A1.8", 0, 0, 164 if k < 101 else 150), U("E1.32", 0, 20 if k < 108 else 300, 200)])
sd = lines(tD, "solved")
check("11 the attacker leaves and the unit is calm for CMD3_LOSS_S s: solved ('attacker gone')",
      bool(sd) and "attacker gone" in sd[0], sd)
check("12 calm has to hold CMD3_LOSS_S s first: the solved line names at least that many calm seconds",
      (not sd or int(sd[0].split("calm ")[1].split(" s")[0]) >= CB.CMD3_LOSS_S), sd)

# alone under the hit: needs CMD3_SOLVE_S
tE = Tac()
msgs = run(tE, range(100, 150), lambda k: [U("A1.8", 0, 0, 164 if k < 101 else 150), U("E1.32", 0, 20, 200)])
se = lines(tE, "solved")
check("13 still in contact and alone: solved only after CMD3_SOLVE_S calm ('no longer hit')",
      bool(se) and "no longer hit" in se[0] and int(se[0].split("calm ")[1].split(" s")[0]) >= CB.CMD3_SOLVE_S, se)

# bound by an own unit: CMD3_LOSS_S
tF = Tac()
msgs = run(tF, range(100, 135), lambda k: [U("A1.8", 0, 0, 164 if k < 101 else 150), U("A1.7", 8, 0, 200),
                                           U("E1.32", 0, 20, 200)])
sf = lines(tF, "solved")
check("14 every enemy in contact is also held by another own unit: solved after CMD3_LOSS_S s ('held by own units')",
      bool(sf) and "held by own units" in sf[0], sf)

# dropped after the hold limit
tG = Tac()


def slow(k):
    """a burst, then 1 man per 3 s for ever: never calm (3 men in 10 s), never over the request bar (8)"""
    return [U("A1.8", 0, 0, 164 - 12 * (k >= 101) - (k - 101) // 3 * (k > 101)), U("E1.32", 0, 20, 200)]


msgs = run(tG, range(100, 100 + CB.CMD3_HOLD_MAX_S + 20), slow)
check("15 a request held longer than CMD3_HOLD_MAX_S is dropped, not kept for ever",
      any("request A1.8 dropped after" in l for l in tG.logs), tG.logs[-3:])

# re-trigger during the hold
tH = Tac()
msgs = run(tH, range(100, 130), lambda k: [U("A1.8", 0, 0, men_burst(k) if k < 110 else 140 - 9 * (k - 108)), U("E1.32", 0, 20, 200)])
check("16 a new burst while held: back in requests, not in held (one request)",
      any(m["requests"] and not m.get("held") for m in msgs[10:]), 0)

# switch off: the old rule
tI = Tac()
saveon = CB.CMD3S_ON
CB.CMD3S_ON = False
msgs = run(tI, range(100, 112), lambda k: [U("A1.8", 0, 0, men_burst(k)), U("E1.32", 0, 20 if k < 106 else 400, 200)])
check("17 CMD3S_ON off: the old rule (solved the tick the contact ends, no held)",
      any(l == "CMD3: request A1.8 solved" for l in tI.logs) and not any(m.get("held") for m in msgs), tI.logs[-3:])
CB.CMD3S_ON = saveon

# ---------------------------------------------------------------- the answer: the full Tactician.step
MOD_CODE = os.path.dirname(os.path.abspath(__import__("twai_paths").__file__))
UDB = T.UnitDB(os.path.join(MOD_CODE, "twai_units.json"))
TY = {"A1.1": ("Rom_General", "cav"), "A1.4": ("Rom_Equites", "cav"), "A1.5": ("Rom_Equites", "cav"),
      "A1.6": ("Rom_Principes_Early_Allied", "inf"), "A1.7": ("Rom_Principes_Early_Allied", "inf"),
      "A1.8": ("Rom_Principes_Early_Allied", "inf"), "A1.2": ("Gal_Axewarriors", "inf"),
      "E1.2": ("Gal_Axewarriors", "inf"), "E1.3": ("Gal_Axewarriors", "inf")}
ROLES = {"A1.1": "general", "A1.2": "line1", "A1.8": "line1", "A1.6": "line2", "A1.7": "line2", "A1.4": "hammer_left",
         "A1.5": "hammer_right"}
POS = {"A1.1": (0, -250), "A1.2": (-300, 0), "A1.8": (0, 0), "A1.6": (150, -180), "A1.7": (-150, -180),
       "A1.4": (300, -60), "A1.5": (-250, -80), "E1.2": (0, 10), "E1.3": (10, 0)}
MEN = {"E1.2": 180, "E1.3": 180}


def unit(uid, x, z, men=100):
    typ, kind = TY[uid]
    return {"id": uid, "side": uid[0], "type": typ, "kind": kind, "x": float(x), "z": float(z),
            "bearing": 0.0 if uid[0] == "A" else 180.0, "men": MEN.get(uid, men), "routing": False, "moving": False,
            "visible": True, "ammo": None, "general": uid == "A1.1", "width": None, "hidden": False,
            "under_fire": False, "range": None, "idle": False, "ctl": True, "spear": False}


class H1:
    def score(self, uid):
        return None

    def level(self, uid):
        return None

    def facts(self, uid):
        return {}

    def note(self, uid):
        return ""


def play(ticks=40, pos=None, drop=()):
    logs = []
    t = T.Tactician(UDB, log=logs.append)
    t.anchor, t.face = (0.0, -100.0), (0.0, 300.0)
    t.plan = {"intent": "x", "posture": "attack"}
    t.roles = dict(ROLES)
    t.phase, t.phase_since = "engage", 0
    t.gabil.avail, t.gabil.known = {}, True
    t.h1 = H1()
    t.battle = {"kind": "field", "ai": "attacker"}
    p = {k: v for k, v in dict(POS, **(pos or {})).items() if k not in drop}
    out = []
    for k in range(ticks):
        us = [unit(u, *v, men=(100 - k // 4 if u == "A1.8" else 100)) for u, v in p.items()]
        st = {"tick": k, "phase": "battle", "units": us, "by_id": {u["id"]: u for u in us}, "buildings": {}}
        t.step(st)
        out.append(copy.deepcopy(t.last_groups))
    return t, out, logs


def helps(gs, uid=None):
    return [g for g in gs if g.get("name", "").startswith("Help CMD3") and (uid is None or uid in g["units"])]


t1, g1, l1 = play()
reqs1 = [r for r in (t1.board.get("msgs") or {}).get("requests", [])] + list((t1.board.get("msgs") or {}).get("held", []))
check("18 scene: A1.8 (no general) is hit by two axe units, the board has its request",
      any(r["unit"] == "A1.8" for r in reqs1), (t1.board.get("msgs") or {}).get("requests"))
first = next((k for k, gs in enumerate(g1) if helps(gs)), None)
check("19 the request gets an answer: a 'Help CMD3' foot group on an attacker (the emergency class 'Guard general' is not used)",
      first is not None, [len(helps(gs)) for gs in g1][:25])
check("20 not before the CMD5a idle time (CMD5_IDLE_S) of an unanswered request",
      first is None or first >= CH.CMD5_IDLE_S - 1, first)
check("21 the helper is a line 2 or reserve foot unit, never the request unit", first is None or all(
      u != "A1.8" for g in helps(g1[first]) for u in g["units"]), g1[first] if first is not None else 0)
check("22 the target of the group is one of the attackers", first is None or all(
      g["target"] in ("E1.2", "E1.3") for g in helps(g1[first])), helps(g1[first]) if first is not None else 0)
check("23 one log line 'CMD3 fix: unit A1.8 under attack'", len([l for l in l1 if l.startswith("CMD3 fix: unit A1.8")]) >= 1
      if SWITCH else not any(l.startswith("CMD3 fix: unit") for l in l1), [l for l in l1 if l.startswith("CMD3 fix")][:2])
check("24 no CMD3 error line, no CMD1 error line", not any(("CMD3 fix error" in l or "CMD1 error" in l or "CMD3 error" in l)
                                                           for l in l1), [l for l in l1 if "rror" in l][:2])
t2, g2, l2 = play(pos={"E1.2": (800, 800), "E1.3": (850, 800)})
check("25 no attacker in contact: no request, no Help group", not any(helps(gs) for gs in g2))
CB.CMD3S_ON, GC.CMD3G_ALL_ON, CB.CMD3_ON = OLD
print("%d checks, %d failed" % (N[0], len(fails)))
sys.exit(len(fails))
