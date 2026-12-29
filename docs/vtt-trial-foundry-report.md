# VTT trial: Foundry VTT — report (phase 1)

Phase 1 covered what could be done without an account, money, installs or open
ports: web research, and import data built from the repo for today's fights on
David's hunt maps. Each finding is marked **[verified]** (checked against a
source on 29 Dec 2026), **[unverified]** (seen only in a search summary or a
third-party page), or **[phase 2]** (needs a running Foundry to test). The brief
is [vtt-trial-foundry.md](vtt-trial-foundry.md); the Owlbear report is
[vtt-trial-owlbear-report.md](vtt-trial-owlbear-report.md).

No page read in this phase held instructions aimed at an AI agent.

## Versions, cost and licence

- Foundry core **14.371**, "Full Stable", 26 Nov 2026. **[verified]**
  [releases](https://foundryvtt.com/releases/)
- The D&D system is **dnd5e 6.1.2** (26 Nov 2026), which needs Foundry 14.367
  or later. The 6.x line runs on v14 only; the build targets it. **[verified]**
  [dnd5e releases](https://github.com/foundryvtt/dnd5e/releases)
- Licence: **$50, one time**, with later updates included. **[verified]**
  [purchase page](https://foundryvtt.com/purchase/). Players join free in a
  browser **[unverified]**.
- Clients need Chrome or another WebGL2 browser; Safari is unsupported.
  **[verified]** [requirements](https://foundryvtt.com/article/requirements/)

## Today's maps

All nine maps were opened and measured. **[verified]**

| Map | Size (px) | Grid drawn | Grid set in the build | Fight |
|---|---|---|---|---|
| Hunt_Battlefield_I.webp | 2048 × 1536 | no | 73 px, estimate | satyrs |
| Hunt_Battlefield_II.webp | 2048 × 1536 | no | 73 px, estimate | mounted hunters |
| Hunt_Battlefield_III.webp | 2048 × 1536 | no | 73 px, estimate | the ford (played) |
| Hunt_Battlefield_IV.webp | 2048 × 1536 | no | 73 px, estimate | spare |
| Hunt_Campground_I.webp | 2048 × 1536 | yes, 28 × 21 squares | 73 px | camp |
| Hunt_Campground_II.webp | 2048 × 1536 | yes, 28 × 21 squares | 73 px | camp |
| The_Hunt_Battlemap_I.jpg | 2048 × 1536 | no | 73 px, estimate | spare (same art as IV) |
| The_Hunt_Battlemap_II.jpg | 2048 × 1536 | yes, 28 × 21 squares | 73 px | camp (same art as the campground) |
| the_hunt_map.png | 437 × 448 | faint | gridless | overview of the preserve |

The four battlefields are one picture of woods, grass and a river at four water
levels. They are the same art set as the campground, which has 73-pixel squares
drawn on it, so the build gives them the same grid. Phase 2 checks it against a
token on the table.

**At 5 feet a square, each map is 140 by 105 feet.** The satyrs ride a ring 80
feet out from the party, and a hound Dashes 120 feet a turn, so a ring 160 feet
across would run past the edge of the picture. The build gives the two fight
scenes Foundry's padding of half the image on every side, coloured grass green,
which adds 35 feet of ground round each edge. The riders' ring sits partly on
that plain ground. The other choice is 10 feet a square, which changes the
scale of every tree on the map. That choice is Will's.

## What the build makes

`scripts/vtt/foundry/bundle.py` reads the repo and writes
`scripts/vtt/foundry/out/`:

- **20 actors** in `out/packs/actors/`: the grove satyr, the great hound, the
  Maalm hunter, the six PCs, Batrick, Jasper's owl, the party's five hounds
  (Jubjub, New Boat, Ivan, Vespera, Gretzky) and the four members of the Second
  Hand. AC, HP, speed and initiative come from the run sheets and from
  `the-second-hand.md`; each attack is a dnd5e 6.x weapon with an attack
  activity and a flat to-hit bonus.
- **9 scenes** in `out/packs/scenes/`, one per map, each with its image on a v14
  Level. The satyr scene holds 28 tokens: the party, Batrick, the owl and the
  Second Hand in the middle, and eight satyrs on eight hounds in a ring 90 feet
  out. The hunter scene holds the party and four hunters on hounds 70 feet out.
- **`out/plans.json`**: the enemy turn plans (below).
- **`out/bundle.json`**: the index, the list of image files to copy into
  Foundry's Data folder, and 47 gaps in the repo.

Each file has an `_id` and `_key`, the format the official
[foundryvtt-cli](https://github.com/foundryvtt/foundryvtt-cli) (MIT, last
commit 9 Oct 2026) packs into a compendium **[verified]**. A single file also
loads through a sidebar document's *Import Data*, which replaces that document
**[verified]**. Field names come from the dnd5e source at `release-6.1.2` and
the v14 API docs **[verified]**. Three field names moved: a v14 scene keeps its image
on `levels[].background`, and dnd5e 6 moved speed to
`attributes.movement.speeds.walk` and initiative to `attributes.init.roll.bonus`.
Whether Foundry imports the files without errors is **[phase 2]**. 41 tests
pass; ruff and mypy --strict are clean.

### Gaps in the repo

- **The PCs:** the six sheets give race and class and none of the numbers. HP,
  AC, initiative, speed, ability scores and attacks come from the players' own
  sheets. Five PCs need a token image; Pax has a portrait.
- **Batrick** is a quasit. `the-psychic-bat.md` says to run him from the
  Monster Manual, so his AC, HP and attacks are copied in from the book.
- **Jasper's owl** appears once, in session 19, cutting down the peach with
  Batrick. A quasit takes bat, centipede or toad shape, so the owl is a second
  creature or a slip in the notes. Doug or Will settles which.
- **The party's hounds** were charmed for 24 hours in session 17, and the party
  left them at the shrines in session 19. They are in the build in case the
  party have them today.
- **Sarric's bees** are a carried hive in his backstory. The build leaves them
  out because the sheet gives them no stats.
- **The Second Hand** has AC, HP, speed, initiative and weapons. Nuru's spells
  and the crew's class features are listed as text on their sheet; the build
  makes the weapon attacks only.
- **A riderless hound's initiative modifier** is missing from both run sheets.
- **The hunter's charge** is "+7 (2d6)" on the run sheet's quick table and "+4,
  extra 2d6" in the stat block. The build uses the stat block.

## Enemy turns planned in advance

`scripts/vtt/foundry/plans.py` writes down each run sheet as data. For every
enemy turn, the agent:

1. Sets the flags for that enemy from the game state: `hound_speed_zero`,
   `on_foot`, `rider_dead`, `pc_within_5ft`, `three_down`, `target_prone`,
   `hit_by_pc_last_round`, and the rest listed in the file.
2. Calls `select_step(plan, role, round, flags)`. The run sheet's exceptions take priority over the round-by-round steps, so a satyr whose hound is entangled
   stops riding the ring and shoots from where he is.
3. Carries out the step: the move (for example, ride to 80 feet of the target,
   shoot, ride back out until 80 feet from the nearest PC, at most 120 feet in
   all), the attack item, and the target rule as an ordered list (sleeping,
   then prone, then lowest AC). `standoff_path` gives the waypoints for that
   move.

The satyr plan has 15 steps: the lullaby on round 1, the same target on round
2, the ring from round 3, and the exceptions (hound stuck, hound stuck with a
PC adjacent, on foot, on foot in melee, rider dead, three down, two riders
covering a satyr on foot, the party lying in the grass, a rider hit last
round). The hunter plan has 8: through the party on round 1, all four on the
weakest PC after that, the prone variant, and the same exceptions. Six
off-turn triggers cover a hound shoved, a hound killed, a rider killed, speed
set to 0, *Spike Growth* and readied attacks. A test checks that every step's
quoted sentence still appears in its run sheet, so an edit to a run sheet
shows up as a failing test.

The hunters striking a downed PC is marked as waiting for Will's ruling, as
the run sheet says, and is off until he decides.

### Ways to run those turns in Foundry v14

| Way | What it does | State |
|---|---|---|
| **Outside agent through a local bridge** | Reads `plans.json`, sets the flags from the game, moves the tokens, uses the attack item against the target, applies damage, posts to chat | Bridges below. The ThreeHats relay covers every step. **[verified]** from its API docs |
| **Midi-QOL 14.7.5** with DAE | Inside Foundry: rolls each attack against AC, applies damage, asks players for saves | Needs dnd5e 6.1 or later; updated about 22 Dec 2026 **[verified]** [package](https://foundryvtt.com/packages/midi-qol) |
| **mookAI-12** (MIT) | Press G on a monster's turn: it picks a visible target, paths to it, attacks, ends the turn | Verified on 14.371, last push 30 Nov 2026 **[verified]** [repo](https://github.com/CircusGM/mookAI-12). It moves to a target and attacks; it cannot keep 80 feet away |
| **Smart Combat NPC** | Target rules (nearest, lowest AC or HP), pathing, ranged attacks, fleeing | Patreon, licence unstated, verified on v14 **[verified]** [package](https://foundryvtt.com/packages/smart-combat-npc) |
| **Familiar** | An AI model plays the monsters | $48 a year, proprietary, needs your own model key **[verified]** [package](https://foundryvtt.com/packages/familiar) |
| **Core turn hooks** | `combatTurnChange` fires on every turn change; Effect Macro 14.0.1 runs a macro at turn start | **[verified]** [Combat API](https://foundryvtt.com/api/v14/classes/foundry.documents.Combat.html) |

Times Up, Active Auras, Token Attacher and Ready Set Roll have no v14 build.
**[verified]**

**Recommended setup:** Midi-QOL resolves each roll inside Foundry
(hit or miss against AC, damage applied, saves sent to the players), and the
outside agent decides each enemy turn from `plans.json` and drives it through
the ThreeHats relay: a combat-turn hook tells the agent whose turn it is, the
agent moves the hound and rider, then uses the attack item on the chosen
target. mookAI and Smart Combat NPC pick targets by their own rules, which
cannot express the ring, the lullaby or the "same target until down" rule.
Whether the relay's events arrive fast enough to run eight satyr turns in a
few seconds is **[phase 2]**.

**What still needs the DM or the players:**

- Players roll their own saves (the pipes, the charge, the bite) and declare
  opportunity attacks and readied actions.
- Rulings: a path blocked by trees or the river, whether a PC lying in the
  grass can be seen, a shove or grapple a player invents, the hunters and a
  downed PC.
- Actions the run sheet has no step for, such as a spell the plan has no
  flag for. The agent stops and asks.
- Telling the agent who readied an action and who hit which rider, unless the
  bridge can read it from chat (**[phase 2]**).

## Fight readiness

"Out of the box" means core Foundry 14 with dnd5e 6.1.2. Core rolls show as
plain 2D results in chat; 3D dice come only from the Dice So Nice module,
which this plan leaves out. **[unverified]**: inferred from the module pages.

| Need | Out of the box | Module | By hand |
|---|---|---|---|
| Mounted movement | Rider and hound are two tokens that move apart | **Rideable** 5.0.24, verified on v14 **[verified]** ([repo](https://github.com/Saibot393/Rideable)) | Without it, move both tokens each turn |
| Initiative | Combat tracker; "Roll NPCs" rolls every monster **[verified]** | Core has no group roll; each satyr gets its own row **[verified]** | Set all eight satyrs to one roll, or accept eight rolls |
| HP | Token bars and the tracker show HP **[verified]** | Midi-QOL applies damage | Without Midi, click "apply damage" on each chat card |
| Fog and vision | Vision follows light and walls; open grass has no walls **[verified]** | None | The build turns token vision and fog off and sets daylight |
| Dice | 2D chat rolls | Leave Dice So Nice out | Nothing |

| Fight | Status | What Foundry does alone | What the DM does | Runs without the DM? |
|---|---|---|---|---|
| **The satyrs** (8 on hounds, with the pipes) | Next. Today's fight | Tokens, HP, initiative, attack and damage rolls with Midi | Pipes conditions (charmed, frightened, asleep) and the 24-hour immunity list; rulings on cover and the map edge | **Partly.** The plan covers every step on the run sheet, but the pipes depend on which PCs saved, and the ring extends past the map edge |
| **The mounted hunters** (4 on hounds, lances) | Played in session 17; the run sheet allows three more hunters later | Same | Opportunity attacks on round 1 when the riders ride through; the downed-PC ruling | **Partly.** Round 1 needs the players' opportunity attacks. From round 2 the turns are a fixed pattern the agent can run |
| **The Brass Jackals at the ford** (mound, crocodiles, tigers) | Played in sessions 18 and 19 | Same | Engulf, grapples, the poison water | **No.** No plan built; the fight is over |

The Lapis Writ meeting is a draft run sheet in which the Writ fight only if provoked, and
the Company of Longinus is a draft. Neither is included.

## Driving Foundry from outside

| Bridge | Licence, last push | Moves tokens | Sets HP | Runs combat | Uses items, posts to chat | Exposure |
|---|---|---|---|---|---|---|
| [ThreeHats foundryvtt-rest-api](https://github.com/ThreeHats/foundryvtt-rest-api) module and [relay](https://github.com/ThreeHats/foundryvtt-rest-api-relay) | MIT, 17 Dec 2026; module 4.0.1 verified on v14 | yes | yes, by a generic update | yes: start, next turn, next round | yes: `/dnd5e/use-item` with targets, saves, chat | A relay in Docker on the Mac, REST on port 3010 with an API key. The module points at the public foundryrestapi.com by default; change it to the local relay before pairing. Leave `execute-js` off |
| [laurigates/foundryvtt-mcp](https://github.com/laurigates/foundryvtt-mcp) | MIT, 29 Dec 2026 | yes | yes, any `system` field | yes: start, next turn, set initiative | dice only; chat is read-only | Logs in to Foundry as a user; the password sits in a `.env` file. Writes are off until enabled |
| [adambdooley/foundry-vtt-mcp](https://github.com/adambdooley/foundry-vtt-mcp) | MIT, 5 Dec 2026; verified on v14 | yes | generic update | not listed | yes: use item, chat, ask players to roll | Listens on port 31415 on every network interface by default; bind it to 127.0.0.1 |
| A headless browser logged in as GM | — | yes | yes | yes | yes | Takes up the GM's login; no third party |

All **[verified]** from the repos' code or API docs. **Foundry API Bridge**
(foundry-mcp.com) sends the game through its makers' server, with no self-host
option, so it is left out. Foundry has no official outside API; foundryvtt-cli
packs compendiums and can start Foundry, nothing more. **[verified]**

**The bridge to test first is the ThreeHats relay, self-hosted.** It is the only
one that can use an attack item against a target and post it to chat, which is
what a planned enemy turn needs. laurigates is the fallback.

## Speed

- Forge and self-hosting have been compared only in forum posts. Forge forum users report slower
  loads than on their own machines, and Forge staff point at connection speed,
  world size and modules.
  **[unverified]** ([thread](https://forums.forge-vtt.com/t/fixing-world-performance-slowdowns/15625))
- Self-hosting needs about 12 Mbps upload and an internet provider that allows
  port forwarding (no carrier-grade NAT); Foundry listens on TCP 30000.
  **[verified]** [port forwarding](https://foundryvtt.com/article/port-forwarding/)
  A tunnel (Cloudflare Tunnel, Tailscale Funnel) avoids opening the router port
  ([wiki](https://foundryvtt.wiki/en/setup/hosting/tailscale)).
- Client settings for the players' laptops: Performance Mode on low, Maximum
  Framerate 30, Token Vision Animation and Light Source Animation off.
  **[verified]** that the settings exist
  ([settings](https://foundryvtt.com/article/settings/)); the values are a
  starting point for phase 2.
- The hunt maps are up to 6 MB each. Converting the jpgs to webp makes them a
  little smaller.

Phase 2 measures:

1. Load time for the satyr scene (28 tokens) on Will's Mac and on a player's
   laptop joining from another house.
2. Frame rate while eight riders move in one turn, with Rideable carrying the
   riders.
3. Twenty attack rolls in a few seconds with Midi-QOL: does chat stall?
4. The round trip from the agent: hook fires, plan step chosen, tokens moved,
   attack rolled, damage applied. Seconds per enemy turn.
5. Upload speed on Will's line, and whether his provider allows port
   forwarding.

## Problems found

1. **The maps are too small for the satyrs' ring at 5 feet a square.** Fix:
   padding round the image (built), or 10 feet a square (Will's call).
2. **No stats for the PCs in the repo.** Fix: the players send HP, AC,
   initiative, speed and attacks, or share their D&D Beyond sheets, before the
   game.
3. **Grid sizes for five maps are estimates.** Fix: check one square against a
   token in Foundry and change `DRAWN_GRID_PX` if it is off.
4. **Core Foundry has no group initiative.** Fix: roll once and type the result
   into all eight rows, or let each satyr roll.
5. **Mounted movement needs a module.** Fix: Rideable, verified on v14.
6. **Batrick's and the owl's stats are outside the repo.** Fix: copy the quasit
   from the Monster Manual; ask Doug about the owl.

## Recommendation so far

**Adopt with conditions**, pending phase 2. Foundry is a one-time $50, it runs
on the Mac with no outside server involved, dnd5e 6.1 is current on v14, and a
self-hosted relay can carry out a planned enemy turn end to end. The
conditions: the ThreeHats relay must move a rider and hound, roll an attack
and apply damage on a local install; a player on an ordinary laptop must load
the satyr scene and keep a steady frame rate; and the players must supply their
characters' numbers.

## Approvals phase 2 needs

1. **Buy the Foundry licence.** Cost: $50 once. Exposure: an account on
   foundryvtt.com with Will's email and payment details.
2. **Download and install Foundry 14.371 on the Mac**, with Node 24 if run from
   the Node build. Cost: none. Exposure: a server program on the Mac, on
   localhost port 30000.
3. **Install dnd5e 6.1.2 and the modules** Midi-QOL, DAE, socketlib,
   libWrapper, Rideable and the ThreeHats REST API module, from Foundry's
   package browser. Cost: none. Exposure: third-party code running in the GM's
   browser with GM rights.
4. **Run the ThreeHats relay in Docker on the Mac**, on 127.0.0.1:3010, with
   its own API key and `execute-js` off. Cost: none. Exposure: a local port that
   can change the game; the module's relay address must be changed from
   foundryrestapi.com first.
5. **Let a player join from another house** for the speed test: forward TCP
   30000 on the router, or run a Tailscale or Cloudflare tunnel. Cost: none.
   Exposure: the Foundry login page reachable from the internet while the test
   runs; it needs a strong GM password and player passwords.
6. **Copy the nine hunt maps and Pax's portrait** into Foundry's Data folder
   (`bundle.json` lists them). Cost: about 40 MB of disk. Exposure: none.
7. **Ask the six players for their numbers and a token image.** Cost: their
   time. Exposure: none.
8. **A second computer joined as a player** for the speed and dice tests.
   Cost: someone's time. Exposure: none.
