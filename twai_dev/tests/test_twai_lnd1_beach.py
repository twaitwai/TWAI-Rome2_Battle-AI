"""test_twai_lnd1_beach.py - LND1 fix 14.12. (switch twai_landing.LND1_BEACH_ON, twai_lastm.beach / beached, twai_landing.beach_back).
Owner game test 20261214_005304 battle 2: the game AI planner held the ships ~20 s at ~37 m off the beach, drove them in to ~27 m in the last
seconds and TWAI saw "landed" only 31 to 35 s after the hand-over; the army was pulled all that time. Owner rule 14.12.: a ship that
runs onto the beach cannot leave any more; the army goes back to TWAI at once, but only when EVERY ship with the planner has beached
(owner correction 14.12.: never on the first ship while another one is still with the planner or still sailing in).
Scenes: the hold, the negatives (still, far, not facing, turned away), the beaching tick, two ships, a ship still in its last metre,
a ship that landed first, no slot, switch off. Start: python twai_dev\\tests\\test_twai_lnd1_beach.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
from types import SimpleNamespace

import twai_landing as LND  # noqa: E402
import twai_lastm as LM  # noqa: E402

LND.LND1_PULL_TEST_FILE = "twai_test_pullfree_never.txt"   # the owner's test file in the game folder must not change this test
LND.rb_mode = lambda tac, st: {"mode": "r1", "share": 0.0, "n_foe": 0, "trn": set(), "tick": st.get("tick")}
LND.rb_abort_ids = lambda tac, st, ids: ids   # every drift is a real pull in the pull guard scenes
LND.LND1_BUNDLE_S = 0   # no bundle wait: the scenes hand over by position
LND._his_ships = lambda tac, st: []

fails = []
num = [0]
_part = []


def check(name, ok, info=""):
    """A name starting with '+' is a part: it is folded into the next check without '+' (one counted check per group)."""
    if name.startswith("+"):
        _part.append((name[1:], bool(ok), info))
        return
    bad = [(n, i) for n, o, i in _part if not o]
    _part.clear()
    ok = bool(ok) and not bad
    num[0] += 1
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  " + str(info) + (" parts: %s" % (bad,) if bad else "")))
    if not ok:
        fails.append(name)


def ship(uid, x, z, bearing=180.0):
    return {"id": uid, "x": float(x), "z": float(z), "kind": "ship", "side": "A", "men": 100, "routing": False, "type": "x",
            "visible": True, "bearing": bearing, "moving": True}


def land_unit(uid, x, z):
    return {"id": uid, "x": float(x), "z": float(z), "kind": "inf", "side": "A", "men": 100, "routing": False, "type": "x",
            "visible": True, "bearing": 0.0, "moving": False}


def stt(units, tick):
    return {"tick": tick, "units": units, "by_id": {u["id"]: u for u in units}, "phase": "battle"}


LINE = [(0.0, 0.0), (300.0, 0.0)]          # the beach landing line along x, the sea at z > 0 (water normal (0, 1), facing 180)
MODEL = SimpleNamespace(hint_lines={19: [LINE], 36: []}, walled=False)
U1, U2 = "A1.20", "A1.21"
LANDU = [land_unit("A1.1", 0, -100), land_unit("A1.2", 10, -100)]


def job(off):
    return {"stage": "sail", "t": 0, "q": (100.0, 0.0), "off": off, "land": (100.0, -40.0), "p0": off, "chk": 0, "pc": off, "n": 0,
            "far": 0.0, "up": 0}


def mk():
    lg = []
    t = SimpleNamespace(ship_hand={}, extra_lines=[], line_pass=set(), hands_off=set(), resend_at=0, log=lg.append, ship_join={},
                        hopeless=False, cap=lambda n: True, notes={}, city=MODEL, ship_known=set())
    return t, lg


def run(t, k, pos, only=None):
    """One tick: the ship_handover step of each ship (own_step), then the commander's busy window (busy_run). pos: uid -> (x, z, bearing)."""
    units = [ship(uid, x, z, b) for uid, (x, z, b) in pos.items()] + LANDU
    st = stt(units, k)
    for u in units:
        if u["kind"] == "ship" and u["id"] in t.ship_hand and (only is None or u["id"] in only):
            LND.own_step(t, st, u, t.ship_hand[u["id"]])
    LND.busy_run(t, SimpleNamespace(last={}), st, {})
    return st


