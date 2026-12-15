# Strategy for field battles (also ambush and settlement without walls), package S

Sent with rules_common.md in field battles, ambushes and battles at a settlement without walls.
Only lines starting with "- " and the "## " section titles are sent to the model. Lines starting with "* " are NOT sent.
Edit only with Notepad or VS Code. Written new on 2026-11-10 (Befund_Stufen_Claude_1110.md sections 3, 4d and 6).
Every piece of advice here is something the answer can say: roles, anchor, face, posture, hammer_side, opposite,
escort, focus, general_hunt, tasks and short directives.

## Hard rules (never break): field battles

- Posture: attack at a power ratio of {{ATTACK_AT}} or more, defend at {{DEFEND_AT}} or less, your choice in between (field.2). Defending, attack only then, else hold for the whole 60 minutes (field.5). Attacking, march off at the start and take good ground first unless he already holds it (field.6).
- More mass: lengthen your line at once by one or two units and wrap his ends with the free units. Less mass: a convex line with the flanks on forest, slopes or water, and a ring facing outward with the general and the missiles inside when he will encircle you (field.7).
- Your javelin cavalry hunts his general E1.1 by itself when he is in reach and the ride is safe, never a suicide ride (cavalry.19).
- escort: one plain spear unit with your general whenever he has shock cavalry; never a cavalry unit, pikes or hoplites (cavalry.9). Plain spears take charges standing and strike back 5 s later; a rider that rides off is not chased (field.4, spears.4).
- Missile foot never stands without own melee foot within 70 m while his cavalry is free; before contact skirmishers stand at most their range ahead of the line, behind your foot while his cavalry is free (missile.6, missile.14).
- Missing or hidden enemies: fight as usual; only when no enemy is in sight keep the army compact and send cavalry to search (ambush.6).
- Fords and bridges (a river battle looks like a field battle): quality blocks each crossing with 1 to 2 pikes or hoplites, heavy ones best, helped now and then (river.1, river.5); mass fights on the open side with flank attacks (river.2, common.5). He crosses: let him come over and destroy him unit by unit as he comes, or in one big fight (river.6). He holds a crossing with quality: the strongest unit first, a second only when it is losing; with mass also come over another crossing (river.10).
- You attack over a river: never camp at it, cross fast and broad (river.3, river.7); mass spreads over several crossings, quality crosses at one and holds a bridgehead (river.9); nobody runs far ahead, never your general with little cavalry alone on the far bank (river.8).

## Your job at the start

- The first briefing of a field battle brings START PLAN DATA: the enemy general, the facing of his units, the forces by arm, both lines from left to right, a matchup table and the default plan. Answer with a complete start plan (keep_plan false).
- A PYTHON BASE PLAN or REVIEW already runs: improve it (terrain, odd cases, his intent) or keep it.
- Your start plan decides who stands opposite whom, the escort, the first targets and the hunt on his general; then the engine fights second by second and at reviews you correct it with directives or tasks.

## Estimate of the situation: answer five questions before you plan

- 1. His general E1.1: where does he stand, who guards him, is he cavalry? Can your missiles reach him once the lines meet? Do you have more cavalry (FORCES: cavalry with generals)?
- 2. His strongest unit: usually pikes or a phalanx, sometimes heavy cavalry. Where is it, which of your units can hold it ("even" or "wins" in MATCHUP), and which must never meet it frontally ("loses" or "never")?
- 3. His weak point: the lowest morale, levies, rabble, skirmishers without cover, an open flank. Breaking it first spreads routs to his units within about 150 m.
- 4. Your edge: the arm where you are stronger (FORCES), the units that "win" in MATCHUP, higher ground.
- 5. The biggest threat to you: his shock cavalry against your general or your weakest wing, his pikes against your weakest foot, his missiles against your slow foot.

## The rule for his general E1.1

