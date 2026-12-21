"""test_twai_lg1.py - LG1 (21.12.): ladder and tower carriers go to the game AI when TWAI's wall assault cannot work
(owner rule of the rams: let the game do what TWAI does not manage). Owner game test 20261221_134418: every ladder order
said "unknown building 28129" (map 28146 buildings, game 28107), the carriers were dropped after 60 s and never moved.
Checks the module (twai_ladgame) and its hooks in twai_siege.
Start: python twai_dev\\tests\\test_twai_lg1.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import os

import twai_ladgame as LG
import twai_mapfp as F

MOD_CODE = os.path.dirname(os.path.abspath(__import__("twai_paths").__file__))
fails = []


def check(name, ok, info=""):
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  " + str(info)))
    if not ok:
        fails.append(name)


class City:
    def __init__(self, n):
        self.buildings = [{}] * n


class Model:
    def __init__(self, n):
        self.city = City(n)


class Tac:
    def __init__(self, n):
        self.city, self.logs = Model(n), []

    def log(self, s):
        self.logs.append(s)


class SA:
    def __init__(self, n=28146):
        self.tac = Tac(n)
        self.kinds = {"A1.2": "tower", "A1.3": "ladder", "A1.4": "unknown", "A1.5": "ram"}
        self.veh_crew = {7: "A1.6"}


_read = F.read


def live(n):
    F.read = lambda gd, *a, **k: {"count": n, "items": []}


def job(what="wall piece", k=28129, **kw):
    j = {"what": what, "k": k, "since": 5}
    j.update(kw)
    return j


# ---------------------------------------------------------------- A. the map's numbers are not the game's
live(28107)
sa = SA()
check("A1 owner game test: map 28146 buildings, game 28107: unsure, one log line", LG.unsure(sa) is True and LG.unsure(sa)
      and sum("the city map has 28146 buildings, the game 28107" in s for s in sa.tac.logs) == 1, sa.tac.logs)
j = job()
check("A2 a ladder carrier on a wall piece goes to the game AI at once (release group), the job stays",
      LG.hand(sa, j, {"id": "A1.3"}, 9) and j.get("game") == 9 and any("A1.3 takes its ladder" in s for s in sa.tac.logs))
check("A3 tower, unknown guess and a vehicle crew go too", all(LG.hand(sa, job(), {"id": i}, 9) for i in ("A1.2", "A1.4", "A1.6")))
check("A4 a gate job (ram) keeps its own rules", not LG.hand(sa, job("gate", 11), {"id": "A1.5"}, 9))
check("A5 a foot unit without equipment is no carrier", not LG.hand(sa, job(), {"id": "A1.9"}, 9))
live(28146)
sa = SA()
check("A6 numbers fit (same count): no hand-over, TWAI's own assault", not LG.unsure(sa) and not LG.hand(sa, job(), {"id": "A1.3"}, 9))
F.read = lambda gd, *a, **k: "no twai_buildings_map.txt"
sa = SA()
check("A7 no fingerprint: not unsure (TWAI's assault as before)", LG.unsure(sa) is False)
F.read = lambda gd, *a, **k: 1 / 0
sa = SA()
check("A8 an error in the read: not unsure, no exception", LG.unsure(sa) is False)

# ---------------------------------------------------------------- B. the carrier did not get on
live(28146)
sa = SA()
check("B0 numbers fit: a carrier that only looked narrow keeps the old drop (it may have no equipment)",
      not LG.refuse(sa, job(), "A1.3", 70, "x"))
live(28107)
sa = SA()
j = job()
check("B1 numbers unsure: a carrier that did not move in 60 s goes to the game AI (not 'waits with the others')",
      LG.refuse(sa, j, "A1.3", 70, "did not move in 60 s") and j["game"] == 70
      and any("A1.3 did not move in 60 s at wall piece 28129: its ladder goes to the game AI" in s for s in sa.tac.logs))
check("B2 only once: a job already with the game AI is not handed again", not LG.refuse(sa, j, "A1.3", 80, "x"))
live(28146)
check("B2b numbers fit: the crew of a live vehicle goes to the game AI", LG.refuse(SA(), job(), "A1.6", 70, "x"))
check("B3 a foot unit without equipment is dropped as before", not LG.refuse(sa, job(), "A1.9", 70, "x"))
check("B4 a gate job is not touched", not LG.refuse(sa, job("gate", 11), "A1.5", 70, "x"))
check("B5 keep: a wall piece job with the game AI gets no TWAI check; a gate job or one without game does",
      LG.keep(j) and not LG.keep(job()) and not LG.keep(job("gate", 11, game=5)))
LG.LG1_ON = False
check("B6 switch off: no hand-over, no refuse, no keep", not LG.hand(SA(), job(game=3), {"id": "A1.3"}, 9)
      and not LG.refuse(SA(), job(), "A1.3", 70, "x") and not LG.keep(job(game=3)))
LG.LG1_ON = True
F.read = _read

# ---------------------------------------------------------------- C. hooks
src = open(os.path.join(MOD_CODE, "twai_siege.py"), encoding="utf-8").read()
i_hand, i_game = src.find('__import__("twai_ladgame").hand('), src.find('        if j.get("game"):\n            add({"name": "Ram %s"')
check("C1 _carrier_group: the LG1 release comes before the ram game group and before the claim and assault orders",
      0 < i_hand < i_game and src.find('"task": "release"},\n                "sets up its %s at wall piece %d with the game AI (LG1)"') > 0)
i_keep, i_up = src.find('__import__("twai_ladgame").keep(j)'), src.find("if self.is_up(u, now)")
check("C2 _update_job: keep comes after the climb check (TWAI takes a climbed unit back) and before the claim",
      0 < i_up < i_keep < src.find('        if j.get("claim"):\n            ci, t0 = j["claim"]'))
check("C3 both drop places (60 s no move, 45 s at the wall) ask refuse first",
      src.count('__import__("twai_ladgame").refuse(') == 2)
lua = open(os.path.join(MOD_CODE, "twai_battle4f.lua"), encoding="utf-8").read()
check("C4 the bridge wall scan is off by default (twai_wallscan_on.txt; a bridge without WSC1 has none), at= is off in Python",
      ("twai_wallscan_on.txt" in lua or "WSC1" not in lua) and __import__("twai_wallkey").WSC1_ON is False)
print("RESULT lg1: %s (%d checks, %d failures)" % ("OK" if not fails else "FAIL", 20, len(fails)))
raise SystemExit(len(fails))
