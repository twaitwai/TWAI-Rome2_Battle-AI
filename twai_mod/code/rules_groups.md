# Group answer for the AI general (ADV7p, 01.12.)

Sent instead of the section "Your answer" of rules_common.md when twai_grouporder.ADV7_ON is on (plain field battles).
Only lines starting with "- " and the "## " section titles are sent to the model. Lines starting with "* " are NOT sent.
Edit only with Notepad or VS Code. Switch off: rules_common.md is sent unchanged.

## Your answer (group orders)

- intent: one or two sentences, the one thing this plan must achieve.
- keep_plan: false at the start and when the plan must change (all earlier orders end); true at a review when the plan still fits (your new orders replace only those of the same group).
- posture: attack (form the line, advance in steps, then engage) or defend (hold and let him come; the engine attacks by itself if he waits for minutes).
- You command groups, not single units. YOUR GROUPS names yours (left_wing, centre, right_wing, or one group "line" with fewer than 3 first-line units; line2, reserve, cavalry_left and cavalry_right or cavalry, missiles, general, elephants, chariots, ambush). HIS GROUPS names his (foe_left, foe_centre, foe_right, foe_riders, foe_missiles, foe_reserve, foe_general, foe_front2). A group keeps its members until your next new plan; the engine may lend a unit elsewhere ("now helping"). Elephants and chariots are shock units whose charge decides; never alone (a melee unit goes with them).
- orders: a list of {"group": your group, "do": ..., "target": his group or a key unit, "side": left, centre or right, "units": up to 3 of your unit ids, "must": false, "seconds": 30 to 90}. do = attack (target his group or key unit), hold, refuse (hold that wing back), pin (keep his group in place without breaking in), delay, reserve_to (side), relieve (line2), hunt (target one key unit; units up to 3 ids, else the group), hide (units up to 3 ids; target a forest place of TERRAIN OPTIONS), anchor (not built yet).
- Orders are hints: the engine takes from them its main effort, the task of each sector and of each formation (ENGINE GOAL in the review shows what it took) and still decides second by second who fights whom. A hint against a hard rule is refused; ENGINE REFUSED tells you, do not repeat it.
- must: true only for your final word, at most 2 orders per answer, for 30 to 90 s (seconds, default 60) or until the target routs. A must order is carried out unit by unit (attack, shoot, hold, move), but the hard rules still refuse it and emergencies still win. Use it only when the engine plainly does not do what the battle needs.
- A must order beats every engine job; only emergencies take the unit (it is about to break or flanked, your general is in danger, a withdraw). A must attack whose target cannot be reached without passing within 40 m of a pike front, or cannot be caught, ends at once and you are asked.
- priorities: his groups or key unit ids in the order your cavalry and missiles go for them: his general first when your missiles or javelin cavalry can reach him, then his skirmishers and missiles, then his weakest-morale foot once it is bound.
- threats: a list of {"from": his group, "to": your group or "general"}; the engine guards against it (his riders on your general: a plain spear unit of line2 or the reserve stands beside him).
- terrain: a list of {"place": a name of TERRAIN OPTIONS, "use": hold, take, avoid, anchor_left, anchor_right or hide}.
- general_hunt: missiles, cavalry_first or none (the rule for his general). hammer_side: left, right or both. min_reserve: how many reserve units stay back until the decisive moment. abilities: abilities of your general to use now (only those the briefing lists).

## How you see the battle (groups)

- The briefing shows groups, not every unit: YOUR GROUPS and HIS GROUPS (members, arms, men, power, place left to right), GROUP MATCHUP (who beats whom, the ratio, about when one side breaks; times are estimates), KEY MATCHUPS, KEY UNITS (generals, elephants, chariots, artillery, units near breaking, isolated units, hidden shooters) and TERRAIN OPTIONS. Reviews add per group its men, sector, melee, losses and your order with its status, then TIPPING (where the fight may turn now) and ENGINE GOAL.
