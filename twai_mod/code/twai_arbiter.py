"""twai_arbiter.py - ARB0 (plan twai_dev/docs/Plan_ARB.md, owner 20.11.): order churn meter, measures only.

Why: game test 20261119_113034, A1.4 got orders from PK1, H2b, GE1 and H2b again within 4 s; nobody decides centrally
which module may give a unit its order. Before an arbiter decides anything (ARB1), ARB0 measures how often it happens.

Per tick (field step, after the last group writers CMD6b, VIS1e, VIS1c and PA2; FX3) every own unit gets an owner: the
module behind the final group that holds it. FX3: a group tagged with tag(g, pkg) ("by" key) counts as pkg while it
keeps its name; else the group name prefix decides (table OWNERS, longest prefix first; unknown names: their first
word). The class always comes from the name. Log lines:
  "ARB0: A1.4 3 owners in 10 s: PK1, H2b, GE1"            3 or more owners within ARB0_WINDOW_S (once per window)
  "ARB0: A1.4 ping-pong H2b <-> GE1, 4 switches in 20 s"   the same two owners switch ARB0_PING_N times in ARB0_PING_S
  "ARB0 summary t=120: 2 units with 3+ owners (A1.4 x2, A1.7 x1), 1 ping-pong"   every ARB0_SUMMARY_S
Owners of the class "exit" (withdraw, retreat, last stand, hopeless cavalry, general endgame) are not counted: a unit
that leaves the fight is done. tac.arb0.owner holds the owner of each unit for later modules and the invariant test.
No order is changed. Never raises. Switch ARB0_ON (owner 17.11.: new switches on).
ARB0b (sent-order churn) and ARB0c (step timer per stage and wire meter, "ARB0c:" lines) are described at their code.
ARB7b live (twai_commit): the meter's own Tactician.step call steps aside and twai_commit counts after the commitment.
ARB0 fix 15.12. (session 20261215_083702, ARB0_FLIP_ON): the owner count alone stayed blind while riders switched targets
and writers up to 25 times (stable committed owners, flipping targets). Two more counts per tick on the same final groups:
  target flips   an attack group on another target than the last attack group of the same unit (within ARB0_FLIP_GAP_S);
                 "ARB0: A2.1 4 target flips in 10 s: E1.32, E1.33, E1.1, E1.39" (ARB0_FLIP_N or more in ARB0_WINDOW_S)
  untagged       an owner change whose new group has no "by" tag (FX3): the owner then comes from the name prefix only;
                 counted per owner so the summary names the writers that still need ARB.tag
The summary appends "; N target flips on M units (A2.1 x25, ...); K owner changes by untagged groups (hammer x12, ...)"
only when there are any (the old text stays as it was).
ARB0 fix 15.12. b (ARB_VALUE_1512 step 1): the meter also runs in the two siege paths (ARB0_SIEGE_ON, hooks in
Tactician.siege_finish and siege_attack_finish), counts move-point flips (ARB0_MOVE_ON: a move or zone group whose point
jumps more than ARB0_MOVE_M within ARB0_FLIP_GAP_S, line "ARB0: U 3 move flips in 10 s") and splits flips, untagged
changes and the ARB0b summary into foot and riders. Log only.
"""
import sys
from twai_unitq import err_always as _err_always   # P2b B err

ARB0_ON = True
ARB0_WINDOW_S = 10       # owner limit window (Plan_IV.md I1, owner 20.11.: Claude's proposal)
ARB0_MAX_OWNERS = 3      # this many different owners in the window is churn
ARB0_PING_N = 4          # this many switches between the same two owners ...
ARB0_PING_S = 20         # ... within this many seconds is ping-pong
ARB0_SUMMARY_S = 60      # summary line every this many seconds (0 = never)
ARB0_FLIP_ON = True      # ARB0 fix 15.12.: count target flips and owner changes by untagged groups (log only)
ARB0_FLIP_N = 3          # this many target flips of one unit in ARB0_WINDOW_S is a flip line (as ARB0_MAX_OWNERS)
ARB0_FLIP_GAP_S = 5      # a unit's last attack target counts as the one it flips from for this many seconds
ARB0_SIEGE_ON = True     # ARB0 fix b: the meter runs in the siege attack and siege defence paths too
ARB0_MOVE_ON = True      # ARB0 fix b: move-point flips
ARB0_MOVE_M = 25.0       # twai_exec.RESEND_MOVE: the executor sends a new march order only beyond this shift

