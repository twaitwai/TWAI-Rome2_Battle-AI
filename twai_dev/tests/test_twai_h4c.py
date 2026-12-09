"""test_twai_h4c.py - H4c fix 06.12.: a live H4 relief (a CMD5 loan) holds its reliever (twai_reliefhold.py, switch
H4C_ON; hooks in twai_relief2, twai_cmdhelp, twai_spearwait, twai_wingguard, twai_noretreat).
Game test 20261206_000910, battle 1 (defence): the only line 2 unit A1.8 (225 spears) never relieved anyone in time.
H4 chose it for the losing hoplites A1.6 against E1.7 at 00:19:37; SP3b took it the same tick as a wing guard, SW1
halted it at 00:19:53 for the general rider E1.1 still 77 m away and walking, LR1's directive "A1.8 attack E1.7" (the
same relief) ended the H4 job at 00:20:02 and the loan, NR1c froze the march at 00:20:12 (E1.1 29 m, slowly closing).
Replay-like synthetic scenes (metres, line faces +z, right is +x). Section G runs the real Commander over a SceneSim
(the hand-over chain: H4 job, a walking rider, the LR1 directive), with a control run H4C_ON off (today's fault).
Start: python twai_dev\\tests\\test_twai_h4c.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import math
import os

import twai_scene as S   # sets TWAI_GAME to a fresh temp folder before any runtime import

S.ensure_hashseed()

import twai_cmdhelp as CMDH  # noqa: E402
import twai_cmdroute as CR  # noqa: E402
import twai_exec as X  # noqa: E402
import twai_general2 as G2  # noqa: E402
import twai_genfind as GF  # noqa: E402
import twai_genrescue2 as R5  # noqa: E402
import twai_line2help as L2H  # noqa: E402
import twai_noretreat as NR  # noqa: E402
import twai_relief2 as R2  # noqa: E402
import twai_reliefhold as RH  # noqa: E402
import twai_spearwait as SW  # noqa: E402
import twai_tactics as T  # noqa: E402

MOD_CODE = os.path.dirname(os.path.abspath(__import__("twai_paths").__file__))   # runtime code (twai_mod/code)
DB = T.UnitDB(os.path.join(MOD_CODE, "twai_units.json"))
HOP, SPEAR, SWORD, RIDER = ("AOR_9_lucanian_hoplites", "AOR_10_Greek_Colonist_Levies", "Gal_Shortswordsmen",
                            "Car_General")   # A1.6 hoplites, A1.8 plain spears (colonist levies), his general E1.1
fails = []
N = [0]


def check(name, ok, info=""):
    N[0] += 1
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  <- " + str(info)))
    if not ok:
        fails.append(name)


def with_switch(mod, name, value, fn):
    old = getattr(mod, name)
    setattr(mod, name, value)
    try:
        return fn()
    finally:
        setattr(mod, name, old)


TYPES = {"A1.1": "Rom_General", "A1.2": HOP, "A1.6": HOP, "A1.8": SPEAR, "E1.7": SWORD, "E1.1": RIDER}
ROLES = {"A1.1": "general", "A1.2": "line1", "A1.6": "line1", "A1.8": "line2"}
A16, E17, A18 = (0.0, -40.0), (0.0, -26.0), (56.0, -66.0)   # A1.8 62 m from A1.6, E1.7 in contact with A1.6
WEST = 270.0   # bearing of a rider that walks at A1.8 from the east


def unit(uid, x, z, men=150, routing=False, moving=False, bearing=None):
    typ = TYPES[uid]
    kind = "cav" if T.is_cav(DB.role_of({"type": typ})) else "inf"
    return {"id": uid, "side": uid[0], "type": typ, "kind": kind, "x": float(x), "z": float(z),
            "bearing": bearing if bearing is not None else (0.0 if uid[0] == "A" else 180.0), "men": men,
            "routing": routing, "moving": moving, "visible": True, "ammo": None, "general": uid == "A1.1",
            "width": 40.0, "hidden": False, "under_fire": False, "range": None, "idle": False, "ctl": True,
            "spear": False, "alt": None, "ability": None}


def scene(tick, e11, routing=()):
    """A1.6 in melee with E1.7, A1.8 (line 2) 62 m behind it on the right, his general E1.1 at e11 (walking at A1.8)."""
    us = [unit("A1.1", 20, -250, 75), unit("A1.2", -60, -40), unit("A1.6", *A16, men=130), unit("E1.7", *E17),
          unit("A1.8", *A18, men=225, routing="A1.8" in routing), unit("E1.1", *e11, men=75, moving=True, bearing=WEST)]
    return {"tick": tick, "phase": "battle", "units": us, "by_id": {u["id"]: u for u in us}, "buildings": {}}


def rider_at(dist, tick, now):
    """E1.1 east of A1.8, dist m away at now, walking (2 m/s) or charging (v m/s) at it: position at tick."""
    d, v = dist
    return (A18[0] + d + v * (now - tick), A18[1])


class H1:
    def score(self, uid):
        return None

    def level(self, uid):
        return None

    def facts(self, uid):
        return {}

    def note(self, uid):
        return ""


def tactician(logs):
    t = T.Tactician(DB, log=logs.append)
    t.battle = {"kind": "field", "ai": "defender"}
    t.anchor, t.face, t.front_ref = (0.0, -60.0), (0.0, 300.0), None
    t.plan = {"intent": "x", "posture": "defend"}
    t.roles = dict(ROLES)
    t.phase, t.phase_since = "engage", 0
    t.gabil.avail, t.gabil.known = {}, True
    t.h1 = H1()
    t.init_men = {"A1.1": 75, "A1.2": 150, "A1.6": 230, "A1.8": 225, "E1.7": 150, "E1.1": 75}
    return t


REL = {"name": "Relief A1.8", "units": ["A1.8"], "task": "attack", "target": "E1.7", "run": True,
       "on_target_lost": "nearest"}


def setup(dist=(77.0, 2.0), now=441, routing=()):
    """Tactician after 5 observed ticks (E1.1 walks at A1.8), the live H4 job A1.6 -> A1.8 against E1.7 (t0 425) and the
    CMD5 book with its loan (00:19:37 in the game). (tac, logs, st)."""
    logs = []
    t = None
    for k in range(now - 5, now + 1):
        st = scene(k, rider_at(dist, k, now), routing if k == now else ())
        t = t or tactician(logs)
        t.observe(st)
    R2._mem(t)["jobs"]["A1.6"] = {"rel": "A1.8", "foe": "E1.7", "t0": 425, "cav": False}
    m5 = CMDH._mem(t, now)
    m5["tick"] = now
    return t, logs, st


def foes(st):
    return [u for u in st["units"] if u["side"] == "E"]


def own(st):
    return [u for u in st["units"] if u["side"] == "A"]


print("--- A. the ask: the CMD5 loan book, the relief group, the emergencies")
t, lg, st = setup()
u8 = st["by_id"]["A1.8"]
check("A1: loan() reads the live H4 loan from the CMD5 book: A1.8 lent to A1.6 against E1.7",
      RH.loan(t, "A1.8") == ("A1.6", "E1.7") and RH.loan(t, "A1.6") is None, RH.loan(t, "A1.8"))
got = RH.holds(t, u8, "SW1", own(st), foes(st), g=REL, now=441)
check("A2: E1.1 77 m away and walking (2 m/s): the reliever holds; log 'H4c: A1.8 stays on its relief of A1.6 (SW1 "
      "take refused: loan)'", got == "A1.6" and "H4c: A1.8 stays on its relief of A1.6 (SW1 take refused: loan)" in lg,
      (got, lg))
t2, lg2, st2 = setup(dist=(60.0, 9.0))
ids = RH.relief_ids(st2["by_id"]["A1.6"], "E1.7", foes(st2))
why = RH.emergency(t2, st2["by_id"]["A1.8"], own(st2), foes(st2), ids, 441)
check("A3: E1.1 charges at A1.8 (60 m at 9 m/s, at it in 7 s): an emergency, no hold ('%s')" % why,
      why is not None and why.startswith("E1.1 charges it")
      and RH.holds(t2, st2["by_id"]["A1.8"], "SW1", own(st2), foes(st2), g=REL, now=441) is None, why)
t3, lg3, st3 = setup(routing=("A1.8",))
other = dict(REL, target="E1.1")
check("A4: no hold when the reliever routs, or when its group is no relief (an attack on E1.1), or the CMD5 loan "
      "ended", RH.holds(t3, st3["by_id"]["A1.8"], "SW1", own(st3), foes(st3), g=REL, now=441) is None
      and RH.holds(t, u8, "SW1", own(st), foes(st), g=other, now=441) is None
      and with_switch(CMDH, "CMD5A_ON", False, lambda: RH.holds(t, u8, "SW1", own(st), foes(st), g=REL, now=441))
      is None)
lg.clear()
check("A5: switch off: no hold, no log (today)", with_switch(RH, "H4C_ON", False, lambda: RH.holds(
    t, u8, "SW1", own(st), foes(st), g=REL, now=460)) is None and not lg, lg)


print("--- B. SW1: no standing brace against a rider still 77 m away")


def sw1(dist, on=True):
    t, lg, st = setup(dist=dist)
    gs = [dict(REL)]

    def go():
        SW.apply(t, st, gs, foes(st))
        return next(g for g in gs if "A1.8" in g["units"])
    g = go() if on else with_switch(RH, "H4C_ON", False, go)
    return g, lg, st


g, lg, st = sw1((77.0, 2.0))
check("B1: switch on: A1.8 keeps 'Relief A1.8' (attack E1.7), no SW1 brace, the H4c line, E1.1 stays gated for the "
      "executor", g["name"] == "Relief A1.8" and not any(l.startswith("SW1: A1.8 takes the charge") for l in lg)
      and any(l.startswith("H4c: A1.8 stays on its relief of A1.6 (SW1") for l in lg)
      and "E1.1" in (st.get("sw1_wait") or {}).get("A1.8", ()), (g, lg, st.get("sw1_wait")))
g, lg, st = sw1((77.0, 2.0), on=False)
check("B2 control: switch off: 'SW1: A1.8 takes the charge of E1.1 standing (cavalry, 77 m)' (the 00:19:53 fault)",
      g["name"] == "SW1 A1.8 takes the charge" and any(l.startswith("SW1: A1.8 takes the charge of E1.1 standing")
                                                       for l in lg), (g, lg))
g, lg, st = sw1((60.0, 9.0))
check("B3: switch on, E1.1 charges at it (at it in 7 s): the brace stays (the emergency)",
      g["name"] == "SW1 A1.8 takes the charge", (g, lg))


print("--- C. SP3b: the wing guard does not take the reliever")


def sp3b(on=True):
    t, lg, st = setup()
    gs = [dict(REL)]

    def go():
        R5.wing_guards(t, st, gs, foes(st), set())
        return next(g for g in gs if "A1.8" in g["units"])
    return (go() if on else with_switch(RH, "H4C_ON", False, go)), lg


g, lg = sp3b()
check("C1: switch on: A1.8 stays in 'Relief A1.8', no 'SP3b: A1.8 guards', the H4c SP3b line",
      g["name"] == "Relief A1.8" and not any(l.startswith("SP3b: A1.8 guards") for l in lg)
      and any(l.startswith("H4c: A1.8 stays on its relief of A1.6 (SP3b") for l in lg), (g, lg))
g, lg = sp3b(on=False)
check("C2 control: switch off: SP3b takes A1.8 as the right end guard facing E1.1 (the 00:19:37 take)",
      g["name"].startswith("Spear guard SP3b A1.8") and any(l.startswith("SP3b: A1.8 guards the right end") for l in lg),
      (g, lg))


print("--- D. NR1c: no chase hold on the relief march (E1.1 29 m behind it, slowly closing)")


def nr1c(dist, on=True):
    t, lg, st = setup(dist=dist)
    t.last_groups = [dict(REL)]
    o = ("move", E17[0], E17[1], "run", None)   # PA1: the relief attack walks round A1.10 as a move (00:20:12)

    def go():
        return NR.chase_hold(t, X.Executor(), NR._mem(t), st["by_id"]["A1.8"], o, own(st), foes(st), st["tick"])
    return (go() if on else with_switch(RH, "H4C_ON", False, go)), lg


h, lg = nr1c((29.0, 2.4))
check("D1: switch on: the march goes on (no hold), the H4c NR1c line", h is None and any(
    l.startswith("H4c: A1.8 stays on its relief of A1.6 (NR1c") for l in lg) and not any(
    l.startswith("NR1c:") for l in lg), (h, lg))
h, lg = nr1c((29.0, 2.4), on=False)
check("D2 control: switch off: 'NR1c: A1.8 does not march away, E1.1 closes in 29 m behind it' and a halt",
      h is not None and h[0] == "halt" and any(l.startswith("NR1c: A1.8 does not march away, E1.1 closes in 29 m")
                                                for l in lg), (h, lg))
h, lg = nr1c((29.0, 9.0))
check("D3: switch on, E1.1 charges (29 m at 9 m/s): the chase hold stays (the emergency)",
      h is not None and h[0] == "halt", (h, lg))


print("--- E. H4 keeps the job for the LR1 directive on its own enemy; CMD5 keeps the loan")


def h4(target, on=True):
    t, lg, st = setup()
    t.directives["A1.8"] = ({"action": "attack", "target": target}, 441 + 90, 441)

    def go():
        used = {"A1.8"}   # directive_groups ran first: "Claude: A1.8" attacks target
        return R2.groups(t, st, foes(st), used)
    out = go() if on else with_switch(RH, "H4C_ON", False, go)
    return out, lg, t


out, lg, t = h4("E1.7")
check("E1: switch on: LR1 'A1.8 attack E1.7' keeps the H4 job (no second group, no 'ended'), logged once",
      "A1.6" in R2._mem(t)["jobs"] and not any("A1.8" in g["units"] for g in out)
      and not any(l.startswith("H4: relief of A1.6 by A1.8 ended") for l in lg)
      and lg.count("H4c: A1.8 keeps its relief of A1.6: Claude's attack on E1.7 is the same relief") == 1, (out, lg))
out, lg, t = h4("E1.1")
check("E2: switch on: a directive on another enemy (E1.1) still ends the job ('the reliever has another order')",
      "H4: relief of A1.6 by A1.8 ended (the reliever has another order)" in lg and "A1.6" not in R2._mem(t)["jobs"], lg)
out, lg, t = h4("E1.7", on=False)
check("E3 control: switch off: the same directive ends the job (the 00:20:02 fault)",
      "H4: relief of A1.6 by A1.8 ended (the reliever has another order)" in lg, lg)
t, lg, st = setup()
m5 = CMDH._mem(t, 441)
rec = {"unit": "A1.8", "src": "H4", "to": "A1.6", "threat": "E1.7", "since": 425, "until": 485, "end": None}


def end(target):
    return CMDH._end_why(t, m5, dict(rec), st["by_id"], {"A1.8": ("line2", {"owner": "Claude", "target": target})}, 441)


e_on, e_other = end("E1.7"), end("E1.1")
e_off = with_switch(RH, "H4C_ON", False, lambda: end("E1.7"))
check("E4: CMD5: Claude's attack on E1.7 is no take (switch on); on E1.1, or switch off: 'taken by Claude'",
      e_on is None and e_other == "taken by Claude" and e_off == "taken by Claude", (e_on, e_other, e_off))


print("--- F. the askers without a new hook: EL2 / GN1 (CMD8a loan), MX1 (idle line 2 only)")
t, lg, st = setup()
el2, gn1 = CR.yields(t, "A1.8", "EL2", 441), CR.yields(t, "A1.8", "GN1", 441)
CMDH._mem(t, 441)["ended"][("A1.8", "H4", 425)] = 441
check("F1: CMD8a: EL2 and GN1 yield A1.8 to the commander while the loan lives, not after CMD5 ended it",
      el2 == "commander" and gn1 == "commander" and CR.yields(t, "A1.8", "EL2", 450) is None, (el2, gn1))
u8 = st["by_id"]["A1.8"]
check("F2: MX1: the relief group is no idle line 2 group (a 'Line 2' group is)",
      not L2H.idle_group(t, u8, REL, foes(st), own(st))
      and L2H.idle_group(t, u8, {"name": "Line 2", "units": ["A1.8"], "task": "move"}, foes(st), own(st)))


print("--- G. full step: real Commander over a SceneSim (H4 job A1.6 -> A1.8, his general walks at A1.8, LR1 "
      "directive on E1.7)")


def run_sim(sim, ticks, ai_role, probe, logs):
    """Real Commander (easy, no Claude) over a SceneSim (frame of test_twai_aln1b.run_sim); lines go to logs."""
    for f in os.listdir(S.GAME_DIR):
        p = os.path.join(S.GAME_DIR, f)
        if f != "twai_trace_off.txt" and os.path.isfile(p):
            os.remove(p)
    S._write_prebattle(ai_role)
    GF.new_battle(S.DB, logs.append, None)
    cmd = G2.Commander(G2.NoBackend(), S.DB, S.GAME_DIR, logs.append, G2.NullDiag())
    cmd.level = "easy"
    seq = 1000
    for i in range(ticks):
        sim.step()
        st = X.parse_state(sim.state_text())
        lines = cmd.tick(st) or []
        if lines:
            seq += 1
            sim.apply("seq=%d\n%s\nend\n" % (seq, "\n".join(lines)))
        probe(i, sim, cmd, st)


def walker(target, speed=2.0, stop=30.0):
    """His general walks at target (speed m/s) and stops stop m before it (no charge)."""
    def s(sim, e):
        a = sim.units[target]
        d = math.dist(a.pos(), e.pos())
        if d > stop:
            k = min(speed, d - stop) / d
            e.x += (a.x - e.x) * k
            e.z += (a.z - e.z) * k
        e.bearing = math.degrees(math.atan2(a.x - e.x, a.z - e.z)) % 360
        e.order = None
        return True
    return s


SEED, DIRECT, TICKS = 3, 12, 30


def g_run():
    """(measures, logs): A1.8's final group per tick, the tick of the hand-over, the nearest approach to E1.7."""
    u = S.unit
    A = [u("A1.1", "Rom_General", 20, -250), u("A1.2", HOP, -60, -40), u("A1.6", HOP, *A16, men=150),
         u("A1.8", SPEAR, *A18, men=225)]
    E = [u("E1.7", SWORD, *E17, men=150), u("E1.1", RIDER, A18[0] + 85.0, A18[1], men=75)]
    sim = S.SceneSim(A + E, {"E1.7": S.hold(40), "E1.1": walker("A1.8")})
    res, logs = {"near": 999.0, "groups": {}, "over": None, "seed": 0}, []

    def probe(i, sim, cmd, st):
        tac = cmd.tac
        tac.roles.update({"A1.2": "line1", "A1.6": "line1"} if res["over"] is not None else ROLES)
        now = st["tick"]
        if i == SEED:   # H4 chose A1.8 for A1.6 against E1.7 (00:19:37); the start plan made A1.8 the escort
            R2._mem(tac)["jobs"]["A1.6"] = {"rel": "A1.8", "foe": "E1.7", "t0": now, "cav": False}
            res["seed"] = len(logs)
        if i == DIRECT:   # LR1: "A1.8 attack E1.7 from the flank for 90 s" (00:20:02)
            tac.directives["A1.8"] = ({"action": "attack", "target": "E1.7"}, now + 90, now)
        g = next((x for x in tac.last_groups or () if "A1.8" in (x.get("units") or ())), None)
        res["groups"][i] = (g or {}).get("name")
        if res["over"] is None and any(x.startswith("H4: A1.6 handed over to A1.8") for x in logs):
            res["over"] = i
        res["near"] = min(res["near"], math.dist(sim.units["A1.8"].pos(), sim.units["E1.7"].pos()))
    run_sim(sim, TICKS, "AI defender", probe, logs)
    return res, logs


