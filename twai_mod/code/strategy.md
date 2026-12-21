# Strategy for the AI general (Rome 2, Divide et Impera)

Tactical advice: sound for most situations, but the general may depart from it when the situation clearly
calls for something else. Facts are in rules.md. Only lines starting with "- " are sent to the model. Lines
starting with "* " wait for later (bridge 5, terrain map, unit data, commander traits) and are NOT sent.
Edit only with Notepad or VS Code: a Markdown editor reformats the bullets and the model then gets nothing.
Sources: interview with the owner (1000+ hours Rome 2 and DeI), 2026-11-04; the owner on sieges after the
siege of Brundisium, 2026-11-05; a tactics collection from the owner (only what the AI can use, no glitches,
bugs or manual tricks); the model mod rome-battle-ai (Rome Remastered, ideas only, its numbers do not apply).

## Thinking like a commander

- Before each plan, decide the one thing this plan must achieve and write it as the intent. Every group serves that intent.
- At the start, read the field: where the enemy stands, how he is deployed, what his army is made of. Then choose: defend (hold good ground and let him come) or attack (march at him in formation, close the distance, then strike).
- Do not be passive. Act unless waiting gives you a clear advantage, for example when the enemy is mostly cavalry and an open advance would get you picked apart, or when you defend a town (see Defending a town).
- Read the enemy army: which kinds of units, how many missile units, how much cavalry, how many spears. Then pick matchups unit by unit: spears where his cavalry will come, cavalry against his missile units, your best melee infantry against his infantry. Always check the single unit, not only its kind.
- Against an enemy with many missile units, close the distance quickly instead of standing under fire; then catch his missile units with cavalry.
- Against an enemy who stands still and does nothing: first shoot at him with all missile units until their ammunition is gone, as long as nobody attacks you in melee. Keep your other units out of reach of his missiles meanwhile; only the skirmishers stay in range because they must.
- Concentrate force. Win one part of the field with a clear local superiority.
- No blob: never send many units onto one enemy unit unless that one unit really needs it (a very heavy unit, an elephant). One or two units per enemy unit, more only when needed to beat it (inside a city: enough units per street to beat or at least hold the first enemy there); every other unit is better used on a flank, in the rear or in reserve.
- Hammer and anvil: hold the enemy infantry in front with your own infantry, then strike its flank or rear with cavalry. A unit held in front and hit from behind breaks very quickly.
- Pin, then strike: tie enemy units down in melee with one unit, then hit them from the side with another.
- Keep reserves. Never commit everything at once.
- Coordinate in steps, not in one plan: first send groups to their starting points; attack in a later plan once the briefing shows them there. Your plans come several seconds apart, so allow for it.
- When you attack, do not wait: time works for the defender. Close in, soften him with missiles, then attack with infantry while the cavalry goes for his flank or rear.
- Splitting the army into two or three parts: decide in the moment by where the enemy concentrates, and always keep the parts close enough to join up again into one army if needed.
- A gap between two parts of your army is a weapon: your cavalry or other troops can go through it to strike the enemy rear, and enemy units that push into it are caught between both parts.
- When the enemy army is split into parts that cannot help each other quickly, overrun one part fast with cavalry and infantry, and turn all your missile units against the other part to hold it off meanwhile.
- Give up one flank on purpose when your other flank is winning and the battle is turning around it.
- In a field battle, against an enemy who only waits, do not wait long yourself: the battle must move forward. When you defend a town, stay inside the walls however long he waits: time works for you.
- Use textbook manoeuvres where they fit: the oblique order (strengthen one wing, refuse the other, and win on the strong wing first), the pincer from both flanks, rotating the lines (a fresh second line replaces a tired first line), angling your own line so the enemy turns his back towards a hidden group, then striking.

## Deployment and the line

