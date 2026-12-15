"""test_twai_w2_cau1.py - W2.3 CAU1: attack against caution in the ARB5 resolver (twai_caution.py).

A caution rule offers its alternative group (twai_caution.offer); the resolver rule weighs it against the attack of
the other candidates with T from KU1 (twai_judge.threshold): attack wins at ratio >= T (after caution: T + KU1_HYST),
caution wins below T (after attack: below T - KU1_HYST), "save the army" is always caution; the loser leaves the
candidate list. Checks: A switch and tables, B the weighing (T, both hysteresis ways, goal, risk, kind), C the list
(loser removed, other target drops out, protected candidates, never empty, memory, log), D the real resolver slot
(on and off), the rank tables, owner row, adapter, E the ratio helpers, F a siege or sea battle is never touched.
Synthetic stub tactician (frame of test_twai_arb5b). Start: python twai_dev\\tests\\test_twai_w2_cau1.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import copy
import re

import twai_scene as S   # sets TWAI_GAME to a fresh temp folder before any runtime import

S.ensure_hashseed()

import twai_arb5b as B5  # noqa: E402
import twai_arbiter as ARB  # noqa: E402
import twai_caution as CAU  # noqa: E402
import twai_commit as CM  # noqa: E402
import twai_judge as KU  # noqa: E402
import twai_propose as PRO  # noqa: E402

fails = []
N = [0]


def check(name, ok, info=""):
    N[0] += 1
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  " + str(info)[:600]))
    if not ok:
        fails.append(name)


class setting:
    """with setting([(module, name, value)]): values set, restored afterwards."""
    def __init__(self, pairs):
        self.pairs, self.old = pairs, []

    def __enter__(self):
        for mod, name, v in self.pairs:
            self.old.append((mod, name, getattr(mod, name)))
            setattr(mod, name, v)
        return self

    def __exit__(self, *exc):
        for mod, name, v in reversed(self.old):
            setattr(mod, name, v)
        return False


GROUPS = [
    ("A1 switch OFF by default, rule registered in the resolver, plan section 8 risk values (SP2 0.8, SCV1 1.0, FX1 0.6, VIL5 0.3, village knot 0.4)", ["A1", "A2", "A3"]),
    ("A2 off: no offer, soft False, the rule returns the very same list, no memory, no line", ["A4"]),
    ("A3 on: the offer is a safety job proposal with the cau record and a CAU1 group name; unknown source, no group or no ratio is no offer", ["A5", "A6"]),
    ("B1 attack wins at ratio >= T, caution wins just below T (the loser leaves the list)", ["B1", "B2"]),
    ("B2 hysteresis from caution: a ratio just above T stays caution, T + KU1_HYST goes attack", ["B3", "B4"]),
    ("B3 hysteresis from attack: just below T stays attack, below T - KU1_HYST falls to caution", ["B5", "B6"]),
    ("B4 goal save the army: caution always (also after an attack was running)", ["B7", "B8"]),
    ("B5 the goal shifts T (pursue attacks where hold keeps caution)", ["B9"]),
    ("B6 risk and kind shift T", ["B10", "B11"]),
    ("B7 an old hysteresis memory is forgotten after CAU1_MEM_S", ["B12"]),
    ("C1 an offer against another target or another way drops out; a way offer is weighed against the same way", ["C1", "C2"]),
    ("C2 a melee or emergency candidate is never the loser", ["C3"]),
    ("C3 the list never gets empty; no offer or another dimension leaves the list untouched", ["C4", "C5"]),
    ("C4 log: one line per weighing 'CAU1: <unit> <target> ratio r T t goal g -> caution (<rule>)', rate-limited per unit, counters", ["C6", "C7", "C8"]),
    ("D1 resolver slot on: low ratio runs the caution group, high ratio keeps the hunt, save the army runs caution", ["D1", "D2", "D3"]),
    ("D2 resolver slot off: no offer, the hunt stays, no CAU1 line or memory", ["D4"]),
    ("D3 rank: tier caution 300 and the plan 5.1 columns only with CAU1_ON", ["D5", "D6"]),
    ("D4 family caution is live and activates the goal rank only with CAU1_ON", ["D7", "D8"]),
    ("D5 OWNERS row CAU1 and the ARB7b adapter (ends 3 ticks after the last offer)", ["D9", "D10"]),
    ("E1 ratio from existing functions: rider (gangpower.strength, bound units, flank) and elephant (elstrength.gang)", ["E1", "E2"]),
    ("E2 way ratio from grpcheck.mover out[r]; an error gives None", ["E3", "E4"]),
    ("F1 siege or sea battle: no offer, the group stays, no line, no memory", ["F1"]),
    ("F2 a leftover offer is removed there without weighing; soft() is False", ["F2", "F3"]),
]
_got = {}


def sub(label, ok, info=""):
    """Collect a sub-check by its label (first token); a group of GROUPS reports one check when complete."""
    _got[label.split()[0]] = (bool(ok), info)
    for title, members in GROUPS:
        if label.split()[0] in members and all(m in _got for m in members):
            bad = [(m, _got[m][1]) for m in members if not _got[m][0]]
            check(title, not bad, bad)


ON = [(CAU, "CAU1_ON", True)]


class Tac:
    """Stub tactician: tick, log, the CMD board with the goal; siege=True is a siege (or sea) battle."""
    def __init__(self, tick=100, goal="attack", siege=False):
        self.tick, self.notes, self.lines, self._siege = tick, {}, [], siege
        self.board = {"goal": {"army": goal}} if goal else {}

    def log(self, t):
        self.lines.append(t)

    def siege_def(self):
        return self._siege

    def siege_att(self):
        return False

    def posture(self):
        return "attack"


def unit(uid, x, z, **kw):
    return dict({"id": uid, "side": uid[0], "x": float(x), "z": float(z), "men": 150, "type": "Rom_Hastati",
                 "kind": "inf", "routing": False}, **kw)


def st_at(tick, by=()):
    return {"tick": tick, "pa1_field": True, "by_id": {u["id"]: u for u in by}, "units": list(by)}


U = [unit("A1.8", 30, -20, kind="cav"), unit("E1.7", 0, 4), unit("E1.9", 90, 40)]
HUNT = {"name": "Hunt A1.8", "units": ["A1.8"], "task": "attack", "target": "E1.7", "run": True}
HOLD = {"task": "halt", "run": False}
LASTS = [0]


def fin_cand(group=HUNT, cls="role", src="hunt"):
    return {"uid": "A1.8", "dim": "job", "src": src, "cls": cls, "prio": 40, "level": "S", "kind": "final",
            "label": group.get("name"), "order": 0, "urgency": 0.0, "value": None, "t": 100, "effects": (),
            "group": copy.deepcopy(group), "why": ""}


def cau_cand(t, ratio, src="SP2", risk=None, kind="line", against="E1.7", group=HOLD, now=100):
    """The caution candidate as the resolver copies it (dict(rec, order=1)); needs CAU1_ON True."""
    rec = CAU.offer(t, st_at(now, U), "A1.8", src, group, against, ratio, risk, "test", kind, now)
    return dict(rec, order=1) if rec is not None else None


def weigh(ratio, goal="attack", risk=0.5, kind="line", now=100, t=None, against="E1.7"):
    """One rule call on [final attack, caution offer]; returns (cands after, tac)."""
    t = t or Tac(now, goal)
    with setting(ON):
        c = cau_cand(t, ratio, risk=risk, kind=kind, against=against, now=now)
        out = CAU.rule(t, "A1.8", "job", [fin_cand(), c], now)
    return out, t


def kinds(cs):
    return [(c or {}).get("kind") for c in (cs or [])]


def names(gs, uid):
    gs = gs or []
    g = next((x for x in gs if uid in (x.get("units") or ())), None)
    return g.get("name") if g else None


# ---------------------------------------------------------------- A. switch and tables
print("--- A. switch and tables")
sub("A1 CAU1_ON is False by default (owner: off until he has read the KU1 shadow table)", CAU.CAU1_ON is False)
sub("A2 the rule is registered in the resolver as CAU1", any(n == "CAU1" for n, _f in PRO._RULES))
sub("A3 risk values of plan section 8: SP2 0.8, SCV1 1.0, FX1 0.6, VIL5 0.3, village knot 0.4",
      CAU.RISK == {"SP2": 0.8, "SCV1": 1.0, "FX1": 0.6, "VIL5": 0.3, "VIL4d": 0.4}, CAU.RISK)
t0 = Tac()
c0 = [fin_cand()]
sub("A4 off: offer gives nothing, soft is False, the rule returns the very same list, no memory, no line",
      CAU.offer(t0, st_at(100, U), "A1.8", "SP2", HOLD, "E1.7", 0.1) is None and CAU.soft(t0, st_at(100, U)) is False
      and CAU.rule(t0, "A1.8", "job", c0, 100) is c0 and "_cau1" not in t0.__dict__ and not t0.lines,
      (t0.__dict__.keys(), t0.lines))
with setting([(PRO, "ARB5_MODE", "live")]):
    t1 = Tac()
    with setting(ON):
        rec = CAU.offer(t1, st_at(100, U), "A1.8", "SP2", HOLD, "E1.7", 0.5)
    sub("A5 on: the offer is a safety job proposal of src SP2 with the cau record and a CAU1 group name",
          rec is not None and rec["cls"] == "safety" and rec["level"] == "F" and rec["cau"]["ratio"] == 0.5
          and rec["cau"]["risk"] == 0.8 and rec["group"]["name"] == "CAU1 SP2 A1.8" and rec["group"]["units"] == ["A1.8"],
          rec)
    with setting(ON):
        bad = [CAU.offer(t1, st_at(100, U), "A1.8", "ZZ9", HOLD, "E1.7", 0.5),
               CAU.offer(t1, st_at(100, U), "A1.8", "SP2", None, "E1.7", 0.5),
               CAU.offer(t1, st_at(100, U), "A1.8", "SP2", HOLD, "E1.7", None)]
    sub("A6 an unknown source, no group or no ratio is no offer", bad == [None, None, None], bad)

# ---------------------------------------------------------------- B. the weighing
print("--- B. the weighing")
with setting([(PRO, "ARB5_MODE", "live")]):
    T_ATT = KU.threshold(Tac(), "line", 0.5, "attack")   # 1.2 + 0.25
    out, t = weigh(T_ATT)
    sub("B1 attack wins at ratio == T (the caution offer leaves, today's group stays)",
          kinds(out) == ["final"], (T_ATT, kinds(out)))
    out, t = weigh(T_ATT - 0.01)
    sub("B2 caution wins just below T (the attack leaves, the offer stays)",
          kinds(out) == ["native"] and out[0]["cau"] is not None, (T_ATT, out))
    # from caution: 1.0 first, then a ratio inside the band (T <= r < T + HYST) stays caution, T + HYST goes attack
    t = Tac()
    weigh(1.0, t=t, now=100)
    out, _ = weigh(T_ATT + 0.05, t=t, now=101)
    sub("B3 after caution a ratio just above T stays caution (hysteresis)", kinds(out) == ["native"], kinds(out))
    out, _ = weigh(T_ATT + KU.KU1_HYST, t=t, now=102)
    sub("B4 after caution T + KU1_HYST goes attack", kinds(out) == ["final"], kinds(out))
    # from attack: a ratio inside (T - HYST <= r < T) stays attack, below T - HYST falls to caution
    t = Tac()
    weigh(T_ATT + 0.5, t=t, now=100)
    out, _ = weigh(T_ATT - 0.05, t=t, now=101)
    sub("B5 after attack a ratio just below T stays attack (hysteresis)", kinds(out) == ["final"], kinds(out))
    out, _ = weigh(T_ATT - KU.KU1_HYST - 0.01, t=t, now=102)
    sub("B6 after attack a ratio below T - KU1_HYST falls to caution", kinds(out) == ["native"], kinds(out))
    out, _ = weigh(50.0, goal="save the army")
    sub("B7 goal save the army: caution always, whatever the ratio", kinds(out) == ["native"], kinds(out))
    t = Tac(goal="save the army")
    weigh(1.0, t=t, now=100)
    out, _ = weigh(50.0, t=t, now=101)
    sub("B8 save the army: also after an attack was running", kinds(out) == ["native"], kinds(out))
    out_p, _ = weigh(1.1, goal="pursue")
    out_h, _ = weigh(1.1, goal="hold")
    sub("B9 the goal shifts T: ratio 1.1 attacks under pursue (T 1.05) and keeps caution under hold (T 1.75)",
          kinds(out_p) == ["final"] and kinds(out_h) == ["native"], (kinds(out_p), kinds(out_h)))
    out0, _ = weigh(1.25, risk=0.0)
    out1, _ = weigh(1.25, risk=1.0)
    sub("B10 risk raises T: ratio 1.25 attacks at risk 0 (T 1.2) and cautions at risk 1.0 (T 1.7)",
          kinds(out0) == ["final"] and kinds(out1) == ["native"], (kinds(out0), kinds(out1)))
    outa, _ = weigh(1.0, kind="rider_foot_bound", risk=0.0)   # T 1.2 - 0.3 = 0.9
    outb, _ = weigh(1.0, kind="lone", risk=0.0)               # T 1.2 + 0.3 = 1.5
    sub("B11 the kind shifts T: ratio 1.0 attacks as rider_foot_bound and cautions as lone",
          kinds(outa) == ["final"] and kinds(outb) == ["native"], (kinds(outa), kinds(outb)))
    t = Tac()
    weigh(1.0, t=t, now=100)                       # caution
    out, _ = weigh(T_ATT + 0.05, t=t, now=100 + CAU.CAU1_MEM_S + 5)   # memory too old: plain T applies
    sub("B12 an old hysteresis memory is forgotten (plain T after CAU1_MEM_S)", kinds(out) == ["final"], kinds(out))

# ---------------------------------------------------------------- C. the candidate list
print("--- C. the candidate list")
with setting([(PRO, "ARB5_MODE", "live")]):
    t = Tac()
    with setting(ON):
        c = cau_cand(t, 5.0, against="E1.9")
        out = CAU.rule(t, "A1.8", "job", [fin_cand(), c], 100)
    sub("C1 an offer against another target than the group's drops out (the group stays)",
          kinds(out) == ["final"], kinds(out))
    t = Tac()
    with setting(ON):
        c = cau_cand(t, 0.1, against=(100.0, 100.0), group=HOLD)
        way = {"name": "Move A1.8", "units": ["A1.8"], "task": "move", "to": [103.0, 101.0]}
        far = dict(way, to=[300.0, 300.0])
        out_n = CAU.rule(t, "A1.8", "job", [fin_cand(way), c], 100)
        out_f = CAU.rule(t, "A1.8", "job", [fin_cand(far), c], 100)
    sub("C2 a way offer is weighed against the same way (within 12 m) and drops out for another way",
          kinds(out_n) == ["native"] and kinds(out_f) == ["final"], (kinds(out_n), kinds(out_f)))
    t = Tac()
    with setting(ON):
        c = cau_cand(t, 0.1)
        mel = dict(fin_cand(), src="ARB3", cls="melee", kind="claim3")
        em = dict(fin_cand(), src="GE1", cls="emergency", kind="claim")
        out = CAU.rule(t, "A1.8", "job", [mel, em, fin_cand(), c], 100)
    sub("C3 a melee or emergency candidate is never the loser, today's attack group is",
          kinds(out) == ["claim3", "claim", "native"], kinds(out))
    t = Tac()
    with setting(ON):
        c = cau_cand(t, 0.1, against="E1.9")
        out = CAU.rule(t, "A1.8", "job", [c], 100)
    sub("C4 the list never gets empty (a lone offer stays)", out and kinds(out) == ["native"], out)
    t = Tac()
    with setting(ON):
        out = CAU.rule(t, "A1.8", "job", [fin_cand()], 100)
        out2 = CAU.rule(t, "A1.8", "move", [fin_cand()], 100)
    sub("C5 no offer in the list (or another dimension): the list is untouched", len(out) == 1 and len(out2) == 1)
    out, t = weigh(1.0)
    out_b, _ = weigh(1.0, t=t, now=103)
    lines = [x for x in t.lines if x.startswith("CAU1:")]
    sub("C6 one log line per weighing in the form 'CAU1: <unit> <target> ratio r T t goal g -> caution (<rule>)', "
          "rate-limited per unit (second call 3 s later: no new line)",
          len(lines) == 1 and re.fullmatch(r"CAU1: A1\.8 E1\.7 ratio 1\.00 T 1\.45 goal attack -> caution \(SP2\)", lines[0]),
          t.lines)
    out_c, _ = weigh(1.0, t=t, now=100 + CAU.CAU1_SAY_S + 1)
    sub("C7 the line comes again after CAU1_SAY_S",
          len([x for x in t.lines if x.startswith("CAU1:")]) == 2, t.lines)
    sub("C8 the counters count attack, caution and dropped offers",
          CAU.summary(t) == {"attack": 0, "caution": 3, "drop": 0}, CAU.summary(t))

# ---------------------------------------------------------------- D. the real resolver slot, tables, owner, adapter
print("--- D. resolver slot, rank tables, owner row, adapter")


def slot(ratio, goal="attack", on=True, siege=False, now=100):
    """PRO.resolve on the stub: today's Hunt group for A1.8 and one SP2 caution offer."""
    t = Tac(now, goal, siege)
    g = [copy.deepcopy(HUNT)]
    with setting([(PRO, "ARB5_MODE", "live")] + (ON if on else [])):
        CAU.offer(t, st_at(now, U), "A1.8", "SP2", HOLD, "E1.7", ratio)
        rec = ((t.__dict__.get("_prop") or {}).get("A1.8") or {}).get("job")
        PRO.resolve(t, st_at(now, U), g, [u for u in U if u["side"] == "E"])
    return t, g, rec


