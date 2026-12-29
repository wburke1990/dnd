# VTT trial: Owlbear Rodeo — report (phase 1)

Phase 1 covered what could be done without an account, money, installs or
open ports: web research, the pilot data built from the repo, and a draft
extension. Each finding below is marked **[verified]** (checked against a
source on 27 Dec 2026), **[unverified]** (seen only in a search summary or
third-party page), or **[phase 2]** (needs a live room to measure). The brief
is [vtt-trial-owlbear.md](vtt-trial-owlbear.md).

docs.owlbear.rodeo and owlbear.rodeo refused automated fetches, so SDK facts
come from the SDK source on GitHub, and plan facts from third-party pages.

## Phase 2 results, 29 Dec 2026

The tests ran in Will's Owlbear room, in Brave on his Mac. The first tests had only the GM
connected.

- **An agent on the Mac can move tokens, set HP and advance initiative in the room.** The extension loads from
  `http://localhost:5173/manifest.json`, and its page keeps a WebSocket open to the dev
  server on the Mac. Owlbear blocks `127.0.0.1` and allows `localhost`.
- **The agent ran one round of the satyr fight over that WebSocket:** initiative, 11 turns, 9 attacks
  with damage, HP changes, and moves for the party, the satyrs and their hounds. It took 60
  commands, with a median of 24 ms each. The HP and positions read back from Owlbear
  matched the script's own tally. Each PC had a
  placeholder HP of 38 and AC of 16. Both values have been removed.
- **Owlbear limits the rate of commands.** The tenth command within a quarter of a second
  was refused. The extension now waits and sends the refused call again. The longest wait
  was 1.1 seconds.
- **20 dice rolls took 1.5 seconds**, with 16 tokens on the map. The page drew 30 frames a second before,
  during and after, and the slowest frame took 37 ms. The server rolls these dice and the
  result shows as text.
- **Roll notifications queue up.** After 20 quick rolls the notification at the top still
  showed roll 1, while the label on the map showed roll 20.

With a player connected, in Chrome on the same Mac:

- **A player can join from the room link without an Owlbear account.** The player sees the
  map, the tokens and their labels.
- **The player's browser shows "Unable to load extension: localhost".** The room still
  works. The extension runs only on Will's Mac, so a player on another computer should get
  the same message until the extension is hosted online.
- **Two more rounds of the satyr fight ran**, with 54 and 62 commands. The medians were 22 ms
  and 21 ms, and the slowest command took 1.8 seconds. After the second round the player's
  window showed the party's new positions and HP.

Player control and dice, tested as a guest player in Chrome:

- **On the Character layer, a player can move only the tokens they own** once the room's
  Character permission is set to Owner Only. The player dragged Jasper, which they owned,
  and he moved. The player also tried to drag Sarric and Satyr 3, and neither moved. Without
  Owner Only, the default permissions let players move and delete every character.
- **The agent's `assign` command sets a token's owner.** Loading the scene again with
  `replace` removes every owner. Owlbear's docs describe an Owner item in the token menu; the
  menu on our circle tokens had no such item.
- **A guest can lose their token.** After Chrome restarted, the guest joined with a new name
  and user id, and no longer owned Jasper. Players should sign in to Owlbear to keep the same
  user id. We still need to test a player signing in.
- **A player moved Hound 3.** Hounds are on the Mount layer, which has no Owner Only
  permission.
- **Players can read the satyrs' and hounds' HP** on the token labels.
- **Owlbear's Dice extension works for a player without an account.** The player picks the dice,
  sets a bonus and advantage or disadvantage, and rolls. The GM sees the player's name and
  the total in the corner of the map. The player enters their own bonuses.

Character sheets, tested as the GM in Brave:

- **A second extension, Nila character sheet, rolls with each character's own modifiers.**
  One press rolls an attack and its damage. Saves, ability checks, skills and initiative
  each have a button. Spells that ask the target to save show their DC. A switch
  gives the next roll advantage or disadvantage, and a natural 20 doubles the damage dice.
- **Every number can be edited in the extension's panel.** Raising Blackacre's Wisdom from 18 to 20
  changed his spell attacks from +7 to +8 and his save DC from 15 to 16. The edits are
  stored in the room.
- **The panel changes hit points** on the token and its label, and puts a rolled initiative
  in the turn order. The agent then rolls only for the monsters and can read the
  players' rolls.
- **The starting numbers come from the character sheets in the Tabletop Simulator save.** Those
  sheets mix levels 1 to 4, so the numbers were recalculated for level 5. The sheets leave out
  the level 4 feats, so each player needs to add theirs. Peach Boy has no sheet, so all of
  his numbers are guesses. Each player should check theirs.
- **Players can open the sheet from a public address.** It was first served from Will's Mac, and
  Chrome blocked it. It is now on GitHub Pages, at
  `https://wburke1990.github.io/dnd/sheet-manifest.json`. The first extension, which
  lets the agent run the room, still runs only on Will's Mac, so players see "Unable to load
  extension: localhost" when Owlbear tries to load it.

The public sheet, tested as a guest player in Chrome:

