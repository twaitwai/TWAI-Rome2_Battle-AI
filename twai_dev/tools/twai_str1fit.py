"""twai_str1fit.py - STR1 fix 09.12.: fit the few weights of the combat model q (twai_strength, STR1_MODEL_ON) once on
all DeI units against the DeI recruitment cost (owner 09.12.: cost is the calibration target, never a per-unit input).

The tool patches the module constants of twai_strength, clears its cache and reads S.k_role and S.q, so it measures
exactly what the runtime computes (the shared melee K is the runtime median over all melee-role units with stats).

Unit set: roles in FIT_ROLES with cost, men and melee stats; deduplicated by the stat and cost signature (many
factions share one unit); vanilla-scale leftovers (raw melee attack or defence >= VANILLA_STAT: DeI squished stats
lie below, e.g. Rom_Hastati 7 / 10) and elephants left out.
Train / holdout split (2/3, 1/3) by a hash of the signature, so a twin unit never sits on both sides.

Start (from the TWAI_Rome2 folder):
  python twai_dev\\tools\\twai_str1fit.py               report: old GP q, unfitted model, current constants
  python twai_dev\\tools\\twai_str1fit.py --fit         coordinate search on the train set, then the report
  python twai_dev\\tools\\twai_str1fit.py --units twai_units.json   another units file from twai_mod\\data
"""
import collections
import hashlib
import json
import math
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
sys.path[:0] = [os.path.join(ROOT, "twai_mod", "code")]
import twai_tactics as T  # noqa: E402
import twai_strength as S  # noqa: E402

FIT_ROLES = ("melee_inf", "spear_inf", "pike_inf", "shock_cav", "melee_cav", "missile_cav", "general", "chariot",
             "missile_inf", "javelin_inf")
VANILLA_STAT = 20   # raw json melee attack or defence from here up: vanilla stat scale (547 + 80 units in ce2e1cc9)
MEDIAN_BAND = (0.8, 1.25)   # owner 09.12.: every role median of value / cost inside this band
FIT_BAND = (0.84, 1.2)      # the fit aims a little inside it, so rounded constants keep every median in the band
# name: (low, high, grid). Neutral values: CHARGE_CYCLES 1, MASS_W 0, MORALE_W 0, MISSILE_HIT 0.25, FIGHT_TIME 60.
PARAMS = collections.OrderedDict([
    ("CHARGE_CYCLES", (1.0, 8.0, [1, 1.5, 2, 2.5, 3, 4, 5, 6, 8])),
    ("MASS_W", (0.0, 1.5, [0, 0.1, 0.2, 0.3, 0.5, 0.75, 1.0, 1.5])),
    ("MORALE_W", (0.0, 3.0, [0, 0.25, 0.5, 0.75, 1.0, 1.5, 2.0, 3.0])),
    ("MISSILE_HIT", (0.05, 1.0, [0.05, 0.1, 0.15, 0.25, 0.35, 0.5, 0.75, 1.0])),
    ("FIGHT_TIME", (20.0, 120.0, [20, 30, 45, 60, 90, 120])),
    ("MISSILE_KILL_CAP", (0.3, 0.9, [0.3, 0.5, 0.7, 0.9])),
])
NEUTRAL = {"CHARGE_CYCLES": 1.0, "MASS_W": 0.0, "MORALE_W": 0.0, "MISSILE_HIT": 0.25, "FIGHT_TIME": 60.0,
           "MISSILE_KILL_CAP": 0.5}
EXAMPLES = ["inv_samnite_noble_spearmen", "inv_etruscan_noble_hoplite", "Rom_Rorarii", "Ven_Spearmen", "Rom_General",
            "3c_Rom_Equites_Catafractarii", "Ven_Elite_Cavalry", "3c_Ala_Alani_Amazonian_Archers",
            "3c_Ara_Arabian_Slingers", "Rom_Triarii", "Rom_Hastati", "Rom_Principes"]
SKIP_KEYS = ("name", "land_unit", "onscreen", "display", "label")


def signature(d):
    return json.dumps({k: v for k, v in d.items() if k not in SKIP_KEYS}, sort_keys=True, default=str)


def set_params(p, model=True):
    S.STR1_MODEL_ON = model
    for k, v in p.items():
        setattr(S, k, float(v))
    S._cache.clear()


def ratio(db, t):
    d = db.data[t]
    return S.k_role(db, d.get("role") or "melee_inf") * S.q(db, t, 0) * d["men"] / float(d["cost"])


def unit_set(db):
    """(train, holdout, excluded vanilla-scale) lists of type keys; the cut uses the raw stats only."""
    seen, keys = set(), []
    for t, d in db.data.items():
        if d.get("role") not in FIT_ROLES or not d.get("cost") or not d.get("men") or "melee_attack" not in d:
            continue
        sig = signature(d)
        if sig in seen:
            continue
        seen.add(sig)
        keys.append((t, sig))
    off = [t for t, _ in keys if max(db.data[t].get("melee_attack") or 0, db.data[t].get("melee_defence") or 0)
           >= VANILLA_STAT]
    offs = set(off)
    train, hold = [], []
    for t, sig in keys:
        if t in offs:
            continue
        (hold if int(hashlib.md5(sig.encode("utf-8")).hexdigest(), 16) % 3 == 0 else train).append(t)
    return train, hold, off


