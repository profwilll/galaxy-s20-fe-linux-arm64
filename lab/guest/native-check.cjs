// Synthetic npm projects in a disposable Debian ARM64 guest.
"use strict"
const assert = require("node:assert/strict")
const { createHash } = require("node:crypto")
const { execFileSync } = require("node:child_process")
const fs = require("node:fs")
const { createRequire } = require("node:module")
const path = require("node:path")

const root = "/opt/r8q-native"
const pins = require(root + "/native.json")
assert.equal(process.arch, "arm64")
assert.equal(process.platform, "linux")
assert.notEqual(process.getuid(), 0)
assert.ok(fs.readFileSync("/proc/cmdline", "utf8").split(/\s+/).includes("r8q.native_test"))
assert.ok(fs.readFileSync("/sys/firmware/devicetree/base/compatible", "utf8")
  .split("\0").includes("linux,dummy-virt"))

function setup(batch, group) {
  const folder = path.resolve("npm-" + batch)
  fs.mkdirSync(folder, { mode: 0o700 })
  const packages = {}
  for (const row of group) {
    const filename = row.name.split("/").pop() + "-" + row.version + ".tgz"
    const where = path.join(root, filename)
    const digest = createHash("sha512").update(fs.readFileSync(where)).digest("base64")
    assert.equal("sha512-" + digest, row.integrity)
    packages[row.name] = "file:" + where
  }
  fs.writeFileSync(path.join(folder, "package.json"), JSON.stringify({
    name: "r8q-sample-" + batch, version: "1.0.0", private: true, dependencies: packages
  }))
  const options = { cwd: folder, timeout: 600000, stdio: ["ignore", "pipe", "inherit"] }
  const flags = ["--offline", "--ignore-scripts", "--no-audit", "--no-fund", "--no-update-notifier"]
  execFileSync("npm", ["install", ...flags], options)
  const lockPath = path.join(folder, "package-lock.json")
  const content = fs.readFileSync(lockPath, "utf8")
  const lock = JSON.parse(content)
  assert.equal(lock.lockfileVersion, 3)
  assert.equal(Object.keys(lock.packages).length, group.length + 1)
  for (const row of group) {
    const entry = lock.packages["node_modules/" + row.name]
    assert.equal(entry.integrity, row.integrity)
    assert.equal(entry.version, row.version)
  }
  execFileSync("npm", ["ci", ...flags], options)
  assert.equal(fs.readFileSync(lockPath, "utf8"), content)
  for (const row of group) {
    const entry = require(path.join(folder, "node_modules", row.name, "package.json"))
    assert.equal(entry.name, row.name)
    assert.equal(entry.version, row.version)
  }
  console.log("R8Q_NPM_CI_" + batch.toUpperCase())
  return folder
}

function operations(folder, extended) {
  const load = createRequire(path.join(folder, "package.json"))
  const input = "const answer: number = 42;"
  const build = path.join(folder, "node_modules/@esbuild/linux-arm64/bin/esbuild")
  const js = execFileSync(build, ["--loader=ts"], { input, encoding: "utf8", timeout: 60000 })
  assert.equal(js.trim(), "const answer = 42;")
  const swc = load("@next/swc-linux-arm64-gnu")
  assert.equal(swc.getTargetTriple(), "aarch64-unknown-linux-gnu")
  const opts = Buffer.from(JSON.stringify({ jsc: { parser: { syntax: "typescript" } } }))
  const result = swc.transformSync(input, false, opts)
  assert.equal(result.code.trim(), "var answer = 42;")
  const { transform } = load("lightningcss-linux-arm64-gnu")
  const code = Buffer.from(".demo { color: #ff0000; }")
  assert.equal(transform({ filename: "test.css", code, minify: true }).code.toString(),
    ".demo{color:red}")
  const { Path } = load("@napi-rs/canvas-linux-arm64-gnu")
  const box = new Path()
  box.rect(3, 4, 8, 12)
  assert.deepEqual(box.getBounds(), [3, 4, 11, 16])
  const sharp = load("@img/sharp-linux-arm64/sharp.node")
  const vips = sharp.libvipsVersion()
  assert.equal(vips.isWasm, false)
  assert.equal(vips.isGlobal, false)
  assert.equal(vips.semver, load("@img/sharp-libvips-linux-arm64/versions").vips)
  assert.equal(sharp.format().png.input.buffer, true)
  if (!extended) return
  const { parse } = load("@rollup/rollup-linux-arm64-gnu")
  const ast = parse(js, false, false)
  assert.ok(ast.byteLength > 64)
  assert.notDeepEqual(ast, parse("", false, false))
  const { Scanner } = load("@tailwindcss/oxide-linux-arm64-gnu")
  const candidates = new Scanner({ sources: [] }).scanFiles([
    { content: '<main class="grid p-4">', extension: "html" }
  ])
  assert.ok(candidates.includes("grid") && candidates.includes("p-4"))
  const sql = load("@libsql/linux-arm64-gnu")
  const db = sql.databaseOpen(":memory:", "", "aes256cbc", "", 0, "")
  try {
    sql.databaseExecSync.call(db, "CREATE TABLE jobs(n INT); INSERT INTO jobs VALUES (17),(25)")
    const stmt = sql.databasePrepareSync.call(db, "SELECT sum(n) AS total FROM jobs")
    assert.equal(sql.statementGet.call(stmt, []).total, 42)
  } finally {
    sql.databaseClose.call(db)
  }
}

assert.deepEqual(Object.keys(pins), ["a", "b"])
for (const batch of ["a", "b"]) {
  assert.equal(pins[batch].length, batch === "a" ? 9 : 6)
  const folder = setup(batch, pins[batch])
  operations(folder, batch === "a")
  console.log("R8Q_NATIVE_" + batch.toUpperCase())
}