# (group name prefix, owner, class, level). Classes follow the priority list of Plan_ARB.md section 4. ARB5
# (ARCHITECTURE_TARGET 2.2, section 1): level S strategy (Claude, plan tasks, roles, battle-kind builders, enemy
# split), F formation (formation, cavalry and missile jobs, relief; CS1 and CMD4 by owner A1), U unit (no group
# writer here: the executor rows and in-place writers), R reflex (exit, emergency and the closed reflex list). The
# level is read by the ARB5 resolver only (level_of); owner_of and the class column are unchanged.
OWNERS = [
    ("Withdraw", "WF1", "exit", "R"), ("Retreat", "RW1", "exit", "R"), ("Last stand", "GU1", "exit", "R"),
    ("Hopeless cav", "R2", "exit", "R"), ("General endgame", "RW1", "exit", "R"),
    ("Claude:", "Claude", "directive", "S"), ("Plan:", "PT1", "task", "S"),
    ("General escapes GE1", "GE1", "emergency", "R"), ("Guard general GE1", "GE1", "emergency", "R"),
    ("General GE2", "GE2", "emergency", "R"), ("Guard general GE2", "GE2", "emergency", "R"),
    # GE3: sticky guard, keep-away
    ("Guard general GE3", "GE3", "emergency", "R"), ("General GE3", "GE3", "emergency", "R"),
    # GW2: the lone general rides to his rescue ("Guard general GW2": guard row)
    ("General GW2", "GW2", "emergency", "R"),
    ("Spear guard SP3", "SP3", "safety", "F"),   # SP3: plain spears at the line end against cavalry
    ("Spears on general SPG1", "SPG1", "task", "F"),
    ("Help riders CS1", "CS1sp", "task", "F"),   # CS1 fix k: free spears support the rider fight (twai_cavspears)   # SPG1: spears attack his mounted general near our foot
    ("Fall back SPG1", "SPG1f", "emergency", "R"),   # SPG1: a losing rider falls back behind our spears
    ("CX1 exit", "CX1", "emergency", "R"),   # CX1 (twai_cavexit): a losing rider's exit (F5 out group, claim src CX1)
    ("Guard general GE4", "GE4", "safety", "F"),   # GE4: the start plan escort bound to the general
    ("Guard general", "guard", "emergency", "R"), ("General SU1", "SU1", "emergency", "R"),
    ("Relief SU1", "SU1", "emergency", "R"),
    ("General escapes", "escape", "emergency", "R"), ("General evades", "escape", "emergency", "R"),
    ("Escape SV1", "SV1", "skirmish", "R"), ("Escape SV2", "SV2", "skirmish", "R"),
    ("Escape", "escape", "emergency", "R"),
    # JG1: javelin riders hunt the enemy general when reachable and safe (twai_javgeneral)
    ("JG1 ", "JG1", "skirmish", "F"),
    # GH2: all free riders mass on his far general (twai_genmass), over JG1, CMD4 and roles
    ("GH2 ", "GH2", "task", "F"),
    ("CAU1 ", "CAU1", "safety", "F"),   # CAU1 (twai_caution): the caution offers weighed against the attack
    ("UF3 ", "UF3", "safety", "R"),   # UF3 (twai_fireshelter): settlement defence under unanswered fire, shelter or sortie
    ("SG1 ", "SG1", "task", "S"),   # SG1: walled city defence, wall door blocks, wall fire, last stand (twai_citywall2)
    ("Relief MX1", "MX1", "shape", "F"),   # MX1: idle line 2 behind the hardest fighting line 1 unit (twai_line2help)
    ("Relief", "H4", "safety", "F"), ("Escort of", "MS1", "safety", "R"), ("Missiles covered", "MS1", "safety", "R"),
    # MC1: cover of forward missile cavalry
    ("Missiles wait", "MS1", "safety", "R"), ("Cover MC1", "MC1", "safety", "F"),
    # AM1: ambush strike, two lines, compact (twai_ambush2)
    ("AM1 scout", "AM1s", "calm", "S"), ("AM1 ", "AM1", "task", "S"),
    ("SEEK1 search", "SEEK1s", "calm", "F"), ("SEEK1 body", "SEEK1s", "calm", "F"),
    ("SEEK1 general", "SEEK1s", "calm", "F"),
    # SEEK1: attacker searches hidden enemies (calm), contact, gather, attack (twai_seek)
    ("SEEK1 ", "SEEK1", "task", "F"),
    # VIS1c: a unit walks on to the last seen spot of a hidden shooter (twai_shooterfoe)
    ("VIS1c ", "VIS1c", "task", "F"),
    # VIS1d: a walk on a hidden shooter breaks off, back walk (twai_shooterrisk)
    ("VIS1d back", "VIS1d", "safety", "R"),
    # VIS1d: a missile unit shoots the shown shooter from range (twai_shooterrisk)
    ("VIS1d shoot", "VIS1ds", "task", "F"),
    # SKB1: one unit binds a free skirmisher that alone keeps LH1 closed (twai_skirmbind)
    ("SKB1 ", "SKB1", "task", "F"),
    # SKV1: an SKB1 foot binder runs back before an enemy rider can catch it (twai_bindsafe)
    ("SKV1 back", "SKV1", "safety", "R"),
    # VIS1e: a defender goes for far archers, the general for a hidden shooter (twai_farshooter)
    ("VIS1e ", "VIS1e", "task", "F"),
    ("VIL1 ", "VIL1", "task", "S"),   # VIL1: village and fort gap holders, gap attack (twai_village)
    ("FORT1 ", "FORT1", "task", "S"),   # FORT1: fort battle gap holders, riders out, gap attack (twai_fort)
    ("RIV1 ", "RIV1", "task", "S"),   # RIV1: river battles, ford blocks, crossing, bridgehead (twai_river)
    # ARB2: FA1 faces flank threats in place (no group of its own); gives FA1 its class
    ("FA1 ", "FA1", "safety", "R"),
    ("FD1 ", "FD1", "task", "F"),   # FD1: hidden forest detachment walk, wait and strike (twai_forestdet)
    ("PK1", "PK1", "shape", "F"), ("H2b", "H2b", "shape", "F"), ("H2", "H2", "shape", "F"), ("F3", "F3", "shape", "F"),
    ("PR2 side", "PR2", "shape", "F"),   # PR2: free line units to the flanks and rear of fought enemies (twai_pairside)
    ("PIKE1 ", "PIKE1", "safety", "R"),   # PIKE1: a rider's out move off a pike front (twai_pikefront)
    ("BF1 ", "BF1", "shape", "F"),   # BF1: one binder per spear or pike front, the flanker walks round (twai_bindfirst)
    # GEN3: rear strike on bound foot (twai_genrear)
    ("General GEN3", "GEN3", "shape", "F"), ("GEN3 mate", "GEN3", "shape", "F"),
    ("FE1", "FE1", "shape", "F"), ("General GN1", "GN1", "shape", "F"), ("DD1", "DD1", "task", "S"),
    ("DW1", "DW1", "task", "F"),
    ("SW1 ", "SW1", "safety", "R"),   # SW1: plain spears take the charge standing and strike back (twai_spearwait)
    ("CH1 ", "CH1", "safety", "F"),   # CH1: riders wait behind own spears while outnumbered (twai_cavhold)
    ("ESC1 ", "ESC1", "safety", "R"),   # ESC1: no back turned: counter, face or run to own spears (twai_escape)
    ("FC2 ", "FC2", "emergency", "R"),   # FC2: an encircled remnant stands back to back (twai_backtoback)
    ("FC3 ", "FC3", "emergency", "R"),   # FC3: the army forms a ring when encirclement is coming (twai_convexline)
    # REAR1 (twai_reararrive, GT-ATT-1812 fix): rear arrivals, flank and angle strikes, the hold of a weak front group;
    # foot as the flank and rear jobs (shape), riders at the rank of the hammer riders' "Hammer" jobs (role)
    ("REAR1 ", "REAR1", "shape", "F"), ("REAR1 rider ", "REAR1", "role", "S"),
    ("FLD7 ", "FLD7", "shape", "F"),   # FLD7: more mass, overlap beyond his line ends and wrap a wing (twai_widenline)
    # LF2: line 2 / reserve take flank and rear threats, line 1 keeps one front (twai_onefront)
    ("LF2 ", "LF2", "safety", "F"),
    ("CS1 ", "CS1", "safety", "F"),   # CS1: riders sweep for enemy riders on clear superiority (twai_cavsweep)
    ("Cav group ", "CMD4", "safety", "F"),   # CMD4: cavalry group screens, charges, falls back (twai_cmdcav)
    ("EL3 backup", "EL3", "safety", "F"),   # EL3: the backup attacks with its elephant (twai_elescort)
    ("F5", "F5", "cycle", "F"), ("SP2", "SP2", "cycle", "F"), ("Elephant EL2", "EL2", "cycle", "F"),
    ("EL2", "EL2", "cycle", "F"),
    ("Elephant", "E1", "cycle", "F"), ("General strike", "H5", "cycle", "F"),
    ("Hammer", "hammer", "role", "S"), ("Line", "line", "role", "S"), ("Reserve", "reserve", "role", "S"),
    ("Missiles", "missiles", "role", "S"), ("Artillery", "artillery", "role", "S"), ("General", "general", "role", "S"),
    ("Flank", "flank", "role", "S"), ("Spear", "spears", "role", "S"), ("Pair", "pair", "role", "S"),
    ("Join", "join", "role", "S"),
    ("Hunt", "hunt", "role", "S"), ("Pursuit", "pursuit", "role", "S"), ("Ambush", "ambush", "role", "S"),
    ("Waits for the start plan", "startplan", "role", "S"), ("Rearguard", "rearguard", "role", "S"),
    ("Back in", "back", "role", "S"), ("Game AI", "game", "role", "S"), ("others", "others", "role", "S"),
]
_BY_LEN = sorted(OWNERS, key=lambda o: -len(o[0]))


