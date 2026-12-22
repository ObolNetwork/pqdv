# The `pq` emergency fork and EIP-8483, read for distributed validators

> **History.** This page records the consensus-specs `pq` branch and EIP-8483 as of late November 2026 (fixed per-slot leaves, unsigned deposits); the current fork is in [`../pq-fork.md`](../pq-fork.md).

A snapshot of two live designs, both moving weekly. First written 2026-11-24 against `pq` at `4c296784b`; updated
2026-11-29.
- **consensus-specs `pq` branch** (`specs/_features/pq`): "an emergency fork for when elliptic curve cryptography can
  no longer be trusted". It keeps Gasper, swaps BLS for leanXMSS, and proves signatures with STARKs.
  - **Live on a devnet.** ethpandaops'
    [pq-devnet-1](https://github.com/ethpandaops/pq-devnets) (genesis 2026-11-27, 10,000 validators, eight consensus
    clients) runs exactly `4c296784b`, with PQ active from genesis. There's no BLS→XMSS switch and no EIP-8483
    registration there.
  - **Since then** (`241e84f19`, 11-29): EIP-8483 aligned with its master PR (see Issue 3), and EIP-8453 decoupled
    consensus added as a *later* fork on top of `pq` that keeps validators' keys. The separate `pq-dc` branch, which
    replaced Gasper outright, hasn't moved since 11-17.
