"""twai_ridertable.py - F5T1 (rebuild package 7, R2, CRITIC_1 M2, owner answers A4b and A of 04.12.2026): the rider
melee policy table. One table (ROWS) says when an own F5 rider (shock, melee or javelin cavalry by json role) stays
in a melee and when it leaves. twai_cavcycle._cav (F5) reads the contact rows (contact_out) and twai_cavexit.f5_out
(CX1) reads the rider against rider row (rider_rule). Every row names the code that owns it today and the module
constant that holds its value (value() reads it live, no own numbers).

Owner rules (binding):
- A4b and A (changes CX1): a losing rider against an enemy rider in contact of equal or higher json speed (speed_run,
  both known) stays in, unless own free spears or pikes on our side of him are within CX1_CHARGE_M (owner "about
  100 m"; the CX1 charge distance the owner kept at 100 m); with help there or coming and together winning
  (CX1_HELP_ON, helped()) it stays and fights together, spears near or not. It leaves only when it is faster than
  every enemy rider in contact (CX1's plain faster test). Against foot CX1 runs as today (RX1 way, then exit_to).
  CX1 decides whether, ESC1 decides where (A2b): a rider that leaves because own spears are near rides to ESC1's
  "run to own spears" target behind those spears (spear_exit: twai_cavcycle.spear_point's point, else beside it
  when the straight way passes a unit); exit_to keeps it when the way is clear.
- Night decision 2 and owner A1: the plain F5 contact time (hammer 15 s, MCAV1 stay) ends only F5's own jobs; SP2's
  5 s on spears or pikes is a safety exit (MCAV1 lists it so) and still ends every job. A rider keeps its job when
  it has a live twai_arbclaim claim of another writer at class safety (60) or higher (task 70, Claude directive 80,
  ...; raw class priority, no SIT1 weighting), or when its group is such a job by name (twai_arbiter.owner_of:
  "Claude:", "Plan:", GH2, GE1, ...), CMD4 "Cav group" and CS1 included (A1: safety jobs)
  and JG1 hunts (A1: GH6 brakes them at the class of the job it brakes, safety). CX1's losing exit
  (emergency), SR1, the break score and the early pull out toward own spears are not touched by this row.
Field battles only: twai_arbclaim.field(tac) (st["pa1_field"] is set after F5 in Tactician.step). Switch off, a siege
or an error: OLD, the callers run today's lines. Log "F5T1:" once per rider and episode. State tac._f5t1. Never raises.
Logs: "F5T1: A1.5 stays in its GH2 job (task, prio 70): the F5 contact time ends only F5's own jobs",
"F5T1: A1.5 loses against as fast E1.3 but own spears A1.4 are 60 m away: out (owner A4b)",
"F5T1: A1.5 stays in its CMD4 job (safety, prio 60): the F5 contact time ends only F5's own jobs".
"""
import sys

F5T1_ON = True            # F5T1 (rebuild package 7): False = F5 and CX1 exactly as before
OWN_SRC = ("F5", "CX1", "PIKE1")   # claims and groups twai_cavcycle writes itself: F5's own jobs
A1_SAFETY = ("CMD4", "CS1", "JG1")   # owner A1: CMD4 and CS1 are safety jobs; GH6 brakes JG1 hunts at safety too
OLD = ("old",)            # result: not the table's case, the caller runs today's lines

