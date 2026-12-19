"""test_twai_gtatt1812.py - GT-ATT-1812: the owner's Attila game test 18.12. (session 20261218_151431, battle
settlement_relief as a field battle, TWAI attacks). Findings: "the spears did not attack and were shot to pieces by my
missile units", a stand-off of about 5 minutes, own missiles far back, "single units wandered around".
Cause: 17 late units (A1.17-A1.34) arrived about 1200 m away, GATHER1 did not gather them, LATE1 gave them line roles,
PHX1 put their hoplites into the main block, AP1 and ML1 took a late spear (A1.26, A1.24) as the line reference, BA1
measured its front from a late hoplite (directive dropped 3 s after SO1 gave it) and the next block attack ended after
94 s (DIRECTIVE_MAX_S), 140 m short of him.
Fixes: GATHER1b (twai_gather.apart, switch GATHER1B_ON; MTP1 cover from the own part), BA1 hold (twai_blockattack,
BA1_HOLD_ON), REAR1 flank and REAR1 angle (owner 18.12., twai_reararrive: REAR1F_ON, REAR1A_ON, REAR1_ARB_ON with the
arbitration class shape), UF2 (twai_underfire: no static shield formation on a march). Sections: A to F the session,
G flank strike or join, H angle classes and hysteresis, I melee and arbitration, K battle kinds, R every role
attacks (full step), U1 UF2.
Scenes: the session geometry turned so that the line faces +z (anchor (0, -40)), the late part far behind on the right
(as along the session's line axis), his crossbow line 240 m ahead with his spears behind it and his knights idle (free).
Types from twai_units.json (Gre_Hoplites is a hoplite, Rom_Hastati a line spear, 3c_Aux_Archers missile foot).
Start: python twai_dev\\tests\\test_twai_gtatt1812.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import os

import twai_anchorpace as AP
import twai_arbclaim as ACL
import twai_blockattack as BA
import twai_escortleash as EL
import twai_exec as X
import twai_gather as G
import twai_pairfront as PRF
import twai_pikewall as PW
import twai_reararrive as RA
import twai_standoff as SO
import twai_tactics as T
import twai_underfire as UF
import twai_shieldwait as UFC   # UF2c: U1 measures UF2 alone (pinned off)

MOD_CODE = os.path.dirname(os.path.abspath(__import__("twai_paths").__file__))   # runtime code (twai_mod/code)
DB = T.UnitDB(os.path.join(MOD_CODE, "twai_units.json"))
HOP, SPEAR, ARCH, CAV, GEN = "Gre_Hoplites", "Rom_Hastati", "3c_Aux_Archers", "Rom_Equites", "Rom_General"
fails = []
N = [0]


def check(name, ok, info=""):
    N[0] += 1
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  <- " + str(info)))
    if not ok:
        fails.append(name)


def unit(uid, typ, x, z, men=160, width=32.0):
    role = DB.role_of({"type": typ})
    kind = "cav" if T.is_cav(role) or role == "general" else "ranged" if T.is_missile(role) else "inf"
    return {"id": uid, "side": uid[0], "type": typ, "kind": kind, "x": float(x), "z": float(z),
            "bearing": 0.0 if uid[0] == "A" else 180.0, "men": men, "routing": False, "moving": False, "visible": True,
            "ammo": None, "general": uid in ("A1.1", "E1.1"), "width": width, "hidden": False, "under_fire": False,
            "range": None, "idle": False, "ctl": True, "spear": False, "alt": None, "ability": None}


MAIN_HOP = ("A1.2", "A1.3", "A1.4", "A1.5")
LATE_HOP = ("A1.19", "A1.20", "A1.22", "A1.23", "A1.24")
LATE = LATE_HOP + ("A1.26", "A1.25")


def main_army(zb=-40.0):
    """The main army: hoplite block A1.2-A1.5 (session: mk_ayy_t1_ahdath with form_hoplite_phalanx), archers 30 m behind."""
    us = [unit("A1.1", GEN, 0, zb - 110, 80)]
    us += [unit(uid, HOP, -51 + 34 * i, zb) for i, uid in enumerate(MAIN_HOP)]
    us += [unit("A1.%d" % (6 + i), ARCH, -40 + 40 * i, zb - 30, 130, 78.0) for i in range(3)]
    return us


def late_part(dz=0.0):
    """The late part (session: A1.19-A1.26 about 450 m behind along the line axis, 600 m to the right)."""
    us = [unit(uid, HOP, 600 + 25 * i, -450 + dz) for i, uid in enumerate(LATE_HOP)]
    return us + [unit("A1.26", SPEAR, 720, -480 + dz, 160, 35.0), unit("A1.25", ARCH, 650, -520 + dz, 130, 78.0)]


def enemy(zc=200.0):
    """His line: crossbows E1.7-E1.10 in front (session z 210), spears E1.2-E1.5 behind, knights E1.13, E1.14 idle."""
    us = [unit("E1.%d" % (7 + i), ARCH, -90 + 60 * i, zc, 130, 40.0) for i in range(4)]
    us += [unit("E1.%d" % (2 + i), HOP, -60 + 40 * i, zc + 40) for i in range(4)]
    return us + [unit("E1.13", CAV, 20, zc + 25, 70), unit("E1.14", CAV, 90, zc + 25, 70)]


def scene(tick, us, phase="battle"):
    return {"tick": tick, "units": us, "by_id": {u["id"]: u for u in us}, "buildings": {}, "phase": phase}


ROLES = dict({"A1.1": "general", "A1.6": "missile", "A1.7": "missile", "A1.8": "missile", "A1.25": "missile",
              "A1.26": "line1"}, **{u: "line1" for u in MAIN_HOP + LATE_HOP})


def tactician(logs, roles=None):
    t = T.Tactician(DB, log=logs.append)
    t.battle = {"kind": "field", "ai": "attacker", "battle_type": "settlement_relief"}
    t.phase, t.phase_since, t.step_since = "advance", 0, 0
    t.plan = {"intent": "x", "posture": "attack", "anchor": [0.0, -40.0], "face": [0.0, 260.0]}
    t.anchor, t.face, t.front_ref = (0.0, -40.0), (0.0, 260.0), None
    t.roles = dict(roles or ROLES)
    t.notes, t.tick = {}, 10
    return t


def fresh(zb=-40.0, late_dz=0.0, zc=200.0):
    """The tactician after the first battle tick (main army = GATHER1 base), then the late part has arrived (tick 20)."""
    logs = []
    t = tactician(logs)
    st0 = scene(10, main_army(zb) + enemy(zc))
    t.init_men = {u["id"]: u["men"] for u in st0["units"]}
    G.update(t, st0)
    st = scene(20, main_army(zb) + late_part(late_dz) + enemy(zc))
    t.init_men.update({u["id"]: u["men"] for u in st["units"]})
    return t, st, logs


def line1(units, depth=-40.0):
    return [{"name": "Line 1", "units": list(units), "task": "move", "to": [0.0, depth], "shape": "line",
             "face": [0.0, depth + 300.0], "run": False}]


def pkw(t, st):
    """One PKW1 late pass with PR1 off (as test_twai_ba1), poshist as the tactician's observe writes it."""
    for u in st["units"]:
        t.poshist.setdefault(u["id"], []).append((st["tick"], u["x"], u["z"]))
    groups = line1([u for u in MAIN_HOP + LATE_HOP + ("A1.26",) if u in st["by_id"]])
    PRF.PR1_ON = False
    try:
        PW.apply(t, st, groups, t.foes(st))
    finally:
        PRF.PR1_ON = True
    return groups


