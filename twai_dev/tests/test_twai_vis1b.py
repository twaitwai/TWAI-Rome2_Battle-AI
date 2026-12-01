"""test_twai_vis1b.py - VIS1b: Claude's briefing lists hidden shooters (real position while they shoot) and last seen
enemies (VIS1 ghosts at the last seen spot, with the age of the sighting) after VISIBLE ENEMIES (twai_briefseen.py).
Never-seen hidden enemies get no line; the ghost line carries nothing from the real hidden unit (no motion, no
losses). Synthetic states. Start: python test_twai_vis1b.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import os

import twai_briefseen as BS
import twai_enemyview as VI
import twai_grouporder as GO
import twai_tactics as T

MOD_CODE = os.path.dirname(os.path.abspath(__import__("twai_paths").__file__))   # runtime code (twai_mod/code)
DB = T.UnitDB(os.path.join(MOD_CODE, "twai_units.json"))
SAVE = (VI.VIS1_ON, BS.VIS1B_ON, T.H1_ON, GO.ADV7_ON)
VI.VIS1_ON, BS.VIS1B_ON, T.H1_ON = True, True, False   # the regression may run this file with switches off: pinned
GO.ADV7_ON = False   # ADV7 (01.12.) swaps the briefing; this test checks the old text
fails, N = [], [0]


def check(name, ok, info=""):
    N[0] += 1
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  <- " + str(info)))
    if not ok:
        fails.append(name)


TYPES = {"A1.1": "Rom_General", "A1.2": "Rom_Principes_Early_Allied", "A1.3": "Rom_Principes_Early_Allied",
         "E1.1": "Gre_Royal_Cav", "E1.2": "Gre_Bronze_Shield_Pike", "E1.3": "Syr_Greek_Levies",
         "E1.4": "GAR_Gre_Local_Archers"}
POS = {"A1.1": (0, -80, 100), "A1.2": (-60, 0, 200), "A1.3": (0, 0, 200),
       "E1.1": (-150, 200, 100), "E1.2": (0, 200, 256), "E1.3": (0, 260, 300), "E1.4": (150, 220, 132)}
ROLES = {"A1.1": "general", "A1.2": "line1", "A1.3": "line1"}
HID = {"visible": False}


def unit(uid, x, z, men, **kw):
    typ = TYPES[uid]
    role = DB.role_of({"type": typ})
    u = {"id": uid, "side": uid[0], "type": typ, "kind": "cav" if T.is_cav(role) else "ranged" if T.is_missile(role)
         else "inf", "x": float(x), "z": float(z), "bearing": 0.0 if uid[0] == "A" else 180.0, "men": men,
         "routing": False, "moving": False, "visible": True, "ammo": None, "general": uid == "A1.1",
         "width": None, "hidden": False, "under_fire": False, "range": None, "idle": False, "ctl": True, "spear": False}
    u.update(kw)
    return u


def scene(tick, kw=None, pos=None):
    kw, pos = kw or {}, dict(POS, **(pos or {}))
    us = [unit(k, v[0], v[1], **dict({"men": POS[k][2]}, **kw.get(k, {}))) for k, v in pos.items()]
    return {"tick": tick, "phase": "battle", "units": us, "by_id": {u["id"]: u for u in us}, "buildings": {}}


def tactician():
    t = T.Tactician(DB, log=None)
    t.anchor, t.face, t.front_ref = (0.0, 0.0), (0.0, 300.0), None
    t.plan = {"intent": "x", "posture": "attack"}
    t.roles = dict(ROLES)
    t.phase, t.phase_since, t.step_since = "advance", 0, 0
    t.init_men = {k: v[2] for k, v in POS.items()}
    t.battle = {"kind": "field", "ai": "attacker", "text": "BATTLE TYPE FIELD BATTLE: you attack."}
    return t


def block(txt, head):
    """The lines under head up to the next empty line."""
    ls = txt.split("\n")
    if head not in ls:
        return None
    out = []
    for s in ls[ls.index(head) + 1:]:
        if not s:
            break
        out.append(s)
    return out


print("--- 1. nothing to list")
t = tactician()
s0 = scene(10, {"E1.3": HID, "E1.4": dict(HID, ammo=1100)})
check("1 all seen enemies visible, one never seen hidden: no block", BS.lines(t, s0) == [], BS.lines(t, s0))
check("2 st None: no block, no error", BS.lines(t, None) == [])

print("--- 2. ghost and hidden shooter")
s1 = scene(14, {"E1.2": HID, "E1.3": HID, "E1.4": dict(HID, ammo=1100)})
VI.known(t, s1)
# tick 20: E1.2 (seen at tick 10) is a ghost; the real E1.2 moved to (120, 90) and lost men. E1.4 (never seen) shoots.
s2 = scene(20, {"E1.2": dict(HID, men=120), "E1.3": HID, "E1.4": dict(HID, ammo=1000)}, pos={"E1.2": (120, 90)})
t.poshist["E1.2"] = [(10, 0.0, 200.0), (14, 60.0, 150.0), (20, 120.0, 90.0)]   # what step records for hidden units
t.hist["E1.2"] = [(10, 256), (14, 200), (20, 120)]
t.tick = 20
ls = BS.lines(t, s2)
txt = "\n".join(ls)
gb = block(txt, BS.HEAD_GHOST) or []
sb = block(txt, BS.HEAD_SHOOT) or []
check("3 LAST SEEN ENEMIES heading present", BS.HEAD_GHOST in ls, ls)
check("4 one ghost line, for E1.2", len(gb) == 1 and gb[0].startswith("E1.2 "), gb)
g = gb[0] if gb else ""
check("5 ghost line: last seen position (0,200) and men 256", "(0,200)" in g and "256 men" in g, g)
check("6 ghost line: age 'last seen 10 s ago' at the end", g.endswith(" | last seen 10 s ago"), g)
check("7 ghost line: nothing of the real hidden unit (no (120,90), no 120 men, no motion, no losses)",
      "(120,90)" not in g and "120 men" not in g and "moving" not in g and "standing" not in g
      and "men/10 s" not in g and "~" not in g, g)
raw = t.unit_line(dict(VI.get(t, s2, "E1.2")))
check("8 the plain unit_line of the ghost would leak the motion (the test sees the risk)",
      "moving" in raw or "men/10 s" in raw, raw)
check("9 HIDDEN SHOOTERS heading present", BS.HEAD_SHOOT in ls, ls)
check("10 shooter line E1.4 at its real position (150,220), ends with ' | hidden'",
      len(sb) == 1 and sb[0].startswith("E1.4 ") and "(150,220)" in sb[0] and sb[0].endswith(" | hidden"), sb)
check("11 shooters come before last seen enemies", ls.index(BS.HEAD_SHOOT) < ls.index(BS.HEAD_GHOST), ls)
check("12 never seen hidden E1.3 has no line", not any(s.startswith("E1.3") for s in ls), ls)

print("--- 3. briefing of a real tactician")
b = t.briefing(s2, ["test"])
bl = b.split("\n")
check("13 briefing carries both blocks after VISIBLE ENEMIES and before the count line",
      BS.HEAD_SHOOT in bl and BS.HEAD_GHOST in bl and any(s.startswith("VISIBLE ENEMIES") for s in bl)
      and max(i for i, s in enumerate(bl) if s.startswith("VISIBLE ENEMIES")) < bl.index(BS.HEAD_SHOOT)
      and bl.index(BS.HEAD_GHOST) < max(i for i, s in enumerate(bl) if s.startswith("Enemies out of sight")), b[-900:])
check("14 count line unchanged: 3 enemies out of sight (never seen ones included)",
      "Enemies out of sight: 3. Routed or destroyed: 0 own, 0 enemy." in bl, bl[-3:])
ve = block(b, [s for s in bl if s.startswith("VISIBLE ENEMIES")][0]) or []
check("15 VISIBLE ENEMIES lists only E1.1", [s.split(" ")[0] for s in ve] == ["E1.1"], ve)
check("16 never seen E1.3 nowhere in the briefing", "E1.3" not in b, [s for s in bl if "E1.3" in s])
check("17 the briefed bookkeeping is unchanged (visible units only)",
      t.briefed == {"A1.1", "A1.2", "A1.3", "E1.1"}, t.briefed)

print("--- 4. ages and sorting")
s3 = scene(30, {"E1.1": HID, "E1.2": dict(HID, men=120), "E1.3": HID, "E1.4": dict(HID, ammo=1000)},
           pos={"E1.2": (120, 90)})
gb = block("\n".join(BS.lines(t, s3)), BS.HEAD_GHOST) or []
check("18 ghosts sorted by id with their ages: E1.1 seen at 20 (10 s), E1.2 at 10 (20 s), E1.4 shot last at 20 (10 s)",
      [s.split(" ")[0] for s in gb] == ["E1.1", "E1.2", "E1.4"] and gb[0].endswith("last seen 10 s ago")
      and gb[1].endswith("last seen 20 s ago") and gb[2].endswith("last seen 10 s ago"), gb)
check("19 the shooter that stopped shooting is a ghost at its shooting spot (150,220), no longer a shooter",
      len(gb) == 3 and "(150,220)" in gb[2] and BS.HEAD_SHOOT not in BS.lines(t, s3), gb)

print("--- 5. switches")
BS.VIS1B_ON = False
check("20 VIS1B off: no block", BS.lines(t, s3) == [])
check("21 VIS1B off: briefing without the blocks",
      BS.HEAD_GHOST not in t.briefing(s3, ["test"]) and BS.HEAD_SHOOT not in t.briefing(s3, ["test"]))
BS.VIS1B_ON = True
VI.VIS1_ON = False
check("22 VIS1 off: no block (no ghosts, no hidden positions)", BS.lines(t, s3) == [])
VI.VIS1_ON = True


class Boom(object):
    def __getattr__(self, k):
        raise RuntimeError("boom")


check("23 an error gives no block, never raises", BS.lines(Boom(), s3) == [])

VI.VIS1_ON, BS.VIS1B_ON, T.H1_ON, GO.ADV7_ON = SAVE
print("%d checks, %d failed" % (N[0], len(fails)))
raise SystemExit(len(fails))
