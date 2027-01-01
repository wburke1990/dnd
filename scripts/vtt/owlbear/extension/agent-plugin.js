// Vite plugin: turns the dev server into the agent's command service.
//
//   POST /agent/cmd    body: one JSON command (see src/bridge.js)
//   GET  /agent/state  the extension's last report: tokens, HP, initiative
//
// A command is forwarded to one extension page over Vite's own hot-reload
// WebSocket (custom event "nila:cmd"); the page answers with "nila:reply",
// and that answer is the HTTP response. No extra packages: this uses only
// Vite and Node's standard library.
//
// Only this Mac may send commands. The server binds 127.0.0.1, and on top of
// that a request is refused unless it comes from a loopback address, names
// 127.0.0.1 or localhost as its Host (stops DNS rebinding), and carries no
// Origin header (a browser always sends one on a cross-site POST, so no web
// page can reach this through the GM's browser; curl and the Python CLI send
// none).

import { randomInt, randomUUID } from "node:crypto";
import { readFile } from "node:fs/promises";
import { fileURLToPath } from "node:url";

export const DEFAULT_BUNDLE = fileURLToPath(new URL("../out/pilot-bundle.json", import.meta.url));
export const OPS = new Set(["list", "move", "setHp", "next", "initiative", "loadBundle", "roll", "players", "assign", "sheet", "addActions", "setInitiative"]);
const TIMEOUT_MS = 10_000;
const PICK_TIMEOUT_MS = 120_000; // the GM has to choose images in the picker
const MAX_BODY = 64 * 1024;

// ---- Dice ----------------------------------------------------------------------

const TERM = /([+-]?)(?:(\d*)d(\d+)(?:k([hl])(\d+))?|(\d+))/gy;

/**
 * Roll a dice expression such as "2d6+3", "d20-1" or "2d20kh1" (keep the
 * highest one: advantage). Returns the total and a readable breakdown.
 * `rand(n)` returns an integer in [1, n].
 */
export function rollDice(expr, rand = (n) => randomInt(1, n + 1)) {
  const text = String(expr ?? "")
    .trim()
    .replace(/\s*([+-])\s*/g, "$1")
    .toLowerCase();
  if (!text) throw new Error("roll needs an expr, e.g. 1d20+5");
  TERM.lastIndex = 0;
  let total = 0;
  const parts = [];
  const dice = [];
  while (TERM.lastIndex < text.length) {
    const start = TERM.lastIndex;
    const m = TERM.exec(text);
    if (!m || m.index !== start || m[0] === "") throw new Error(`cannot read dice expression "${expr}"`);
    if (start > 0 && !m[1]) throw new Error(`cannot read dice expression "${expr}"`);
    const sign = m[1] === "-" ? -1 : 1;
    if (m[6] !== undefined) {
      total += sign * Number(m[6]);
      parts.push(`${sign < 0 ? "-" : "+"}${m[6]}`);
      continue;
    }
    const count = m[2] === "" ? 1 : Number(m[2]);
    const sides = Number(m[3]);
    if (count < 1 || count > 100 || sides < 2 || sides > 1000) {
      throw new Error("dice must be 1-100 dice of 2-1000 sides");
    }
    const rolls = Array.from({ length: count }, () => rand(sides));
    let kept = rolls;
    if (m[4]) {
      const keep = Math.min(Number(m[5]), count);
      const sorted = [...rolls].sort((a, b) => (m[4] === "h" ? b - a : a - b));
      kept = sorted.slice(0, keep);
    }
    const sum = kept.reduce((a, b) => a + b, 0);
    total += sign * sum;
    dice.push({ die: `${count}d${sides}${m[4] ? `k${m[4]}${m[5]}` : ""}`, rolls, kept });
    parts.push(`${sign < 0 ? "-" : "+"}${count}d${sides}(${rolls.join(",")}${m[4] ? ` kept ${kept.join(",")}` : ""})`);
  }
  const detail = parts.join(" ").replace(/^\+/, "");
  return { expr: String(expr), total, dice, detail };
}

// ---- Bundle ----------------------------------------------------------------------

/**
 * The bundle scene to load: `ref` is an index, or text found in the scene's
 * name; with no ref, the encounter's scene (the satyrs).
 */
export function pickScene(bundle, ref) {
  const scenes = bundle.scenes ?? [];
  let scene;
  if (ref === undefined || ref === null) {
    scene = scenes.find((s) => s.name === bundle.encounter?.scene) ?? scenes[scenes.length - 1];
  } else if (typeof ref === "number") {
    scene = scenes[ref];
  } else {
    scene = scenes.find((s) => s.name.toLowerCase().includes(String(ref).toLowerCase()));
  }
  if (!scene) throw new Error(`no scene ${JSON.stringify(ref)} in the bundle`);
  return scene;
}

// ---- Request checks ------------------------------------------------------------

const LOOPBACK = new Set(["127.0.0.1", "::1", "::ffff:127.0.0.1"]);

/** Null if the request may drive the room, else the reason it may not. */
export function refuseReason(req) {
  if (!LOOPBACK.has(req.socket?.remoteAddress)) return "only this machine may send commands";
  const host = String(req.headers.host ?? "").replace(/:\d+$/, "");
  if (host !== "127.0.0.1" && host !== "localhost") return "bad Host header";
  if (req.headers.origin) return "requests from web pages are refused";
  return null;
}

