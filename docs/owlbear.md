# Running a session in Owlbear Rodeo

Claude runs the board from Will's Mac while the players play in their browsers. Will gives the
orders ("start the fight", "next turn"), and Claude moves the monsters, rolls for them and tracks
hit points.

## Where the game stands

As of 1/1:

- The board is set for [the satyr fight](../world/suartleheim-eet/brauron/encounters/the-satyrs-run-sheet.md).
  The satyrs and hounds have full HP and stand at their starting spots.
- Peach Boy has an initiative of 5. The other five players still need to roll.
- David has edited Peach Boy's sheet, and the repo has a copy. The other five sheets hold the
  numbers worked out from the old Tabletop Simulator sheets. Those players still need to check
  them and add their level 4 feats.
- Will is letting Peach Boy keep Magic Resistance. The sheet has a blank attack called "Attack",
  which David can remove.

Update this section at the end of each session.

## Start

1. Claude starts the server in the background:
   `npm run dev --prefix /Users/wcb/personal/dnd/scripts/vtt/owlbear/extension`
2. Will signs in at `https://www.owlbear.rodeo/sign-in` in Brave on the Mac. Brave erases its
   sign-ins and site settings each time it quits. Chrome on this Mac is set up the same
   way.
3. Will opens [the room](https://www.owlbear.rodeo/room/aHRbfh51DNl5/The%20Tense%20Swamp). If Brave
   asks about the local network or apps on this device, he clicks **Allow** each time. He keeps the
   tab open, and Brave running, for the whole session.
4. Claude checks the connection. The output should show `connected` as `true`,
   and `sceneReady` as `true` under `state`:
   `uv --directory /Users/wcb/personal/dnd/scripts run python -m vtt.owlbear.agent_cli state`
5. The players open the same link, join, and click **Character sheet** at the top left to pick
   their character. Will has to be in the room when they pick.
6. Claude reads the run sheet before the first turn.

## Play

Every command has this form:

```
uv --directory /Users/wcb/personal/dnd/scripts run python -m vtt.owlbear.agent_cli <command> '<json>'
```

| To do this | Command |
|---|---|
| Read the board, the turn order and the players' last 30 rolls | `state` |
| Roll initiative for the monsters | `initiative '{"monstersOnly": true}'` |
| Enter one character's initiative for them | `setInitiative '{"id": "Jasper", "count": 14}'` |
| Go to the next turn | `next` |
| Move a token | `move '{"id": "Satyr 1", "dx": -300, "dy": 0}'` |
| Set hit points to a new total | `setHp '{"id": "Satyr 1", "hp": 20}'` |
| Roll dice where everyone can see | `roll '{"expr": "1d20+5", "label": "Satyr 1 bow", "near": "Satyr 1"}'` |
| Roll with advantage, or disadvantage | `2d20kh1+5`, or `2d20kl1+5`, as the `expr` |
| See who is in the room | `players` |
| Make a player the owner of a token | `assign '{"id": "Aniess", "player": "Greg"}'` |
| Read a character's sheet | `sheet '{"name": "Aniess"}'` |
| Add attacks or spells to a sheet | `addActions '{"name": "Aniess", "actions": [...]}'` |
| Reset every token to its starting spot with full HP | `loadBundle '{"replace": true}'` |

- **Starting the fight.** The run sheet has a Perception check before the first turn. Then each
  player presses **Initiative** on their sheet, and Claude rolls once for the monsters. For a
  player who is away, Claude rolls a d20 plus the bonus on their sheet and enters it with
  `setInitiative`. Claude checks that `state` lists all six characters and five satyrs before the
  first `next`. A token without a count is left out of the order.
- **A monster's turn:**
  1. Read `state`, and pick a target from the run sheet.
  2. `roll` the attack, and compare it with the target's AC.
  3. On a hit, `roll` the damage, and `setHp` to the target's new total. On a natural 20, roll
     twice as many dice.
  4. `move` the satyr, then its hound.
  5. Tell Will what happened. Send `next` when he says so.
- **Distance.** One square is 5 feet and 150 units, so 150 feet is 4,500 units. Positive `dx` is
  right and positive `dy` is down.
- **A satyr and its hound are two tokens.** Move both by the same amount. Each satyr rides the
  hound with the same number. The turn order lists only the satyrs. When a rider dies, Claude
  keeps track of the hound's turns.
- **The deer have no tokens.** Ask Will who is holding them.
- **`state` updates about a quarter of a second after a change.** `list` shows it immediately
  and leaves out the players' rolls.
- **The satyrs' roles:** 1 is the leader, 2 the druid, 3 the piper, 4 and 5 the archers.
- **Players' attacks.** One press on the sheet rolls the attack and the damage. Claude reads the
  roll from `state`, compares it with the target's AC and sets the target's hit points.
- **`loadBundle` with `replace` resets every token to its starting spot with full HP.**
  Ask Will before using it during play.

## Finish

1. Run `sheet` for all six characters. `edited` is `true` if the player has changed the sheet.
   Copy any new edits into `scripts/vtt/owlbear/extension/src/sheets.json`.
2. Run `state` and update "Where the game stands" above.
3. Commit and push, then stop the server. Owlbear keeps the board and the sheets.

## If something fails

- **"Unable to load extension: localhost" on Will's screen.** Either the server is off or Brave is
  blocking it. Start the server and reload the room. If the message is still there, click the icon
  to the left of the address and open Site settings. Set both the local network
  entry and the apps on this device entry to Allow, then open the room in a new tab.
  Players always see this message, and the room still works for them.
- **Will sees an "Ask to join" button.** He is signed out. He signs in at
  `https://www.owlbear.rodeo/sign-in` and opens the room again.
- **A player cannot move their token.** They pick their character again on the Character sheet panel
  while Will is in the room.
- **A player's sheet looks out of date.** They reload the page.

How the extension works: [its README](../scripts/vtt/owlbear/extension/README.md). What was tested:
[the trial report](vtt-trial-owlbear-report.md). Browser settings changed for the trial, and how
to undo them: [the browser handoff](vtt-owlbear-browser-handoff.md).
