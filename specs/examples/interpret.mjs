// A small oracle for the published examples. Input is an already permitted snapshot.
// Bounds are fixture safeguards, not application limits.
function expand(sequence, definitions, stack = [], result = []) {
  if (!Array.isArray(sequence) || !sequence.length) throw Error("Expected a nonempty sequence")
  for (const step of sequence) {
    if (step.use) {
      if (!Object.hasOwn(definitions, step.use)) throw Error("Unknown definition " + step.use)
      if (stack.includes(step.use)) throw Error("Recursive definition " + [...stack, step.use].join(" → "))
      expand(definitions[step.use], definitions, [...stack, step.use], result)
    } else {
      if (!["parent", "child", "recognized"].includes(step.go)) throw Error("Unsupported step " + step.go)
      if (result.length >= 32) throw Error("Example step limit reached")
      result.push(step)
    }
  }
  return result
}

function neighbours(graph, vocabulary, from, step) {
  if (step.go === "recognized") {
    return graph.recognized
      .filter(e => e.scope === vocabulary.scope && e.kind === step.kind && (e.a === from || e.b === from))
      .map(e => ({ id: e.id, to: from === e.a ? e.b : e.a }))
  }
  const origin = step.go === "parent" ? "child" : "parent"
  return graph.parents
    .filter(e => e[origin] === from && vocabulary.bases.includes(e.basis) && (!step.role || e.role === step.role))
    .map(e => ({ id: e.id, to: e[step.go] }))
}

export function interpret(graph, vocabulary, focus) {
  if (graph.scope !== vocabulary.scope || !Object.hasOwn(graph.people, focus)) return []
  const matches = new Map()
  let budget = 10000
  for (const category of vocabulary.categories) {
    for (const [branch, sequence] of Object.entries(category.branches)) {
      let paths = [{ people: [focus], edges: [] }]
      for (const step of expand(sequence, vocabulary.definitions)) {
        const next = []
        for (const path of paths) {
          const from = path.people.at(-1)
          for (const { id, to } of neighbours(graph, vocabulary, from, step)) {
            if (--budget < 0) throw Error("Example traversal limit reached")
            if (path.people.includes(to) || !Object.hasOwn(graph.people, to)) continue
            if (step.sex && graph.people[to].sex !== step.sex) continue
            next.push({ people: [...path.people, to], edges: [...path.edges, id] })
          }
        }
        paths = next
      }
      for (const path of paths) {
        const target = path.people.at(-1)
        const key = JSON.stringify([category.id, target])
        if (!matches.has(key)) matches.set(key, { category: category.id, target, proofs: [] })
        matches.get(key).proofs.push({ branch, ...path })
      }
    }
  }
  return Array.from(matches.values())
}