MV0 = {}   # moves of each ship at the hand-over (the last metre's own legs); a later move would be a leave order


def scene(uids=(U1, U2), hand_both=True):
    """Fresh scene: the ships sail the last metre and are handed to the planner at tick 22 (x 100 and 130, 30 m off the line)."""
    t, lg = mk()
    xs = {U1: 100.0, U2: 130.0}
    for uid in uids:
        t.ship_hand[uid] = job((xs[uid], 116.0))
        LND.own_start(t, stt([ship(uid, xs[uid], 116.0)], 10), ship(uid, xs[uid], 116.0), t.ship_hand[uid], "is at its turn point")
    run(t, 14, {uid: (xs[uid], 70.0, 180.0) for uid in uids})
    run(t, 22, {uid: (xs[uid], 30.0, 180.0) for uid in uids if hand_both or uid == uids[0]})
    MV0.update({uid: n_moves(t, uid) for uid in uids})
    return t, lg, xs


def P(xs, z1, b1=180.0, z2=None, b2=180.0):
    pos = {U1: (xs[U1], z1, b1)}
    if z2 is not None:
        pos[U2] = (xs[U2], z2, b2)
    return pos


def steps(t, ticks, xs, z1s, z2s=None, b1=180.0, b2=180.0):
    for i, k in enumerate(ticks):
        run(t, k, P(xs, z1s[i], b1, None if z2s is None else z2s[i], b2))


def moves(t, uid):
    return [x for x in t.extra_lines if x.startswith("o=%s,move," % uid)]


def n_moves(t, uid):
    return len(moves(t, uid))


def has(lg, text):
    return [x for x in lg if text in x]


LND.LND1_LAST_ON = True
LND.LND1_BEACH_ON = True

# ---- A. the hold: no beaching, the window is on ----
t, lg, xs = scene()
check("+A1 both ships are with the planner after the last metre (tick 22), the busy window is on",
      set(LND._plan_ships(t)) == {U1, U2} and has(lg, "busy window on"), (LND._plan_ships(t).keys(), lg))
steps(t, range(23, 31), xs, [38 - 0.2 * i for i in range(8)], [38 - 0.1 * i for i in range(8)])
check("A2 the hold (about 38 m off, 0.1 to 0.2 m per tick, facing the line): nobody beaches, window still on, no beaching log",
      not LM.beached(t) and not has(lg, "beaching") and not has(lg, "busy window off"), (LM.beached(t), lg[-3:]))

# ---- B. the negatives: each condition alone is not enough ----
t, lg, xs = scene()
steps(t, (23, 24, 25), xs, [36.0, 34.0, 32.0], b1=90.0)
check("B1 falling and near but looking along the line (90 deg off): no beaching", not LM.beached(t), LM.beached(t))
t, lg, xs = scene()
steps(t, (23, 24, 25), xs, [46.0, 44.0, 42.0])
check("B2 falling and facing but 42 m off (beyond LND1_BEACH_M 35 m): no beaching", not LM.beached(t), LM.beached(t))
t, lg, xs = scene()
steps(t, (23, 24, 25, 26), xs, [38.0, 37.0, 36.0, 35.4])
check("B2b falling fast and facing but every tick still beyond LND1_BEACH_M (35.4 m is outside): no beaching",
      not LM.beached(t) and LND.LND1_BEACH_M == 35.0, (LM.beached(t), LND.LND1_BEACH_M))
t, lg, xs = scene()
steps(t, range(23, 29), xs, [30.0] * 6)
check("B3 near and facing but standing still at 30 m (the rest position, not falling): no beaching", not LM.beached(t), LM.beached(t))
t, lg, xs = scene()
steps(t, (23, 24, 25), xs, [34.4, 34.2, 34.0])
check("B4 near and facing but falling only 0.2 m per tick (0.4 m in total): no beaching", not LM.beached(t), LM.beached(t))
t, lg, xs = scene()
steps(t, (23, 24), xs, [36.0, 34.0])
check("B5 only two ticks of falling (LND1_BEACH_TICKS 3): not yet", not LM.beached(t), LM.beached(t))
t, lg, xs = scene()
steps(t, (23, 24), xs, [36.0, 34.0])
steps(t, (25,), xs, [32.0], b1=90.0)   # it turns away
check("+B6 a ship that turns away on the third tick does not beach", not LM.beached(t), LM.beached(t))
steps(t, (26,), xs, [30.0])   # and looks at the line again, still falling
check("B7 once it faces the line again and the distance keeps falling it beaches (ticks 24 to 26)", LM.beached(t) == {U1}, LM.beached(t))
steps(t, (27, 28), xs, [30.0, 30.0], b1=0.0)
check("B8 beaching is final: a beached ship that turns away or stands still stays beached", LM.beached(t) == {U1}, LM.beached(t))

