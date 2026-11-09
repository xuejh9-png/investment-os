import test from "node:test";
import assert from "node:assert/strict";
import { VERSION, syncVersions, buildInfo } from "../scripts/version.mjs";

test("all product packages match the single version source", () => {
  assert.doesNotThrow(() => syncVersions());
  assert.match(VERSION.semver, /^\d+\.\d+\.\d+(?:-dev\.\d+)?$/);
  assert.equal(VERSION.python.includes(".dev"), VERSION.product.endsWith("-dev"));
});
test("build identity contains an actual commit, build date and explicit dirty state", () => {
  const info = buildInfo();
  assert.match(info.commit, /^[a-f0-9]{40}$/);
  assert.ok(!Number.isNaN(Date.parse(info.builtAt)));
  assert.equal(typeof info.dirty, "boolean");
});
