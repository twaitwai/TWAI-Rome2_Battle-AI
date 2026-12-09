"""twai_meleemode.py - MM1 (owner 19.11., twai_dev/docs/SollIst_MissileCav.md section 10 "gap"): melee mode off when a
missile rider leaves its charge.

Finding: the bridge sets melee mode only with attack lines (`attack,E,melee` on, `attack,E,fire` off, set_melee in
twai_battle4f.lua exec "attack"); move and skirmish lines leave it as it is. After HC1, SP1, PJ1 or the engage reflex
sent a rider into melee, melee mode stayed on through the later moves and the skirmish, and the rider stopped throwing.
Owner rules 19.11.: melee mode only for a wanted melee (about 30 to 40 m before arrival, HC1 does it at HC_MELEE_M); it stays
on until the unit stops hammering, pulls back or leaves the contact task otherwise. With ammunition 0 the game has it on
anyway (nothing to switch). Missile riders with ammunition otherwise always in missile mode.
Bridge (MM1 Lua, needs the pack rebuilt): o=ID,melee,0|1 = set_melee under its own crash guard, cap "melee".

Field battles only (st["pa1_field"], not in the deployment; sieges unchanged). A rider: own cavalry, not the general,
ammunition > 0, json role missile_cav (role unknown: a missile range).
1. Track: every emitted line is read like the bridge reads it. `attack,E,melee` and `attack_building,...,melee` for a
   rider: melee on (TWAI put it there). `attack,E,fire`: off (the bridge cleared it). `release`: record dropped (the game
   AI owns the unit).
2. Off: a tracked rider whose order of this tick is no melee attack and whose group is no ordered charge (SV1
   ordered_charge: melee flag, attack_from, HC1 list, SP1 charge mark, F5's ride out "F5 out" inside the charge cycle)
   gets `o=ID,melee,0` once: hammer ended, retreat, SV1 evade, skirmish kept on, move back to the line, fire attack
   without the fire flag. The pull out after a hammer blow ("F5 out") is still the charge: no line.
   Never sent: ammunition 0 or unknown (record dropped), no cap "melee" (old pack, one log line), a unit not in a move,
   halt or attack group (withdraw, rout, keep, release, defend, zone, occupy, assault: every o= line makes the bridge
   take control of the unit), routing, withdrawn or dead units. The game has no melee getter: one line, no retry.
Log lines start with "MM1:", one per change. Hook: twai_exec.Executor.order_lines end (after SK1). Imports
twai_skirmevade lazily (no twai_exec, no twai_tactics). Never raises.
"""
import twai_pilanow as PN

MM1_ON = True             # MM1 (owner 19.11.): melee mode off when a missile rider leaves its charge (False = as before)

CAP = "melee"             # the bridge call (cap= line of the state)
ROLE = "missile_cav"      # json role of the riders MM1 looks after
SEND_TASKS = ("move", "halt", "attack")   # only these groups get a melee,0 line (others belong to the game or a flight)
EVADE_PREFIX = "Escape SV1"   # twai_skirmevade.GROUP_PREFIX


def _ammo(u):
    try:
        return float(u.get("ammo"))
    except (TypeError, ValueError):
        return None


def _role(u, st):
    db = (st or {}).get("pj2_db")   # the tactician's unit data (twai_pilanow.mark), None when unknown
    try:
        return db.role_of(u) if db is not None else None
    except Exception:  # noqa: BLE001
        return None


def rider(u, st):
    """Own missile cavalry with ammunition, not the general, alive and not withdrawn."""
    if u is None or u.get("side") != "A" or u.get("kind") != "cav" or u.get("general"):
        return False
    if (u.get("men") or 0) <= 0 or u.get("routing") or u.get("withdrawn"):
        return False
    a = _ammo(u)
    if a is None or a <= 0:
        return False
    role = _role(u, st)
    if role is not None:
        return role == ROLE
    try:
        return bool(PN.rng(u, st))
    except Exception:  # noqa: BLE001
        return False


def melee_order(o):
    """True when order tuple o is an attack in melee mode (the bridge sets melee mode with its line)."""
    if not o:
        return False
    if o[0] == "attack":
        return len(o) > 2 and o[2] == "melee"
    if o[0] == "attack_building":
        return len(o) > 3 and o[3] == "melee"
    return False


def charge(u, g, st=None):
    """The group is an ordered charge of the rider (twai_skirmevade.ordered_charge, roles unknown here) or, with SV2
    on, a contact task of this tick (st["sv2_contact"] from twai_skirmintent: hammer approach legs keep melee on)."""
    try:
        import twai_skirmevade as SV   # lazy: twai_skirmevade imports twai_skirmcav, which imports twai_throwfirst
        if SV.IN.SV2_ON and (u or {}).get("id") in ((st or {}).get("sv2_contact") or ()):
            return True
        return bool(SV.ordered_charge(None, u, g))
    except Exception:  # noqa: BLE001
        return bool((g or {}).get("task") == "attack" and ((g or {}).get("melee") or (g or {}).get("attack_from")))


