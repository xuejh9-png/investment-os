/** pyproject.toml is the product version source; all package versions are derived. */
import { readFileSync, writeFileSync, realpathSync } from "node:fs";
import { fileURLToPath } from "node:url";
import { execFileSync } from "node:child_process";

const root = fileURLToPath(new URL("../../", import.meta.url));
const read = (path) => readFileSync(new URL(path, new URL("../../", import.meta.url)), "utf8");
const project = read("pyproject.toml").split(/^\[project\]\s*$/m)[1]?.split(/^\[/m)[0];
const pythonVersion = project?.match(/^version\s*=\s*"([^"]+)"/m)?.[1];
const match = pythonVersion?.match(/^(\d+)\.(\d+)\.(\d+)(?:\.dev(\d+))?$/);
if (!match) throw new Error("pyproject.toml product version must be X.Y.Z or X.Y.Z.devN");
const core = `${match[1]}.${match[2]}.${match[3]}`;
export const VERSION = {
  python: pythonVersion,
  semver: core + (match[4] === undefined ? "" : `-dev.${match[4]}`),
  product: `${match[1]}.${match[2]}${match[3] === "0" ? "" : `.${match[3]}`}${match[4] === undefined ? "" : "-dev"}`,
};

export function syncVersions(write = false) {
  const mismatches = [];
  const update = (path, next) => {
    if (read(path) === next) return;
    mismatches.push(path);
    if (write) writeFileSync(new URL(path, new URL("../../", import.meta.url)), next);
  };
  for (const dir of ["frontend", "desktop"]) {
    for (const filename of ["package.json", "package-lock.json"]) {
      const path = `${dir}/${filename}`, value = JSON.parse(read(path));
      value.version = VERSION.semver;
      if (filename === "package-lock.json") value.packages[""].version = VERSION.semver;
      update(path, JSON.stringify(value, null, 2) + "\n");
    }
  }
  const configPath = "desktop/src-tauri/tauri.conf.json", config = JSON.parse(read(configPath));
  config.version = VERSION.semver;
  update(configPath, JSON.stringify(config, null, 2) + "\n");
  for (const path of ["desktop/src-tauri/Cargo.toml", "desktop/src-tauri/Cargo.lock"]) {
    const original = read(path);
    const pattern = /(\[(?:package|\[package\])\]\s*\nname = "investment-os"\s*\nversion = ")[^"]+("[\s\S]*)/;
    if (!pattern.test(original)) throw new Error(`Cannot locate product package in ${path}`);
    update(path, original.replace(pattern, (_all, before, after) => before + VERSION.semver + after));
  }
  const init = "investment_os/__init__.py";
  update(init, read(init).replace(/^__version__ = "[^"]+"/m, `__version__ = "${VERSION.python}"`));
  if (mismatches.length && !write) throw new Error(`Version mismatch: ${mismatches.join(", ")}. Run node scripts/version.mjs --write in frontend.`);
}

export function buildInfo() {
  syncVersions();
  return {
    productVersion: VERSION.product,
    version: VERSION.semver,
    commit: execFileSync("git", ["rev-parse", "HEAD"], { cwd: root, encoding: "utf8" }).trim(),
    builtAt: new Date().toISOString(),
    // dist is the output being replaced, not an uncommitted source change.
    dirty: execFileSync("git", ["status", "--porcelain", "--untracked-files=all", "--", ".", ":(exclude)frontend/dist"], { cwd: root, encoding: "utf8" }).trim().length > 0,
  };
}

/**
 * True when this file is the CLI entry point.
 *
 * Compared through realpath on both sides: `import.meta.url` is already the physical
 * path (Node resolves symlinks when loading ESM), so comparing it against a symlinked
 * `argv[1]` silently returned false. That made `--semver` print nothing and `--write`
 * skip syncing whenever the repo was entered through a compatibility symlink.
 */
export function invokedDirectly() {
  if (!process.argv[1]) return false;
  try {
    const self = realpathSync(fileURLToPath(import.meta.url));
    return realpathSync(process.argv[1]) === self;
  } catch {
    return false;
  }
}

if (invokedDirectly()) {
  if (process.argv.includes("--semver")) console.log(VERSION.semver);
  else { syncVersions(process.argv.includes("--write")); console.log(`Investment OS ${VERSION.product}: package versions match ${VERSION.semver}`); }
}
