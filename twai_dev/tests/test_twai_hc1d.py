"""test_twai_hc1d.py - HC1 fix 12.12. (switch twai_hammercharge.HC1D_ON): a hammer charge dropped for a spear or pike
front is not resumed at the raw front edge. Game test 20261212_192130 (village attack): the javelin cavalry A1.5 rode
round the village and, 150 m from E1.3 at 69 to 77 deg off its facing, flipped between "HC1: keeps the charge (cone
hysteresis)" and "HC1: drops the charge (spear front)" for 80 s (HC.keep has 25 deg of hysteresis, the front drop had
none). Now, after a real drop, the charge on that target is resumed only HC_DROP_MARGIN_DEG beyond the edge (spear 70,
pike block 90 deg) or HC_DROP_KEEP_S after the last real drop. The spear front ban itself stays.
Real unit json: Gre_Hoplites = spear, Gre_Foot_Companions = pike. Start: python twai_dev/tests/test_twai_hc1d.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import io
import contextlib

with contextlib.redirect_stdout(io.StringIO()):   # the frame of test_twai_hc1b (scene helpers), its own checks muted
    try:
        import test_twai_hc1b as B
    except SystemExit:
        pass

HC, SPG = B.HC, B.SPG
fails = []
count = [0]


def check(name, ok, info=""):
    count[0] += 1
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  " + str(info)))
    if not ok:
        fails.append(name)


def run(angles, r=150.0, typ=B.HOPLITE, step=1, tick0=11):
    """flank_order of A1.5 on the bound E1.4, one tick per angle; returns the task letters and the tactician."""
    t = B.tactician()
    t.assign["A1.5"] = ("E1.4", -100)           # waited long: the flank cone alone allows the attack
    HC.attacked(t, "A1.5", "E1.4", 74.0, r, tick0 - 1)
    out = []
    for i, deg in enumerate(angles):
        hx, hz = B.at(deg, r)
        us = [B.real("A1.1", 0, -120), B.real("A1.2", -5, 0), B.real("A1.3", 5, 0), B.real("A1.5", hx, hz),
              B.real("E1.2", -5, 28, bearing=180.0), B.real("E1.4", B.TP[0], B.TP[1], typ=typ, bearing=180.0)]
        st = {"tick": tick0 + i * step, "phase": "battle", "units": us, "by_id": {u["id"]: u for u in us}, "buildings": {}}
        fwd, lat = t.axes()
        o = t.flank_order(st, st["by_id"]["A1.5"], t.foes(st), 1, fwd, lat)
        out.append(o["task"][0])
    return "".join(out), t


def flips(s):
    """(attack to route, route to attack) changes in a string of a and m letters."""
    return s.count("am"), s.count("ma")


def fd(t, deg, now, uid="A1.5", tid="E1.4", typ=B.HOPLITE, r=150.0, **kw):
    """HC.front_drop of rider uid on the spear or pike target tid at deg off its facing (bearing 180)."""
    hx, hz = B.at(deg, r)
    rider = B.real(uid, hx, hz, kind="cav")
    tgt = B.real(tid, B.TP[0], B.TP[1], typ=typ, bearing=180.0, **kw)
    return HC.front_drop(t, {}, rider, tgt, now)


SEQ = [74, 73, 69, 72, 77, 65, 67, 76, 68, 68, 75, 75, 85, 86, 86]   # the angles of A1.5 at 19:30:53 to 19:32:09, 1 s apart

# --- 1. the replay ----------------------------------------------------------------------------------------------------
HC.HC1D_ON = False
off, _ = run(SEQ)
HC.HC1D_ON = True
on, t_on = run(SEQ)
check("before (HC1D off): the raw edge flips the charge at least 3 times route to attack (the observed churn)",
      flips(off)[1] >= 3, off)
check("HC1D on: the observed angles give a single attack to route and a single route to attack change", flips(on) == (1, 1), on)
check("HC1D on: first drop at 69 deg, route through 72, 77, 65, 67, 76, 68, 75 deg (7 ticks in the band)",
      on[:2] == "aa" and on[2:12] == "m" * 10, on)
check("HC1D on: the charge is resumed at 85 deg (past the 70 deg edge plus the margin) and kept at 86",
      on[12:] == "aaa", on)
check("the drop log line stays (spear front, 69 deg) and the band says it keeps off, once per 30 s",
      sum("drops the charge" in x for x in t_on.logs) >= 1 and sum("keeps off E1.4" in x for x in t_on.logs) == 1, t_on.logs)

# --- 2. the band --------------------------------------------------------------------------------------------------------
t = B.tactician()
res = [fd(t, 69, 10), fd(t, 79, 11), fd(t, 81, 12), fd(t, 75, 13)]
check("front_drop: 69 deg real drop, 79 deg held (margin 10), 81 deg free (None), 75 deg held again",
      res[0] is not None and res[1] is not None and res[2] is None and res[3] is not None, res)
t = B.tactician()
fd(t, 69, 10)
check("held for 20 s after the drop (tick 30), free at tick 31 (HC_DROP_KEEP_S)",
      fd(t, 75, 30) is not None and fd(t, 75, 31) is None, "")
t = B.tactician()
fd(t, 69, 0)
a = fd(t, 75, 15)
fd(t, 68, 18)                                  # a new real drop refreshes the window
b = fd(t, 75, 35)
c = fd(t, 75, 39)
check("a new real drop refreshes the window: held at 15 s, held at 35 s (17 s after the new drop), free at 39 s",
      a is not None and b is not None and c is None, (a, b, c))
t = B.tactician()
fd(t, 69, 10)
check("another target (E1.7) at 75 deg is no band: only the dropped target is held",
      fd(t, 75, 11, tid="E1.7") is None, "")
t = B.tactician()
fd(t, 69, 10)
check("another rider (A1.6) at 75 deg is no band: the memory is per rider", fd(t, 75, 11, uid="A1.6") is None, "")
t = B.tactician()
check("no drop before: 75 deg is no band (the first attack at the flank goes out as before)", fd(t, 75, 11) is None, "")
t = B.tactician()
fd(t, 69, 10)
check("a routing target is never held", fd(t, 75, 11, routing=True) is None, "")

# --- 3. the pike block (edge 90 deg) ----------------------------------------------------------------------------------
t = B.tactician()
p = [fd(t, 85, 10, typ=B.PIKE), fd(t, 95, 11, typ=B.PIKE), fd(t, 101, 12, typ=B.PIKE)]
check("pike block: 85 deg real drop, 95 deg held (edge 90 plus 10), 101 deg free",
      p[0] is not None and p[1] is not None and p[2] is None, p)
t = B.tactician()
check("pike block, no drop before: 95 deg is the flank of the block, attacked as before (test hc1b)",
      fd(t, 95, 10, typ=B.PIKE) is None, "")

# --- 4. switches --------------------------------------------------------------------------------------------------------
HC.HC1D_ON = False
t = B.tactician()
fd(t, 69, 10)
off_d = fd(t, 75, 11)
HC.HC1D_ON = True
check("HC1D_ON False: no band, 75 deg right after the drop is free (as before the fix)", off_d is None, off_d)
HC.HC1B_ON = False
t = B.tactician()
off_b = [fd(t, 69, 10), fd(t, 75, 11)]
HC.HC1B_ON = True
check("HC1B_ON False: no drop and no band at all", off_b == [None, None], off_b)
t = B.tactician()
fd(t, 69, 10)
HC.HC1_ON = False
off_a = fd(t, 75, 11)
HC.HC1_ON = True
check("HC1_ON False: no band", off_a is None, off_a)

# --- 5. never raises, no new attribute on the tactician ---------------------------------------------------------------
check("front_drop with now None does not raise and holds nothing",
      HC._band(B.tactician(), B.real("A1.5", 0, 0, kind="cav"), B.real("E1.4", 1, 1, typ=B.HOPLITE), 75.0, None) is False, "")
t = B.tactician()
fd(t, 69, 10)
check("the memory lives in the existing _hc1 dict (key drop), no new tactician attribute",
      "drop" in t._hc1 and t._hc1["drop"]["A1.5"]["tid"] == "E1.4", getattr(t, "_hc1", None))

if fails:
    print("RESULT hc1d: %d of %d FAILED: %s" % (len(fails), count[0], "; ".join(fails)))
    raise SystemExit(len(fails))
print("RESULT hc1d: OK (%d checks)" % count[0])
