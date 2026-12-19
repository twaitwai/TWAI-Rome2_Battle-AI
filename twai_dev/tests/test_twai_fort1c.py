"""test_twai_fort1c.py - FORT1c fix 19.12. (owner game test 20261219_125341): the AI attacks a fortify-stance army and only
one of his units is seen at the decision (the rest hidden inside the palisade): twai_fort.judge still says "attacker".
Start: python twai_dev/tests/test_twai_fort1c.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import sys

import twai_fort as F

fails = []


def check(name, ok, info=""):
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  " + str(info)))
    if not ok:
        fails.append(name)


class M:
    """A square palisade (-50..50) inside the defender zone (-100..100); the attacker zone is a band at z 300..500."""
    def_zone = "d"
    zones = {"d": [[(-100, -100), (100, -100), (100, 100), (-100, 100)]],
             "a": [[(-400, 300), (400, 300), (400, 500), (-400, 500)]]}

    @staticmethod
    def inside_tol(p):
        return abs(p[0]) <= 50 and abs(p[1]) <= 50


own = [(x, 400.0) for x in range(-200, 200, 20)]    # 20 AI units, all in the attacker zone
his1 = [(0.0, 0.0)]                                   # one seen defender inside the palisade
his2 = [(0.0, 0.0), (10.0, 10.0)]
side, txt = F.judge(M, own, his1)
check("01 we attack, one seen defender inside, own army fully outside in the attacker zone: attacker", side == "attacker", txt)
side, _ = F.judge(M, own, his2)
check("02 two seen defenders inside: attacker (as before)", side == "attacker", side)
side, _ = F.judge(M, own + [(0.0, 20.0)], his1)
check("03 one own unit inside the palisade: one seen defender is not enough (no guess)", side is None, side)
side, _ = F.judge(M, own, [(0.0, 400.0)])
check("04 the one seen enemy stands outside: no fort battle", side is None, side)
F.FORT1C_ON = False
side, _ = F.judge(M, own, his1)
F.FORT1C_ON = True
check("05 switch off: one seen defender is not enough (old rule)", side is None, side)
side, _ = F.judge(M, [(0.0, 0.0), (10.0, 10.0)], [(0.0, 400.0)])
check("06 we defend inside, his seen unit in the attacker zone: defender (unchanged)", side == "defender", side)

print("\nRESULT fort1c: %s (6 checks, %d failed)" % ("OK" if not fails else "FAIL", len(fails)))
sys.exit(len(fails))