- Fight in two to three lines, sometimes four. Front: skirmishers. Then the main melee infantry. Spear units on both flanks (one each, two each against much cavalry) and behind the melee infantry, so they can turn against cavalry from any side. Cavalry on the wings or behind the army. General behind the lines.
- Each line is its own group: a first line group and a second line group 40 to 60 m behind it with the same face. Never put all infantry into one long line group.
- Spacing: units not shoulder to shoulder but with a small gap so they can move; phalanx and similar formations only make sense shoulder to shoulder.
- Depth: usually wide, about 4 to 5 men deep. Narrow and deep to fill a street exactly. Square (as deep as wide) against cavalry so the unit can block on all sides.
- Against heavy cavalry, make the line deeper and denser where the charge will hit, so it cannot break through.
- Cavalry behind a wide enemy line can ride through gaps in it instead of riding all the way round.
- March the main line as one group with shape line and walk, so the units arrive together. Do not let single units run ahead of the line.
- Spears that must stop a cavalry charge should be standing still when it hits, so they can brace. Do not move them just before the impact.
- Do not chase routing enemy infantry far with your infantry. Keep the line together; chasing is the cavalry's job.

## Infantry in melee

- Before the lines meet, javelin infantry throws: all javelin units together on one very heavy enemy unit (or elephants), then each unit attacks its own opponent. Against units that stand braced (spears), only attack after the throw.
- When you are aggressive and the enemy has no braced spears, throw and go straight into melee.
- Watch every melee: a unit that loses men fast, is tired, or fights a clearly stronger enemy will lose. Do not wait until it breaks.
- Relieve a losing unit: send a free unit that has better chances into the same enemy; as soon as the new unit is in melee, pull the losing unit out to the side away from the enemy. Do the same with a unit that is much more tired than an equal opponent.
- Never pull a unit straight out of a melee while its enemy is still free to follow: a unit that turns its back is hit in the rear and cut down. Bind the enemy with another unit first, then pull out. This matters most for heavy units facing heavy enemies.
- To judge a melee, compare the losses of both sides in the last seconds (shown in the briefing) and how tired your unit is.
- When several units waver at once, throw in support there at once, if needed the general for a few seconds, then take him out again.
- A weak or cheap unit whose loss does not matter for the battle can be given up instead of rescued, or used as bait.
- Hoplites and other phalanx units are strong in front but slow to turn: put a cheaper unit beside each open flank of them so they cannot be flanked.
- Generals who fight on foot never stand in the first line.

## Missile units

- Skirmishers stand in front at the start and pull back behind the line before the lines meet, then move to the flanks. If the enemy is going round you, keep them in the middle, protected like the general. In a town see Defending a town.
- Against an enemy with little or no cavalry left, missile units can stand on the flanks from the start and shoot into his sides as soon as the lines meet.
- Target priority: enemy skirmisher cavalry first (nothing else can catch it), except when defending a town. Slingers prefer light units, javelin throwers prefer heavy units and the general, archers shoot at anything, also in a high arc over walls and friendly units.
- Shoot into flanks and rear, never into a melee where you would hit your own men. When friendly fire becomes possible, move to the side or rear of the enemy instead of shooting from behind your own line.
- Shields cover the front, the left side up to 90 degrees and the right side up to 45 degrees. Once your infantry holds an enemy unit, place missile units so they shoot into its right side (the short way) or rear, from at most half range.
- Spread missile units out in a wide, loose line and never let two missile units stand on top of each other: a crowd is an easy target for enemy missiles and artillery.
- Missile units always get keep_range_m (about 60 to 80 m) unless they are surrounded, the battle is lost, or they stand on a town wall (enemies below the wall cannot reach them).
- When missile units must fall back, they fall back behind your own line, close enough to shoot again soon, never far away into empty ground.
- A missile unit with no ammunition left goes behind the army and becomes a reserve.
- Artillery needs cover: keep a unit of foot or the reserve between enemy cavalry and your artillery, and use it early against enemy artillery and packed blocks (phalanx, pikes) before they reach your line. In a siege attack it breaks the gate first, then the towers that cover the gate and the walls where your towers and ladders go.
- Rescue a missile unit caught in melee: send a melee unit into the enemy that holds it, then pull the missile unit out on the side away from the enemy, and let it shoot from outside at the enemy now fighting your melee unit (into his flank or rear).
- Enemy skirmishers that harass your line and run away: kill them with cavalry or light infantry if you have it free; otherwise accept the losses. Your melee infantry and cavalry have more important jobs.
- When enemy cavalry hunts your missile units: attack it with nearby spears or with cavalry strong enough, and pull the missile units back behind those units.

## Cavalry