def parse(line):
    """'o=ID,cmd,a,b' -> (ID, cmd, [a, b]) or None."""
    if not isinstance(line, str) or not line.startswith("o="):
        return None
    f = [x.strip() for x in line[2:].split(",")]
    if len(f) < 2:
        return None
    return f[0], f[1], f[2:]


def why_off(g, o):
    """Short reason for the log line."""
    name = str((g or {}).get("name") or "?")
    if name.startswith(EVADE_PREFIX):
        return "SV1 evade"
    if o and o[0] == "keep":
        return "skirmish, %s" % name
    if o and o[0] == "attack":
        return "attack without melee, %s" % name
    return "%s, %s" % (o[0] if o else "no order", name)


class MeleeMode:
    """Per executor (one per battle): riders TWAI put into melee mode."""

    def __init__(self):
        self.on = {}        # uid -> {"t": tick melee went on, "tgt": target}
        self.said = set()   # one-off log keys
        self.err = False

    @staticmethod
    def _say(ex, text):
        f = getattr(getattr(ex, "pj2", None), "log", None)   # the executor's log (twai_pilanow.mark)
        if f is not None:
            try:
                f(text)
            except Exception:  # noqa: BLE001
                pass

    def lines(self, ex, st, orders, lines):
        """Executor.order_lines end: the o=ID,melee,0 lines of this tick (empty list when nothing to do)."""
        if not MM1_ON:
            return []
        try:
            return self._lines(ex, st, orders or {}, lines or [])
        except Exception as e:  # noqa: BLE001
            if not self.err:
                self.err = True
                self._say(ex, "MM1: error %s, melee mode left as it is" % e)
            return []

    def track(self, ex, st, lines):
        """Step 1: read the emitted lines like the bridge does."""
        by = st.get("by_id") or {}
        for line in lines:
            p = parse(line)
            if p is None:
                continue
            uid, cmd, f = p
            if cmd == "release":
                self.on.pop(uid, None)
            elif cmd == "attack" and f:
                mode = f[1] if len(f) > 1 else None
                if mode == "melee" and rider(by.get(uid), st):
                    if uid not in self.on:
                        self._say(ex, "MM1: %s melee mode on (attack %s)" % (uid, f[0]))
                    self.on[uid] = {"t": st.get("tick") or 0, "tgt": f[0]}
                elif mode == "fire" and self.on.pop(uid, None) is not None:
                    self._say(ex, "MM1: %s melee mode off (fire attack %s, the bridge clears it)" % (uid, f[0]))
            elif cmd == "attack_building" and "melee" in f[1:] and rider(by.get(uid), st):
                if uid not in self.on:
                    self._say(ex, "MM1: %s melee mode on (attack building %s)" % (uid, f[0] if f else "?"))
                self.on[uid] = {"t": st.get("tick") or 0, "tgt": "b" + (f[0] if f else "?")}
            elif cmd == "melee" and f and f[0] == "0":
                self.on.pop(uid, None)

    def _lines(self, ex, st, orders, lines):
        if not st.get("pa1_field") or st.get("phase") == "deploy":
            return []   # field battles only (sieges and the deployment as before)
        self.track(ex, st, lines)
        if not self.on:
            return []
        cap = CAP in (st.get("caps") or ())
        by = st.get("by_id") or {}
        out = []
        for uid in list(self.on):
            u = by.get(uid)
            if u is None or (u.get("men") or 0) <= 0 or u.get("routing") or u.get("withdrawn"):
                self.on.pop(uid, None)   # dead, routing or sent off: nothing to switch
                continue
            a = _ammo(u)
            if a is None or a <= 0:
                self.on.pop(uid, None)
                self._say(ex, "MM1: %s ammunition spent, the game keeps melee mode (no line)" % uid)
                continue
            o = orders.get(uid)
            if o is None:
                continue   # no order this tick (no plan, a ship): decide later
            m = (getattr(ex, "mem", None) or {}).get(uid) or {}
            g = m.get("group") or {}
            if melee_order(o) or charge(u, g, st):
                continue   # wanted melee: the charge, the hammer cycle with its pull out, the engage reflex
            if g.get("task") not in SEND_TASKS or o[0] == "release":
                self.on.pop(uid, None)   # the game AI, a planner or a flight owns the unit: no line
                continue
            if not cap:
                if "nocap" not in self.said:
                    self.said.add("nocap")
                    self._say(ex, "MM1: the bridge has no melee call (pack without MM1), melee mode of %s stays on" % uid)
                continue
            out.append("o=%s,melee,0" % uid)
            self.on.pop(uid, None)
            last = (getattr(ex, "last", None) or {}).get(uid)
            if melee_order(last):
                ex.last.pop(uid, None)   # a later melee attack goes out again and turns the mode back on
            self._say(ex, "MM1: %s melee mode off (%s)" % (uid, why_off(g, o)))
        return out
