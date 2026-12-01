"""test_twai_svodds.py - SV2 fix 19.11. (owner S6, game test 20261119_113034): the force ratio of twai_evadeodds.
Own foot never adds melee strength against a cavalry threat, helpers count only when they reach the rider before the
threat (its contact time + SV2_ODDS_SLACK_S), a shooter that does not join adds at most SV2_ODDS_SHOOT_CAP.
Replays 11:42:20 (A1.5 kept its task against the general E1.1, contact in 1.7 s, "A1.5+A1.3 52.8") and 11:34:26
("A1.5+A1.2 43.2", contact in 6.1 s). The module of commit 601c158 logs "A1.5+A1.3 52.8" and "A1.5+A1.2 43.4" for
the scenes of sections 2 and 3 (checked by hand 19.11.). Synthetic states (positions from twai_trace_log.txt, types from twai_units.json).
Start: python twai_dev/tests/test_twai_svodds.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import copy
import os

import twai_evadeodds as EO
import twai_gangpower as GP
import twai_skirmevade as SV
import twai_tactics as T

MOD_CODE = os.path.dirname(os.path.abspath(__import__("twai_paths").__file__))   # runtime code (twai_mod/code)
DB = T.UnitDB(os.path.join(MOD_CODE, "twai_units.json"))
T.H1_ON = False
fails = []
count = [0]


def check(name, ok, info=""):
    count[0] += 1
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  " + str(info)))
    if not ok:
        fails.append(name)


TYPES = {"A1.1": ("Rom_General", "cav"), "A1.2": ("Rom_Pedites_Extraordinarii_Early_Allied", "inf"),
         "A1.3": ("Rom_Principes_Early_Allied", "inf"), "A1.4": ("Rom_Hastati_Early_Allied", "inf"),
         "A1.5": ("AOR_9_Campanian_Cav", "cav"), "A1.6": ("Gre_Archers", "inf"), "E1.1": ("Gre_Royal_Cav", "cav"),
         "E1.3": ("GAR_Gre_Armed_Citizens", "inf"), "E1.5": ("Gre_Light_Cav", "cav"), "E1.6": ("Gre_Light_Cav", "cav")}


def unit(uid, x, z, men=100, **kw):
    typ, kind = TYPES[uid]
    u = {"id": uid, "side": uid[0], "type": typ, "kind": kind, "x": float(x), "z": float(z), "bearing": 0.0,
         "men": men, "routing": False, "moving": False, "visible": True, "ammo": None, "general": uid == "A1.1",
         "width": None, "hidden": False, "under_fire": False, "range": None, "idle": False, "ctl": True,
         "spear": False}
    u.update(kw)
    return u


class H1:
    def score(self, uid):
        return None

    def level(self, uid):
        return None

    def facts(self, uid):
        return {}

    def note(self, uid):
        return ""

    def update(self, tac, st):
        pass


def tactician(logs):
    t = T.Tactician(DB, log=logs.append)
    t.anchor, t.face = (4.0, -183.0), (4.0, 255.0)
    t.plan = {"intent": "x", "posture": "attack"}
    t.roles = {"A1.1": "general", "A1.2": "line1", "A1.3": "line1", "A1.4": "line2", "A1.5": "hammer_left"}
    t.phase, t.phase_since = "advance", 0
    t.gabil.avail, t.gabil.known = {}, True
    t.h1 = H1()
    return t


def scene(tick, us):
    return {"tick": tick, "phase": "battle", "units": us, "by_id": {u["id"]: u for u in us}, "buildings": {},
            "caps": {"skirmish", "fire", "melee"}, "pa1_field": True, "pj2_db": DB}


def hold(us, why, logs=None, tid=None):
    """EO.hold for rider A1.5 against the threat tid (default the first enemy) with the game's threat text."""
    tac = tactician(logs if logs is not None else [])
    st = scene(140, us)
    u, foes = st["by_id"]["A1.5"], tac.foes(st)
    e = st["by_id"][tid or next(x["id"] for x in us if x["side"] == "E")]
    t = (e, EO._d(EO._p(u), EO._p(e)), why)
    return t, EO.hold(tac, st, u, t, foes, 140), tac, st


def ratio(us, secs, tid):
    tac = tactician([])
    st = scene(140, us)
    return EO.ratio(tac, st, st["by_id"]["A1.5"], st["by_id"][tid], tac.foes(st), secs)


