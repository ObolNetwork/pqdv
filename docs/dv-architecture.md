# How a post-quantum DV runs

*January 2027. Describes charon's experimental branch
[`oisin/pqdv`](https://github.com/ObolNetwork/charon/tree/oisin/pqdv) and
[tlxmss](https://github.com/ObolNetwork/tlxmss), for Izar (consensus-specs v1.7.3–v1.7.5, orbit included). Formats
are v0 and change freely until something runs on a public devnet. The call-by-call interface for validator clients
and remote signers is in [`signer-api.md`](signer-api.md).*

## Roles

| | Holds | Does |
|---|---|---|
| **Validator client (VC) or its signer** | one key share, the leaf record, slashing protection | posts round-1 shares, checks every commitment by proof, records each leaf before it opens it, signs partials |
| **charon** | the cluster lock, the public cache, round-1 shares in memory while a duty is in flight | agrees duty data in QBFT, allocates leaves, combines partials from public data, verifies and publishes |
| **Beacon node** | nothing new | serves duties and receives a standard leanXMSS signature |

**charon is a public-data combiner.** It opens the public cache and the keystore's clear fields, never a password or a
share. A compromised charon can cost its operator duties. It can't extract a share or make the cluster sign two
messages at one leaf, because the other operators' leaf records and QBFT stop that. A signer trusts its own charon's
decision, so an operator's charon, VC and signer count together as one operator fault.

**The signer can be remote.** A VC that already runs distributed duties can hold no share and forward the two signing
calls (reserve and sign) to a remote signer, which keeps the share, the leaf record and slashing protection. Our
[DVTEE](https://github.com/ObolNetwork/dvtee) signer does this for attestations and PTC votes, and our Silver fork's
keyless mode uses it ([`signer-api.md`](signer-api.md)).

## Signing: PRAWNS in two steps

Threshold signing uses the hash-only instantiation of PRAWNS[^prawns] ([`prawns.md`](prawns.md)). The key ceremony
computes every hash-chain value jointly and publishes each one masked by a threshold PRF. That masked table, with a
20 B commitment to each leaf's randomness, is the **public cache**: 4,820 B per leaf, identical at every operator.
Signing then hashes no secret:

1. **Round 1: randomness.** At slot 20 of epoch E, each VC posts its round-1 shares for E + 1's duties, one per QBFT
   round 1..K and quorum: 180 B per attestation at 3-of-4 with K = 3 (PTC votes use K = 1), each masked under a context
   derived from the tag `threshold-leanxmss/v1` and the duty. The shares ride on charon's QBFT **COMMIT** messages for
   a prepared value, so the combined randomness ρ forms only once the cluster has locked the duty data. charon checks
   ρ against the leaf's commitment. If the decision certificate's COMMITs lack a complete quorum, matching COMMITs
   from outside it can complete one within a short bounded wait; otherwise the duty is missed. There is no
   post-decision exchange.
2. **Round 2: opening.** The VC fetches the duty data. An `Eth-DV-Selections` header carries the signing root, the
   leaf, ρ and the quorums. The VC checks ρ, records the leaf durably, and submits a partial through the usual submit
   endpoint. charon combines a complete quorum from the public cache, verifies the result and publishes a standard
   2,264 B signature, which the unmodified verifier accepts.

PRAWNS needs `t > (n + f)/2`, which charon's `t = ceil(2n/3)` meets at BFT `f`.

![Critical path of a PQ attestation duty](fig/pq-round1-critical-path.svg)

**Round 1 stays on COMMIT.** The alternative carries the VC's round-1 shares as a request header on
`GET attestation_data`, with charon exchanging them after the decision. It needs no epoch-ahead POST and no state
between epochs, which is simpler for VC teams. But since Gloas, charon starts attester consensus at slot start and
usually decides well before the due time. On COMMIT, ρ is ready with the decision, so the VC signs as soon as it has
the data. An extra exchange after the decision would add a network round trip to every duty.

**Timing on a devnet.** On a local Izar devnet with real Silver beacon nodes, the combined attestation reached the
beacon node about 0.2 s into the slot at the median (max about 0.5 s across two runs), roughly 2.8 s before the 3 s
due time, about 0.14 s after the block arrived. PTC votes combine about 70 ms after the 6 s payload due time in the
readiness test, against a 9 s deadline.

## The VC never holds the cache

A signer must check ρ against the leaf's 20 B commitment before round 2. The full cache is ~151 MB for an eight-week
devnet key and ~2.4 GB for a full three-year key (~1.3 GB with `--minimal`), which no VC should carry. So:
- at the key ceremony, every operator validates the full cache and signs its SHA-256 and SSZ `hash_tree_root` in the
  cluster lock;
- in its reply to the round-1 POST, charon returns each leaf's commitment with an SSZ proof against that root (532 B
  per entry for an eight-week key of 31,360 leaves, 660 B for a three-year key of 507,878);
- the VC checks the proof against the root pinned from the signed lock, then keeps that commitment fixed for the leaf.

There is no mode where a signer trusts charon's commitment unchecked: trusting charon's decided data doesn't give it
authority to choose which chain positions a share opens. A signer that can hold the whole cache, such as a TEE, may
verify it once and seal the commitments instead.

## Leaf layouts

Each leaf signs once, so every operator must place duties on leaves the same way. A layout does that
deterministically (tlxmss `src/layout.rs`, charon `eth2util/dvlayout`):

| Leaves | `orbit-v0` (Izar) |
|---|---|
| 0 | proof of possession (EIP-8483) |
| 1 | the EIP-8394 deposit proof of possession |
| 2 | reserved for a future exit execution request |
| 3 to 15 | spare one-offs |
| 2²⁴ + (e − e₀) | the attestation of epoch e, for core and orbit keys alike |
| 2³⁰ + class × 2¹⁶ | proposer (block and payload envelope), proposer preferences; no aggregates in Izar |
| 2³¹ + (e − start) | the PTC vote of epoch e (absent in `orbit-v0-minimal`) |

- **One-offs have fixed leaves.** The proof of possession is a canonical message, so re-signing is idempotent. The
  deposit proof is signed once; charon's `create deposit` follows an older draft of the EIP-8394 revision and doesn't
  yet match the merged EIP, so don't sign it for a key you mean to keep. Izar has no signed voluntary exits
  (validators exit with an EL withdrawal request), so leaf 2 signs nothing until the exit execution request the spec
  announces exists. Spare leaves take only an explicit re-bind. Details are in
  [`registration-and-deposits.md`](registration-and-deposits.md#fixed-one-off-leaves).
- **Every key gets the epoch-indexed attestation window,** and signs an epoch's leaf only when selected. A counter
  sized for expected orbit draws has about even odds of running out over a key's life, and breaks under promotion and
  demotion. We pay for unused epochs instead.
- **PTC votes use an epoch window too.** A validator sits in one slot's committees per epoch, and the PTC draws from
  that slot's committees, so it holds at most one PTC seat per epoch whatever the PTC and core sizes. The leaf follows
  from the epoch, with no counter. charon signs PTC votes today.
- **Proposals will take leaves from paced counters** per class, agreed in consensus. The keys already carry the
  classes, so the same keys can propose once charon signs proposals.
- **Sizes depend on the network.** Keys for a pre-defined network (mainnet, Hoodi, Sepolia) get mainnet-class
  proposer and preferences classes: twice the expected proposals of an 8,192 ETH validator on 35M ETH, 378 leaves each
  for 8 weeks and 7,387 for 3 years. Keys for a custom devnet get larger classes (4,096 and 2,048 for 8 weeks), since
  small networks propose far more often. The attestation and PTC windows dominate every key: an 8-week mainnet-class
  key is 25,972 leaves (13,372 with `--minimal`), a 3-year one 507,878 (261,334). Costs are in [`costs.md`](costs.md).
- **`--minimal`** (layout `orbit-v0-minimal`) leaves the PTC window out, roughly halving a key. Those validators
  don't take part in the PTC, which earns no rewards in Izar.
- **Lifetime.** `--key-lifetime` takes years, months, days or hours; the default is 3 years. Izar has no key rotation,
  so a key's lifetime bounds how long its validator can sign; after that the route is a new cluster and a
  consolidation. charon logs the keys' remaining lifetime at startup and warns as expiry approaches.

## Leaf records and restarts

- **The signer keeps one record per leaf class:** a base, a window of 64 leaves above it with the root signed at each,
  and the last (leaf, root). A used leaf can be re-opened only for its own root. The record is written and synced
  before any share leaves.
- **Records move between signers as EIP-8559 files**[^eip8559]: EIP-3076 plus `used_leaf_ranges` per leanXMSS key.
  An import is a union of ranges. `pubkey` is the group key, the same at every operator, so files are kept per share.
- **Restart fences.** If a signer can't rule out a lost or rolled-back record (a restore, an EIP-8559 import, a lost
  record), it starts behind a **boot fence**: with its clock's upper bound at boot in epoch C, the first attestation
  target it allows is **C + 3**. A previous run released nothing more than one epoch ahead of its clock, so nothing at
  or above the fence was ever opened. A routine restart with an intact record costs nothing.
- **charon puts safety over uptime for PQ duties.** After a restart it observes, and doesn't vote in, any PQ instance
  that may have started before boot: a persisted participation mark plus a clock fence. A missing or unreadable mark
  waits until C + 3, and a fresh mark found after the cluster's first possible duty waits out the epoch, with no flag.
  That covers charon's own mark states. A stale but readable mark, such as from a restored backup, resumes as normal,
  so the signer's rollback protection and exclusive ownership of each share need their own controls.
- **DVTEE recovers on every start.** It takes its clock from a quorum of Roughtime and NTS servers and fences every
  start at C + 3. A signer that provably started by epoch 1 of a new chain (its first trusted-time reading) also
  accepts source epoch 0, so a chain whose justification depends on it can't deadlock at genesis. Operators shouldn't
  restart signers during prolonged non-finality.

## Cluster shapes and security

This is the one place for cluster shapes; other docs link here. **The targeted shapes are 2-of-3 (tests), 3-of-4,
4-of-6 and 5-of-7. No three-Byzantine shape is supported in this release.**

| Shape | Q | f | A | S | E | Offline capacity | DKG holder check (H > m) | Terms per node (signing / MPC) | Targeted | Library accepts | Integrated test |
|---|---:|---:|---:|---:|---:|---:|---|---:|---|---|---|
| 2-of-3 | 2 | 0 | 0 | 0 | 0 | 1 | 2 > 1 pass | 2 / 2 | tests only | tlxmss main | no |
| **3-of-4** | 3 | 1 | 1 | 1 | 1 | 1 | 2 > 1 pass | 3 / 3 | **yes** | tlxmss main | **passed** (readiness test; local devnets) |
| **4-of-6** | 4 | 1 | 1 | 1 | 1 | 2 | 3 > 2 pass | 10 / 10 | **yes** | tlxmss main, with every-quorum DKG and dealer tests | not yet |
| **5-of-7** | 5 | 2 | 2 | 2 | 2 | 2 | 3 = 3 fail | 15 / 20 | **conditional target** | tlxmss main, as a named exception; every-quorum DKG and dealer tests | not yet |
| 3-of-5 | 4 | 1 | 2 | 0 | 1 | 1 | 3 > 2 pass | 6 / 6 | no | tlxmss main | no |
| 4-of-7 | 5 | 2 | 2 | 0 | 1 | 2 | 4 > 3 pass | 20 / 20 | no | tlxmss main, with every-quorum tests | no |
| 4-of-5 | 4 | 1 | 2 | 2 | 2 | 1 | 2 = 2 fail | 4 / 6 | no | refused | no |
| 5-of-6 | 4 | 1 | 1 | 3 | 2 | 1 | 2 = 2 fail | 5 / 10 | no | refused | no |
| 5-of-8 | 6 | 2 | 3 | 1 | 2 | 2 | 4 > 3 pass | 35 / 35 | no | tlxmss main | no |
| 6-of-10 | 7 | 3 | 3 | 1 | 2 | 3 | 5 > 4 pass | 126 / 126 | no | tlxmss main | no |
| 7-of-10 | 7 | 3 | 3 | 3 | 3 | 3 | 4 = 4 fail | 84 / 126 | no | refused | no |

**The columns.** n operators, threshold t:
- **Q** = ⌈2n/3⌉ is charon's QBFT quorum, and **f** = ⌊(n−1)/3⌋ its nominal fault budget for safety and progress.
- **A** = 2Q − n − 1 is how many faulty operators two decision quorums can absorb and still share an honest member.
  Within that, QBFT's ordinary justified path can't decide two values for one instance.
- **S** = 2t − n − 1 is the same count for two signing quorums. Within it, every pair of signing quorums shares an
  honest signer, and that signer refuses a second root at a leaf.
- **E** = t + Q − n − 1 is the largest b that meets the flow spec's early-release condition t + Q > n + b.
- **Offline capacity** = n − max(t, Q). Beyond it, consensus or signing can't complete. It assumes no additional
  withholding faults, and isn't a separate budget to add to the Byzantine count.
- **H** = n − t + 1 is how many operators hold each signing term, and m = ⌊(n−1)/2⌋ is the MPC's honest-majority bound.
  With H > m, every signing term keeps an honest holder through key generation, up to m faults.
- **Terms per node:** signing C(n−1, t−1), MPC C(n−1, m). Key-generation cost grows with them: 3-of-4 sends 1.42 MB per
  leaf per operator, 4-of-6 1.56 MB, 4-of-7 1.55 MB ([costs](costs.md)).

**What the table guarantees.** The assumptions:
- a fixed roster and key generation;
- static corruption of b < t operators;
- every honest signer keeps a single durable history and signs only its own honest charon's decision;
- every authorization for a key and leaf maps to the same decision instance.

Under them, two conflicting threshold authorizations at one leaf need both A and S to be exceeded: either protection
alone excludes them. These are conditional guarantees about conflicting authorizations, not an exact number of
operators sufficient to forge. Where both defences must hold independently, the binding figure is min(A, S).

**Why 5-of-7, not 4-of-7, for two faulty operators.**
- Both have Q = 5, so A = 2.
- 5-of-7 also has S = 2: its signing quorums overlap in at least three operators. It meets the release condition at
  two (10 > 9).
- 4-of-7 has S = 0: its signing quorums share at least one operator, which may be faulty. If agreement is lost, nothing
  independent excludes two signatures at one leaf. It also misses the release condition at two (9 = 9).
- A compromised charon counts as a faulty operator. One Byzantine operator plus one compromised charon totals two,
  which is still within seven-node agreement.
- Silver's local quorum list holds 16. 4-of-7 needs 20 per operator, and 5-of-7 needs 15.

**The 5-of-7 condition.** 5-of-7 targets two faulty operators under a fixed membership and static corruption model.
Both decision quorums and signing quorums overlap in at least three indices. During key generation the honest-holder
condition holds for two faults but is not guaranteed at three. A completed ceremony outside that bound may leave some
duties unable to sign reliably. Three-fault ceremony integrity, adaptive security and simultaneous additional outages
are outside this claim.

**Agreement is per duty, a leaf is per key and epoch.** QBFT runs one instance per duty type and slot, while an
attestation leaf belongs to a key and its target epoch. If honest operators assigned different slots to one key's
epoch, after a reorg, a restart or a differing duty view, those would be different instances. A wouldn't cover them,
and only S and each signer's leaf record would. Shapes with S = 0 have no protection in that case. A test with two
duty views that assign different slots in one epoch is required before relying on A alone.

**QBFT's comparison path.** A holds for QBFT's ordinary justified rounds. charon's optional attestation comparison
has a branch outside that argument, so claims with comparison enabled need their own multi-round tests.

The key ceremony runs with no dealer and no coordinator, and erases its MPC keys at the end. A deviation it detects
fails the ceremony and activates no key. Under the honest-holder condition above, the result is consistent. A trusted
dealer (`tlxmss deal`, or `charon create cluster` as in v1) sees every secret, so it's only for disposable keys.

**Who vouches for a key ceremony.** The lock's `dkg_algorithm` names the type of ceremony that made the keys
(`leanxmss-dkg/1` or `dealer/1`). The operators' signatures in the lock are those operators attesting to the cluster's
terms and to having completed the ceremony. So whoever relies on a cluster checks with its operators, ideally
through something credible such as each operator's ENS name resolving to its operator address.

## Transport and identity

charon's PQ branch requires hybrid TLS 1.3 with X25519MLKEM768 on every p2p link by default, with no Noise and no
classical fallback, so recorded key-generation traffic stays confidential against a future quantum computer. That has to
be in place before any PQ key ceremony runs. Released charon already negotiates X25519MLKEM768 by default on TCP and
QUIC, through Go's TLS defaults, but an active attacker could still force the Noise fallback. Peer identities are still
secp256k1. A forged identity is one more faulty peer, which QBFT tolerates, so post-quantum node identities (ML-DSA) are
wanted but not urgent.

## Readiness

**In process.** `TestPQDVReadiness` in charon runs a 3-of-4 cluster: the PQ key ceremony for 32 keys, four nodes
assembled exactly as `charon run` assembles them, an Izar beacon mock, and four VCs, over full 32-slot epochs on the
wall clock with Gloas timing. One node crashes mid-duty and restarts, and in the next epoch another node is offline.
Every attestation and PTC vote combined and verified before its deadline at every node that was up, except PTC votes
whose round-1 leader was down, and no leaf was opened for two roots. Latency is quoted from the due time, when a
normal VC signs (3 s into a 12 s slot):
- **mock VCs at 12 s slots:** combined attestations about 0.1 s after the due time at the median and 1.2 s at worst
  (slots led by the offline node decide in QBFT round 2), against a deadline 3.6 s after it; PTC votes about 70 ms
  after the 6 s payload due time;
- **real VCs:** `silver-vc --distributed`, from our
  [public fork of Silver](https://github.com/ObolNetwork/pq-silver/tree/distributed-mode-devnet1) (an Izar client),
  runs in place of the mock, embedded (holding a share) or keyless (forwarding to DVTEE). With Silver on all four
  nodes the combined signature lands before the due time, because Silver signs when the block arrives.

**Local devnets.** Four `charon run` nodes, four keyless `silver-vc` and four DVTEE signers, against real beacon
nodes, with our validators in genesis:
- **an Izar devnet of Silver beacon nodes:** every DV attestation included on chain in the measured epochs, across two
  runs; the combined attestation reached the beacon node about 0.2 s into the slot at the median;
- **a replica of orb-devnet-2** (its images and config, charon fronting Lighthouse, Teku, Lodestar and Prysm): every
  DV attestation included. The Lighthouse and Prysm fronts submitted; Teku's and Lodestar's need fixes.

Also tested in process: a restart after the slot-20 post, the same restart with another node offline, and delayed
COMMITs. Safety held in each. With the VC posting its round-1 shares again to a restarted node, the overlapping
case lost only the restart slot's duties.

Per signature, a validator client spends about 24 ms of CPU for one quorum and charon about 10 ms to combine (medians
on a loaded desktop CPU, tlxmss `signing_step_timings`).

Not yet: proposals, a public devnet, a multi-host cluster over real links, and an audit.

[^prawns]: Boneh, Bünz, Justin D., Litchev, Nazirkhanova. *PRAWNS: Threshold Hash-Based Signatures from Threshold
    PRFs*. IACR ePrint 2026/2142. <https://eprint.iacr.org/2026/2142>
[^eip8559]: EIP-8559 (Draft), leaf-record interchange. <https://github.com/ethereum/EIPs/pull/12926>
