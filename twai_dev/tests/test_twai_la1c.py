"""test_twai_la1c.py - LA1c: the line waits for a bait fighter or a laggard before far runs, PA1 keeps its detour side
(twai_linewait.py). The gate on a Tactician with a synthetic state, PA1's side pick, and the IV3 scene runner (scene 6
on and off, CMD7b off with and without the slinger A1.8 as PA1 blocker, the tie forced right and left, the gate
bypassed; scenes 1 to 5).
Start: python twai_dev\\tests\\test_twai_la1c.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
__import__("twai_cavjob").CMD4_CHESS_ON = False   # scene reason (CMD4 fix, pinned 15.12.): scene 6 relies on the slinger A1.8 standing as the PA1 blocker of A1.4's right side; the book rides A1.8 to the centre wing (v 62, eta 16 s) and A1.7 over, so A1.4's side flips in the 'rule 2 alone' run read 8 instead of at most 2; this check measures PA1 flips of the foot line, not the riders
__import__("twai_cavspear").SP2_FIELD_ON = False   # SP2 fix 15.12. pin: the field spear gate changes the scene 6 off control (the bug picture of LA1C)
import twai_pursuit2 as _P2PIN   # noqa: E402
_P2PIN.PU2_PLAYER_HOPELESS_ON = False   # PU2 fix 14.12.: this file expects riders that chase routers; the gate itself is tested in test_twai_pu2_hopeless.py
import sys

import twai_scene as S   # first: sets a temp TWAI_GAME before the runtime imports
import twai_gamespeed as SPD
import twai_linewait as LW
import twai_pairfront as PRF
import twai_patharound as PA
import twai_tactics as T
import twai_pikewall as PKWG   # noqa: E402
# GT2 29.11.: with PKW1_SLOTWAIT_ON (a waiting wall member steps onto its own slot) the scene 6 fault (the four ran while
# A1.4 fought the bait, 13 PA1 side flips) no longer occurs even with LA1c off, so the off checks cannot show it: pinned off
PKWG.PKW1_SLOTWAIT_ON = False
import twai_slotwidth as WSG   # noqa: E402
# WS1 30.11.: with the DP1 order width in the wall slots the scene 6 fault does not occur with LA1c off either (spread
# 21 s, no PA1 side flip), so the off checks cannot show it: pinned off the same way
WSG.WS1_ON = False
import twai_alone as ALG   # noqa: E402
# ALN1 30.11.: a lone block member in contact at a bad local value walks back to the block; in the scene 6 ablation
# (rule 2 alone, gate bypassed) the lured A1.4 then gets 9 PA1 side flips on its way back: pinned off the same way
ALG.ALN1_ON = False
import twai_bracecharge as BRCG   # noqa: E402
# BR1b 01.12.: while a wall member braces for the bait's charge its neighbours halt and the others stay within 15 m of it
# (owner rule), so the 10 s contact spread of the scene runs no longer holds by design: pinned off the same way
BRCG.BR1B_ON = False
import twai_brace as WS1BG   # noqa: E402
# WS1b 02.12.: a wall member braced against the closing bait keeps its order until melee (no slot move), so the scene 6
# fault does not show with LA1c off either: pinned off the same way
WS1BG.WS1B_ON = False
import twai_blocktarget as BA2CG   # noqa: E402
# BA2c 05.12.: a block member drops a PR1 pair that walks it off the block's front and holds its slot, so the scene 6
# fault does not show with LA1c off either: pinned off the same way
BA2CG.BA2C_ON = False

fails = []


def check(name, ok, info=""):
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  " + str(info)))
    if not ok:
        fails.append(name)


# ---------------------------------------------------------------- the gate on a Tactician
DB = S.DB
LINE_X = (-200.0, -100.0, 0.0, 100.0, 200.0)
PAIRS = {"A1.2": "E1.2", "A1.3": "E1.3", "A1.4": "E1.7", "A1.5": "E1.5", "A1.6": "E1.6"}   # A1.4 goes for the bait
FOUR = ["A1.2", "A1.3", "A1.5", "A1.6"]


def u(uid, typ, kind, x, z, men=200):
    return {"id": uid, "side": uid[0], "type": typ, "kind": kind, "x": float(x), "z": float(z), "bearing": 0.0,
            "men": men, "routing": False, "moving": False, "visible": True, "ammo": 0, "general": False, "width": 60.0,
            "hidden": False, "under_fire": False, "range": 0, "idle": False, "ctl": True, "spear": False}


def state(tick, a14=(0.0, 0.0), bait=(0.0, 49.0), his_z=160.0):
    """Five pikes at z 0 (A1.4 at a14), his spear line at his_z, the bait E1.7 (None: no bait)."""
    own = [u("A1.%d" % (i + 2), "Gre_Bronze_Shield_Pike", "inf", x, 0.0) for i, x in enumerate(LINE_X)]
    own[2]["x"], own[2]["z"] = a14
    foe = [u("E1.%d" % (i + 2), "Car_Libyan_Spears", "inf", x, his_z) for i, x in enumerate(LINE_X)]
    if bait:
        foe.append(u("E1.7", "Car_Infantry", "inf", bait[0], bait[1]))
    units = own + foe
    return {"tick": tick, "units": units, "by_id": {x["id"]: x for x in units}, "phase": "battle"}


def tac(posture="attack"):
    logs = []
    t = T.Tactician(DB, log=logs.append)
    t.plan = {"intent": "x", "posture": posture}
    t.roles = {"A1.%d" % k: "line1" for k in range(2, 7)}
    t.anchor, t.face, t.phase = (0.0, -100.0), (0.0, 100.0), "engage"
    return t, logs


def gate(t, st, pairs, passed=None):
    """One gate call: tac.assign holds the pairs, the step's pairing the passed ones (default all). -> its result."""
    t.assign = {k: (v, st["tick"] - 5) for k, v in pairs.items()}
    a = {k: v for k, v in pairs.items() if passed is None or k in passed}
    return LW.gate(t, st, a, t.foes(st))