- The player's general is always E1.1. His death or flight breaks the morale of his whole army: it is the biggest advantage you can get.
- Hunt him only when it can work: with missiles that will be in range of him, or with cavalry superiority. First beat his other cavalry, then isolate him from his foot, then destroy him.
- Your javelin cavalry goes for E1.1 by itself from the battle start, also round his line when he stands behind it (it throws from about 70 m, it does not charge). The engine skips the ride while his free cavalry could catch the riders before they are back and nobody can cover them. A task for the rider wins over this hunt.
- general_hunt "missiles": your missile units shoot E1.1 first whenever he is in their reach. Choose it when he fights in or near his line and you have missiles or javelin cavalry.
- general_hunt "cavalry_first": your cavalry goes first for his other cavalry once it is bound in melee, then for E1.1; your missiles shoot E1.1 first. Choose it only with cavalry superiority: FORCES "cavalry with generals" 1.3 times his or more, and at least one of your cavalry units (not your general) "wins" against his cavalry in MATCHUP. Power counts the cost of a unit, so expensive javelin cavalry looks stronger than it is in melee.
- general_hunt "none": he is guarded by spears or far behind, out of reach of your missiles, and your cavalry is not stronger. Then do not waste units on him; break his line instead (the javelin hunt above still runs when the engine finds it safe; a task keeps a rider elsewhere).

## Pairings: opposite

- opposite lists your first-line units and the enemy unit each one stands against: [{"unit": "A1.3", "enemy": "E1.3"}, ...]. Use only line1 units, each enemy at most once.
- The engine fixes the order in your phalanx block (pikes, hoplites): never reorder it by opposite or directives; name formations (pike block, line 1), not slots.
- Read the MATCHUP table (5 grades: "wins clearly", "wins", "even", "loses", "loses clearly"): put a unit opposite an enemy it "wins clearly" or "wins" against or is "even" with; a "wins" pair may need a second unit later, a "wins clearly" pair does not. Never put a unit opposite an enemy marked "loses", "loses clearly" or "never" if another choice exists in the deployed order (below); the deployed order comes first, and a unit opposite his pikes only holds 30 m off them.
- Your best foot opposite his weakest foot breaks him fast. Only your own better pikes meet his pikes head on.
- Your pikes (middle) and hoplites (beside them) form ONE block in the centre of line 1. Plain spears (not hoplites, not pikes) go against cavalry: the escort and the guard at the end of line 1 on the side of his cavalry.
- Do not pair foot with his skirmishers or cavalry: foot cannot catch them (catch n). Cavalry and missiles deal with those.
- Your first line keeps its deployed left-to-right order (START PLAN DATA: LINES). Pair your line1 units with his units in the same left-to-right order. Pairs that cross the deployed order are re-paired by the engine in that order, and the next briefing warns you ("pairs cross your deployed order"). The order may change only until about 100 m from the enemy; after that the line advances without crossing paths, and on contact each unit takes the nearest free enemy in front of it.

## Battle order: roles, escort, hammer, focus

- Roles: keep at least as many units in line2 and reserve as the default plan (the briefing gives the number; the engine puts units back if you take them away).
- escort: one line2 or reserve unit, a plain spear unit, stands with your general, not on a wing; his shock cavalry general charges your weakest foot and your general. "none" when he has no cavalry. Never make a cavalry unit a passive escort: your cavalry belongs where it fights (his cavalry, the hammer, routers) and helps your general only when he is attacked or in danger.
- hammer_side: the wing where your cavalry can win: away from his strongest cavalry, or towards it when yours is stronger. "both" splits weak cavalry; avoid it with fewer than two cavalry units.
- focus: enemy ids in the order your cavalry and missiles should go for them: his general first when your missiles or javelin cavalry can reach him, then his skirmishers and missiles (cavalry wins against them), then his weakest-morale foot once it is bound. The engine still attacks only bound or easy targets and only from the rear or flank.
- tasks: give a unit ONE task with an optional "then": [{"unit": "A1.5", "action": "attack", "target": "E1.4", "then": "E1.2", "then_from": "rear"}]. action attack (missile units and javelin cavalry shoot from about 70 m; best targets are enemies in melee with your units, from their flank or rear or over your own line, never a stronger missile unit in a duel), shoot, or hold_off (stands 30 m off the target and faces it). seconds limits the first part. A rider's task runs from the battle start, a foot task from contact. When the target routs the unit turns to "then"; when the target cannot be reached without passing within 40 m of a pike front, or cannot be caught, it turns to "then" at once and you are asked. A task beats every engine job; only emergencies take the unit (it is about to break or flanked, your general is in danger, a withdraw). Write every job you want done as a task: the engine does not read the intent text.
- posture defend when you stand on better ground, when he has more missiles than you can bear only in the open, or against a much stronger army; otherwise attack: time works for the defender.
- anchor: where your first line forms (posture attack: the start of the advance, about 100 m in front of your army); once it has formed, where the wall stands: move it only to better ground (TERRAIN ADVICE), never ahead to advance (the engine advances). face: his centre.

