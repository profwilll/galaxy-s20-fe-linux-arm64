// Exercise an offline ARM64 build and hand a real database to Python.
"use strict"
const assert = require("node:assert/strict")
const fs = require("node:fs")
const { execFileSync } = require("node:child_process")
const { createHash } = require("node:crypto")
const path = require("node:path")

assert.equal(process.arch, "arm64")
assert.equal(process.cwd(), "/tmp/workload")
assert.ok(process.getuid() >= 61184)
const pins = require("./native/native.json").a
assert.equal(pins.length, 9)
const dependencies = {}
for (const { name, version, integrity } of pins) {
  const file = path.join("native", name.split("/").pop() + "-" + version + ".tgz")
  const digest = createHash("sha512").update(fs.readFileSync(file)).digest("base64")
  assert.equal("sha512-" + digest, integrity)
  dependencies[name] = "file:" + file
}
fs.writeFileSync("package.json", JSON.stringify({ name: "r8q-physical", private: true, dependencies }))
const flags = ["--offline", "--no-audit", "--no-fund", "--ignore-scripts", "--no-update-notifier"]
execFileSync("npm", ["install", "--package-lock-only", ...flags])
const lock = fs.readFileSync("package-lock.json", "utf8")
const { packages } = JSON.parse(lock)
assert.equal(Object.keys(packages).length, pins.length + 1)
for (const row of pins) assert.equal(packages["node_modules/" + row.name].integrity, row.integrity)
execFileSync("npm", ["ci", ...flags])
assert.equal(fs.readFileSync("package-lock.json", "utf8"), lock)
const input = "const sum: number = 17 + 25; console.log(sum);"
const swc = require("@next/swc-linux-arm64-gnu")
assert.equal(swc.getTargetTriple(), "aarch64-unknown-linux-gnu")
const options = Buffer.from(JSON.stringify({ jsc: { parser: { syntax: "typescript" } } }))
const { code } = swc.transformSync(input, false, options)
const script = execFileSync("node_modules/@esbuild/linux-arm64/bin/esbuild", ["--minify"], { input: code })
const total = execFileSync(process.execPath, ["-"], { input: script, encoding: "utf8" }).trim()
assert.equal(total, "42")
assert.ok(require("@rollup/rollup-linux-arm64-gnu").parse(code, false, false).length > 0)
const sql = require("@libsql/linux-arm64-gnu")
const db = sql.databaseOpen("build.db", "", "aes256cbc", "", 0, "")
try {
  sql.databaseExecSync.call(db, "CREATE TABLE builds(total INTEGER)")
  sql.databaseExecSync.call(db, "INSERT INTO builds VALUES (" + total + ")")
} finally {
  sql.databaseClose.call(db)
}
console.log("ARM64 npm ci, SWC, esbuild, Rollup and libSQL passed")
