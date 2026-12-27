# VTT trial: Foundry VTT, self-hosted

A handoff to the agent that runs this trial. A matching brief covers
[Owlbear Rodeo](vtt-trial-owlbear.md); the two trials run separately and each
ends in its own report.

## Why

The campaign runs in Tabletop Simulator. Under TTS 2.0 (Dec 2026) our save took
over an hour to test, the menus froze and crashed, and TTS would not save; see
[tts-2-migration.md](tts-2-migration.md). The next session
runs on TTS legacy v14.2.2, which Berserk keeps available only while people still play it.
We want a second platform to run the campaign on.

Will's requirements, in his words where possible:

- **An API**, so an agent can run the migration and help run the games:
  move tokens, track initiative and HP, switch maps, reveal fog.
- **Light graphics**, so a table with six players stays fast. Forge VTT (a host
  for Foundry) was "super slow". Roll20 struggled when everyone rolled and it
  animated 200 dice at once.
- Six players: Sam, Greg, Jeremy, Doug, Andrew, David. Most join on ordinary
  laptops.

## What to find out

Check every fact below against current sources before relying on it; this
brief was written from knowledge as of mid-2026.

1. **Cost and licence.** Foundry is a one-time licence for the GM; players join
   free in a browser. Confirm the current price and terms.
2. **Hosting.** Options are Will's Mac, a rented server, or a Foundry host.
   Measure load time and frame rate on a map with 30 tokens, with a player
   connected from another computer. Find out whether Forge's slowness came
   from Forge's servers or from Foundry itself.
3. **API.** Foundry runs on JavaScript, and modules get the full client API. Find
   the supported way for an outside agent to drive a running game (a module that
   opens a socket or REST endpoint, or a headless client), and run one scripted
   action end to end: move a token, set HP, advance the combat tracker.
4. **Dice.** Confirm 3D dice can be turned off for everyone, and that 20 rolls in
   a few seconds do not stall the table.
5. **Rules system.** The campaign is D&D 5e. Check the 5e system's state and its
   licence.

## What to migrate in the pilot

Read [INDEX.md](../INDEX.md) and [CLAUDE.md](../CLAUDE.md) first. Everything
below is in the repo except where noted.

- **One map:** `maps/Brauron.jpg`, for the arc being prepped now
  (`world/suartleheim-eet/brauron/`). A letterboxed copy is in `maps/padded/`.
  Set the grid, the walls and fog of war.
- **The six PCs as tokens.** Player sheets are `characters/<pc>.md`. In TTS the
  minis are 3D models; see `tts/mini-guids.md`. Foundry tokens are 2D images,
  so each PC needs a token image: use `characters/portraits/` where one exists
  and list the PCs who have no portrait.
- **One encounter:** pick a run sheet from
  `world/suartleheim-eet/brauron/encounters/` (for example
  `the-satyrs-run-sheet.md`). Find its creatures through `INDEX.md` and build
  them as actors with HP, AC and initiative modifier.
- **Initiative and HP:** run one round of that encounter through the API.
- **Map switching:** TTS uses the OneWorld Hub to move between linked maps
  (`docs/oneworld.md`). Show the Foundry way to link two scenes.
- **Assets:** `tts/assets/manifest.json` maps every Workshop URL to a file in
  `tts/assets/cache/` (gitignored, on Will's Mac). Use local copies rather than
  Steam URLs.

## Rules for the agent

- Follow [CLAUDE.md](../CLAUDE.md). The parts that matter most here: Will
  drives sessions by voice on a phone, so keep messages short and ask one
  question at a time; he does not read code, so explain in plain English; and
  commit and push each working change to `main`.
- **Ask before spending money, creating an account, or opening a port to the
  internet.** Name the cost or the exposure in the question.
- Keep trial code in `scripts/vtt/foundry/` with tests, like the rest of
  `scripts/`. Never write to `tts/saves/` or to the TTS install.
- The campaign markdown is the source of truth. Read from it; do not edit
  content files as part of the trial.

## Deliverable

`docs/vtt-trial-foundry-report.md`, under two pages:

- cost, hosting and the measured load time and frame rate;
- what the API could and could not do, with the scripted round as evidence;
- how long the pilot migration took, and an estimate for the whole campaign;
- problems found, each with a fix or a reason it has none;
- a recommendation: adopt, adopt with conditions, or reject.