def rider(x, z, men=68):
    return unit("A1.5", x, z, men=men, ammo=133.0, range=85.0)


W1 = "closes in at 7.0 m/s, contact in 1.7 s"
W2 = "within reach: contact in 6.1 s at 10 m/s, standing"

# --- 1. Switches and the contact time of the threat
check("switches: SV2_ODDS_ON, ratio 1.5, slack 1.0 s, shooter cap 0.25", EO.SV2_ODDS_ON and EO.SV2_ODDS_R == 1.5
      and EO.SV2_ODDS_SLACK_S == 1.0 and EO.SV2_ODDS_SHOOT_CAP == 0.25)
e0 = unit("E1.1", 0, 100, 75)
check("contact time from SV1's forecast text: 1.7 s", abs(EO.ttc(None, (e0, 42.0, W1)) - 1.7) < 1e-9)
check("contact time from SV2's ring text: 6.1 s", abs(EO.ttc(None, (e0, 86.0, W2 + ", x", True)) - 6.1) < 1e-9)
check("contact time in melee contact: 0 s", EO.ttc(None, (e0, 20.0, "in melee contact")) == 0.0)
check("contact time without a text: (55 - 25) m / 10 m/s charge = 3 s",
      abs(EO.ttc(tactician([]), (e0, 55.0, "?")) - 3.0) < 1e-9)

# --- 2. Replay 11:42:20: the rider evaded behind A1.3 (trace 11:42:17: rider (-5,-12), A1.3 (16,-61)), now 35 m from
# A1.3, the general E1.1 42 m from the rider closing in (76 m from A1.3)
G1 = [rider(5, -28), unit("E1.1", 5, 14, 75), unit("A1.1", 35, -171, 75), unit("A1.2", -11, -69, 150),
      unit("A1.3", 16, -61, 150, ammo=150.0), unit("A1.4", 43, -127, 150, ammo=150.0)]
check("root cause: spears A1.3 against cavalry E1.1 alone are worth more than 1.5 (the 52.8 of the game log)",
      GP.strength(tactician([]), G1[4], G1[1]) > EO.SV2_ODDS_R, GP.strength(tactician([]), G1[4], G1[1]))
logs = []
t, got, tac, st = hold(G1, W1, logs)
check("11:42:20: the rider evades the general (the threat is returned), no 'keeps its task' log",
      got is t and not any("keeps its task" in l for l in logs), (got, logs))
k, team, helpers = ratio(G1, 1.7, "E1.1")
check("11:42:20: ratio below 1.5, the team is the rider alone (no foot)", k < 1.5
      and [x["id"] for x in team] == ["A1.5"], (k, [x["id"] for x in team]))
G1b = copy.deepcopy(G1)
G1b[3].update(x=5.0, z=-38.0)   # pike foot A1.2 10 m from the rider: in time, still no melee strength
k2, team2, _ = ratio(G1b, 1.7, "E1.1")
check("own pike foot 10 m from the rider adds no melee strength against cavalry", abs(k2 - k) < 1e-9
      and "A1.2" not in [x["id"] for x in team2], (k, k2))

# --- 3. Replay 11:34:26: the rider evaded behind A1.2 (trace 11:34:22: rider (-21,-30), A1.2 (-11,-91)), now 31 m from
# A1.2, the general standing 86 m away (contact in 6.1 s)
G2 = [rider(-15, -60), unit("E1.1", -15, 26, 75), unit("A1.1", 49, -183, 75), unit("A1.2", -11, -91, 150),
      unit("A1.3", 16, -91, 150, ammo=150.0), unit("A1.4", 52, -137, 150, ammo=150.0)]
check("root cause: pike foot A1.2 against E1.1 alone is worth more than 1.5 (the 43.2 of the game log)",
      GP.strength(tactician([]), G2[3], G2[1]) > EO.SV2_ODDS_R)
t, got, _, _ = hold(G2, W2)
k, team, _ = ratio(G2, 6.1, "E1.1")
check("11:34:26: the rider evades the general, A1.2 not in the team", got is t and "A1.2" not in [x["id"] for x in team],
      (got, [x["id"] for x in team]))

