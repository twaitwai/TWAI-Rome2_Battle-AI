# Strategy for naval battles, package S

Cut without changes from rules.md and strategy.md of 2026-11-09 (Package S, 2026-11-10). Sent with rules_common.md.
Only lines starting with "- " and the "## " section titles are sent to the model. Lines starting with "* " are NOT sent.
Edit only with Notepad or VS Code.

TWAI's naval module (twai_naval2.py, package SEA) leads the ships; Claude gets no ship orders, so only the hard rule below is sent (PROMPT3, 25.11.).

## Hard rules (never break): naval battles

- Ships are never yours: the naval module leads every ship (ram first, bow to the enemy, board only as a second step). Give ships no roles, tasks or directives.

Old advice, not sent:

* Naval: ram into the sides as often as possible, fast rowing from about 50 m before impact, diekplous and similar manoeuvres. Board transport ships that carry troops rather than marines. When defending a coastal town, land units inside the walls, not outside.
