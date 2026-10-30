# adding-police-to-emergence-world

Read `CONTEXT.md` for vocabulary and `docs/adr/` for decisions.

## Security-critical paths

A bug in any of these breaks the paper's core claim. Changes to them route
to `developer-heavy` and `security-reviewer-heavy`.

- The action type schema checker.
- The code that signs and sends pk4 entries.
- The crime budget counter (check-and-act must be atomic).