def has(logs, *parts):
    return any(all(p in x for p in parts) for x in logs)


print("--- A. GATHER1b: who has not joined the main army yet")
t, st, logs = fresh()
ap = G.apart(t, st)
G.GATHER1B_ON = False
try:
    off = G.apart(t, scene(21, st["units"]))
finally:
    G.GATHER1B_ON = True
check("A1 the late part (5 hoplites, the line spear A1.26, the archers A1.25) is apart, no main unit, one log line; "
      "switch off or no GATHER1 state: nobody",
      set(LATE) == set(ap) and has(logs, "GATHER1b:", "not yet with the main army") and off == set()
      and G.apart(tactician([]), st) == set(), (sorted(ap), off))
near = scene(30, main_army() + [unit("A1.19", HOP, 140, -40)] + late_part()[1:] + enemy())
ap_n = G.apart(t, near)
ap_f = G.apart(t, scene(31, main_army() + late_part() + enemy()))
check("A2 A1.19 within 150 m of A1.5 has joined (log) and stays joined when it is far again (latched)",
      "A1.19" not in ap_n and "A1.19" not in ap_f and "A1.20" in ap_f and has(logs, "GATHER1b: A1.19 joined"),
      (sorted(ap_n), sorted(ap_f)))

print("--- B/C/D. phalanx block, line reference (AP1, ML1)")
t, st, logs = fresh()
pkw(t, st)
ids_on = PW.block_ids(t, st)
G.GATHER1B_ON = False
try:
    t0, st0, _l0 = fresh()
    pkw(t0, st0)
    ids_off = PW.block_ids(t0, st0)
finally:
    G.GATHER1B_ON = True
check("B1 on: the block is A1.2-A1.5 only; off (the session's 'phalanx block A1.2, ..., A1.24, A1.19'): the late "
      "hoplites 450 m behind are members", ids_on == set(MAIN_HOP) and set(LATE_HOP) <= ids_off,
      (sorted(ids_on), sorted(ids_off)))
