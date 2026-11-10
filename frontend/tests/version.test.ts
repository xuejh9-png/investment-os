import test from "node:test";
import assert from "node:assert/strict";
import { mkdtempSync, symlinkSync, rmSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { execFileSync } from "node:child_process";
import { fileURLToPath } from "node:url";
import { VERSION, syncVersions, buildInfo, invokedDirectly } from "../scripts/version.mjs";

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
test("importing the module is not treated as running the CLI", () => {
  assert.equal(invokedDirectly(), false);
});
test("CLI works when the repo is entered through a symlinked directory", () => {
  // The install layout reaches the source tree through a compatibility symlink
  // (`~/Desktop/Investment OS` -> workbench/源码). argv[1] then carries the symlink
  // while import.meta.url is already resolved, so a naive URL comparison skipped the
  // entry point: --semver printed nothing and --write silently did not sync.
  const frontend = fileURLToPath(new URL("..", import.meta.url));
  const dir = mkdtempSync(join(tmpdir(), "investment-os-version-"));
  try {
    const linked = join(dir, "frontend");
    symlinkSync(frontend, linked);
    const out = execFileSync(process.execPath, [join(linked, "scripts/version.mjs"), "--semver"], {
      encoding: "utf8",
    }).trim();
    assert.equal(out, VERSION.semver);
  } finally {
    rmSync(dir, { recursive: true, force: true });
  }
});
