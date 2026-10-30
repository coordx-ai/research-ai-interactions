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