t, st, logs = fresh()
ref = AP.line_ref(t, st)
G.GATHER1B_ON = False
try:
    ref_off = AP.line_ref(t, scene(21, st["units"]))
finally:
    G.GATHER1B_ON = True
c1_ok = ref is not None and ref[1] in MAIN_HOP and abs(ref[0] + 40.0) < 1.0 and ref_off is not None \
    and ref_off[1] == "A1.26"
t, st, logs = fresh()
t.anchor = (0.0, -10.0)   # 30 m ahead of the block
step_on = AP.limit(t, st, 40.0)
G.GATHER1B_ON = False
try:
    t0, st0, l0 = fresh()
    t0.anchor = (0.0, -10.0)
    step_off = AP.limit(t0, st0, 40.0)
finally:
    G.GATHER1B_ON = True
check("C1 line reference: on, a main hoplite at the block's depth, and AP1 steps on with the anchor 30 m ahead; off "
      "(session 'reference A1.26'), the late spear is the reference and AP1 waits for it",
      c1_ok and step_on == 40.0 and step_off == 0.0 and has(l0, "AP1:", "reference A1.26") and not has(logs, "AP1:"),
      (ref, ref_off, step_on, step_off))


def ml1_place(on):
    """ML1 rule 3 (his knights free): where A1.7 goes. The block stands at z 110 (session end), his crossbows at 210."""
    G.GATHER1B_ON = on
    try:
        t, st, logs = fresh(zb=110.0, zc=210.0)
        u = st["by_id"]["A1.7"]
        g = {"name": "Missiles", "units": ["A1.7"], "task": "move", "to": [0.0, 140.0], "face": [0.0, 440.0]}
        groups, by_unit = [g], {"A1.7": g}
        r = EL.place(t, st, groups, by_unit, u, g, (0.0, 140.0), [st["by_id"]["E1.13"]],
                     [st["by_id"][x] for x in MAIN_HOP])
        return r, by_unit.get("A1.7") or {}
    finally:
        G.GATHER1B_ON = True


r_on, g_on = ml1_place(True)
r_off, g_off = ml1_place(False)
check("D1 ML1 (his knights free): on, A1.7 stands 20 m behind the block (z 90), his crossbows within its 152 m; off "
      "(session: 3510 arrows never shot), it goes back behind the late spear, out of range",
      r_on is None and g_on.get("name") == "Missiles covered A1.7" and abs(g_on["to"][1] - 90.0) < 2.0
      and r_off is None and g_off.get("to", [0, 999])[1] < -300.0, (g_on.get("to"), g_off.get("to")))

print("--- E. SO1 and BA1: the stand-off ends in an attack that reaches him")


def standoff(gather_on, ticks=40):
    """The block at z -40 stands, his line at 200 stands (closing speed 0): SO1 every tick after a PKW1 pass."""
    G.GATHER1B_ON = gather_on
    try:
        t, st, logs = fresh()
        for k in range(ticks):
            st = scene(20 + k, main_army() + late_part() + enemy())
            pkw(t, st)
            SO.update(t, st, t.foes(st))
        pkw(t, scene(20 + ticks, main_army() + late_part() + enemy()))
        return t, logs
    finally:
        G.GATHER1B_ON = True


t_so, l_so = standoff(True)
t_so0, l_so0 = standoff(False)
dirs = [u for u in (t_so.directives or {}) if u in MAIN_HOP]
check("E1 a stand-off of 25 s: on, SO1 gives the block one attack and BA1 takes it ('the whole block advances'); off "
      "(session 15:22:59 -> 15:23:02): the late hoplites set the block's rear, no block attack runs",
      has(l_so, "SO1: stand-off for") and has(l_so, "BA1:", "the whole block advances") and len(dirs) == 1
      and not has(l_so0, "the whole block advances")
      and not any(u in MAIN_HOP + LATE_HOP for u in t_so0.directives), (l_so[-4:], l_so0[-3:]))


def walk(hold_on, ticks=200, speed=1.4):
    """A running block attack: the block walks at the phalanx pace (session 1.1 to 1.6 m/s) from z -40 to his crossbows
    at 200; the tactician's directive_groups ends directives on time, BA1 runs in the PKW1 pass."""
    BA.BA1_HOLD_ON = hold_on
    try:
        t, st, logs = fresh()
        t.directives["A1.4"] = ({"unit": "A1.4", "action": "attack", "target": "E1.8", "why": "SO1 superiority"}, 80, 20)
        alive, contact = {}, None
        for k in range(ticks):
            st = scene(20 + k, main_army(min(-40.0 + speed * k, 180.0)) + late_part() + enemy())
            t.directive_groups(st, t.foes(st), set())
            pkw(t, st)
            alive[k] = "A1.4" in t.directives
            if contact is None and has(logs, "BA1: block in contact"):
                contact = k
        return alive, contact, logs
    finally:
        BA.BA1_HOLD_ON = True


