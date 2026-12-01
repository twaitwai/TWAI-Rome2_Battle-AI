"""test_twai_arb1.py - ARB1 claim registry (twai_mod/code/twai_arbclaim.py, plan twai_dev/docs/Plan_ARB.md).
Fake tactician and fake groups; PT1 adapter against twai_plantask.locked on twin tacticians.
Start: python twai_dev\\tests\\test_twai_arb1.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import inspect
import sys

import twai_arbclaim as ACL
import twai_arbiter as ARB
import twai_plantask as PT

fails = []


def check(name, ok, info=""):
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  " + str(info)))
    if not ok:
        fails.append(name)


class Tac:
    def __init__(self, kind=None, siege=False):
        self.lines = []
        self.battle = {"kind": kind}
        self.phase = "engage"
        self._siege = siege

    def log(self, s):
        self.lines.append(s)

    def siege_def(self):
        return self._siege

    def siege_att(self):
        return False

    def own(self, st):
        return [u for u in st.get("units") or [] if u["side"] == "A"]

    def foes(self, st):
        return [u for u in st.get("units") or [] if u["side"] == "E"]

    def alive(self, u):
        return u.get("men", 0) > 0

    def is_general(self, u):
        return bool(u.get("general"))


def G(name, *units, **kw):
    return dict({"name": name, "units": list(units), "task": "move"}, **kw)


ACL.ARB1_ON = True

# tables
check("classes from the priority list", [ACL.CLASSES[c][0] for c in (
    "exit", "melee", "emergency", "directive", "task", "safety", "shape", "cycle", "skirmish", "calm", "role")]
      == [100, 95, 90, 80, 70, 60, 50, 40, 30, 20, 10] and ACL.CLASSES["shape"][1] == 10
      and ACL.CLASSES["emergency"][1] == 10 and ACL.CLASSES["safety"][1] == 8 and ACL.CLASSES["skirmish"][1] == 5)
check("writer class by module, group name and class name", ACL.cls_of("PK1")[:2] == ("shape", 50)
      and ACL.cls_of("Guard general GE1 A1.4")[:2] == ("emergency", 90) and ACL.cls_of("task")[1] == 70
      and ACL.src_of("Plan: A1.5") == "PT1" and ACL.cls_of("Zebra x")[1] == 0)
check("OWNERS and owner_of imported from ARB0, no import of twai_tactics", ACL.OWNERS is ARB.OWNERS
      and ACL.owner_of is ARB.owner_of and "import twai_tactics" not in inspect.getsource(ACL)
      and "__import__(\"twai_tactics\")" not in inspect.getsource(ACL))

# a lower class cannot take a held unit, an emergency can, a claim runs out
tac = Tac()
groups = [G("Line 1", "A1.4", "A1.5")]
g = ACL.take(tac, groups, "A1.4", G("PK1 flanker A1.4"), "PK1", "flanker on E1.2", 100)
c = ACL.claim_of(tac, "A1.4")
check("take writes the claim", c is not None and (c["src"], c["cls"], c["prio"], c["since"], c["until"])
      == ("PK1", "shape", 50, 100, 110) and c["why"] == "flanker on E1.2", c)
check("take moves the unit and keeps the old group", [x["units"] for x in groups] == [["A1.5"], ["A1.4"]]
      and g is groups[1], groups)
check("lower class (SV1 skirmish) refused", not ACL.may_take(tac, "A1.4", "SV1", 103))
r = not ACL.may_take(tac, "A1.4", "H2b", 106, log=True) and tac.lines[-1:] == [
    "ARB1: A1.4 PK1 -> H2b refused (PK1 prio 50, 4 s left)"]
ACL.may_take(tac, "A1.4", "H2b", 107, log=True)
check("refused line from may_take with log, at most once per ARB1_SAY_S", r
      and sum("refused" in l for l in tac.lines) == 1, tac.lines)
check("equal priority (H2b) waits for the hold", not ACL.may_take(tac, "A1.4", "H2b", 109.5)
      and ACL.may_take(tac, "A1.4", "H2b", 110))
check("emergency always takes, higher class (MS1 safety) takes, the holder itself may retake",
      ACL.may_take(tac, "A1.4", "GE1", 100) and ACL.may_take(tac, "A1.4", "emergency", 100)
      and ACL.may_take(tac, "A1.4", "MS1", 101) and ACL.may_take(tac, "A1.4", "PK1", 101))
ACL.write(tac, "A1.2", "H2", "side", 200)
check("a claim runs out", ACL.claim_of(tac, "A1.2", 209) is not None and ACL.claim_of(tac, "A1.2", 210) is None
      and ACL.expire(tac, 210) == 1 and ACL.claim_of(tac, "A1.2") is None and ACL.claim_of(tac, "A1.4") is None)
ACL.write(tac, "A1.6", "exit", "withdraw", 497)
ACL.write(tac, "A1.6", "exit", "withdraw", 500)
check("exit holds until released, emergency cannot take it, exit can", not ACL.may_take(tac, "A1.6", "GE1", 500)
      and ACL.may_take(tac, "A1.6", "WF1", 500) and ACL.release(tac, "A1.6") and ACL.may_take(tac, "A1.6", "SV1", 500))

# stale rule: a claim without its own end lives only while its writer rewrites it
ACL.write(tac, "A1.9", "exit", "withdraw", 600)
check("until-None claim not rewritten for 6 s is gone, may_take True", ACL.claim_of(tac, "A1.9", 605) is not None
      and ACL.may_take(tac, "A1.9", "SV1", 606) and ACL.claim_of(tac, "A1.9") is None)
for k in range(600, 611):
    ACL.write(tac, "A1.10", "Claude", "directive", k)
c = ACL.claim_of(tac, "A1.10")
check("until-None claim rewritten every tick stays (since kept, seen refreshed)", not ACL.may_take(tac, "A1.10", "H2", 611)
      and c["until"] is None and (c["since"], c["seen"]) == (600, 610), c)

# two writers in one tick leave one owner; take keeps the old group valid
tac = Tac()
groups = [G("Line 1", "A1.4", "A1.5", positions=[{"unit": "A1.4", "x": 0, "z": 0}, {"unit": "A1.5", "x": 5, "z": 0}]),
          G("Missiles", "A1.7")]
old = groups[0]
ACL.take(tac, groups, "A1.4", G("PK1 flanker A1.4"), "PK1", "flanker", 200)
if ACL.may_take(tac, "A1.4", "H2b", 200):
    ACL.take(tac, groups, "A1.4", G("H2b hold A1.4"), "H2b", "slot", 200)
held = [x["name"] for x in groups if "A1.4" in x["units"]]
check("two writers in one tick: one owner", held == ["PK1 flanker A1.4"] and ACL.claim_of(tac, "A1.4")["src"] == "PK1", held)
check("old group copied without the unit and its position, the old dict unchanged",
      groups[0]["units"] == ["A1.5"] and [p["unit"] for p in groups[0]["positions"]] == ["A1.5"]
      and old["units"] == ["A1.4", "A1.5"])
ACL.take(tac, groups, "A1.7", "PK1 flanker A1.4", "PK1", "joins", 201)
check("take into a group by name, the emptied group is dropped",
      [x["name"] for x in groups] == ["Line 1", "PK1 flanker A1.4"] and groups[1]["units"] == ["A1.4", "A1.7"], groups)

# PT1 adapter: pt1_locked equals twai_plantask.locked
PT.PT1_ON = True


def pt_tac(kind):
    t = Tac(kind)
    PT.state(t)["tasks"] = {
        "A1.3": {"kind": "attack", "target": "E1.2", "then": None, "then_from": None, "prio": 1, "until": 160,
                 "src": "plan", "t0": 100, "status": "running", "group": True, "part": 1, "started": None},
        "A1.5": {"kind": "attack", "target": "E1.3", "then": None, "then_from": None, "prio": 2, "until": None,
                 "src": "plan", "t0": 100, "status": "done", "group": True, "part": 1, "started": None},
        "A1.8": {"kind": "opposite", "target": "E1.9", "then": None, "then_from": None, "prio": 3, "until": None,
                 "src": "plan", "t0": 100, "status": "lock", "group": False, "part": 1, "started": None}}
    return t


units = [{"id": "A1.3", "side": "A", "men": 100, "x": 0, "z": 0}, {"id": "E1.2", "side": "E", "men": 100, "x": 300, "z": 0}]
st = {"tick": 120, "units": units, "by_id": {u["id"]: u for u in units}}
same = []
for kind in ("land_siege", None):   # non-field: no releases; field: the A1.8 lock is released (unit gone)
    ta, tb = pt_tac(kind), pt_tac(kind)
    want = PT.locked(tb, st)
    same.append(all(ACL.pt1_locked(ta, u, st) == (u in want) for u in ("A1.3", "A1.5", "A1.8", "A1.9")))
    same.append(all(ACL.pt1_locked(ta, u) == (u in want) for u in ("A1.3", "A1.5", "A1.8", "A1.9")))
check("pt1_locked equals PT1 for locked and free units (siege and field path, with st and cached)", all(same)
      and want == {"A1.3"}, (same, want))
ACL.ARB1_ON = False
ta, tb = pt_tac(None), pt_tac(None)
r = ACL.pt1_locked(ta, "A1.3", st) == ("A1.3" in PT.locked(tb, st)) is True
PT.PT1_ON = False
check("pt1_locked does not depend on ARB1_ON; PT1 off: nothing locked", r
      and ACL.pt1_locked(pt_tac(None), "A1.3", st) is False)
PT.PT1_ON = True
ACL.ARB1_ON = True
ta = pt_tac(None)
PT.locked(ta, st)   # PT1 answered in this tick (as SU1 or H4 ask it)
n0 = len(ta.lines)
ok = ACL.may_take(ta, "A1.3", "PK1", 120)
c = ACL.claim_of(ta, "A1.3")
check("PT1 lock mirrored as task claim: shape refused, emergency takes", not ok and c and (c["src"], c["cls"], c["prio"],
      c["until"]) == ("PT1", "task", 70, 160) and ACL.may_take(ta, "A1.3", "GE1", 120), c)
check("mirror reads PT1's cache only (no PT1 call, no PT1 log line)", len(ta.lines) == n0, ta.lines)
PT.state(ta)["tasks"]["A1.3"]["until"] = None   # part 1 without its own end: held while PT1 locks it
for k in range(121, 131):
    PT.locked(ta, dict(st, tick=k))
    ACL.may_take(ta, "A1.3", "PK1", k)
c = ACL.claim_of(ta, "A1.3")
check("sync_pt1 rewrites through write() every tick: until-None PT1 claim stays after 10 s",
      not ACL.may_take(ta, "A1.3", "PK1", 130) and c["until"] is None and (c["since"], c["seen"]) == (120, 130), c)
PT.state(ta)["tasks"]["A1.3"]["status"] = "done"
check("ended task: claim dropped on the next tick", ACL.may_take(ta, "A1.3", "PK1", 131) and ACL.claim_of(ta, "A1.3") is None)

# switch off and siege: no claims, the move still works
ACL.ARB1_ON = False
tac = Tac()
groups = [G("Line 1", "A1.4")]
ACL.take(tac, groups, "A1.4", G("PK1 flanker A1.4"), "PK1", "x", 100)
r = groups[0]["name"] == "PK1 flanker A1.4" and len(groups) == 1 and not tac.__dict__.get("arb") and ACL.may_take(
    tac, "A1.4", "role", 100)
ACL.ARB1_ON = True
tac = Tac(siege=True)
groups = [G("Line 1", "A1.4")]
ACL.take(tac, groups, "A1.4", G("PK1 flanker A1.4"), "PK1", "x", 100)
check("switch off and siege: unit moved, no claim, may_take True (field only)", r and groups[0]["name"] == "PK1 flanker A1.4"
      and not tac.__dict__.get("arb") and ACL.may_take(tac, "A1.4", "role", 100))

# robustness
tac = Tac()
r = [ACL.take(tac, [], "A1.4", G("H2 side A1.4"), "H2", "x", 100) is not None, ACL.take(tac, [], None, G("x"), "H2", "", 1),
     ACL.take(tac, None, "A1.4", G("x"), "H2", "", 1), ACL.take(tac, [G("a", "A1.1")], "A1.1", "no such group", "H2", "", 1),
     ACL.may_take(tac, "A9.9", "H2", 100), ACL.claim_of(tac, "A9.9"), ACL.release(tac, "A9.9"), ACL.expire(tac, 100),
     ACL.pt1_locked(Tac(), "A9.9"), ACL.sync_pt1(Tac(), 100)]
check("no error on a missing unit or empty groups", r == [True, None, None, None, True, None, False, 0, False, set()]
      and not [l for l in tac.lines if "error" in l], (r, tac.lines))


class Bad(Tac):
    @property
    def __dict__(self):
        raise RuntimeError("broken")


b = Bad()
check("broken tactician: no raise, ARB1 error line", ACL.may_take(b, "A1.4", "H2", 1) is True
      and ACL.release(b, "A1.4") is False and any(l.startswith("ARB1 error") for l in b.lines), b.lines)

print("%d FAIL" % len(fails) if fails else "ALL PASS")
sys.exit(len(fails))
