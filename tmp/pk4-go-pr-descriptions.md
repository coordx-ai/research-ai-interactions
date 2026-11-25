# PR descriptions for pk4-go (draft, 2026-11-18)

Three PRs, each from `main`, each independent. The first one carries the overview.

---

# PR 1 of 3 — `fix/evidence-ask-one-holder`

**Title:** node: ask one evidence holder at a time in automatic recovery (U46)

## In one paragraph

In a long-running world with 14 nodes, every client call got slower as the nodes held more data: about 3 minutes per game hour at the start of a run and 10 to 15 minutes at the end. We traced it to three places where a node does work that grows with everything it holds. This PR fixes the largest one. The other two are #PR2 (cards) and #PR3 (export). With all three, the same 48-hour workload is flat within 30% from the first hour to the last, where before it was 4 to 5 times slower.

## The set-up we measured

- 14 `pk4-node` processes on one machine (10 agents, 3 organisations, 1 engine) and 1 relay.
- The engine opens one new typed object per game hour and admits the 13 others as members. So every hour each node gets a new object, new grants and new authors to verify.
- About 100 entries per game hour, each read back by the engine and by 2 or 3 other members.
- `--auto-evidence-interval 500ms` (#109). Everything below is from free synthetic runs with per-request timing and Go CPU profiles; no model was involved.

## What goes wrong (this PR)

A member cannot judge another member's entry until it holds that author's proof closure. `autoAskFrames` asks for it. Today it asks **every** eligible contact in the same scan:

```text
pending entry by author X in object O
  -> evidence request to contact 1, 2, 3, ... (up to autoEvMax per scan, the rest next scan)
  -> each holder answers with an evidence delivery
  -> every answer is retained as a delivery record (bDlvIn / bDlvSum)
```

Measured on one agent node:

| | Before | After |
|---|---|---|
| Evidence deliveries after 2 new objects | 126, from 13 senders | 18, from 1 sender |
| Per new object | about 63 (about 9 are needed) | about 9 |
| `observe.deliveries` response after 12 objects | 479 KB (1.5 KB at start) | — |
| Time for a client to post one entry, hour 0 -> hour 17 (20 calls per hour) | 0.26 s -> 1.90 s | 0.23 s -> 0.28 s |
| Agent-node CPU per call, hour 0 -> hour 17 | 1.3 s -> 5.7 s | 1.0 s -> 1.5 s |

The count follows objects x authors x responders, not entries (10 or 50 entries per object give the same 126). A 48-hour run reaches about 3,000 retained deliveries per node. The provio client lists all of a node's deliveries about 11 times per call (each node hint marks its accepted deliveries stale), so each call pays for the whole list again and again. The same fan-out also multiplies the requests every node must serve.

## The change

```diff
 for each pending target, per persona:
-  ask every eligible contact (until autoEvMax)
+  order the eligible contacts: never asked first, then least recently asked;
+    ties: the contact that delivered this persona's material for the key ring, then contact order
+  if the newest ask for this target is younger than autoEvStep (2 s): wait
+  else ask ONE contact
+  still pending and a holder is left -> judge it again next run (in-memory re-queue list),
+    so the next holder is asked after autoEvStep, not after a full cursor lap
```

Unchanged: the judgment, `mayAskEvidence` (Change 29), the `autoev:` stamps and `autoEvRetry`, `autoEvMax` per scan, the cursor. No stored name is added; the re-queue list is in memory.

Two points came out of review and testing, and both are in the code:

1. **Least recently asked, not a fixed order.** With a fixed order, a holder leaves the list only while its stamp is younger than `autoEvRetry`. Once a cursor lap takes longer than that, the first holder is asked again every time and the others never. A peer could take first place by delivering material and then stay silent. Now every holder is asked once before any is asked twice.
2. **Re-queue the waiting target.** Without it, the next holder is asked only when the cursor comes round again. In a 48-hour test that left 2 entries in 3,700 waiting more than 30 s for proof. With it: 4,800 calls, longest wait 4.2 s.

## Evidence

- Tests, each red before the change: `TestAutoEvAsksOneHolderAtATime`, `TestAutoEvAsksLeastRecentlyAsked`, `TestAutoEvFutureStampActsAsNow`, and the re-queue tests in `autoev_requeue_test.go` (next holder without a lap, re-queue conditions, no duplicates, cap, no starvation of the cursor walk).
- Mutations that turn a test red: no one-per-attempt; no `autoEvStep` wait; no deliverer-first tie-break; fixed order; no re-queue; unconditional re-queue.
- `TestAutoEvMaxPerScanAcrossContacts` was adapted: it assumed one frame's 19 contacts are all asked within 3 scans, which this PR forbids on purpose. It now uses 19 pending frames with 3 holders each and keeps its intent (at most `autoEvMax` asks per scan; every pair asked once in the end).
- STATUS: gofmt / vet / `go test -race ./internal/node` / `go test ./...` / journeys — TO FILL when run.

## Merge Danger

**Door:** two-way

**Blast Radius:** evidence-recovery latency

- A silent first holder now costs one `autoEvStep` (2 s, or one run when the interval is longer: 10 s at the default) per silent holder before the next is asked. Before, all were asked at once. This is the price of not collecting every holder's copy.
- A peer can make itself the first asked (deliver material, or an early contact id) but is then behind every other eligible holder; each identity delays recovery by one step, at most once per `autoEvRetry`.
- Per run: at most half of `autoEvBatch` and half of `autoEvMax` go to re-queued targets; the cursor walk keeps the rest.
- Draft PR #111 (visit only open work) touches the same function and needs a rebase after this one; its queue can then take over the re-queue.

## Not fixed here (found in the same profiles)

| What | Where | Size |
|---|---|---|
| Serving one evidence request lists all of `bHolds` and all of `bFrame` and runs `Authorised` for every non-content frame | `syncOnlyReplica` (via `evidenceScope`) | 12% of engine-node CPU at hour 16; grows with objects |
| Each card still lists the admitted members of every descriptor in it; `sendCard` does the same per card sent | `ownRow` -> `members` | grows with total entries |
| 14 other `tx.List(bFrame, nil)` scans | contact, delivery, custody, retention, sync, node | not on our hot path |
| Evidence deliveries are retained for good (about 9 per object per node after this PR) and `observe.deliveries` has no filter or paging | `obsDeliveries` | a slow rise remains: +0.6% per game hour |
| Every read is a serialized `Update` (`View` = `Update`) | `store` | background scans delay API reads |
| The client lists all deliveries on every stale refresh and makes 3 full-list observations per new delivery | pk4-runtime, `_learn_accepted` / `inbound_delivery` | separate repo |

---

# PR 2 of 3 — `fix/card-sender-lookup`

**Title:** node: find an unknown card sender by bHolds lookups

## Summary

`handleCard`, when the sender is unknown (R4, Change 23), must find the one counterparty that holds every descriptor whose row verified. It did so by building `cardRows` for **every** counterparty, and `cardRows` builds the own row of **every** held descriptor, which lists every admitted member:

```diff
 handleCard (from == nil)
   for each counterparty c of owner:
-    shared = cardRows(c)            // ownRow -> members() for every held descriptor
-    all = every verified descriptor is in shared
+    all = every verified row r has bHolds(holdKey(descriptor(r), owner, c))
```

Cost per card before: counterparties x descriptors x members. After: counterparties x verified rows, cheap lookups, no member listing.

**Why the answer is the same.** `cardRows(c)` contains descriptor d exactly when d is in `descriptors(tx)`, `bHolds(d, owner, c)` exists, and `ownRow(d)` is non-nil. A row verifies only if it equals `ownRow(d)`, so `ownRow(d)` is non-nil, so a `bSync` row exists under d, so d is in `descriptors(tx)`. Nothing is written between verifying the rows and finding the sender. So the `bHolds` lookup is the whole test. `DecodeCard` already rejects empty cards and duplicate rows.

## Evidence

- Engine node, 100 entries per game hour: `handleCard` was 1.43 s per 20 s of profile at hour 9 and 2.08 s at hour 11, and growing with every entry. Engine-node CPU per client call from hour 0 to hour 12: 0.22 s -> 0.85 s before, 0.24 s -> 0.34 s after.
- `TestCardUnknownSenderWork` (red before: "listed members 12 times, want at most 4").
- `TestCardSenderMatchesReference`: a test-only copy of the old algorithm, compared across 7 set-ups (none, superset, subset, exact, two qualify, three qualify, another persona's counterparty).
- Mutations that turn a test red: two candidates -> first wins; "every verified descriptor" dropped; "any" for "every".
- STATUS: full gates — TO FILL when run.

## Merge Danger

**Door:** two-way

**Blast Radius:** none intended (same sender, same answer)

The `seen:` replay check still runs after the sender lookup, as before; moving it would change conformance-graded order. Once the sender is known the answer still costs one member listing per descriptor in the card.

---

# PR 3 of 3 — `fix/export-object-index`

**Title:** node: per-object frame index for export.application

## Summary

`opExport` exports one object but read every frame the node holds:

```diff
-for _, kv := range tx.List(bFrame, nil) {        // every retained frame of every object
-    f := Decode(kv.V); if f.ObjectOf() != obj { continue }
+for _, k := range tx.Keys(bObjFrame, obj[:]) {   // this object's frames only, same id order
+    f := Decode(tx.Get(bFrame, id))
```

The index follows the existing `bChild` precedent: written in `putFrame`'s transaction, deleted in `dropFrame`, rebuilt at Open.

**This adds stored names in `node.go`:**

- bucket `objframe`: object id ‖ frame id -> {1}, unsealed like `bFrame` and `bChild`;
- meta key `objframe:indexed:v1`.

No existing stored name changes.

**Rebuild.** At Open, both indexes are rebuilt when the `child:frames:v1` count is missing or wrong, or when the new marker is missing. An existing database has a right count and no marker, so it rebuilds exactly once. An interrupted rebuild leaves no marker and repeats.

**Every frame write and delete goes through `putFrame` / `dropFrame`** (authoring, custody import, sync admission and rejection, `retain19` inside a savepoint, erasure through `publicSet.destroy`). Retention shedding deletes no frames. Erasure deletes the index row in the frame's own transaction, before `Scrub()` gates `complete`; a rebuild reads only current `bFrame` rows, so it cannot bring an erased row back.

## Evidence

- Clients call `export.application` several times per action (about 6 in our workload). Its time grew with every frame of every object.
- `TestExportIndexMatchesScan`: compared with a test-only full-scan reference for every object — after authoring, after drops, and after reopening a database whose index and marker were removed and a stray row added.
- `TestExportReadsOnlyItsObject` (red before: "export of one object scanned bFrame 1 times").
- `TestExportIndexAfterObjectErasure`: a real erasure through to `complete`.
- Mutations that turn a test red: no index write; no delete in `dropFrame`; rebuild ignores the missing marker; rebuild loop removed.
- STATUS: full gates and journeys (this changes an observation) — TO FILL when run.

## Merge Danger

**Door:** one-way for a data directory, in one respect

**Blast Radius:** export completeness after a downgrade

If a database is opened by this build, then by an older build that adds and removes equal numbers of frames, then by this build again, the count and the marker both still match and no rebuild runs. A later export can then omit frames (availability only), and an erasure run by the old build can leave one object-id/frame-id pair behind (both are public header fields). `bChild` has the same weakness today. Advice: do not switch a data directory back to a build without the index; `docs/ERASURE-AND-SECRETS.md` gets a note (limitation 9).

At rest the index reveals only identifiers that the unsealed `bFrame` rows already hold. Remote-triggered work: one extra 64-byte Put per newly held frame. The other 14 full-frame scans are not touched.