al_on, c_on, lw_on = walk(True)
al_off, c_off, lw_off = walk(False)
check("E2 BA1 holds its order: 150 s after the start (past the 90 s DIRECTIVE_MAX_S) the block attack still runs",
      al_on.get(120) and al_on.get(150), [k for k, v in al_on.items() if not v][:3])
check("E3 the block reaches him: BA1 ends in contact ('block in contact'), not by time; off (session 15:23:29 -> "
      "15:25:03): it ends after about 90 s far from him",
      c_on is not None and c_on > 150 and not has(lw_on, "Claude's directive ended")
      and al_off.get(60) and not al_off.get(100) and has(lw_off, "Claude's directive ended") and c_off is None,
      (c_on, al_off.get(60), al_off.get(100), c_off))


def grace(gap):
    """A running attack; his foot leaves the block's frontage (sideways) for gap seconds, then comes back."""
    t, st, logs = fresh()
    t.directives["A1.4"] = ({"unit": "A1.4", "action": "attack", "target": "E1.8", "why": "SO1 superiority"}, 200, 20)
    keep = []
    for k in range(gap + 3):
        his = enemy() if not 1 <= k <= gap else [dict(e, x=e["x"] + 700.0) for e in enemy()]
        pkw(t, scene(20 + k, main_army() + late_part() + his))
        keep.append("A1.4" in t.directives)
    return t, logs, keep


tg, lg, kg = grace(5)
tg2, lg2, kg2 = grace(15)
check("E4 a 5 s gap in the front window: the attack walks on to its last depth (log once); a gap over BA1_GRACE_S "
      "(10 s) drops it as before ('no enemy foot in front ... ignored')",
      all(kg) and has(lg, "BA1: the enemy foot left the front window") and not has(lg, "ignored")
      and has(lg2, "BA1: no enemy foot in front of the block: directive for A1.4 ignored")
      and "A1.4" not in tg2.directives, (kg, lg2[-2:]))

def safety_run(kind):
    """A running, held block attack (as E2): from tick 30 a safety case on A1.4 (the holder); 'role' is a lower claim."""
    t, st, logs = fresh()
    t.directives["A1.4"] = ({"unit": "A1.4", "action": "attack", "target": "E1.8", "why": "SO1 superiority"}, 80, 20)
    gone = None
    for k in range(40):
        now = 20 + k
        us = main_army(-40.0 + 1.4 * k) + late_part() + enemy()
        if now >= 30 and kind == "rout":
            us = [dict(u, routing=True) if u["id"] == "A1.4" else u for u in us]
        if now >= 30 and kind == "cav":   # an enemy rider 70 m behind it, riding at its rear
            a4 = next(u for u in us if u["id"] == "A1.4")
            us.append(dict(unit("E1.40", CAV, a4["x"], a4["z"] - 70.0 + 3.0 * (now - 30), 70), bearing=0.0))
        st = scene(now, us)
        for u in us:
            t.poshist.setdefault(u["id"], []).append((now, u["x"], u["z"]))
        if now >= 30 and kind in ("esc", "role"):
            ACL.write(t, "A1.4", "ESC1" if kind == "esc" else "Line", "%s test" % kind, now)
        t.directive_groups(st, t.foes(st), set())
        pkw(t, st)
        if gone is None and "A1.4" not in t.directives:
            gone = now
    return gone, logs


res = {k: safety_run(k) for k in ("rout", "cav", "esc", "role")}
check("E5 safety first: a held block member that routs (no member any more), gets an enemy rider at its rear or a "
      "live ESC1 safety claim leaves the block attack at once (tick 30 or 31, 'BA1: safety first'); a lower claim "
      "(role) does not end it",
      all(res[k][0] in (30, 31) for k in ("rout", "cav", "esc"))
      and all(has(res[k][1], "BA1: safety first, A1.4") for k in ("cav", "esc"))
      and res["role"][0] is None, {k: (v[0], [x for x in v[1] if "safety" in x][:1]) for k, v in res.items()})

print("--- F. full Tactician.step with the executor (the late part arrives at tick 12)")


def f_scene(tick):
    return scene(tick, main_army() + enemy() + (late_part() if tick >= 12 else []))


def f_run(on, n=8):
    G.GATHER1B_ON = on
    try:
        logs = []
        t = tactician(logs, {u: r for u, r in ROLES.items() if u not in LATE})
        st = f_scene(10)
        t.init_men = {u["id"]: u["men"] for u in st["units"]}
        ex = X.Executor()
        for k in range(n):
            st = f_scene(10 + k)
            t.init_men.update({u["id"]: u["men"] for u in st["units"] if u["id"] not in t.init_men})
            plan, _ = t.step(st, ex.status)
            if plan:
                ex.set_plan(plan, st)
            ex.step(st)
        return t, st, logs
    finally:
        G.GATHER1B_ON = True


