// Background page (manifest "background_url"). Owlbear keeps it loaded, hidden,
// for as long as the room is open, so the agent bridge keeps working while the
// popover is closed. Logs go to the popover over a local broadcast.

import OBR from "@owlbear-rodeo/sdk";
import { LOG_CHANNEL } from "./ops.js";
import { startBridge } from "./bridge.js";

const log = (text) => {
  console.log(`[nila pilot] ${text}`);
  OBR.broadcast.sendMessage(LOG_CHANNEL, text, { destination: "LOCAL" }).catch(() => {});
};

OBR.onReady(async () => {
  if ((await OBR.player.getRole()) !== "GM") return;
  startBridge({ kind: "background", log });
});