t, g, rec = slot(0.5)
sub("D1 on, ratio 0.5: the resolver runs the caution group instead of the hunt (live family caution)",
      names(g, "A1.8") == "CAU1 SP2 A1.8", (g, t.lines))
t, g, rec = slot(5.0)
sub("D2 on, ratio 5.0: the hunt stays", names(g, "A1.8") == "Hunt A1.8", g)
t, g, rec = slot(5.0, goal="save the army")
sub("D3 on, save the army, ratio 5.0: the caution group runs", names(g, "A1.8") == "CAU1 SP2 A1.8", g)
t, g, rec = slot(0.5, on=False)
sub("D4 off: no offer is made, the hunt stays untouched and no CAU1 line or memory exists",
      names(g, "A1.8") == "Hunt A1.8" and rec is None and not any("CAU1" in x for x in t.lines)
      and "_cau1" not in t.__dict__, (g, t.lines))
c = fin_cand()
c2 = dict(c, src="SP2", cau={"against": "E1.7"}, kind="native")
sub("D5 tier caution (base 300) for an offer; the goal column only with CAU1_ON",
      B5.tier(c2) == "caution" and B5.TIER_BASE["caution"] == 300
      and B5.score(c2, 10, "hold") == 310
      and B5.score(c2, 10, "attack") == 310 and B5.score(dict(c2, cau=None), 10, "hold") == 10,
      (B5.tier(c2), B5.score(c2, 10, "hold")))
