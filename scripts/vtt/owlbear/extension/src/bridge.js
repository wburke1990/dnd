// Lets an agent outside the browser drive the room through this extension.
//
// Owlbear has no server API: every SDK call runs inside the extension's
// iframe. Under `npm run dev` the iframe is served by Vite, and Vite already
// keeps a WebSocket open to the page for hot reload. The plugin in
// ../agent-plugin.js uses that socket as the command channel:
//
//   agent --HTTP POST /agent/cmd--> Vite --"nila:cmd"--> this page
//   agent <--HTTP reply------------ Vite <--"nila:reply"-- this page
//
// Commands (JSON):
//   {"op": "list"}
//   {"op": "move", "id": "<id or name>", "dx": 150, "dy": 0}   or "x"/"y"
//   {"op": "setHp", "id": "<id or name>", "hp": 25}          optional "maxHp"
//   {"op": "players"}                                      everyone else in the room
//   {"op": "assign", "id": "Jasper", "player": "<id or name>"}   set the token's owner
//   {"op": "next"}
//   {"op": "initiative", "monstersOnly": true}          leaves the players' own rolls
//   {"op": "setInitiative", "id": "Jasper", "count": 14}   a count rolled some other way
//   {"op": "loadBundle", "scene": 1, "pick": false, "replace": false, "fitGrid": false}
//   {"op": "roll", "expr": "2d6+3", "label": "Satyr 1 shortbow", "near": "Satyr 1"}
//   {"op": "sheet", "name": "Peach Boy"}                 the sheet as the player sees it
//   {"op": "addActions", "name": "Peach Boy", "actions": [...]}   skips names already there, or "replace": true
// The plugin fills in loadBundle's bundle and roll's dice before forwarding.
//
// Only one page runs commands: the plugin sends each command to the newest
// background page, or to the newest popover if no background page is
// connected. A production build has no import.meta.hot, so the bridge is off.

import OBR from "@owlbear-rodeo/sdk";
import * as ops from "./ops.js";
import { errorText } from "./patient.js";
import { ROLL_CHANNEL } from "./channels.js";
import { addActions, getSheet, withSheetNumbers } from "./sheet-store.js";

let running = false;
let stopListeners = [];
// What players rolled on the character sheet, newest first, for /agent/state.
let sheetRolls = [];

async function run(cmd) {
  switch (cmd.op) {
    case "list":
      return ops.sceneState();
    case "move": {
      const item = await ops.resolveItem(cmd.id ?? cmd.name);
      if (cmd.x != null && cmd.y != null) await ops.moveTo(item.id, cmd.x, cmd.y);
      else await ops.moveBy(item.id, cmd.dx ?? 0, cmd.dy ?? 0);
      const [moved] = await ops.sceneItems.getItems([item.id]);
      return { name: moved.name, position: moved.position };
    }
    case "setHp": {
      const item = await ops.resolveItem(cmd.id ?? cmd.name);
      if (typeof cmd.hp !== "number") throw new Error("hp must be a number");
      await ops.setHp(item.id, cmd.hp, cmd.maxHp);
      return { name: item.name, hp: cmd.hp };
    }
    case "players":
      return ops.players();
    case "assign":
      return ops.assign(cmd.id ?? cmd.name, cmd.player);
    case "next":
      return { turn: (await ops.nextTurn())?.name ?? null };
    case "initiative":
      return { rolls: await ops.rollInitiative({ monstersOnly: cmd.monstersOnly }) };
    case "setInitiative": {
      const item = await ops.resolveItem(cmd.id ?? cmd.name);
      if (typeof cmd.count !== "number") throw new Error("count must be a number");
      await ops.setInitiative(item.id, cmd.count, item.metadata[ops.INIT]?.active ?? false);
      return { name: item.name, count: cmd.count };
    }
    case "loadBundle":
      return ops.loadScene(await withSheetNumbers(cmd.sceneSpec), cmd);
    case "sheet":
      return getSheet(cmd.name);
    case "addActions":
      return addActions(cmd.name, cmd.actions, cmd.replace);
    case "roll": {
      const text = `${cmd.label ? `${cmd.label}: ` : ""}${cmd.expr} = ${cmd.total} [${cmd.detail}]`;
      await ops.postRoll(text, cmd.near);
      return { text };
    }
    default:
      throw new Error(`unknown op ${cmd.op}`);
  }
}

/** Start answering commands. `kind` is "background" or "popover". */
export function startBridge({ kind, log }) {
  const hot = import.meta.hot;
  if (!hot) {
    log("agent bridge needs `npm run dev`; it is off in a built copy");
    return false;
  }
  if (running) return true;
  running = true;

  const hello = () => hot.send("nila:hello", { kind });
  const report = async () => {
    try {
      hot.send("nila:state", { ...(await ops.sceneState()), sheetRolls });
    } catch (err) {
      log(`state report failed: ${err}`);
    }
  };
  let timer = null;
  const reportSoon = () => {
    clearTimeout(timer);
    timer = setTimeout(report, 250);
  };

  const onCmd = async ({ requestId, cmd }) => {
    let reply;
    try {
      reply = { ok: true, op: cmd.op, result: await run(cmd) };
      log(`agent: ${cmd.op} done`);
    } catch (err) {
      reply = { ok: false, op: cmd.op, error: errorText(err) };
      log(`agent: ${cmd.op} failed: ${reply.error}`);
    }
    hot.send("nila:reply", { requestId, ...reply });
    reportSoon();
  };
  hot.on("nila:cmd", onCmd);
  hot.on("vite:ws:connect", hello);
  stopListeners = [
    () => hot.off?.("nila:cmd", onCmd),
    () => hot.off?.("vite:ws:connect", hello),
    OBR.broadcast.onMessage(ROLL_CHANNEL, ({ data }) => {
      sheetRolls = [{ at: new Date().toISOString(), ...data }, ...sheetRolls].slice(0, 30);
      reportSoon();
    }),
    OBR.scene.items.onChange(reportSoon),
    OBR.scene.onReadyChange(reportSoon),
  ];
  hello();
  report();
  log(`agent bridge on (${kind})`);
  return true;
}

export function stopBridge() {
  for (const stop of stopListeners) stop();
  stopListeners = [];
  if (running) import.meta.hot?.send("nila:bye", {});
  running = false;
}
