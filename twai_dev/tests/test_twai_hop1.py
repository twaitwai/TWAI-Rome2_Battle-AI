"""test_twai_hop1.py - HOP1 (owner 25.11.): Triarii are hoplites, between pikes and plain spears. Hoplites (json role
pike_inf without a pike, twai_pikes.label "spear phalanx") are no pikes where a rule means real pikes: an elephant may
charge them head on (large.3), the logs say "hoplites". Foot still never charges their front (spears.17, LV4), riders
never (cavalry.20), PHX1 still puts own hoplites into the block. Switch twai_pikes.HOP1_ON off: the old role tests.
Synthetic units in metres, types from twai_units.json (Gre_Bronze_Shield_Pike is a real pike).
Start: python twai_dev\\tests\\test_twai_hop1.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import os

import twai_elephant as EL
import twai_elshock as ES
import twai_escape as ESC
import twai_localreview as LR
import twai_pikes as PK
import twai_pikewall as PKW
import twai_tactics as T

MOD_CODE = os.path.dirname(os.path.abspath(__import__("twai_paths").__file__))   # runtime code (twai_mod/code)
DB = T.UnitDB(os.path.join(MOD_CODE, "twai_units.json"))
fails = []
N = [0]


def check(name, ok, info=""):
    N[0] += 1
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  " + str(info)))
    if not ok:
        fails.append(name)


TYP = {"tri": ("Rom_Triarii", "inf"), "hop": ("Gre_Hoplites", "inf"), "pike": ("Gre_Bronze_Shield_Pike", "inf"),
       "hast": ("Rom_Hastati", "inf"), "cav": ("Gre_Royal_Cav", "cav"),
       "ele": ("3c_Sas_Armoured_Indian_War_Elephants", "other")}


def unit(uid, typ, x, z, bearing=None, men=120):
    t, kind = TYP[typ]
    side = uid[0]
    return {"id": uid, "side": side, "type": t, "kind": kind, "x": float(x), "z": float(z),
            "bearing": (0.0 if side == "A" else 180.0) if bearing is None else bearing, "men": men, "routing": False,
            "moving": False, "visible": True, "ammo": None, "general": False, "width": 30.0, "hidden": False,
            "under_fire": False, "range": None, "idle": False, "ctl": True, "spear": False}


def tactician():
    t = T.Tactician(DB, log=lambda l: None)
    t.anchor, t.face = (0.0, 0.0), (0.0, 300.0)
    t.plan = {"intent": "x", "posture": "defend"}
    t.roles = {}
    t.phase, t.phase_since = "engage", 0
    t.gabil.avail, t.gabil.known = {}, True
    return t


def record(typ):
    """A LV review record as unit_line writes it: class = twai_pikes.label, else the json role."""
    d = DB.get(TYP[typ][0]) or {}
    return {"class": PK.label(DB, d) or d.get("role"), "kind": TYP[typ][1]}


tac = tactician()
REACH = T.CONTACT * EL.CONTACT_K
# enemies face -z (bearing 180) at z 60; an elephant at (0, 0) stands straight in their front, one at (60, 60) at the side
tri, hop, pik, hast = unit("E1.2", "tri", 0, 60), unit("E1.3", "hop", 0, 60), unit("E1.4", "pike", 0, 60), \
    unit("E1.5", "hast", 0, 60)
ele, ele_side, rider = unit("A1.9", "ele", 0, 0), unit("A1.8", "ele", 60, 60, bearing=270.0), unit("A1.7", "cav", 0, 20)

# 1 to 3: labels and the pike test
check("H1 Triarii and Gre_Hoplites are labelled spear phalanx",
      PK.label(DB, DB.get("Rom_Triarii")) == "spear phalanx" and PK.label(DB, DB.get("Gre_Hoplites")) == "spear phalanx")
check("H2 Triarii and Gre_Hoplites are no pikes, Gre_Bronze_Shield_Pike is",
      not PK.pike(DB, "Rom_Triarii") and not PK.pike(DB, "Gre_Hoplites") and PK.pike(DB, "Gre_Bronze_Shield_Pike"))
check("H3 switch on by default", PK.HOP1_ON is True)

# 4 to 9: elephants (large.3): only real pikes from the side or the rear
check("H4 twai_elephant.is_pike: hoplites no, real pikes yes",
      not EL.is_pike(tac, tri) and not EL.is_pike(tac, hop) and EL.is_pike(tac, pik))
check("H5 anti_elephant: Triarii and hoplites are normal elephant targets",
      not EL.anti_elephant(tac, tri) and not EL.anti_elephant(tac, hop) and EL.anti_elephant(tac, pik))
ok_t = ES.allowed(tac, ele, tri, [ele], REACH)
check("H6 EL2: an elephant in front of Triarii charges them head on", ok_t[0] and ok_t[1] is None, ok_t)
ok_p = ES.allowed(tac, ele, pik, [ele], REACH)
check("H7 EL2: an elephant never charges a real pike front", not ok_p[0] and "front" in ok_p[2], ok_p)
check("H8 EL2: an elephant at the side of the pikes may charge", ES.allowed(tac, ele_side, pik, [ele_side], REACH)[0])
_es = ES.ELSHOCK_ON
try:
    ES.ELSHOCK_ON = False
    E = EL.Elephants()
    a_t = E.allowed(tac, {"tick": 10}, ele, tri, [ele], REACH)
    a_p = E.allowed(tac, {"tick": 10}, ele, pik, [ele], REACH)
finally:
    ES.ELSHOCK_ON = _es
check("H9 E1 (EL2 off): Triarii straight in, a lone pike front refused",
      a_t[0] and a_t[1] is None and not a_p[0], (a_t, a_p))

# 10: log words
check("H10 log word: pikes, hoplites, spears",
      (PK.word(DB, "Gre_Bronze_Shield_Pike", "pike_inf"), PK.word(DB, "Rom_Triarii", "pike_inf"),
       PK.word(DB, "Rom_Hastati", "spear_inf")) == ("pikes", "hoplites", "spears"))

# 11 and 12: foot never into a hoplite front (LV4, spears.17), riders never (cavalry.20)
check("H11 foot: the Triarii front stays forbidden, plain spears are no bar",
      LR.hard_front(record("tri")) and LR.hard_front(record("pike")) and not LR.hard_front(record("hast")))
check("H12 riders: Triarii are a spear front (review and the braced cone)",
      LR.spearish(record("tri")) and ESC.braced(tac, tri, rider) and ESC.braced(tac, pik, rider))

# 13: PHX1 puts own Triarii and hoplites into the block with the pikes
own = [unit("A1.2", "tri", -40, 0), unit("A1.3", "hop", 0, 0), unit("A1.4", "pike", 40, 0), unit("A1.5", "hast", 80, 0)]
st = {"tick": 10, "phase": "battle", "units": own, "by_id": {u["id"]: u for u in own}, "buildings": {}}
wp = sorted(u["id"] for u in PKW.wall_pikes(tac, st, []))
check("H13 PHX1: own Triarii and hoplites stand in the block with the pikes, plain spears not",
      wp == ["A1.2", "A1.3", "A1.4"] and PKW.is_hoplite(tac, own[0]), wp)

# 16: the shared CMD9 commit rule: elephants and chariots (owner 25.11.) may take a Triarii sector, not real pikes
import twai_cmdeleph as C9A
est = {"by_id": {e["id"]: e for e in (tri, hop, pik)}}
brd = {"sectors": {"left": {"enemy": ["E1.2"]}, "mid": {"enemy": ["E1.3"]}, "right": {"enemy": ["E1.4"]}}}
tk = [(s, k, C9A.takes(tac, est, brd, s, k)) for s in ("left", "mid", "right") for k in ("elephants", "chariots")]
check("H16 commit rule: elephants and chariots take Triarii and hoplites, nobody takes real pikes",
      [x[2] for x in tk] == [True, True, True, True, False, False] and EL.pike_or_hoplite(tac, tri)
      and not EL.pike_or_hoplite(tac, hast), tk)

# 14 and 15: switch off gives the old behaviour
try:
    PK.HOP1_ON = False
    off_ae = EL.anti_elephant(tac, tri)
    off_es = ES.allowed(tac, ele, tri, [ele], REACH)
    off_w = PK.word(DB, "Rom_Triarii", "pike_inf")
finally:
    PK.HOP1_ON = True
check("H14 switch off: Triarii count as pikes for elephants again (old role test)",
      off_ae and not off_es[0], (off_ae, off_es))
check("H15 switch off: old log word pikes; back on: hoplites", off_w == "pikes"
      and PK.word(DB, "Rom_Triarii", "pike_inf") == "hoplites" and not EL.anti_elephant(tac, tri))

print("HOP1: %d checks, %d failed" % (N[0], len(fails)))
raise SystemExit(len(fails))
