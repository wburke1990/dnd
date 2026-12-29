// Background page of the Nila character sheet. It runs for everyone in the
// room while the panel is closed: it shows other people's rolls, and in the
// GM's browser it gives each player the token they chose.

import OBR from "@owlbear-rodeo/sdk";
import { announceChoice, giveTokens, listenForRolls } from "./sheet-store.js";

OBR.onReady(async () => {
  listenForRolls();
  await announceChoice();
  if ((await OBR.player.getRole()) !== "GM") return;
  let timer = null;
  const soon = () => {
    clearTimeout(timer);
    timer = setTimeout(() => giveTokens().catch((err) => console.warn("[nila sheet]", err)), 500);
  };
  OBR.party.onChange(soon);
  OBR.scene.onReadyChange(soon);
  OBR.scene.items.onChange(soon);
  soon();
});