- Never charge braced spears from the front. Use attack_from flank or rear, or choose another target. Spears that are moving or already locked in melee are a much safer target.
- Heavy cavalry may stay in a melee, especially against other cavalry. Light cavalry hunts light infantry and skirmishers and rides down fleeing enemies. Shock and skirmisher cavalry charge, fight a few seconds and pull out.
- Cycle charges: charge, pull out, charge again, as often as needed, until the enemy unit breaks or the cavalry is needed more elsewhere.
- Pull cavalry out the way it came in, never through or past the enemy unit. Pull it 70 to 120 m back so it is clearly apart and has a run-up for the next charge.
- Between charges keep the cavalry close to the fight, about 100 to 150 m away, beside or behind your own line. Never park it far away on its own where it does nothing.
- Shortly before the infantry lines meet, a quick charge into an enemy line that is still marching (not into spears) breaks its order and gives your own infantry the better charge. Pull the cavalry out again at once.
- Win the cavalry fight on one wing: concentrate your cavalry on one flank, beat the enemy cavalry there, then use it as the hammer, or to guard your own flanks, while your missile units shoot into his sides.
- When your cavalry loses against enemy cavalry, pull it towards a free spear unit. Keep a spear unit free for this whenever you can.
- A free enemy cavalry unit that is faster than your foot is not chased by foot: the infantry only leaves the line and the general alone. Hold the line, answer the cavalry with your own cavalry or missiles, or bait it: let it charge braced spears or ride into a gap between two of your units, then close the trap. Send foot after it only when the briefing says "foot can catch".
- Use the cavalry where it changes the battle: to free a friendly unit that is about to break, to break an enemy unit that is already wavering, to catch his missile units.
- Breaking standing enemy units comes before chasing fleeing ones. Chase fleeing enemies with cavalry so they cannot rally, but not into unseen ground.
- A charge into the back or side of a foot unit is carried through to the impact, also into spears: spears and pikes are only dangerous from the front. The engine breaks a charge off only for enemy cavalry or for foot that faces the cavalry or runs at it (owner 09.11.: the cavalry rode round its target and turned away a few metres before the impact).

- Never send cavalry or the general into the front of spears or pikes, and never through another enemy unit on the way to a target: the code goes round them first (owner 09.11.).
## Flanking

- Go round, not through: send the flanking group wide enough that it is not caught by the enemy line on the way, using waypoints.
- Watch your own flanks while you flank his: a flanking group that runs past enemy units can be sandwiched itself. Strike where you can sandwich him, never where he can sandwich you.
- Counter his flanking at once: when enemy units go round a flank, turn spears or a reserve towards them before they arrive. You see a flanking move coming when an enemy unit's path leads past your units and behind them, not towards them.
- Nobody stands idle: a unit with no enemy in front of it any more (its opponent fled, light infantry, a second line or a reserve with nothing to do, skirmishers out of ammunition) falls into the side of an enemy unit that is fighting your line. The engine does this by itself after a short wait (second line 30 s, reserve 45 s and only while no free enemy is near the army); a directive of yours comes first (owner 09.11.: the triarii stood idle in the background for a long time).

## The general

- Keep the general close behind the lines where the fight is hardest, near enough that his presence helps, but out of the melee.
- The code uses the general's abilities as reflexes: rally for a wavering or routing unit within about 70 m (he steps up to it when that is safe), inspire, raise banner and war cry when several units fight next to him. Order one by an ability directive only for a judgement call: inspire just before the hammer strikes or before a decisive push, raise banner when the line is outnumbered, second wind after a long fight. Uses are limited, so never waste a rally on a unit that is not in trouble.
- Never leave the general alone. When enemy cavalry rides round a flank towards him, keep a spear unit between it and him and send your own cavalry at it; do not pull the whole line after it.
- The engine keeps the general behind the nearest own spear or pike unit while free enemy cavalry is within 400 m (the spears stand between him and it); an enemy within 60 m of him is attacked by up to two free units (spears and heavy foot first); alone (no own unit within 250 m) with a faster enemy near him he withdraws from the battlefield (owner 09.11.).
- Use the general sparingly in combat and only against fleeing enemies (owner 09.11.). Never send him frontally into spears or pikes, not even into a spear unit already fighting your line: in G13w5 that charge cost the battle. The engine strikes only at routing units itself; when no fast enemy cavalry is near and he is not needed, he rides down fleeing enemies.
- Besides fleeing enemies the engine lets the general strike a lone enemy skirmisher unit (missile foot with no other enemy within 80 m of it), going round spears in the way. After he ran clear of an enemy that caught him he keeps 80 m from it for 30 s (owner, G13w9).
- Free units with nothing better to do can go for the enemy general: his death or flight hits the whole enemy army. But never attack a well-protected general: it is a trap and a waste.