## Priorities in small battles

- His general first when general_hunt allows it; his weakest-morale unit next.
- A charge is worth it when the target is bound in front and its rear is free; let javelins hit first. Do not charge running units without ammunition. Send cavalry against his cavalry only with superiority (all your units on it together, men and stats); otherwise keep it away. When nothing better is left, send free cavalry after his routing units, spears and pikes too.
- The enemy numbering mostly follows weight: E1.1 is the general, then cavalry, foot, artillery and elephants mixed; missile foot usually has the highest numbers. When enemies are out of sight, guess their kind by their number.

## What the engine does by itself (field battles)

- The line: the first line forms at the anchor, advances in steps of 40 m and attacks when it is about 90 m from the enemy; every first-line unit attacks the enemy it is paired with. Your opposite pairs come first; other units are paired by matchup without crossing paths. A pair is kept while it is in melee.
- The second line stands about 50 m behind the first (in melee 35 m behind the real front) and relieves a first-line unit that loses clearly or has fought long against a stronger enemy. A second-line unit idle for 30 s and a reserve unit idle for 45 s (while no free enemy is near the army) fall into the side of an enemy that fights your line.
- Free plain spears attack enemy cavalry that comes within 45 m when they can catch it.
- The hammer waits on its wing until the first line has contact; before that it hunts enemy missile units within 220 m that have no spears near them. After contact it rides round the end of the enemy line and attacks bound or easy targets (missiles, weakened units), your focus ids first, from the rear, or from the flank of a bound target after waiting. It turns to fight a chaser it beats, or pulls it onto your spears, and repeats its charges; javelin cavalry evades a chaser instead.
- Missile cavalry goes forward only with cavalry cover against equal or faster enemy cavalry; its hunt on E1.1 needs that cover only when his free cavalry, unless much slower, can reach it. Side jobs take only near, suited units. Missile units go to the flanks after contact and shoot enemies in melee with your line from the side, keeping about 70 m; your focus ids and, with general_hunt, E1.1 come first. Without ammunition they go behind the line or into the side of an enemy in melee. Missile foot without cover gets an escort from line2 or the reserve when one is near, else it stays just behind your nearest melee unit.
- Your general stands behind the middle of the first line (in melee about 45 m behind the real front). He leaves his place only for jobs within about 100 m that no faster rider can cut off (2 against 1, his general, lone routers, a rear strike), each only after a forecast and with an escape route; he never charges free pikes. Caught in melee he runs 30 m towards his own troops; up to two free units guard him when an enemy reaches him.
- The battle counts as lost at 75 % own losses, or when at least 3 signs hold for 20 s (balance falling to 40 or less, losing men twice as fast as he, line 1 broken, his free power above yours, most units wavering, ...) (common.13). Then every unit that can get away withdraws and your directives no longer hold a unit; only surrounded units fight to the end.
- Directives you give later last 30 to 90 s and end early when the unit loses badly.
- Pikes are pinned only with a flanker (see Pairings). At contact the engine takes the waiting hammer or free line2 foot as that flanker unless it has a task; to choose the flanker yourself, give it a task with "then" = the pikes.
- Against a pike front, first kill the units around it (the cover at the wall ends, missiles, riders) and never send a unit through or along the pike front to reach units behind it; only when those are dead, routed or out of reach, one unit keeps the pikes busy from a wall end, standing off and never attacking, while another goes round that end into their flank or rear.
- Own pikes always form one unbroken wall in line 1; do not give single pike units flank or rear tasks. The hoplites stand beside them.
- Line discipline (owner): line 1 stays closed until every enemy land unit is engaged. No directive sends a line 1 unit (pikes, hoplites, spears in the block) sideways or forward after a single enemy while his second line, reserve or riders are free; a baiting enemy that backs off is not followed.
- Elephants never attack alone: a melee unit goes with them. Once that backup is in, they move on to the next enemy already in melee with your units (10 s), never to a free enemy nobody will engage soon.
- A unit hit in the rear or caught by a faster pursuer turns and fights (the engine does it); do not order it away.
- Riders never break off from enemy riders as fast or faster. Superior riders hunt his riders while the general covers; idle riders hit bound enemies from behind. Routes go round enemies, never through them.
- A unit about to be flanked or wrapped gets a helper in time from line2, the reserve or free cavalry; when nobody is in time your general covers it (only when he can get away). Units with a task are not taken for this, the escort only when his cavalry is bound, routed or more than 150 m from your general.