t, logs = tac()
r = gate(t, state(100), PAIRS)
check("bait on the way (A1.4 49 m from it, no contact yet, the t=225 case): the four runs to his line 160 m away wait,"
      " A1.4 keeps the bait", r == {"A1.4": "E1.7"}, r)
check("tac.assign keeps every pair (PG1's hysteresis: no target jump when the hold ends)",
      {k: v[0] for k, v in t.assign.items()} == PAIRS, t.assign)
gate(t, state(101), PAIRS)
check("one log line for the hold (not repeated while it lasts)",
      [x for x in logs if x.startswith("LA1c:")] == ["LA1c: A1.2, A1.3, A1.5, A1.6 hold at the line (A1.4 fights E1.7 "
                                                      "short of their pairs)"], logs)
t, logs = tac()
r = gate(t, state(100, bait=(0.0, 10.0)), PAIRS)
check("bait in melee (10 m): the four still wait", r == {"A1.4": "E1.7"}, r)
t, logs = tac()
r1 = gate(t, state(100, bait=(0.0, 20.0), his_z=45.0), PAIRS)
t, logs = tac()
pl = dict(PAIRS, **{"A1.4": "E1.4"})
r2 = gate(t, state(100, bait=None), pl)
t, logs = tac()
sm = state(100)
for e in sm["units"]:
    e["moving"] = e["side"] == "E" and e["id"] != "E1.7"   # his line comes on
r3 = gate(t, sm, PAIRS)
check("no hold: his line 45 m away (pairs within LA1C_WINDOW_M, E1.7 no bait), no bait fight, or his line comes on",
      r1 == PAIRS and r2 == pl and r3 == PAIRS and not logs, (r1, r2, r3, logs))
t, logs = tac()
t.__dict__["_pr1"] = {"frozen": True, "contact": True, "pairs": dict(PAIRS), "order": list(PAIRS)}
r = gate(t, state(100), PAIRS, passed=())
check("PR1 owns the pairing: the held pairs leave PR1's contact pairs too (the PKW1/PHX1 block attack reads them)",
      PRF.contact_pairs(t) == {"A1.4": "E1.7"} and r == {}, (PRF.contact_pairs(t), r))

