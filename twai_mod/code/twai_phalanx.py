"""twai_phalanx.py - PH1: the phalanx formation by belief, no false toggles.

Owner (12.11.): "The phalanx did not have its formation active."
Session 20261112_190916 (siege of Brundisium, TWAI defends): the bridge call o=ID,ability,<key> is a pure toggle and
the formation cannot be read (current_special_ability() says "none" with the formation on). The game AI deploys the
siege defence and puts the garrison pikes into phalanx, so TWAI's "on" switched it OFF (A1.3 at 19:29:08, 23 s before
the melee with E1.4). A refusal on the wall banned the key for the whole battle, and the old speed probe (two toggles)
gave false readings in the streets.

Rules (switch PHALANX2_ON in twai_tactics.py; while it is on only this module decides for phalanx keys):
1. Keys from the json: an active ability of the unit whose name (abilities json) contains "Phalanx", or with a phase
   form_hoplite_phalanx / form_pike_phalanx. Speed factor of the formation = product of its stat_speed mult.
2. Belief per unit: on / off / unknown. Start: "on" in a siege defence the game AI deploys (DEPLOY_SIEGE_GAME), else
   "off". A rout (seen once per tick in the state) and a hand-over to the game AI (release, zone, defend) make it
   unknown. Unknown is read as a guess when a toggle is wanted: after a rout "off" (a rout breaks the formation),
   after the game AI the start rule (the game AI likes the phalanx in the siege defence).
3. Passive speed evidence, no probe toggles: same move job for PH_SPAN_S + 2 s, straight (net >= PH_STRAIGHT of the
   path), march > PH_EVID_MARCH_M, no enemy within PH_CLEAR_M, no toggle in that time, formation speed factor at most
   PH_EVID_MULT. Speed / gait speed (speed_walk or speed_run of the json) below PH_ON_K = on, above PH_OFF_K = off;
   two agreeing readings at least PH_READ_GAP_S apart set the belief. A run order that reads "on" while the unit is
   tired (twai_fatigue level above WALK_ABOVE_LEVEL) does not count (it may only walk).
4. Want on: frontal melee; holding (job needs at most FORM_MOVE_M) with enemy foot in the front arc within
   FORM_FOOT_ON_M; a pike unit without a defensive formation against charging free shock cavalry (as formation_want).
   Want off: goes up onto the wall; flanked (contact enemies only outside the front arc); a march of more than
   FORM_MOVE_M while not in melee (an attack only counts as a march while the unit moves). Else: no wish, no toggle.
5. A toggle only when the wish differs from the belief. Never while routing, elevated (on the wall), in the deployment,
   hands off, under the game AI (one exception: the "off" before occupy_zone takes it up, Z13z4), for siege equipment
   crews, inside ABILITY_GAP, or for a key the game refused. Within ABILITY_HOLD_S of its own toggle only a march
   or the way up toggles again (no flicker between flanked and holding). A refusal while elevated blocks the key only
   until the unit stands on the ground again; any other refusal keeps the old ban for the battle (ability_refused).
"""
import json
import math

import twai_formmem as FMM  # FORM1 (switch FMM.FORM1_ON): the formation read from game memory
import twai_phaltruth as TR   # PH4/PH3 (switches TR.PH4_ON, TR.PH3_ON): bridge truth, start by side, latch

PH_SPAN_S = 8            # speed window (s) of one reading
PH_EVID_MARCH_M = 30.0   # a reading only on a march longer than this (walked in the window + still to go)
PH_CLEAR_M = 40.0        # ... with no enemy this close
PH_STRAIGHT = 0.9        # ... and a straight path: net displacement at least this share of the walked path
PH_MOVING = 0.3          # m/s: below this the unit stands (no reading; an attack is not a march)
PH_ON_K = 0.65           # speed / gait speed below this: in phalanx
PH_OFF_K = 0.85          # ... above this: not in phalanx
PH_READ_GAP_S = 4        # two agreeing readings at least this far apart ...
PH_READ_KEEP_S = 30      # ... and at most this far
PH_EVID_MULT = 0.7       # speed evidence only for formations that slow the unit at least this much (json stat_speed)
PH_HIGH_M = 5.0          # siege: this much above the ground = on the wall (no toggle)
GAME_TASKS = ("release", "zone", "defend")   # the game AI leads the unit
CREW_TASKS = ("assault", "occupy")           # siege equipment crews: no formation
HARD = ("marches", "goes up", "faces")                # reasons that may undo a toggle at once (else ABILITY_HOLD_S)
PHASES = ("form_hoplite_phalanx", "form_pike_phalanx")
PH1_BLOCK_FIX_ON = True   # fix 22.11. (game test 20261122_133832): no speed evidence for PHX1 block members and units
                          # PKW1 or CO1 hold (they run after this hook and halt the unit; False = as before)

