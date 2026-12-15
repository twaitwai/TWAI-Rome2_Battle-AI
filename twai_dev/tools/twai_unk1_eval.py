"""UNK1 eval: how often guess_role(type key, bridge kind) matches the real role of the unit data.
Usage: python twai_dev\\tools\\twai_unk1_eval.py [units json ...] [-v]   (default: the dei and dei_naval sets)"""
import sys, os, json, collections
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "twai_mod", "code"))
import twai_tactics as T

CAV_ROLES = ("shock_cav", "melee_cav", "missile_cav", "general_cav")


def kind_for(d):
    """The kind the bridge reports: is_cavalry -> cav, else inf (exec turns missile foot into ranged)."""
    return "cav" if d.get("category") == "cavalry" or d.get("role") in CAV_ROLES else "inf"


SHIP_WORDS = ("trireme", "quadreme", "quinquereme", "hemiolia", "galley", "penteres", "bireme", "liburn", "_ship")
FAMILY = {"pike_inf": "spear", "spear_inf": "spear", "javelin_inf": "missile", "missile_inf": "missile",
          "shock_cav": "cav", "melee_cav": "cav", "general": "cav"}   # families that tactics treat alike (is_spear / is_missile)


def fallback(kind):
    """The bridge-kind role of a unit type without data before UNK1."""
    return {"cav": "shock_cav", "ranged": "missile_inf"}.get(kind, "melee_inf")


def evaluate(path, verbose=False):
    data = json.load(open(path, encoding="utf-8"))
    data = data.get("units", data) if isinstance(data, dict) and "units" in data else data
    res = collections.Counter()
    wrong = collections.Counter()
    for key, d in data.items():
        real = d.get("role") if isinstance(d, dict) else None
        if not real or any(w in key.lower() for w in SHIP_WORDS):
            continue
        kind = kind_for(d)
        if kind == "inf" and real in ("missile_inf", "javelin_inf"):
            kind = "ranged"       # exec turns missile foot into ranged
        g = T.guess_role(key, kind)
        eff = g or fallback(kind)
        res["n"] += 1
        res["guessed" if g else "fallback"] += 1
        res["strict_ok"] += eff == real
        res["family_ok"] += FAMILY.get(eff, eff) == FAMILY.get(real, real)
        res["old_strict_ok"] += fallback(kind) == real
        res["old_family_ok"] += FAMILY.get(fallback(kind), fallback(kind)) == FAMILY.get(real, real)
        if g and g != real:
            res["guess_wrong"] += 1
            wrong[(real, g)] += 1
            if verbose:
                print("WRONG", key, real, "->", g)
        # spear detection (is_spear): precision and recall of the effective role
        rs, es = real in ("spear_inf", "pike_inf"), eff in ("spear_inf", "pike_inf")
        res["spear_tp"] += rs and es
        res["spear_fp"] += es and not rs
        res["spear_fn"] += rs and not es
    return res, wrong


if __name__ == "__main__":
    args = [a for a in sys.argv[1:] if not a.startswith("-")]
    here = os.path.dirname(os.path.abspath(__file__))
    base = os.path.join(here, "..", "..", "twai_mod", "data")
    paths = args or [os.path.join(base, "twai_units_dei.json"), os.path.join(base, "twai_units_dei_naval.json")]
    for p in paths:
        res, wrong = evaluate(p, "-v" in sys.argv)
        n = max(1, res["n"])
        print(os.path.basename(p), "n=%d guessed=%d fallback=%d guess_wrong=%d" % (res["n"], res["guessed"], res["fallback"], res["guess_wrong"]))
        print("  strict  old %.3f new %.3f | family old %.3f new %.3f" % (res["old_strict_ok"] / n, res["strict_ok"] / n, res["old_family_ok"] / n, res["family_ok"] / n))
        print("  spear/pike detection: tp=%d fp=%d fn=%d" % (res["spear_tp"], res["spear_fp"], res["spear_fn"]))
        print("  wrong by (real,guess):", wrong.most_common(10))
