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
"""

ARB0_ON = True
ARB0_WINDOW_S = 10       # owner limit window (Plan_IV.md I1, owner 20.11.: Claude's proposal)
ARB0_MAX_OWNERS = 3      # this many different owners in the window is churn
ARB0_PING_N = 4          # this many switches between the same two owners ...
ARB0_PING_S = 20         # ... within this many seconds is ping-pong
ARB0_SUMMARY_S = 60      # summary line every this many seconds (0 = never)

# (group name prefix, owner, class). Classes follow the priority list of Plan_ARB.md section 4.
OWNERS = [
    ("Withdraw", "WF1", "exit"), ("Retreat", "RW1", "exit"), ("Last stand", "GU1", "exit"),
    ("Hopeless cav", "R2", "exit"), ("General endgame", "RW1", "exit"),
    ("Claude:", "Claude", "directive"), ("Plan:", "PT1", "task"),
    ("General escapes GE1", "GE1", "emergency"), ("Guard general GE1", "GE1", "emergency"),
    ("General GE2", "GE2", "emergency"), ("Guard general GE2", "GE2", "emergency"),
    ("Guard general GE3", "GE3", "emergency"), ("General GE3", "GE3", "emergency"),   # GE3: sticky guard, keep-away
    ("General GW2", "GW2", "emergency"),   # GW2: the lone general rides to his rescue ("Guard general GW2": guard row)
    ("Spear guard SP3", "SP3", "safety"),   # SP3: plain spears at the line end against cavalry
    ("Spears on general SPG1", "SPG1", "task"),   # SPG1: spears attack his mounted general near our foot
    ("Fall back SPG1", "SPG1f", "emergency"),   # SPG1: a losing rider falls back behind our spears
    ("CX1 exit", "CX1", "emergency"),   # CX1 (twai_cavexit): a losing rider's exit (F5 out group, claim src CX1)
    ("Guard general GE4", "GE4", "safety"),   # GE4: the start plan escort bound to the general
    ("Guard general", "guard", "emergency"), ("General SU1", "SU1", "emergency"), ("Relief SU1", "SU1", "emergency"),
    ("General escapes", "escape", "emergency"), ("General evades", "escape", "emergency"),
    ("Escape SV1", "SV1", "skirmish"), ("Escape SV2", "SV2", "skirmish"), ("Escape", "escape", "emergency"),
    ("JG1 ", "JG1", "skirmish"),   # JG1: javelin riders hunt the enemy general when reachable and safe (twai_javgeneral)
    ("GH2 ", "GH2", "task"),   # GH2: all free riders mass on his far general (twai_genmass), over JG1, CMD4 and roles
    ("SG1 ", "SG1", "task"),   # SG1: walled city defence, wall door blocks, wall fire, last stand (twai_citywall2)
    ("Relief MX1", "MX1", "shape"),   # MX1: idle line 2 behind the hardest fighting line 1 unit (twai_line2help)
    ("Relief", "H4", "safety"), ("Escort of", "MS1", "safety"), ("Missiles covered", "MS1", "safety"),
    ("Missiles wait", "MS1", "safety"), ("Cover MC1", "MC1", "safety"),   # MC1: cover of forward missile cavalry
    ("AM1 scout", "AM1s", "calm"), ("AM1 ", "AM1", "task"),   # AM1: ambush strike, two lines, compact (twai_ambush2)
    ("SEEK1 search", "SEEK1s", "calm"), ("SEEK1 body", "SEEK1s", "calm"), ("SEEK1 general", "SEEK1s", "calm"),
    ("SEEK1 ", "SEEK1", "task"),   # SEEK1: attacker searches hidden enemies (calm), contact, gather, attack (twai_seek)
    ("VIS1c ", "VIS1c", "task"),   # VIS1c: a unit walks on to the last seen spot of a hidden shooter (twai_shooterfoe)
    ("VIS1d back", "VIS1d", "safety"),   # VIS1d: a walk on a hidden shooter breaks off, back walk (twai_shooterrisk)
    ("VIS1d shoot", "VIS1ds", "task"),   # VIS1d: a missile unit shoots the shown shooter from range (twai_shooterrisk)
    ("SKB1 ", "SKB1", "task"),   # SKB1: one unit binds a free skirmisher that alone keeps LH1 closed (twai_skirmbind)
    ("SKV1 back", "SKV1", "safety"),   # SKV1: an SKB1 foot binder runs back before an enemy rider can catch it (twai_bindsafe)
    ("VIS1e ", "VIS1e", "task"),   # VIS1e: a defender goes for far archers, the general for a hidden shooter (twai_farshooter)
    ("VIL1 ", "VIL1", "task"),   # VIL1: village and fort gap holders, gap attack (twai_village)
    ("FORT1 ", "FORT1", "task"),   # FORT1: fort battle gap holders, riders out, gap attack (twai_fort)
    ("RIV1 ", "RIV1", "task"),   # RIV1: river battles, ford blocks, crossing, bridgehead (twai_river)
    ("FA1 ", "FA1", "safety"),   # ARB2: FA1 faces flank threats in place (no group of its own); gives FA1 its class
    ("FD1 ", "FD1", "task"),   # FD1: hidden forest detachment walk, wait and strike (twai_forestdet)
    ("PK1", "PK1", "shape"), ("H2b", "H2b", "shape"), ("H2", "H2", "shape"), ("F3", "F3", "shape"),
    ("PR2 side", "PR2", "shape"),   # PR2: free line units to the flanks and rear of fought enemies (twai_pairside)
    ("PIKE1 ", "PIKE1", "safety"),   # PIKE1: a rider's out move off a pike front (twai_pikefront)
    ("BF1 ", "BF1", "shape"),   # BF1: one binder per spear or pike front, the flanker walks round (twai_bindfirst)
    ("General GEN3", "GEN3", "shape"), ("GEN3 mate", "GEN3", "shape"),   # GEN3: rear strike on bound foot (twai_genrear)
    ("FE1", "FE1", "shape"), ("General GN1", "GN1", "shape"), ("DD1", "DD1", "task"), ("DW1", "DW1", "task"),
    ("SW1 ", "SW1", "safety"),   # SW1: plain spears take the charge standing and strike back (twai_spearwait)
    ("CH1 ", "CH1", "safety"),   # CH1: riders wait behind own spears while outnumbered (twai_cavhold)
    ("ESC1 ", "ESC1", "safety"),   # ESC1: no back turned: counter, face or run to own spears (twai_escape)
    ("FC2 ", "FC2", "emergency"),   # FC2: an encircled remnant stands back to back (twai_backtoback)
    ("FC3 ", "FC3", "emergency"),   # FC3: the army forms a ring when encirclement is coming (twai_convexline)
    ("FLD7 ", "FLD7", "shape"),   # FLD7: more mass, overlap beyond his line ends and wrap a wing (twai_widenline)
    ("LF2 ", "LF2", "safety"),   # LF2: line 2 / reserve take flank and rear threats, line 1 keeps one front (twai_onefront)
    ("CS1 ", "CS1", "safety"),   # CS1: riders sweep for enemy riders on clear superiority (twai_cavsweep)
    ("Cav group ", "CMD4", "safety"),   # CMD4: cavalry group screens, charges, falls back (twai_cmdcav)
    ("EL3 backup", "EL3", "safety"),   # EL3: the backup attacks with its elephant (twai_elescort)
    ("F5", "F5", "cycle"), ("SP2", "SP2", "cycle"), ("Elephant EL2", "EL2", "cycle"), ("EL2", "EL2", "cycle"),
    ("Elephant", "E1", "cycle"), ("General strike", "H5", "cycle"),
    ("Hammer", "hammer", "role"), ("Line", "line", "role"), ("Reserve", "reserve", "role"),
    ("Missiles", "missiles", "role"), ("Artillery", "artillery", "role"), ("General", "general", "role"),
    ("Flank", "flank", "role"), ("Spear", "spears", "role"), ("Pair", "pair", "role"), ("Join", "join", "role"),
    ("Hunt", "hunt", "role"), ("Pursuit", "pursuit", "role"), ("Ambush", "ambush", "role"),
    ("Waits for the start plan", "startplan", "role"), ("Rearguard", "rearguard", "role"),
    ("Back in", "back", "role"), ("Game AI", "game", "role"), ("others", "others", "role"),
]
_BY_LEN = sorted(OWNERS, key=lambda o: -len(o[0]))


def owner_of(name):
    """(owner, class) of a group name; unknown names: (first word, "other")."""
    name = name or ""
    for pre, own, cls in _BY_LEN:
        if name.startswith(pre):
            return own, cls
    word = name.split(" ", 1)[0] or "?"
    return word, "other"


def tag(g, pkg):
    """FX3: mark group g as written by package pkg (key "by"); valid only while the group keeps this name, so a module
    that copies the group under a new name (dict(g, name=...)) is not counted as pkg. Returns g."""
    try:
        g["by"], g["by_name"] = pkg, g.get("name")
    except Exception:   # noqa: BLE001
        pass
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

    def update(self, tac, st, groups):
        try:
            self._update(tac, st, groups)
        except Exception as e:   # noqa: BLE001 (a meter must never stop the battle)
            try:
                tac.log("ARB0 error: %s" % e)
            except Exception:   # noqa: BLE001
                pass

    def _update(self, tac, st, groups):
        now = st["tick"]
        seen = {}
        for g in groups or []:
            for uid in g.get("units") or []:
                seen.setdefault(uid, group_owner(g))   # FX3: "by" tag first
        self.owner = {u: o for u, (o, _c) in seen.items()}
        for uid, (own, cls) in seen.items():
            if cls == "exit":
                self.hist.pop(uid, None)
                continue
            h = self.hist.setdefault(uid, [])
            if not h or h[-1][1] != own:
                h.append((now, own))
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
                tac.log("ARB0 summary t=%d: %d units with %d+ owners%s, %d ping-pong" % (
                    now, len(self.churn), ARB0_MAX_OWNERS,
                    (" (%s)" % ", ".join("%s x%d" % kv for kv in top)) if top else "", sum(self.pings.values())))
            self.last_sum = now


def meter(tac):
    """The meter of this tactician (created on first use)."""
    m = tac.__dict__.get("arb0")
    if m is None:
        m = tac.__dict__["arb0"] = Meter()
    return m
