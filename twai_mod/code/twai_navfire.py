"""NAV2 2026-11-26 (owner request 26.11.): in a sea battle every own ship that has fire arrows shoots fire arrows.

A ship has fire arrows when its type (the naval main unit the bridge reports) has a 'flaming' projectile in the ammo
table of the mod set (twai_siege.ammo_table, Z13x/Z18d). Artillery ships are left out (the owner asked for archers).
The order is the Z24 one: o=<id>,ammo,flaming,<shot type>; the bridge (set_ammo) remembers the state per unit.

Rain (owner 26.11.): no check. In rain the game itself does not allow fire arrows, so TWAI simply tries once per ship:
at the start of the sea battle, or when a ship first shows up alive and under TWAI's command. No turn-off logic.
Only twai_flaming_off.txt (the general flaming switch, twai_siege.flaming_enabled) keeps the lines back.

No other module writes ammo lines in a sea battle (the Commander returns the naval orders before the tactician), so
there is no flip-flop.
"""

import twai_artillery as ART
import twai_siege as SG

NAV2_ON = True   # NAV2 switch; False = ships keep the game's default ammunition as before


from twai_unitq import alive_plain as _alive


class NavFire:
    def __init__(self, log=print):
        self.log = log
        self.tried = set()    # ships that got their one flaming order

    def flaming(self, u, table):
        """The flaming projectile of an archer ship, else None."""
        row = (table or {}).get(u["type"]) or {}
        if row.get("class") == "shp_art":
            return None
        ent = SG.ammo_table().get(u["type"]) or {}
        if ent.get("art"):
            return None
        return ent.get("flaming")

    def lines(self, st, game_dir=None, hands_off=(), released=(), table=None):
        if not SG.flaming_enabled(game_dir):
            return []
        out = []
        for u in sorted(st.get("units") or [], key=lambda x: x["id"]):
            uid = u["id"]
            if (u.get("side") != "A" or u.get("kind") != "ship" or not _alive(u) or uid in self.tried
                    or uid in hands_off or uid in released):
                continue
            if u.get("ammo") is not None and u["ammo"] <= 0:
                continue
            fp = self.flaming(u, table)
            if not fp:
                continue
            self.tried.add(uid)
            shot = ART.shot_of(fp, "flaming", False)
            out.append("o=%s,ammo,flaming,%s" % (uid, shot))
            self.log("NAV2: %s fire arrows on (%s, the game refuses them in rain)" % (uid, shot))
        return out


def tick(cmd, st, sea=None, only=None):
    """Hook for twai_naval2.tick: the fire arrow lines of the own ships. One NavFire per Commander (= per battle).
    only (SEA fix 12.12., port mode): the ship ids NV leads now; every other ship counts as hands off, so it keeps its
    one fire arrow try for a later tick."""
    if not NAV2_ON:
        return []
    nf = getattr(cmd, "navfire", None)
    if nf is None:
        nf = NavFire(cmd.log)
        cmd.navfire = nf
    tac = cmd.tac
    hands = set(getattr(tac, "hands_off", None) or set())
    if only is not None:
        hands |= {u["id"] for u in st.get("units") or [] if u.get("kind") == "ship" and u["id"] not in only}
    return nf.lines(st, getattr(tac, "game_dir", None), hands,
                    getattr(sea, "released", None) or set(), getattr(sea, "table", None))
