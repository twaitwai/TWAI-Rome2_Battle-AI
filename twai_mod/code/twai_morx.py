"""twai_morx.py - MORX: morale numbers relative to the load order (owner 21.12.).

Mods change the morale start values and the morale effects (overhaul mods with a very low base morale: players saw
commanders "shatter" although nothing hit them). TWAI took DeI numbers as absolute. This module holds the helpers that
make the morale rules follow the load order. Standard library only (twai_moralemem is also imported by the memory helper).

  d. MOR2 (twai_moralemem): the minimum span "calm baseline minus broken threshold" is a share of the morale band of the
     load order (steady threshold minus broken threshold of the _kv_morale rows, else the p10..p90 spread of the unit
     morale values), not 5 DeI points. Between that minimum and a full span the memory share of the break score ramps
     from 0 to MOR1_WEIGHT, so a unit whose baseline sits just above the broken threshold is not scored by modifier noise.
     The baseline of a unit is frozen after BASE_N calm readings. Another mod's keys: find_break_key looks for the
     broken / rout threshold row by words; the module logs the key once, or MOR2 stays off with one log line.
  e. score_off(): the H1 break score that may send a unit OFF the map (white flag, LOST1 sign 6). A score that the memory
     morale changed counts only while the game itself says the unit routs (state routing or memory rout flag); else the
     pure estimate is used. The blended score stays for power estimates (twai_gangpower._brk).
  f. w_factor(): the absolute morale weights per point (twai_gangpower.GP_MORALE_W, twai_groundfx.MORALE_W) follow the p10..p90
     spread of the unit morale values of the load order: half the morale values give twice the weight per point, so the
     effect stays the same. A spread within 25 % of the reference (DeI or vanilla) gives exactly 1.0.
  twai_strength.MORALE_W is an exponent on a morale RATIO and is already scale free; the STR default morale 40 only
  applies when no unit has a morale value.

Switch MORX_ON (default True). Off = every function returns the old behaviour (span 5.0, full weight, plain H1 score,
factor 1.0).
"""
import math

MORX_ON = True

# DeI reference values: they only keep the DeI defaults identical (5.0 points = SPAN_SHARE of the DeI band).
DEI_BAND = 21.0              # DeI ums_steady_threshold_lower 17 minus ums_broken_threshold_upper -4
OLD_MIN_SPAN = 5.0           # the old absolute MOR2_MIN_SPAN
SPAN_SHARE = OLD_MIN_SPAN / DEI_BAND
FULL_SPAN = 30.0             # DeI points: from this span on the memory share is full (weakest DeI unit: 27 + 4 = 31)
FULL_SHARE = FULL_SPAN / DEI_BAND
BASE_N = 30                  # calm readings (about one per second) after which the baseline of a unit is frozen
REF_SPREAD_DEI = 22.0        # p10..p90 spread of the unit morale values: DeI 22 (twai_units_dei.json)
REF_SPREAD_ATTILA = 24.0     # Attila: vanilla 28, MK1212 build 20
REF_TOL = 0.25               # a spread within this share of the reference gives factor 1.0
FACTOR_MIN, FACTOR_MAX = 0.25, 4.0
MIN_UNITS = 30               # fewer unit morale values: no spread, factor 1.0

# words of a broken / rout threshold row of another mod, and words that make a row something else
BREAK_WORDS = ("broken", "rout")
LIMIT_WORDS = ("threshold", "limit", "level", "upper")
NOT_WORDS = ("time", "timer", "timeout", "remaining", "count", "effect", "weight", "distance", "penalty", "bonus",
             "modifier", "increment", "update", "range", "percent", "finish", "casual", "ratio")


_REF = []   # cached: a failed import (Rome II has no twai_game) costs over 1 ms, asked thousands of times per second


def _ref_spread():
    if not _REF:
        _REF.append(REF_SPREAD_DEI)
        try:
            import twai_game
            if getattr(twai_game, "GAME", "") == "attila":
                _REF[0] = REF_SPREAD_ATTILA
        except Exception:  # noqa
            pass
    return _REF[0]


def _num(v):
    if isinstance(v, bool) or not isinstance(v, (int, float)):
        return None
    f = float(v)
    return f if math.isfinite(f) else None


# ---------------------------------------------------------------- unit morale values of the load order
def _stats(db):
    """(sorted morale values, p10..p90 spread or None) of the unit database; cached on the database object."""
    data = getattr(db, "data", None)
    if not isinstance(data, dict):
        return [], None
    hit = getattr(db, "_morx", None)
    key = (id(data), len(data))
    if hit and hit[0] == key:
        return hit[1], hit[2]
    vals = []
    for d in data.values():
        m = _num(d.get("morale")) if isinstance(d, dict) else None
        if m is not None:
            vals.append(m)
    vals.sort()
    sp = _pct(vals, 90) - _pct(vals, 10) if len(vals) >= MIN_UNITS else None
    try:
        db._morx = (key, vals, sp)
    except Exception:  # noqa
        pass
    return vals, sp


