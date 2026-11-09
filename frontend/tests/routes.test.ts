import test from "node:test";
import assert from "node:assert/strict";
import { NAV_ROUTES, parseHash, routeToHash } from "../src/lib/routes.ts";

test("retired quant deep links resolve to opportunities and cannot appear in navigation/search", () => {
  assert.ok(!NAV_ROUTES.some(r => String(r.name) === "quant" || r.label.includes("量化")));
  for (const hash of ["#/quant", "#quant", "#/quant/old-experiment"]) {
    assert.equal(routeToHash(parseHash(hash)), "#/opportunities");
  }
});
test("existing pages and research links retain their destinations", () => {
  for (const route of [...NAV_ROUTES, { name: "settings" as const }]) {
    assert.equal(parseHash(routeToHash(route)).name, route.name);
  }
  assert.deepEqual(parseHash("#/research/000538"), { name: "research", symbol: "000538" });
  assert.deepEqual(parseHash("#/research/%broken"), { name: "research" });
  assert.deepEqual(parseHash("#/unknown"), { name: "today" });
});