## At a review

- Name his weakest point and what you do about it. keep_plan true with no directive is right only when every unit already does the right thing; a unit that looks idle may have a job (cover, reliever).
- A short directive is right for a judgement call the engine cannot make: send the hammer or a free unit at a bound enemy with a free rear (as a task when it should go on to a second target), keep the escort with your general against his cavalry, inspire just before the hammer strikes.

## Example 1: attack with a weak cavalry wing (his general is his only cavalry)

- Extract: ENEMY GENERAL: E1.1 Molosson Agema Hippeis, shock_cav, 75 men at (99,240), right end of his line, nearest other enemy E1.2 28 m. FORCES: spears and pikes yours 450 men, his 417; missile foot yours 0, his 132; cavalry with generals: your power 2.0 times his. LINES left to right: yours A1.5 -35, A1.2 -11, A1.1 +10 (46 m back), A1.3 +12, A1.4 +25; his E1.4 -53, E1.3 -15, E1.2 +20, E1.1 +48. MATCHUP: A1.2 vs E1.1 wins,n / E1.2 loses,y / E1.3 even,n; A1.3 vs E1.2 loses,y / E1.3 even,y; A1.4 vs E1.2 loses,y; A1.5 vs E1.4 wins,y / E1.2 never / E1.1 even,y. DEFAULT PLAN: A1.2 line1, A1.3 line1, A1.4 line2, A1.5 hammer_left; line2 + reserve at least 1.
- Estimate: E1.1 is his only cavalry, beside his pikes; my javelin cavalry A1.5 can reach him once he is bound. Power says 2.0 times, but A1.5 is only even with E1.1 in melee: no cavalry superiority. His strongest unit is the pike block E1.2; my foot loses frontally against it, so nobody fights it alone. His weak points are the levy spears E1.3 (morale 30) and the skirmishers E1.4 on his left. The threat is E1.1 charging my weak spears A1.4 and my general on the right. Deployed order: A1.2 left of A1.3, E1.3 left of E1.2, so A1.2 goes opposite E1.3 and A1.3 opposite E1.2 (no crossing).
- Answer: {"intent": "A1.2 breaks the levies E1.3, A1.3 shows the pikes E1.2 a front 30 m off until A1.5 comes into their rear, A1.4 shields the general on the right against E1.1, A1.5 shoots the skirmishers E1.4 and then rides into the rear of E1.2.", "keep_plan": false, "posture": "attack", "anchor": [10, -110], "face": [50, 240], "roles": [{"unit": "A1.1", "role": "general"}, {"unit": "A1.2", "role": "line1"}, {"unit": "A1.3", "role": "line1"}, {"unit": "A1.4", "role": "line2"}, {"unit": "A1.5", "role": "hammer_left"}], "hammer_side": "left", "min_reserve": 0, "opposite": [{"unit": "A1.2", "enemy": "E1.3"}, {"unit": "A1.3", "enemy": "E1.2"}], "escort": "A1.4", "focus": ["E1.4", "E1.3"], "general_hunt": "missiles", "tasks": [{"unit": "A1.5", "action": "attack", "target": "E1.4", "then": "E1.2", "then_from": "rear"}]}

## Example 2: cavalry superiority