def owner_of(name):
    """(owner, class) of a group name; unknown names: (first word, "other")."""
    name = name or ""
    for pre, own, cls, _lv in _BY_LEN:
        if name.startswith(pre):
            return own, cls
    word = name.split(" ", 1)[0] or "?"
    return word, "other"


_SRC_LEVEL = {}   # ARB5: owner -> level, first row of OWNERS wins
for _pre, _own, _cls, _lv in OWNERS:
    _SRC_LEVEL.setdefault(_own, _lv)


def level_of(name_or_src):
    """ARB5: level (S, F, U, R) of an owner (module) name or a group name; unknown: None."""
    s = name_or_src or ""
    if s in _SRC_LEVEL:
        return _SRC_LEVEL[s]
    for pre, own, _cls, lv in _BY_LEN:
        if s.startswith(pre):
            return lv
    return None


def tag(g, pkg):
    """FX3: mark group g as written by package pkg (key "by"); valid only while the group keeps this name, so a module
    that copies the group under a new name (dict(g, name=...)) is not counted as pkg. Returns g."""
    try:
        g["by"], g["by_name"] = pkg, g.get("name")
    except Exception:   # noqa: BLE001
        pass
    return g


def tag_same(g):
    """ARB0 fix b: mark g with the owner its name prefix already gives (group_owner stays the same, only the "by"
    tag is set, so the meter counts it as tagged). Returns g."""
    try:
        return tag(g, owner_of(g.get("name"))[0])
    except Exception:   # noqa: BLE001
        return g


def group_owner(g):
    """FX3: (owner, class) of a group for the meter: its "by" package when tagged and the name is unchanged, else
    owner_of(name). The class always comes from the name (exit stays exit)."""
    name = (g or {}).get("name")
    own, cls = owner_of(name)
    by = (g or {}).get("by")
    if by and (g.get("by_name") is None or g.get("by_name") == name):
        own = str(by)
    return own, cls