- **Picking a character gives the player its token.** The player picked Sarric, whose token
  they did not own, and could then drag him. The GM has to be in the room when the player
  picks. After the agent reset the board, the player could still drag Sarric.
- **The player rolled an attack and initiative, took 9 damage and raised Sarric's Dexterity.**
  The agent read back the rolls, the initiative and the hit points. The edit and the choice
  of character were still there after the page was reloaded.
- **Rolls reach the other people in the room.** A roll by the GM appeared at the top of the
  player's map and in the sheet's list of recent rolls.

Fixed during the run:

- `move` and `setHp` failed on every token, because the server replaced the token's name
  with its own request number.
- The scene file sent to Owlbear had eight satyrs in a ring. It now follows the run sheet: five satyrs,
  each with its role, 150 feet from the party. It also includes the six party tokens.
- The battlemap was 32 squares wide. It is now 28, the size measured for Foundry.

Still to test: a player on a second computer, load time, frame rate with 30 tokens,
20 rolls with Owlbear's 3D Dice extension, and moving the party's tokens from one scene to
another.

The sections below were written in phase 1.

## Cost and plan limits

- Three tiers: Nestling (free), Fledgling ($3.99 a month, $3.33 billed
  yearly), Bestling ($7.99 a month, $6.66 billed yearly). **[verified]**
  [rollquest.io comparison, checked Oct 2026](https://www.rollquest.io/compare/owlbear-rodeo-alternative)
- Storage and rooms: Nestling 200 MB and 2 rooms; Fledgling 5 GB and 10
  rooms; Bestling 10 GB and 25 rooms. **[unverified]**
  [needamap.app](https://needamap.app/owlbear-rodeo-battle-maps). An older
  official post gave 100 MB free
  ([blog](https://blog.owlbear.rodeo/state-of-the-rodeo-lets-talk-about-subscriptions)).
- Largest upload: 25 MB and 67 megapixels per image on the two lower tiers,
  50 MB and 144 megapixels on Bestling. **[unverified]** (same page;
  [144 MP came in 2.3](https://blog.owlbear.rodeo/owlbear-rodeo-2-3-release-week-day-1/)).
- Players per room and scenes per room: the sources checked give no cap. **[unverified]**
- The repo's `maps/` folder holds 46 maps. Brauron.jpg is 2048 × 2048. All of
  them would likely fit in 200 MB, but the free tier's 2 rooms means one room
  per campaign. Fledgling ($3.99 a month) is the likely plan.

## Speed

- Owlbear 2.3 (Oct 2024) moved drawing to a WebAssembly renderer that only
  draws what is on screen. The release post shows a 1,000-item scene and 100
  animated tokens using about 130 MB of memory and 64 MB of graphics memory.
  **[verified]** [blog, 2.3 day 2](https://blog.owlbear.rodeo/owlbear-rodeo-2-3-release-week-day-2/)
- Load time and frame rate with 30 tokens and a second player: **[phase 2]**.
- 20 dice rolls in a few seconds: **[phase 2]**. Owlbear's Dice extension runs
  a 3D physics simulation on every player's computer, which is the same
  approach that slowed Roll20. Turning the animation off: **[phase 2]**.

## What the SDK can and cannot do

Source: [owlbear-rodeo/sdk on GitHub](https://github.com/owlbear-rodeo/sdk),
`src/api` and `src/types`. **[verified]**

Can:

- Read, add, change and delete items in the open scene
  (`OBR.scene.items`), with a change listener. Item types include Image,
  Shape, Text, Label, Line, Path, Curve, Light and Wall.
- Store data on each item, the scene, the room and the player as metadata.
  Room metadata is limited to 16 kB **[unverified]**; item and scene limits
  were not found.
- Set the grid (type, scale, colour) and the fog (filled, colour).
- Tell the GM from a player (`OBR.player.getRole()`).
- Upload images and scenes (`OBR.assets.uploadImages`, `uploadScenes`) and let
  the GM pick from earlier uploads (`downloadImages`).
- Send messages between players' copies of an extension (`OBR.broadcast`).

Cannot:

- Open, switch or list scenes. The GM changes scene by hand. The draft
  extension works round this: it stores the party's tokens in room metadata,
  the GM opens the next scene, and the extension places the party there.
- Be driven from outside a browser. There is no server or REST API; every
  call runs inside an extension page loaded in the GM's browser.

An outside agent can still drive a room by having the extension open a
WebSocket to a service the agent runs. The draft does this with
`ws://127.0.0.1:8765`. Chrome 142 and later ask the user before a page may
reach localhost ([Chrome blog](https://developer.chrome.com/blog/local-network-access)),
and a cross-origin iframe also needs the embedding page to allow it
([Microsoft Edge docs](https://learn.microsoft.com/deployedge/ms-edge-local-network-access)).
Phase 2 tests whether Owlbear's extension iframe allows it. If it does not, the
fallback is a relay hosted on the internet over `wss://`.

The scripted round (move a token, set HP, advance initiative) is written;
running it is **[phase 2]**.

## Extensions the campaign would depend on

Store pages are at `extensions.owlbear.rodeo/<name>`. **[verified]** unless noted.

| Need | Extension | Maintainer | Last update |
|---|---|---|---|
| Initiative | Initiative Tracker | Owlbear Rodeo | Aug 2024 (GitHub) |
| Initiative and HP | Pretty Sordid | Seamus Finlayson | Aug 2026 |
| HP bars | Stat Bubbles for D&D | Seamus Finlayson | Dec 2026 |
| HP and trackers | Owl Trackers | Seamus Finlayson | Oct 2026 |
| Fog, walls, lights | Dynamic Fog | Owlbear Rodeo | Sep 2026 |
| Fog, per-player vision | Smoke & Spectre! | Battle-System | not shown |
| Dice | Dice | Owlbear Rodeo | Apr 2024; private rolls supported |

Smoke & Spectre!'s own page says its fog effects strain low-end computers.
Seamus Finlayson maintains three of these extensions. Clash!,
Game Master's Grimoire, Dice+ and Rumble! also exist (not checked in detail).
Our own extension would write initiative under Owlbear's Initiative Tracker
key, so the two would share one order **[phase 2]**.

## The pilot migration

Built: `scripts/vtt/owlbear/bundle.py` reads the repo and writes
`scripts/vtt/owlbear/out/pilot-bundle.json`. It holds two scenes with 24
items: the Brauron map and the six PCs; and a stand-in battlemap
(`maps/Hunt_Battlefield_I.webp`) with eight satyrs and eight hounds from
`the-satyrs-run-sheet.md`. Satyr: HP 31, AC 14, initiative +3 (one roll for
all eight; Satyr 1 carries the pipes). Hound: HP 37, AC 14, acts on its
rider's turn. Items follow the SDK's Image and Shape fields. Nine tests pass;
ruff and mypy --strict are clean.

Missing from the repo:

- Only Pax has a portrait (`characters/portraits/pax-verdant.png`); the
  other five PCs load as labelled circles.
- HP, AC and initiative modifiers are on the players' own sheets (for
  example D&D Beyond); someone copies them in.
- The bundle uses a guess of 25 pixels per 5-foot cell for every map; phase
  2 sets the real grids.
- Owlbear cannot load files from disk, so every image is uploaded by hand
  once, and the extension matches uploads to the bundle by file name.

Time: phase 1 took about an hour of agent time. Estimate for the whole
campaign, assuming the phase 2 test passes: half a day to upload 46 maps and
set their grids, plus one sitting with the players to collect each PC's HP, AC,
initiative modifier and token image. The bundle script converts one encounter
run sheet at a time; each new run sheet needs its creature names added to the script.

## Problems found

1. **No scene switching in the SDK.** Fix: the GM opens scenes by hand; the
   extension places the party's tokens in the new scene (drafted).
2. **No outside API.** Fix: a WebSocket from the extension to the agent's
   service (drafted); fallback is a hosted relay if the browser blocks
   localhost.
3. **The Dice extension runs 3D physics on every player's computer.** Phase 2 measures it. If it
   slows the room, a 2D dice extension or rolling in chat replaces it.
4. **Grid sizes unknown.** Fix: set each map's grid once in Owlbear and copy
   the value into the bundle script.
5. **Five PCs without token images.** Fix: the players supply images, or
   we generate tokens from the repo's image prompts.

## Recommendation so far

**Adopt with conditions**, pending phase 2. Owlbear is cheap ($3.99 a month
covers the campaign), its renderer draws only what is on screen, and the SDK
covers tokens, HP, initiative and fog. The conditions: the WebSocket link between
the extension and an outside agent must work in the GM's browser, and 20 quick
dice rolls with six players must not lower the frame rate.

## Approvals phase 2 needs

1. **Create an Owlbear Rodeo account** on the free Nestling tier. Cost: none.
   Exposure: an email address on owlbear.rodeo.
2. **Upload three images to Owlbear** (Brauron.jpg, Hunt_Battlefield_I.webp,
   pax-verdant.png). Cost: none, about 10 MB of the 200 MB free storage.
   Exposure: the images are stored on Owlbear's servers.
3. **Run `npm install` in `scripts/vtt/owlbear/extension/`.** Cost: none.
   Exposure: downloads `@owlbear-rodeo/sdk` and `vite` and their dependencies
   from npm onto the Mac.
4. **Run the Vite dev server** on localhost to serve the extension. Cost:
   none. Exposure: a port open on the Mac only, not to the internet.
5. **Run a local WebSocket service on 127.0.0.1:8765** for the WebSocket test, and
   allow Chrome's local network access prompt. Cost: none. Exposure: local
   only.
6. **If Owlbear refuses an http extension URL, host the built extension on an
   https static host** such as GitHub Pages. Cost: none. Exposure: the
   extension code becomes public.
7. **If the browser blocks localhost, host a WebSocket relay over wss://.**
   Cost: a free or about $5-a-month host. Exposure: an internet-facing service
   that can move tokens in the room; it needs a shared secret.
8. **A second computer joined as a player** for the speed and dice tests.
   Cost: someone's time. Exposure: none.
9. **Upgrade to Fledgling** only if the campaign is adopted. Cost: $3.99 a
   month or $40 a year.
