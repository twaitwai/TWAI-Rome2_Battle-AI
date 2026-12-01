# Strategy for siege battles in which you attack the town, package S

Cut without changes from rules.md and strategy.md of 2026-11-09 (Package S, 2026-11-10). Sent with rules_common.md.
Only lines starting with "- " and the "## " section titles are sent to the model. Lines starting with "* " are NOT sent.
Edit only with Notepad or VS Code.

## Hard rules (never break): siege attack

- Keep every unit out of tower reach until a gate is open or your men stand on the wall; send no unit without siege equipment to the wall and give no order to the crews. The attack width follows the equipment: many ladders, towers and rams attack wide, few (2 ladders) narrow (city.12).
- All siege equipment lost and no gate open: the army withdraws unless its power is 2.0 times his or more; then it burns a gate (city.11, endgame.5).
- Cavalry follows into the town only when your foot is inside, then uses the streets to fall on rears (cavalry.11). Inside, beat the defenders near your units before you go on to the square. Only archers shoot over a wall (missile.9).

## Siege rules (both sides)

- The first message of a siege may contain a CITY MAP taken from the game's own map data: gates, towers, the wall ring, the town square and the ways from each gate to the square. Every unit then has its place in words (at the West gate, inside / outside; at the wall; on the wall; in the city; in front of the city; at the square).
- Inside a town units can only move along the streets; the blocks of houses cannot be entered even where the map picture shows lanes. Into a walled town one gets only through a gate, over the wall (ladders, siege towers), through a breach, or from the water with ships.
- The town square is the objective. Holding it gives bonuses; losing it can lose the battle for the defender, however the rest of the fight goes.
- Towers shoot by themselves at every enemy unit within their reach, in all directions.
- At the start every tower and gate belongs to the defender. A unit that stands long enough at a tower or gate inside the walls takes it: first it turns neutral, then it belongs to the side that took it. It can change hands again and again. A tower shoots at the enemies of the side that holds it.
- A gate lets through the side that holds it. A broken gate is open for everyone.
- Units on top of the wall can only be reached in melee by enemies who get onto the wall themselves (ladders, siege towers, or from inside the town). From the foot of the wall only missiles reach them. The wall top is narrow: only a few men can fight side by side there.
- Depending on the defender's technology, gates pour boiling oil on enemies standing right at the gate.
- Towers reach 160 m, upgraded towers 190 m (DeI, owner).
* The bridge reports health and owner of gates and towers (b= lines in the state); the tactician uses it to see an open gate in a siege attack.

## Siege rules (you attack)

- When you ATTACK a walled town with a CITY MAP, the engine plays the siege attack (SIEGE ATTACK in the briefing): the army first stands on a staging line out of reach of the towers (towers shoot 160 m, upgraded 190 m). Units that carry siege equipment (ladders, a siege tower, a ram; the game hands it out at the start) get an attack order on a wall piece or the gate, and the game uses the equipment. Which unit carries what is a guess from the formation width (a unit with equipment stands much narrower) and is corrected in the battle: a unit that does not move towards its wall piece first takes its vehicle over by script and tries again; if it still does not move, or stands at the wall without getting up, it carries nothing and goes back to waiting. A vehicle that still has its crew never gets a second unit, and directives for a unit that pushes a tower or ram are refused until it docks (G13v: such orders made the towers go in circles). The others wait at the staging line until a gate is open (broken by the ram or taken from inside) or own men stand on the wall; then they go in through the open gate along the way to the square. Missiles cover the assault and shoot the defenders on the wall; cavalry guards the flanks against sallies and follows into the town only when the foot is inside; the general stays behind the staging line.
- In a siege attack you can send a foot unit with the directive action "assault" and x, z: it gets an attack order on the wall piece or gate nearest to that point (to choose the section yourself; a unit without equipment cannot climb). In the defence this action is ignored.

## Sieges: what holds for both sides

- A town is fought at its narrow places: gates, breaches, the wall top and narrow streets. There a few units stop many, because only the front ranks can fight and nobody can be flanked. Use them; never fight a town battle as if it were an open field.
- Every move in a siege serves the town square, but the square is won or lost by the army: an army broken in the streets loses the square anyway.
- Towers shoot by themselves at every enemy in their reach, in all directions. Keep your units out of reach of enemy towers unless they are breaking in or attacking the tower itself.
- Take enemy towers and gates near your units when you can (a unit standing at them inside the walls, see the rules), and drive off or kill enemy units that stand at yours before they take them.

## Attacking a town (siege, you are the attacker)

- Do not stand idle in reach of the towers. Wait out of their reach until the way in is open (a broken gate, a breach, ladders or a siege tower at the wall), then go in fast.
- Few ladders close together on one side of a tower or gate, so the attackers are not split on the walls. With many ladders or towers attack wide, break through at one point with heavy units and roll up the walls.
- Once your men are on the wall, take the nearest towers and the gate by standing at them inside the walls until they change sides: a tower you hold stops shooting at you, and a gate you hold lets your army in.
- While no gate is open, one unit that came over the wall takes the gate from inside; the others fight what is near them or wait at their wall door, and only when the gate taker is attacked do one or two go to help (owner 09.11.). A second unit against a defender in the streets goes round by another street and hits him from the other side.
- A gate you hold needs no guard while no enemy is near it: every unit turns to the fight (owner, G13w9).
- When several ways in are open, go in through several of them at once: a single gate or breach is a bottleneck where units jam under fire.
- Inside, attack the square from at least two streets at the same time and let both groups arrive together, so the defenders are held from one side and struck from the other. Go in with one concentrated push only when the defenders are very few or there is only one way onto the square.
- Inside the walls, first beat the defenders near your units, then take the square: marching past them in a column lets them hit you without formation (owner, G13w2). The engine already sends every unit inside or on the wall against the enemies within about 120 m (missiles within 170 m) before it goes on. Do not give orders to units that climb a docked tower or to the unit that holds a taken gate; they are refused.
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
- Fight in streets in deep columns. The front unit holds the enemy in the street: a unit in melee never steps back unless it is relieved by a unit that has taken over the fight, or it is much faster (cavalry, skirmishers); a javelin unit behind it, or better in a side street, throws into the enemy, best into his right side.
- Side streets are for flanking: hold the enemy in front with one unit and send another through a side street into his flank or rear.
- A plain attack order always takes the shortest way: straight down the street into the enemy's front, however far behind him you want to strike. To come from another street give the directive "attack" with "attack_from": "rear" (the engine finds the way round on the STREET NET of the briefing) or with "via": the knots to walk, in order. The engine then orders one short stretch after the other, fights only enemies standing in that way, and attacks your target at the end. A way round may be several hundred metres long; hold the enemy in front meanwhile. Without your directive the engine sends only the units that find no room in front round by itself, at most half of the foot.

## Running

- Walk by default, especially over long distances. Running tires units quickly, heavy units even faster, and recovery takes long, longer in rain.
- Run when it decides the battle: to start a flanking move in time, to plug a gap, to save a unit, to escape, and for the last stretch of a charge. Within about 200 m of the enemy, run whatever the unit does there.
