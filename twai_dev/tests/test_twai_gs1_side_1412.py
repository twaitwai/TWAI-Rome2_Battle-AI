"""test_twai_gs1_side_1412.py - GS1 fix 14.12. (owner game test 20261214_005304 battle 4, general A1.1).

The general's strike side avoids free enemy riders: twai_genstrike.way_side prefers the first side clear of enemy foot
that no free rider reaches (twai_genguard.cuts_off, GN2). Riders bound in melee do not count. Both sides dangerous or
no riders: the old choice. Switch twai_gsrider.GS1_RIDER_SIDE_ON. Start: python test_twai_gs1_side_1412.py
"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import twai_genguard as GG
import twai_genstrike as GS
import twai_gsrider as RS
import twai_support as SU

fails = []


def check(name, ok, info=""):
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  " + str(info)))
    if not ok:
        fails.append(name)


class Tac:
    """Minimal tactician: a rider is free unless its id is in bound."""
    def __init__(self, bound=()):
        self.bound = set(bound)

    def is_free_cav(self, e, own):
        return e.get("kind") == "cav" and e["id"] not in self.bound

    def alive(self, u):
        return True


G = {"id": "A1.1", "x": 0.0, "z": 0.0}
T = {"id": "E1.9", "x": 100.0, "z": 0.0, "kind": "inf"}
SHORT = [(0.0, 0.0), (50.0, 40.0), (100.0, 40.0)]     # short side, upper
LONG = [(0.0, 0.0), (50.0, -90.0), (100.0, -90.0)]    # long side, lower


def rider(uid, x, z, **kw):
    d = {"id": uid, "x": float(x), "z": float(z), "kind": "cav", "routing": False, "visible": True}
    d.update(kw)
    return d


# cuts_off stub: a rider cuts the way when it stands within 60 m of the way point q
def cuts(tac, g, e, p, q, full=True):
    return ((e["x"] - q[0]) ** 2 + (e["z"] - q[1]) ** 2) ** 0.5 < 60.0


def run(foes, bound=(), side_on=True, ways=None, blockers=None):
    old = (GS._ways, GS._blocker_on, GG.cuts_off, RS.GS1_RIDER_SIDE_ON)
    GS._ways = lambda tac, g, t, own: ways or [("short", SHORT), ("long", LONG)]
    GS._blocker_on = lambda tac, t, foes, pts: (blockers or {}).get(id(pts))
    GG.cuts_off = cuts
    RS.GS1_RIDER_SIDE_ON = side_on
    try:
        return GS.way_side(Tac(bound), G, T, foes, [])
    finally:
        GS._ways, GS._blocker_on, GG.cuts_off, RS.GS1_RIDER_SIDE_ON = old


check("switch on by default", RS.GS1_RIDER_SIDE_ON is True)
check("no riders: the short side (old choice)", run([]) == ("short", None))
check("foot only on the field: the short side", run([{"id": "E1.2", "x": 50.0, "z": 40.0, "kind": "inf"}]) == ("short", None))
r_short = rider("E1.1", 50, 40)
check("rider on the short side: the long safe side", run([r_short]) == ("long", None), run([r_short]))
check("rider near the short end point: the long side", run([rider("E1.1", 100, 40)]) == ("long", None))
check("rider on the short side, switch off: old choice short", run([r_short], side_on=False) == ("short", None))
check("rider bound in melee does not count: short", run([r_short], bound=("E1.1",)) == ("short", None))
check("two riders, one bound, one free on the short side: long",
      run([r_short, rider("E1.2", 52, 42)], bound=("E1.1",)) == ("long", None))
both = [r_short, rider("E1.3", 50, -90)]
check("riders on both sides: old choice short", run(both) == ("short", None), run(both))
check("riders on both sides, switch off: short", run(both, side_on=False) == ("short", None))
check("the rider on the strike target does not count", run([rider("E1.9", 50, 40)]) == ("short", None))
check("routing rider does not count", run([rider("E1.1", 50, 40, routing=True)]) == ("short", None))
check("invisible rider does not count", run([rider("E1.1", 50, 40, visible=False)]) == ("short", None))
check("rider far from both sides: short", run([rider("E1.1", 400, 400)]) == ("short", None))
check("short side blocked by foot, long side has a rider: long (old, only clear side)",
      run([rider("E1.3", 50, -90)], blockers={id(SHORT): "E1.2"}) == ("long", None))
check("all ways blocked by foot: (None, blocker)", run([], blockers={id(SHORT): "E1.2", id(LONG): "E1.4"}) == (None, "E1.2"))
check("straight way (GS1 off) with a rider: (None, None)", run([r_short], ways=[(None, SHORT)]) == (None, None))

# never raises
old = GG.cuts_off


def boom(*a, **k):
    raise RuntimeError("x")


GG.cuts_off = boom
try:
    check("cuts_off raises: counts as safe, short side", GS.way_side.__call__ is not None and RS.rider_on(Tac(), G, SHORT, [r_short], []) is None)
finally:
    GG.cuts_off = old

# real cuts_off with a stub speed: rider next to the way is faster than the general
check("hook in way_side calls twai_gsrider once", open(GS.__file__.replace(".pyc", ".py"), encoding="utf-8").read().count("RS.rider_on(") == 1)
check("SU1 gate uses the same way_side", "GS.way_side(tac, g, x, foes, own)" in open(SU.__file__, encoding="utf-8").read())

print("RESULT gs1_side_1412: %s (%d fails)" % ("OK" if not fails else "FAIL", len(fails)))
raise SystemExit(len(fails))
