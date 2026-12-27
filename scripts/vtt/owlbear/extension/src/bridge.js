// Lets an agent outside the browser drive the room through this extension.
//
// Owlbear has no server API: every SDK call runs inside the extension's
// iframe. So the iframe opens a WebSocket to a small service the agent
// controls and runs the commands it receives. Each command is one JSON
// message, for example:
//   {"op": "move", "id": "<item id>", "dx": 150, "dy": 0}
//   {"op": "setHp", "id": "<item id>", "hp": 25}
//   {"op": "next"}
// and each gets a reply {"ok": true, ...} or {"ok": false, "error": "..."}.
//
// BRIDGE_URL starts at localhost. Chrome 142+ asks the user for "local
// network access" before a page can reach localhost, and a cross-origin
// iframe may also need the embedding page to allow it; whether Owlbear's
// iframe does is not known. If localhost is blocked, phase 2 points this at
// a hosted relay over wss:// instead (needs approval: it is internet-facing).

const BRIDGE_URL = "ws://127.0.0.1:8765";
let socket = null;

export function startBridge({ setHp, moveBy, nextTurn, log }) {
  socket = new WebSocket(BRIDGE_URL);
  socket.addEventListener("open", () => log(`bridge connected to ${BRIDGE_URL}`));
  socket.addEventListener("error", () => log("bridge could not connect"));
  socket.addEventListener("message", async (event) => {
    let reply;
    try {
      const cmd = JSON.parse(event.data);
      if (cmd.op === "move") await moveBy(cmd.id, cmd.dx, cmd.dy);
      else if (cmd.op === "setHp") await setHp(cmd.id, cmd.hp);
      else if (cmd.op === "next") reply = { turn: (await nextTurn())?.name ?? null };
      else throw new Error(`unknown op ${cmd.op}`);
      reply = { ok: true, op: cmd.op, ...reply };
    } catch (err) {
      reply = { ok: false, error: String(err) };
    }
    socket.send(JSON.stringify(reply));
  });
}

export function stopBridge() {
  socket?.close();
  socket = null;
}