with setting(ON):
    sub("D6 with CAU1_ON the plan 5.1 columns apply: caution hold +100, win time +150, attack -150, stand-off -250, "
          "pursue -250, save the army +400; formation hold and win time +300",
          [B5.score(c2, 0, g) - 300 for g in ("hold", "win time", "attack", "break the stand-off", "pursue",
                                              "save the army")] == [100, 150, -150, -250, -250, 400]
          and B5.score(dict(c, src="line", label="Line 1 x"), 0, "hold") == 700, "")
    sub("D7 the family is caution and live only with CAU1_ON; the offer makes the goal rank active",
          PRO.fam(c2) == "caution" and "caution" in PRO._live_fam() and B5.active([c2]), PRO._live_fam())
sub("D8 off: caution is not a live family and no offer activates the goal rank",
      "caution" not in PRO._live_fam() and not B5.active([c2]), PRO._live_fam())
sub("D9 OWNERS row: a group CAU1 <src> <unit> is owner CAU1, class safety, level F",
      ARB.owner_of("CAU1 SP2 A1.8") == ("CAU1", "safety") and ARB.level_of("CAU1") == "F",
      (ARB.owner_of("CAU1 SP2 A1.8"), ARB.level_of("CAU1")))
t = Tac()
with setting([(PRO, "ARB5_MODE", "live")] + ON):
    CAU.offer(t, st_at(100, U), "A1.8", "SP2", HOLD, "E1.7", 0.5)
    ad = CM.ADAPTERS.get("CAU1")
