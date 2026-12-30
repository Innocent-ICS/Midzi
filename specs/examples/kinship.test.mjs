import assert from "node:assert/strict"
import { readFileSync } from "node:fs"
import { test } from "node:test"
import { interpret } from "./interpret.mjs"

const read = name => JSON.parse(readFileSync(new URL(name, import.meta.url)))
const family = read("family.json")
const terms = read("terms.json")
const run = (graph = family, rules = terms, focus = "tariro") => interpret(graph, rules, focus)
const targets = (result, category) => result.filter(r => r.category === category).map(r => r.target).sort()

test("AC-401 · two meanings share one word but return distinct groups", () => {
  assert.equal(new Set(terms.categories.map(c => c.label)).size, 1)
  assert.deepEqual(targets(run(), "sekuru-1"), ["ben", "joe", "joram", "musa", "tendai"])
  assert.deepEqual(targets(run(), "sekuru-2"), ["simba", "tino"])
})

test("AC-401 · all six branches have the specified witnesses", () => {
  const paths = run().flatMap(m => m.proofs.map(p => p.branch + " " + p.people.join(" ")))
  assert.deepEqual(paths.sort(), [
    "A tariro farai joram",
    "A tariro rudo tendai",
    "B tariro rudo tendai chipo musa",
    "C tariro rudo tendai chipo maya sara ben",
    "D tariro rudo tendai joe",
    "E tariro rudo lindi simba",
    "E tariro rudo tendai simba",
    "F tariro rudo lindi simba tino",
    "F tariro rudo tendai simba tino"
  ])
})

test("AC-402 · changing the chosen parentage policy includes an adopted son", () => {
  assert.deepEqual(targets(run(family, { ...terms, bases: ["birth", "adoptive"] }), "sekuru-2"),
    ["ari", "simba", "tino"])
})

test("AC-403 · cousin and recognition routes work independently within one family", () => {
  const graph = structuredClone(family)
  graph.recognized[0].scope = "another-family"
  assert.deepEqual(targets(run(graph), "sekuru-1"), ["ben", "joram", "musa", "tendai"])
  const rules = structuredClone(terms)
  delete rules.categories[0].branches.C
  assert.deepEqual(targets(run(family, rules), "sekuru-1"), ["joe", "joram", "musa", "tendai"])
})

test("AC-405 · retain both shared parents as evidence and allow overlapping senses", () => {
  const graph = structuredClone(family)
  graph.recognized.push({ ...graph.recognized[0], id: "r02", a: "joram", b: "simba" })
  const matches = run(graph).filter(m => m.target === "simba")
  assert.equal(matches.length, 2)
  assert.deepEqual(matches.find(m => m.category === "sekuru-2").proofs.map(p => p.edges), [
    ["p01", "p03", "p11"], ["p01", "p05", "p12"]
  ])
})

test("AC-405 · no self or repeated person, even after changing perspective", () => {
  assert.deepEqual(targets(run(family, terms, "rudo"), "sekuru-2"), [])
  for (const focus of Object.keys(family.people)) {
    for (const match of run(family, terms, focus)) {
      assert.notEqual(match.target, focus)
      for (const proof of match.proofs) assert.equal(new Set(proof.people).size, proof.people.length)
    }
  }
})

test("AC-406 · missing evidence cannot be inferred from roles, names or hidden links", () => {
  const graph = structuredClone(family)
  delete graph.people.tendai.sex
  graph.parents = graph.parents.filter(p => p.id !== "p14")
  assert.deepEqual(targets(run(graph), "sekuru-1"), ["joram"])
  assert.deepEqual(targets(run(graph), "sekuru-2"), ["simba"])
  assert.deepEqual(run(graph, terms, "unavailable"), [])
})

test("AC-406 · invalid, recursive and excessive routes fail explicitly", () => {
  const rules = structuredClone(terms)
  for (const [steps, error] of [
    [[{ use: "mothersBrother" }], /Recursive/],
    [[{ use: "missing" }], /Unknown/],
    [[{ go: "guess" }], /Unsupported/],
    [[], /nonempty/],
    [Array(33).fill({ go: "parent" }), /limit/]
  ]) {
    rules.definitions.brother = steps
    assert.throws(() => run(family, rules), error)
  }
})

test("AC-408 · a new term can use the paternal route without changing the original vocabulary", () => {
  const graph = structuredClone(family)
  const rules = {
    ...terms,
    categories: [{
      id: "paternal-uncle",
      label: "Father’s brother",
      branches: { paternal: [{ go: "parent", role: "father" }, { use: "brother" }] }
    }]
  }
  assert.deepEqual(targets(run(graph, rules), "paternal-uncle"), ["kuda"])
  delete graph.parents.find(p => p.id === "p02").role
  assert.deepEqual(run(graph, rules), [])
  assert.deepEqual(targets(run(), "sekuru-2"), ["simba", "tino"])
})
