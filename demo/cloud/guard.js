// All of the demo that runs on Cloudflare: is this visitor signed in, and which prepared file do they get. build.py fills in POLICY and NAMES.
// There is no database of books here, no AI, no key to anything else, and nothing a visitor sends is ever kept.
const POLICY = {}, NAMES = [];
const DAYS = 7, enc = new TextEncoder();
const FROM = {"reddit.com": "Reddit", "github.com": "GitHub", "google.com": "Google", "bing.com": "Bing", "duckduckgo.com": "DuckDuckGo", "royalroad.com": "Royal Road", "discord.com": "Discord",
  "news.ycombinator.com": "Hacker News", "facebook.com": "Facebook", "lemmy.world": "Lemmy"};
const OPEN = {"/privacy": ["/privacy", "text/html"], "/totals": ["/totals", "text/html"], "/icon.svg": ["/icon.svg", "image/svg+xml"], "/manifest.json": ["/manifest.json", "application/json"], "/robots.txt": ["/robots.txt", "text/plain"]};
const HEAD = {"Cache-Control": "no-store", "X-Content-Type-Options": "nosniff", "Referrer-Policy": "same-origin", "Permissions-Policy": "camera=(), microphone=(), geolocation=()", "X-Robots-Tag": "noindex, nofollow",
  "Strict-Transport-Security": "max-age=31536000", "Content-Security-Policy": "default-src 'none'; frame-ancestors 'none'"};

const say = (code, body, more = {}) => new Response(body === null ? null : JSON.stringify(body), {status: code, headers: {...HEAD, "Content-Type": "application/json; charset=utf-8", ...more}});
const mac = async (key, text) => new Uint8Array(await crypto.subtle.sign("HMAC", await crypto.subtle.importKey("raw", enc.encode(key), {name: "HMAC", hash: "SHA-256"}, false, ["sign"]), enc.encode(text)));
const hex = b => [...b].map(x => x.toString(16).padStart(2, "0")).join("");
async function same(key, a, b) {        // takes as long for a wrong guess as for a good one
  const [x, y] = await Promise.all([mac(key, a), mac(key, b)]);
  let d = 0;
  for (let i = 0; i < x.length; i++) d |= x[i] ^ y[i];
  return !d;
}
async function signedIn(req, env) {
  const m = /(?:^|;\s*)guest=(\d{10})\.([0-9a-f]{64})(?:;|$)/.exec((req.headers.get("Cookie") || "").slice(0, 2000));
  return !!m && +m[1] > Date.now() / 1000 && same(env.KEY, m[2], hex(await mac(env.KEY, "guest " + m[1])));
}
async function file(env, url, path, kind, csp, more = {}) {
  const r = await env.ASSETS.fetch(new URL(path, url));
  return r.status == 200 ? new Response(r.body, {headers: {...HEAD, "Content-Type": kind + "; charset=utf-8", ...(csp ? {"Content-Security-Policy": csp} : {}), ...more}}) : say(404, {error: "This isn't part of the demo."});
}
async function small(req) {     // at most 500 bytes, and only from the demo's own page
  const n = req.headers.get("Content-Length") || "";
  if (!/^\d{1,3}$/.test(n) || +n > 500 || (req.headers.get("Content-Type") || "").split(";")[0] != "application/json" || ![null, "same-origin"].includes(req.headers.get("Sec-Fetch-Site"))) return null;
  try {
    const t = await req.text(), d = t.length <= 500 ? JSON.parse(t) : null;
    return d && typeof d == "object" && !Array.isArray(d) ? d : null;
  } catch { return null; }
}

export default {
  async fetch(req, env, ctx) {
    try {
      const url = new URL(req.url), path = url.pathname, agent = req.headers.get("User-Agent") || "", get = req.method == "GET" || req.method == "HEAD";
      if (!env.KEY || !env.GUEST_PASSWORD) return say(503, {error: "The demo is closed."});
      const counted = req.headers.get("Sec-GPC") != "1" && req.headers.get("DNT") != "1" && !/bot|crawl|spider|monitor|curl|python/i.test(agent);
      const count = name => { if (counted) ctx.waitUntil(env.COUNTS.get(env.COUNTS.idFromName("all")).add(name).catch(() => {})); };
      if (get && Object.hasOwn(OPEN, path)) return file(env, url, OPEN[path][0], OPEN[path][1], POLICY[path.slice(1)]);
      if (get && path == "/login") {
        let host = "";
        try { host = new URL(req.headers.get("Referer")).hostname; } catch {}
        count("login page, from: " + (!host || host == url.hostname ? "nowhere known" : Object.entries(FROM).find(([d]) => host == d || host.endsWith("." + d))?.[1] || "another site"));
        return file(env, url, "/d/login", "text/html", POLICY.login);
      }
      if (path == "/api/login" && req.method == "POST") {
        const d = await small(req);
        if (!d) return say(400, {error: "bad request"});
        const given = [d.name, d.password].map(x => typeof x == "string" ? x.trim().toLowerCase() : "").join("\n");
        if (!await same(env.KEY, given, "guest\n" + env.GUEST_PASSWORD)) {
          count("login: wrong name or password");
          return say(403, {error: "That isn't the guest login. You can find it in the README on GitHub."});
        }
        count("login: signed in");
        const end = String(Math.floor(Date.now() / 1000) + DAYS * 86400);
        return say(200, {ok: true}, {"Set-Cookie": `guest=${end}.${hex(await mac(env.KEY, "guest " + end))}; Max-Age=${DAYS * 86400}; Path=/; HttpOnly; Secure; SameSite=Lax`});
      }
      if (path == "/api/totals" && get) {      // for whoever runs the demo
        const given = req.headers.get("Authorization") || "";
        if (!env.TOTALS_KEY || given.length > 200 || !await same(env.KEY, given, "Bearer " + env.TOTALS_KEY)) return say(403, {error: "no"});
        return say(200, await env.COUNTS.get(env.COUNTS.idFromName("all")).totals());
      }
      if (!await signedIn(req, env)) return get && path == "/" ? say(302, null, {Location: "/login"}) : say(401, {error: "Sign in first."});
      if (path == "/api/seen" && req.method == "POST") {
        const d = await small(req);
        if (!d) return say(400, {error: "bad request"});
        if (NAMES.includes(d.what)) count(d.what);
        return say(200, {ok: true});
      }
      if (get && path == "/") {
        count(/Mobi/.test(agent) ? "opened on a phone" : "opened on a computer");
        return file(env, url, "/d/app", "text/html", POLICY.app);
      }
      if (get && /^\/d\/(books|[01]-\d{1,2}(-text)?)\.json$/.test(path)) return file(env, url, path, "application/json", null, {"Cache-Control": "private, max-age=600"});
      return get || req.method == "POST" ? say(404, {error: "This isn't part of the demo."}) : say(405, {error: "no"});
    } catch { return say(500, {error: "Something went wrong."}); }
  }
};
