// Owlbear refuses SDK calls that come too fast (about ten commands in a
// quarter of a second). A refused call changes nothing, so it is safe to wait
// and send that one call again. Retrying a whole command is not: a move that
// had already been applied would be applied twice.

/** Readable text for an SDK rejection, which may be a plain object. */
export function errorText(err) {
  const inner = err?.error ?? err;
  if (typeof inner === "string") return inner;
  if (inner?.message) return inner.name ? `${inner.name}: ${inner.message}` : inner.message;
  return inner?.name ?? JSON.stringify(inner);
}

const isRateLimit = (err) => /rate.?limit/i.test(errorText(err));
const pause = (ms) => new Promise((resolve) => setTimeout(resolve, ms));

/** Wrap an SDK api object so each async call waits out the rate limit. */
export function patient(api, { tries = 8, firstWaitMs = 150, wait = pause } = {}) {
  return new Proxy(api, {
    get(target, key) {
      const value = target[key];
      if (typeof value !== "function") return value;
      return async (...args) => {
        for (let attempt = 1; ; attempt++) {
          try {
            return await value.apply(target, args);
          } catch (err) {
            if (attempt >= tries || !isRateLimit(err)) throw err;
            await wait(Math.min(firstWaitMs * 2 ** (attempt - 1), 2000));
          }
        }
      };
    },
  });
}
