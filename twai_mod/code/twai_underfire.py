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
"""
import twai_engineposture as PS
import twai_enemyview as VI   # VIS1: known enemies only (visible, hidden shooters, ghosts at the last seen spot)
import twai_posture as PO     # ATR1: the power ratio (as the posture)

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
    if s is not None and s["done"]:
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
        if has_shield(tac, u):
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
    _away_end(tac, s, None)
    tac.log(text)
    tac.plan["posture"] = "attack"
    tac.set_phase("advance", st)
    return True


def _away_end(tac, s, why):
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
        return True, ""
    except Exception as ex:  # noqa: BLE001
        return __import__("twai_diag").swallow(getattr(tac, "log", None), "ATR1", ex, (False, "%s: %s" % (type(ex).__name__, ex)))   # W0
