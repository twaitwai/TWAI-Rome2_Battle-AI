"""twai_bleedgo.py - BLG1 (owner 20.12.): under missile fire the army never just repositions, it attacks.

Problem (Attila players): a TWAI army that attacks a village or a fort waits for the go (all gap groups ready, contact,
arrival window or the wait clock). Its own men fall to missiles on the houses and walls while it stages, and a mode flip
(mass/attrition) restarts the plan and the staging points. The `hit` check of the go gate counts only own foot next to a
foe, so archers at range never set it.

BLG1: before the go, own men lost with no own unit in melee are summed (men history of the own army, no melee tick
counted as melee). force() is True when more than BLG1_LOSS_SHARE of the attacking men are lost that way, or the army
has been under such fire for more than BLG1_FIRE_S seconds. The village go gate then sets go (hook in
twai_village._attack), and s["bleed"] stops the plan and clock restarts of a mode flip (twai_vilattr.attack_mode, the
older path in twai_village.attack_mode). Village and fort (the same VIL1 _attack); the walled city path is not touched.
Switch BLG1_ON. Never raises. State: s["blg"] (history), s["bleed"] (latch), in the VIL1 / FORT1 state dict."""

BLG1_ON = True            # BLG1 switch (owner: new switches on); False = the go gate exactly as before
BLG1_LOSS_SHARE = 0.08    # guessed: this share of the attacking men lost without own melee forces the go
BLG1_FIRE_S = 45.0        # guessed: seconds under such fire that force the go
BLG1_FIRE_MEN = 2         # chosen: this many men lost within BLG1_FIRE_WIN_S = a fire tick
BLG1_FIRE_WIN_S = 10.0    # chosen: window of a fire tick (as UF1_LOSS_S)
BLG1_DT_CAP_S = 5.0       # chosen: one tick counts at most this many seconds (a gap in the ticks is no fire time)


def _melee(own, foes, contact):
    """True when any own unit has a foe within contact metres."""
    c2 = contact * contact
    for u in own:
        for e in foes:
            if (e["x"] - u["x"]) ** 2 + (e["z"] - u["z"]) ** 2 < c2:
                return True
    return False


def force(tac, st, s, foes, now, contact):
    """True when the army bleeds at range and the assault must go now (latched in s["bleed"]). Called every tick before
    the go from twai_village._attack. Never raises."""
    try:
        if not BLG1_ON:
            return False
        if s.get("bleed"):
            return True
        b = s.get("blg")
        own = tac.own(st)
        men = sum(u.get("men") or 0 for u in own)
        if b is None or now < b["last"]:   # first tick, or a new battle (the clock went back)
            b = s["blg"] = {"prev": men, "base": men, "lost": 0, "first": None, "ev": [], "fire": 0.0, "last": now}
            return False
        dt = max(0.0, min(now - b["last"], BLG1_DT_CAP_S))
        melee = _melee(own, foes, contact)
        b["base"] = max(b["base"], men)
        d = b["prev"] - men
        if d > 0 and not melee:
            b["lost"] += d
            b["ev"].append((now, d))
            if b["first"] is None:
                b["first"] = now
        b["prev"], b["last"] = men, now
        b["ev"] = [x for x in b["ev"] if now - x[0] <= BLG1_FIRE_WIN_S]
        if melee or b["first"] is None:
            return False
        if sum(x[1] for x in b["ev"]) >= BLG1_FIRE_MEN:
            b["fire"] += dt
        share = b["lost"] / float(b["base"]) if b["base"] > 0 else 0.0
        if share <= BLG1_LOSS_SHARE and b["fire"] <= BLG1_FIRE_S:
            return False
        s["bleed"] = True
        tac.log("BLG1: losing men at range without melee (%d of %d men, %.0f %%, %.0f s under fire since the first loss "
                "%.0f s ago): the assault goes now" % (b["lost"], b["base"], 100.0 * share, b["fire"], now - b["first"]))
        return True
    except Exception as e:  # noqa: BLE001
        return __import__("twai_diag").swallow(getattr(tac, "log", None), "BLG1", e, False)
