"""twai_underfire.py - UF1: under missile fire the defence ends when several units without testudo are hit
(owner rule karte field.8, interview 20.11., detail 22.11.).

Field battles only (twai_engineposture.is_field); sieges and sea battles never change.
Units that have a shield formation (twai_tactics.SHIELD in their json active_abilities) use it: that is the
existing branch in Tactician.abilities (on when under fire, not attacking, not in melee, no enemy foot close).
UF1 only counts the units WITHOUT such an ability. A unit counts once the bridge flag under_fire was true for at
least UF1_FIRE_S ticks within the last UF1_WINDOW_S ticks (short gaps are allowed). When UF1_MIN_UNITS units count
while the posture is defend, the whole army attacks: posture attack, phase advance (as DW1 does; DW1 keeps it).
Both battle sides, also when the defend posture came from Claude, and it overrides the DW1 wait. Only defence to
attack, once per battle.
Hook: top of Tactician.update_phase (the history must be updated every tick, also in the form phase).
The module gets tac as an argument (no import of twai_tactics at load time: no cycle).

UF1 fix and ATR1 (owner 13.12.2026, player report: "the AI never fights head-on, we only have small skirmishes I win,
at 40 % it retreats"). Both inside this rule, no second posture switch:
- UF1_LOSS_ON: a unit also counts as under fire when it lost UF1_LOSS_MEN men in UF1_LOSS_S s without melee contact
  (tac.losses). The bridge flag under_fire alone missed fire at range (twai_genfire does not use it for that reason).
- ATR1_ON (attrition rule): the army is worn down at range when over ATR1_WINDOW_S s its own men lost are at least
  ATR1_LOSS_K times his and at least ATR1_MIN_SHARE of its start men, while no own line 1 unit is in melee. That is a
  second trigger beside the UF1 count.
- Either trigger, the answer by the power ratio (twai_posture.ratio, as the posture): at ATR1_ATTACK_R or more the
  defence becomes attack (the old UF1 action); under it the army leaves his missile range: tac._atr1_away is set and
  DW1's keep away (twai_defwait) runs for it (distance to his shooters only, no speed condition). When the keep away
  cannot run (no map rectangle, no shooter known) it attacks instead: waiting in his range is never the answer.
  While away the ratio is checked every ATR1_HOLD_S s; at ATR1_ATTACK_R + ATR1_BACK_PAD it attacks. Away ends with the
  phase form/hold (the fight started) or a posture change.
UF2 (GT-ATT-1812, switch UF2_ON): the shield branch of Tactician.abilities asks shield_ok: a static shield formation
(UF2_STATIC: shield screen, defensive testudo) stays off while the job still needs more than FORM_MOVE_M.
UF2b (GT-ATT-1812b, owner 18.12.: "shield wall while advancing: on, but the army and the line stay coherent like
phalanx lines", switch UF2B_ON): a mobile shield formation (UF2_MOBILE: shield wall, mobile testudo) also stays on during
an attack walk under fire (mobile_ok) until his foot is 45 m close or the melee starts (the charge goes without it);
speed_k gives its speed factor from the ability data (stat_speed mult of its phases, twai_abilities json), and the line
pacers count it: CO1's main army walk (twai_formation._walk) and PKW2's block walk (twai_marchline.walk_speed). The line
keeps CO1's lead rule (its rearmost unit is the reference, a unit 10 s ahead waits) and AP1's anchor hold, so it
advances as one at the pace of its slowest unit. Off: as before.
"""
import twai_engineposture as PS
import twai_enemyview as VI   # VIS1: known enemies only (visible, hidden shooters, ghosts at the last seen spot)
import twai_posture as PO     # ATR1: the power ratio (as the posture)
import twai_uf4 as UF4        # UF4: re-arm, away cap, no leaving at the same speed (UF4.UF4_ON)