# (row, today's owner code, what it decides, value constants as (module, name)); in F5's order (twai_cavcycle._cav)
ROWS = (
    ("SR1", "twai_spearring.f5_out", "free enemy spears close in on a rider in melee: out at once",
     (("twai_spearring", "SR1_BREAK_M"), ("twai_spearring", "SR1_ETA_S"))),
    ("CX1", "twai_cavexit.f5_out", "a losing rider gets out (class emergency) unless help wins together",
     (("twai_cavexit", "CX1_HELP_R"), ("twai_cavexit", "CX1_HELP_S"), ("twai_cavexit", "CX1_MAX_S"))),
    ("A4b", "twai_ridertable.rider_rule", "losing against an as fast or faster enemy rider: stays unless own free "
     "spears within this distance and no help that wins together (then out to ESC1's spear target, A2b); leaves "
     "only when faster",
     (("twai_cavexit", "CX1_CHARGE_M"),)),
    ("GN1e", "twai_genplus.f5_leave", "an enemy rider within F5_CAV_NEAR_M on spears or pikes: SP2's 5 s win, out "
     "away from the rider", (("twai_cavspear", "SP2_CONTACT_S"),)),
    ("NOBACK", "twai_cavcycle._cav", "an enemy rider within this distance: stays in the melee, no back turned",
     (("twai_cavcycle", "F5_CAV_NEAR_M"),)),
    ("CAV", "twai_cavcycle.closing_cav", "a free enemy rider closes in: early out behind the own spears",
     (("twai_cavcycle", "F5_CAV_SEE_M"), ("twai_cavcycle", "F5_SPEAR_BACK_M"))),
    ("NIGHT2", "twai_ridertable.held", "the 15 s contact time ends only F5's own jobs (a task, safety or higher "
     "claim or group of another writer keeps the rider; CMD4, CS1 and JG1 groups are safety, owner A1); SP2 not",
     ()),
    ("SP2", "twai_cavspear.spear_out", "contact with spears or pikes: out after this long",
     (("twai_cavspear", "SP2_CONTACT_S"),)),
    ("HAMMER", "twai_cavcycle._cav", "contact: out after this long", (("twai_cavcycle", "F5_CONTACT_S"),)),
    ("MCAV1", "twai_meleecav.holds", "melee cavalry stays while winning (no HAMMER out; a losing one is CX1's)", ()),
    ("BREAK", "twai_cavcycle._cav", "own H1 break score at or above this: out", (("twai_cavcycle", "F5_BREAK"),)),
    ("RX1", "twai_riderexit.f5_exit", "way out: the way in, else a free way", (("twai_riderexit", "RX1_OUT_M"),)),
    ("EXIT", "twai_cavexit.exit_to", "one exit point per episode, around units", (("twai_cavexit", "CX1_OUT_M"),)),
)


def _mod(name):
    return sys.modules.get(name) or __import__(name)


def value(mod, name):
    """The live value of a row constant (module attribute)."""
    return getattr(_mod(mod), name)


def values():
    """{(module, name): live value} of every row constant (test and Nachtrag use)."""
    return {k: value(*k) for r in ROWS for k in r[3]}


def on(tac):
    """F5T1 runs: switch on and a field battle (twai_arbclaim.field)."""
    if not F5T1_ON:
        return False
    try:
        return bool(_mod("twai_arbclaim").field(tac))
    except Exception:  # noqa: BLE001
        return False


def _mem(tac, now):
    m = tac.__dict__.get("_f5t1")
    if m is None or (m.get("tick") is not None and now < m["tick"]):   # a new battle
        m = tac.__dict__["_f5t1"] = {"tick": None, "said": set(), "err": False}
    m["tick"] = now
    return m


def _err(tac, e):
    m = tac.__dict__.get("_f5t1") or {}
    if not m.get("err"):
        m["err"] = True
        try:
            tac.log("F5T1 error: %s: %s (today's F5 and CX1 lines)" % (type(e).__name__, e))
        except Exception:  # noqa: BLE001
            pass


def _say(tac, m, key, text):
    if key not in m["said"]:
        m["said"].add(key)
        tac.log(text)


def _arb5(tac, u, now, src, value, why, label, cls=None, g=None, effects=()):
    """ARB5: native proposal of the rider table (record only, twai_propose; nothing in "off"). Never raises."""
    try:
        _mod("twai_propose").propose(tac, u["id"], "job", value, src, cls=cls, why=why, label=label, group=g,
                                     effects=effects, now=now)
    except Exception:  # noqa: BLE001
        pass


def _p(u):
    return (float(u["x"]), float(u["z"]))


