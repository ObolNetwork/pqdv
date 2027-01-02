# Signer interfaces for DV middlewares

How a validator client (VC) and a remote signer could hold a share of a post-quantum distributed validator, with a DV
middleware such as charon in front of them. Written in December 2026 for VC and remote-signer teams. It is a proposal: the
parts that run today are listed in [§8](#8-status-and-open-questions). The overview is in
[`dv-architecture.md`](dv-architecture.md).

Formats are those of 160-bit leanXMSS as in [lean-xmss](https://github.com/ethereum/lean-xmss) `3b90ffe` and leanVM
`bindings-v0.26.0` ([`pq-fork.md`](pq-fork.md#the-key)): a 40 B public key `P ‖ root`, a 40 B message (the SSZ signing
root and 8 zero bytes), 20 B hash values, and a 2,264 B signature whose first 4 bytes are the leaf index, big-endian.
The context is `leanXMSS:160-v1`. The interfaces are v0 and change freely until something runs on a public devnet.

## TL;DR

- **Two specs.** The signer requests are proposed for the remote-signing API: typed solo signing, and two generic
  request types for the two phases of threshold signing (`PQ_THRESHOLD_RESERVE`, `PQ_THRESHOLD_SIGN`). What is
  specific to distributed validators (charon's side, quorums, commitment proofs, vectors) is proposed for
  distributed-validator-specs ([§9](#9-where-this-is-specified)).
- **Three roles.** charon agrees duty data and combines public data. The VC sits in the middle and talks to both
  charon and its signer. The signer owns the share, the leaf record and slashing protection.
- **BLS stays as it is.** The VC keeps using the remote-signing API's typed eth2 sign call
  (`POST /api/v1/eth2/sign/{identifier}`), as with Web3Signer today.
- **A solo PQ key needs one typed sign call.** The signer picks the leaf, records it and returns a signature.
- **A threshold PQ share needs four operations:** discover, reserve (round 1, batched once an epoch), sign (round 2,
  every local quorum block at once) and admin. Attestations and PTC votes (`PAYLOAD_ATTESTATION`) are defined;
  proposals come next.
- **A keyless VC is a small extension for a VC that already runs distributed duties:** it holds no share and forwards
  reserve and sign to a remote signer. [DVTEE](https://github.com/ObolNetwork/dvtee) implements both, and our Silver
  fork's keyless mode uses it. Supporting distributed duties from scratch is more work than those two calls.
- **Always typed objects, never raw roots.** The signer recomputes the signing root itself. No call takes a leaf it
  hasn't checked, a randomizer, a codeword or a caller-chosen context.
- **The VC never needs the public cache.** charon returns each leaf's commitment with an SSZ proof against the cache
  root that every node signed in the cluster lock. The signer checks the proof.
- **Keystores:** EIP-2335 for BLS, plus the threshold keystore ERC for PQ shares. The keystore names the cache by
  digest and root. It never contains it.
- **charon can write each VC's remote-signer config from the lock,** which smooths over five different ways of
  configuring a remote signer.

---

## 1. Who calls whom

```mermaid
flowchart LR
    BN["Beacon node"]
    subgraph op["One operator"]
        C["charon<br/>(DV middleware)"]
        VC["Validator client"]
        S["Signer<br/>(embedded, remote or TEE)"]
    end
    P["Other operators' charon nodes"]

    VC -- "beacon API, selections POST,<br/>partial submits" --> C
    C -- "duty data +<br/>Eth-DV-Selections header" --> VC
    VC -- "typed sign / reserve / sign" --> S
    S -- "signature, round-1 shares,<br/>round-2 blocks" --> VC
    C <-->|"QBFT, round-1 shares on COMMIT,<br/>partials"| P
    C -- "combined signature" --> BN
```

The VC is in the middle. charon never calls the signer, and the signer never calls charon. That keeps the signer's
trust boundary small: it sees only what its own VC forwards, and it checks all of it. It also means no key holder
listens on the internet: the signer answers only its local VC. The threshold logic (agreement, leaf allocation, quorums,
combining) sits in the DV middleware, which keeps each concern in one place.

| | charon | VC | Signer |
|---|---|---|---|
| Holds | the cluster lock, the public cache, round-1 shares in memory while a duty is in flight | nothing secret if it uses a remote signer | the share, the VRF seed, the leaf record, slashing protection (EIP-3076) |
| Decides | duty data (QBFT), leaf allocation, which quorums to use | when to call, what to forward | whether to sign |
| Checks | partials, the combined signature | the duty-data root against the header | root, domain, slot, target, leaf, commitment proof, record, slashing history |
| Talks to | its VC, its peers, the beacon node | charon and the signer | its VC only |

**What the VC sees from charon.** The normal beacon API, plus three additions:
- `POST /eth/v1/validator/distributed_validator_selections`: the VC posts round-1 shares for next epoch's duties.
  The reply carries each leaf's commitment and its proof.
- An `Eth-DV-Selections` response header on duty data such as `attestation_data`: the signing root of the body, and
  per validator its leaf, ρ (the combined randomness) and the quorums to sign for.
- Partials go in the normal `signature` field of the usual submit endpoints, with a marker so charon routes them.

**One operator, one fault.** An operator's charon, VC and signer count as one unit. The signer trusts its own charon
for the decided duty data, but nothing else: it checks ρ against a proven commitment, refuses a second root at a used
leaf and recomputes the attestation leaf. A faulty charon can make its own operator miss duties. It can't make the
cluster sign two messages at one leaf, because the other operators' records and QBFT stop that.

## 2. BLS today

Nothing changes. A VC that uses a remote signer sends Web3Signer's typed requests: `type`, `fork_info` and the full
object (`ATTESTATION`, `BLOCK_V2`, `PAYLOAD_ATTESTATION_MESSAGE`, `PROPOSER_PREFERENCES`, …). The signer computes the
signing root, runs slashing protection and returns a signature. charon combines the BLS partials as it does now. The
PQ calls below are new request types on the same route, so a signer can serve BLS and PQ keys of the same validator through a fork.

## 3. PQ solo keys: one typed sign call

A solo leanXMSS key is generated from a seed, so the signer can regenerate any leaf. One call is enough:

- The request has the same shape as today's typed request: `type`, `fork_info`, the object. It carries **no leaf**.
- The signer checks the network, domain, slot and slashing history, picks the next free leaf from its record, writes
  (leaf, root) durably, and only then signs.
- The response is the 2,264 B signature. Its first 4 bytes are the leaf index, big-endian, so the VC learns which leaf
  was used.
- An identical request after a timeout returns the same signature at the same leaf.
- Errors carry a `code` and follow the split proposed in
  [remote-signing-api #39](https://github.com/ethereum/remote-signing-api/issues/39): `412` never retry (slashing, leaf
  reuse, a fenced or exhausted leaf), `503` retry with nothing burned (a missing witness, a record not ready, too early),
  `403` locked until an operator acts.
- An optional `witness` carries public data a signer may need, such as part of an authentication path. It grants no
  authority: the signer verifies it against a root it sealed at import, and a missing one returns `503`.

The VC never keeps its own leaf record. A clock floor after a restore, as in [§5.4](#54-restart-levels), only works if
the solo layout derives leaves from the slot or epoch; a plain counter needs its record imported instead.

## 4. PQ threshold shares: discover, reserve, sign, admin

A threshold signature takes two rounds ([`prawns.md`](prawns.md)). Round 1 shares the randomness for a leaf. It
doesn't depend on the message, so it is made an epoch ahead. Round 2 opens the chain positions the message selects,
once the cluster has agreed the message. So the signer has two signing calls, not one.

| Operation | Solo key | Threshold share |
|---|---|---|
| **Discover** | `publicKeys?scheme=leanxmss` | `publicKeys?scheme=leanxmss-threshold-prawns-v0`; t, n and operator index from the keystore |
| **Reserve** (round 1) | — | `PQ_THRESHOLD_RESERVE`: a batch of duty identities. The signer checks the leaf and derives round-1 contexts itself, binds each leaf durably, returns the shares |
| **Sign** (round 2) | one typed sign call | `PQ_THRESHOLD_SIGN`: the typed object, ρ, the commitment proof as a witness and the quorum list. The signer checks everything and returns every local quorum block at once |
| **Admin** | import, list, delete, record export | the same, with the leaf record moving together with the key |

### 4.1 One attestation, start to finish

3-of-4, this VC is operator 1. The VC reserves at slot 20 of epoch E for every duty of epoch E+1, and signs in the
duty slot s.

```mermaid
sequenceDiagram
    autonumber
    participant S as Signer
    participant VC as Validator client
    participant C as charon
    participant P as Peer charon nodes

    Note over VC,C: Epoch E, slot 20
    VC->>C: GET/POST duties for epoch E+1
    C-->>VC: duties, each with its leaf (dv_leaf)
    VC->>S: reserve [validator, duty, slot, leaf] x N
    Note over S: check leaf, bind leaf to duty (fsync)
    S-->>VC: round-1 shares per QBFT round 1..K and quorum
    VC->>C: POST distributed_validator_selections
    C-->>VC: per entry: commitment + SSZ proof

    Note over VC,P: Epoch E+1, slot s
    C->>P: QBFT, each round-r COMMIT carries round-r shares
    P->>C: COMMITs with their shares
    Note over C: decide, form rho, check rho against the commitment
    VC->>C: GET attestation_data
    C-->>VC: body + Eth-DV-Selections (root, leaf, rho, quorums)
    VC->>S: sign: type, fork_info, attestation_data, leaf, rho, proof, quorums
    Note over S: recompute root, slashing check, verify proof,<br/>check rho, record (leaf, root) (fsync)
    S-->>VC: round-2 blocks for every listed quorum
    VC->>C: POST pool/attestations (partial in signature)
    C->>P: exchange partials
    Note over C: combine the first complete quorum, verify, broadcast
```

### 4.2 Discover

The signer's existing key list, `GET /api/v1/eth2/publicKeys`, with an optional `?scheme=` (`bls` by default,
`leanxmss` or `leanxmss-threshold-prawns-v0`). Without it the list stays BLS-only, so a BLS-only VC never sees a 40 B
key. A share's t, n and index come from its keystore. A richer per-key
document (enabled types, layout, leaf ranges, cache root, each leaf class's state, batch limits) is an option, not part
of the proposal.

### 4.3 Reserve (round 1, batched)

- **Input:** many entries for one key (a batch across keys is an open question). Each names the key, validator index, duty type, slot and the leaf
  charon announced. **No context and no quorum list:** the signer derives the round-1 context from the duty, slot,
  QBFT round and group key, `SHA-256("threshold-leanxmss/v1" ‖ group key (40 B) ‖ u8(duty type) ‖ u64le(slot) ‖
  u32le(QBFT round))`, and uses every quorum that contains its index.
- **Checks:** the leaf is in the key's ranges and free in its class record. An attestation leaf must equal the layout
  formula, `2^24 + (target_epoch − anchor_epoch)`, and a PTC vote's leaf `2^31 + (epoch − start_epoch)`, the key's
  PTC window; a key without one (layout `orbit-v0-minimal`) refuses PTC votes with `NO_PTC_RANGE`. A second PTC seat
  for a key in one epoch is refused. The duty is at most one epoch ahead of the signer's clock and above
  its restart fence ([§5.4](#54-restart-levels)).
- **Durable step:** bind leaf → (duty, slot), fsync, then compute.
- **Output per entry:** the leaf (so the VC can post `leaf_index` to charon), the shares by QBFT round and quorum, or
  a refusal with a code. An exact repeat returns the same bytes. A leaf already bound to another duty is refused.
- **Size:** at 3-of-4 with K = 3, 20 B × 3 rounds × 3 quorums = 180 B of shares per attestation. PTC votes use
  K = 1.

Round 1 needs no commitment. A signer can answer reserve before it has seen any proof.

### 4.4 Sign (round 2, all local quorum blocks at once)

- **Input:** `type`, `fork_info`, the full object as served by charon, the validator index, the leaf, ρ, the commitment
  proof from the selections reply, and the quorum list from the header in charon's order. An optional `signingRoot`
  is a check only, as in the remote-signing API today.
- **Checks, in order:**
  1. the leaf equals the one bound at reserve;
  2. the signing root, recomputed by the signer from the object, passes slashing protection; the slot and target
     match the duty;
  3. the proof verifies against the cache root pinned at import; the commitment then stays fixed for that leaf;
  4. ρ matches the commitment;
  5. the leaf is free, or already used for this same root (a retry);
  6. every quorum has t members including this operator.
- **Durable step:** record (leaf, root, randomizer search result), fsync the file and the directory, then compute.
- **Output:** the leaf, the recomputed root and **one block per listed quorum**, all in one response. The VC packs as
  many as fit in its first partial and sends the rest straight after in supplementary partials. Asking for every
  block at once means a missing quorum never needs a second signer call.
- **Idempotent** per (leaf, root). A second root at a used leaf is refused, always.

### 4.5 Typed objects only, never raw roots

No call on any listener takes a bare signing root, a leaf the signer hasn't checked, a randomizer, a codeword or a
round-1 context chosen by the caller. The reasons:
- A one-time key that signs two messages at one leaf can be forged. The signer must know *what* it signs to keep its
  record honest.
- The opened chain positions depend on the randomizer. If a caller could pick it, it could ask for one message at one
  leaf twice and get two openings: also a forgery.
- A typed object lets the signer check network, domain, slot, target and slashing history itself, as Web3Signer does
  for BLS.

### 4.6 Commitments by proof, not by cache

Each leaf of a threshold key has a 20 B commitment to its randomness, stored in the public cache with the masked
chain values. A signer must check ρ against it before round 2. A full cache is about 81 MB for an eight-week devnet key
and 1.5 GB for three years, which no VC should have to carry.

- At the key ceremony, every operator validates the full cache, computes its SHA-256 and its SSZ `hash_tree_root`,
  and signs both in the cluster lock.
- In the selections POST reply, charon returns each leaf's commitment with an SSZ proof against that root:
  532 B for an eight-week key, 660 B for three years.
- The VC passes the proof to the signer with the sign call, as the witness type `leanxmss_threshold_commitment`. The signer checks it against the root it pinned from the
  signed lock at import, then keeps the commitment fixed for that leaf.
- An unsolicited proof grants nothing: it advances no floor and consumes no leaf. A missing proof only delays round
  2. The VC may re-post that duty's round-0 entry alone to fetch it again, a bounded number of times.
- Proofs never travel in headers.
- There is no mode where the signer trusts charon's commitment unchecked. Trusting charon's decided data doesn't give
  it authority to choose which chain positions a share opens.
- A signer that can hold the whole cache, such as a TEE signer, may instead verify the full cache once at import and
  seal all the commitments (about 6.2 MB for three years).

The proof shows that a commitment belongs to the signed cache. It doesn't show the cache is right: that is the
ceremony's job, done by every operator.

### 4.7 One-offs: fixed leaves, canonical messages, sign-once binding

Some messages are signed once, outside the duty path, in a reserved one-off region (leaves 0 to 15 in orbit-v0;
gasper-v0 has its own, 0 to 255). The proposed typed requests are `PQ_REGISTRATION_POP` (EIP-8483: 80 B `pq_data` for
a validator, 40 B for a builder), `PQ_DEPOSIT_BINDING` and `PQ_VOLUNTARY_EXIT`. The caller never picks the leaf. Our
**default allocation** gives each kind a fixed leaf; a signer that picks any free leaf of its one-off region is equally
compliant, it just needs a ledger for what it signed there:

| Leaf | One-off | Policy |
| --- | --- | --- |
| 0 | EIP-8483 registration proof of possession | canonical message for (chain, BLS key, XMSS key): re-signing is idempotent |
| 1 | deposit proof of possession: the EIP-8394 deposit or preregistration message (EIPs#12968) | sign once (below). charon signs it following an older draft of the revision, which doesn't yet match the merged EIP |
| 2 | reserved for a future exit execution request | Izar has no signed voluntary exits; nothing signs here until the spec defines the request |
| 3 and up | spare | only an explicit re-bind (below) |

The signer's existing leaf record holds a root per used leaf, so the canonical one-offs need no ledger: a second
signing of the same message is idempotent, and any other message at that leaf is refused.

The deposit binding (EIP-8394 as revised by ethereum/EIPs#12968, provisional) is **signed once**: at leaf 1 only for
a key with no binding yet, again only for the identical binding, and refused when the one-off record shows leaf 1
used with another root. A tool also refuses when the key's registry word on the EL isn't zero, which the record
can't see. An optional re-bind at a spare leaf (3 to 15) needs an explicit flag and warns that any earlier signed
binding stays valid. Why a binding is permanent, and the no-deposit mode for keys without a destination, are in
[`registration-and-deposits.md`](registration-and-deposits.md).

One-offs are signed from one keystore copy with its own one-off partition record, possibly on an admin box; the duty
partitions stay with the production signer, and each layout region is a separate guard partition. Always sign
one-offs from the same one-off record: the policy is only as good as the record it reads. The credentials a VC uses for
duties never reach these leaves, and its typed duty calls never offer them.

Anything that allows two messages at one fixed leaf, such as a caller-chosen exit epoch, breaks this and needs a leaf
per message or a ledger.

For a threshold key, one-offs are signed in a short cluster ceremony, or offline (§4.8).

**Two of the three are conditional.** Izar's EIP-8394 deposits need a proof of possession (consensus-specs
#6117), but the contract isn't final and its message may change (EIPs#12968): a key that signs an old draft's message
has used its leaf 1. There's no consumer for a signed exit yet (Izar removes voluntary exits from blocks; exits go
through execution-layer withdrawal requests, and the spec announces an exit execution request for later). The types stay defined so signers and tools
agree on them if a fork adds a consumer.

**Consolidations need no one-off.** A consolidating source is authorised by its own withdrawal address, registers no
PQ material and needs no leanXMSS proof of possession, so it burns no leaf of the target's key (consensus-specs #5987,
EIP-8483 PR #12927). The one-off region caps nothing; the only fan-in limit is EIP-8483's per-target cap.

### 4.8 Cold and offline one-off signing (proposed)

*Proposed; charon's first commands for it are on its PQ branch, `oisin/pqdv`.* One-offs are often signed on machines
that never run a duty signer, so the one-off ceremony has **one request and partial format with three transports**: a
synchronous p2p ceremony over the cluster's authenticated connections, an asynchronous exchange through a coordination
API (for charon, the Obol API), and files carried between cold machines. The transport grants nothing: each signer
checks the request against its keystore, its one-off record and the lock, and the combiner checks every partial and the
final signature against the lock.

- **Request:** key, leaf, the exact binding, the quorum, ρ (below) and the leaf's public data (its cache record with
  an SSZ proof against the lock's cache root, and its authentication path), so no cold machine needs the cache. Each
  signer recomputes the signing root from the binding (§4.5).
- **Transports:** all shares on one cold machine, a synchronous p2p ceremony, or an asynchronous exchange through the
  Obol API or carried files. charon's commands (`charon create registration` and its `sign`, `combine` and `fetch` subcommands) and their
  ethstaker-deposit-cli-style output files are in
  [`registration-and-deposits.md`](registration-and-deposits.md#signing-a-one-off-three-ways). Each tool also writes
  an EIP-8559 file per share covering the leaves signed (§5.5).
- **Secure by default:** signing requires each share's one-off record next to its keystore, matching the key and the
  chain (the chain check needs a field the record doesn't have yet), and refuses while a running duty signer holds the records directory (its single-writer lock). The one-off
  region is its own record partition, so a cold copy of the keystore and its one-off record is the normal way to
  sign. Only an explicit, loudly named developer override lifts these checks.
- **Round 1 at key generation:** ρ for a leaf is fixed and independent of the message, so the key ceremony forms ρ
  for every one-off leaf and stores it with the cluster files. Cold signing is then a
  single pass. A one-off leaf's signing instance is its fixed kind, so the leaf is bound before anything is released,
  and the signer still checks ρ against the proven commitment. Duty leaves keep their epoch-ahead round 1; whether
  their ρ could be exposed early is open (§8).

## 5. Leaf records and restarts

### 5.1 What the signer keeps

One record per leaf class (attestations, and later proposer, PTC and preferences classes), of constant size: a base,
a window of 64 leaves above it with the root signed at each, and the last (leaf, root). A used leaf in the window can
be re-opened for its own root, for a retry or a further quorum. Nothing below the base, and no used leaf for another
root, is ever opened. Pending bindings from reserve sit beside it.

The keystore, its leaf record and its EIP-3076 history are **one unit**: they move, import and export together.
EIP-8559 carries the leaf ranges and the history in one file (§5.5).

### 5.2 One live copy

At most one signer instance per share is ever live. Before restoring a share on a new machine, the operator marks a
restore and makes sure the old instance is down. Two copies of a deterministic share send identical bytes, so nobody
downstream can detect a clone.

### 5.3 What charon keeps

Nothing durable about leaves. charon holds round-1 shares in memory only, releases a round-r share only inside its
QBFT COMMIT of round r, and the round-0 fallback share only with a decision certificate.

### 5.4 Restart levels

None needs chain finality or a chain scan.

| Level | When | Attestation leaves | Other classes |
|---|---|---|---|
| **0** | record intact, no restore marked, storage rollback can be ruled out | resume from the record at once | disabled until the cluster has a certified allocation history |
| **1** | restore marked, an EIP-8559 import, or a signer that can't rule out rollback of its own storage | boot fence | disabled |
| **2** | record lost, nothing else known | boot fence | disabled |

**Boot fence.** With the trusted clock's upper bound at boot in epoch C, the first attestation target the signer
allows is C + 3. The previous run could release nothing more than one epoch ahead of its own clock, so nothing at or
above the fence was ever opened. Cost: about three epochs of attestations per fenced start. Level 0 exists so routine
restarts and rolling updates cost nothing. A TEE signer on host disk can't rule out rollback, so it is fenced on every
start. PTC votes use the same fence: a PTC vote's epoch is checked like an attestation target.

**Source epochs after a fenced start.** A fenced signer also refuses attestation sources below C + 1, so it can't
vote to surround its lost history. If the chain hasn't justified past C (at genesis, or in prolonged non-finality),
that signer can't attest until it does. DVTEE waives the source rule for a run whose first trusted-time reading is by
epoch 1 of a new chain: no earlier run can have signed anything a low source could surround. It decides once per run
from that reading, never from disk. Operators shouldn't restart signers during prolonged non-finality.

### 5.5 Interchange: EIP-8559

Leaf records move between signers as [EIP-8559](https://eips.ethereum.org/EIPS/eip-8559) files (merged as a Draft): EIP-3076
with `interchange_format_version` "6" and, per leanXMSS public key, `used_leaf_ranges` (inclusive `{first, last}`)
beside `signed_blocks` and `signed_attestations`. The
windowed record of §5.1 stays the signer's internal format.

- **Export** is safe though lossy: every leaf below each class's base, every used leaf of the window, every pending
  binding, the last signed leaf, and the whole of a class that is exhausted or awaiting its fence, all as ranges.
  Export and import run only while the signer is stopped.
- **It drops the per-leaf roots,** so an imported used leaf can't be re-opened for its own root. A migrated share
  never needs to retry an old duty. Class structure comes back from the keystore's `layout`.
- **An import is a union** of the file's ranges with any record already there; nothing is replaced. It puts the
  signer at restart level 1, so the boot fence applies.
- **One file per share.** `pubkey` is the group key, the same at every operator. A union of several operators' files
  is safe (it only refuses more); another operator's file in place of your own isn't, since it can miss leaves your
  share used. Name files per share.
- Key and one-off ceremonies write a file per share covering the leaves they signed, as EIP-8559 asks of a tool that
  signs the proof of possession.

## 6. Keystores and import

| Keystore | Scheme | Import |
|---|---|---|
| EIP-2335 | BLS | as today, with optional EIP-3076 history |
| ERC-8519 | `leanxmss` (solo) | decrypt, regenerate the public key from the seed and compare; import the EIP-8559 file, or start fenced |
| Threshold keystore ERC ([ObolNetwork/ERCs#1](https://github.com/ObolNetwork/ERCs/pull/1)) | `leanxmss-threshold-prawns-v0` | the ERC's loading checks, then pin to the signed lock (below); import the share's EIP-8559 file (level 1), or start fenced |

The threshold keystore is an ERC-8519 keystore (version 5) with a new `scheme`, an encrypted share, and clear fields:
`threshold`, `operators`, `index`, `leaves`, `layout`, `vrf` and `cache`. A tool that only knows ERC-8519 refuses it,
which is the safe failure.

**The cache is referenced, never inlined.** The keystore's `cache` object holds `sha256`, `size` and the proposed
`hash_tree_root`. The cache file itself is public, identical at every operator, and only charon (the combiner) needs
it. **A VC or remote signer doesn't need the cache:** it opens the keystore without it and checks each commitment by
proof. That needs a signer-only loading path in the ERC, beside today's full check (open, see §8).

**Pin to the signed lock.** At import the signer:
- takes the expected cluster identity (the lock hash) and origin (DKG by default) from the operator, not from the
  files;
- verifies every operator's signature over the lock, and refuses a lock not signed by every node unless the operator
  explicitly chose dealer mode;
- refuses keystore fields that differ from the lock: group key, t, n, operator index, layout, ranges, VRF root and
  interval, and the cache root.

## 7. What charon can generate for VCs

Every VC configures a remote signer differently. charon already writes each client's proposer settings and flags with
`charon alpha validator config <client>`, for VCs that load keystores. A remote-signer mode (proposed) would take the
validators from the lock (this node's share keys) and write, per client:
- Lighthouse: `type: web3signer` entries in `validator_definitions.yml`, with the proposer settings;
- Teku: the `--validators-external-signer-*` flags and its proposer config;
- Prysm and Nimbus: their web3signer flags (and Prysm's key file);
- Lodestar: its external signer URL and public key list.

Then one command covers every client, for keystores and for remote signers alike. For PQ, the same command would also
emit the signer's import request, carrying the keystore and the expected lock hash.

**How each client configures a remote signer today**, from each client's docs:

| Client | Configuration | Key list | Signer TLS |
|---|---|---|---|
| [Lighthouse](https://lighthouse-book.sigmaprime.io/advanced_web3signer.html) | `validator_definitions.yml`: `type: web3signer`, `url`, `root_certificate_path`, `client_identity_path`, `client_identity_password`, `request_timeout_ms` | one entry per `voting_public_key` | CA file; client certificate (PKCS#12) |
| [Teku](https://docs.teku.consensys.io/how-to/use-external-signer/use-web3signer) | `--validators-external-signer-url`, `-public-keys`, `-keystore`, `-truststore`, `-timeout`, and password files | a list, a URL, or `external-signer` to ask the signer | truststore; client keystore |
| [Prysm](https://prysm.offchainlabs.com/docs/wallet/web3signer) | `--validators-external-signer-url`, `--validators-external-signer-public-keys`, `--validators-external-signer-key-file` | a list, a URL and/or a key file | no client certificate documented |
| [Nimbus](https://nimbus.guide/web3signer.html) | `--web3-signer-url` (repeatable), `--web3-signer-update-interval`, or remote keystore files | fetched from the signer's `publicKeys`, or one file per key | no CA or client certificate option documented |
| [Lodestar](https://chainsafe.github.io/lodestar/run/validator-management/external-signer/) | `--externalSigner.url` (`.urls` in the CLI reference), `--externalSigner.pubkeys` or `--externalSigner.fetch` | a list, or fetched from the signer | no client certificate documented |

Only Lighthouse and Teku document a client certificate for the signer connection. We found no client-certificate
option in the Prysm, Nimbus or Lodestar docs, which matters for a signer that holds a share.

## 8. Status and open questions

**Implemented** (experimental, no audit):
- [tlxmss](https://github.com/ObolNetwork/tlxmss) (at leanVM `bindings-v0.26.0`): the threshold keystore and cache, the
  cache's SSZ root, commitment proofs, a **signer-only open** that takes commitments by proof (`Signer::open_proved`,
  `tlxmss_signer_open_proved` in the C ABI), the leaf record per class, the round-1 and round-2 steps, a trusted
  dealer (`tlxmss deal`), one-off records and round 1 written at key generation, and EIP-8559 export and import
  (`tlxmss signing-protection`).
- charon (branch [`oisin/pqdv`](https://github.com/ObolNetwork/charon/tree/oisin/pqdv), on the 0.26 format): the key
  ceremony and the dealer with the
  cache root in the lock, the selections endpoint with commitment proofs in its results, the `Eth-DV-Selections`
  header for attestations and PTC votes, partials through the submit endpoint, combining from public data only, and
  restart fences, all through `charon run`. Tested in process over full epochs with a restart and an offline node,
  with mock VCs or `silver-vc --distributed`, and on local devnets against real beacon nodes
  ([`dv-architecture.md`](dv-architecture.md#readiness)). Cold one-off signing over files, with round 1 made at key
  generation (§4.8); the p2p ceremony and the Obol API transport are stubs.
- [DVTEE](https://github.com/ObolNetwork/dvtee): the threshold extension's reserve and sign for attestations and PTC
  votes, threshold keystores loaded from disk (chain ID checked), a durable reservation per leaf, the proof check
  against the pinned cache root, one root per leaf, and recovery on every start with trusted time.
- Our [Silver fork](https://github.com/ObolNetwork/pq-silver/tree/distributed-mode-devnet1): `--distributed`,
  embedded (holding a share) or keyless (`--remote-signer-url`, forwarding to DVTEE).
- `charon alpha validator config` for keystore VCs (charon main).

**Proposed** (not built):
- The signer HTTP API above as a standard: discover, reserve, sign, admin (DVTEE implements reserve, sign and
  discovery). It is drafted upstream (§9):
  [remote-signing-api#40](https://github.com/ethereum/remote-signing-api/pull/40),
  [keymanager-APIs#101](https://github.com/ethereum/keymanager-APIs/pull/101) and the DV profile in
  [distributed-validator-specs#17](https://github.com/ObolNetwork/distributed-validator-specs/pull/17).
- The `dv_*` leaf fields on charon's duties responses.
- Keymanager import of threshold keystores, listing by scheme, and delete with leaf-record export as an EIP-8559 file.
- The ERC's signer-only loading path and its `cache.hash_tree_root` field.
- Canonical one-offs; the remote-signer mode of `charon alpha validator config`.
- An `Eth-DV-Scheme` header, so a second two-phase threshold scheme can plug in.

**Open questions for client teams:**
1. Routes: we propose new `type` values on today's sign route, the most idiomatic option. Separate routes
   (`/api/v2/eth2/...`, or `/api/v1/pq/...` as #39 suggests) are the alternative.
2. Should reserve be batched over many keys in one call, or one call per key (drafted)?
3. Should a signer check decision evidence (the cluster's signed COMMITs) before round 2? That would stop even a
   faulty local charon from making it burn a leaf. Not specified yet.
4. A header or a typed DV route for selections on busy nodes, where 4 KiB holds about 30 validators per slot.
5. Could duty leaves get their ρ at key generation, as one-off leaves do? That drops round 1 from the duty path, but
   exposes every duty leaf's ρ long before its message. Not adopted.

The expected lock hash and origin come from the signer's own configuration (§6); a request value is only a
cross-check.

**Further reading:**
- [Distributed validator middlewares and post-quantum signatures](https://ethresear.ch/t/26391) on ethresear.ch;
- the threshold keystore ERC draft, [ObolNetwork/ERCs#1](https://github.com/ObolNetwork/ERCs/pull/1);
- [`prawns.md`](prawns.md) for the signing scheme and [`dv-architecture.md`](dv-architecture.md) for charon's
  architecture;
- [DVTEE](https://github.com/ObolNetwork/dvtee), one TEE signer behind a Web3Signer-style API.

## 9. Where this is specified

The proposal is split in two, so the generic part can live with the API every VC already speaks.

| Part | Proposed home | Contents |
|---|---|---|
| Core | [ethereum/remote-signing-api](https://github.com/ethereum/remote-signing-api), draft [#40](https://github.com/ethereum/remote-signing-api/pull/40) | typed leanXMSS signing for a whole key; new `type` values on the existing sign route; `publicKeys?scheme=`; the error split; the `witness` object; the one-off types; `PQ_VRF_PROOF`; and, in a separable part, the two threshold phases `PQ_THRESHOLD_RESERVE` and `PQ_THRESHOLD_SIGN` |
| DV profile | [ObolNetwork/distributed-validator-specs](https://github.com/ObolNetwork/distributed-validator-specs), draft [#17](https://github.com/ObolNetwork/distributed-validator-specs/pull/17) | roles, lock pins, the `orbit-v0` layout, round-1 contexts and quorums, commitment proofs, the VC to charon surface, the partial format, signer rules, vectors |
| Keystores | [ethereum/keymanager-APIs](https://github.com/ethereum/keymanager-APIs), draft [#101](https://github.com/ethereum/keymanager-APIs/pull/101) | import of ERC-8519 keystores, and optionally threshold keystores; EIP-8559 in `slashing_protection`; 40 B keys in list and delete |

**Why the threshold phases go in the core API.** A distributed-signing profile was proposed to the remote-signing API
before and closed (remote-signing-api #29). For BLS that is a deployment choice: a share signs in one call, like a
whole key, so nothing in the API has to change. A leanXMSS share can't: the scheme needs a message-independent round
bound to a leaf, then a message-dependent round. Without request types for the two phases a share holder can't use the
API at all. The types carry nothing about how a coordinator allocates leaves or agrees messages.

