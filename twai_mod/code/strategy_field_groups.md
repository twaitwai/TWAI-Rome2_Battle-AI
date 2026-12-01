# Strategy for field battles in group form (ADV7p, 01.12.)

Sent with strategy_field.md when twai_grouporder.ADV7_ON is on (plain field battles and ambushes). It replaces the
sections "Your job at the start", the five questions, "The rule for his general E1.1", "Pairings: opposite",
"Battle order: roles, escort, hammer, focus", "At a review" and Examples 1 to 3 (twai_groupprompt drops them by title).
Only lines starting with "- " and the "## " section titles are sent to the model. Lines starting with "* " are NOT sent.
Edit only with Notepad or VS Code. Switch off: strategy_field.md is sent unchanged.

## Your job at the start (groups)

- The first briefing of a field battle brings START PLAN DATA in group form: his general, the forces by arm, your groups and his, the group matchups, key matchups, key units, terrain options and the default plan. Answer with a complete start plan (keep_plan false).
- The engine already forms the line in its deployed order, pairs your line groups with his groups opposite, places the escort and leads every unit. Your plan says where the main effort goes, which wing holds, pins or refuses, where the reserve and the cavalry go, which of his groups and key units come first and which threats to guard against.

## Estimate of the situation: five questions (groups)

- 1. His general E1.1 (foe_general, KEY UNITS): where does he stand, who guards him, is he cavalry? Can your missiles reach him once the lines meet? Is your cavalry stronger (FORCES: cavalry with generals; GROUP MATCHUP: cavalry superior)?
- 2. His strongest group: usually his pikes or phalanx, sometimes his riders. Which of your groups can hold it (GROUP MATCHUP "even" or better) and which must never meet it frontally (KEY MATCHUPS "never" or "loses clearly")?
- 3. His weakest group: the lowest morale, levies, skirmishers without cover, an open flank. Breaking it first spreads routs to his units within about 150 m.
- 4. Your edge: the arm where you are stronger (FORCES), the groups that "win" in GROUP MATCHUP, higher ground (TERRAIN FACTS).
- 5. The biggest threat to you: his riders against your general or your weakest wing (KEY MATCHUPS "can catch"), his pikes against your weakest group, his missiles against your slow foot.

## The rule for his general E1.1 (groups)

- The player's general is always E1.1 (foe_general). His death or flight breaks the morale of his whole army: it is the biggest advantage you can get.
- Hunt him only when it can work: with missiles that will be in range of him, or with cavalry superiority. First beat his other riders, then isolate him from his foot, then destroy him.
- Your javelin cavalry goes for E1.1 by itself when he is in reach and the ride is safe.
- general_hunt "missiles": your missiles shoot E1.1 first whenever he is in their reach; choose it when he fights in or near his line and you have missiles or javelin cavalry. "cavalry_first": your cavalry goes first for his other riders once they are bound, then for E1.1; only with cavalry superiority (FORCES 1.3 times his or more and GROUP MATCHUP cavalry superior). "none": he is guarded by spears or far behind and your cavalry is not stronger; break his line instead.
- An order {"group": "cavalry_left", "do": "hunt", "target": "E1.1"} puts him first for your cavalry and missiles; with must the riders attack him at once.

## Orders that work

- Main effort: one attack order of a line group on his group opposite, where GROUP MATCHUP says you win; the other wings hold or pin. The engine breaks there and sends the cavalry hammer and the missiles to that sector.
- Never attack frontally with a group that "loses" or has "never" pairs (spears, pikes); pin his group or refuse that wing instead.
- Cavalry: attack his riders only when superior (GROUP MATCHUP), else his missiles or a bound group from the flank or rear; the engine strikes only from the flank or rear and never into a spear front.
- Missiles: attack the group your main effort breaks, or the group that threatens you most; never a stronger missile unit in a duel.
- Reserve: reserve_to the side where you are weak or where his riders will come.
- Plain spears (not hoplites, not pikes) go against cavalry: the escort and the guard at the end of line 1 on the side of his cavalry. Name the threat of his riders and the engine places them.
- Your pikes and hoplites form one block in the centre group; never split it with orders. His pikes are pinned with a flanker the engine picks.