def held(tac, u, now, g=None):
    """Row NIGHT2: {"src", "cls", "prio"} of the job of another writer at class safety or higher that keeps u (its
    live claim first, else its group g by name, owner A1 classes included), else None."""
    A = _mod("twai_arbclaim")
    safety = A.CLASSES["safety"][0]
    c = A.claim_of(tac, u["id"], now) if A.active(tac) else None
    if c and c.get("src") not in OWN_SRC and (c.get("prio") or 0) >= safety:
        return c
    if g is None:
        return None
    own, cls = _mod("twai_arbiter").owner_of(g.get("name"))
    if own in OWN_SRC:
        return None
    prio = A.CLASSES.get(cls, A.OTHER)[0]
    if own in A1_SAFETY and prio < safety:   # owner A1 (JG1 through GH6)
        cls, prio = "safety", safety
    return {"src": own, "cls": cls, "prio": prio} if prio >= safety else None


def contact_out(tac, st, u, near, t0, now, g=None):
    """F5 hook (twai_cavcycle._cav, rider in contact since t0, group g, no earlier out reason): rows SP2 (every
    job), NIGHT2, HAMMER and MCAV1. (why, extra) for an out, None to stay, OLD when F5T1 does not run (switch off,
    siege, error)."""
    if not on(tac):
        return OLD
    try:
        m = _mem(tac, now)
        CSP, CC, MCV = _mod("twai_cavspear"), _mod("twai_cavcycle"), _mod("twai_meleecav")
        if CSP.spear_out(tac, st, u, near, now):   # row SP2: a safety exit (as MCAV1 lists it), every job
            _arb5(tac, u, now, "F5", ("out", "SP2"), "SP2: %d s on spears or pikes" % CSP.SP2_CONTACT_S, "F5 out",
                  effects=("_f5.out", "tac.notes", "tac.arb"))   # ARB5 (record only)
            return "time", "%d s in contact with spears or pikes" % CSP.SP2_CONTACT_S
        if now - t0 < CC.F5_CONTACT_S:
            return None
        c = held(tac, u, now, g)
        if c is not None:   # night decision 2: the plain hammer time ends only F5's own jobs
            _say(tac, m, (u["id"], "held", c.get("src"), t0), "F5T1: %s stays in its %s job (%s, prio %d): the F5 "
                 "contact time ends only F5's own jobs" % (u["id"], c.get("src"), c.get("cls"), c.get("prio") or 0))
            _arb5(tac, u, now, c.get("src"), ("keep", (g or {}).get("name")), "NIGHT2: the contact time ends only F5's "
                  "own jobs", "keep %s job" % c.get("src"), cls=c.get("cls"), g=g, effects=("_f5t1.said",))   # ARB5
            return None
        if not MCV.holds(tac, u, near, now - t0, t0):   # rows HAMMER and MCAV1
            _arb5(tac, u, now, "F5", ("out", "HAMMER"), "HAMMER: %d s in contact" % (now - t0), "F5 out",
                  effects=("_f5.out", "tac.notes", "tac.arb"))   # ARB5 (record only)
            return "time", "%d s in contact" % (now - t0)
        return None
    except Exception as e:  # noqa: BLE001
        _err(tac, e)
        return OLD


def spears_near(tac, st, u, foes, e=None):
    """Row A4b: (distance, unit) of the nearest own free spear or pike unit within CX1_CHARGE_M of u, else None.
    Free as in F5's spear_point: not in contact with an enemy. With the enemy rider e: only spears on our side of it
    (not farther from u than from e; spears behind him give no cover)."""
    T, NR, CX = _mod("twai_tactics"), _mod("twai_noretreat"), _mod("twai_cavexit")
    r = float(CX.CX1_CHARGE_M)
    best = None
    for x in tac.own(st):
        if x["id"] == u["id"] or x.get("routing") or (x.get("men") or 0) <= 0:
            continue
        if not T.is_spear(tac.db.get(x["type"]) or {}, CX._role(tac, x)) or NR.touching(x, foes):
            continue
        d = T.dist(_p(x), _p(u))
        if e is not None and d > T.dist(_p(x), _p(e)):
            continue
        if d <= r and (best is None or d < best[0]):
            best = (d, x)
    return best