# ---- C. a single ship: beaching = the army goes back at once ----
t, lg, xs = scene(uids=(U1,))
steps(t, (23, 24), xs, [38.0, 36.0])
check("+C1 before the beaching tick: window on, no hand-back", not has(lg, "beaching") and not has(lg, "busy window off"), lg[-2:])
steps(t, (25,), xs, [34.0])
bl = has(lg, "beaching")
check("+C2 the beaching tick: ONE log line in the owner's format with the seconds since the hand-over (3 s after tick 22)",
      len(bl) == 1 and bl[0] == "LND1 last metre: A1.20 beaching at 34 m, facing 0 deg off 90: the army goes back to TWAI (3 s after the hand-over)", bl)
check("+C3 busy window off in the same tick (no 3 s tail), land units get their normal orders", has(lg, "busy window off"), lg[-3:])
check("+C4 the land orders go out again next tick (resend_at)", t.resend_at == 26, t.resend_at)
check("C5 the ship stays with the game: step planner, hands_off, no move, no release", t.ship_hand[U1]["own"]["step"] == "planner"
      and U1 in t.hands_off and n_moves(t, U1) == MV0[U1] and not has(t.extra_lines, ",release"), (t.ship_hand[U1]["own"], t.extra_lines[-2:]))
t.ship_hand[U1]["own"]["t"] = 25 - LND.LND1_PROBE_PLAN_MAX_S - 5   # the planner timeout would take a ship out that did not land in 90 s
steps(t, (26, 27), xs, [30.0, 30.0])
check("C6 a beached ship is not taken out of the planner by the 90 s timeout", t.ship_hand[U1]["own"]["step"] == "planner" and n_moves(t, U1) == MV0[U1]
      and not has(lg, "did not land"), (t.ship_hand[U1]["own"], lg[-2:]))
st_n = len(lg)
LM.landed(t, stt([land_unit(U1, 100, 0)], 30), U1)
check("C7 the landed flip still logs its seconds after the hand-over, and clears the beaching record",
      has(lg[st_n:], "A1.20 landed 8 s after the hand-over") and U1 not in LM.beached(t), lg[st_n:])

# ---- D. two ships: never on the first beaching ----
t, lg, xs = scene()
steps(t, (23, 24), xs, [38.0, 36.0], [38.0, 38.0])
steps(t, (25,), xs, [34.0], [38.0])
bl = has(lg, "beaching")
check("+D1 ship 1 beaches while ship 2 is still with the planner: it is logged as beached but the army stays (the log says so)",
      LM.beached(t) == {U1} and len(bl) == 1 and "the army stays with the busy window until A1.21 beached too" in bl[0]
      and "the army goes back" not in bl[0], (LM.beached(t), bl))
check("+D2 no hand-back: busy window still on, no resend, ship 2 still unbeached", not has(lg, "busy window off") and t.resend_at != 26
      and LND.beach_back(t, stt(LANDU, 25)) == set(), (lg[-2:], t.resend_at))
steps(t, (26, 27), xs, [32.0, 31.0], [38.0, 38.0])
check("D3 ticks later, ship 2 still holding: the window is still on", not has(lg, "busy window off"), lg[-2:])
s_ = LND.state(t)
s_["drift"] = {"A1.1": 27}
steps(t, (28,), xs, [30.0], [38.0])
pulled = has(lg, "army pulled")
check("D4 the pull guard still works for the ship that has not beached: ship 2 goes back to its water point, ship 1 is never given back",
      len(pulled) == 1 and n_moves(t, U2) > MV0[U2] and n_moves(t, U1) == MV0[U1] and t.ship_hand[U1]["own"]["step"] == "planner"
      and t.ship_hand[U2]["own"]["step"] == "sea", (pulled, t.extra_lines[-3:]))