# --- 4. Full SV.apply at 11:42:20: the rider escapes
tac = tactician(logs := [])
st = scene(143, G1)
tac.tick, tac.notes = 143, {}
tac.poshist["E1.1"] = [(143 - s, 5.0, 14.0 + 7.0 * s) for s in range(3, -1, -1)]
WAIT = {"name": "Hammer left waits", "units": ["A1.5"], "task": "move", "to": [-120.0, -150.0], "shape": "line",
        "face": [-120.0, 150.0], "run": False, "engage_within_m": 60}
gs = [copy.deepcopy(WAIT)]
SV.apply(tac, st, gs, tac.foes(st))
g = {x: grp for grp in gs for x in grp["units"]}["A1.5"]
check("SV.apply 11:42:20: 'Escape SV1 A1.5', no S6 hold", g["name"] == "Escape SV1 A1.5"
      and not any("keeps its task" in l for l in logs), (g["name"], logs))

# --- 5. Own cavalry helper: in time it counts, too far it does not (weak enemy rider, 60 light cavalry)
W3 = "closes in at 6.0 m/s, contact in 1.7 s"
LT = [rider(0, 0), unit("E1.5", 0, 42, 60)]
t, got, _, _ = hold(LT, W3)
check("weak rider (60 light cav) against the rider alone (about 1.0): evade", got is t)
logs = []
t, got, _, _ = hold(LT + [unit("A1.1", 0, -40, 75)], W3, logs)
check("own general 40 m behind the rider joins within 1.7 + 1 s: no evade",
      got is None and any(l.startswith("SV2: A1.5 keeps its task against E1.5 (") for l in logs), logs)
check("log names the team and the ratio ('own A1.5+A1.1 x E1.5 ratio')",
      any("own A1.5+A1.1 x E1.5 ratio " in l and "S6, 1.5 needed" in l for l in logs), logs)
t, got, _, _ = hold(LT + [unit("A1.1", 0, -70, 75)], W3)
check("own general 70 m away (joined under the old 5 s lead, not before the threat): evade", got is t)
t, got, _, _ = hold(LT + [unit("A1.1", 0, -40, 75), unit("E1.3", 0, -55, 100)], W3)
check("own general in melee with another enemy does not count: evade", got is t)

# --- 6. Shooters are capped, enemy helpers follow the same time rule
sh = [rider(-5, -12), unit("E1.1", -5, 30, 75)]
k0, _, _ = ratio(sh, 1.7, "E1.1")
arch = unit("A1.6", -5, -80, 120, ammo=50.0, range=165.0)
k1, team, _ = ratio(sh + [arch], 1.7, "E1.1")
check("own archers in range add at most 0.25 (capped, not their matchup)",
      0 < k1 - k0 <= EO.SV2_ODDS_SHOOT_CAP + 1e-9 and "A1.6" in [x["id"] for x in team], (k0, k1))
t, got, _, _ = hold(LT[:1] + [unit("E1.5", 0, 42, 30), unit("E1.6", 10, 45, 40)], W3, tid="E1.5")
check("weak rider (30) plus an enemy rider joining in time: evade", got is t)
t, got, _, _ = hold(LT[:1] + [unit("E1.5", 0, 42, 30), unit("E1.6", 0, 70, 40)], W3, tid="E1.5")
check("weak rider (30), the second enemy rider 70 m away (in the old 5 s lead, not before the threat): no evade", got is None)

# --- 7. Unwanted melee contact, foot threats, switch off
t, got, _, _ = hold([rider(0, 0), unit("E1.5", 0, 20, 30)], "in melee contact")
check("melee contact with a weak rider (30, about 2 x): no evade", got is None)
t, got, _, _ = hold([rider(0, 0), unit("E1.1", 0, 20, 75)], "in melee contact")
check("melee contact with the general: evade", got is t)
t, got, _, _ = hold([rider(0, 0), unit("E1.3", 0, 50, 100)], "closes in at 4.0 m/s, contact in 6.0 s")
check("closing enemy foot: no odds check, the threat stays", got is t)
EO.SV2_ODDS_ON = False
t, got, _, _ = hold(LT + [unit("A1.1", 0, -40, 75)], W3)
EO.SV2_ODDS_ON = True
check("switch off: the threat is returned unchanged", got is t)

print("%d checks, %d failed" % (count[0], len(fails)))
raise SystemExit(len(fails))
