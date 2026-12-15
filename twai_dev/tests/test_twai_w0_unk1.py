"""test_twai_w0_unk1.py - W0.2: UNK1 guess accuracy on the known unit keys, and the spear / pike modules ask the
guessed role for a type without unit data (UNK1_SPEAR_ON). Start: python twai_dev\\tests\\test_twai_w0_unk1.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import os

import twai_tactics as T
import twai_pikes as PK
import twai_spearguard as SPG
import twai_pikewall as PKW
import twai_genrescue2 as GR2
import twai_citywall2 as CW2
import twai_mcover as MC
import twai_unk1_eval as EV

fails = []


def check(name, ok, info=""):
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  " + str(info)))
    if not ok:
        fails.append(name)


MOD_CODE = os.path.dirname(os.path.abspath(__import__("twai_paths").__file__))
DATA = os.path.join(os.path.dirname(MOD_CODE), "data", "twai_units_dei.json")


class Tac:
    def __init__(self, data=None):
        self.db = T.UnitDB(data=data if data is not None else {"Rom_Hastati": {"role": "melee_inf", "spear": False},
                                                                  "Rom_Triarii": {"role": "spear_inf", "spear": True}})


def unit(typ, kind="inf", uid="E1"):
    return {"id": uid, "type": typ, "kind": kind, "side": uid[0], "x": 0.0, "z": 0.0, "bearing": 0.0, "men": 100,
            "spear": False}


# ---- 1. accuracy on the known keys (the unit data is the ground truth)
if os.path.exists(DATA):
    res, wrong = EV.evaluate(DATA)
    n = res["n"]
    check("accuracy: unit data read (> 5000 keys)", n > 5000, n)
    check("strict accuracy of guess or fallback >= 0.73 (old fallback alone about 0.51)", res["strict_ok"] / n >= 0.73,
          res["strict_ok"] / n)
    check("family accuracy (spear, missile, rider alike) >= 0.84", res["family_ok"] / n >= 0.84, res["family_ok"] / n)
    check("guess beats the old fallback strict and family",
          res["strict_ok"] > res["old_strict_ok"] and res["family_ok"] > res["old_family_ok"])
    check("spear / pike recall >= 0.68, false spears <= 60",
          res["spear_tp"] / (res["spear_tp"] + res["spear_fn"]) >= 0.68 and res["spear_fp"] <= 60,
          (res["spear_tp"], res["spear_fn"], res["spear_fp"]))
    check("a guess is right in more than 85 percent of the keys it dares to answer",
          1 - res["guess_wrong"] / res["guessed"] > 0.85, res["guess_wrong"] / res["guessed"])
else:
    print("SKIP  accuracy checks: unit data file not found (%s); not counted as a pass" % DATA)

# ---- 2. Pantheon-like and other mod keys
for typ, kind, want in (("Pan_Pezhetairoi_Phalanx", "inf", "pike_inf"), ("Pan_Hoplites_Spear", "inf", "spear_inf"),
                        ("Pan_Thureophoroi", "inf", "spear_inf"), ("Pan_Peltastai", "ranged", "javelin_inf"),
                        ("Pan_Toxotai_Cretan", "ranged", "missile_inf"), ("Pan_Hippeis_Horse_Archers", "cav", "missile_cav"),
                        ("Pan_Scorpio_Ballista", "ranged", "artillery"),
                        ("Thr_Bowmen_Five_Dbl_Scorpio", "ranged", "missile_inf"),   # ship marines, not a Scorpio engine
                        ("Rom_Dart_Slingers", "ranged", "missile_inf"), ("Ger_Swordsmen", "inf", "melee_inf"),
                        ("Syr_Levies", "inf", "spear_inf"), ("Pan_Hippeis", "cav", None)):
    g = T.guess_role(typ, kind)
    check("guess_role %s (%s): %s" % (typ, kind, want), g == want, g)

# ---- 3. the spear modules see an unknown hoplite or pike with the switch on, not with it off
tac = Tac()
hop, pik, ske = unit("Pan_Hoplitai_Spear"), unit("Pan_Pezhetairoi"), unit("Pan_Peltastai", "ranged")
T.UNK1_SPEAR_ON = True
check("SPEAR_ON: spear_db sees the unknown hoplite and pike, not the peltast",
      SPG.spear_db(tac, hop) and SPG.spear_db(tac, pik) and not SPG.spear_db(tac, ske))
check("SPEAR_ON: is_spear sees the guessed role of a type without data", T.is_spear({}, tac.db.role_of(hop)))
check("SPEAR_ON: twai_pikes.pike sees the unknown pike, the hoplite is no pike",
      PK.pike(tac.db, "Pan_Pezhetairoi") and not PK.pike(tac.db, "Pan_Hoplitai_Spear"))
check("SPEAR_ON: unk_kind hoplite / pike / None",
      (PK.unk_kind(tac.db, "Pan_Hoplitai_Spear"), PK.unk_kind(tac.db, "Pan_Pezhetairoi"),
       PK.unk_kind(tac.db, "Pan_Peltastai")) == ("hoplite", "pike", None))
check("SPEAR_ON: is_hoplite in pikewall and genrescue2, kind in citywall2",
      PKW.is_hoplite(tac, hop) and GR2.is_hoplite(tac, hop) and CW2.kind(tac, hop) == "hoplite"
      and CW2.kind(tac, pik) == "pike")
check("SPEAR_ON: mcover treats the unknown spear as a spear escort", MC._spear_unit(tac, hop))
T.UNK1_SPEAR_ON = False
tac = Tac()
check("SPEAR_OFF: spear_db no longer sees them", not SPG.spear_db(tac, hop) and not SPG.spear_db(tac, pik))
check("SPEAR_OFF: is_spear false for a guessed role without data", not T.is_spear({}, tac.db.role_of(hop)))
check("SPEAR_OFF: pike, unk_kind, is_hoplite, citywall2 kind, mcover as before",
      not PK.pike(tac.db, "Pan_Pezhetairoi") and PK.unk_kind(tac.db, "Pan_Hoplitai_Spear") is None
      and not PKW.is_hoplite(tac, hop) and not GR2.is_hoplite(tac, hop) and CW2.kind(tac, hop) == "sword"
      and not MC._spear_unit(tac, hop))
T.UNK1_SPEAR_ON = True

# the master switch UNK1_ON off: the guessed role is gone, so UNK1_SPEAR_ON alone shows nothing (state before UNK1)
_old_master = T.UNK1_ON
try:
    T.UNK1_ON = False
    T.UNK1_SPEAR_ON = True
    tac_m = Tac()
    check("UNK1_ON off (SPEAR_ON on): no unknown hoplite or pike is seen as a spear",
          not SPG.spear_db(tac_m, hop) and not SPG.spear_db(tac_m, pik) and not MC._spear_unit(tac_m, hop),
          (SPG.spear_db(tac_m, hop), SPG.spear_db(tac_m, pik)))
finally:
    T.UNK1_ON = _old_master
    T.UNK1_SPEAR_ON = True

# ---- 4. known types unchanged, ships still ships
tac = Tac()
check("known type with data: spear flag decides, switch off or on",
      all(SPG.spear_db(Tac(), unit("Rom_Triarii")) and not SPG.spear_db(Tac(), unit("Rom_Hastati"))
          for T.UNK1_SPEAR_ON in (True, False)))
T.UNK1_SPEAR_ON = True
check("known type with data: is_spear keeps json flag and role (switch off too)",
      T.is_spear({"spear": True}, "melee_inf") and T.is_spear({"role": "spear_inf"}, "spear_inf")
      and not T.is_spear({"role": "melee_inf"}, "melee_inf"))
T.UNK1_SPEAR_ON = False
check("switch off: a type WITH data and a spear role is still a spear", T.is_spear({"role": "spear_inf"}, "spear_inf"))
T.UNK1_SPEAR_ON = True
pk = []
for T.UNK1_SPEAR_ON in (True, False):
    d2 = Tac({"Pan_Pezhetairoi": {"role": "melee_inf"}}).db      # a key that looks like a pike, but WITH data
    pk.append((PK.pike(d2, "Pan_Pezhetairoi"), PK.unk_kind(d2, "Pan_Pezhetairoi")))
T.UNK1_SPEAR_ON = True
check("a pike-looking key WITH data: the data decides (no pike), switch on or off", pk == [(False, None)] * 2, pk)
check("ships without data stay role ship",
      tac.db.role_of({"type": "Afr_Archers_Five", "kind": "ship"}) == "ship"
      and tac.db.role_of({"type": "Pan_Pezhetairoi_Trireme", "kind": "ship"}) == "ship")

print("RESULT: %s (%d failed)" % ("OK" if not fails else "FAILED", len(fails)))
raise SystemExit(len(fails))