tf, stf, lf = f_run(True)
tf0, stf0, lf0 = f_run(False)
blk, blk0 = PW.block_ids(tf, stf), PW.block_ids(tf0, stf0)
check("F1 full step: on, LATE1 gives the late part line roles, GATHER1b keeps them out of the block and AP1 never "
      "waits for them; off (the session): the late hoplites are in the block",
      tf.roles.get("A1.19") in ("line1", "line2", "reserve") and blk and blk <= set(MAIN_HOP)
      and not any("AP1:" in x and any(("reference %s)" % u) in x for u in LATE) for x in lf)
      and set(LATE_HOP) & blk0, (sorted(blk), sorted(blk0)))

print("--- G/H/I. REAR1 flank and angle (owner 18.12.), arbitration")


def r_tac(logs, his_b=180.0, kind=None):
    t = tactician(logs)
    t.battle = dict(kind or {"kind": "field", "ai": "attacker", "battle_type": "land_normal"})
    return t


def his_line(zc=200.0, b=180.0, spread=False):
    """His foot E1.2-E1.5 at zc facing b (spread: four facings, no mean), his crossbows E1.7-E1.10 20 m in front."""
    us = [dict(unit("E1.%d" % (2 + i), HOP, -60 + 40 * i, zc), bearing=(b if not spread else 90.0 * i))
          for i in range(4)]
    return us + [dict(unit("E1.%d" % (7 + i), ARCH, -90 + 60 * i, zc - 20, 130, 40.0),
                      bearing=(b if not spread else 90.0 * i)) for i in range(4)]


def arrivals(cx, cz, n=4, first=40):
    return [unit("A1.%d" % (first + i), HOP, cx + 34 * i, cz) for i in range(n)]


def r_run(arr_at, his=None, ticks=3, main_z=-40.0, kind=None, extra_roles=None, pre=None):
    """RA.groups (the Tactician.step hook) over ticks: tick 10 deploy base, tick 11 first battle tick, then arrivals."""
    logs = []
    t = r_tac(logs, kind=kind)
    his = his if his is not None else his_line()
    base = main_army(main_z)
    out = []
    for k in range(ticks):
        tick = 10 + k
        us = base + his + (arrivals(*arr_at) if arr_at and tick >= 12 else [])
        st = scene(tick, us)
        t.init_men = {u["id"]: u["men"] for u in us}
        if pre:
            pre(t, st, tick)
        G.update(t, st)   # GATHER1 (base, apart) as Tactician.step runs it before REAR1
        out = RA.groups(t, st, t.foes(st), set())
    return t, logs, out


def kinds(t):
    return (t.__dict__.get("_rear1") or {}).get("kind") or {}


t150, l150, o150 = r_run((300, 900))
check("H1 angle about 156 deg, 700 m away (outside the old box): rear, they attack at once (REAR1 groups, 'REAR1 "
      "angle: ... -> rear')", has(l150, "REAR1 angle:", "-> rear") and kinds(t150).get("A1.40") == "rear"
      and any(g["name"].startswith("REAR1 A1.40") and g["task"] == "attack" for g in o150), (l150[-4:], o150[:1]))
t95, l95, o95 = r_run((800, 280))
check("H2 angle about 95 deg (beside him), the main armies 250 m apart: flank class, the flank check says not engaged: "
      "they go to the main army (today's path, no REAR1 group)",
      has(l95, "REAR1 angle:", "-> flank") and has(l95, "REAR1 flank:", "go to the main army", "not engaged")
      and kinds(t95).get("A1.40") == "front" and not o95, (l95[-4:], o95))
tsp, lsp, osp = r_run((300, 900), his=his_line(spread=True))
check("H3 his facings spread (no meaningful mean): the box rule alone, 700 m beside is 'front', no angle line",
      not has(lsp, "REAR1 angle") and kinds(tsp).get("A1.40") == "front" and not osp, lsp[-3:])


def contact_main(zc=200.0):
    """The main line in contact with his foot (phase engage)."""
    return lambda t, st, tick: setattr(t, "phase", "engage")


def strike_run(n_his_free=0):
    """Arrivals beside his right end (about 88 deg); our line in melee with his line; n_his_free fresh riders of his
    behind his line (free units that can turn on the part)."""
    his = his_line(zc=0.0) + [unit("E1.%d" % (20 + i), CAV, -60 + 20 * i, 120, 120) for i in range(n_his_free)]
    return r_run((200, -60), his=his, main_z=-14.0, pre=contact_main(), ticks=4)