# laggard: A1.4 is free and paired with his line, but 40 m behind the line front
pl = dict(PAIRS, **{"A1.4": "E1.4"})
t, logs = tac()
r0 = gate(t, state(200, a14=(0.0, -40.0), bait=None), pl)
check("a unit 40 m behind that fought no bait (slow, pushed back) is no laggard: nothing waits", r0 == pl and not logs,
      (r0, logs))
gate(t, state(201, bait=(0.0, 10.0)), PAIRS)   # A1.4 fights the bait
r = gate(t, state(202, a14=(0.0, -40.0), bait=None), pl)
check("the bait fighter came free 40 m behind the front (> LA1C_LAG_M): the four wait, it keeps its run",
      r == {"A1.4": "E1.4"} and logs[-1:] == ["LA1c: A1.2, A1.3, A1.5, A1.6 hold at the line (A1.4 lags)"], (r, logs))
r20 = gate(t, state(203, a14=(0.0, -20.0), bait=None), pl)
r5 = gate(t, state(204, a14=(0.0, -5.0), bait=None), pl)
check("hysteresis: 20 m behind it still lags, within LA1C_LEVEL_M the runs go on (log)",
      r20 == {"A1.4": "E1.4"} and r5 == pl and logs[-1] == "LA1c: the line goes on (nobody waits)", (r20, r5, logs[-1:]))
t, logs = tac()
gate(t, state(299, bait=(0.0, 10.0)), PAIRS)
rs = [gate(t, state(300 + k, a14=(0.0, -40.0), bait=None), pl) for k in range(LW.LA1C_WAIT_S + 1)]
check("a bait fighter that never comes level: the line waits LA1C_WAIT_S game seconds after the bait, then goes on",
      rs[LW.LA1C_WAIT_S - 1] == {"A1.4": "E1.4"} and rs[LW.LA1C_WAIT_S] == pl
      and any(x.startswith("LA1c: the line waited") for x in logs), (rs[-2:], logs[-2:]))
t, logs = tac()
rs = [gate(t, state(400 + k, bait=(0.0, 10.0)), PAIRS) for k in range(LW.LA1C_MAX_S + 2)]
check("a bait fight longer than LA1C_MAX_S: the runs go on and stay on (no new hold while it lasts)",
      rs[LW.LA1C_MAX_S - 1] == {"A1.4": "E1.7"} and rs[LW.LA1C_MAX_S] == PAIRS and rs[-1] == PAIRS, rs[-3:])
t, logs = tac()
rs = []
for k in range(0, LW.LA1C_MAX_S + 16, 8):   # fast-forward: 8 ticks per Python step (SPD1 history)
    s8 = state(500 + k, bait=(0.0, 10.0))
    SPD.update(t, s8)
    rs.append((k, gate(t, s8, PAIRS)))
check("fast-forward, 8 ticks a step: the hold is not reset between steps and ends after LA1C_MAX_S game seconds",
      all((r == {"A1.4": "E1.7"}) == (k < LW.LA1C_MAX_S) for k, r in rs), [(k, len(r)) for k, r in rs])
t, logs = tac(posture="defend")
rd = gate(t, state(100), PAIRS)
t, logs = tac()
sw, LW.LA1C_ON = LW.LA1C_ON, False
ro = gate(t, state(100), PAIRS)
LW.LA1C_ON = sw
check("gates: posture defend and the switch off hold nothing", rd == PAIRS and ro == PAIRS, (rd, ro))


# ---------------------------------------------------------------- PA1's side pick
def sides(lp, lm, fp=True, fm=True):
    return {1.0: ((0.0, 0.0), lp, set(), fp), -1.0: ((0.0, 0.0), lm, set(), fm)}


F, B = PA.PA1_FLIP_M, PA._pick
check("tie (274 m both sides, the scene 6 case): the side toward the own line centre, either way; also with none free",
      LW.pick(sides(274, 274), None, False, -1.0, B) == -1.0 and LW.pick(sides(274, 270), None, False, 1.0, B) == 1.0
      and LW.pick(sides(274, 270, False, False), None, False, 1.0, B) == 1.0)