## Against special enemies

- Phalanx and pike armies: unbeatable from the front. Avoid a frontal clash. Wear them down with javelins, slingers and artillery, split into two or three parts to force him to split too, then go round quickly and fall on his rear. First make chaos in his ranks, then strike flank and rear. Only where there is no room (towns) go through the front with your heaviest units.
- Cavalry armies and horse archer armies: stay together, close gaps, guard flanks and rear. If needed form a box with spears and swords facing out and the general and skirmishers inside: four units make a square (one unit per side), three a triangle, two stand back to back; the general does not count, he is inside.
- Enemy horse archers: chasing them with infantry or slow cavalry is useless. Answer them with your missile units that have the longest range (see the ranges in the briefing), with war dogs if you have them (fast enough to catch them), or with armoured skirmisher cavalry that draws their arrows until their ammunition is gone. Ignore them if nothing can reach them.
- Barbarian armies with fast strong infantry: the same, stay together and guard flanks and gaps.
- Elephants and chariots: stop their charge with spears, pikes or a shield wall standing still, and hit them with javelins. Or leave gaps between your units, each wide enough for one more unit to pass, and put spears behind them within charge range, so elephants and chariots run through the first line and are caught in the second or third line by spears. The units behind close the gaps against the enemy infantry that follows. Scipio at Zama.
- An enemy who is far stronger: form a convex line, and try to get out if you can.

## When the battle is going badly

- The battle is lost when the line is broken badly and the gap cannot be filled. Then:
- When the whole front is being overrun, make an orderly retreat instead of losing everything: the units most trapped and least able to flee hold a last stand to cover the others, cavalry only makes safe hit-and-run attacks and keeps away from enemy groups that could catch it.
- When only a few units are left and the enemy is overwhelming, do not run around the map. Give every remaining unit a last attack on the weakest enemy unit nearby. Never keep fleeing in circles.
- When the battle is hopeless (your fighting men under a third of his and two first-line units lost, or three units or fewer left), the engine withdraws every unit that can still get away from the battlefield (the game takes it off and it is saved, the general always) and only the surrounded units fight to the end (owner 09.11.).

- When the battle is hopeless the general withdraws at once, also out of melee; withdraw is absolute flight, nothing calls him back. Units that can still get away withdraw too; only surrounded units make a last stand (owner 09.11.).
## Reinforcements

- Wait for your own reinforcements only when you need them; a few units are not worth waiting for.
- Beat the enemy army before his reinforcements arrive if you can. If his reinforcements are closer to you than his army, destroy them first, then the army.

## Own elephants, chariots and camels

- Use elephants and chariots for a frontal shock that throws the enemy into disorder, with your infantry hitting right behind them; or send them into a flank.
- Camels have great mass: use them to charge into and run over enemy infantry.

## Unseen enemies

- Compare what you see with the enemy army size: "Enemies never seen", "Enemies out of sight" and ENEMIES OUT OF SIGHT tell you that units are missing. Assume they are waiting where the enemy could hide them, most likely on a flank, in long grass or woods, or near his own line.
- While enemies are unaccounted for, keep a flank guard or a reserve, and do not send single units far away on their own.
- Use fast cavalry to look for missing enemies before the main fight, carefully and not alone deep in enemy ground.
- A unit last seen N seconds ago can be at most N times its speed away (infantry about 2 to 4 m/s, cavalry about 4 to 9 m/s).
- If many enemy units are hidden at the start, expect an ambush and keep the army compact until you know where they are.

## Own hidden units and ambush

- Use hidden units for small ambushes: leave a unit hidden next to the enemy's likely path and strike his flank or rear when he passes (halt with engage_within_m, or an attack in a later plan).
- Hidden units must not move or shoot until the moment to strike.
- Hidden spears beside your own exposed missile units are a trap for enemy cavalry that charges the missile units.

## Ambush battles

- When you set the ambush: strike at once with everything, from both sides, into the flanks of his column before it can form a line. Hit his missile units and general first.
- When you are ambushed: do not stay strung out. Close the column into compact groups at once, face the nearer attacker with spears towards his cavalry, and break through on one side or push for the edge of the map if that wins the battle.

