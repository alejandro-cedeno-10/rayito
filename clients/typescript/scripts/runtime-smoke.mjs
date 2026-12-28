/**
 * Humo del paquete construido en el Node más antiguo que admite `engines`
 * (CI lo corre con 20.0.0): las entradas cargan en ESM y CJS, `await using`
 * encuentra su método en cada clase y la CLI arranca. Sin AWS.
 */
import assert from "node:assert/strict";
import { execFileSync } from "node:child_process";
import { createRequire } from "node:module";
import { fileURLToPath } from "node:url";

const require = createRequire(import.meta.url);
const DISPOSABLE = { index: ["Sandbox", "SandboxPool"], e2b: ["Sandbox"] };

for (const [entry, classes] of Object.entries(DISPOSABLE)) {
  const modules = [await import(`../dist/${entry}.mjs`), require(`../dist/${entry}.cjs`)];
  for (const loaded of modules) {
    for (const name of classes) {
      const { prototype } = loaded[name];
      assert.equal(typeof prototype[Symbol.asyncDispose], "function", `${entry}: ${name}`);
      assert.equal(Object.hasOwn(prototype, "undefined"), false, `${entry}: ${name}`);
    }
  }
}

const cli = fileURLToPath(new URL("../dist/cli.mjs", import.meta.url));
const version = execFileSync(process.execPath, [cli, "--version"], { encoding: "utf8" }).trim();
assert.match(version, /^rayito \d+\.\d+\.\d+/);
console.log(`runtime smoke OK: node ${process.version}, ${version}`);
