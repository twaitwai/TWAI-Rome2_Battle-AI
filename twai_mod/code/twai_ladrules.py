"""twai_ladrules.py - LAD2: the owner's reflex ladder rules on top of LAD1 (rebuild package 9).

Why: ARCHITECTURE_TARGET section 12 (owner answers A2, A2b, F, G, H of 04.12.2026) and CRITIC_2 N5. LAD1 made the
post stage one ladder (twai_ladder.run) and records the plan-time decisions in tac._rx. LAD2 puts the owner's rules
for the reflex pairs into that ladder. Field battles only, and only while the ladder runs (twai_ladder.on(st)):
sieges and LAD1 off run the old chain exactly as before.

Rules (switch LAD2_ON):
F  TP1 has one rule for all: a slower foot unit caught from behind within 20 m turns on its pursuer, also when it is
   a PK1/PK4 pull back (tac.pk1_free) or a PT1 tasked unit (twai_plantask.nr_free). tp1_skip gives TP1 only the
   exemptions it keeps (LAD2_KEEP: RW1 withdrawn, units handed to the game AI). ALN1, EL4 and LH1c releases were
   never exempt in TP1 (NRF1 gave its free set to RP1 only); elephants stay out by TP1's own foot rule.
G  Brace wins only against the front: a WS1b braced block member whose order is the brace attack on its front foe
   counts for TP1 like a holding unit (tp1_braced), so a faster enemy closing from behind within 20 m makes TP1 turn
   it, and the turn holds (TP1 latch) while the brace order comes back each tick.
H  Foot missiles (TP1b): run (MS1, SV1) while the rider is farther than 30 m, turn when he is within 20 m (TP1_TURN_M),
   and keep the current choice in the 20 to 30 m band: a TP1b turn holds until the pursuer is farther than LAD2_RUN_M
   (tp1_keep_m; today T.CONTACT 25 m). Riders keep their own values (Z15b 60 m, executor).
A2b brace vs flank face: WS1b freeze (post) and SW1's fixed face (plan, after FA1) already win over FA1 until the
   impact; LAD2 checks it (post) and logs the pair. CX1 vs ESC1: CX1 decides whether a losing rider leaves, the
   where is F5T1's spear exit (twai_ridertable.spear_exit, ESC1's spear point) and CX1's one exit point away from
   the enemies in contact, their spears and riders; ESC1 never judges a rider with an exit or emergency claim.
   LAD2 reads CX1 with its exact end (twai_cavexit.active) and logs a rider that has both.
A2 a reflex beats Claude's directive only in its own dimension and only while its trigger lasts; a Claude `must`
   does not beat a reflex: TP1 has no directive exemption, PT1 must tasks lose theirs under F, and the TP1 latch
   ends with its pursuer (guards in test_twai_lad2.py).
A2b, E NR1 hold vs PK4 pull (PK5, twai_pikewait): PK4 asks PK5 before a pull; a frontal and winning unit gets no
   pull and stays out of tac.pk1_free, so NR1 keeps it in the melee; post logs it (log only).
N5 the five open pairs keep today's winner (N5_PAIRS, owner questions in Nachtrag_LAD2).
Hooks: twai_turnchaser (_skip, _unit: three calls), twai_ladder.run (post, log only). Log "LAD2:" once per unit and
case. State tac._lad2. Never raises. No import of twai_tactics at module level.
"""
import math
import sys

