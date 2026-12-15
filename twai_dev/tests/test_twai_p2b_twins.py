"""test_twai_p2b_twins.py - SYSMAP P2b table B: parameter twins merged into one twai_unitq helper that takes the
constants, texts or memories as parameters. Each helper is checked against a copy of the old code (REF below, taken
from the modules before the merge), and each former copy (a one-line call now) is checked for its log text and cadence.
Start: python twai_dev/tests/test_twai_p2b_twins.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import importlib

import twai_unitq as U

fails = []


def check(name, ok, info=""):
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  " + str(info)))
    if not ok:
        fails.append(name)


class T:
    """A tac with a log list; boom makes log() raise."""

    def __init__(self, boom=False):
        self.lines, self.boom = [], boom

    def log(self, s):
        if self.boom:
            raise RuntimeError("log")
        self.lines.append(s)


def state(t):
    return repr(sorted((k, v if not isinstance(v, set) else sorted(v)) for k, v in t.__dict__.items()
                       if k not in ("lines", "boom")))


# ---- the old copies (code of the modules before the merge)
def old_err_always(tac, e):
    try:
        tac.log("X error: %s: %s" % (type(e).__name__, e))
    except Exception:  # noqa
        pass


def old_err_flag(tac, e):
    try:
        if not tac.__dict__.get("_xerr"):
            tac.__dict__["_xerr"] = True
            tac.log("X error: %s: %s" % (type(e).__name__, e))
    except Exception:  # noqa
        pass


def old_err_mem(tac, m, e):
    if m is not None and m.get("err"):
        return
    if m is not None:
        m["err"] = True
    try:
        tac.log("X error: %s: %s" % (type(e).__name__, e))
    except Exception:  # noqa
        pass


def old_broken(tac, mem, ex):
    if not mem["broken"]:
        mem["broken"] = True
        try:
            tac.log("X error: %s: %s" % (type(ex).__name__, ex))
        except Exception:  # noqa
            pass


def old_err_msg(tac, ex):
    msg = "%s: %s" % (type(ex).__name__, ex)
    try:
        seen = tac.__dict__.setdefault("_xerr", set())
        if msg not in seen:
            seen.add(msg)
            tac.log("X error: %s" % msg)
    except Exception:  # noqa
        pass


EXC = [ValueError("a"), KeyError("b"), ValueError("a"), RuntimeError("c")]


def run(fn, boom):
    t = T(boom)
    for ex in EXC:
        fn(t, ex)
    return t.lines, state(t)


for boom in (False, True):
    tag = " (log raises)" if boom else ""
    check("01 err_always = old copy" + tag,
          run(lambda t, e: U.err_always(t, "X error: %s: %s", e), boom) == run(old_err_always, boom))
    check("02 err_flag = old copy" + tag,
          run(lambda t, e: U.err_flag(t, "_xerr", "X error: %s: %s", e), boom) == run(old_err_flag, boom))
    check("03 err_msg = old copy" + tag,
          run(lambda t, e: U.err_msg(t, t.__dict__.setdefault("_xerr", set()), "X error: %s", e), boom)
          == run(old_err_msg, boom))
    ma, mb = {"err": False}, {"err": False}
    check("04 err_mem with a memory = old copy" + tag,
          run(lambda t, e: U.err_mem(t, ma, "X error: %s: %s", e), boom) == run(lambda t, e: old_err_mem(t, mb, e), boom)
          and ma == mb)
    check("05 err_mem without a memory logs every time" + tag,
          run(lambda t, e: U.err_mem(t, None, "X error: %s: %s", e), boom) == run(lambda t, e: old_err_mem(t, None, e), boom))
    ma, mb = {"broken": False}, {"broken": False}
    check("06 err_mem key broken = old _broken" + tag,
          run(lambda t, e: U.err_mem(t, ma, "X error: %s: %s", e, key="broken"), boom)
          == run(lambda t, e: old_broken(t, mb, e), boom) and ma == mb)
check("07 err_flag with own arguments", (lambda t: (U.err_flag(t, "_f", "Y error (%s): %s", ValueError("q"), args=("w", "q")), t.lines)[1])(T()) == ["Y error (w): q"])

# ---- the former copies: one line each, same text, same cadence
ERR_KINDS = {
    "flag": "twai_cmdchar twai_cmdeleph twai_cmdlead twai_cmdline twai_cmdmiss twai_cmdskirm twai_attackpos twai_position twai_terrainmap".split(),
    "always": "twai_advtell twai_arbclaim twai_arbiter twai_armycensus twai_line2help".split(),
    "mem": "twai_backtoback twai_convexline twai_frontface twai_onefront twai_widenline twai_groupbrief twai_grouporder twai_missiletarget twai_vilcmd twai_genclaude "
           "twai_huntchain twai_huntleash twai_farshooter twai_shooterrisk".split(),
    "msg": "twai_genrescue2 twai_wingguard".split(),
}
bad = []
for kind, mods in ERR_KINDS.items():
    for name in mods:
        mod = importlib.import_module(name)
        t = T()
        mod._err(t, ValueError("one"))
        mod._err(t, ValueError("one"))
        n = len(t.lines)
        want = 2 if kind == "always" else 1
        if n != want or "one" not in t.lines[0] or "error" not in t.lines[0].lower():
            bad.append((name, t.lines))
check("08 every former _err logs its text, once per run (every time for the always kind): %d modules" % sum(map(len, ERR_KINDS.values())),
      not bad, bad[:2])
bad = []
for name, args in (("twai_cmdcav", ("CMD4",)), ("twai_cmdhelp", ("CMD5",)), ("twai_pursuit2", ("PU2",))):
    mod = importlib.import_module(name)
    t, m = T(), {"err": False}
    mod._err(t, m, ValueError("one"))
    mod._err(t, m, ValueError("one"))
    t2 = T()
    mod._err(t2, None, ValueError("one"))
    mod._err(t2, None, ValueError("one"))
    if len(t.lines) != 1 or len(t2.lines) != 2 or not t.lines[0].startswith(args[0] + " error: ValueError: one"):
        bad.append((name, t.lines, t2.lines))
bad = []
for name, attr in (("twai_cavexit", "_cx1"), ("twai_exitpoint", "_arb7c"), ("twai_mayleave", "_arb7a"),
                   ("twai_ridertable", "_f5t1"), ("twai_streetexit", "_sx1")):
    mod = importlib.import_module(name)
    t = T()
    mod._err(t, ValueError("one"))
    mod._err(t, ValueError("one"))
    t2 = T()
    t2.__dict__[attr] = {"x": 1}
    mod._err(t2, ValueError("one"))
    mod._err(t2, ValueError("one"))
    if len(t.lines) != 2 or len(t2.lines) != 1:
        bad.append((name, t.lines, t2.lines))
check("08b cavexit, exitpoint, mayleave, ridertable, streetexit: every time without their memory, once with it", not bad, bad)
bad = []
for name, attr in (("twai_genguard", "_ge3"), ("twai_genpos", "ge4")):
    mod = importlib.import_module(name)
    t = T()
    mod._err(t, ValueError("one"))
    mod._err(t, ValueError("one"))
    t2 = T()
    t2.__dict__[attr] = {"err": set()}
    mod._err(t2, ValueError("one"))
    mod._err(t2, ValueError("one"))
    mod._err(t2, KeyError("two"))
    if len(t.lines) != 2 or len(t2.lines) != 2:
        bad.append((name, t.lines, t2.lines))
check("08c genguard and genpos: every time without their set, once per message with it", not bad, bad)
bad = []
check("09 cmdcav, cmdhelp, pursuit2 _err with and without a memory", not bad, bad)
bad = []
for name, pre in (("twai_alone", "ALN1 error (w): one"), ("twai_phalclose", "PHC1 error (w): one")):
    mod = importlib.import_module(name)
    t = T()
    mod._err(t, "w", ValueError("one"))
    mod._err(t, "w", ValueError("one"))
    if t.lines != [pre]:
        bad.append((name, t.lines))
check("10 alone and phalclose _err keep their own text", not bad, bad)
bad = []
for name, pre in (("twai_elchain", "EL4 error: ValueError: one"), ("twai_elescort", "EL3 error: ValueError: one"),
                  ("twai_elesupport", "EL5 error: ValueError: one"), ("twai_strikelane", "GS1 error: ValueError: one")):
    mod = importlib.import_module(name)
    t = T()
    mod._broken(t, ValueError("one"))
    mod._broken(t, ValueError("one"))
    if len(t.lines) != 1 or not t.lines[0].startswith(pre):
        bad.append((name, t.lines))
check("11 the four _broken log once with their own text", not bad, bad)


# ---- say helpers (log a line once, or again after some seconds)
INF = float("inf")


def old_say_every_a(tac, m, key, now, text, every=30):
    if now - m["said"].get(key, -INF) >= every:
        m["said"][key] = now
        tac.log(text)


def old_say_every_b(tac, m, key, now, text, every=30):
    if m["said"].get(key) is None or now - m["said"][key] >= every:
        m["said"][key] = now
        tac.log(text)


def old_say_every_safe(tac, m, key, now, text, every=30):
    if now - m["said"].get(key, -9999) >= every:
        m["said"][key] = now
        U.log(tac, text)


def old_say_window(tac, m, key, now, text, every=10):
    last = m.setdefault("said", {}).get(key)
    if last is not None and 0 <= now - last < every:
        return False
    m["said"][key] = now
    tac.log(text)
    return True


def old_say_once_safe(tac, m, key, text):
    if key not in m["said"]:
        m["said"].add(key)
        U.log(tac, text)


def old_say_capped(tac, s, key, text):
    if s.get(key) != text:
        if len(s) > 80:
            s.clear()
        s[key] = text
        tac.log(text)


SEQ = [("a", 10, "t1"), ("a", 12, "t1"), ("b", 12, "t2"), ("a", 45, "t1"), ("a", 44, "t3"), ("b", 100, "t2"),
       ("a", 5, "t4"), ("c", 0, "t5")] + [("k%d" % i, 200 + i, "x%d" % i) for i in range(95)] + [("k3", 400, "y")]


def seq(fn, boom, mem):
    t = T(boom)
    res = []
    for k, n, x in SEQ:
        try:
            res.append(fn(t, mem, k, n, x))
        except RuntimeError as e:
            res.append(("raised", str(e)))
    return t.lines, repr(mem), res


for boom in (False, True):
    tag = " (log raises)" if boom else ""
    check("12 say_every = old copy with the default minus infinity" + tag,
          seq(lambda t, m, k, n, x: U.say_every(t, m, k, n, x, 30), boom, {"said": {}})
          == seq(old_say_every_a, boom, {"said": {}}))
    check("13 say_every = old copy that tests for None" + tag,
          seq(lambda t, m, k, n, x: U.say_every(t, m, k, n, x, 60), boom, {"said": {}})
          == seq(lambda t, m, k, n, x: old_say_every_b(t, m, k, n, x, 60), boom, {"said": {}}))
    check("14 say_every safe = old copy that ignores log errors" + tag,
          seq(lambda t, m, k, n, x: U.say_every(t, m, k, n, x, 30, safe=True), boom, {"said": {}})
          == seq(old_say_every_safe, boom, {"said": {}}))
    check("15 say_window = old copy (returns whether it logged)" + tag,
          seq(lambda t, m, k, n, x: U.say_window(t, m, k, n, x, 10), boom, {})
          == seq(old_say_window, boom, {}))
    check("16 say_once_safe = old copy" + tag,
          seq(lambda t, m, k, n, x: U.say_once_safe(t, m, k, x), boom, {"said": set()})
          == seq(lambda t, m, k, n, x: old_say_once_safe(t, m, k, x), boom, {"said": set()}))
    check("17 say_capped = old copy" + tag,
          seq(lambda t, m, k, n, x: U.say_capped(t, m["said"], k, x), boom, {"said": {}})
          == seq(lambda t, m, k, n, x: old_say_capped(t, m["said"], k, x), boom, {"said": {}}))

EVERY = ("twai_cmdassign twai_cmdbig twai_cmdchar twai_cmdeleph twai_cmdlead twai_cmdline twai_cmdmiss twai_cmdshoot "
         "twai_cmdskirm twai_linebook twai_defattack twai_front2 twai_gangup twai_oneside twai_detailstrike twai_genmass "
         "twai_supattack twai_elshock twai_pikewait").split()
bad = []
for name in EVERY:
    mod = importlib.import_module(name)
    t, m = T(), {"said": {}}
    mod._say(t, m, "k", 10, "one")
    mod._say(t, m, "k", 12, "one")
    mod._say(t, m, "k", 500, "one")
    if len(t.lines) != 2 or not t.lines[0].endswith("one") or m["said"] != {"k": 500}:
        bad.append((name, t.lines))
check("18 the 19 cooldown _say copies log at 10 and 500 s but not at 12 s, text and prefix kept: %d modules" % len(EVERY), not bad, bad[:2])
bad = []
for name in "twai_cavspear twai_line2help twai_spearguard twai_streetnet twai_vilbrief".split():
    mod = importlib.import_module(name)
    t = T()
    mod._say(t, "k", "one")
    mod._say(t, "k", "one")
    mod._say(t, "j", "two")
    if t.lines != ["one", "two"]:
        bad.append((name, t.lines))
check("19 the five once-per-key _say copies log each key once", not bad, bad)
bad = []
for name in "twai_hammercharge twai_hammercommit twai_huntchain twai_huntleash twai_evadeturn twai_skirmevade".split():
    mod = importlib.import_module(name)
    t = T()
    mod._say(t, "k", "one")
    mod._say(t, "k", "one")
    if t.lines != ["one"]:
        bad.append((name, t.lines))
check("20 hammer, hunt and evade _say copies log a text once", not bad, bad)


# ---- memory accessors (state dict kept in tac.__dict__ under an own key)
def old_mem_get(tac):
    m = tac.__dict__.get("_k")
    if m is None:
        m = tac.__dict__["_k"] = {"a": 1}
    return m


def old_mem_tick(tac, now):
    m = tac.__dict__.get("_k")
    if m is None or (m.get("tick") is not None and now < m["tick"]):
        m = tac.__dict__["_k"] = {"tick": None, "a": 1}
    m["tick"] = now
    return m


def mem_run(fn):
    t = T()
    out = []
    for now in (5, 7, 3, 8, 8):
        m = fn(t, now)
        m["mark"] = now
        out.append((dict(m), state(t)))
    t.__dict__["_k"] = None   # a state reset to None builds a new memory
    out.append(repr(fn(t, 9)))
    return out


check("21 mem_get = old copy (missing, present, reset to None)",
      mem_run(lambda t, now: U.mem_get(t, "_k", lambda: {"a": 1})) == mem_run(lambda t, now: old_mem_get(t)))
check("22 mem_tick = old copy (time going back builds a new memory)",
      mem_run(lambda t, now: U.mem_tick(t, "_k", now, lambda: {"tick": None, "a": 1})) == mem_run(old_mem_tick))
MEMS = ("twai_backtoback twai_bindsafe twai_blockattack twai_blockorder twai_blockswap twai_brace twai_cavexit twai_cavkeep "
        "twai_cavring twai_cmdstay twai_convexline twai_depth twai_detailstrike twai_encircle twai_exitpoint twai_forestdeploy "
        "twai_forestdet twai_frontface twai_gamespeed twai_genclaude twai_genmass twai_genradius twai_groups twai_guardhold "
        "twai_javgeneral twai_line2help twai_linefront twai_mayleave twai_mcavcover twai_meleekeep twai_missileduel "
        "twai_missilestick twai_onefront twai_oneside twai_pairside twai_phaltruth twai_pikeback twai_pikewait twai_pikewall "
        "twai_refront twai_ridertable twai_skirmbind twai_skirmevade twai_skirmfoot twai_slotwidth twai_spearsongen "
        "twai_streetexit twai_strikecycle twai_twofront twai_vilcity twai_widenline").split()
bad = []
for name in MEMS:
    mod = importlib.import_module(name)
    t = T()
    try:
        if "now" in mod._mem.__code__.co_varnames[:mod._mem.__code__.co_argcount]:
            m1 = mod._mem(t, 5)
            m2 = mod._mem(t, 7)
            m3 = mod._mem(t, 3)   # time went back: a new battle
            ok = m1 is m2 and m3 is not m2 and m3.get("tick") in (3, None) and len(set(t.__dict__) - {"lines", "boom"}) == 1
        else:
            m1, m2 = mod._mem(t), mod._mem(t)
            ok = m1 is m2 and len(set(t.__dict__) - {"lines", "boom"}) == 1
    except Exception as e:  # noqa
        ok = False
        m1 = e
    if not ok:
        bad.append(name)
check("23 the %d former _mem copies keep one memory per battle under one key" % len(MEMS), not bad, bad[:3])


# ---- detach: uid out of every group but keep
import copy
import random


def old_take_out(groups, uid, keep=None):
    for i in range(len(groups) - 1, -1, -1):
        x = groups[i]
        if x is keep or uid not in (x.get("units") or []):
            continue
        nx = dict(x, units=[v for v in x["units"] if v != uid])
        if x.get("positions"):
            nx["positions"] = [p for p in x["positions"] if p.get("unit") != uid]
        if nx["units"]:
            groups[i] = nx
        else:
            del groups[i]


def rand_groups(rnd):
    ids = ["a", "b", "c", "d"]
    gs = []
    for _ in range(rnd.randint(0, 5)):
        us = rnd.sample(ids, rnd.randint(0, 3))
        g = {"name": "g%d" % len(gs), "units": us}
        if rnd.random() < 0.5:
            g["positions"] = [{"unit": u, "x": 1} for u in us]
        if rnd.random() < 0.1:
            del g["units"]
        gs.append(g)
    return gs


rnd = random.Random(7)
same = True
for _ in range(400):
    gs = rand_groups(rnd)
    uid = rnd.choice(["a", "b", "c", "z"])
    k = rnd.randrange(len(gs) + 1)
    a, b = copy.deepcopy(gs), copy.deepcopy(gs)
    ka = a[k] if k < len(a) and rnd.random() < 0.5 else None
    kb = b[a.index(ka)] if ka is not None else None
    U.detach(a, uid, ka)
    old_take_out(b, uid, kb)
    same = same and a == b
check("24 detach = old loop (random groups, with and without a kept group)", same)
import twai_linekeep as LK
import twai_arbclaim as AC
gs = [{"name": "x", "units": ["a", "b"], "positions": [{"unit": "a"}, {"unit": "b"}]}, {"name": "y", "units": ["a"]}]
LK.take_out(gs, "a")
gg = [{"name": "x", "units": ["a"]}, {"name": "y", "units": ["b", "a"]}]
keep = gg[1]
res = AC.take(T(), gg, "a", keep, "FC1", "w", 5)
check("25 linekeep.take_out and arbclaim.take use it",
      gs == [{"name": "x", "units": ["b"], "positions": [{"unit": "b"}]}] and res is keep
      and gg == [{"name": "y", "units": ["b", "a"]}], gg)


# ---- fort_gaps with a game and a snap parameter (twai_fort2._gaps is the fitted-frame call of the same loop)
import twai_fort as F
import twai_fort2 as F2
import twai_paths as P

KARTEN = P.data_path(P.game_dir(), "twai_karten")
F._MODELS.pop(KARTEN, None)
fm = F.encampment(KARTEN)
if fm is None:
    print("SKIP  26 no encampment tile in the map dump")
else:
    fr = fm.fr2
    check("26 twai_fort2._gaps = twai_fort.fort_gaps(m, fr.game, snap) and it has gaps",
          F2._gaps(fm, fr) == F.fort_gaps(fm, fr.game, F2._snap) and len(F2._gaps(fm, fr)) > 0 and fm.gaps == F2._gaps(fm, fr))


# ---- LogTail (artillery, genabil): one base class with the file reading, parse() per module
import os
import tempfile
import twai_artillery as ART
import twai_genabil as GA

d = tempfile.mkdtemp()
lp = os.path.join(d, "twai_log.txt")
open(lp, "w").write("old line\n")
res = []
for cls, line, want in ((ART.LogTail, "Ammo A1.9 artillery_poison failed: no", ("A1.9", "artillery_poison", "Ammo A1.9 artillery_poison failed: no")),
                        (GA.LogTail, "[1] order A1.2,ability,com_x: refused", ("A1.2", "com_x", False, "refused"))):
    tail = cls(lp, every_s=0)
    first = tail.poll(1.0)
    with open(lp, "a") as f:
        f.write(line + "\nnoise\n")
    got = tail.poll(2.0)
    again = tail.poll(3.0)
    with open(lp, "w") as f:
        f.write("")
    cut = tail.poll(4.0)   # the file got shorter: position reset to 0
    with open(lp, "a") as f:
        f.write(line + "\n")
    after = tail.poll(5.0)
    quiet = cls(lp, every_s=10)
    quiet.poll(100.0)
    res.append((first == [], got == [want], again == [], cut == [], after == [want], quiet.poll(101.0) == [],
                isinstance(tail, U.LogTailBase)))
    open(lp, "w").write("old line\n")
check("27 ART.LogTail and GA.LogTail read only new lines, reset on a shorter file, wait every_s, parse their own lines",
      all(all(r) for r in res), res)


# ---- release_old (village, river, ambush2): claims of last tick that were not rewritten are released
class FakeACL:
    def __init__(self, claims, boom=()):
        self.claims, self.released, self.boom = claims, [], set(boom)

    def claim_of(self, tac, uid):
        if uid in self.boom:
            raise RuntimeError("claim")
        return self.claims.get(uid)

    def release(self, tac, uid):
        self.released.append(uid)


def old_release(tac, s, acl, test):
    for uid in s["mine"] - s["mine_now"]:
        try:
            c = acl().claim_of(tac, uid)
            if c and test(c.get("src")):
                acl().release(tac, uid)
        except Exception:  # noqa
            pass
    s["mine"] = s["mine_now"]


def rel_run(fn):
    out = []
    for claims in ({"a": {"src": "X"}, "b": {"src": "Y"}, "c": None, "d": {"src": "X"}}, {}):
        a = FakeACL(claims, boom=("d",))
        s = {"mine": {"a", "b", "c", "d", "e"}, "mine_now": {"e"}}
        fn(T(), s, lambda: a, lambda src: src == "X")
        out.append((sorted(a.released), sorted(s["mine"])))
    return out


check("28 release_old = old loop (own claims released, a failing claim read skipped, mine := mine_now)",
      rel_run(U.release_old) == rel_run(old_release), rel_run(U.release_old))

if fails:
    print("RESULT p2b_twins: %d FAILED: %s" % (len(fails), "; ".join(fails)))
    raise SystemExit(1)
print("RESULT p2b_twins: OK (0 errors)")