class Meter:
    def __init__(self):
        self.hist = {}       # uid -> [(tick, owner)] owner changes, oldest first
        self.owner = {}      # uid -> owner this tick
        self.said = {}       # (uid, kind) -> tick of the last line
        self.churn = {}      # uid -> number of 3+ owner lines
        self.pings = {}      # uid -> number of ping-pong lines
        self.last_sum = None
        self.tgt = {}        # ARB0 fix: uid -> (target, tick) of the unit's last attack group
        self.flipt = {}      # ARB0 fix: uid -> [(tick, target)] target flips inside the window
        self.flips = {}      # ARB0 fix: uid -> number of target flips
        self.untag = {}      # ARB0 fix: owner -> owner changes whose new group had no "by" tag
        self.untag_n = 0
        self.kind = {}       # ARB0 fix b: uid -> "foot" or "riders"
        self.mv = {}         # uid -> (point, tick) of the last move group
        self.mvt = {}        # uid -> [(tick, point)] move flips inside the window
        self.mflips = {}     # uid -> number of move-point flips
        self.untag_k = {"foot": 0, "riders": 0}

    def _window(self, h, now, span):
        """Owners active within (now - span, now]: the changes inside plus the owner at the window start."""
        start = now - span
        inside = [o for t, o in h if t > start]
        before = [o for t, o in h if t <= start]
        return ([before[-1]] if before else []) + inside

    def _say(self, tac, uid, kind, now, span, text):
        last = self.said.get((uid, kind))
        if last is not None and now - last < span:
            return False
        self.said[(uid, kind)] = now
        tac.log(text)
        return True

    def update(self, tac, st, groups, late=False):
        try:
            if not late and _commit_live(st):
                return   # ARB7b live: the meter counts the groups after the commitment (twai_commit calls late=True)
            self._update(tac, st, groups)
        except Exception as e:   # noqa: BLE001 (a meter must never stop the battle)
            try:
                tac.log("ARB0 error: %s" % e)
            except Exception:   # noqa: BLE001
                pass

    def _update(self, tac, st, groups):
        now = st["tick"]
        seen, gof = {}, {}
        for g in groups or []:
            for uid in g.get("units") or []:
                if uid not in seen:
                    gof[uid] = g
                seen.setdefault(uid, group_owner(g))   # FX3: "by" tag first
        self.owner = {u: o for u, (o, _c) in seen.items()}
        if ARB0_FLIP_ON or ARB0_MOVE_ON:   # ARB0 fix b: foot or riders per unit
            for u in st.get("units") or []:
                if u.get("id") in seen and u["id"] not in self.kind:
                    self.kind[u["id"]] = "riders" if _is_rider(tac, u) else "foot"
        for uid, (own, cls) in seen.items():
            if cls == "exit":
                self.hist.pop(uid, None)
                continue
            h = self.hist.setdefault(uid, [])
            if not h or h[-1][1] != own:
                h.append((now, own))
                self._untagged(gof.get(uid), own, uid)
            self._flip(tac, uid, gof.get(uid), now)
            self._mflip(tac, uid, gof.get(uid), now)
            keep = max(ARB0_WINDOW_S, ARB0_PING_S)
            older = [x for x in h if x[0] <= now - keep]
            h[:] = older[-1:] + [x for x in h if x[0] > now - keep]
            owners = self._window(h, now, ARB0_WINDOW_S)
            uniq = list(dict.fromkeys(owners))
            if len(uniq) >= ARB0_MAX_OWNERS and len(h) >= 2 and h[-1][0] == now:
                if self._say(tac, uid, "churn", now, ARB0_WINDOW_S, "ARB0: %s %d owners in %d s: %s" % (
                        uid, len(uniq), ARB0_WINDOW_S, ", ".join(uniq))):
                    self.churn[uid] = self.churn.get(uid, 0) + 1
            seq = self._window(h, now, ARB0_PING_S)
            pair = set(seq[-(ARB0_PING_N + 1):])
            if len(seq) >= ARB0_PING_N + 1 and len(pair) == 2 and h[-1][0] == now:
                a, b = seq[-2], seq[-1]
                if self._say(tac, uid, "ping", now, ARB0_PING_S, "ARB0: %s ping-pong %s <-> %s, %d switches in %d s" % (
                        uid, a, b, ARB0_PING_N, ARB0_PING_S)):
                    self.pings[uid] = self.pings.get(uid, 0) + 1
        if ARB0_SUMMARY_S and (self.last_sum is None or now - self.last_sum >= ARB0_SUMMARY_S):
            if self.last_sum is not None:
                top = sorted(self.churn.items(), key=lambda x: (-x[1], x[0]))[:5]
                tac.log("ARB0 summary t=%d: %d units with %d+ owners%s, %d ping-pong%s" % (
                    now, len(self.churn), ARB0_MAX_OWNERS,
                    (" (%s)" % ", ".join("%s x%d" % kv for kv in top)) if top else "", sum(self.pings.values()),
                    self._extra()))
            self.last_sum = now

    def _untagged(self, g, own, uid=None):
        """ARB0 fix: the owner changed to a group without a valid "by" tag (FX3): the name prefix alone named it."""
        if not ARB0_FLIP_ON or g is None:
            return
        by = g.get("by")
        if by and (g.get("by_name") is None or g.get("by_name") == g.get("name")):
            return
        self.untag[own] = self.untag.get(own, 0) + 1
        self.untag_n += 1
        self.untag_k[self.kind.get(uid, "foot")] += 1

    def _flip(self, tac, uid, g, now):
        """ARB0 fix: an attack group on another target than the unit's last one (within ARB0_FLIP_GAP_S) is a flip."""
        if not ARB0_FLIP_ON or g is None or g.get("task") != "attack" or not g.get("target"):
            return
        tid = g["target"]
        last = self.tgt.get(uid)
        self.tgt[uid] = (tid, now)
        if last is None or last[0] == tid or now - last[1] > ARB0_FLIP_GAP_S:
            return
        fl = self.flipt.setdefault(uid, [])
        fl.append((now, last[0], tid))   # (tick, from, to)
        fl[:] = [x for x in fl if x[0] > now - ARB0_WINDOW_S]
        self.flips[uid] = self.flips.get(uid, 0) + 1
        if len(fl) >= ARB0_FLIP_N:
            self._say(tac, uid, "flip", now, ARB0_WINDOW_S, "ARB0: %s %d target flips in %d s: %s" % (
                uid, len(fl), ARB0_WINDOW_S, ", ".join([fl[0][1]] + [x[2] for x in fl])))

    def _mflip(self, tac, uid, g, now):
        """ARB0 fix b: a move or zone group whose point jumps more than ARB0_MOVE_M within ARB0_FLIP_GAP_S is a flip."""
        if not ARB0_MOVE_ON or g is None or g.get("task") not in ("move", "zone") or not g.get("to"):
            return
        pt = (float(g["to"][0]), float(g["to"][1]))
        last = self.mv.get(uid)
        self.mv[uid] = (pt, now)
        if last is None or now - last[1] > ARB0_FLIP_GAP_S:
            return
        if (pt[0] - last[0][0]) ** 2 + (pt[1] - last[0][1]) ** 2 <= ARB0_MOVE_M ** 2:
            return
        fl = self.mvt.setdefault(uid, [])
        fl.append((now, last[0], pt))
        fl[:] = [x for x in fl if x[0] > now - ARB0_WINDOW_S]
        self.mflips[uid] = self.mflips.get(uid, 0) + 1
        if len(fl) >= ARB0_FLIP_N:
            self._say(tac, uid, "mflip", now, ARB0_WINDOW_S, "ARB0: %s %d move flips in %d s: %s" % (
                uid, len(fl), ARB0_WINDOW_S, ", ".join("(%.0f, %.0f)" % p for p in [fl[0][1]] + [x[2] for x in fl])))

    def _split(self, d):
        a = sum(n for u, n in d.items() if self.kind.get(u, "foot") == "foot")
        return "foot %d, riders %d" % (a, sum(d.values()) - a)

    def _extra(self):
        """ARB0 fix: the summary tail (empty when nothing was counted)."""
        out = ""
        if self.flips:
            top = sorted(self.flips.items(), key=lambda x: (-x[1], x[0]))[:5]
            out += "; %d target flips on %d units (%s)" % (sum(self.flips.values()), len(self.flips),
                                                           ", ".join("%s x%d" % kv for kv in top))
            out += " [%s]" % self._split(self.flips)
        if self.mflips:
            top = sorted(self.mflips.items(), key=lambda x: (-x[1], x[0]))[:5]
            out += "; %d move flips on %d units (%s) [%s]" % (sum(self.mflips.values()), len(self.mflips),
                                                             ", ".join("%s x%d" % kv for kv in top), self._split(self.mflips))
        if self.untag_n:
            top = sorted(self.untag.items(), key=lambda x: (-x[1], x[0]))[:5]
            out += "; %d owner changes by untagged groups (%s) [foot %d, riders %d]" % (
                self.untag_n, ", ".join("%s x%d" % kv for kv in top), self.untag_k["foot"], self.untag_k["riders"])
        return out