tg1, lg1, og1 = strike_run(0)
check("G1 flank strike: lines in melee, the part beside his right end, his flank about 60 to 100 s away, strong enough: "
      "'REAR1 flank: ... strike his flank', foot attacks from the flank (attack_from flank)",
      has(lg1, "REAR1 flank:", "strike his flank") and any(g["name"].startswith("REAR1 flank A1.40")
                                                         and g.get("attack_from") == "flank" for g in og1),
      (lg1[-4:], og1[:1]))
tg2_, lg2_, og2 = strike_run(8)
check("G2 the same part against 8 fresh riders of his: too weak alone, it goes to the main "
      "army ('too weak alone'), no REAR1 group", has(lg2_, "REAR1 flank:", "too weak alone") and not og2,
      (lg2_[-3:], og2))


def turn_run(turn_b, turn_ticks, ticks=30, melee=False, arr=(500, 500)):
    """Arrivals at (500, 500) behind his right (about 120 deg: rear at once). From tick 14 he turns to bearing turn_b for
    turn_ticks ticks (then back to 180). melee: A1.40 stands in contact with his E1.5."""
    logs = []
    t = r_tac(logs)
    out = {}
    for k in range(ticks):
        tick = 10 + k
        b = turn_b if 14 <= tick < 14 + turn_ticks else 180.0
        arr_us = arrivals(*arr) if tick >= 12 else []
        if melee and arr_us:
            arr_us[0] = dict(arr_us[0], x=62.0, z=205.0)
        us = main_army() + his_line(b=b) + arr_us
        st = scene(tick, us)
        t.init_men = {u["id"]: u["men"] for u in us}
        out = {g["units"][0]: g for g in RA.groups(t, st, t.foes(st), set())}
        pkw(t, st)   # the PKW1 late pass of the step (block_ids for the next tick)
    return t, logs, out


tt, lt, ot = turn_run(60.0, 40)
check("H4 he turns to face the arrived group (bearing 60) for over 10 s: 'the start army ... -> rear', the block gets "
      "one BA1 attack, the other main units REAR1 attacks; the arrived group (now front) pins him or holds",
      has(lt, "REAR1 angle: the start army", "-> rear") and any(u in MAIN_HOP for u in tt.directives)
      and any(u in ot and ot[u]["name"].startswith("REAR1 A1.") for u in ("A1.6", "A1.7", "A1.8"))
      and has(lt, "REAR1 angle: A1.40", "-> front") and has(lt, "face his front"),
      ([x for x in lt if "REAR1 angle" in x][:5], sorted(ot)))
ts_, ls_, os_ = turn_run(60.0, 6)
h5_ok = not has(ls_, "his facing turned")
t70, l70, o70 = turn_run(110.0, 40)
check("H6 he turns so that the start army is at about 70 deg: 'the start army ... -> flank' (then the flank check "
      "decides strike or hold)", has(l70, "REAR1 angle: the start army", "-> flank")
      and has(l70, "the start army is beside him"), [x for x in l70 if "REAR1 angle" in x][:4])
tm, lm, om = turn_run(60.0, 40, melee=True)


def reserve_turn(ticks=34):
    """His line E1.2-E1.10 in melee with ours (z 200), two reserve foot E1.30, E1.31 behind it turned away (bearing 0)
    from tick 14 for 20 s: one army facing does not flip."""
    logs = []
    t = r_tac(logs)
    for k in range(ticks):
        tick = 10 + k
        res = [dict(unit("E1.%d" % (30 + i), HOP, -20 + 40 * i, 260), bearing=(0.0 if 14 <= tick < 34 else 180.0))
               for i in range(2)]
        us = main_army(176.0) + his_line(zc=200.0) + res
        st = scene(tick, us)
        t.init_men = {u["id"]: u["men"] for u in us}
        G.update(t, st)
        RA.groups(t, st, t.foes(st), set())
    return t, logs


trt, lrt = reserve_turn()
check("H5 no class change for a turn of 6 s (under REAR1_TURN_S 10), nor when his line is in melee and two of his "
      "reserves turn away for 20 s (his army facing is all his main foot): the start army stays front",
      h5_ok and not has(lrt, "his facing turned")
      and ((trt.__dict__.get("_rear1") or {}).get("grp") or {}).get("main", {}).get("cls") == "front",
      [x for x in lrt if "REAR1" in x][:3])
check("I1 A1.40 in melee when its group changes class: it keeps its REAR1 attack (not pulled into a hold)",
      "A1.40" in om and om["A1.40"]["task"] == "attack" and kinds(tm).get("A1.40") == "rear",
      (om.get("A1.40"), kinds(tm).get("A1.40")))


def esc(t, st, tick):
    if tick == 12:
        __import__("twai_arbclaim").write(t, "A1.40", "ESC1", "ESC1 escape test", tick)