def spear_exit(tac, st, u, e, h):
    """Row A4b, where (owner A2b, ESC1): the point twai_cavcycle.spear_point gives for the spears h and the enemy
    rider e (F5_SPEAR_BACK_M behind h, seen from e), else beside it (half widths and CX1_PAD_M twice plus
    CX1_UNIT_R to the side) when the straight way passes a unit; all blocked: the point behind h."""
    T, CX, CC = _mod("twai_tactics"), _mod("twai_cavexit"), _mod("twai_cavcycle")
    back = T.norm(h["x"] - e["x"], h["z"] - e["z"])
    if back == (0.0, 0.0):
        back = T.norm(-tac.axes()[0][0], -tac.axes()[0][1])
    base = T.add(_p(h), back, CC.F5_SPEAR_BACK_M)
    side = (-back[1], back[0])
    w = 2.0 * (CX._half(h) + CX.CX1_PAD_M) + CX.CX1_UNIT_R
    bl = CX._blockers(st, u)
    for c in (base, T.add(base, side, w), T.add(base, side, -w)):
        c = CX._clamp(tac, c)
        if CX.first_block(_p(u), c, bl) is None:
            return c
    return CX._clamp(tac, base)


def rider_rule(tac, st, u, near, foes, own, now):
    """CX1 hook (twai_cavexit.f5_out, a losing rider in contact): row A4b. ("stay", reason, enemy id), ("out",
    reason, enemy id, exit point toward the spears), or OLD (switch off, siege, error, unknown own speed, no enemy
    rider in contact as fast as u: today's CX1 path with its plain faster test, wavering and help rules)."""
    if not on(tac):
        return OLD
    try:
        NR, T, CX = _mod("twai_noretreat"), _mod("twai_tactics"), _mod("twai_cavexit")
        su = NR.speed(tac, u)
        if su is None:
            return OLD
        riders = []
        for e in near:
            if T.is_cav(CX._role(tac, e)):
                se = NR.speed(tac, e)
                if se is not None and se >= su:
                    riders.append((se, e))
        if not riders:   # foot only, or faster than every rider in contact: CX1 as today
            return OLD
        se, e = max(riders, key=lambda r: r[0])
        how = "%s is %s (%.1f vs %.1f m/s)" % (e["id"], "faster" if se > su else "as fast", se, su)
        sp = spears_near(tac, st, u, foes, e)
        if sp is None:
            r = "stay", "%s, no own spears within %.0f m" % (how, float(CX.CX1_CHARGE_M)), e["id"]
            _arb5(tac, u, now, "CX1", ("attack", e["id"], "melee"), "A4b: " + r[1],
                  "CX1 stays in melee with %s" % e["id"])
            return r   # ARB5: the stay recorded above (record only)
        wav = (_mod("twai_spearsongen")._level(tac, u["id"]) or 0) >= getattr(_mod("twai_spearring"),
                                                                               "SR1_WAVER_LEVEL", 4)
        hp = None if wav else CX.helped(tac, st, u, near, foes, own, now)   # owner A: help that wins: fight together
        if hp is not None:
            r = "stay", "%s, help %s, together ratio %.1f" % (how, "+".join(hp[1]), hp[0]), e["id"]
            _arb5(tac, u, now, "CX1", ("attack", e["id"], "melee"), "A4b: " + r[1],
                  "CX1 stays in melee with %s" % e["id"])
            return r   # ARB5: the stay recorded above (record only)
        m = _mem(tac, now)
        _say(tac, m, (u["id"], "out", e["id"], now // 30), "F5T1: %s loses against %s %s but own spears %s are "
             "%.0f m away: out (owner A4b)" % (u["id"], "faster" if se > su else "as fast", e["id"], sp[1]["id"],
                                             sp[0]))
        to = spear_exit(tac, st, u, e, sp[1])
        r = "out", "own spears %s %.0f m away" % (sp[1]["id"], sp[0]), e["id"], to
        _arb5(tac, u, now, "CX1", ("move", to[0], to[1]), "A4b: " + r[1], "CX1 exit",
              effects=("_cx1", "_f5.out", "tac.notes", "tac.arb"))   # ARB5 (record only)
        return r
    except Exception as e:  # noqa: BLE001
        _err(tac, e)
        return OLD
