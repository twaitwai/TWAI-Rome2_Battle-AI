"""test_twai_phs1.py - PHS1: the start hold keeps phalanx ability lines (twai_phalsync.py, switch PHS1_ON).
Session 20261122_194728: Commander.tick dropped the ability lines in the hold, the phalanx belief said "on", the bridge
never switched the hoplites on and every later toggle was inverted. Start: python test_twai_phs1.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import os

import twai_exec as X
import twai_phalanx as PH
import twai_phalsync as PS
import twai_tactics as T

HERE = os.path.dirname(os.path.abspath(__file__))
MOD_CODE = os.path.dirname(os.path.abspath(__import__("twai_paths").__file__))   # runtime code (twai_mod/code)
DB = T.UnitDB(os.path.join(MOD_CODE, "twai_units.json"))
with open(os.path.join(HERE, "testdata", "ph1_state_t667.txt"), "r", encoding="utf-8") as f:
    TEXT = f.read()
fails = []


def check(name, ok, info=""):
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  <- " + str(info)))
    if not ok:
        fails.append(name)


st = X.parse_state(TEXT)
st["tick"] = 100
UID = "A1.3"
KEY = PH.phal_keys(DB, st["by_id"][UID]["type"])[0]


def tact(kind="field"):
    logs = []
    t = T.Tactician(DB, log=logs.append)
    t.battle = {"kind": kind, "ai": "attacker"}
    return t, logs


def sent_line(t, uid=UID, wish="on"):
    """What twai_phalanx does when it wants a toggle: line + belief."""
    S = PH.state(t)
    S.keys.update(PH.phal_keys(DB, st["by_id"][uid]["type"]))
    S.belief[uid] = "off"
    out = []
    PH._send(t, S, uid, KEY, wish, "marches", out, 100)
    return S, out


PS.PHS1_ON = True
t, logs = tact()
S, out = sent_line(t)
other = "o=A1.5,ability,some_other_key"
r = PS.hold_abil(t, out + [other])
check("phalanx line kept in the hold", r == out and len(r) == 1, r)
check("belief equals what was sent (on)", S.belief[UID] == "on")
check("log line written", any(l.startswith("PHS1: kept phalanx line for A1.3") for l in logs), logs)
PS.hold_abil(t, out)
check("log once per unit", sum(1 for l in logs if l.startswith("PHS1: kept")) == 1)
check("non-phalanx ability line stays dropped", other not in r)
check("empty list stays empty", PS.hold_abil(t, []) == [])
check("a line of the wrong kind is dropped", PS.hold_abil(t, ["o=A1.3,move,10,20"]) == [])

# hands off: dropped, belief rolled back
t2, logs2 = tact()
S2, out2 = sent_line(t2)
t2.hands_off = {UID}
r2 = PS.hold_abil(t2, out2)
check("hands-off unit: line dropped", r2 == [], r2)
check("hands-off unit: belief rolled back to off", S2.belief[UID] == "off", S2.belief)

check("hands-off unit: no kept-log", not any("kept" in l for l in logs2))

# switch off: old drop, belief untouched by us
PS.PHS1_ON = False
t3, _ = tact()
S3, out3 = sent_line(t3)
check("switch off reproduces the old drop", PS.hold_abil(t3, out3) == [])
check("switch off: belief left as the old code had it", S3.belief[UID] == "on")
PS.PHS1_ON = True

# siege: no start hold there, old drop
t4, _ = tact("siege")
t4.siege_def = lambda: True
S4, out4 = sent_line(t4)
check("siege unchanged: dropped", PS.hold_abil(t4, out4) == [])

# outside the hold nothing changes: the hook is only on the hold line
src = open(os.path.join(MOD_CODE, "twai_general2.py"), encoding="utf-8").read()
check("hook only on the hold line", src.count("PHS.hold_abil(") == 1 and "if T.STARTPLAN_ON and self.hold_s(st):\n            plan, abil = SP.hold_plan(self.tac, st), PHS.hold_abil" in src)
check("no other change of the plain line", "plan, abil = self.tac.step(st, self.ex.status)" in src)

# junk
for junk in (None, [None], ["x"], ["o="], [123], ["o=A1.3,ability"]):
    try:
        res = PS.hold_abil(t, junk)
        check("junk %r does not raise" % (junk,), isinstance(res, list))
    except Exception as e:  # noqa
        check("junk %r does not raise" % (junk,), False, e)

if fails:
    print("RESULT phs1: %d FAILED: %s" % (len(fails), "; ".join(fails)))
    raise SystemExit(len(fails))
print("RESULT phs1: OK (0 errors)")