# ship 2 beaches too
t, lg, xs = scene()
steps(t, (23, 24, 25), xs, [38.0, 36.0, 34.0], [38.0, 38.0, 38.0])
steps(t, (26, 27), xs, [31.0, 30.0], [38.0, 36.0])
steps(t, (28,), xs, [30.0], [33.0])
bl = has(lg, "beaching")
check("+D5 ship 2 beaches (tick 28): now every ship with the planner has beached: ONE hand-back line with its own numbers",
      LM.beached(t) == {U1, U2} and sum("the army goes back to TWAI" in x for x in bl) == 1
      and "A1.21 beaching at 33 m, facing 0 deg off 90: the army goes back to TWAI (6 s after the hand-over)" in bl[-1], bl)
check("+D6 busy window off at once, land orders resent", has(lg, "busy window off") and t.resend_at == 29, (lg[-3:], t.resend_at))
check("D7 both ships stay with the planner (no move, no release)", all(t.ship_hand[x]["own"]["step"] == "planner" for x in (U1, U2))
      and n_moves(t, U1) == MV0[U1] and n_moves(t, U2) == MV0[U2], t.extra_lines[-3:])
LND.state(t)["drift"] = {"A1.1": 29, "A1.2": 29}
steps(t, (29, 30), xs, [30.0, 30.0], [33.0, 33.0])
check("D8 the pull guard is off once every ship has beached: drifting units do not take a beached ship out",
      not has(lg, "army pulled") and all(t.ship_hand[x]["own"]["step"] == "planner" for x in (U1, U2)), lg[-3:])
n_busy = sum("busy window on" in x for x in lg)
check("D9 the window does not reopen while the ships are beached", n_busy == 1, n_busy)

# ---- E. ship 1 still sailing its last metre, or landed first ----
t, lg, xs = scene(hand_both=False)
check("+E1 ship 2 is still in its last metre (step last), ship 1 has the planner", t.ship_hand[U2]["own"]["step"] == "last"
      and t.ship_hand[U1]["own"]["step"] == "planner", (t.ship_hand[U1]["own"], t.ship_hand[U2]["own"]))
steps(t, (23, 24, 25), xs, [38.0, 36.0, 34.0], [100.0, 100.0, 100.0])
check("E2 ship 1 beaches but ship 2 still sails in (rule B's pending list): the army is NOT given back, window on",
      LM.beached(t) == {U1} and not has(lg, "busy window off") and not has(lg, "the army goes back")
      and has(lg, "the army stays with the busy window until A1.21"), lg[-3:])
t, lg, xs = scene()
steps(t, (23, 24, 25), xs, [38.0, 36.0, 34.0], [38.0, 38.0, 38.0])   # ship 1 beaches, ship 2 holds
t.ship_hand[U1].update(stage="land")   # ship 1 flips to a land unit (Tactician.ship_handover)
LM.landed(t, stt(LANDU, 26), U1)
steps(t, (26, 27, 28), xs, [30.0] * 3, [38.0, 36.0, 34.0])
check("E3 ship 1 landed first (gone from the planner set), then ship 2 beaches: that is the last ship, the army goes back",
      has(lg, "A1.21 beaching at 34 m") and has(lg, "the army goes back to TWAI") and has(lg, "busy window off"), lg[-4:])

# ---- F. no slot (no last metre), switch off ----
LND.LND1_LAST_ON = False
t, lg, xs = scene(uids=(U1,))
steps(t, (23, 24, 25, 26), xs, [38.0, 36.0, 34.0, 32.0])
check("F1 a ship without a slot (the last metre did not run: old hand-over) is never judged: no beaching, old behaviour (back only at landed)",
      not LM.beached(t) and not has(lg, "beaching") and t.ship_hand[U1]["own"]["step"] == "planner", lg[-2:])
LND.LND1_LAST_ON = True
LND.LND1_BEACH_ON = False
t, lg, xs = scene()
steps(t, (23, 24, 25, 26, 27), xs, [38.0, 36.0, 34.0, 32.0, 30.0], [38.0, 36.0, 34.0, 32.0, 30.0])
check("+F2 switch off: both ships run in exactly like a beaching, nothing is logged or given back, the busy window stays on",
      not LM.beached(t) and not has(lg, "beaching") and not has(lg, "busy window off") and not LND.beach_back(t, stt(LANDU, 27))
      and t.resend_at != 26, lg[-3:])
check("F3 switch off: no beach record in the state at all", not (LND.state(t).get("lm") or {}).get("beach"), LND.state(t).get("lm", {}).get("beach"))
LND.LND1_BEACH_ON = True

print("RESULT lnd1_beach: %d checks, %d failures" % (num[0], len(fails)))
raise SystemExit(len(fails))
