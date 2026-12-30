# Working on Midzi

Read [README.md](README.md), [the backlog](docs/backlog.md) and the active release spec before making changes. Follow the [delivery workflow](docs/delivery.md).

- Work in small, demonstrable increments. Cite the story and acceptance IDs. Specify changes in behaviour and write a failing example before implementing them.
- Keep the product spec, domain and privacy rules, release plan, tests and documentation aligned in the same change. Record decisions in [the register](docs/decisions.md).
- Keep people independent of accounts and family membership. Model facts and evidence separately from interpreted terms. Do not hard-code a cultural vocabulary or infer parent roles.
- Enforce membership and visibility before graph queries or rendering. Relatives propose changes. Stewards review them. Treat unknown life status as living for disclosure.
- Use synthetic records only in tests, documentation and screenshots. Never commit backups, private family details or credentials.
- Run `npm run check` from the root. Run `npm run test:browser` for user-facing changes and inspect both phone and desktop evidence. See [local setup](docs/running.md). Record what ran and what remains unverified. Never mark a story shipped on documentation checks alone.