UF1_ON = True          # UF1 switch (owner: new switches on); False = the engine exactly as before
UF1_MIN_UNITS = 2      # guessed: "several" units without testudo under fire
UF1_FIRE_S = 15        # guessed: seconds under fire (per unit) within the window
UF1_WINDOW_S = 30      # guessed: length of the window
UF1_LOSS_ON = True     # UF1 fix 13.12.: losses without melee count as fire too (off: the bridge flag alone)
UF1_LOSS_S = 10        # chosen: loss window per unit (tac.losses keeps about 40 s)
UF1_LOSS_MEN = 2       # chosen: this many men lost in UF1_LOSS_S without melee = under fire this tick
ATR1_ON = True          # ATR1 (owner 13.12.): attrition rule, attack or leave his range (off: UF1 alone, always attack)
ATR1_WINDOW_S = 60      # owner 13.12.: the loss balance over this many seconds
ATR1_LOSS_K = 1.5       # owner 13.12.: own losses at least this many times his ...
ATR1_MIN_SHARE = 0.03   # chosen: ... and at least this share of the own start men
ATR1_ATTACK_R = 0.7     # owner 13.12.: power ratio at or over this: attack, under it: leave his range
ATR1_HOLD_S = 30        # chosen: while away the ratio is checked again this often
ATR1_BACK_PAD = 0.1     # chosen: hysteresis: away -> attack only at ATR1_ATTACK_R + this
PHASES = ("form", "hold")   # the switch happens before the line fights; the history runs in every phase
_FALLBACK_SHIELD = ("form_testudo", "form_shield_wall", "form_testudo_defensive", "form_shield_screen",
                    "form_cavalry_testudo")
UF2_ON = True           # UF2 (GT-ATT-1812, owner 18.12.: no unit stands when an attack is needed): a STATIC shield
#                         formation is not switched on for a unit whose job needs more than FORM_MOVE_M; False = as before
UF2_STATIC = ("form_testudo_defensive", "form_shield_screen")
UF2B_ON = True          # GT-ATT-1812b (owner 18.12.): a mobile shield formation stays on during an attack walk under fire and
#                         the line pacers count its slower speed; False = as before (off on any attack task)
UF2_MOBILE = ("form_shield_wall", "form_testudo")   # owner 18.12.: the mobile ones (MK1212: x0.85, x0.75 speed)
_SPEED_K = {}           # abilities json path -> {key: speed factor}   # data: "static defensive formation" (MK1212 108 + 23
#                         units); the mobile ones (shield wall x0.85, testudo x0.75 speed) still go on under fire


def shield_ok(tac, u, g, key, st):
    """UF2 hook in Tactician.abilities (the shield branch): False for a static shield formation while the unit's job
    still needs more than FORM_MOVE_M of movement (a march or an advance under fire must not stop it). Never raises."""
    if not UF2_ON or key not in UF2_STATIC:
        return True
    try:
        T = _tmod()
        return tac.job_need(u, g or {}, st) <= T.FORM_MOVE_M
    except Exception:  # noqa
        return True


def mobile_ok(tac, u, g, key, st):
    """UF2b hook in Tactician.abilities (the shield branch, attack tasks): True for a mobile shield formation (the caller
    keeps it off within 45 m of his foot and in melee: the charge goes without it). Never raises."""
    return bool(UF2B_ON and key in UF2_MOBILE)


def speed_k(tac, u):
    """UF2b: the speed factor of u's mobile shield formation that is on (tac.ability_on), from the ability data
    (product of the stat_speed mult rows of its phases); 1.0 when none is on, no data or the switch is off."""
    if not UF2B_ON:
        return 1.0
    try:
        key = (getattr(tac, "ability_on", None) or {}).get(u["id"])
        if key not in UF2_MOBILE:
            return 1.0
        path = getattr(tac.db, "abil_path", None)
        if path not in _SPEED_K:
            import json
            ks = {}
            try:
                with open(path, "r", encoding="utf-8") as f:
                    data = json.load(f)
                for k in UF2_MOBILE:
                    v = 1.0
                    for ph in (data.get(k) or {}).get("phases") or ():
                        for row in ph.get("stats") or ():
                            if row and row[0] == "stat_speed" and row[1] == "mult":
                                v *= float(row[2])
                    ks[k] = v
            except (OSError, ValueError, TypeError):
                ks = {}
            _SPEED_K[path] = ks
        v = _SPEED_K[path].get(key, 1.0)
        return v if 0.1 <= v <= 1.0 else 1.0
    except Exception:  # noqa: BLE001
        return 1.0


