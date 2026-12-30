import { existsSync, readFileSync, readdirSync } from "node:fs"
import { dirname, join, resolve } from "node:path"
import { fileURLToPath } from "node:url"

const root = fileURLToPath(new URL("../", import.meta.url))
const read = file => readFileSync(join(root, file), "utf8")
const errors = []
function check(ok, message) {
  if (!ok) errors.push(message)
}

// The Markdown tables are the single editable source of IDs and relationships.
function rows(file, pattern, columns) {
  const entries = new Map()
  let release
  for (const [index, line] of read(file).split("\n").entries()) {
    const heading = /^## (R\d+) · /.exec(line)
    if (heading) release = heading[1]
    if (!line.startsWith("|") || /^\|\s*(ID|Story|---)/.test(line)) continue
    const location = file + ":" + (index + 1)
    const [id, ...cells] = line.slice(1, -1).split("|").map(value => value.trim())
    check(pattern.test(id), location + " invalid ID " + id)
    check(!entries.has(id), location + " duplicate " + id)
    check(line.endsWith("|") && cells.length === columns - 1 && cells.every(Boolean),
      location + " expected " + columns + " nonempty columns")
    entries.set(id, { cells, release })
  }
  check(entries.size > 0, file + " has no entries")
  return entries
}

const requirements = rows("docs/specification.md", /^(N?FR)-\d{2,}$/, 3)
const stories = rows("docs/backlog.md", /^MID-\d{3,}$/, 6)
const scenarios = rows("specs/acceptance.md", /^AC-\d{3,}$/, 4)
const states = ["Planned", "Ready", "Active", "Verified", "Shipped"]
const usedRequirements = new Set()
const usedScenarios = new Set()
const releases = new Set()
const preceding = new Set()
const refs = (value = "") => value.split(",").map(id => id.trim())

for (const [story, { release, cells }] of stories) {
  const [state, , scope, dependencies, acceptance] = cells
  check(release, story + " missing release heading")
  releases.add(release)
  check(states.includes(state), story + " invalid state " + state)
  for (const id of refs(scope)) {
    check(requirements.has(id), story + " unknown requirement " + id)
    usedRequirements.add(id)
  }
  if (dependencies !== "—") {
    for (const id of refs(dependencies)) {
      check(preceding.has(id), story + " dependency must be an earlier story " + id)
      if (state !== "Planned") {
        check(["Verified", "Shipped"].includes(stories.get(id)?.cells[0]), story + " unfinished dependency " + id)
      }
    }
  }
  for (const id of refs(acceptance)) {
    check(scenarios.has(id), story + " unknown scenario " + id)
    check(scenarios.get(id)?.release === release, story + " scenario in different release " + id)
    usedScenarios.add(id)
  }
  preceding.add(story)
}
for (const id of requirements.keys()) check(usedRequirements.has(id), "Unplanned requirement " + id)
for (const id of scenarios.keys()) check(usedScenarios.has(id), "Unassigned scenario " + id)

function checkLinks(file) {
  for (const [, target] of read(file).matchAll(/\]\(([^)]+)\)/g)) {
    if (/^(?:https?:|mailto:|#)/.test(target)) continue
    const path = resolve(root, dirname(file), target.split("#")[0])
    check(path.startsWith(root) && existsSync(path), file + " broken local link " + target)
  }
}
for (const file of ["README.md", "AGENTS.md", ".github/pull_request_template.md"]) checkLinks(file)
for (const dir of ["docs", "specs"]) {
  for (const file of readdirSync(join(root, dir), { recursive: true })) {
    if (file.endsWith(".md")) checkLinks(join(dir, file))
  }
}

if (errors.length) {
  console.error(errors.join("\n"))
  process.exitCode = 1
} else {
  console.log("Verified", requirements.size, "requirements,", stories.size, "stories,",
    scenarios.size, "scenarios and", releases.size, "releases. Local documentation links resolve.")
}