_FILES = {}


def _T():
    import twai_tactics as T   # lazy: twai_tactics imports this module
    return T


def _abil_file(path):
    if path not in _FILES:
        try:
            with open(path, "r", encoding="utf-8") as f:
                _FILES[path] = json.load(f)
        except (OSError, ValueError, TypeError):
            _FILES[path] = {}
    return _FILES[path]


def key_info(db, key):
    """(is a phalanx key, speed factor or None) from the abilities json of the unit set."""
    rec = _abil_file(db.abil_path).get(key) if getattr(db, "abil_path", None) else None
    rec = rec if isinstance(rec, dict) else {}
    name = (rec.get("name") or db.abil.get(key) or "").lower()
    phases = [p for p in rec.get("phases") or [] if isinstance(p, dict)]
    phal = "phalanx" in name or any(p.get("phase") in PHASES for p in phases)
    mult = None
    for p in phases:
        for s in p.get("stats") or []:
            if len(s) >= 3 and s[0] == "stat_speed" and s[1] == "mult":
                mult = (mult or 1.0) * float(s[2])
    if phases and mult is None:
        mult = 1.0
    return phal, mult


def phal_keys(db, typ):
    """Phalanx keys of a unit type in the order of its active_abilities."""
    return [k for k in (db.get(typ).get("active_abilities") or []) if key_info(db, k)[0]]


def verdict(v, gait_v):
    """One speed reading: "on", "off" or None (between the bounds)."""
    if not gait_v or v is None:
        return None
    r = v / float(gait_v)
    return "on" if r < PH_ON_K else ("off" if r > PH_OFF_K else None)


class _State:
    def __init__(self):
        self.belief, self.why, self.sure = {}, {}, {}
        self.reads, self.job, self.sent = {}, {}, {}
        self.ban, self.high, self.handed = {}, {}, set()
        self.keys = set()
        self.tick = None


def state(tac):
    s = getattr(tac, "_ph1", None)
    if s is None:
        s = tac._ph1 = _State()
    return s


def game_deploys(tac):
    """The game AI deployed this siege defence (TWAI gives no deployment orders)."""
    if not tac.siege_known_def():
        return False
    import twai_deploy as DP
    return bool(DP.DEPLOY_SIEGE_GAME or not DP.DEPLOY_ON)


def guess(tac, S, uid):
    b = S.belief.get(uid)
    if b in ("on", "off"):
        return b
    if S.why.get(uid) == "rout":
        return "off"
    return "on" if game_deploys(tac) else "off"


def _siege(tac):
    return tac.siege_known_def() or tac.siege_known_att()


