"""test_twai_p3prompt.py - SYSMAP P3: the numbers Claude's prompt files repeat from engine constants are filled in
when the system prompt is built (twai_promptnum). Snapshot part: every system prompt of twai_startplan.build_system_prompt
(all levels, all battle kinds and sides, group prompt on and off) and of the two CLI builders (twai_general,
twai_general2) must be byte identical to the prompts before P3 (sha256 below). Start: python twai_dev\\tests\\test_twai_p3prompt.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\\code, the tests folder and twai_dev\\tools on sys.path)
import hashlib
import os

import twai_startplan as SP
import twai_grouporder as GO

HERE = os.path.dirname(os.path.abspath(SP.__file__))
LEVELS = ["easy", "normal", "hard", "bogus"]
BATTLES = {
    "none": None, "empty": {}, "field": {"kind": "field"}, "ambush": {"kind": "ambush"}, "settlement": {"kind": "settlement"},
    "naval": {"kind": "naval"}, "siege_def": {"kind": "siege", "ai": "defender"}, "siege_att": {"kind": "siege", "ai": "attacker"},
    "siege": {"kind": "siege"}, "village": {"kind": "siege", "ai": "defender", "battle_type": "settlement_unfortified"},
    "fort_def": {"kind": "field", "fort": "defender"}, "fort_att": {"kind": "field", "fort": "attacker"},
    "field_def": {"kind": "field", "ai": "defender"}, "field_att": {"kind": "field", "ai": "attacker"},
}


def build_all():
    out = {}
    saved = GO.ADV7_ON
    try:
        for grp in (True, False):
            GO.ADV7_ON = grp
            for lv in LEVELS:
                for name, b in BATTLES.items():
                    text, files = SP.build_system_prompt(lv, None if b is None else dict(b), HERE)
                    out["sp/%s/%s/%s" % ("grp" if grp else "nogrp", lv, name)] = text + "|" + ",".join(files)
    finally:
        GO.ADV7_ON = saved
    import twai_general as G
    import twai_general2 as G2
    for lv in ("easy", "normal", "hard"):
        out["cli/general/" + lv] = G.build_system_prompt(lv, os.path.join(HERE, "rules.md"), os.path.join(HERE, "strategy.md"))
        out["cli/general2/" + lv] = G2.build_system_prompt(lv, os.path.join(HERE, "rules.md"), os.path.join(HERE, "strategy.md"))
    return out


def digest(texts):
    return hashlib.sha256("\n".join("%s=%s" % (k, hashlib.sha256(texts[k].encode("utf-8")).hexdigest()) for k in sorted(texts)).encode("utf-8")).hexdigest()


EXPECT = {
    "cli/general/easy": "1b37264dce367daa5677f453a0f6b440391cc1f4f842921aceef838a62bbf648",
    "cli/general/hard": "71d074b73ffd91997b2300904c280bdca299fb36d4ad76358bed4670d2a40715",
    "cli/general/normal": "845b1629ecaa48d7b3f6f3a1e28dd7e7ab4d75c8c08678cc822f25a8c9d58504",
    "cli/general2/easy": "c83725e7baaa326b125cfa23a1b80c390d268bb9f859b5a205e6cc7aa2a4702d",
    "cli/general2/hard": "846de1ad531e1602ebc192ea7e88f804d2e71481375089afa7acd339ee6844e4",
    "cli/general2/normal": "4aa4e6404659c1b13c18cb500986539a395c8c62367a56d6d0885e9f6dee5588",
    "sp/grp/bogus/ambush": "589db4ffad0dff5bbe725f3c3a13558d2cac5685b75ee107fe2ab79351333a5d",
    "sp/grp/bogus/empty": "8d85594ae185fcefb707a1f6a9365321c53221fcf889adbb833558e8fbd2f41f",
    "sp/grp/bogus/field": "8d85594ae185fcefb707a1f6a9365321c53221fcf889adbb833558e8fbd2f41f",
    "sp/grp/bogus/field_att": "8d85594ae185fcefb707a1f6a9365321c53221fcf889adbb833558e8fbd2f41f",
    "sp/grp/bogus/field_def": "8d85594ae185fcefb707a1f6a9365321c53221fcf889adbb833558e8fbd2f41f",
    "sp/grp/bogus/fort_att": "e8a358cae3a870bde6bc4135020489e16a6f2c52f3979f1b09d8c5faef013604",
    "sp/grp/bogus/fort_def": "e8a358cae3a870bde6bc4135020489e16a6f2c52f3979f1b09d8c5faef013604",
    "sp/grp/bogus/naval": "a1f62b3506985b30206072dc93f3cac01e1f8e6cdc22103f093b159a869fd832",
    "sp/grp/bogus/none": "8d85594ae185fcefb707a1f6a9365321c53221fcf889adbb833558e8fbd2f41f",
    "sp/grp/bogus/settlement": "a359d2041c9c3517dc21dc5d48935539f132d2ff6519a3d5ffb34a54a5e8c5a5",
    "sp/grp/bogus/siege": "b4f04234f8065400bc049690d02c49d555d58d9be9aed4d1fafb5fa344ac9763",
    "sp/grp/bogus/siege_att": "bdb5cce8e1ce53215246f6909d5b7ce9012c1ffcedc9d9d639e10710c3458314",
    "sp/grp/bogus/siege_def": "69140aeacc99cace18babb7e5752beef2db378a9d78fd93cf5ccd61e9d64d6ca",
    "sp/grp/bogus/village": "a359d2041c9c3517dc21dc5d48935539f132d2ff6519a3d5ffb34a54a5e8c5a5",
    "sp/grp/easy/ambush": "589db4ffad0dff5bbe725f3c3a13558d2cac5685b75ee107fe2ab79351333a5d",
    "sp/grp/easy/empty": "8d85594ae185fcefb707a1f6a9365321c53221fcf889adbb833558e8fbd2f41f",
    "sp/grp/easy/field": "8d85594ae185fcefb707a1f6a9365321c53221fcf889adbb833558e8fbd2f41f",
    "sp/grp/easy/field_att": "8d85594ae185fcefb707a1f6a9365321c53221fcf889adbb833558e8fbd2f41f",
    "sp/grp/easy/field_def": "8d85594ae185fcefb707a1f6a9365321c53221fcf889adbb833558e8fbd2f41f",
    "sp/grp/easy/fort_att": "e8a358cae3a870bde6bc4135020489e16a6f2c52f3979f1b09d8c5faef013604",
    "sp/grp/easy/fort_def": "e8a358cae3a870bde6bc4135020489e16a6f2c52f3979f1b09d8c5faef013604",
    "sp/grp/easy/naval": "a1f62b3506985b30206072dc93f3cac01e1f8e6cdc22103f093b159a869fd832",
    "sp/grp/easy/none": "8d85594ae185fcefb707a1f6a9365321c53221fcf889adbb833558e8fbd2f41f",
    "sp/grp/easy/settlement": "a359d2041c9c3517dc21dc5d48935539f132d2ff6519a3d5ffb34a54a5e8c5a5",
    "sp/grp/easy/siege": "b4f04234f8065400bc049690d02c49d555d58d9be9aed4d1fafb5fa344ac9763",
    "sp/grp/easy/siege_att": "bdb5cce8e1ce53215246f6909d5b7ce9012c1ffcedc9d9d639e10710c3458314",
    "sp/grp/easy/siege_def": "69140aeacc99cace18babb7e5752beef2db378a9d78fd93cf5ccd61e9d64d6ca",
    "sp/grp/easy/village": "a359d2041c9c3517dc21dc5d48935539f132d2ff6519a3d5ffb34a54a5e8c5a5",
    "sp/grp/hard/ambush": "3fb98cc82b5bb94399d1bf739bf5b05e358d3dbac606238e153c3d64b4ad570c",
    "sp/grp/hard/empty": "a810b8854930662e88b98b84866e5844c0d170eb1f8337385496c7642a7aa739",
    "sp/grp/hard/field": "a810b8854930662e88b98b84866e5844c0d170eb1f8337385496c7642a7aa739",
    "sp/grp/hard/field_att": "a810b8854930662e88b98b84866e5844c0d170eb1f8337385496c7642a7aa739",
    "sp/grp/hard/field_def": "a810b8854930662e88b98b84866e5844c0d170eb1f8337385496c7642a7aa739",
    "sp/grp/hard/fort_att": "36d9804d05b9f49d93d1fd287b4f48914b1f81c109c5b45a7ce5b32b67f3df01",
    "sp/grp/hard/fort_def": "36d9804d05b9f49d93d1fd287b4f48914b1f81c109c5b45a7ce5b32b67f3df01",
    "sp/grp/hard/naval": "2b95a16bb958c6a84429982045d30f05651f4d1d9fd668dd476ec3e5f982ee87",
    "sp/grp/hard/none": "a810b8854930662e88b98b84866e5844c0d170eb1f8337385496c7642a7aa739",
    "sp/grp/hard/settlement": "3c34648b2e1cb59b2655201757d77c95307016b48d5118dfb36346bf99ec207a",
    "sp/grp/hard/siege": "17ac1e5193420ba031a1782d3e72a082500cd00db71d447f100c6ca4e7d2b82a",
    "sp/grp/hard/siege_att": "33096f88be043957912f328a92b29e6b90bebf6736fb5d558e46829ab2ade199",
    "sp/grp/hard/siege_def": "d416ac1c2b7892198d9bbb16eb4e4cf4730f5d3ec94c2df89e05a48ec199b714",
    "sp/grp/hard/village": "3c34648b2e1cb59b2655201757d77c95307016b48d5118dfb36346bf99ec207a",
    "sp/grp/normal/ambush": "589db4ffad0dff5bbe725f3c3a13558d2cac5685b75ee107fe2ab79351333a5d",
    "sp/grp/normal/empty": "8d85594ae185fcefb707a1f6a9365321c53221fcf889adbb833558e8fbd2f41f",
    "sp/grp/normal/field": "8d85594ae185fcefb707a1f6a9365321c53221fcf889adbb833558e8fbd2f41f",
    "sp/grp/normal/field_att": "8d85594ae185fcefb707a1f6a9365321c53221fcf889adbb833558e8fbd2f41f",
    "sp/grp/normal/field_def": "8d85594ae185fcefb707a1f6a9365321c53221fcf889adbb833558e8fbd2f41f",
    "sp/grp/normal/fort_att": "e8a358cae3a870bde6bc4135020489e16a6f2c52f3979f1b09d8c5faef013604",
    "sp/grp/normal/fort_def": "e8a358cae3a870bde6bc4135020489e16a6f2c52f3979f1b09d8c5faef013604",
    "sp/grp/normal/naval": "a1f62b3506985b30206072dc93f3cac01e1f8e6cdc22103f093b159a869fd832",
    "sp/grp/normal/none": "8d85594ae185fcefb707a1f6a9365321c53221fcf889adbb833558e8fbd2f41f",
    "sp/grp/normal/settlement": "a359d2041c9c3517dc21dc5d48935539f132d2ff6519a3d5ffb34a54a5e8c5a5",
    "sp/grp/normal/siege": "b4f04234f8065400bc049690d02c49d555d58d9be9aed4d1fafb5fa344ac9763",
    "sp/grp/normal/siege_att": "bdb5cce8e1ce53215246f6909d5b7ce9012c1ffcedc9d9d639e10710c3458314",
    "sp/grp/normal/siege_def": "69140aeacc99cace18babb7e5752beef2db378a9d78fd93cf5ccd61e9d64d6ca",
    "sp/grp/normal/village": "a359d2041c9c3517dc21dc5d48935539f132d2ff6519a3d5ffb34a54a5e8c5a5",
    "sp/nogrp/bogus/ambush": "ec6cae587d124759b15650da820c0305fee671d26c4f910e5f289a7376b7f75e",
    "sp/nogrp/bogus/empty": "1fc6e2978c062d695a715b6768de6ca4a0aa167c59c8d90f7ec89e6dc3261d7c",
    "sp/nogrp/bogus/field": "1fc6e2978c062d695a715b6768de6ca4a0aa167c59c8d90f7ec89e6dc3261d7c",
    "sp/nogrp/bogus/field_att": "1fc6e2978c062d695a715b6768de6ca4a0aa167c59c8d90f7ec89e6dc3261d7c",
    "sp/nogrp/bogus/field_def": "1fc6e2978c062d695a715b6768de6ca4a0aa167c59c8d90f7ec89e6dc3261d7c",
    "sp/nogrp/bogus/fort_att": "e8a358cae3a870bde6bc4135020489e16a6f2c52f3979f1b09d8c5faef013604",
    "sp/nogrp/bogus/fort_def": "e8a358cae3a870bde6bc4135020489e16a6f2c52f3979f1b09d8c5faef013604",
    "sp/nogrp/bogus/naval": "a1f62b3506985b30206072dc93f3cac01e1f8e6cdc22103f093b159a869fd832",
    "sp/nogrp/bogus/none": "1fc6e2978c062d695a715b6768de6ca4a0aa167c59c8d90f7ec89e6dc3261d7c",
    "sp/nogrp/bogus/settlement": "a359d2041c9c3517dc21dc5d48935539f132d2ff6519a3d5ffb34a54a5e8c5a5",
    "sp/nogrp/bogus/siege": "b4f04234f8065400bc049690d02c49d555d58d9be9aed4d1fafb5fa344ac9763",
    "sp/nogrp/bogus/siege_att": "bdb5cce8e1ce53215246f6909d5b7ce9012c1ffcedc9d9d639e10710c3458314",
    "sp/nogrp/bogus/siege_def": "69140aeacc99cace18babb7e5752beef2db378a9d78fd93cf5ccd61e9d64d6ca",
    "sp/nogrp/bogus/village": "a359d2041c9c3517dc21dc5d48935539f132d2ff6519a3d5ffb34a54a5e8c5a5",
    "sp/nogrp/easy/ambush": "ec6cae587d124759b15650da820c0305fee671d26c4f910e5f289a7376b7f75e",
    "sp/nogrp/easy/empty": "1fc6e2978c062d695a715b6768de6ca4a0aa167c59c8d90f7ec89e6dc3261d7c",
    "sp/nogrp/easy/field": "1fc6e2978c062d695a715b6768de6ca4a0aa167c59c8d90f7ec89e6dc3261d7c",
    "sp/nogrp/easy/field_att": "1fc6e2978c062d695a715b6768de6ca4a0aa167c59c8d90f7ec89e6dc3261d7c",
    "sp/nogrp/easy/field_def": "1fc6e2978c062d695a715b6768de6ca4a0aa167c59c8d90f7ec89e6dc3261d7c",
    "sp/nogrp/easy/fort_att": "e8a358cae3a870bde6bc4135020489e16a6f2c52f3979f1b09d8c5faef013604",
    "sp/nogrp/easy/fort_def": "e8a358cae3a870bde6bc4135020489e16a6f2c52f3979f1b09d8c5faef013604",
    "sp/nogrp/easy/naval": "a1f62b3506985b30206072dc93f3cac01e1f8e6cdc22103f093b159a869fd832",
    "sp/nogrp/easy/none": "1fc6e2978c062d695a715b6768de6ca4a0aa167c59c8d90f7ec89e6dc3261d7c",
    "sp/nogrp/easy/settlement": "a359d2041c9c3517dc21dc5d48935539f132d2ff6519a3d5ffb34a54a5e8c5a5",
    "sp/nogrp/easy/siege": "b4f04234f8065400bc049690d02c49d555d58d9be9aed4d1fafb5fa344ac9763",
    "sp/nogrp/easy/siege_att": "bdb5cce8e1ce53215246f6909d5b7ce9012c1ffcedc9d9d639e10710c3458314",
    "sp/nogrp/easy/siege_def": "69140aeacc99cace18babb7e5752beef2db378a9d78fd93cf5ccd61e9d64d6ca",
    "sp/nogrp/easy/village": "a359d2041c9c3517dc21dc5d48935539f132d2ff6519a3d5ffb34a54a5e8c5a5",
    "sp/nogrp/hard/ambush": "0fba6b079901f1b541aaa2a2e18b25c9182aa7c6999933c9fadae2d3bf69ab4b",
    "sp/nogrp/hard/empty": "abc1df2ec8192e4efe6673d8b1f79db8e815ea39cfc5049f9b02805af0d1bb4c",
    "sp/nogrp/hard/field": "abc1df2ec8192e4efe6673d8b1f79db8e815ea39cfc5049f9b02805af0d1bb4c",
    "sp/nogrp/hard/field_att": "abc1df2ec8192e4efe6673d8b1f79db8e815ea39cfc5049f9b02805af0d1bb4c",
    "sp/nogrp/hard/field_def": "abc1df2ec8192e4efe6673d8b1f79db8e815ea39cfc5049f9b02805af0d1bb4c",
    "sp/nogrp/hard/fort_att": "36d9804d05b9f49d93d1fd287b4f48914b1f81c109c5b45a7ce5b32b67f3df01",
    "sp/nogrp/hard/fort_def": "36d9804d05b9f49d93d1fd287b4f48914b1f81c109c5b45a7ce5b32b67f3df01",
    "sp/nogrp/hard/naval": "2b95a16bb958c6a84429982045d30f05651f4d1d9fd668dd476ec3e5f982ee87",
    "sp/nogrp/hard/none": "abc1df2ec8192e4efe6673d8b1f79db8e815ea39cfc5049f9b02805af0d1bb4c",
    "sp/nogrp/hard/settlement": "3c34648b2e1cb59b2655201757d77c95307016b48d5118dfb36346bf99ec207a",
    "sp/nogrp/hard/siege": "17ac1e5193420ba031a1782d3e72a082500cd00db71d447f100c6ca4e7d2b82a",
    "sp/nogrp/hard/siege_att": "33096f88be043957912f328a92b29e6b90bebf6736fb5d558e46829ab2ade199",
    "sp/nogrp/hard/siege_def": "d416ac1c2b7892198d9bbb16eb4e4cf4730f5d3ec94c2df89e05a48ec199b714",
    "sp/nogrp/hard/village": "3c34648b2e1cb59b2655201757d77c95307016b48d5118dfb36346bf99ec207a",
    "sp/nogrp/normal/ambush": "ec6cae587d124759b15650da820c0305fee671d26c4f910e5f289a7376b7f75e",
    "sp/nogrp/normal/empty": "1fc6e2978c062d695a715b6768de6ca4a0aa167c59c8d90f7ec89e6dc3261d7c",
    "sp/nogrp/normal/field": "1fc6e2978c062d695a715b6768de6ca4a0aa167c59c8d90f7ec89e6dc3261d7c",
    "sp/nogrp/normal/field_att": "1fc6e2978c062d695a715b6768de6ca4a0aa167c59c8d90f7ec89e6dc3261d7c",
    "sp/nogrp/normal/field_def": "1fc6e2978c062d695a715b6768de6ca4a0aa167c59c8d90f7ec89e6dc3261d7c",
    "sp/nogrp/normal/fort_att": "e8a358cae3a870bde6bc4135020489e16a6f2c52f3979f1b09d8c5faef013604",
    "sp/nogrp/normal/fort_def": "e8a358cae3a870bde6bc4135020489e16a6f2c52f3979f1b09d8c5faef013604",
    "sp/nogrp/normal/naval": "a1f62b3506985b30206072dc93f3cac01e1f8e6cdc22103f093b159a869fd832",
    "sp/nogrp/normal/none": "1fc6e2978c062d695a715b6768de6ca4a0aa167c59c8d90f7ec89e6dc3261d7c",
    "sp/nogrp/normal/settlement": "a359d2041c9c3517dc21dc5d48935539f132d2ff6519a3d5ffb34a54a5e8c5a5",
    "sp/nogrp/normal/siege": "b4f04234f8065400bc049690d02c49d555d58d9be9aed4d1fafb5fa344ac9763",
    "sp/nogrp/normal/siege_att": "bdb5cce8e1ce53215246f6909d5b7ce9012c1ffcedc9d9d639e10710c3458314",
    "sp/nogrp/normal/siege_def": "69140aeacc99cace18babb7e5752beef2db378a9d78fd93cf5ccd61e9d64d6ca",
    "sp/nogrp/normal/village": "a359d2041c9c3517dc21dc5d48935539f132d2ff6519a3d5ffb34a54a5e8c5a5",
}

EXPECT_T = {
    "cli/general/easy": "1b37264dce367daa5677f453a0f6b440391cc1f4f842921aceef838a62bbf648",
    "cli/general/hard": "71d074b73ffd91997b2300904c280bdca299fb36d4ad76358bed4670d2a40715",
    "cli/general/normal": "845b1629ecaa48d7b3f6f3a1e28dd7e7ab4d75c8c08678cc822f25a8c9d58504",
    "cli/general2/easy": "c83725e7baaa326b125cfa23a1b80c390d268bb9f859b5a205e6cc7aa2a4702d",
    "cli/general2/hard": "846de1ad531e1602ebc192ea7e88f804d2e71481375089afa7acd339ee6844e4",
    "cli/general2/normal": "4aa4e6404659c1b13c18cb500986539a395c8c62367a56d6d0885e9f6dee5588",
    "sp/grp/bogus/ambush": "589db4ffad0dff5bbe725f3c3a13558d2cac5685b75ee107fe2ab79351333a5d",
    "sp/grp/bogus/empty": "3c37c02f9bd34770e6d3febff74cbfca499db74e4f1fb6155e8c2502db9e2cd6",
    "sp/grp/bogus/field": "8d85594ae185fcefb707a1f6a9365321c53221fcf889adbb833558e8fbd2f41f",
    "sp/grp/bogus/field_att": "8d85594ae185fcefb707a1f6a9365321c53221fcf889adbb833558e8fbd2f41f",
    "sp/grp/bogus/field_def": "8d85594ae185fcefb707a1f6a9365321c53221fcf889adbb833558e8fbd2f41f",
    "sp/grp/bogus/fort_att": "e8a358cae3a870bde6bc4135020489e16a6f2c52f3979f1b09d8c5faef013604",
    "sp/grp/bogus/fort_def": "e8a358cae3a870bde6bc4135020489e16a6f2c52f3979f1b09d8c5faef013604",
    "sp/grp/bogus/naval": "a1f62b3506985b30206072dc93f3cac01e1f8e6cdc22103f093b159a869fd832",
    "sp/grp/bogus/none": "3c37c02f9bd34770e6d3febff74cbfca499db74e4f1fb6155e8c2502db9e2cd6",
    "sp/grp/bogus/settlement": "7a594781e95b0c25cef80054201aa4658274d71cb3bc3b687b3428b341f37853",
    "sp/grp/bogus/siege": "948351758cefec7c48656d339d8e7a5788af554fa2eeb8f71e2fe0416664a5f4",
    "sp/grp/bogus/siege_att": "29c5a47c1d231dc18f5f29adafb457ea8c95a468578d3b98c9a3b1f41e078000",
    "sp/grp/bogus/siege_def": "1ad00e5bcb6e532169d9dcd1c0ac60c2c4d8cc4283207dcb7090e78188f98afc",
    "sp/grp/bogus/village": "7a594781e95b0c25cef80054201aa4658274d71cb3bc3b687b3428b341f37853",
    "sp/grp/easy/ambush": "589db4ffad0dff5bbe725f3c3a13558d2cac5685b75ee107fe2ab79351333a5d",
    "sp/grp/easy/empty": "3c37c02f9bd34770e6d3febff74cbfca499db74e4f1fb6155e8c2502db9e2cd6",
    "sp/grp/easy/field": "8d85594ae185fcefb707a1f6a9365321c53221fcf889adbb833558e8fbd2f41f",
    "sp/grp/easy/field_att": "8d85594ae185fcefb707a1f6a9365321c53221fcf889adbb833558e8fbd2f41f",
    "sp/grp/easy/field_def": "8d85594ae185fcefb707a1f6a9365321c53221fcf889adbb833558e8fbd2f41f",
    "sp/grp/easy/fort_att": "e8a358cae3a870bde6bc4135020489e16a6f2c52f3979f1b09d8c5faef013604",
    "sp/grp/easy/fort_def": "e8a358cae3a870bde6bc4135020489e16a6f2c52f3979f1b09d8c5faef013604",
    "sp/grp/easy/naval": "a1f62b3506985b30206072dc93f3cac01e1f8e6cdc22103f093b159a869fd832",
    "sp/grp/easy/none": "3c37c02f9bd34770e6d3febff74cbfca499db74e4f1fb6155e8c2502db9e2cd6",
    "sp/grp/easy/settlement": "7a594781e95b0c25cef80054201aa4658274d71cb3bc3b687b3428b341f37853",
    "sp/grp/easy/siege": "948351758cefec7c48656d339d8e7a5788af554fa2eeb8f71e2fe0416664a5f4",
    "sp/grp/easy/siege_att": "29c5a47c1d231dc18f5f29adafb457ea8c95a468578d3b98c9a3b1f41e078000",
    "sp/grp/easy/siege_def": "1ad00e5bcb6e532169d9dcd1c0ac60c2c4d8cc4283207dcb7090e78188f98afc",
    "sp/grp/easy/village": "7a594781e95b0c25cef80054201aa4658274d71cb3bc3b687b3428b341f37853",
    "sp/grp/hard/ambush": "3fb98cc82b5bb94399d1bf739bf5b05e358d3dbac606238e153c3d64b4ad570c",
    "sp/grp/hard/empty": "de795e6829baa861d6f51aa81e13da509ba25926c6821625ba7853a747a9abec",
    "sp/grp/hard/field": "a810b8854930662e88b98b84866e5844c0d170eb1f8337385496c7642a7aa739",
    "sp/grp/hard/field_att": "a810b8854930662e88b98b84866e5844c0d170eb1f8337385496c7642a7aa739",
    "sp/grp/hard/field_def": "a810b8854930662e88b98b84866e5844c0d170eb1f8337385496c7642a7aa739",
    "sp/grp/hard/fort_att": "36d9804d05b9f49d93d1fd287b4f48914b1f81c109c5b45a7ce5b32b67f3df01",
    "sp/grp/hard/fort_def": "36d9804d05b9f49d93d1fd287b4f48914b1f81c109c5b45a7ce5b32b67f3df01",
    "sp/grp/hard/naval": "2b95a16bb958c6a84429982045d30f05651f4d1d9fd668dd476ec3e5f982ee87",
    "sp/grp/hard/none": "de795e6829baa861d6f51aa81e13da509ba25926c6821625ba7853a747a9abec",
    "sp/grp/hard/settlement": "829497cf078b8eb9ec140b12e7cf350846a3c073958eef91db24425c2fe5e9b2",
    "sp/grp/hard/siege": "62a5f6bdac1602da8585d3fef4d822e80dc6f416ac451e3caf20a29b9c109ef7",
    "sp/grp/hard/siege_att": "d4a19ed172c460ed458b3f6c9af576483d94f942d67ad9253b8551f3496d21c3",
    "sp/grp/hard/siege_def": "f7e1a7f0db2838dd2b3e1320e62a9c03f718b92f3c5c4df9bbfaf4e127bf242a",
    "sp/grp/hard/village": "829497cf078b8eb9ec140b12e7cf350846a3c073958eef91db24425c2fe5e9b2",
    "sp/grp/normal/ambush": "589db4ffad0dff5bbe725f3c3a13558d2cac5685b75ee107fe2ab79351333a5d",
    "sp/grp/normal/empty": "3c37c02f9bd34770e6d3febff74cbfca499db74e4f1fb6155e8c2502db9e2cd6",
    "sp/grp/normal/field": "8d85594ae185fcefb707a1f6a9365321c53221fcf889adbb833558e8fbd2f41f",
    "sp/grp/normal/field_att": "8d85594ae185fcefb707a1f6a9365321c53221fcf889adbb833558e8fbd2f41f",
    "sp/grp/normal/field_def": "8d85594ae185fcefb707a1f6a9365321c53221fcf889adbb833558e8fbd2f41f",
    "sp/grp/normal/fort_att": "e8a358cae3a870bde6bc4135020489e16a6f2c52f3979f1b09d8c5faef013604",
    "sp/grp/normal/fort_def": "e8a358cae3a870bde6bc4135020489e16a6f2c52f3979f1b09d8c5faef013604",
    "sp/grp/normal/naval": "a1f62b3506985b30206072dc93f3cac01e1f8e6cdc22103f093b159a869fd832",
    "sp/grp/normal/none": "3c37c02f9bd34770e6d3febff74cbfca499db74e4f1fb6155e8c2502db9e2cd6",
    "sp/grp/normal/settlement": "7a594781e95b0c25cef80054201aa4658274d71cb3bc3b687b3428b341f37853",
    "sp/grp/normal/siege": "948351758cefec7c48656d339d8e7a5788af554fa2eeb8f71e2fe0416664a5f4",
    "sp/grp/normal/siege_att": "29c5a47c1d231dc18f5f29adafb457ea8c95a468578d3b98c9a3b1f41e078000",
    "sp/grp/normal/siege_def": "1ad00e5bcb6e532169d9dcd1c0ac60c2c4d8cc4283207dcb7090e78188f98afc",
    "sp/grp/normal/village": "7a594781e95b0c25cef80054201aa4658274d71cb3bc3b687b3428b341f37853",
    "sp/nogrp/bogus/ambush": "ec6cae587d124759b15650da820c0305fee671d26c4f910e5f289a7376b7f75e",
    "sp/nogrp/bogus/empty": "5b3482a56aded2aa01d4792f686933f29ca90602b9c3746ab5a86b62e48464ba",
    "sp/nogrp/bogus/field": "1fc6e2978c062d695a715b6768de6ca4a0aa167c59c8d90f7ec89e6dc3261d7c",
    "sp/nogrp/bogus/field_att": "1fc6e2978c062d695a715b6768de6ca4a0aa167c59c8d90f7ec89e6dc3261d7c",
    "sp/nogrp/bogus/field_def": "1fc6e2978c062d695a715b6768de6ca4a0aa167c59c8d90f7ec89e6dc3261d7c",
    "sp/nogrp/bogus/fort_att": "e8a358cae3a870bde6bc4135020489e16a6f2c52f3979f1b09d8c5faef013604",
    "sp/nogrp/bogus/fort_def": "e8a358cae3a870bde6bc4135020489e16a6f2c52f3979f1b09d8c5faef013604",
    "sp/nogrp/bogus/naval": "a1f62b3506985b30206072dc93f3cac01e1f8e6cdc22103f093b159a869fd832",
    "sp/nogrp/bogus/none": "5b3482a56aded2aa01d4792f686933f29ca90602b9c3746ab5a86b62e48464ba",
    "sp/nogrp/bogus/settlement": "7a594781e95b0c25cef80054201aa4658274d71cb3bc3b687b3428b341f37853",
    "sp/nogrp/bogus/siege": "948351758cefec7c48656d339d8e7a5788af554fa2eeb8f71e2fe0416664a5f4",
    "sp/nogrp/bogus/siege_att": "29c5a47c1d231dc18f5f29adafb457ea8c95a468578d3b98c9a3b1f41e078000",
    "sp/nogrp/bogus/siege_def": "1ad00e5bcb6e532169d9dcd1c0ac60c2c4d8cc4283207dcb7090e78188f98afc",
    "sp/nogrp/bogus/village": "7a594781e95b0c25cef80054201aa4658274d71cb3bc3b687b3428b341f37853",
    "sp/nogrp/easy/ambush": "ec6cae587d124759b15650da820c0305fee671d26c4f910e5f289a7376b7f75e",
    "sp/nogrp/easy/empty": "5b3482a56aded2aa01d4792f686933f29ca90602b9c3746ab5a86b62e48464ba",
    "sp/nogrp/easy/field": "1fc6e2978c062d695a715b6768de6ca4a0aa167c59c8d90f7ec89e6dc3261d7c",
    "sp/nogrp/easy/field_att": "1fc6e2978c062d695a715b6768de6ca4a0aa167c59c8d90f7ec89e6dc3261d7c",
    "sp/nogrp/easy/field_def": "1fc6e2978c062d695a715b6768de6ca4a0aa167c59c8d90f7ec89e6dc3261d7c",
    "sp/nogrp/easy/fort_att": "e8a358cae3a870bde6bc4135020489e16a6f2c52f3979f1b09d8c5faef013604",
    "sp/nogrp/easy/fort_def": "e8a358cae3a870bde6bc4135020489e16a6f2c52f3979f1b09d8c5faef013604",
    "sp/nogrp/easy/naval": "a1f62b3506985b30206072dc93f3cac01e1f8e6cdc22103f093b159a869fd832",
    "sp/nogrp/easy/none": "5b3482a56aded2aa01d4792f686933f29ca90602b9c3746ab5a86b62e48464ba",
    "sp/nogrp/easy/settlement": "7a594781e95b0c25cef80054201aa4658274d71cb3bc3b687b3428b341f37853",
    "sp/nogrp/easy/siege": "948351758cefec7c48656d339d8e7a5788af554fa2eeb8f71e2fe0416664a5f4",
    "sp/nogrp/easy/siege_att": "29c5a47c1d231dc18f5f29adafb457ea8c95a468578d3b98c9a3b1f41e078000",
    "sp/nogrp/easy/siege_def": "1ad00e5bcb6e532169d9dcd1c0ac60c2c4d8cc4283207dcb7090e78188f98afc",
    "sp/nogrp/easy/village": "7a594781e95b0c25cef80054201aa4658274d71cb3bc3b687b3428b341f37853",
    "sp/nogrp/hard/ambush": "0fba6b079901f1b541aaa2a2e18b25c9182aa7c6999933c9fadae2d3bf69ab4b",
    "sp/nogrp/hard/empty": "195724ca60f6013950ad0d3f3aff9bfb8ef7656b285c00065f3aba86774861ec",
    "sp/nogrp/hard/field": "abc1df2ec8192e4efe6673d8b1f79db8e815ea39cfc5049f9b02805af0d1bb4c",
    "sp/nogrp/hard/field_att": "abc1df2ec8192e4efe6673d8b1f79db8e815ea39cfc5049f9b02805af0d1bb4c",
    "sp/nogrp/hard/field_def": "abc1df2ec8192e4efe6673d8b1f79db8e815ea39cfc5049f9b02805af0d1bb4c",
    "sp/nogrp/hard/fort_att": "36d9804d05b9f49d93d1fd287b4f48914b1f81c109c5b45a7ce5b32b67f3df01",
    "sp/nogrp/hard/fort_def": "36d9804d05b9f49d93d1fd287b4f48914b1f81c109c5b45a7ce5b32b67f3df01",
    "sp/nogrp/hard/naval": "2b95a16bb958c6a84429982045d30f05651f4d1d9fd668dd476ec3e5f982ee87",
    "sp/nogrp/hard/none": "195724ca60f6013950ad0d3f3aff9bfb8ef7656b285c00065f3aba86774861ec",
    "sp/nogrp/hard/settlement": "829497cf078b8eb9ec140b12e7cf350846a3c073958eef91db24425c2fe5e9b2",
    "sp/nogrp/hard/siege": "62a5f6bdac1602da8585d3fef4d822e80dc6f416ac451e3caf20a29b9c109ef7",
    "sp/nogrp/hard/siege_att": "d4a19ed172c460ed458b3f6c9af576483d94f942d67ad9253b8551f3496d21c3",
    "sp/nogrp/hard/siege_def": "f7e1a7f0db2838dd2b3e1320e62a9c03f718b92f3c5c4df9bbfaf4e127bf242a",
    "sp/nogrp/hard/village": "829497cf078b8eb9ec140b12e7cf350846a3c073958eef91db24425c2fe5e9b2",
    "sp/nogrp/normal/ambush": "ec6cae587d124759b15650da820c0305fee671d26c4f910e5f289a7376b7f75e",
    "sp/nogrp/normal/empty": "5b3482a56aded2aa01d4792f686933f29ca90602b9c3746ab5a86b62e48464ba",
    "sp/nogrp/normal/field": "1fc6e2978c062d695a715b6768de6ca4a0aa167c59c8d90f7ec89e6dc3261d7c",
    "sp/nogrp/normal/field_att": "1fc6e2978c062d695a715b6768de6ca4a0aa167c59c8d90f7ec89e6dc3261d7c",
    "sp/nogrp/normal/field_def": "1fc6e2978c062d695a715b6768de6ca4a0aa167c59c8d90f7ec89e6dc3261d7c",
    "sp/nogrp/normal/fort_att": "e8a358cae3a870bde6bc4135020489e16a6f2c52f3979f1b09d8c5faef013604",
    "sp/nogrp/normal/fort_def": "e8a358cae3a870bde6bc4135020489e16a6f2c52f3979f1b09d8c5faef013604",
    "sp/nogrp/normal/naval": "a1f62b3506985b30206072dc93f3cac01e1f8e6cdc22103f093b159a869fd832",
    "sp/nogrp/normal/none": "5b3482a56aded2aa01d4792f686933f29ca90602b9c3746ab5a86b62e48464ba",
    "sp/nogrp/normal/settlement": "7a594781e95b0c25cef80054201aa4658274d71cb3bc3b687b3428b341f37853",
    "sp/nogrp/normal/siege": "948351758cefec7c48656d339d8e7a5788af554fa2eeb8f71e2fe0416664a5f4",
    "sp/nogrp/normal/siege_att": "29c5a47c1d231dc18f5f29adafb457ea8c95a468578d3b98c9a3b1f41e078000",
    "sp/nogrp/normal/siege_def": "1ad00e5bcb6e532169d9dcd1c0ac60c2c4d8cc4283207dcb7090e78188f98afc",
    "sp/nogrp/normal/village": "7a594781e95b0c25cef80054201aa4658274d71cb3bc3b687b3428b341f37853",
}


fails = []


def check(name, ok, info=""):
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  " + str(info)))
    if not ok:
        fails.append(name)


def bad_keys(texts, expect):
    return [k for k in sorted(texts) if hashlib.sha256(texts[k].encode("utf-8")).hexdigest() != expect.get(k)] \
        + [k for k in expect if k not in texts]


if __name__ == "__main__":
    import re
    import sys

    import twai_promptnum as PN
    # 1. snapshot with only the prompt modules loaded (twai_tactics not loaded yet: the placeholders use the fallback text)
    loaded_before = "twai_tactics" in sys.modules
    texts = build_all()
    check("1 all %d system prompts (levels x battle kinds x group prompt on and off, CLI builders) are byte identical to the "
          "prompts before P3" % len(EXPECT), not bad_keys(texts, EXPECT) and not loaded_before, bad_keys(texts, EXPECT)[:3])
    # 2. the same with twai_tactics loaded (as in a battle: the placeholders take the live constants; SN3b notes differ by state)
    import twai_tactics as T
    texts = build_all()
    check("2 the same with twai_tactics loaded (live constants), byte identical to the prompts before P3 in that state",
          not bad_keys(texts, EXPECT_T), bad_keys(texts, EXPECT_T)[:3])
    # 3. the registry
    pat = re.compile(r"\{\{([A-Z0-9_]+)\}\}")
    used = {}
    for f in sorted(os.listdir(HERE)):
        if f.endswith(".md"):
            with open(os.path.join(HERE, f), encoding="utf-8") as fh:
                for n in pat.findall(fh.read()):
                    used.setdefault(n, []).append(f)
    check("3 every placeholder in a prompt file is in the registry, every registry name is used in a prompt file",
          set(used) == set(PN.REG), (set(used) ^ set(PN.REG)))
    badreg = []
    for n, (mod, attr, old) in PN.REG.items():
        m = __import__(mod)
        v = getattr(m, attr, None)
        if not isinstance(v, (int, float)) or "%g" % float(v) != old:
            badreg.append((n, v, old))
    check("4 each registry constant exists and its value written as %%g equals the pre-P3 text kept as the fallback (%d names)"
          % len(PN.REG), not badreg, badreg)
    check("5 no built prompt keeps a {{NAME}} placeholder", not [k for k, v in texts.items() if pat.search(v)])
    # 6. a retuned constant reaches the prompt
    saved = (T.DIRECTIVE_CALM_S, T.SIEGE_WALL_HEIGHT_M)
    T.DIRECTIVE_CALM_S, T.SIEGE_WALL_HEIGHT_M = 15, 9.5
    try:
        field = SP.build_system_prompt("normal", {"kind": "field"}, HERE)[0]
        siege = SP.build_system_prompt("normal", {"kind": "siege", "ai": "defender"}, HERE)[0]
    finally:
        T.DIRECTIVE_CALM_S, T.SIEGE_WALL_HEIGHT_M = saved
    check("6 a retuned DIRECTIVE_CALM_S and SIEGE_WALL_HEIGHT_M show in the built prompts",
          "less than 15 s ago" in field and "when the 15 s are over" in field and "at least 9.5 m higher" in siege)
    # 7. fill itself
    class Bad:
        pass
    keep = T.DIRECTIVE_CALM_S
    T.DIRECTIVE_CALM_S = Bad()
    try:
        r = PN.fill("a {{DIRECTIVE_CALM_S}} b {{NO_SUCH_NAME}} c {x} {{lower}}")
    finally:
        T.DIRECTIVE_CALM_S = keep
    check("7 fill: an unreadable constant gives the old text, an unknown name stays, other braces stay",
          r == "a 12 b {{NO_SUCH_NAME}} c {x} {{lower}}", r)
    check("8 fill writes 12, 1.3, 8, 0.8 as %g (no .0)", PN.fill("{{DIRECTIVE_CALM_S}} {{CH1_ARMY_R}} {{SIEGE_WALL_HEIGHT_M}} {{DEFEND_AT}}") == "12 1.3 8 0.8")
    if fails:
        print("RESULT p3prompt: %d FAILED" % len(fails))
        raise SystemExit(len(fails))
    print("RESULT p3prompt: OK (0 errors)")