tes, les, oes = r_run((300, 900), pre=esc)
ACL = __import__("twai_arbclaim")
c20 = ACL.claim_of(tes, "A1.41", 12)
check("I2 arbitration: a live ESC1 safety claim keeps A1.40 out of the rear attack (A1.41-A1.43 attack and hold a "
      "REAR1 shape claim); then a role writer is refused and an emergency writer wins (priority, not order)",
      not any(g["units"] == ["A1.40"] for g in oes) and any(g["units"] == ["A1.41"] for g in oes)
      and c20 and c20.get("cls") == "shape" and "REAR1" in c20.get("why", "") and not ACL.may_take(tes, "A1.41", "Line", 12)
      and ACL.may_take(tes, "A1.41", "GE1", 12)
      and ACL.cls_of("REAR1")[0] == "shape" and ACL.cls_of("REAR1 rider A1.9")[0] == "role"
      and __import__("twai_arbiter").owner_of("REAR1 rider A1.9") == ("REAR1", "role"),
      ([g["units"] for g in oes], c20))


def i3_run(claim):
    """The start army becomes rear (he turns to bearing 60, as H4); claim(t, st, tick) may put a claim on a member."""
    logs = []
    t = r_tac(logs)
    for k in range(30):
        tick = 10 + k
        b = 60.0 if 14 <= tick < 54 else 180.0
        us = main_army() + his_line(b=b) + (arrivals(500, 500) if tick >= 12 else [])
        st = scene(tick, us)
        t.init_men = {u["id"]: u["men"] for u in us}
        claim(t, st, tick)
        RA.groups(t, st, t.foes(st), set())
        pkw(t, st)
    return t, logs


def emerg(t, st, tick):
    for uid in MAIN_HOP:   # every block member except A1.3 is under a live emergency claim (H1 level 4, GE1)
        if uid != "A1.3":
            ACL.write(t, uid, "emergency", "GE1 test emergency", tick)


ti3, li3 = i3_run(emerg)
dir3 = sorted(u for u in ti3.directives if u in MAIN_HOP)
check("I3 the angle rule's block attack goes through twai_arbclaim: members under a live emergency claim get no "
      "directive, the one free member A1.3 carries it (claim class directive written)",
      dir3 == ["A1.3"] and has(li3, "REAR1 angle: the block attacks as one (BA1): A1.3")
      and (ACL.claim_of(ti3, "A1.3", 39) or {}).get("cls") in ("directive", "safety"), (dir3, li3[-3:]))

print("--- K. battle kinds (REAR1 angle and flank only in a plain field battle)")
KINDS = [("K1 field (land_normal): on", {"kind": "field", "ai": "attacker", "battle_type": "land_normal"}, True),
         ("K2 village or settlement (kind village): off, the village plan keeps its units",
          {"kind": "village", "ai": "defender", "battle_type": "settlement_standard"}, False),
         ("K3 siege (kind siege; the siege step returns before REAR1 anyway): off",
          {"kind": "siege", "ai": "defender", "battle_type": "settlement_standard"}, False),
         ("K4 fort or camp (field with fort): off, FORT1 leads", {"kind": "field", "fort": True, "ai": "defender",
                                                                    "battle_type": "land_normal"}, False),
         ("K5 ambush (kind ambush): off until a later owner rule", {"kind": "ambush", "ai": "attacker",
                                                                    "battle_type": "land_ambush"}, False),
         ("K6 river crossing (battle_type river crossing) and sea (kind naval): off, the late part takes today's path",
          {"kind": "field", "ai": "attacker", "battle_type": "river_crossing_battle"}, False)]
for name, kd, want in KINDS:
    tk, lk, ok_ = r_run((300, 900), kind=kd)
    on = has(lk, "REAR1 angle:")
    extra = True
    if name.startswith("K6"):
        tn, ln, on_ = r_run((300, 900), kind={"kind": "naval", "ai": "attacker", "battle_type": "naval_normal"})
        extra = not has(ln, "REAR1 angle:")
    check(name, on == want and extra and (kinds(tk).get("A1.40") == ("rear" if want else "front")),
          (on, kinds(tk).get("A1.40"), lk[-2:]))

print("--- R. every role attacks when the army attacks (full Tactician.step, executor, 150 s)")
RT = {"A1.1": ("Rom_General", 0, -150, "general"), "A1.2": (HOP, -17, 0, "line1"), "A1.3": (HOP, 17, 0, "line1"),
      "A1.4": ("Gal_Shortswordsmen", -60, 0, "line1"), "A1.5": ("3c_Ala_Alani_Axemen", 60, 0, "line1"),
      "A1.6": (SPEAR, -100, 0, "line1"), "A1.7": ("3c_Cal_Caledonian_Spear_Wall", 100, 0, "line1"),
      "A1.8": (ARCH, 0, -40, "missile"), "A1.9": (CAV, -160, -20, "hammer_left"),
      "A1.10": (CAV, 160, -20, "hammer_right"), "A1.11": ("3c_Pal_Armoured_Swordsmen", 0, -60, "line2")}