def _commit_live(st):
    """ARB7b: True when the live commitment runs this tick (twai_commit.replaces). Never raises."""
    try:
        CM = sys.modules.get("twai_commit") or __import__("twai_commit")
        return CM.replaces(st)
    except Exception:   # noqa: BLE001
        return False


def meter(tac):
    """The meter of this tactician (created on first use)."""
    m = tac.__dict__.get("arb0")
    if m is None:
        m = tac.__dict__["arb0"] = Meter()
    return m


# ---------------------------------------------------------------- ARB0b: sent-order churn meter (02.12.2026)
# ARB0 sees the planned groups. ARB0b (architecture review 02.12., step 2) measures the orders the Commander really
# sends: after the executor (Commander.tick) mark(tac, "exec", orders) takes a snapshot, after each order gate (ALN1,
# WS1b, NR1, MK1, TP1, RP1) mark(tac, gate, orders) notes which units that gate changed, and sent(tac, st, orders)
# records the final order per unit. An order counts as new when its kind, its target or its point (more than
# ARB0B_MOVE_M away) changes; "keep" is no new order. Log lines:
#   "ARB0b: A1.4 sent 4 different orders in 10 s: attack E1.2, move (190, -53), halt, attack E1.16 (gates: NR1, WS1b)"
#       ARB0B_MAX_CHANGES or more changes within ARB0B_WINDOW_S, at most once per window and unit
#   "ARB0b summary t=420: most sent-order changes A1.4 x23, A1.7 x12, ...; 5 churn lines on 3 units"  (Commander.close)
# Reads the orders only, never changes or replaces them. Never raises. State tac._arb0b. Switch ARB0B_ON.
ARB0B_ON = True            # owner 17.11.: new switches on
ARB0B_WINDOW_S = 10        # owner brief 02.12.: 3+ changes of the sent order in 10 s
ARB0B_MAX_CHANGES = 3
ARB0B_MOVE_M = 15.0        # chosen: a move point that shifts less than this is the same order (slot jitter)
ARB0B_TOP = 5              # units named in the summary


