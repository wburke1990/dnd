# VTT trial: Owlbear Rodeo

A handoff to the agent that runs this trial. A matching brief covers
[Foundry VTT](vtt-trial-foundry.md); the two trials run separately and each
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
- **Light graphics**, so a table with six players stays fast. Forge VTT was
  "super slow". Roll20 struggled when everyone rolled and it animated 200 dice
  at once.
- Six players: Sam, Greg, Jeremy, Doug, Andrew, David. Most join on ordinary
  laptops.

Owlbear Rodeo runs in a browser and has maps, tokens, fog and dice. Extensions
are written in JavaScript against its SDK. It has less built
in than Foundry. This trial finds out whether extensions cover
what we need.

## What to find out

Check every fact below against current sources before relying on it; this
brief was written from knowledge as of mid-2026.

1. **Cost and plans.** Confirm the current tiers, what the free tier allows, and
   the storage limit for uploaded maps and tokens.
2. **Speed.** Measure load time and frame rate on a map with 30 tokens, with a
   player connected from another computer.
3. **API.** The extension SDK runs inside the browser page. Find out whether an
   outside agent can drive a running room, for example through an extension
   that talks to a local service, and run one scripted action end to end: move
   a token, set HP, advance initiative.
4. **Extensions.** Find existing extensions for initiative, HP bars, fog and
   dice, and note who maintains each.
5. **Dice.** Confirm 20 rolls in a few seconds do not stall the table.

## What to migrate in the pilot

Read [INDEX.md](../INDEX.md) and [CLAUDE.md](../CLAUDE.md) first. Everything
below is in the repo except where noted.

- **One map:** `maps/Brauron.jpg`, for the arc being prepped now
  (`world/suartleheim-eet/brauron/`). A letterboxed copy is in `maps/padded/`.
  Set the grid and fog of war.
- **The six PCs as tokens.** Player sheets are `characters/<pc>.md`. In TTS the
  minis are 3D models; see `tts/mini-guids.md`. Owlbear tokens are 2D images,
  so each PC needs a token image: use `characters/portraits/` where one exists
  and list the PCs who have no portrait.
- **One encounter:** pick a run sheet from
  `world/suartleheim-eet/brauron/encounters/` (for example
  `the-satyrs-run-sheet.md`). Find its creatures through `INDEX.md` and give
  each token its HP, AC and initiative modifier.
- **Initiative and HP:** run one round of that encounter through the API.
- **Map switching:** TTS uses the OneWorld Hub to move between linked maps
  (`docs/oneworld.md`). Show how to move the party between two scenes in
  Owlbear.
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
- Keep trial code in `scripts/vtt/owlbear/` with tests, like the rest of
  `scripts/`. Never write to `tts/saves/` or to the TTS install.
- The campaign markdown is the source of truth. Read from it; do not edit
  content files as part of the trial.

## Deliverable

`docs/vtt-trial-owlbear-report.md`, under two pages:

- cost, plan limits and the measured load time and frame rate;
- what the SDK could and could not do, with the scripted round as evidence;
- which extensions the campaign would depend on, and who maintains them;
- how long the pilot migration took, and an estimate for the whole campaign;
- problems found, each with a fix or a reason it has none;
- a recommendation: adopt, adopt with conditions, or reject.
