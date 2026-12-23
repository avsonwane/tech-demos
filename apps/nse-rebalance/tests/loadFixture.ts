import { readFileSync } from "node:fs"
import { join } from "node:path"
import { decodeSnapshot, type Snapshot, type SnapshotMeta } from "../src/engine/snapshot"

const root = join(import.meta.dir, "..")

export function loadFixtureSnapshot(): Snapshot {
  const meta = JSON.parse(readFileSync(join(root, "public/data/prices-meta.json"), "utf8")) as SnapshotMeta
  const universe = JSON.parse(readFileSync(join(root, "public/data/universe.json"), "utf8")) as Record<
    string,
    string
  >
  const buf = readFileSync(join(root, "public/data/prices.f64"))
  return decodeSnapshot(meta, buf.buffer.slice(buf.byteOffset, buf.byteOffset + buf.byteLength), universe)
}

export function loadResults() {
  return JSON.parse(readFileSync(join(root, "tests/fixtures/results.json"), "utf8"))
}