def _sent_state(tac):
    s = tac.__dict__.get("_arb0b")
    if s is None:
        s = tac.__dict__["_arb0b"] = {"snap": None, "gates": {}, "last": {}, "hist": {}, "said": {}, "n": {},
                                      "lines": {}, "tick": None}
    return s


def _point(o):
    """The target point of a point order, else None."""
    k = o[0]
    try:
        if k in ("move", "zone", "defend") or (k == "halt" and len(o) > 2):
            return float(o[1]), float(o[2])
    except (TypeError, ValueError):
        return None
    return None


def _same(a, b):
    """True when two sent orders are the same order (kind, target, point within ARB0B_MOVE_M)."""
    if a is None or b is None or a[0] != b[0]:
        return False
    pa, pb = _point(a), _point(b)
    if pa is not None or pb is not None:
        if pa is None or pb is None:
            return False
        return (pa[0] - pb[0]) ** 2 + (pa[1] - pb[1]) ** 2 <= ARB0B_MOVE_M ** 2
    if a[0] in ("attack", "attack_building"):
        return a[1] == b[1]
    if a[0] == "occupy":
        return tuple(a[1:3]) == tuple(b[1:3])
    return True


def label(o):
    """Short text of a sent order: "attack E1.2", "move (190, -53)", "halt"."""
    p = _point(o)
    if p is not None:
        return "%s (%.0f, %.0f)" % (o[0], p[0], p[1])
    if o[0] in ("attack", "attack_building", "occupy") and len(o) > 1:
        return "%s %s" % (o[0], o[1])
    return str(o[0])


def mark(tac, gate, orders):
    """Commander.tick: "exec" right after the executor (snapshot), then after each order gate (which units it changed)."""
    if not ARB0B_ON:
        return
    try:
        s = _sent_state(tac)
        if gate == "exec" or s["snap"] is None:
            s["gates"] = {}
        else:
            snap = s["snap"]
            for uid in set(snap) | set(orders or {}):
                if snap.get(uid) != (orders or {}).get(uid):
                    s["gates"].setdefault(uid, []).append(gate)
        s["snap"] = dict(orders or {})
    except Exception as e:  # noqa: BLE001 (a meter must never stop the battle)
        _err(tac, e)


def sent(tac, st, orders):
    """Commander.tick after the last order gate: record the final order per unit, log churn (measure only)."""
    if not ARB0B_ON:
        return
    try:
        _rider(tac, st, orders)   # ARB0b rider: before _sent clears the gate marks (log only)
    except Exception as e:  # noqa: BLE001
        _err(tac, e)
    try:
        _sent(tac, st, orders)
    except Exception as e:  # noqa: BLE001
        _err(tac, e)


# ARB0b fix 11.12.: rider charge meter. Cavalry often breaks a charge off a few metres before contact and the 5-tick trace
# shows no enemy, order or distance. Every tick, for each own rider (cavalry, the general on a horse) whose standing or
# new sent order is an attack on a live enemy T within ARB0B_RIDER_M (centre distance), one line:
#   "ARB0b rider: A1.3 -> E1.4 d=42.3 m v=9.1 m/s order=move (190, -53) writer=CS1"
# order = what was sent this tick (label(): attack T, move, halt, ..., "none" = unchanged), writer = the gate that changed
# the order after the executor (mark()), else the package that owns the unit's group this tick. v comes from the position
# change since the last tick (the state has no speed field). One more line when the attack on T ends while d is still
# under ARB0B_RIDER_M and above ARB0B_RIDER_CONTACT_M (closer counts as contact):
#   "ARB0b rider: A1.3 charge on E1.4 ended at 18.2 m by NR1 (halt)"
# Reads only, changes no order, never raises. State tac._arb0b_rider. Switch ARB0B_RIDER_ON.
ARB0B_RIDER_ON = True      # owner rule: new switches default ON
ARB0B_RIDER_M = 60.0       # owner brief 11.12.: log riders this close to the target of their attack
ARB0B_RIDER_CONTACT_M = 8.0   # chosen: centre distance under this is contact (no "ended" line), cavalry bodies touch


def _is_rider(tac, u):
    if u.get("kind") == "cav":
        return True
    try:
        import twai_unitq as UQ
        return bool(UQ.is_cav(tac, u))
    except Exception:  # noqa: BLE001
        return False


def _rider_writer(tac, uid, gates):
    own = "?"
    for g in getattr(tac, "last_groups", None) or []:
        if uid in (g.get("units") or []):
            own = group_owner(g)[0]
            break
    gs = gates.get(uid)
    if gs:
        return "%s (gate, group %s)" % (gs[-1], own)
    return own


