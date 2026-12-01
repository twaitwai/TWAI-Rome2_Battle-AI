"""twai_kfb.py - X9 fix: KF1 synthetic module B (test data of test_twai_kf1_names.py, never imported)."""
FOO_ON = False
BAR_ON = True


def b(tac):
    tac.__dict__["_foo"] = None
    tac._foo["k"] = 1
    s = tac.__dict__.get("_bar")
    tac.log("X9: module B %s" % s)