LAD2_ON = True
LAD2_RUN_M = 30.0                         # owner A2b (H): a foot missile turn holds until the rider is farther
LAD2_KEEP = ("withdrawn", "hands_off")    # TP1 exemptions that stay (RW1 withdraw, units handed to the game AI)
# the ladder pairs LAD2 decides: pair, rule, owner of the decision in the code
PAIRS = (
    ("WS1b/SW1 brace vs FA1 face", "A2b: brace against riders from the front wins until impact",
     "twai_brace.freeze, SW1 fixed face (checked)"),
    ("WS1b brace vs TP1", "G: a faster rider from behind within 20 m makes TP1 turn the unit",
     "twai_turnchaser via tp1_braced"),
    ("MS1 run vs TP1b turn", "H: foot missiles run over 30 m, turn under 20 m, keep the choice between",
     "twai_turnchaser via tp1_keep_m"),
    ("CX1 exit vs ESC1 escape", "A2b: CX1 whether, ESC1 where",
     "twai_cavexit.f5_out, twai_ridertable.spear_exit (checked)"),
    ("PK4 pull, PT1 task vs TP1", "F: TP1 one rule for all", "twai_turnchaser via tp1_skip"),
    ("NR1 hold vs PK4 pull", "A2b, E (PK5): free pikes: PK4 pull; bound in side or rear: wait at the stand-off plus "
     "3 m; turned: flank attack; frontal and winning: NR1 keeps it (no pull)", "twai_pikewait via twai_pikeback.apply"),
)
# CRITIC_2 N5 pairs without an owner answer: today's winner stays (pair, today's winner, why)
N5_PAIRS = (
    ("WS1b brace vs FC3 ring", "WS1b", "a braced block member keeps its brace order, freeze replaces the ring move"),
    ("SW1 wait vs RP1 retarget and executor B8", "SW1", "st['sw1_wait'] gates the executor retarget (SWT.pool); "
                                                       "a waiting halt gives RP1 no attack to repeat"),
    ("ESC1 foot halt facing vs TP1 attack", "ESC1", "the foot faces its pursuer, so TP1 sees no rear pursuer"),
    ("GE6 guard hold vs CX1 and DG1", "GE6 over DG1", "DG1 never repeats a withdraw GE6 held (guardhold.held); "
                                                     "the winner vs CX1 is not verified (today's code order)"),
    ("NR1d phalanx hold vs FA1 face", "NR1d", "FA1 never turns a unit with an enemy within 28 m"),
)


def _mod(name):
    return sys.modules.get(name) or __import__(name)


def on(st):
    """True when the LAD2 rules apply this tick: switch on and the ladder runs (LAD1 on, field battle)."""
    try:
        return bool(LAD2_ON and _mod("twai_ladder").on(st))
    except Exception:  # noqa: BLE001
        return False


def _mem(tac, now):
    m = tac.__dict__.get("_lad2")
    if m is None or (now is not None and m.get("tick") is not None and now < m["tick"]):   # a new battle
        m = tac.__dict__["_lad2"] = {"tick": None, "said": {}, "err": False}
    m["tick"] = now
    return m


def _log(tac, text):
    try:
        tac.log(text)
    except Exception:  # noqa: BLE001
        pass


def _err(tac, where, e):
    try:
        m = _mem(tac, getattr(tac, "tick", None))
        if not m["err"]:
            m["err"] = True
            _log(tac, "LAD2 error: %s %s: %s, today's rule goes on" % (where, type(e).__name__, e))
    except Exception:  # noqa: BLE001
        pass


# ---------------------------------------------------------------- TP1 (F, G, H): called by twai_turnchaser

def tp1_skip(tac, st):
    """F: TP1's exemption set under LAD2 (withdrawn and hands-off only), else None (TP1 builds today's set)."""
    if not on(st):
        return None
    try:
        s = set()
        for name in LAD2_KEEP:
            s |= set(getattr(tac, name, None) or ())
        return s
    except Exception as e:  # noqa: BLE001
        _err(tac, "tp1_skip", e)
        return None


def tp1_braced(tac, st, u, o):
    """G: True when o is the brace attack of a WS1b braced unit on its front foe (TP1 then treats it as holding)."""
    if not on(st) or not o or o[0] != "attack" or len(o) < 2:
        return False
    try:
        foe = _mod("twai_brace").braced(tac, st, u["id"])
        return foe is not None and o[1] == foe
    except Exception as e:  # noqa: BLE001
        _err(tac, "tp1_braced", e)
        return False


def tp1_keep_m(st, missile_foot, default):
    """H: the gap up to which a TP1 turn holds: LAD2_RUN_M for foot missiles under LAD2, else default."""
    return LAD2_RUN_M if missile_foot and on(st) else default


# ---------------------------------------------------------------- plan rows (tac._rx) with CX1's exact end

def rx(tac, uid, now=None):
    """[(src, row, until)] of uid's active plan-time decisions (twai_ladder.active); a CX1 exit counts only while
    its episode runs (twai_cavexit.active), not up to the 30 s upper bound it was noted with."""
    try:
        out = _mod("twai_ladder").active(tac, uid, now)
        if any(s == "CX1" for s, _r, _u in out) and _mod("twai_cavexit").active(tac, uid) is None:
            out = [x for x in out if x[0] != "CX1"]
        return out
    except Exception as e:  # noqa: BLE001
        _err(tac, "rx", e)
        return []


# ---------------------------------------------------------------- post check (twai_ladder.run, log only)

