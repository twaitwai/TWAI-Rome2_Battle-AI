"""test_twai_ng1_ability.py - NG1 fix 14.12. (b): the general flag by the rally/inspire ability. The bridge sets field 18
(general) of a unit to true when can_perform_special_ability(com_rally / com_inspire_unit) is true, for every new unit,
and writes cap gen_sa once the check answered; twai_genfind then takes the flag as the proof (several generals per army
key, none without one). Without gen_sa the old decision runs. Start: python twai_dev\\tests\\test_twai_ng1_ability.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import os
import re

import twai_exec as X
import twai_genfind as GF
import twai_tactics as T

MOD_CODE = os.path.dirname(os.path.abspath(__import__("twai_paths").__file__))   # runtime code (twai_mod/code)
SRC = open(os.path.join(MOD_CODE, "twai_battle4f.lua"), encoding="utf-8", errors="replace").read()
LINES = SRC.splitlines()
DB = T.UnitDB(os.path.join(MOD_CODE, "twai_units.json"))
fails = []


def check(name, ok, info=""):
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  " + str(info)))
    if not ok:
        fails.append(name)


def body(start_pat, end_pat):
    i = next((n for n, ln in enumerate(LINES) if re.search(start_pat, ln)), None)
    if i is None:
        return ""
    j = next((n for n in range(i + 1, len(LINES)) if re.search(end_pat, LINES[n])), len(LINES))
    return "\n".join(LINES[i:j + 1])


def state_text(units, cap=True, tick=100):
    """units: (id, kind, type, general flag); the other fields like the bridge."""
    ls = ["tick=%d" % tick, "phase=battle"]
    if cap:
        ls.append("cap=shot,zone,sa,rout" + (",gen_sa" if cap == "abil" else ""))
    for n, (uid, kind, typ, gen) in enumerate(units):
        ls.append("u=%s,%s,%s,%.1f,%.1f,0,120,false,false,1,false,true,false,0,0,20,false,%s,10.0,nil" % (
            uid, kind, typ, 10.0 * n, 0.0, "true" if gen else "nil"))
    return "\n".join(ls) + "\nend\n"


def run(units, cap):
    GF.LOG[:] = []
    GF.new_battle(DB)
    return X.parse_state(state_text(units, cap))


def gens(st, side=None):
    return sorted((u["id"] for u in st["units"] if u["general"] and (side is None or u["side"] == side)),
                  key=lambda g: int(g.rsplit(".", 1)[1]))


# ---------------------------------------------------------------- 1. Lua text
PROBE = body(r"^ng1_probe = function", r"^end\s*$")
CAPS = body(r"^caps_line = function", r"^end\s*$")
OKF = body(r"^ng1_ok = function", r"^end\s*$")
check("lua: ability sets the roster general flag", 'roster[id].gen = "true"' in PROBE
      and PROBE.find("if hit then") < PROBE.find('roster[id].gen = "true"'))
check("lua: check uncapped (no early return on a line cap)", "NG1_PROBE_CAP" not in SRC
      and not re.search(r"if ng1_lines\s*>=.*return end", PROBE))
check("lua: guard kept (newcall ng1probe, held marker)", 'newcall("ng1probe"' in PROBE
      and "ng1_hold = tick + NG1_PROBE_HOLD" in PROBE and "if g.off then return end" in PROBE)
check("lua: cap gen_sa only when the check answered and the kind is on",
      'if NG1_PROBE_ON and ng1_ok and ng1_ok() then on[#on + 1] = "gen_sa" end' in CAPS
      and "ng1_answered and" in OKF and "not newk.ng1probe.off" in OKF
      and "if v == true or v == false then ng1_answered = true end" in PROBE)

# ---------------------------------------------------------------- 2. check works (cap gen_sa)
REINF = [("A1.1", "cav", "Cel_Sword_Followers", True), ("A1.2", "inf", "Cel_Spear_Warriors", False),
         ("A1.9", "cav", "Cel_Appea_Gaedotos", True), ("A1.10", "inf", "Cel_Spear_Warriors", False),
         ("E1.1", "inf", "Rom_Hastati", False), ("E1.17", "cav", "Rom_General", True)]
st = run(REINF, "abil")
check("abil: A1.1 and A1.9 both generals, nothing else", gens(st) == ["A1.1", "A1.9", "E1.17"], gens(st))
check("abil: E1.1 (unit 1, no ability) is not the general", not st["by_id"]["E1.1"]["general"])
check("abil: is_general trusts the flags", T.Tactician.is_general(st["by_id"]["A1.9"])
      and not T.Tactician.is_general(st["by_id"]["A1.10"]))
line = next((ln for ln in GF.LOG if ln.startswith("General: A1 =")), "")
check("note: both listed in numeric order", line.startswith("General: A1 = A1.1 (Cel_Sword_Followers), A1.9 (Cel_Appea"
                                                            "_Gaedotos); rally/inspire ability"), GF.LOG)
check("note: one line per army", sum(ln.startswith("General: A1") for ln in GF.LOG) == 1, GF.LOG)
check("_unum sorts A1.9 before A1.10", hasattr(GF, "_unum")
      and sorted(["A1.10", "A1.9", "A1.2"], key=GF._unum) == ["A1.2", "A1.9", "A1.10"])

GAR = [("A1.1", "inf", "GAR_Ita_Garrisoned_Swordsmen", False), ("A1.2", "inf", "GAR_Ita_Town_Guard", False),
       ("E1.1", "cav", "Rom_General", True)]
st = run(GAR, "abil")
check("abil: garrison only -> none", gens(st, "A") == [] and st["nogen_armies"] == ["A1"], st["nogen_armies"])
check("abil: reason logged", "General: A1 has none (no rally/inspire ability)" in GF.LOG, GF.LOG)

MIXED = [("A1.1", "inf", "Ita_Hastati", False), ("A1.2", "inf", "GAR_Ita_Town_Guard", False),
         ("A1.3", "cav", "Rom_General_Guard_X", False), ("E1.1", "cav", "Rom_General", True)]
st = run(MIXED, "abil")
check("abil: mixed garrison, no X.1 fallback", not st["by_id"]["A1.1"]["general"], gens(st))
check("abil: a unit named *general* without the flag is no general", gens(st, "A") == [], gens(st))
check("abil: TWAI side without general", GF.side_without_general(st, "A") and GF.no_general(None, st))

# ---------------------------------------------------------------- 3. check does not work (no gen_sa): old behaviour
st = run(MIXED, True)
check("old: mixed army -> name match general (A1.3)", gens(st, "A") == ["A1.3"], gens(st))
st = run([("A1.1", "inf", "Ita_Hastati", False), ("A1.2", "inf", "GAR_Ita_Town_Guard", False)], True)
check("old: X.1 fallback kept", gens(st) == ["A1.1"] and "General: A1 = A1.1 (Ita_Hastati; unit 1 (fallback))" in GF.LOG,
      GF.LOG)
st = run(GAR, None)
check("old (no cap line): garrison only -> none, garrison reason",
      gens(st, "A") == [] and "General: A1 has none (settlement garrison only)" in GF.LOG, GF.LOG)
st = run(REINF, True)
check("old: flagged units still generals", gens(st, "A") == ["A1.1", "A1.9"], gens(st))

# ---------------------------------------------------------------- 4. mode change in the same battle
GF.LOG[:] = []
GF.new_battle(DB)
X.parse_state(state_text([("A1.1", "inf", "Ita_Hastati", False), ("A1.2", "inf", "Ita_Hastati", False)], True))
st = X.parse_state(state_text([("A1.1", "inf", "Ita_Hastati", False), ("A1.2", "inf", "Ita_Hastati", False)], "abil",
                              tick=101))
check("cache: gen_sa arriving later decides again (X.1 dropped)", gens(st) == [] and st["nogen_armies"] == ["A1"], gens(st))
check("state: gen_flag is the bridge field alone", st["by_id"]["A1.1"].get("gen_flag") is False
      and X.parse_state(state_text(GAR, "abil"))["by_id"]["E1.1"].get("gen_flag") is True)

# NG1 fix 15.12. (owner: rally and/or inspire, sometimes only one, sometimes something else): all com_* keys, one hit is enough
_keys = re.search(r"local NG1_KEYS = \{(.*?)\}", SRC, re.S)
_klist = re.findall(r'"(com_[a-z_]+)"', _keys.group(1)) if _keys else []
check("15.12.: NG1_KEYS holds every commander ability (28 com_* keys, rally and inspire first)",
      len(set(_klist)) == 28 and _klist[:2] == ["com_rally", "com_inspire_unit"], _klist)
check("15.12.: the check stops at the first ability hit", "if hit then break end" in SRC)

print("RESULT %d fails of NG1 ability checks" % len(fails) if fails else "RESULT NG1 ability: OK")
raise SystemExit(len(fails))
