"""twai_kfa.py - X9: KF1 synthetic module A (test data of test_twai_kf1_names.py, never imported)."""
import twai_kfb as B

FOO_ON = True
BAR_ON = B.BAR_ON   # a re-export, no second definition


def a(tac):
    tac._foo = {}
    tac.log("X9: module A")