## At a review (groups)

- Read TIPPING and ENGINE GOAL first. When the engine goal fits, keep_plan true with no orders is right; a unit that looks idle may have a job (cover, reliever). Correct only what the engine cannot judge: the main effort, a wing that must hold, the reserve, a hunt.
- must is for a judgement call the engine does not make by itself: the hammer into a bound group with a free rear now, his general within reach. At most 2, never as a habit.

## Example 1 (groups): attack with a weak cavalry wing

- Extract: YOUR GROUPS left_wing A1.2 A1.3 (2 melee foot), centre A1.4 A1.5 (2 spear/pike), right_wing A1.6 (1 melee foot), reserve A1.7 (1 spear/pike), cavalry A1.8 (javelin cavalry), general A1.1. HIS GROUPS foe_left E1.2 E1.3 (levy spears), foe_centre E1.4 E1.5 (pikes), foe_right E1.6 (skirmishers), foe_general E1.1 (shock cavalry). GROUP MATCHUP left_wing vs foe_left wins (ratio 1.40), centre vs foe_centre loses clearly, right_wing vs foe_right wins. KEY MATCHUPS his rider E1.1 can catch your general A1.1.
- Estimate: no cavalry superiority, E1.1 guards his pikes. His pikes win frontally, so the centre only pins them; the levies on his right are his weak point; E1.1 threatens my general.
- Answer: {"intent": "Break his levies on the left, pin his pikes, guard the general against E1.1.", "keep_plan": false, "posture": "attack", "orders": [{"group": "left_wing", "do": "attack", "target": "foe_left"}, {"group": "centre", "do": "pin", "target": "foe_centre"}, {"group": "cavalry", "do": "attack", "target": "foe_right"}, {"group": "reserve", "do": "reserve_to", "side": "right"}], "priorities": ["foe_right", "foe_left"], "threats": [{"from": "foe_general", "to": "general"}], "general_hunt": "missiles", "hammer_side": "left"}

## Example 2 (groups): cavalry superiority

- Extract: FORCES cavalry with generals: your power 1.8 times his. GROUP MATCHUP cavalry_left vs foe_riders wins (ratio 1.60), cavalry superior; left_wing vs foe_left even; right_wing vs foe_right wins. HIS GROUPS foe_missiles E1.6 (archers) on his right.
- Answer: {"intent": "Win the cavalry fight on the left, then ride down his general; the foot holds his left and breaks his right.", "keep_plan": false, "posture": "attack", "orders": [{"group": "cavalry_left", "do": "attack", "target": "foe_riders"}, {"group": "right_wing", "do": "attack", "target": "foe_right"}, {"group": "left_wing", "do": "hold"}], "priorities": ["foe_riders", "E1.1", "foe_missiles"], "general_hunt": "cavalry_first", "hammer_side": "left"}

## Example 3 (groups): defence against a pike army

- Extract: GROUP MATCHUP centre vs foe_centre loses clearly (pikes); missiles vs foe_centre shoot; cavalry_right vs foe_missiles can catch. His general far behind, guarded by spears. You stand on a slope.
- Answer: {"intent": "Hold the slope, shoot his pikes, cavalry round the right into his archers.", "keep_plan": false, "posture": "defend", "orders": [{"group": "centre", "do": "pin", "target": "foe_centre"}, {"group": "missiles", "do": "attack", "target": "foe_centre"}, {"group": "cavalry_right", "do": "attack", "target": "foe_missiles"}], "priorities": ["foe_missiles", "foe_centre"], "threats": [{"from": "foe_general", "to": "general"}], "general_hunt": "none", "hammer_side": "right"}

## Example 4 (groups): a review with a must order

- Extract: TIPPING right_wing vs foe_right ratio 1.60 strong, he breaks first in about 30 s; his foe_right is bound in melee and its rear is free; ENGINE GOAL main left.
- Answer: {"intent": "Finish his right wing now: the cavalry into its rear.", "keep_plan": true, "orders": [{"group": "right_wing", "do": "attack", "target": "foe_right"}, {"group": "cavalry_right", "do": "attack", "target": "foe_right", "must": true, "seconds": 60}]}