check("no tie (274 against 290 m), or one side free: PA1's pick (the shorter, the free one) wherever the centre is",
      LW.pick(sides(274, 290), None, False, -1.0, B) == 1.0 and LW.pick(sides(274, 270, False), None, False, 1.0, B) == -1.0)
check("no side free before the time limit: the kept side stays (the old pick took the 188 m one: the 45 s flip)",
      LW.pick(sides(457, 188, False, False), 1.0, False, None, B) == 1.0 and B(sides(457, 188, False, False), 1.0, False) == -1.0)
check("as before: a closed kept side gives way to the free one at once, a free kept side to a free side PA1_FLIP_M "
      "shorter; after the time limit with nothing free: hold",
      LW.pick(sides(457, 188, False, True), 1.0, False, None, B) == -1.0
      and LW.pick(sides(300, 300 - F, True, True), 1.0, False, None, B) == -1.0
      and LW.pick(sides(300, 300 - F + 1, True, True), 1.0, False, None, B) == 1.0
      and LW.pick(sides(300, 200, False, False), 1.0, True, None, B) is None)
sc = {"units": [u("A1.2", "Gre_Hoplites", "inf", -100.0, 0.0), u("A1.3", "Gre_Hoplites", "inf", -60.0, 0.0),
                u("A1.7", "Gre_Royal_Cav", "cav", 900.0, 0.0), u("A1.8", "Gre_Rhodian_Slingers", "ranged", 900.0, 0.0)]}
check("toward: the own melee foot centre left of a mover walking north is +1, right is -1 (cavalry, missiles ignored)",
      LW.toward(sc, "A1.4", (0.0, 0.0), (-1.0, 0.0)) == 1.0 and LW.toward(sc, "A1.4", (-200.0, 0.0), (-1.0, 0.0)) == -1.0)

# ---------------------------------------------------------------- scene runner (IV3)
FLIPS = {}
_route = PA._route


def _count(ex, uu, m, goal, tid, st, foes, move):
    r = _route(ex, uu, m, goal, tid, st, foes, move)
    s = PA._mem(ex)["u"].get(uu["id"])
    if isinstance(r, tuple) and s:
        k, now = (uu["id"], tid), st.get("tick") or 0
        p = FLIPS.get(k)
        if p is not None and p[0] != s["side"] and now - p[1] <= 2:
            FLIPS[uu["id"]] = FLIPS.get(uu["id"], 0) + 1
        FLIPS[k] = (s["side"], now)
    return r


def run(no, flips=False):
    FLIPS.clear()
    PA._route = _count if flips else _route
    try:
        return S.run_scene(no), FLIPS.get("A1.4", 0)
    finally:
        PA._route = _route


class no_blocker:
    """A1.8 (the slinger that closed PA1's right side before CMD7b) is no PA1 blocker."""
    def __enter__(self):
        self.b = PA._blockers
        PA._blockers = lambda ex, st: [b for b in self.b(ex, st) if b["id"] != "A1.8"]

    def __exit__(self, *exc):
        PA._blockers = self.b


class tie_to:
    """PA1 ties go to side sg (+1 left, -1 right of the mover)."""
    def __init__(self, sg):
        self.sg = sg

    def __enter__(self):
        self.t = LW.toward
        LW.toward = lambda st, uid, here, n: self.sg

    def __exit__(self, *exc):
        LW.toward = self.t


def spread(r):
    fc = r["line"]["contact_first"]
    return max(fc.values()) - min(fc.values()) if fc else None


def within(r):
    return spread(r) is not None and spread(r) <= 10 and r["line"]["contact_n"] == "5/5"