def state(tac):
    s = tac.__dict__.get("_uf1")
    if s is None:
        s = tac._uf1 = {"hits": {}, "done": False, "said": set(), "men": [], "own0": None, "away": None}
    return s


def _tmod():
    try:
        import twai_tactics
        return twai_tactics
    except Exception:
        return None


def shield_keys():
    m = _tmod()
    return tuple(getattr(m, "SHIELD", _FALLBACK_SHIELD))


from twai_unitq import contact_m as _contact   # P2b T07 M1


def has_shield(tac, u):
    keys = set((tac.db.get(u["type"]) or {}).get("active_abilities") or [])
    return any(k in keys for k in shield_keys())


def _is_art(tac, u):
    return tac.db.role_of(u) == "artillery"


def _in_melee(u, foes, contact):
    return any(((e["x"] - u["x"]) ** 2 + (e["z"] - u["z"]) ** 2) ** 0.5 < contact for e in foes)


def attack(tac, st):
    """Called every tick. Updates the under fire history; True = the defence became attack (posture attack and
    phase advance set), the caller returns."""
    if not UF1_ON:
        return False
    s = tac.__dict__.get("_uf1")
    if s is not None and s["done"] and not UF4.rearm(tac, st, s):   # UF4: fires again after UF4_REARM_S
        return False
    if not PS.is_field(tac) or tac.posture() != "defend":
        if s is not None and s.get("away") is not None:
            _away_end(tac, s, "posture %s" % tac.posture())   # ATR1: another rule made the army attack
        return False
    s = state(tac)
    now = st["tick"]
    foes = [e for e in VI.units(tac, st) if e["side"] == "E" and e["kind"] != "ship" and tac.alive(e)]
    contact = _contact()
    _men(tac, st, s, foes, now)   # ATR1: the loss balance history
    hit = []
    for u in tac.own(st):
        uid = u["id"]
        if u.get("under_fire") is not True and not (UF1_LOSS_ON and _lossy(tac, u, now)):
            continue
        if tac.is_general(u) or _is_art(tac, u):
            continue
        if has_shield(tac, u) and not __import__("twai_shieldwait").unshielded(tac, u):   # UF2c: far, kept off
            if uid not in s["said"]:
                s["said"].add(uid)
                tac.log("UF1: %s under fire, has testudo: stays in testudo" % uid)
            continue
        if _in_melee(u, foes, contact):
            continue
        h = s["hits"].setdefault(uid, [])
        if not h or h[-1] != now:
            h.append(now)
        hit.append(uid)
    for uid, h in list(s["hits"].items()):
        s["hits"][uid] = [t for t in h if now - t < UF1_WINDOW_S]
    if tac.phase not in PHASES:
        _away_end(tac, s, "the fight started (phase %s)" % tac.phase)
        return False
    alive = {u["id"] for u in tac.own(st)}
    cnt = sorted(uid for uid, h in s["hits"].items() if uid in alive and len(h) >= UF1_FIRE_S)
    cnt = [uid for uid in cnt if uid in hit]   # still hit this tick (not in melee, not routing)
    worn = _worn(tac, st, s, foes, contact, now) if ATR1_ON else None
    if s["away"] is not None:   # ATR1: out of his range; attack once the ratio is clearly good enough
        why4 = UF4.away_over(tac, st, s)   # UF4: away cap, no way left, shooters as fast: attack
        if why4:
            return _attack(tac, st, s, "UF4: " + why4)
        if now - s["away"] < ATR1_HOLD_S:
            return False
        s["away"] = now
        r = PO.ratio(tac, st)
        if r is None or r < ATR1_ATTACK_R + ATR1_BACK_PAD:
            return False
        return _attack(tac, st, s, "ATR1: power ratio %.2f now at or over %.2f: the army attacks" % (
            r, ATR1_ATTACK_R + ATR1_BACK_PAD))
    if len(cnt) < UF1_MIN_UNITS and worn is None:
        return False
    why = ("%d units without testudo under fire for %d s (%s)" % (len(cnt), UF1_FIRE_S, ", ".join(cnt))
           if len(cnt) >= UF1_MIN_UNITS else worn)
    if ATR1_ON:
        r = PO.ratio(tac, st)
        if r is not None and r < ATR1_ATTACK_R:
            ok, no = _can_leave(tac, st)
            if ok:
                s["away"] = now
                tac._atr1_away = True
                tac.log("ATR1: %s; power ratio %.2f under %.2f: the army leaves his missile range (DW1 keep away)" % (
                    why, r, ATR1_ATTACK_R))
                return False
            why += "; power ratio %.2f, but it cannot leave his range (%s)" % (r, no)
    return _attack(tac, st, s, "UF1: %s: defence becomes attack" % why)


