import test from "node:test";
import assert from "node:assert/strict";
import { archiveCandidate, enqueue, queueKey, readQueue } from "../src/lib/researchQueue.ts";
import type { ValueCandidate } from "../src/api/research.ts";
function storage() {
  const data = new Map<string, string>();
  return { getItem: (k: string) => data.get(k) ?? null, setItem: (k: string, v: string) => { data.set(k, v); } };
}
const now = new Date("2026-11-08T09:00:00Z");
const candidate = (symbol = "600100"): ValueCandidate => ({
  symbol, name: "测试企业", rank: 1, score: 1/3, price: 10, data_as_of: "2026-11-06",
  quote_time: "20261106150000", source: "测试用公开源", pb: .5, pe_ttm: null, total_cap: null,
  turnover: null, amount: null, industry: "UNKNOWN", parent_profit: null, operating_cashflow: null,
  prior_parent_profit: null, financial_period: null, prior_period: null, profit_notice: null, cashflow_notice: null,
  quality: "证据不足", signals: ["低PB待核验"], thesis: "初筛理由", risk: "减值风险", invalidation: "核实失败",
  tradable: {status: "有成交", note: "不保证成交"}, rule_version: "value-screen-1", is_demo: false,
});
test("two confirmed persist; unselected third never enters; restart and duplicates retain first snapshot", () => {
  const s = storage(), a = candidate(), b = candidate("600101"), third = candidate("600102");
  enqueue(s, "live_backend", [a,b], now);
  assert.deepEqual(readQueue(s, "live_backend").map(e => e.candidate.symbol), [a.symbol,b.symbol]);
  assert.ok(!readQueue(s, "live_backend").some(e => e.candidate.symbol === third.symbol));
  enqueue(s, "live_backend", [{...a, price:11, thesis:"新快照"}], now);
  const entries = readQueue(s, "live_backend");
  assert.equal(entries.length,2); assert.equal(entries[0].candidate.price,10); assert.equal(entries[0].candidate.thesis,"初筛理由");
});
test("archive is recoverable, re-add retains first reason and leaves valuation drafts intact", () => {
  const s = storage(); s.setItem("ios3.worksheet.600100", "existing worksheet");
  enqueue(s,"live_backend",[candidate()],now);
  assert.equal(archiveCandidate(s,"live_backend","600100")[0].active,false);
  assert.equal(s.getItem("ios3.worksheet.600100"),"existing worksheet");
  assert.equal(enqueue(s,"live_backend",[{...candidate(),thesis:"new"}],now)[0].candidate.thesis,"初筛理由");
});
test("quota/storage errors never claim success", () => {
  const s=storage(), bad={...s,setItem:()=>{throw new Error("quota");}};
  assert.throws(()=>enqueue(bad,"live_backend",[candidate()],now),/quota/);
  assert.equal(s.getItem(queueKey("live_backend")),null);
});
test("corrupt and unknown versions are preserved, never reset", () => {
  for(const raw of ["broken",'{"version":2,"entries":[]}','{"version":1,"entries":[{}]}']) {
    const s=storage();s.setItem(queueKey("live_backend"),raw);
    assert.throws(()=>enqueue(s,"live_backend",[candidate()],now));assert.equal(s.getItem(queueKey("live_backend")),raw);
  }
});
test("demo, future, stale, nonfinite, empty or disconnected selections cannot enter real queue", () => {
  for(const c of [{...candidate(),is_demo:true},{...candidate(),data_as_of:"2026-11-09"},{...candidate(),data_as_of:"2026-10-01"},{...candidate(),price:NaN}]) assert.throws(()=>enqueue(storage(),"live_backend",[c],now));
  assert.throws(()=>enqueue(storage(),"live_backend",[],now));
  assert.throws(()=>enqueue(storage(),"design_fixture",[candidate()],now));
  assert.throws(()=>enqueue(storage(),"backend_unavailable",[candidate()],now));
  assert.notEqual(queueKey("design_fixture"),queueKey("live_backend"));
});