on6, f_on = run(6, True)
# RT1 30.11.: the BA1 holder fix (twai_blockattack.BA1_HOLDER_ON) pops A1.4's stale block attack directive when it
# meets the bait, so the scene 6 fault (the four ran while A1.4 fought the bait) no longer occurs with LA1c off (spread
# 3 s, flips 11) nor with the gate bypassed (flips 3): the two ablation runs pin it off; the "on" runs keep it.
# PA2 30.11.: in the fault scene A1.4 (line member) attacks E1.4 straight ahead and PA1 sent it round the bait E1.7 and
# E1.3 (66 side points); PA2 walks it straight (no flip, spread 2 s), so both ablation runs pin PA2 off as well.
HOLDER = S.resolve(["twai_blockattack.BA1_HOLDER_ON", "twai_linedirect.PA2_ON"])
with S.switches_off(S.resolve(["twai_linewait.LA1C_ON"])):
    # The off seed run pins GEN3 and CYC1 off (owner 25.11., general.10 and cavalry.22): the general's repeated rear
    # strikes on the bait bound by A1.4 free A1.4 sooner, which is wanted, but this run shows the old LA1C gap.
    # PA1 fix 09.12. (PA1_DEB_ON: no one-tick side change) takes 5 of the 13 side flips away: pinned off the same way.
    with S.switches_off(S.resolve(["twai_genrear.GEN3_ON", "twai_strikecycle.CYC1_ON", "twai_patharound.PA1_DEB_ON"])
                        + HOLDER):
        off6, f_off = run(6, True)
    off = {n: run(n)[0] for n in (1, 3, 4, 5)}
with S.switches_off(S.resolve(["twai_cmdskirm.CMD7B_ON"])):
    left6 = run(6)[0]          # the slinger A1.8 closes the right side: A1.4 goes left (the run before CMD7b)
    with no_blocker():
        nb6 = run(6)[0]        # ... and with A1.8 no blocker: the tie
with tie_to(-1.0), no_blocker():
    right6 = run(6)[0]
with tie_to(1.0):
    tl6 = run(6)[0]
_gate = LW.gate
LW.gate = lambda tac, st, assign, foes: assign
try:
    with S.switches_off(HOLDER):
        pa6, f_pa = run(6, True)   # rule 2 alone: the gate bypassed (RT1: in the fault scene, BA1 holder fix off)
finally:
    LW.gate = _gate
on2 = run(2)[0]
on = {n: run(n)[0] for n in (1, 3, 4, 5)}
check("scene 6 on: all 5 line units reach contact within 10 s (the LA1 check)", within(on6),
      (spread(on6), on6["line"]["contact_n"]))
check("scene 6 off (LA1C_ON False): the four ran while A1.4 fought the bait (spread >= 40 s, A1.4 last)",
      (spread(off6) or 0) >= 40 and max(off6["line"]["contact_first"].items(), key=lambda kv: kv[1])[0] == "A1.4",
      off6["line"]["contact_first"])
check("scene 6 on, CMD7b off: A1.8 closes the right side (A1.4 left), and A1.8 no PA1 blocker (the tie): within 10 s",
      within(left6) and within(nb6), (spread(left6), spread(nb6)))
check("scene 6 on, the tie forced right (A1.8 no PA1 blocker) and forced left: within 10 s both",
      within(right6) and within(tl6), (spread(right6), spread(tl6)))
check("scene 6: no PA1 side flip of A1.4 on; rule 2 alone (gate bypassed) at most 2 (off: 13, two side points for 45 s)",
      f_on == 0 and f_pa <= 2 and f_off >= 10, (f_on, f_pa, f_off))
check("scene 2 on (the bait without a wait): all 5 within 10 s, no flip storm", within(on2) and not on2["flips"]["storms"],
      (spread(on2), on2["flips"]["storms"]))
check("scenes 1, 3, 4, 5: main contact and contacts unchanged against off",
      all(on[n]["line"]["main_contact"] == off[n]["line"]["main_contact"]
          and on[n]["line"]["contact_n"] == off[n]["line"]["contact_n"] for n in (1, 3, 4, 5)),
      [(on[n]["line"]["main_contact"], off[n]["line"]["main_contact"]) for n in (1, 3, 4, 5)])

print("%d checks failed" % len(fails) if fails else "all checks passed")
sys.exit(len(fails))