def _attack(tac, st, s, text):
    """The UF1 action (once per battle): posture attack, phase advance. Ends an ATR1 away state."""
    s["done"] = True
    UF4.fired(tac, st["tick"])   # UF4: the re-arm clock
    _away_end(tac, s, None)
    tac.log(text)
    tac.plan["posture"] = "attack"
    tac.set_phase("advance", st)
    return True


def _away_end(tac, s, why):
    UF4.ended(tac)   # UF4: the away clock stops
    if s.get("away") is not None or getattr(tac, "_atr1_away", False):
        s["away"] = None
        tac._atr1_away = False
        if why:
            tac.log("ATR1: away ends (%s)" % why)


def _lossy(tac, u, now):
    """UF1 fix 13.12.: u lost UF1_LOSS_MEN men in UF1_LOSS_S s (melee is excluded by the caller)."""
    try:
        return tac.losses(u["id"], now, UF1_LOSS_S) >= UF1_LOSS_MEN
    except Exception as e:  # noqa: BLE001
        return __import__("twai_diag").swallow(getattr(tac, "log", None), "UF1", e, False)   # W0


def _men(tac, st, s, foes, now):
    """ATR1: (tick, own men, his men) history over ATR1_WINDOW_S; own start men once."""
    own = sum(u.get("men") or 0 for u in tac.own(st))
    his = sum(e.get("men") or 0 for e in foes)
    if s["own0"] is None and own > 0:
        s["own0"] = own
    h = s["men"]
    if h and h[-1][0] == now:
        h.pop()
    if h and now < h[-1][0]:   # a new battle
        del h[:]
        s["own0"] = own or None
    h.append((now, own, his))
    while len(h) > 2 and now - h[1][0] >= ATR1_WINDOW_S:
        h.pop(0)


def _worn(tac, st, s, foes, contact, now):
    """ATR1: the reason text when the army is worn down at range, else None."""
    h = s["men"]
    if len(h) < 2 or now - h[0][0] < ATR1_WINDOW_S or not s["own0"]:
        return None
    lo, lh = max(0, h[0][1] - h[-1][1]), max(0, h[0][2] - h[-1][2])
    if lo < ATR1_LOSS_K * lh or lo < ATR1_MIN_SHARE * s["own0"]:
        return None
    try:
        line1 = tac.with_role(st, "line1")
    except Exception as e:  # noqa: BLE001
        line1 = __import__("twai_diag").swallow(getattr(tac, "log", None), "ATR1", e, [])   # W0
    if any(_in_melee(u, foes, contact) for u in line1):
        return None
    return "attrition: %d own men lost in %d s, he lost %d (over %.1f times and %.0f %% of the start)" % (
        lo, ATR1_WINDOW_S, lh, ATR1_LOSS_K, 100.0 * ATR1_MIN_SHARE)


def _can_leave(tac, st):
    """(ok, reason) whether DW1's keep away can run for ATR1 (map rectangle known, a shooter of his known)."""
    try:
        import twai_defwait as DW
        if not DW.DW1_ON:
            return False, "DW1 off"
        if not getattr(tac, "map_bounds", None):
            return False, "map edge unknown"
        if not DW.shooters(tac, st):
            return False, "no shooter of his known"
        ok4, no4 = UF4.speed_ok(tac, st)   # UF4: not away from shooters as fast as our slowest unit
        return (True, "") if ok4 else (False, no4)
    except Exception as ex:  # noqa: BLE001
        return __import__("twai_diag").swallow(getattr(tac, "log", None), "ATR1", ex, (False, "%s: %s" % (type(ex).__name__, ex)))   # W0
