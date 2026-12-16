"""test_twai_vilo1.py - VILO1 (player report 16.12.): all ways into the village blocked by a phalanx, TWAI stopped attacking.

A unit on a gap stands on the line of the gap ring: half of the blockers counted as outside, "he came out", the gap attack was
dropped and the field line waited for one unit that walked back to the anchor of the battle start.
A: in_village, reanchor. B: full battle (Tactician.step, proxy fight), a phalanx on every gap at three distances.
C: he really comes out, or stands before the village and does not come on (owner rule: the attacker must attack). D: control with the switch off shows the old fault. Same file in Rome II and Attila.
Start: python twai_dev\\tests\\test_twai_vilo1.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import math
import os
import sys

sys.path.insert(0, os.path.join(_twaipath.TESTS, "testtools"))
import twai_proxyfight as PF  # noqa: E402
import twai_tactics as T  # noqa: E402
import twai_village as V  # noqa: E402
import twai_vilout as VO  # noqa: E402

fails = []


def check(name, ok, info=""):
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  " + str(info)))
    if not ok:
        fails.append(name)


MAP = [x for x in V.minor_maps(PF.KARTEN) if x[0].endswith(("roman_minor_city_c", "nordic_city_b"))][0]
VM = V.load(PF.KARTEN, *MAP)
ROME = MAP[0].endswith("roman_minor_city_c")   # the standstill of the control run was found on this map
PIKE, HOP, HAST, ARCH = "Gre_Bronze_Shield_Pike", "Gre_Hoplites", "Rom_Hastati", "3c_Aux_Archers"
C, RING = VM.plaza, VM.ring_r


def battle(out_m, key=HOP, foot=7, ticks=420):
    """(tactician, log lines with tick, sim, men of his at the start) of an attack on a village with one unit on every gap
    and three archers in the centre."""
    z0 = C[1] - RING - 260
    own = [PF.un("A1.1", "Rom_General", C[0], z0, men=100, kind="cav")]
    own += [PF.un("A1.%d" % i, HAST, C[0] - 160 + 25 * i, z0, men=160, kind="inf") for i in range(2, foot + 2)]
    own += [PF.un("A1.%d" % (foot + 2 + j), ARCH, C[0] + 200 + 25 * j, z0, men=160, kind="ranged") for j in (0, 1)]
    his = [PF.un("E1.%d" % i, key, g["pt"][0] + g["out"][0] * out_m, g["pt"][1] + g["out"][1] * out_m, men=160, kind="inf",
                 vis=True) for i, g in enumerate(VM.gaps, 1)]
    his += [PF.un("E1.%d" % (len(VM.gaps) + 1 + j), ARCH, C[0] + 15 * j - 15, C[1], men=120, kind="ranged", vis=True)
            for j in range(3)]
    for u in own + his:
        u["general"] = u["id"] == "A1.1"
    lg, at = [], [0]
    t = T.Tactician(PF.DB, log=lambda x: lg.append((at[0], x)))
    t.anchor, t.face = (C[0], z0), tuple(C)
    t.plan = {"intent": "Default plan: form a line.", "posture": "attack"}
    t.roles = {"A1.1": "general"}
    t.roles.update({u["id"]: "missile" if u["kind"] == "ranged" else "line1" for u in own[1:]})
    t.phase, t.phase_since, t.step_since = "form", 0, 0
    t.battle = {"kind": "siege", "ai": "attacker", "battle_type": "settlement_unfortified"}
    t.gabil.avail, t.gabil.known = {}, True
    V.state(t)["model"] = VM
    sim = PF.CitySim(own + his, {e["id"]: ("hold", None) for e in his}, home=(C[0], z0 - 40), ehome=C)
    for k in range(1, ticks + 1):
        at[0] = k
        t.step(PF.mkst(list(sim.u.values()), k), {})
        sim.apply(t.last_groups)
        sim.step(k)
    return t, lg, sim, sum(u["men"] for u in his)


def has(lg, w):
    return [x for x in lg if w in x[1]]


def in_ring(sim):
    """Own foot that ends inside the village."""
    return sum(1 for u in sim.u.values() if u["side"] == "A" and u["id"] != "A1.1" and VM.is_inside(u["x"], u["z"]))


# ---------------------------------------------------------------- A. the parts
g0 = VM.gaps[0]


def off(d):
    return g0["pt"][0] + g0["out"][0] * d, g0["pt"][1] + g0["out"][1] * d


check("in_village: the centre", VO.in_village(VM, C))
check("in_village: on every gap point", all(VO.in_village(VM, g["pt"]) for g in VM.gaps))
check("in_village: 20 m before a gap", VO.in_village(VM, off(20.0)))
check("not in the village: 400 m out", not VO.in_village(VM, off(400.0)))
check("the field line of settlement.11 still counts as out", VO.VILO1_GAP_M < V.VIL1_FIELD_OUT_M)


class Tac:
    def __init__(self, a):
        self.anchor, self.face, self.lines = a, (0.0, 1.0), []
        self.log = self.lines.append


t = Tac((0.0, -600.0))
check("reanchor: from the battle start to our foot, face to his", VO.reanchor(t, [(0, -100), (40, -100)], [(20, 100)])
      and t.anchor == (20.0, -100.0) and t.face == (20.0, 100.0) and len(t.lines) == 1, (t.anchor, t.face, t.lines))
t = Tac((0.0, -120.0))
check("reanchor: a near anchor stays", not VO.reanchor(t, [(0, -100)], [(20, 100)]) and t.anchor == (0.0, -120.0))
check("reanchor: no foot, no enemy, no anchor: nothing", not VO.reanchor(t, [], [(1, 1)]) and not VO.reanchor(t, [(0, 0)], [])
      and not VO.reanchor(Tac(None), [(0, 0)], [(1, 1)]))

# ---------------------------------------------------------------- B. a phalanx on every gap
for d, key in ((0.0, HOP), (8.0, PIKE), (20.0, HOP)):
    t, lg, sim, men = battle(d, key)
    left = sum(u["men"] for u in sim.u.values() if u["side"] == "E")
    n = "phalanx on every gap, %d m out" % d
    check(n + ": he is never 'out', the gap attack goes", not has(lg, "he came out") and has(lg, "all gap groups go at once"),
          [x for x in lg if "VIL1" in x[1]][:6])
    check(n + ": a way is fought open (his losses, our foot in the village)", left < men - 100 and in_ring(sim) >= 3,
          (men, left, in_ring(sim)))

# ---------------------------------------------------------------- C. he really comes out; he does not come on
t = Tac((0.0, 0.0))
t.phase = "form"
s = {"open": True}
F, E = [(0.0, 0.0)], [(0.0, 120.0)]
check("clock: never while the line forms", not any(VO.must_attack(t, s, F, E, 28.0, k) for k in range(0, 300, 10)))
t.phase = "engage"
got = [k for k in range(300, 420) if VO.must_attack(t, s, F, E, 28.0, k)]
check("clock: standing before him for 60 s: the attacker must attack, once, logged", got == [350] and s["forced"]
      and s["open"] is False and any("must attack" in x for x in t.lines), (got, s))
s = {"open": True}
check("clock: contact or ground gained starts it anew", not any(VO.must_attack(
    t, s, F, [(0.0, 400.0 - k)], 28.0, k) for k in range(0, 360)) and not any(VO.must_attack(
        t, {"open": True, "vo_clock": (0, 20.0)}, F, [(0.0, 20.0)], 28.0, k) for k in range(60, 200, 10)))
check("clock: only while the field step leads", not VO.must_attack(t, {"open": False, "vo_clock": (0, 120.0)}, F, E, 28.0, 500))
for d in (70.0, 120.0):
    t, lg, sim, men = battle(d, HOP, ticks=900)
    check("he stands %d m before the gaps and does not come on: TWAI attacks and gets into the village" % d, has(
        lg, "the attacker must attack") and has(lg, "all gap groups go at once") and in_ring(sim) >= 3
        and len(has(lg, "he came out")) == 1, ([x for x in lg if "VIL" in x[1]][:8], in_ring(sim)))
t, lg, sim, men = battle(120.0, ticks=60)
check("a line 120 m before the gaps: he came out, the field step leads", has(lg, "he came out") and not has(
    lg, "all gap groups go at once"), [x for x in lg if "VIL1" in x[1]][:6])

# ---------------------------------------------------------------- D. control: switch off
VO.VILO1_ON = False
try:
    t, lg, sim, men = battle(0.0, HOP, ticks=420)
finally:
    VO.VILO1_ON = True
wait = [g["name"] for g in t.last_groups or [] if "CO1 waits" in g["name"]]
check("control (switch off): the old fault, 'he came out' in the fight, then the line stands and waits", has(
    lg, "he came out") and (len(wait) >= 4 or not ROME), (has(lg, "he came out"), wait))
check("no error line", not [x for x in lg if "VILO1 error" in x[1] or "VIL1 error" in x[1]])

print("RESULT vilo1: " + ("OK (0 errors)" if not fails else "%d FAILED: %s" % (len(fails), ", ".join(fails))))
sys.exit(len(fails))
