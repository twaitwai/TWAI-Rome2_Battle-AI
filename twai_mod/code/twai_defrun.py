"""twai_defrun.py - RUN1 (owner 08.12.): defenders in settlements and walled cities always run.

Owner: "in settlements and cities the defender shall always run from now on, else the deployment takes too long".
apply(tac, groups) sets "run" on every final group when TWAI defends a walled city (Tactician.siege_def or
siege_known_def) or a village or fort (twai_village.village with the AI as defender). Called on the final groups of
Tactician.step and Tactician.siege_finish, right before the coordinates are rounded. Never raises.
"""

RUN1_ON = True   # owner 08.12.: defenders in villages and cities always run (False = each group keeps its own gait)


def defends(tac):
    """True when TWAI defends a walled city or a village or fort."""
    try:
        if tac.siege_def() or tac.siege_known_def():
            return True
        import twai_village as V
        return bool(V.village(tac)) and (getattr(tac, "battle", None) or {}).get("ai") == "defender"
    except Exception:  # noqa
        return False


def apply(tac, groups):
    """Sets run on every group while TWAI defends a village or city; one "RUN1:" line per battle."""
    if not RUN1_ON or not groups or not defends(tac):
        return
    for g in groups:
        g["run"] = True
    if not tac.__dict__.get("_run1_said"):
        tac.__dict__["_run1_said"] = True
        try:
            tac.log("RUN1: defender in a village or city: every group runs (owner 08.12.)")
        except Exception:  # noqa
            pass