def roles_run(n=150):
    import math
    logs = []
    t = tactician(logs, {k: v[3] for k, v in RT.items()})
    t.battle = {"kind": "field", "ai": "attacker", "battle_type": "land_normal"}
    t.anchor, t.face = (0.0, 0.0), (0.0, 300.0)
    pos = {k: (v[1], v[2]) for k, v in RT.items()}
    ex, o, st = X.Executor(), {}, None
    t.init_men = {}
    for k in range(n):
        us = [dict(unit(u, v[0], *pos[u]), bearing=0.0, under_fire=True) for u, v in RT.items()]   # shot at
        us += [unit("E1.%d" % (2 + i), "Gal_Shortswordsmen", -100 + 40 * i, 180, 140) for i in range(6)]
        us += [unit("E1.1", GEN, 0, 260, 40)]
        st = scene(10 + k, us)
        t.init_men.update({u["id"]: u["men"] for u in us if u["id"] not in t.init_men})
        plan, _ = t.step(st, ex.status)
        if plan:
            ex.set_plan(plan, st)
        o = ex.step(st)
        for uid, v in o.items():   # the units walk 1.5 m/s (riders and the general 4 m/s) to their order
            if uid[0] != "A" or not v or v[0] not in ("move", "attack"):
                continue
            x, z = pos[uid]
            e = st["by_id"].get(v[1]) if v[0] == "attack" else None
            tx, tz = (e["x"], e["z"]) if e else (v[1], v[2]) if v[0] == "move" else (x, z)
            d = math.hypot(tx - x, tz - z)
            sp = min(d, 4.0 if RT[uid][3] in ("general", "hammer_left", "hammer_right") else 1.5)
            if d > 0.1:
                pos[uid] = (x + (tx - x) / d * sp, z + (tz - z) / d * sp)
    return t, o, pos


tr, orr, posr = roles_run()
tr_foes = [unit("E1.%d" % (2 + i), "Gal_Shortswordsmen", -100 + 40 * i, 180, 140) for i in range(6)]
bad = []
for uid, v in RT.items():
    od = orr.get(uid) or ()
    if v[3] == "general":
        ok = bool(od) and od[0] in ("move", "attack")   # the general keeps the general rules (GE4, GS1), never idle
    elif v[3] == "missile":
        ok = bool(od) and od[0] == "attack"   # it shoots
    else:   # hoplite block, swordsmen, axes, spears, shield wall spears, riders: an attack or a wrap move onto him
        ok = bool(od) and (od[0] == "attack" or od[0] == "move" and any(
            (e["x"] - od[1]) ** 2 + (e["z"] - od[2]) ** 2 <= 40.0 ** 2 for e in tr_foes))
    if not ok:
        bad.append((uid, v[3], RT[uid][0], od[:2] if od else None))
check("R1 posture attack, full step 150 s, every unit under fire: hoplite block, swordsmen, axes, spears, shield wall "
      "spears, line 2 shield wall swordsmen, archers and both hammers attack, the general has a job (no role only waits)",
      not bad, bad)


def uf2(on, to_z):
    """A static shield formation (3c_Pal_Palmyrene_Legionaries: form_testudo_defensive) under fire on a march."""
    UF.UF2_ON = on
    UFC.UF2C_ON = False   # UF2c pin: U1 measures UF2 alone (UF2c's far rule would keep it off at 140 m)
    try:
        t = tactician([])
        t.battle = {"kind": "field", "ai": "attacker", "battle_type": "land_normal"}
        u = dict(unit("A1.2", "3c_Pal_Palmyrene_Legionaries", 0, 0), under_fire=True)
        st = scene(50, [u, unit("E1.7", ARCH, 0, 140, 130, 40.0)])
        g = {"name": "Line 1", "units": ["A1.2"], "task": "move", "to": [0.0, to_z], "shape": "line",
             "face": [0.0, 300.0]}
        return [x for x in t.abilities(st, [g], t.foes(st)) if "A1.2,ability" in x]
    finally:
        UF.UF2_ON = True
        UFC.UF2C_ON = True


check("U1 UF2: a defensive testudo (static) under fire stays off on a 100 m march, goes on when it stands; switch off: "
      "on during the march as before", not uf2(True, 100.0) and uf2(True, 0.0) and uf2(False, 100.0),
      (uf2(True, 100.0), uf2(True, 0.0), uf2(False, 100.0)))

print("RESULT gtatt1812: %s (%d checks, %d failed)" % ("OK" if not fails else "FAIL", N[0], len(fails)))
raise SystemExit(len(fails))
