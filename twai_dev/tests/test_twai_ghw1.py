"""test_twai_ghw1.py - GHW1: the capture-gate holder stays at a taken gate while own units still wait outside for it
(twai_gatequeue.waiting, hook in twai_streets.Spread.gate_step). Owner finding, game test 20261221_162317: the holders left
once the gate counted taken and no enemy was near, the gate closed for the units that waited. Fake siege attack, no maps.
Start: python twai_dev\\tests\\test_twai_ghw1.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import twai_gatequeue as GQ
import twai_streets as STR

fails = []


def check(name, ok, info=""):
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  " + str(info)[:600]))
    if not ok:
        fails.append(name)


G = {"name": "Southeast gate", "pos": (100.0, 100.0), "outside": (100.0, 130.0)}
H = {"id": "h1", "x": 100.0, "z": 95.0}


class Tac:
    def __init__(self):
        self.city = type("C", (), {"gates": [G]})()
        self.logs, self.notes = [], {}

    def log(self, s):
        self.logs.append(s)

    def elevated(self, u):
        return False


class SA:
    def __init__(self):
        self.tac = Tac()
        self.holder, self.gate_taker = None, None

    def gate_open(self, st, g):
        return True

    def gate_broken(self, st, g):
        return False

    def inner_target(self, g):
        return (100.0, 90.0)


def fresh(tick=100, waits=(("w1", "wait"), ("w2", "admit")), gate=G["name"]):
    sa, sp = SA(), STR.Spread()
    q = sa._gq1 = GQ.Queue()
    q.last = (tick, {u: (k, gate) for u, k in waits})
    sp.cap[G["name"]] = {"uid": "h1", "t": 90, "arr": None}
    return sa, sp


def run(sa, sp, tick, foes=()):
    orders = []
    sp.gate_step(sa, {"tick": tick}, list(foes), [H], set(), lambda o, why: orders.append((o, why)), None, G, False)
    return orders


def old_log(sa):
    return [s for s in sa.tac.logs if "joins the fight again (owner rule)" in s]


def keep_log(sa):
    return [s for s in sa.tac.logs if "GHW1:" in s]


# ---------------------------------------------------------------- the helper
print("--- helper: GQ1 decisions for a gate")
sa, sp = fresh()
check("1. wait and admit units are returned", GQ.waiting(sa, G["name"], 100) == ["w1", "w2"], GQ.waiting(sa, G["name"], 100))
check("2. another gate: nobody", GQ.waiting(sa, "North gate", 100) == [])
check("3. exclude drops the holder", GQ.waiting(sa, G["name"], 100, exclude=("w1",)) == ["w2"])
check("4. decisions 3 ticks old still count", GQ.waiting(sa, G["name"], 103) == ["w1", "w2"])
check("5. decisions 4 ticks old are ignored", GQ.waiting(sa, G["name"], 104) == [])
q = sa._gq1
q.last = (100, {"c1": ("climb", 2), "w3": ("wait", "North gate")})
check("6. climb and other gates do not count", GQ.waiting(sa, G["name"], 100) == [])
q.waves[G["name"]] = {"gate": G["name"], "ids": {"v1", "v2"}, "go": None, "done": None}
check("7. a GQ1c wave held in front of the gate counts", GQ.waiting(sa, G["name"], 100) == ["v1", "v2"])
q.waves[G["name"]]["go"] = 99
check("8. a wave that goes in does not count", GQ.waiting(sa, G["name"], 100) == [])
q.m_wait, q.m_entry, q.m_t = {"r1"}, G["name"], 100
check("9. riders and general waiting (GQ1b) count", GQ.waiting(sa, G["name"], 100) == ["r1"])
check("10. stale riders are ignored", GQ.waiting(sa, G["name"], 110) == [])
check("11. no GQ1 state: []", GQ.waiting(SA(), G["name"], 100) == [])
sa2 = SA()
sa2._gq1 = GQ.Queue()
check("12. empty queue (no decision yet): []", GQ.waiting(sa2, G["name"], 100) == [])
sa2._gq1.last = "garbage"
check("13. broken state never raises", GQ.waiting(sa2, G["name"], 100) == [] and GQ.waiting(object(), "x", 1) == [])
sa3, _ = fresh()
check("14. GHW1_AGE is 3 ticks", GQ.GHW1_AGE == 3)

# ---------------------------------------------------------------- gate_step
print("--- gate_step: the holder of a taken gate")
sa, sp = fresh()
o = run(sa, sp, 100)
check("15. units wait: the record stays", G["name"] in sp.cap and not old_log(sa), (sp.cap, sa.tac.logs))
check("16. ... and the holder still gets its capture-gate order (stands at the inner side)",
      len(o) == 1 and o[0][0]["units"] == ["h1"] and o[0][0]["task"] == "move" and o[0][0]["to"] == [100.0, 90.0]
      and o[0][1].startswith("capture gate"), o)
check("17. the keep line is logged once", len(keep_log(sa)) == 1 and "2 units" in keep_log(sa)[0], sa.tac.logs)
run(sa, sp, 101)
run(sa, sp, 102)
check("18. ... not every tick", len(keep_log(sa)) == 1 and G["name"] in sp.cap, sa.tac.logs)
sa._gq1.last = (102, {})
run(sa, sp, 103)
check("19. nobody waits any more: the old rule releases it (old log line, record gone)",
      len(old_log(sa)) == 1 and G["name"] not in sp.cap, sa.tac.logs)

sa, sp = fresh(tick=100)
run(sa, sp, 110)
check("20. stale decisions (10 ticks old) do not keep the holder", len(old_log(sa)) == 1 and G["name"] not in sp.cap)

STR.GHW1_ON = False
sa, sp = fresh()
run(sa, sp, 100)
check("21. switch off: old behaviour, the holder is released", len(old_log(sa)) == 1 and G["name"] not in sp.cap)
STR.GHW1_ON = True

sa, sp = fresh()
foe = {"id": "e1", "x": 100.0, "z": 120.0}      # 20 m from the gate, within SN_GATE_FREE_M
o = run(sa, sp, 100, [foe])
check("22. an enemy within SN_GATE_FREE_M: the holder fights it as before",
      len(o) == 1 and o[0][0]["task"] == "attack" and o[0][0]["target"] == "e1" and not old_log(sa) and not keep_log(sa), o)

sa, sp = fresh()
far = {"id": "e2", "x": 100.0, "z": 100.0 + STR.SN_GATE_FREE_M + 10}
o = run(sa, sp, 100, [far])
check("23. an enemy beyond SN_GATE_FREE_M does not change it: the holder stays", len(o) == 1 and o[0][0]["task"] == "move"
      and G["name"] in sp.cap)

sa, sp = fresh(waits=(("h1", "wait"),))
run(sa, sp, 100)
check("24. the holder itself does not count as waiting", len(old_log(sa)) == 1 and G["name"] not in sp.cap)

sa, sp = fresh()
sa._gq1 = None
run(sa, sp, 100)
check("25. no GQ1 on the siege attack: old behaviour", len(old_log(sa)) == 1)

print("RESULT ghw1: %s (%d fails)" % ("OK" if not fails else "FAIL", len(fails)))
raise SystemExit(len(fails))