def between(logs, k0, text):
    """The lines from index k0 up to the first line that starts with text (to the end without it)."""
    k = next((i for i, x in enumerate(logs) if x.startswith(text)), len(logs))
    return logs[k0:k]


r_on, l_on = g_run()
r_off, l_off = with_switch(RH, "H4C_ON", False, g_run)
held = [r_on["groups"].get(i) for i in range(SEED + 1, r_on["over"] or TICKS)]   # the hand-over tick: line 1
pre = between(l_on, r_on["seed"], "H4: A1.6 handed over to A1.8")
check("G1: switch on: A1.8 keeps the relief from the job to the hand-over (only 'Relief A1.8', then 'Claude: A1.8'), "
      "the hand-over comes (tick %s)" % r_on["over"], r_on["over"] is not None
      and set(held) <= {"Relief A1.8", "Claude: A1.8"} and "Claude: A1.8" in held, (r_on["over"], held))
check("G2: switch on: before the hand-over no SW1 brace, no SP3b guard, no H4 end, no CMD5 loan end of A1.8; the "
      "H4c lines (SP3b refused, Claude's attack kept); A1.8 reached E1.7 (%.0f m)" % r_on["near"],
      not any(x.startswith(("SW1: A1.8", "SP3b: A1.8 guards", "H4: relief of A1.6 by A1.8 ended"))
              or (x.startswith("CMD5: loan A1.8 (H4") and " ends: " in x) for x in pre)
      and "H4c: A1.8 keeps its relief of A1.6: Claude's attack on E1.7 is the same relief" in pre
      and any(x.startswith("H4c: A1.8 stays on its relief of A1.6 (SP3b") for x in pre) and r_on["near"] <= T.CONTACT,
      [x for x in pre if "A1.8" in x])
check("G3 control: switch off: the old chain: the loan ends ('taken by ESC1'), SW1 braces against E1.1 far off, H4 ends "
      "the job at the directive, no hand-over, A1.8 never reaches E1.7 (%.0f m)" % r_off["near"],
      any(x.startswith("CMD5: loan A1.8 (H4 to A1.6 against E1.7) ends") for x in l_off)
      and any(x.startswith("SW1: A1.8 takes the charge of E1.1 standing") for x in l_off)
      and "H4: relief of A1.6 by A1.8 ended (the reliever has another order)" in l_off and r_off["over"] is None
      and r_off["near"] > 2 * T.CONTACT, (r_off, [x for x in l_off if "A1.8" in x]))

print("%d checks, %d failed" % (N[0], len(fails)))
raise SystemExit(len(fails))