def _rider(tac, st, orders):
    if not ARB0B_RIDER_ON or not ARB0B_ON:
        return
    rs = tac.__dict__.get("_arb0b_rider")
    if rs is None:
        rs = tac.__dict__["_arb0b_rider"] = {"cur": {}, "pos": {}, "near": {}, "tick": None}
    now = st.get("tick") or 0
    by_id = st.get("by_id") or {u.get("id"): u for u in st.get("units") or []}
    gates = _sent_state(tac)["gates"]
    dt = (now - rs["tick"]) if rs["tick"] is not None and now > rs["tick"] else None
    rs["tick"] = now
    for u in st.get("units") or []:
        uid = u.get("id")
        if not uid or uid[:1] != "A" or not _is_rider(tac, u):
            continue
        x, z = u.get("x"), u.get("z")
        if x is None or z is None:
            continue
        old = rs["pos"].get(uid)
        rs["pos"][uid] = (x, z)
        o = (orders or {}).get(uid)
        new = o if o and o[0] != "keep" else None
        prev = rs["cur"].get(uid)
        if new is not None:
            rs["cur"][uid] = new
        t_new = new[1] if new and new[0] == "attack" and len(new) > 1 else None
        t_prev = prev[1] if prev and prev[0] == "attack" and len(prev) > 1 else None
        tid = t_new or t_prev
        if (t_prev is not None and new is not None and t_new != t_prev and rs["near"].get(uid) == t_prev):
            p_e = by_id.get(t_prev)   # the charge on t_prev ended: distance to the OLD target, also on a retarget
            if p_e and (p_e.get("men") or 0) > 0 and p_e.get("x") is not None and p_e.get("z") is not None:
                d_prev = ((p_e["x"] - x) ** 2 + (p_e["z"] - z) ** 2) ** 0.5
                if ARB0B_RIDER_CONTACT_M < d_prev < ARB0B_RIDER_M:
                    tac.log("ARB0b rider: %s charge on %s ended at %.1f m by %s (%s)" % (
                        uid, t_prev, d_prev, _rider_writer(tac, uid, gates), label(new)))
            rs["near"].pop(uid, None)
        if tid is None:
            rs["near"].pop(uid, None)
            continue
        e = by_id.get(tid)
        if not e or (e.get("men") or 0) <= 0 or e.get("x") is None or e.get("z") is None:
            rs["near"].pop(uid, None)
            continue
        d = ((e["x"] - x) ** 2 + (e["z"] - z) ** 2) ** 0.5
        if d >= ARB0B_RIDER_M:
            rs["near"].pop(uid, None)
            continue
        v = ""
        if old is not None and dt:
            v = " v=%.1f m/s" % ((((x - old[0]) ** 2 + (z - old[1]) ** 2) ** 0.5) / dt)
        writer = _rider_writer(tac, uid, gates)
        tac.log("ARB0b rider: %s -> %s d=%.1f m%s order=%s writer=%s" % (
            uid, tid, d, v, label(new) if new else "none", writer))
        rs["near"][uid] = tid if t_new == tid or (new is None and t_prev == tid) else None


def _err(tac, e):
    _err_always(tac, "ARB0b error: %s: %s", e)


def _sent(tac, st, orders):
    s = _sent_state(tac)
    now = st.get("tick") or 0
    s["tick"] = now
    gates = s["gates"]
    for uid, o in (orders or {}).items():
        if not o or o[0] == "keep" or uid[:1] != "A":
            continue
        last = s["last"].get(uid)
        s["last"][uid] = o
        if last is None or _same(last, o):
            continue
        h = s["hist"].setdefault(uid, [])
        if not h:
            h.append((None, label(last), ()))
        h.append((now, label(o), tuple(gates.get(uid) or ())))
        s["n"][uid] = s["n"].get(uid, 0) + 1
        inside = [x for x in h if x[0] is not None and x[0] > now - ARB0B_WINDOW_S]
        before = [x for x in h if x[0] is None or x[0] <= now - ARB0B_WINDOW_S]
        h[:] = before[-1:] + inside
        if len(inside) < ARB0B_MAX_CHANGES:
            continue
        said = s["said"].get(uid)
        if said is not None and now - said < ARB0B_WINDOW_S:
            continue
        s["said"][uid] = now
        s["lines"][uid] = s["lines"].get(uid, 0) + 1
        seq = [x[1] for x in h]
        gs = list(dict.fromkeys(g for x in inside for g in x[2]))
        tac.log("ARB0b: %s sent %d different orders in %d s: %s%s" % (
            uid, len(seq), ARB0B_WINDOW_S, ", ".join(seq), (" (gates: %s)" % ", ".join(gs)) if gs else ""))
    s["gates"] = {}
    s["snap"] = None


def sent_summary(tac):
    """Commander.close (end of the battle): one line, the units with the most sent-order changes."""
    if not ARB0B_ON:
        return
    try:
        s = tac.__dict__.get("_arb0b")
        if not s or not s["n"]:
            return
        top = sorted(s["n"].items(), key=lambda x: (-x[1], x[0]))[:ARB0B_TOP]
        kd = (tac.__dict__.get("arb0") or Meter()).kind if ARB0_FLIP_ON or ARB0_MOVE_ON else {}
        sp = ""
        if kd:   # ARB0 fix b: foot and rider split of the sent-order changes
            ft = sum(n for u, n in s["n"].items() if kd.get(u, "foot") == "foot")
            sp = " [foot %d, riders %d]" % (ft, sum(s["n"].values()) - ft)
        tac.log("ARB0b summary t=%s: most sent-order changes %s%s; %d churn lines on %d units" % (
            s.get("tick"), ", ".join("%s x%d" % kv for kv in top), sp, sum(s["lines"].values()), len(s["lines"])))
    except Exception as e:  # noqa: BLE001
        _err(tac, e)


