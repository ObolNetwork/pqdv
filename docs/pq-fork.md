# The `pq` emergency fork and EIP-8483, read for distributed validators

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

**Update, 2026-12-07.** The `pq` branch has since moved on from what this page analyses:
- **Single-layer leanXMSS:** height 32, 64 chains, 1,556 B signatures.
- **Signer-chosen leaves:** verifiers no longer check leaves, and the 8-leaves-per-slot map is now only a guide
  example, replaced by a counter. That resolves Issue 1.
- **Pruned keys** in the reference library.
- **EIP-8483 moved to Heze,** and the PTC shrank to 128 members.

Issue 1 below is kept for the record. The current DV costs are in [`economics.md`](economics.md).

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
| Signature | leanXMSS, 2,404 B; blocks carry one STARK `proof` over their attestations' signatures |
| Leaf map | reserved leaves `[0, 2^15)` for exits, preregistrations and other one-offs; attestations at `2^15 + target_epoch`; builder bids in their own range; everything else at `2^15 + 2^29 + 2^30 + 8 × slot + offset` |
| Offsets per slot | proposer, aggregate, PTC, proposer preferences, payload envelope (`pq-dc` adds head vote) |
| RANDAO | the slot's VRF secret plus its Merkle branch, from a depth-31 tree registered before the fork |
| Aggregators | an aggregation committee per beacon committee, sampled by balance; no selection proofs |
| Registration | EIP-8483: 64 bytes (XMSS key + VRF root) from the **withdrawal address**, with a leanXMSS proof of possession checked by the predeploy |
| Unregistered | given an unusable key derived from the BLS key, exited at the fork, withdrawable 2^14 epochs later; `0x00` credentials stay locked |
| Deposits | no signature; a leanXMSS-signed preregistration binds key, withdrawal credentials and VRF root |
| Exits | execution-layer requests, leanXMSS-signed, verified by the system contract; anyone can submit one |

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

### Issue 4: deposits, preregistrations and exits use reserved leaves

- **Each one-off message consumes a reserved leaf.** The proof of possession (leaf 0 in EIP-8483), preregistrations
  and each pre-signed exit take one of 2^15 reserved leaves, in bottom tree 0. That tree can be a few real one-time keys plus filler.
- **Pre-signed exits.** Today's pre-signed BLS exits are void after the fork. Clusters that hand exits to stake
  owners need to pre-sign leanXMSS exit requests. Each uses a fresh reserved leaf, so a cluster has to record which
  leaves it has spent.
- **Deposit front-running.** New validators preregister, signed at a reserved leaf, before depositing. That's one
  more threshold signature in the cluster-creation flow.

### Issue 5: STARK aggregation for aggregators

- **The beacon node proves.** In the proposed validator API
  ([beacon-APIs #684](https://github.com/ethereum/beacon-APIs/pull/684)), `getAggregatedAttestationV2` returns the
  aggregate with its STARK `AttestationProof`.
  - The aggregator collects until its cutoff (4.8 s into the slot for the first of four staggered seats), then has
    2.4 s to prove.
  - The signed `AggregateAndProof` includes the proof, so the cluster signs after proving.
- **Not every node may be able to prove in time.** The inputs are public, so any capable node's beacon node can prove
  and the others verify and co-sign. Coverage strategies and timing are in [`dv-architecture.md`](dv-architecture.md).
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
  are in [`dv-architecture.md`](dv-architecture.md#7-a-devnet-path).

  BLS-authorized registration stays useful only if EIP-8450's path survives.