def unit_values(db):
    """Sorted morale values of all units of the unit database (empty when unknown)."""
    return _stats(db)[0]


def _pct(vals, p):
    k = (len(vals) - 1) * p / 100.0
    i = int(k)
    return vals[i] + (vals[min(i + 1, len(vals) - 1)] - vals[i]) * (k - i)


def spread(db):
    """p10..p90 spread of the unit morale values of the load order, or None (fewer than MIN_UNITS values)."""
    return _stats(db)[1]


def w_factor(db):
    """(f) Factor for an absolute morale weight per point: reference spread / spread of this load order; exactly 1.0 for a
    spread near the reference (DeI, vanilla) or when the data is missing or MORX is off."""
    if not MORX_ON:
        return 1.0
    try:
        sp = spread(db)
        if not sp or sp <= 0:
            return 1.0
        r = _ref_spread() / sp
        if 1.0 / (1.0 + REF_TOL) <= r <= 1.0 + REF_TOL:
            return 1.0
        return max(FACTOR_MIN, min(FACTOR_MAX, r))
    except Exception:  # noqa
        return 1.0


# ---------------------------------------------------------------- (d) MOR2 scale
def find_break_key(rows):
    """Key of the broken / rout threshold row in {key: value} of a mod that has no ums_broken_threshold_upper, or None.
    The key must say broken or rout and threshold / limit / level / upper, and no word of another kind of row (timer,
    count, effect ...). Best: broken and upper, then broken and threshold, then broken, then rout; an upper bound before a
    lower one; ties by name."""
    best = None
    for k, v in (rows or {}).items():
        lk = str(k).lower()
        if _num(v) is None or any(w in lk for w in NOT_WORDS):
            continue
        if not any(w in lk for w in BREAK_WORDS) or not any(w in lk for w in LIMIT_WORDS):
            continue
        rank = (0 if "broken" in lk else 1, 0 if "upper" in lk else 1, 1 if "lower" in lk else 0, 0 if "threshold" in lk else 1)
        if best is None or (rank, k) < best:
            best = (rank, k)
    return best[1] if best else None


def find_steady_key(rows):
    """Key of the steady threshold (the morale at which a unit counts as steady) or None."""
    best = None
    for k, v in (rows or {}).items():
        lk = str(k).lower()
        if _num(v) is None or "steady" not in lk or any(w in lk for w in NOT_WORDS) or "upper" in lk:
            continue
        rank = (0 if "lower" in lk else 1, 0 if "threshold" in lk else 1)
        if best is None or (rank, k) < best:
            best = (rank, k)
    return best[1] if best else None


def band(rows, broken, db=None):
    """Morale band of the load order in morale points: steady threshold minus broken threshold of the rows, else the unit
    morale spread of the unit data, else None."""
    try:
        sk = find_steady_key(rows)
        st = _num((rows or {}).get(sk)) if sk else None
        b = _num(broken)
        if st is not None and b is not None and st > b:
            return st - b
    except Exception:  # noqa
        pass
    return spread(db) if db is not None else None


def min_span(bnd):
    """(d) Smallest calm baseline minus broken threshold that MOR2 accepts: a share of the band (5.0 for the DeI band)."""
    if not MORX_ON or not bnd or bnd <= 0:
        return OLD_MIN_SPAN
    return round(SPAN_SHARE * bnd, 6)


def span_weight(span, bnd):
    """(d) 0..1 share of the memory weight for a baseline span: 0 at min_span, 1 from FULL_SHARE of the band."""
    if not MORX_ON or not bnd or bnd <= 0:
        return 1.0
    lo, hi = SPAN_SHARE * bnd, FULL_SHARE * bnd
    return max(0.0, min(1.0, (span - lo) / (hi - lo)))


# ---------------------------------------------------------------- (e) break score for an off-map decision
def score_off(tac, uid):
    """H1 break score for a rule that sends a unit OFF the map. With MORX on, a score changed by the memory morale counts
    only when the game signals the rout (state routing or memory rout flag): see twai_combatstate.CombatState.score_off.
    Without MORX, or with an H1 object that has no score_off: the plain score."""
    h1 = getattr(tac, "h1", None)
    if h1 is None:
        return None
    f = getattr(h1, "score_off", None) if MORX_ON else None
    f = f or getattr(h1, "score", None)
    try:
        return f(uid) if f else None
    except Exception:  # noqa
        return None