function send(res, status, body) {
  res.statusCode = status;
  res.setHeader("Content-Type", "application/json");
  res.setHeader("Cache-Control", "no-store");
  res.end(`${JSON.stringify(body, null, 2)}\n`);
}

function readBody(req) {
  return new Promise((resolve, reject) => {
    let size = 0;
    const chunks = [];
    req.on("data", (chunk) => {
      size += chunk.length;
      if (size > MAX_BODY) {
        reject(new Error("body too large"));
        req.destroy();
      } else chunks.push(chunk);
    });
    req.on("end", () => resolve(Buffer.concat(chunks).toString("utf8")));
    req.on("error", reject);
  });
}

/**
 * The message sent to the extension. The request id travels beside the
 * command, never inside it: a command's own `id` names the token to act on.
 */
export function envelope(cmd, requestId) {
  return { requestId, cmd };
}

// ---- Plugin ----------------------------------------------------------------------

export default function agentPlugin({ bundlePath = DEFAULT_BUNDLE } = {}) {
  /** client -> {kind, since} for every page that said hello. */
  const pages = new Map();
  const pending = new Map();
  let lastState = null;
  let lastStateAt = null;

  const livePages = () => {
    for (const client of pages.keys()) {
      if (client.socket && client.socket.readyState !== 1) pages.delete(client);
    }
    return [...pages.entries()];
  };
  // Newest background page first; the popover only if there is none.
  const target = () => {
    const live = livePages();
    const rank = ([, info]) => (info.kind === "background" ? 1 : 0);
    live.sort((a, b) => rank(b) - rank(a) || b[1].since - a[1].since);
    return live[0]?.[0] ?? null;
  };

  return {
    name: "nila-agent-bridge",
    apply: "serve",
    configureServer(server) {
      server.ws.on("nila:hello", (data, client) => {
        pages.set(client, { kind: data?.kind ?? "page", since: Date.now() });
        server.config.logger.info(`[agent] extension ${data?.kind ?? "page"} connected`);
      });
      server.ws.on("nila:bye", (_data, client) => pages.delete(client));
      server.ws.on("nila:state", (data) => {
        lastState = data;
        lastStateAt = new Date().toISOString();
      });
      server.ws.on("nila:reply", (data) => {
        const wait = pending.get(data?.requestId);
        if (wait) wait(data);
      });

      // Chrome's older Private Network Access preflight wants this header
      // before https://www.owlbear.rodeo may fetch the manifest from here.
      server.middlewares.use((req, res, next) => {
        if (req.headers["access-control-request-private-network"]) {
          res.setHeader("Access-Control-Allow-Private-Network", "true");
        }
        next();
      });

      server.middlewares.use("/agent", async (req, res) => {
        const refused = refuseReason(req);
        if (refused) return send(res, 403, { ok: false, error: refused });

        if (req.method === "GET" && (req.url === "/state" || req.url === "/state/")) {
          const live = livePages();
          return send(res, 200, {
            ok: true,
            connected: live.length > 0,
            pages: live.map(([, info]) => ({ kind: info.kind, since: new Date(info.since).toISOString() })),
            reportedAt: lastStateAt,
            state: lastState,
          });
        }
        if (req.method !== "POST" || (req.url !== "/cmd" && req.url !== "/cmd/")) {
          return send(res, 404, { ok: false, error: "use POST /agent/cmd or GET /agent/state" });
        }

        let cmd;
        try {
          cmd = JSON.parse(await readBody(req));
        } catch (err) {
          return send(res, 400, { ok: false, error: `body must be JSON: ${err.message}` });
        }
        if (!cmd || typeof cmd !== "object" || !OPS.has(cmd.op)) {
          return send(res, 400, { ok: false, error: `op must be one of ${[...OPS].join(", ")}` });
        }

        try {
          if (cmd.op === "loadBundle") {
            const bundle = JSON.parse(await readFile(bundlePath, "utf8"));
            cmd.sceneSpec = pickScene(bundle, cmd.scene);
          }
          if (cmd.op === "roll") Object.assign(cmd, rollDice(cmd.expr));
        } catch (err) {
          return send(res, 400, { ok: false, error: err.message });
        }

        const client = target();
        if (!client) {
          return send(res, 503, {
            ok: false,
            error:
              "no extension connected: open the room in Owlbear with the Nila pilot " +
              "extension enabled, signed in as the GM",
          });
        }

        const requestId = randomUUID();
        const timeout = cmd.op === "loadBundle" && cmd.pick ? PICK_TIMEOUT_MS : TIMEOUT_MS;
        const reply = await new Promise((resolve) => {
          const timer = setTimeout(() => {
            pending.delete(requestId);
            resolve(null);
          }, timeout);
          pending.set(requestId, (data) => {
            clearTimeout(timer);
            pending.delete(requestId);
            resolve(data);
          });
          client.send("nila:cmd", envelope(cmd, requestId));
        });
        if (!reply) {
          return send(res, 504, { ok: false, error: `extension did not answer within ${timeout / 1000} s` });
        }
        const { requestId: _requestId, ...body } = reply;
        if (cmd.op === "roll") body.roll = { expr: cmd.expr, total: cmd.total, detail: cmd.detail, dice: cmd.dice };
        return send(res, reply.ok ? 200 : 500, body);
      });
    },
  };
}