def high(tac, u, st):
    """Siege only: the unit stands on the wall (height above the ground; no height: the wall distance rule)."""
    if not _siege(tac):
        return False
    a = u.get("alt")
    if a is None:
        try:
            return tac.city is not None and bool(tac.own_on_wall(u))
        except Exception:  # noqa
            return False
    g = tac.ground_at(u["x"], u["z"]) if getattr(tac, "ground_pts", None) else None
    if g is None:
        ys = sorted(x["alt"] for x in st["units"] if x.get("alt") is not None)
        g = ys[len(ys) // 4] if ys else a
    return a - g > PH_HIGH_M


def _alt_ok(a, b):
    return a.get("alt") is None or b.get("alt") is None or abs(a["alt"] - b["alt"]) <= PH_HIGH_M


def _set(tac, S, uid, b, why=None, text=None):
    S.belief[uid] = b
    S.sure[uid] = why is None and b != "unknown"
    if why:
        S.why[uid] = why
    else:
        S.why.pop(uid, None)
    if text:
        tac.log("Phalanx: %s %s" % (uid, text))


def _mirror(tac, S, uid, key):
    """ability_on (briefing "Abil ... ON") follows the belief."""
    if S.belief.get(uid) == "on":
        tac.ability_on[uid] = key
    elif tac.ability_on.get(uid) in S.keys:
        tac.ability_on.pop(uid, None)


def _sweep(tac, S, st):
    """Once per tick: own units that rout lose their formation (unknown, guess off)."""
    if S.tick == st["tick"]:
        return
    S.tick = st["tick"]
    for x in st["units"]:
        uid = x["id"]
        if x["side"] == "A" and x.get("routing") and uid in S.belief and S.why.get(uid) != "rout":
            _set(tac, S, uid, "unknown", "rout", "unknown (routs: the formation breaks)")
            S.reads.pop(uid, None)


def _window(tac, uid, span):
    """(dt, net displacement, walked path) over the last span seconds of the position history."""
    h = tac.siege_motion.h.get(uid) or []
    if len(h) < 2:
        return None
    t1 = h[-1][0]
    old = [i for i, p in enumerate(h) if t1 - p[0] >= span]
    i0 = old[-1] if old else 0
    pts = h[i0:]
    dt = t1 - pts[0][0]
    if dt < span:
        return None
    path = sum(math.hypot(b[1] - a[1], b[2] - a[2]) for a, b in zip(pts, pts[1:]))
    return dt, math.hypot(pts[-1][1] - pts[0][1], pts[-1][2] - pts[0][2]), path


def _held(tac, uid, st):
    """Fix 22.11.: why the unit gives no speed evidence (field only): "block" for a PHX1 block member, "PKW1" or "CO1"
    for a unit their last pass (one tick old: they run after Tactician.abilities) holds; else None."""
    if _siege(tac):
        return None
    now = st.get("tick") or 0
    fresh = 2
    try:
        import twai_pikewall as PKW
        fresh = PKW.fresh_ticks(tac)   # PH2, SPD1: fast-forward gives 3+ ticks per Python step
        if uid in PKW.block_ids(tac, st):
            return "block"
    except Exception:  # noqa
        pass
    for attr, tag in (("_pkw1", "PKW1"), ("_co1", "CO1")):
        m = tac.__dict__.get(attr) or {}
        if m.get("tick") is not None and 0 <= now - m["tick"] <= fresh and uid in (m.get("wait") or ()):
            return tag
    return None


def _evidence(tac, S, u, g, foes, st, key):
    T = _T()
    uid, now = u["id"], st["tick"]
    if PH1_BLOCK_FIX_ON:
        why = _held(tac, uid, st)
        if why:   # its group is the pre-PKW1/CO1 one (run flag, move job) while the wall halts it: no reading
            S.job.pop(uid, None)
            S.reads.pop(uid, None)
            said = S.__dict__.setdefault("noev", set())
            if uid not in said:
                said.add(uid)
                tac.log("PH1: %s is in the phalanx block: no speed evidence while the wall waits" % uid if why == "block"
                        else "PH1: %s is held by %s: no speed evidence while it waits" % (uid, why))
            return
    mult = key_info(tac.db, key)[1]
    if mult is None or mult > PH_EVID_MULT or g.get("task") not in ("move", "attack"):
        S.job.pop(uid, None)
        return
    tgt = g.get("target") or str([round(v / 10.0) for v in (g.get("to") or (0, 0))])
    p = next((p for p in g.get("positions") or [] if p.get("unit") == uid), None)
    if p:
        tgt = str((round(p["x"] / 10.0), round(p["z"] / 10.0)))
    sig = (g.get("task"), tgt, bool(g.get("run")))
    j = S.job.get(uid)
    if j is None or j[0] != sig:
        S.job[uid] = (sig, now)
        return
    if now - j[1] < PH_SPAN_S + 2 or now - tac.ability_t.get(uid, -999) < PH_SPAN_S + 2:
        return
    if any(T.dist(T.pos(e), T.pos(u)) < PH_CLEAR_M for e in foes):
        return
    w = _window(tac, uid, PH_SPAN_S)
    if w is None or w[2] <= 0 or w[1] < PH_STRAIGHT * w[2]:
        return
    v = w[1] / w[0]
    if v < PH_MOVING or tac.job_need(u, g, st) + w[1] < PH_EVID_MARCH_M:
        return
    run = bool(g.get("run"))
    gv = tac.db.get(u["type"]).get("speed_run" if run else "speed_walk")
    vd = verdict(v, gv)
    if vd is None:
        return
    if vd == "on" and run:
        import twai_fatigue as FA
        lv = tac.fatigue.level(uid) if getattr(tac, "fatigue", None) is not None else None
        if lv is not None and lv > FA.WALK_ABOVE_LEVEL:
            return
    r = S.reads.get(uid)
    if r is not None and r[1] == vd and PH_READ_GAP_S <= now - r[0] <= PH_READ_KEEP_S:
        S.reads.pop(uid, None)
        if S.belief.get(uid) != vd or not S.sure.get(uid):
            _set(tac, S, uid, vd, None, "seen %s (%.1f m/s, %s %.2f m/s)" % (vd, v, "run" if run else "walk", gv))
    elif r is None or r[1] != vd or now - r[0] > PH_READ_KEEP_S:
        S.reads[uid] = (now, vd)


def want(tac, u, g, keys, foes, st):
    """(wish "on"/"off"/None, reason for the log)."""
    if u["id"] in (getattr(tac, "pk1_free", None) or ()):   # PK1 (twai_pikes.PK1_ON): gives ground or pulls back
        return "off", "marches back from the pikes (PK1)"
    T = _T()
    here = T.pos(u)
    fv = T.facing_vec(u.get("bearing"))

    def front(e):
        d = T.dist(T.pos(e), here)
        return fv is None or d < 1.0 or T.angle_between(fv, (e["x"] - u["x"], e["z"] - u["z"])) <= T.FORM_FRONT_DEG
    near = sorted((e for e in foes if _alt_ok(u, e)), key=lambda e: T.dist(T.pos(e), here))
    contact = [e for e in near if T.dist(T.pos(e), here) < T.CONTACT]
    fc = [e for e in contact if front(e)]
    if fc:
        return "on", "frontal melee with %s" % fc[0]["id"]
    try:
        up = tac.siege_def() and tac.going_up(u, g, st)
    except Exception:  # noqa
        up = False
    if up:
        return "off", "goes up onto the wall"
    if contact:
        return None, "holds, flanked by %s (NR1d)" % ", ".join(e["id"] for e in contact)   # NR1d: no toggle in melee
    import twai_pikewall as PKW   # PHX1 (switch PKW.PHX1_ON): the phalanx block keeps its formation near the enemy
    w = PKW.phalanx_wish(tac, u, g, TR.wish_foes(tac, foes, st), st) if PKW.PHX1_ON else None   # PH3: foot only
    if w is not None:
        return w
    try:
        import twai_noretreat as NR
        hold = T.NORETREAT_ON and NR.held_by(tac, u["id"], st["tick"])
        import twai_rearguard as RG
        rg = RG.held_by(tac, u["id"], st["tick"])   # RG1: rear guard faces an intruder
    except Exception:  # noqa
        hold = rg = None
    if hold:
        return "on", "faces %s (NR1c hold)" % hold
    if rg:
        return "on", "faces %s (RG1 rear guard)" % rg
    ph2 = PKW.ph2_wish(tac, u, g, foes, st)   # PH2 (switch PKW.PH2_ON): pikes and hoplites near his foot, no march off
    import twai_abillate as ABLL
    need = ABLL.march_need(tac, u, g, st)   # ABL1: the goal before the late writers too
    if need > T.FORM_MOVE_M:
        sp = tac.siege_motion.speed(u["id"], 4)
        if g.get("task") != "attack" or (sp is not None and sp >= PH_MOVING):
            return ph2 or ("off", "marches %.0f m" % need)
        return ph2 or (None, "")
    foot = [e for e in near if not T.is_cav(tac.db.role_of(e)) and front(e)
            and T.dist(T.pos(e), here) < T.FORM_FOOT_ON_M]
    if foot:
        return "on", "holds the %s, %s in front %.0f m" % (
            "street" if _siege(tac) else "line", foot[0]["id"], T.dist(T.pos(foot[0]), here))
    if tac.db.role_of(u) == "pike_inf" and not any(k in T.DEFENSIVE for k in keys):
        own = tac.own(st)
        for e in near:
            d = T.dist(T.pos(e), here)
            if tac.is_free_cav(e, own, True) and (d < T.FORM_CAV_NEAR_M or (d < T.FORM_CAV_ON_M
                                                                           and tac.approaching(e, u))):
                return "on", "braces against cavalry %s %.0f m" % (e["id"], d)
    return ph2 or (None, "")


def _may(tac, S, uid, key, wish, why, st):
    T = _T()
    now = st["tick"]
    if st.get("phase") == "deploy" or uid in getattr(tac, "hands_off", ()) or (uid, key) in tac.abil_bad:
        return False
    if uid in S.ban or now - tac.ability_t.get(uid, -99) < T.ABILITY_GAP:
        return False
    if not why.startswith(HARD) and not TR.hard(why) and now - S.sent.get(uid, (-999,))[0] < T.ABILITY_HOLD_S:
        return False   # no flicker: only a march or the way up undo a toggle within ABILITY_HOLD_S
    if wish == "on" and tac.siege_def() and now - tac.form_up_t.get(uid, -999) < T.SIEGE_FORM_UP_HOLD_S:
        return False
    return True


def _send(tac, S, uid, key, wish, why, out, now):
    out.append("o=%s,ability,%s" % (uid, key))
    tac.ability_t[uid] = now
    S.sent[uid] = (now, key, S.belief.get(uid), S.why.get(uid))
    if why == "goes up onto the wall":
        tac.form_up_t[uid] = now
    _set(tac, S, uid, wish, None, "%s (%s)" % (wish, why))


def unit(tac, u, g, keys, foes, st, out):
    """Hook in Tactician.abilities, per unit. Removes the phalanx keys from keys (the old code never sees them) and
    returns True when the old code must skip this unit this tick (formation on, or a change here)."""
    S = state(tac)
    _sweep(tac, S, st)
    pk = phal_keys(tac.db, u["type"])
    if not pk:
        return False
    all_keys = set(keys)
    keys.difference_update(pk)
    S.keys.update(pk)
    key, uid, now = pk[0], u["id"], st["tick"]
    if uid not in S.belief:
        b = "on" if game_deploys(tac) else "off"
        txt = "game deployment" if b == "on" else "battle start"
        if TR.PH4_ON:
            b, txt = TR.start(tac)   # PH4: the battle defender starts on in a field battle
        _set(tac, S, uid, b, "start", "assumed %s (%s)" % (b, txt))
    rd = TR.truth(tac, S, u, pk, st)   # PH4: with cap own_sa the bridge reading is the belief (None: no reading)
    before = S.belief[uid]
    hi = high(tac, u, st)
    S.high[uid] = hi
    if not hi and uid in S.ban:
        S.ban.pop(uid)
        tac.log("Phalanx: %s back on the ground: %s may be tried again" % (uid, key))
    sent = False
    task = g.get("task")
    wish, why = (None, "") if hi else want(tac, u, g, all_keys, foes, st)
    if not hi:
        wish, why = TR.adjust(tac, S, u, g, foes, st, wish, why)   # PH3 latch, PH4 on before the melee, off out of it
        import twai_phaloff as PHO   # PH5 (switch PHO.PH5_ON): owner rules 05.12. for the phalanx off, the last word
        wish, why = PHO.adjust(tac, S, u, g, foes, st, wish, why)
        if not TR.PH4_ON:
            _evidence(tac, S, u, g, foes, st, key)
        elif rd is None:
            TR.evidence(tac, S, u, g, foes, st, key)   # PH4: on the real order, block members too
    if FMM.FORM1_ON:
        FMM.ph1_fact(tac, S, uid, st)   # FORM1: a formation read from game memory is the belief (no offset: no change)
    if task in GAME_TASKS:
        if uid not in S.handed:
            if (wish == "off" and why == "goes up onto the wall" and guess(tac, S, uid) == "on"
                    and _may(tac, S, uid, key, wish, why, st)):
                _send(tac, S, uid, key, "off", why, out, now)   # Z13z4: no phalanx on the stairs (last TWAI act)
                sent = True
            S.handed.add(uid)
            _set(tac, S, uid, "unknown", "game", "unknown (the game AI leads it)")
    else:
        S.handed.discard(uid)
        crew = task in CREW_TASKS or g.get("free_form") or g.get("pure")
        if (wish and wish != guess(tac, S, uid) and (not crew or why == "goes up onto the wall")
                and _may(tac, S, uid, key, wish, why, st)):
            _send(tac, S, uid, key, wish, why, out, now)
            sent = True
    _mirror(tac, S, uid, key)
    return sent or S.belief[uid] == "on" or S.belief[uid] != before


def refused(tac, uid, key, text=""):
    """Hook at the top of Tactician.ability_refused. True: handled here (refused on the wall: blocked until the unit
    stands on the ground); False: the old ban for the battle follows."""
    S = state(tac)
    if key not in S.keys:
        return False
    s = S.sent.get(uid)
    if s is not None and s[1] == key:
        S.belief[uid] = s[2] if s[2] is not None else "unknown"   # the toggle did not happen
        S.sure[uid] = False
        if s[3]:
            S.why[uid] = s[3]
        S.sent.pop(uid, None)
        _mirror(tac, S, uid, key)
    if not S.high.get(uid):
        return False
    S.ban[uid] = key
    tac.log("Phalanx: %s refused on the wall: try again on the ground (%s)" % (uid, (text or "")[:60]))
    return True