def _d(u, e):
    return math.hypot(float(u["x"]) - float(e["x"]), float(u["z"]) - float(e["z"]))


def _rider(e):
    return e is not None and e.get("kind") == "cav"


def _say(tac, m, uid, case, key, text):
    k = (uid, case)
    if m["said"].get(k) == key:
        return
    m["said"][k] = key
    _log(tac, text)


def post(tac, ex, st, orders):
    """twai_ladder.run after the post rows: names the cases where a LAD2 rule decided (F, G, H) and checks the
    plan pairs (brace vs FA1, CX1 vs ESC1). Changes no order. Never raises."""
    if not on(st) or not orders:
        return orders
    try:
        now = st.get("tick")
        m = _mem(tac, now)
        by = st.get("by_id") or {}
        latch = (tac.__dict__.get("_tp1") or {}).get("latch") or {}
        pk = set(getattr(tac, "pk1_free", None) or ())
        try:
            pt = _mod("twai_plantask").nr_free(tac, st) if latch else set()
        except Exception:  # noqa: BLE001
            pt = set()
        TC = _mod("twai_turnchaser")
        for uid, eid in sorted(latch.items()):
            o, u, e = orders.get(uid), by.get(uid), by.get(eid)
            if u is None or e is None or o != ("attack", eid, "melee"):
                continue
            why = "PK1/PK4 pull back" if uid in pk else "PT1 task" if uid in pt else None
            if why:
                _say(tac, m, uid, "F", eid, "LAD2: %s (%s) caught from behind by %s: TP1 turns it (F, one rule for "
                     "all)" % (uid, why, eid))
            foe = _mod("twai_brace").braced(tac, st, uid)
            if foe is not None and foe != eid:
                _say(tac, m, uid, "G", eid, "LAD2: %s braced against %s turns on %s closing from behind (G, brace "
                     "wins only to the front)" % (uid, foe, eid))
            d = _d(u, e)
            if TC._missile_foot(tac, u) and d > _mod("twai_tactics").CONTACT:
                _say(tac, m, uid, "H", eid, "LAD2: %s keeps its turn on %s (%.0f m, band 20 to %.0f m, H)" % (
                    uid, eid, d, LAD2_RUN_M))
        fa1 = st.get("fa1_face") or {}
        for uid in sorted(fa1):
            f, foe = fa1[uid], _mod("twai_brace").braced(tac, st, uid)
            src = dict((s, r) for s, r, _u in rx(tac, uid, now))
            o = orders.get(uid)
            if foe is not None and _rider(by.get(foe)) and o and o[0] == "halt" and len(o) > 3 and o[3] == f[0]:
                _say(tac, m, uid, "A2b", (foe, f[1], "fa1"), "LAD2: %s brace against rider %s keeps FA1's facing "
                     "to %s from before the brace (owner question)" % (uid, foe, f[1]))
            elif foe is not None and _rider(by.get(foe)):
                _say(tac, m, uid, "A2b", (foe, f[1]), "LAD2: %s brace against rider %s (front) beats FA1 face %s "
                     "until impact (A2b)" % (uid, foe, f[1]))
            elif src.get("SW1") in ("wait", "halt"):
                _say(tac, m, uid, "A2b", ("SW1", f[1]), "LAD2: %s SW1 %s takes the charge, beats FA1 face %s "
                     "(A2b)" % (uid, src["SW1"], f[1]))
        for uid, pid in sorted(_mod("twai_pikewait").stays(tac, now).items()):   # PK5: NR1 vs PK4 (A2b)
            if uid not in pk:
                _say(tac, m, uid, "PK5", pid, "LAD2: %s frontal and winning against the pikes %s: NR1 keeps it, no "
                     "PK4 pull (A2b, PK5)" % (uid, pid))
        CX = _mod("twai_cavexit")
        for uid in sorted((tac.__dict__.get("_rx") or {})):
            src = dict((s, r) for s, r, _u in rx(tac, uid, now))
            ep = CX.active(tac, uid) if "CX1" in src and "ESC1" in src else None
            if ep is not None and ep.get("src") == "CX1":   # a losing exit (f5_out), not an F5, SR1, GN1, SPG1 out
                _say(tac, m, uid, "CX1", src["ESC1"], "LAD2: %s CX1 losing exit runs (whether) while ESC1 noted %s "
                     "(owner check: ESC1 skips exit claims)" % (uid, src["ESC1"]))
    except Exception as e:  # noqa: BLE001
        _err(tac, "post", e)
    return orders