sub("D10 ARB7b adapter CAU1: true while the unit is offered, false after the offer stopped (3 ticks)",
      ad is not None and ad(t, "A1.8", 100, {}) is True and ad(t, "A1.8", 101, {}) is True
      and ad(t, "A1.8", 103, {}) is False and ad(t, "A1.7", 100, {}) is False, "")

# ---------------------------------------------------------------- E. ratio from existing functions
print("--- E. ratio helpers")
import twai_elstrength as EL  # noqa: E402
import twai_gangpower as GP  # noqa: E402
import twai_grpcheck as GC  # noqa: E402

us = [unit("A1.8", 30, -20, kind="cav"), unit("A1.6", 20, -10), unit("E1.7", 0, 4), unit("E1.8", 30, 10),
      unit("E1.9", 400, 400)]
foes = [x for x in us if x["side"] == "E"]
seen = []


def fake_strength(tac, u, e, helpers=()):
    seen.append((u["id"], e["id"], sorted(h["id"] for h in helpers)))
    return 0.5


with setting([(GP, "strength", fake_strength), (GP, "flank_u", lambda tac, own, en: 1.5)]):
    r = CAU.ratio_of(Tac(), st_at(100, us), us[0], us[2], "rider_foot", foes, bound=[us[1]])
sub("E1 rider: twai_gangpower.strength summed over the unit and its bound units, helpers of the target within "
      "ALN1_R_M only, times the flank factor", r == 1.5 and seen == [("A1.8", "E1.7", ["E1.8"]), ("A1.6", "E1.7", ["E1.8"])],
      (r, seen))
