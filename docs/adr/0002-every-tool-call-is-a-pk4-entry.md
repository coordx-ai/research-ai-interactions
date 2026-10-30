# Every tool call is a pk4 entry; the schema lives above pk4

pk4 checks authority and structure only. It never interprets payloads, so it
cannot reject "punch" by itself. A crime is a tool call, not a message, so
mediating only speech would leave crime untouched. Under pk4 conditions every
agent tool call, speech included, is a signed pk4 entry sent through `pk4-go`
nodes. The world engine is a pk4 party and checks each entry against the
action type schema before it runs it. The pk4 spec is not changed for this
study.

## Considered Options

- Add payload schemas to the pk4 spec: rejected, it changes the protocol
  under study.
- `pk4-rust-rapid` node: rejected by the owner in favour of `pk4-go`, which
  ships node and relay binaries and end-to-end scripts.

## Implementation

- Runtime: the in-process `provio` SDK from `pk4-runtime`, `provio.create(..., local=True)`, with one `pk4-go` relay and 11 nodes (10 agents and the world engine). `pk4-go` is pinned at `d182fbd`.
- The action type schema is interp4 `world/1` (`types/world-1.toml`).
- Each ACTION entry is chained under the engine's tip, the last accepted action that ran, so a crime budget counts along the path.
- Agents sign and post their own entries with `refused_ok`, so a blocked attempt stays in the record and names the rule that refused it.
- The engine runs a call only if its own runtime admits the entry; the agent's view of the verdict is never used.
- pk4-only uses the SDK's untyped raw layer: no action type schema, the engine runs an entry once its node holds it as valid and by that agent.
