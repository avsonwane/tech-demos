import { spawn, type ChildProcess } from "node:child_process"
import { existsSync, readFileSync } from "node:fs"
import { join } from "node:path"

function loadEnv(file: string): void {
  if (!existsSync(file)) return
  for (const line of readFileSync(file, "utf8").split("\n")) {
    const trimmed = line.trim()
    if (!trimmed || trimmed.startsWith("#") || !trimmed.includes("=")) continue
    const index = trimmed.indexOf("=")
    const key = trimmed.slice(0, index).trim()
    let value = trimmed.slice(index + 1).trim()
    if (
      (value.startsWith('"') && value.endsWith('"')) ||
      (value.startsWith("'") && value.endsWith("'"))
    ) {
      value = value.slice(1, -1)
    }
    if (key && process.env[key] === undefined) process.env[key] = value
  }
}

const appRoot = join(import.meta.dirname, "..")
const sidecar = join(appRoot, "sidecar")
const python = join(sidecar, ".venv", "bin", "python")
const binPath = `${join(appRoot, "node_modules", ".bin")}:${process.env.PATH ?? ""}`

function run(command: string, args: string[]): Promise<void> {
  return new Promise((resolve, reject) => {
    const child = spawn(command, args, { cwd: appRoot, stdio: "inherit" })
    child.on("error", reject)
    child.on("exit", (code) => {
      if (code === 0) resolve()
      else reject(new Error(`${command} ${args.join(" ")} exited ${code}`))
    })
  })
}

async function pythonReady(): Promise<boolean> {
  if (!existsSync(python)) return false
  return new Promise((resolve) => {
    const check = spawn(
      python,
      ["-c", "import fastapi, uvicorn, auto_ontology; from auto_ontology.connectors.registry import create_connector"],
      { stdio: "ignore" },
    )
    check.on("exit", (code) => resolve(code === 0))
    check.on("error", () => resolve(false))
  })
}

async function ensurePython(): Promise<void> {
  if (await pythonReady()) return
  console.log("Installing the Python sidecar (Auto Ontology 1.3.0). This needs python3-dev to build twofish.")
  if (!existsSync(python)) {
    await run("uv", ["venv", join(sidecar, ".venv")])
  }
  await run("uv", ["pip", "install", "--python", python, "-r", join(sidecar, "requirements.txt")])
}

await ensurePython()
loadEnv(join(appRoot, ".env"))

function present(name: string): string {
  return process.env[name] ? `${name} is set.` : `${name} is not set.`
}
console.log(present("ANTHROPIC_API_KEY"))
console.log(present("GEMINI_API_KEY"))
console.log(present("SOURCE_DATABASE_URL"))
console.log(present("ONTOLOGY_STORE_URL"))
if (!process.env.SOURCE_DATABASE_URL || !process.env.ONTOLOGY_STORE_URL) {
  console.log("Without both database URLs the page stays on the bundled SQLite sample.")
}

const children: ChildProcess[] = []

function start(command: string, args: string[], cwd: string): ChildProcess {
  const child = spawn(command, args, {
    cwd,
    stdio: "inherit",
    env: { ...process.env, PATH: binPath },
  })
  children.push(child)
  return child
}

let stopped = false
function shutdown(code = 0): void {
  if (stopped) return
  stopped = true
  for (const child of children) {
    if (child.exitCode === null) child.kill("SIGTERM")
  }
  process.exit(code)
}

process.on("SIGINT", () => shutdown(0))
process.on("SIGTERM", () => shutdown(0))

const api = start(python, ["-m", "uvicorn", "app:app", "--host", "127.0.0.1", "--port", "8013"], sidecar)
const web = start("vite", ["--host", "127.0.0.1", "--port", "5177", "--strictPort"], appRoot)

for (const child of [api, web]) {
  child.on("exit", (code) => {
    if (!stopped) shutdown(code ?? 1)
  })
}