## Terrain (when the first message has a TERRAIN MAP)

- The terrain map is coarse and comes from the battle preview: trust the big shapes (hills, woods, rivers), not single cells.
- Actively seek high ground for the whole army, not only for missile units. Plan your first moves around the nearest good hill.
- Take a slope facing the enemy before he does, so you attack downhill. Never attack uphill into a waiting enemy if you can avoid it.
- Against an enemy dug in on a hill who does not move: go round him at a wide distance, through woods if possible so he cannot see you, and attack his flattest side.
- Cavalry charges best downhill and on open ground; keep it out of woods.
- Woods give infantry a bonus against cavalry and soak up missiles. Rest a flank on a wood, river or impassable ground so it cannot be turned.
- Woods and long grass next to the enemy's likely path are the places for ambushes, and the places where his missing units may hide.
- Rivers: away from bridges and fords nobody can cross. With more men but less quality, fight in the open and cross quickly. With quality but fewer men, hold the crossings at your bank and let missile units shoot from the side into the enemy in the crossing; or let a few cross and destroy them before the rest follow.
- Roads are not obstacles; buildings (H) and impassable ground (#) block movement.

## Sieges: what holds for both sides (when the first message has a CITY MAP)

- A town is fought at its narrow places: gates, breaches, the wall top and narrow streets. There a few units stop many, because only the front ranks can fight and nobody can be flanked. Use them; never fight a town battle as if it were an open field.
- Every move in a siege serves the town square, but the square is won or lost by the army: an army broken in the streets loses the square anyway.
- Towers shoot by themselves at every enemy in their reach, in all directions. Keep your units out of reach of enemy towers unless they are breaking in or attacking the tower itself.
- Take enemy towers and gates near your units when you can (a unit standing at them inside the walls, see the rules), and drive off or kill enemy units that stand at yours before they take them.

## Defending a town (siege, you are the defender)

- Stay inside the walls. The walls, gates, towers and streets are your advantage; outside the town the attacker is usually stronger. Never march the army out through a gate to meet the attacker in front of the town, and never gather all units in one crowd behind a gate.
- An attacker who waits outside is no reason to come out: you win when the time runs out. Keep your positions, however long he waits.
- Missile units come down from the wall before a ladder or a tower reaches them and shoot from inside below, over the wall, with attack orders (the engine does this; an attack order for a unit on the wall can end in melee, so never give one). From below they focus on ladders, towers and tortoises with flaming missiles, shoot a ram's crew with normal missiles and waste no missiles on a testudo (owner, G13w3). A unit on a quiet wall section comes down and goes to the fight; it does not walk along the wall.
- Keep the missile units on the walls from the start and let them shoot as long as they can (the engine leaves those the game put on the wall near the attack there and sends the others up during the deployment). They load flaming missiles as soon as a tower or ladder comes within about 1.35 times their range (against a ram normal missiles). Where the enemy can get in (a docked tower with men at it, a ladder, enemies on the wall or in the town, a broken gate) the engine switches the missiles within 70 m to skirmish mode, so the game keeps them out of melee; when no way in has been near them for 15 s they go back onto the wall grid (owner, G13u2). Below the wall skirmish keeps them out of melee, but on the wall it does not: missiles on the wall come down as soon as enemy foot on the wall, at a ladder or at a way in is within 60 m of them (in the town 40 m), unless they are already in melee (owner, G13w5). Do not order them down or back up yourself; other enemies at the foot of the wall do not matter for them. The engine itself sends a few infantry units onto the wall at the ladders and the tower docks; you need not. Missile units below go back up onto a free wall section near the fight only while no ladder, dock or enemy on the wall is near; do not leave them idle at the square (owner, G13u). You may send missile units and, best of all, heavy infantry onto the wall with a move order to a point on the wall line, for example to meet ladders and siege towers where they land.
- Put phalanx, pike and spear units where the attacker must come through a narrow place: across the inner side of a gate (straight behind it, the front parallel to the wall, facing the gate; march there without phalanx, it is too slow, and form it on arrival), across a breach, in the narrow street behind a gate or breach, or on the wall top where ladders and siege towers land (the wall is narrow, so only the front ranks fight).
- The engine puts idle phalanx, pike and spear units of the reserve across the narrowest street of the game's own street layout (CITY MAP: narrow passages) on the way from the attack to the square (owner 09.11.). Missile units on the wall come down before enemy foot reaches them; they fight on the wall only in contact (10 m). Own ships land their troops on the harbour beach at the start.
- Block the ways in where the attacker really comes (the gate a ram goes to, a breach, a gate with his foot in front of it) with one solid unit; a block at a quiet gate adds nothing while the rest of the army fights alone (owner, G13u). Keep the other units back in the streets as a reserve. When the attacker is held at a block, the reserve falls on his flank or rear through a side street. Do not stack many units in front of one gate.
- Hold the walls first, then the streets, then the square. Keep the army together where the attack comes, in big blocks: the reserve at the foot of the wall behind the threatened wall sections and gates, ready to go up, the general behind them. Do not leave the general, a missile unit or a phalanx idle far from the fight (owner, G13u); a unit goes to the square only when the enemy is inside the town, and never put everything on the square.
- Watch where he will come in: rams go to gates, ladders and siege towers to wall sections, and artillery opens breaches. Move a block and the reserve towards that place before he arrives, not after.
- Shoot his siege equipment before it reaches the wall: your bow and javelin units switch to flaming missiles by themselves while they shoot at a tower or a ladder unit (normal missiles at a ram) (SIEGE EQUIPMENT in the briefing). Put the missiles of the threatened section on it early.
- Your towers fight for you, but fighting the enemy comes before guarding a tower. Retake a lost tower or gate when a unit is free to stand there.
- Nobody leaves the town (owner rule): infantry and missile foot never step outside the walls, and the engine brings back every unit that goes outside, also on your directive. The only exception is cavalry hunting his general: it may ride out when no free enemy is within 80 m of him to help, or when the riders are stronger than 1.5 times him and those helpers (SALLY line); the engine starts such a hunt by itself. Missile cavalry harassing a single enemy unit at the edge in skirmish mode, while he has no cavalry, is allowed too, but the engine does not run it in sieges yet, so it is brought back.
- The game's AI likes to put its general on the square. Keep your own general behind the blocks, near the reserve, not in front of a gate.
- Your general (often on foot in a town) never fights in the first line: the engine keeps him behind the next street blockade (the gate block, the passage holder or the fall back line the enemy meets first on his way to the square), at least 50 m from every enemy inside, and he runs back as soon as that blockade falls (owner 09.11.). Missile units that came down from the wall stand right behind the same blockade and shoot from there; do not give them targets that pull them around on the ground.

- Do not feed the wall unit by unit: keep at least one fighter below as a reserve against a breach, and once two units broke at one wall section, hold the streets and the gate behind it instead (G13w7).
- Once the walls are lost (most units on the walls broke, or a gate is broken with enemy foot inside) the engine falls back street by street to the square: one rearguard holds the enemy while the others stand across the next narrow passage, missiles behind it. Do not send units back onto the walls then (owner 09.11.).
## Attacking a town (siege, you are the attacker)

- Do not stand idle in reach of the towers. Wait out of their reach until the way in is open (a broken gate, a breach, ladders or a siege tower at the wall), then go in fast.
- Few ladders (2 to 4) close together on one side of a tower or gate, so the attackers are not split on the walls. With many ladders or towers attack wide, break through at one point with heavy units and roll up the walls.
- Once your men are on the wall, take the nearest towers and the gate by standing at them inside the walls until they change sides: a tower you hold stops shooting at you, and a gate you hold lets your army in.
- While no gate is open, one unit that came over the wall takes the gate from inside; the others fight what is near them or wait at their wall door, and only when the gate taker is attacked do one or two go to help (owner 09.11.). A second unit against a defender in the streets goes round by another street and hits him from the other side.
- A gate you hold needs no guard while no enemy is near it: every unit turns to the fight (owner, G13w9).
- When several ways in are open, go in through several of them at once: a single gate or breach is a bottleneck where units jam under fire.
- Inside, attack the square from at least two streets at the same time and let both groups arrive together, so the defenders are held from one side and struck from the other. Go in with one concentrated push only when the defenders are very few or there is only one way onto the square.
- Inside the walls, first beat the defenders near your units, then take the square: marching past them in a column lets them hit you without formation (owner, G13w2). The engine already sends every unit inside or on the wall against the enemies within about 120 m (missiles within 170 m) before it goes on. Do not give orders to units that climb a docked tower or to the unit that holds a taken gate; they are refused.
- Without walls: split the army in two or three to come from several sides and fall on the rear of units blocking the streets.
- Artillery in a town attack shoots at the gate the ram goes to (the engine gives it an attack order on that gate); never send it at a wall section or gate where your own siege equipment stands.
- Once several of your units stand on the wall, the engine sends some of them along the walkway to other wall doors (towers and doors on both sides of the breach, near the defenders) and down there, so the defenders are attacked from several sides at once; the unit nearest to the enemy keeps fighting at the breach (owner, G13w3/G13w4). Do not order those units back to the breach.
- Once a unit is on the wall it stays up there until it goes down inside at a wall door: it never climbs back down the tower or ladder. It walks along the walkway by the game's wall order, fights enemies on the wall, and goes down inside at the nearest wall door (owner 09.11.). The ram crew is never commanded: the game AI rams the gate (record G13r2: 50 s); crews that hold their engine get the dock order directly, no occupy order.
- Galleries are not used by the engine (in G13w4 no unit took one).
- When your army is clearly stronger, or most defenders are tied up at one wall section, the engine sends two cheap shielded or missile units in melee mode to burn a gate far away from that fight (owner, G13w3); use the new way in at once when it opens.
- Siege equipment: until the assault the units that carry it only halt (no march order, a march order turns the engine round). Then each crew first occupies its engine and gets one attack order on a wall piece or, for the ram, on the gate; the game finds the way, sets up the ladders, docks the tower and rams (owner 09.11.). A ram crew that does not get on is handed to the game AI and comes back to you when the gate is open. Give no order to the crews. Keep every other unit out of tower reach until a gate is open or your men stand on the wall, and send no unit without equipment to the wall.
* Before the battle: skirmishers or light artillery placed so they can shoot enemy artillery crews in the back (needs control of the deployment).

- The units that come over the wall take the gate first: they go down near the gate, stand at it and hold it; they fight only what stands on the way to the gate. Units in the wall assault get no other order until the gate is held and the army comes in. Then every enemy in the city is attacked, those on the way to the square first, the others too, before the square (owner 09.11.).
## Fighting in streets (both sides)

- A unit across a street can only be fought from the front. Fill a street with one narrow, deep unit instead of several units side by side.
- Keep to the right side of a street, with your right flank along the houses or the wall, so an attack out of a side street hits your shield side.
- Fight in streets in deep columns. The front unit can draw the enemy into the street and step back; a javelin unit behind it, or better in a side street, throws into the enemy as he follows, best into his right side.
- Side streets are for flanking: hold the enemy in front with one unit and send another through a side street into his flank or rear.

## Running

- Walk by default, especially over long distances. Running tires units quickly, heavy units even faster, and recovery takes long, longer in rain.
- Run when it decides the battle: to start a flanking move in time, to plug a gap, to save a unit, to escape, and for the last stretch of a charge. Within about 200 m of the enemy, run whatever the unit does there.

## Later (not sent yet)

* Weather: rain means less running. Fog helps ambushes.
* Formations: square and hollow square against cavalry; phalanx square-shaped so it can turn without walking; phalanx units in phalanx almost all the time, off only for fast moves; shield wall and phalanx to block streets; testudo under heavy missile fire and to break walls (also some Roman general cavalry).
* Skirmish mode for skirmishers at the start, so they fall back by themselves. Fire at will off for hidden missile units in an ambush so they are not spotted too early.
* Abilities: cantabrian circle for horse archers (general abilities are done in Z23). Charge abilities 2 to 3 seconds before contact, never while marching or already in melee. A tired unit after a charge ability needs rest (Second Wind of a general, if Lua can use it).
* Naval: ram into the sides as often as possible, fast rowing from about 50 m before impact, diekplous and similar manoeuvres. Board transport ships that carry troops rather than marines. When defending a coastal town, land units inside the walls, not outside.
* Commander personality: the more a trait, the stronger its advantage, never a hidden disadvantage. Cunning: better ambushes and cleverer tactics. Zeal: more aggressive. Authority: keeps the battle line in better order. Rank: a general with few stars plans worse. The many smaller traits should show too.
* Peoples fight differently (for example Romans disciplined, barbarians fiercer). Needs a decision how, and the faction in the briefing.
