// Totals per day and nothing else: no addresses, no visitors, no questions, no times. It has no address of its own; only guard.js can reach it, and that passes on names from fixed lists.
import { DurableObject } from "cloudflare:workers";
export class Counts extends DurableObject {
  constructor(ctx, env) {
    super(ctx, env);
    ctx.storage.sql.exec("create table if not exists total(day text, name text, n int, primary key(day, name))");
  }
  add(name) {
    this.ctx.storage.sql.exec("insert into total values(?,?,1) on conflict do update set n=n+1", new Date().toISOString().slice(0, 10), String(name).slice(0, 80));
  }
  totals() {
    const out = {};
    for (const r of this.ctx.storage.sql.exec("select day,name,n from total")) (out[r.day] ||= {})[r.name] = r.n;
    return out;
  }
}
export default { fetch: () => new Response(null, {status: 404}) };