with setting([(EL, "gang", lambda tac, u, e, bound, fs: 3.25)]):
    r = CAU.ratio_of(Tac(), st_at(100, us), us[0], us[2], "elephant", foes, bound=[us[1]])
sub("E2 elephant: twai_elstrength.gang", r == 3.25, r)
with setting([(GC, "mover", lambda tac, st, u, x, mates, min_r, extra_s, rider, out: out.update(r=0.7) or (False, "x"))]):
    r = CAU.ratio_way(Tac(), st_at(100, us), us[0], us[2])
sub("E3 way: out['r'] of twai_grpcheck.mover", r == 0.7, r)
with setting([(GP, "strength", lambda *a: 1 / 0)]):
    r = CAU.ratio_of(Tac(), st_at(100, us), us[0], us[2], "rider_foot", foes)
sub("E4 an error gives None and never raises", r is None, r)

# ---------------------------------------------------------------- F. siege and sea battles are never touched
print("--- F. siege, sea and landing battles")
t, g, rec = slot(0.1, siege=True)
sub("F1 siege or sea battle (twai_arbclaim.field False): no offer, the group stays, no CAU1 line, no memory",
      rec is None and names(g, "A1.8") == "Hunt A1.8" and not any("CAU1" in x for x in t.lines)
      and "_cau1" not in t.__dict__, (g, t.lines))
t = Tac()
with setting([(PRO, "ARB5_MODE", "live")] + ON):
    c = cau_cand(t, 0.1)
    t._siege = True
    out = CAU.rule(t, "A1.8", "job", [fin_cand(), c], 100)
sub("F2 a leftover offer in such a battle is removed, the other candidates are not weighed or touched",
      kinds(out) == ["final"] and not t.lines, (kinds(out), t.lines))
with setting(ON):
    sub("F3 soft() is False in such a battle and False without the resolver field mark",
          CAU.soft(Tac(siege=True), st_at(100, U)) is False and CAU.soft(Tac(), {"tick": 1}) is False)

print("%d checks, %d failed" % (N[0], len(fails)))
raise SystemExit(len(fails))