def pct(xs):
    xs = sorted(xs)
    n = len(xs)
    return xs[int(n * 0.1)], xs[n // 2], xs[min(n - 1, int(n * 0.9))]


def measure(db, keys, band=MEDIAN_BAND):
    """Spread (std of log value / cost), per-role (n, p10, median, p90) and the median penalty."""
    per = collections.defaultdict(list)
    logs = []
    for t in keys:
        r = ratio(db, t)
        per[db.data[t]["role"]].append(r)
        logs.append(math.log(r))
    m = sum(logs) / len(logs)
    sd = math.sqrt(sum((x - m) ** 2 for x in logs) / len(logs))
    roles = {r: (len(v),) + pct(v) for r, v in per.items()}
    pen = 0.0
    for r, v in roles.items():
        lm = math.log(v[2])
        if r in S.MELEE_ROLES:   # shooters have their own K: their median is 1 by construction
            pen += max(0.0, math.log(band[0]) - lm) + max(0.0, lm - math.log(band[1]))
    return sd, roles, pen


def objective(db, keys, p):
    set_params(p)
    sd, _, pen = measure(db, keys, FIT_BAND)
    return sd + 2.0 * pen


def fit(db, keys, rounds=3):
    p = dict(NEUTRAL)
    best = objective(db, keys, p)
    for rd in range(rounds):
        moved = False
        for name, (lo, hi, grid) in PARAMS.items():
            for v in grid:
                trial = dict(p, **{name: v})
                f = objective(db, keys, trial)
                if f < best - 1e-6:
                    best, p, moved = f, trial, True
        print("round %d: objective %.4f  %s" % (rd + 1, best, " ".join("%s=%g" % kv for kv in p.items())))
        if not moved:
            break
    for name, (lo, hi, _) in PARAMS.items():   # refine: halfway steps around the optimum
        for _ in range(2):
            for v in (p[name] * 0.85, p[name] * 1.15, p[name] + 0.05):
                v = min(hi, max(lo, v))
                trial = dict(p, **{name: v})
                f = objective(db, keys, trial)
                if f < best - 1e-6:
                    best, p = f, trial
    for name, (lo, hi, _) in PARAMS.items():
        if p[name] in (lo, hi) and p[name] != NEUTRAL[name]:
            print("note: %s sits on its bound %g" % (name, p[name]))
    return p, best


def report(db, label, keys, model, p):
    set_params(p, model)
    sd, roles, pen = measure(db, keys)
    print("%s: spread (std log value/cost) %.3f, median penalty %.3f" % (label, sd, pen))
    for r in sorted(roles):
        n, a, b, c = roles[r]
        own = "" if r in S.MELEE_ROLES else "  (own K: median 1 by construction)"
        print("  %-12s n %4d  p10 %.2f  median %.2f  p90 %.2f%s" % (r, n, a, b, c, own))
    return sd


def cap_share(db, keys):
    c = S._state(db)
    shooters = [t for t in keys if (db.data[t].get("missile") or {}).get("ammo")]
    hit = sum(1 for t in shooters if S.missile_share(db.data[t], c["ref"]) >= S.MISSILE_KILL_CAP - 1e-9)
    return hit, len(shooters)


def main():
    args = sys.argv[1:]
    units = args[args.index("--units") + 1] if "--units" in args else "twai_units_auto_ce2e1cc9.json"
    db = T.UnitDB(os.path.join(ROOT, "twai_mod", "data", units))
    cur = {k: getattr(S, k) for k in PARAMS}
    train, hold, off = unit_set(db)
    allk = train + hold
    print("units file %s: %d fit units after dedup (train %d, holdout %d), %d vanilla-scale left out"
          % (units, len(allk), len(train), len(hold), len(off)))
    print("vanilla-scale examples: " + ", ".join("%s (MA %s, hp %s)" % (t, db.data[t].get("melee_attack"),
                                                                    db.data[t].get("hp")) for t in off[:6]))
    if "--fit" in args:
        p, f = fit(db, train)
        print("fitted: " + " ".join("%s=%.3g" % kv for kv in p.items()))
    else:
        p = cur
    old = report(db, "old GP q (all)", allk, False, NEUTRAL)
    unf = report(db, "unfitted model (all)", allk, True, NEUTRAL)
    new = report(db, "fitted model (all)", allk, True, p)
    set_params(p)
    tr, ho = measure(db, train)[0], measure(db, hold)[0]
    h, n = cap_share(db, allk)
    print("spread old %.3f, unfitted %.3f, fitted %.3f; fitted train %.3f, holdout %.3f; shooters at the kill cap %d of %d"
          % (old, unf, new, tr, ho, h, n))
    rows = []
    for mode, pp in ((False, NEUTRAL), (True, NEUTRAL), (True, p)):
        set_params(pp, mode)
        rows.append({t: ratio(db, t) for t in EXAMPLES if t in db.data})
    print("examples value / cost: old GP, unfitted, fitted")
    for t in EXAMPLES:
        if t in rows[0]:
            print("  %-34s %-11s %.2f  %.2f  %.2f" % (t[:34], db.data[t].get("role"), rows[0][t], rows[1][t], rows[2][t]))
        else:
            print("  %s missing" % t)
    set_params(cur, False)


if __name__ == "__main__":
    main()