# ---------------------------------------------------------------- ARB0c: step timer and wire meter (04.12.2026)
# REBUILD_PLAN row 2, CRITIC_2 N6. Commander.tick takes perf_counter stamps as locals: before tac.step, after it,
# before ex.step (set_plan, hold, PJ2 lie between), after ex.step, after the gate chain (ARB.sent), and at the end
# (order lines, disengage, hands_off filter, trace). clock(tac, st, stamps, wire, out) stores the stage times and the
# wire counts (L2 to L4: order lines, DG1 disengage lines, ability lines, lines the hands_off filter dropped). Log lines:
#   "ARB0c: slow tick t=212 1240 ms (tac 1100, plan 2, ex 120, gates 10, lines 8)"   a tick over ARB0C_SLOW_MS
#   "ARB0c summary t=420: 400 field ticks, ms p95/max total 62/80, tac 50/70, ...; wire per tick ..."  (Commander.close)
# Field ticks only (st["pa1_field"], set by the tactician's field branch): sieges and street fights store nothing,
# naval returns before the stamps. Measures only, never changes an order. Never raises. State tac._arb0c.
# Switch ARB0B_ON (reused, owner plan: measure only). Budget (CRITIC_2 N6): p95 at most ARB0C_BUDGET_MS at 40 v 40.
ARB0C_STAGES = ("tac", "plan", "ex", "gates", "lines")
ARB0C_SLOW_MS = 1000.0     # plan: a tick over 1 s gets a warning line
ARB0C_BUDGET_MS = 150.0    # CRITIC_2 N6: p95 at most 150 ms at 40 v 40
ARB0C_KEEP = 20000         # samples kept per stage (about 5.5 h of ticks)


def _clock_state(tac):
    s = tac.__dict__.get("_arb0c")
    if s is None:
        s = tac.__dict__["_arb0c"] = {"n": 0, "ms": {k: [] for k in ARB0C_STAGES + ("total",)}, "slow": 0,
                                      "wire": {"orders": 0, "dg1": 0, "abil": 0, "dropped": 0, "out": 0},
                                      "out_max": 0, "ho_max": 0, "tick": None}
    return s


def clock(tac, st, stamps, wire, out):
    """Commander.tick end: stamps = 6 perf_counter values (s), wire = (order lines, DG1 lines, ability lines) before
    the hands_off filter, out = the final lines. Field ticks only. Measure only, never raises."""
    if not ARB0B_ON or not (st or {}).get("pa1_field"):
        return
    try:
        _clock(tac, st, stamps, wire, out)
    except Exception as e:  # noqa: BLE001 (a meter must never stop the battle)
        try:
            tac.log("ARB0c error: %s: %s" % (type(e).__name__, e))
        except Exception:  # noqa: BLE001
            pass


def _clock(tac, st, stamps, wire, out):
    s = _clock_state(tac)
    s["n"] += 1
    s["tick"] = st.get("tick")
    ms = [max(0.0, (b - a) * 1000.0) for a, b in zip(stamps, stamps[1:])]
    total = max(0.0, (stamps[-1] - stamps[0]) * 1000.0)
    for k, v in zip(ARB0C_STAGES + ("total",), ms + [total]):
        lst = s["ms"][k]
        lst.append(v)
        if len(lst) > ARB0C_KEEP:
            del lst[0]
    n_ord, n_dg, n_ab = wire
    n_out = len(out or ())
    w = s["wire"]
    w["orders"] += n_ord
    w["dg1"] += n_dg
    w["abil"] += n_ab
    w["out"] += n_out
    w["dropped"] += max(0, n_ord + n_dg + n_ab - n_out)
    s["out_max"] = max(s["out_max"], n_out)
    s["ho_max"] = max(s["ho_max"], len(getattr(tac, "hands_off", None) or ()))
    if total > ARB0C_SLOW_MS:
        s["slow"] += 1
        tac.log("ARB0c: slow tick t=%s %d ms (%s)" % (
            st.get("tick"), round(total), ", ".join("%s %d" % (k, round(v)) for k, v in zip(ARB0C_STAGES, ms))))


def p95(values):
    """Nearest rank 95th percentile (0.0 for no values)."""
    v = sorted(values or ())
    if not v:
        return 0.0
    return v[max(0, -(-95 * len(v) // 100) - 1)]


def clock_summary(tac):
    """Commander.close: one line, p95 and max per stage, wire counts, slow ticks, budget note. Never raises."""
    if not ARB0B_ON:
        return
    try:
        s = tac.__dict__.get("_arb0c")
        if not s or not s["n"]:
            return
        m = s["ms"]
        part = ", ".join("%s %d/%d" % (k, round(p95(m[k])), round(max(m[k] or [0])))
                         for k in ("total",) + ARB0C_STAGES)
        w, n = s["wire"], s["n"]
        over = p95(m["total"]) > ARB0C_BUDGET_MS
        tac.log("ARB0c summary t=%s: %d field ticks, ms p95/max %s; wire per tick avg %.1f max %d lines (orders %d, DG1 %d, "
                "abilities %d, hands_off dropped %d, hands_off max %d units); %d ticks over %d ms%s" % (
                    s["tick"], n, part, w["out"] / float(n), s["out_max"], w["orders"], w["dg1"], w["abil"],
                    w["dropped"], s["ho_max"], s["slow"], ARB0C_SLOW_MS,
                    ("; p95 over the %d ms budget" % ARB0C_BUDGET_MS) if over else ""))
    except Exception as e:  # noqa: BLE001
        try:
            tac.log("ARB0c error: %s: %s" % (type(e).__name__, e))
        except Exception:  # noqa: BLE001
            pass