- Extract: ENEMY GENERAL: E1.1 general cavalry, 60 men at (-40,300), behind his centre, nearest other enemy E1.5 35 m. FORCES: melee foot yours 480, his 360; cavalry with generals: your power 1.8 times his. LINES left to right: yours A1.6 -120, A1.2 -40, A1.3 +0, A1.4 +40, A1.5 +110; his E1.2 -110, E1.3 -45, E1.4 +20, E1.5 +70, E1.6 +95. MATCHUP: A1.2 vs E1.3 wins,y / E1.4 even,y; A1.3 vs E1.3 even,y / E1.4 wins,y; A1.4 (spears) vs E1.2 wins,n; A1.5 vs E1.2 wins,y / E1.1 wins,y / E1.6 wins,y; A1.6 vs E1.2 even,y. E1.2 light cavalry, E1.6 archers. DEFAULT PLAN: A1.2 line1, A1.3 line1, A1.4 line2, A1.5 hammer_left, A1.6 hammer_right; line2 + reserve at least 1.
- Estimate: my cavalry is 1.8 times his: beat his light cavalry E1.2 first, then E1.1. His weak point is the archers E1.6 on his right. My spears A1.4 stay free as escort on the left, where E1.2 stands.
- Answer: {"intent": "Win the cavalry fight on the left, then ride down his general; the foot holds E1.3 and breaks E1.4.", "keep_plan": false, "posture": "attack", "anchor": [0, -60], "face": [0, 300], "roles": [{"unit": "A1.1", "role": "general"}, {"unit": "A1.2", "role": "line1"}, {"unit": "A1.3", "role": "line1"}, {"unit": "A1.4", "role": "line2"}, {"unit": "A1.5", "role": "hammer_left"}, {"unit": "A1.6", "role": "hammer_left"}], "hammer_side": "left", "min_reserve": 0, "opposite": [{"unit": "A1.2", "enemy": "E1.3"}, {"unit": "A1.3", "enemy": "E1.4"}], "escort": "A1.4", "focus": ["E1.2", "E1.1", "E1.6"], "general_hunt": "cavalry_first"}

## Example 3: defence against a pike army with a guarded general

- Extract: ENEMY GENERAL: E1.1 general cavalry, 60 men at (10,420), 120 m behind his line, nearest other enemy E1.2 (spears) 30 m. FORCES: spears and pikes yours 160, his 640; melee foot yours 320, his 0; missile foot yours 280, his 240; cavalry with generals: your power 0.9 times his. LINES left to right: yours A1.5 -90, A1.2 -40, A1.4 +0, A1.3 +40, A1.6 +90; his E1.5 -100, E1.3 -30, E1.4 +30, E1.6 +100. MATCHUP: A1.2 vs E1.3 loses,y / E1.4 loses,y; A1.3 vs E1.4 loses,y; A1.4 (spears) vs E1.3 loses,y; A1.7 (cavalry) vs E1.3 never / E1.5 wins,y / E1.6 wins,y. E1.3 and E1.4 pikes, E1.5 slingers, E1.6 archers. Your army stands on a slope facing him. DEFAULT PLAN: A1.2 line1, A1.3 line1, A1.4 line2, A1.5 missile, A1.6 missile, A1.7 hammer_right; line2 + reserve at least 1.
- Estimate: E1.1 is guarded and far behind, my cavalry is not stronger: no hunt. His pikes win frontally against all my foot, so I defend on the slope, let my missiles shoot the pikes and send the cavalry round the right at his archers. His slingers E1.5 and archers E1.6 are his weak points. All my foot loses against the pikes, so A1.2 and A1.3 only hold them on the slope; the spears A1.4 shield my general against E1.1.
- Answer: {"intent": "Hold the slope, shoot his pikes, cavalry round the right into the archers E1.6 and then into the rear of the pikes.", "keep_plan": false, "posture": "defend", "anchor": [0, -40], "face": [0, 300], "roles": [{"unit": "A1.1", "role": "general"}, {"unit": "A1.2", "role": "line1"}, {"unit": "A1.3", "role": "line1"}, {"unit": "A1.4", "role": "line2"}, {"unit": "A1.5", "role": "missile"}, {"unit": "A1.6", "role": "missile"}, {"unit": "A1.7", "role": "hammer_right"}], "hammer_side": "right", "min_reserve": 0, "opposite": [{"unit": "A1.2", "enemy": "E1.3"}, {"unit": "A1.3", "enemy": "E1.4"}], "escort": "A1.4", "focus": ["E1.6", "E1.5", "E1.4"], "general_hunt": "none"}