- **[EIP-8483](https://ethereum-magicians.org/t/eip-8483-post-quantum-material-registration/30186)** (EIPs PR #12609,
  Draft; consensus-specs PR #5809): the registry the `pq` branch builds on. It is an alternative to
  [EIP-8450](eip-8450.md). The consensus-specs PR for EIP-8450 (#5782) was closed as "a different direction".
  Related: EIPs #12235 (PQ-ready deposit contract), #12604 (PQ PeerDAS), #11777 (PQ attestation aggregators).

Numbers come from `tools/cost_model.py --pq`.

**Update, 2026-12-16.** Both designs have moved on from what most of this page analyses. Current as of December 2026:
- **Registration:** EIP-8483, in Heze, sent from the withdrawal address. `pq_data` is 80 B: a 40 B XMSS key and a
  40 B VRF root, with a leanXMSS proof of possession at any leaf (by convention leaf 0). Consolidation sources need no
  proof of possession (consensus-specs #5987). EIP-8483 replaced EIP-8450. Validators that don't register are exited at
  the PQ fork.
- **Keys:** single-layer leanXMSS of height 32, pruned to the leaves a key will use. 160-bit (leanVM
  `bindings-v0.24.0-beta.1`): 80 chains, 40 B keys, 2,264 B signatures. Earlier: 72 chains and 1,894 B at 144-bit,
  and 64 chains and 1,556 B before that.
- **Signer-chosen leaves:** any leaf verifies, and the 8-leaves-per-slot map is gone; the validator guide's example is
  a counter. That resolves Issue 1.
- **Two fork drafts:** `pq-orbit` (eda0e51e and later: `CORE_SIZE` 7,168, `ORBIT_SIZE` 1,024, the
  orb-devnet-0 target), and `pq`, which keeps Gasper (pq-devnet-5). For deposits we assume EIP-8394 as
  ethereum/EIPs#12968 revises it: signed deposits that bind (XMSS key, VRF root, withdrawal credentials, sweep
  threshold) and an EL key registry, replacing pq-orbit's unsigned deposits and EIP-8205 preregistration
  ([`registration-and-deposits.md`](../registration-and-deposits.md)). The VRF tree in `pq-orbit` has depth 32.
- **DV costs, measured at 3-of-4 and 160-bit:** 1.42 MB of DKG traffic per leaf per operator. A 3-year `gasper-v0`
  key (312,336 leaves) is ~440 GB; an 8-week devnet `orbit-v0` key (16,712 leaves) ~24 GB. The public cache is
  4,820 B per leaf (~1.5 GB per 3-year key), held by charon.
- **Our layouts** reserve fixed one-off leaves: 0 for the proof of possession, 1 for the deposit binding, 2 for the
  exit ([`signer-api.md`](../signer-api.md)).

The sections below are kept for the record. Where they mention a "top layer", 64-byte registrations or 2,404 B
signatures, they describe the earlier two-layer design.

## TL;DR

- **Gasper isn't the problem. Fixed leaf allocation is.** Every validator message except attestations signs at
  `8 × slot + offset`, so a bottom tree covers 8,192 slots (27 hours). Duties arrive about an epoch ahead, so a DV
  must build every window's tree: **34–103 GB of MPC per validator per node per day** (2.8–8.4 Mbps), or 12–36
  validators per node on half a 200 Mbps link. Dense allocation would make that **~100× smaller**. `pq-dc` is the same
  or slightly worse.
- **The VRF tree is big, but it doesn't block us.** It has one leaf per slot (depth 31). The owner can overwrite the
  root before the fork, but it's frozen from the fork on. Even single signers don't build it at startup: the devnet
  tooling precomputes the 2^31-leaf trees on a GPU
  ([ethereum-package #1526](https://github.com/ethpandaops/ethereum-package/pull/1526)).
  - **Possibly one tree per cluster.** As we read the spec, one VRF tree can serve every validator in a cluster (Issue 2),
    which would divide the MPC cost below by the cluster's validator count.
  - **Built in MPC**, 51 years of real leaves cost **0.6–3.9 TB per validator per node** (7–43 hours at 200 Mbps).
  - **Built in the clear** from a seed every operator holds, it costs an hour of CPU. Any one operator could then
    predict the validator's RANDAO reveals, just as a solo staker can predict its own. That loses a threshold
    property but costs no safety.
- **Registration goes only through the withdrawal address** (EIP-8483), and **unregistered validators are exited at the
  fork**. A DV's operators can generate the keys, but the stake owner's withdrawal address has to submit them. Only
  `0x02` (compounding) validators can register, so `0x01` validators switch first. A withdrawal contract that can't
  make both calls exits all of its validators.
- **Exits change.** Voluntary exits become execution-layer requests signed with leanXMSS at a reserved leaf, so
  pre-signed BLS exits stop working at the fork. Clusters need to pre-sign leanXMSS exits.
- **Helps DVs:**
  - attestations sign one leaf per target epoch, so that range is dense: one tree per ~291 days;
  - aggregators are sampled, so there are no selection proofs;
  - there are no sync committees.

## 1. What the fork specifies

| | `pq` branch |
|---|---|
| Consensus | Gasper (`pq-dc`: decoupled consensus, with a 1,024-member head-vote committee per slot) |
| Signature | leanXMSS, 2,404 B when written (now 2,264 B, single layer); blocks carry one STARK `proof` over their attestations' signatures |
| Leaf map | reserved leaves `[0, 2^15)` for exits, preregistrations and other one-offs; attestations at `2^15 + target_epoch`; builder bids in their own range; everything else at `2^15 + 2^29 + 2^30 + 8 × slot + offset` |
| Offsets per slot | proposer, aggregate, PTC, proposer preferences, payload envelope (`pq-dc` adds head vote) |
| RANDAO | the slot's VRF secret plus its Merkle branch, from a depth-31 tree registered before the fork |
| Aggregators | an aggregation committee per beacon committee, sampled by balance; no selection proofs |
| Registration | EIP-8483: 64 bytes when written, now 80 (40 B XMSS key + 40 B VRF root) from the **withdrawal address**, with a leanXMSS proof of possession checked by the predeploy |
| Unregistered | given an unusable key derived from the BLS key, exited at the fork, withdrawable 2^14 epochs later; `0x00` credentials stay locked |
| Deposits | no signature; a leanXMSS-signed preregistration binds key, withdrawal credentials and VRF root |
| Exits | execution-layer requests, leanXMSS-signed, verified by the system contract; anyone can submit one |

### Deposit, withdrawal, consolidation and exit contracts

As of the `pq` branch in December 2026, **the existing execution-layer contracts stay.** Requests keep their formats,
and a few fields change meaning:

| contract or request | after the fork |
|---|---|
| **deposit contract** (unchanged) | the 48-byte `pubkey` is 16 zero bytes followed by the 32-byte XMSS key. Deposits carry no signature: the first 32 bytes of the 96-byte signature field are the new validator's VRF root. The contract never checked BLS signatures, so its `deposit_data_root` check still works |
| **withdrawal requests** (EIP-7002, unchanged) | the same padded XMSS key in the pubkey field. Requests that name a BLS key are ignored after the fork. A full exit by the withdrawal address (`amount = 0`) still needs no validator signature |
| **consolidation requests** (EIP-7251, unchanged) | the same padded XMSS keys; BLS-keyed requests are ignored |
| **preregistration** (new system contracts, request types `0x07` validator, `0x08` builder) | binds an XMSS key to its withdrawal credentials (and VRF root), signed by the key. The contract checks the signature. Stops front-running, now that deposits carry no signature |
| **voluntary exits** (new system contract, request type `0x09`) | the validator signs its exit with XMSS, the contract checks it, and anyone can submit it. Exits leave the block body. `VoluntaryExitRequest` carries only the pubkey; the exit's EIP is still `EIPXXXX` |
| **PQ registration** (EIP-8483 predeploy, now in Heze) | before the fork, the withdrawal address registers the XMSS key and VRF root |

*December 18 on:* the deposit and preregistration rows above are superseded in our model by EIP-8394 as
ethereum/EIPs#12968 revises it (a draft). It adds a new deposit contract with signed deposits that bind the
credentials, an EL key registry that reverts repeat deposits, an optional set-once preregistration, and unsigned
top-ups. It stops legacy deposits and EIP-8483 forwarding at its fork. See
[`registration-and-deposits.md`](../registration-and-deposits.md).
| `BLSToExecutionChange` | disabled |

- **Legacy requests.** A deposit naming a BLS key after the fork creates a validator with a placeholder key, which is
  exited at once and refunded through the sweep.
- **An alternative design.** EIPs PR #12235 ("Post-quantum-ready deposit contract", Kev, Tom Wambsgans, Thomas
  Coratger, Draft) proposes a second deposit contract:
  - variable-length keys (up to 8 KB), a scheme ID and opaque credential metadata;
  - no deposit Merkle tree;
  - a system call that retires BLS deposits.

  Single-layer leanXMSS fits the old 48-byte field, so the `pq` branch doesn't need it.
- **For DVs and staking contracts.**
  - A withdrawal-address contract that sends EIP-7002 or EIP-7251 requests keeps working if it can supply the
    validator's new padded XMSS key. One that only knows BLS keys can't.
  - Exits signed by the validator go to the new exit contract.
- **Ask for the exit EIP.** Sign over the chain only, with no epoch or fork version, so pre-signed exits stay valid
  indefinitely, as EIP-7044 did for BLS exits.

## 2. Issues for distributed validators

### Issue 1: fixed per-slot allocation costs ~100× the MPC

- **Why it bites.** A bottom tree covers 2^16 consecutive leaves. Fixed allocation spends 8 of them on every slot
  whether or not the validator has a duty there. Proposer, PTC, aggregation and head-vote assignments come about an
  epoch ahead, and a tree takes 36–109 minutes of MPC at 200 Mbps. So a DV can't wait to see its duties: it has to
  build every 27-hour window.
- **Filler helps a little.** Offsets the validator never signs at (3 of 8 on `pq`, 2 on `pq-dc`) can be random filler.
- **What it costs, per validator per node:**

  | allocation | MPC per tree | average load | validators per node on half of 200 Mbps |
  |---|---|---|---|
  | `pq`, slot duties | 34–103 GB per 27 h | 2.8–8.4 Mbps | 12–36 |
  | `pq-dc`, slot duties | 41–123 GB per 27 h | 3.3–10 Mbps | 10–30 |
  | attestations, one leaf per epoch | 55–164 GB per 291 days | 0.02–0.05 Mbps | ~2,000–5,700 |

- **Top layer.** With one top key per window, 34 years of slot duties need ~11,000 real top keys, not 2^12. That's
  9–27 GB at registration, still minutes.
- **This is pqdv ask #2.** We asked EIP-8450's switch fork for dense allocation; `pq` picks the fixed schedule.
- **Ask:** per-duty ranges with signer-chosen leaves, as attestations already do by target epoch. The verifier checks
  the range, and two messages at one leaf count as equivocation. A validator's slot duties come to a handful a day, so
  one tree would last months.

### Issue 2: the VRF tree, one secret per slot for life

- **The structure.**
  - Leaf `slot` is `keccak256("VRF_LEAF" ‖ secret ‖ slot)`, at depth 31.
  - The RANDAO reveal is the slot's secret plus its branch.
  - Before the fork, the owner can overwrite a registration, as long as both halves are new. From the fork on, the root
    "cannot be changed".
- **Three ways for a DV:**

  | approach | cost per validator per node | property |
  |---|---|---|
  | **every operator holds the VRF seed**; tree built in the clear | ~1 CPU-hour, no MPC | any one operator can predict the RANDAO reveals, like a solo staker. No forgery, no slashing risk. A departed operator keeps that knowledge for life |
  | **MPC, 51 years of real leaves**, filler elsewhere | 0.6–3.9 TB, 7–43 h at 200 Mbps | nobody can predict reveals; seed or secret shares are reshared on operator changes |
  | **MPC, 3 years of real leaves** | 40–242 GB, 27 min–2.7 h at 200 Mbps | needs a way to renew the root after the fork, which it forbids |

  1–2 Keccak-f per leaf: 1 if each secret is a local threshold-PRF term; 2 if it's derived from a Shamir-shared seed
  as the spec derives it, which keeps resharing simple.
- **Opening is cheap.** A proposal opens one secret: either a threshold-PRF reconstruction, or one Keccak-f in MPC
  computed during the proposer lookahead.
- **One tree per cluster? Our reading, not a settled property.**
  - A leaf is `keccak256("VRF_LEAF" ‖ secret ‖ slot)`, with no validator index.
  - Deposits don't check that VRF roots are unique, and EIP-8483 now checks only the XMSS key.
  - So several validators can register the same root. Under Gasper each slot has one proposer, so a shared tree
    opens no secret earlier than a per-validator tree would, and the MPC cost becomes once per cluster.
  - **Caveats:**
    - EIP-8453 carries VRF proofs in more messages than the block, which needs rechecking.
    - A frozen root ties the reveal secrecy of all those validators together for life.
    - The spec could bind leaves to the validator index. We'd ask it to say either way.
- **Upgrade path before the fork.** Register with a shared-seed tree now, then overwrite it with an MPC-built tree
  (and a new leanXMSS key) before the fork.
- **Ask:**
  - Let the VRF root be renewed after the fork, or give the VRF tree two layers like leanXMSS, so threshold signers
    can commit a few years at a time.
  - Failing that, say that leaves a validator will never open may be arbitrary. Otherwise implementations may assume
    the whole tree derives from one seed.
  - Say whether validators may share a VRF root.

### Issue 3: registration belongs to the withdrawal address

- **Who acts.** EIP-8483 honours a request only from the execution address in the withdrawal credentials. Operators
  generate the leanXMSS key, VRF root and proof of possession, and hand 64 bytes plus the proof to the owner.
- **Compounding credentials only** (since 11-26).
  - `0x00` and `0x01` validators must switch to `0x02` before they can register, which takes one more request from
    the withdrawal address.
  - Exiting or consolidating removes the registration, and an exited validator can't register again.
- **Withdrawal contracts.** A contract can register only if it can call the predeploy, and, for `0x01` validators,
  request the switch to `0x02`. Upgradeable contracts and contracts with a generic call can. Immutable ones can't, so
  their validators are exited at the fork.
- **No operator path.** EIP-8450's BLS-authorized registration doesn't exist here. charon's role is to produce the
  material and the proof; the owner submits.
- **Overwrites.** The owner can overwrite a registration before the fork, and only the XMSS key has to be new; the VRF
  root may stay. If a key generation is rerun, the cluster keeps signer state for every key it handed over until the
  fork settles which one is registered.

### Issue 4: deposits, preregistrations and exits need leaves set aside

- **One-off messages each use a leaf.** That covers the proof of possession (leaf 0, consensus-specs #5941),
  preregistrations and each pre-signed exit.
  - The `pq` branch first reserved the first 2^15 leaves for these. Since the December move to a free leaf counter,
    the spec just says "a new leaf".
  - For DVs, our leaf-allocation layout reserves them again: leaf 0 for the proof of possession, leaves 1…R for the
    preregistration and exits, and the duty counter after that. The pruned key includes them from day one.
- **Pre-signed exits.** Today's pre-signed BLS exits are void after the fork.
  - A pre-signed exit spends its leaf when it's signed, not when it's published, so it never races the duty counter.
  - A cluster can sign the preregistration and a few exits during cluster creation, while the ceremony holds the
    shares, and hand them to the stake owner.
  - Otherwise it signs them later in a normal session, or the withdrawal address exits through EIP-7002.
- **Deposit front-running.** Under EIP-8394 as revised, a new validator's key signs its deposit binding (leaf 1), and
  the contract's key registry reverts any repeat deposit. That's one more threshold signature in the cluster-creation
  flow.

### Issue 5: STARK aggregation for aggregators

- **The beacon node proves.** In the proposed validator API
  ([beacon-APIs #684](https://github.com/ethereum/beacon-APIs/pull/684)), `getAggregatedAttestationV2` returns the
  aggregate with its STARK `AttestationProof`.
  - The aggregator collects until its cutoff (4.8 s into the slot for the first of four staggered seats), then has
    2.4 s to prove.
  - The signed `AggregateAndProof` includes the proof, so the cluster signs after proving.
- **Not every node may be able to prove in time.** The inputs are public, so any capable node's beacon node can prove
  and the others verify and co-sign. Coverage strategies and timing are in [`dv-architecture.md`](dv-architecture-2026-11.md).
- **Aggregation is best effort.** Four seats per committee, no direct penalty, and gossip drops an aggregate whose
  attesters are already covered.
- **Open question:** prover cost per aggregate on operator hardware, which pq-devnet-1 is measuring.

## 3. What it means for the roadmap

- **Under EIP-8483, the VRF tree must be final by the fork.** Registration carries the VRF root. Overwrites are allowed
  until the fork, so an MPC-built tree can replace a shared-seed one. The top layer is minutes; the VRF tree
  dominates.
- **Under an emergency fork, timing is set from outside.** Validators that haven't registered are exited, so
  registration tooling, including the owner hand-off, has to exist before the fork is scheduled.
- **The shared-seed VRF is the fallback.** If an emergency comes first, a cluster can register with an in-the-clear
  VRF tree and the MPC leanXMSS top layer: minutes per validator.
- **charon's build order:**
  1. top-layer MPC with the proof of possession;
  2. VRF tree, shared seed first, MPC later;
  3. owner hand-off of the 64 bytes and the proof, plus the `0x02` switch where needed;
  4. leanXMSS pre-signed exits.
- **A devnet target.** Run a charon cluster on a pq-devnet, with stock beacon nodes accepting its messages. Milestones
  are in [`dv-architecture.md`](dv-architecture-2026-11.md#7-a-devnet-path).

  BLS-authorized registration stays useful only if EIP-8450's path survives.
