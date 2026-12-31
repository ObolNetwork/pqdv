# How a post-quantum DV runs

*December 2026. Describes charon's experimental branch
[`oisin/pqdv`](https://github.com/ObolNetwork/charon/tree/oisin/pqdv) and
[tlxmss](https://github.com/ObolNetwork/tlxmss), for Izar (consensus-specs v1.7.3, orbit included). Formats are v0 and
change freely until something runs on a public devnet. The call-by-call interface for validator clients and remote
signers is in [`signer-api.md`](signer-api.md).*

## Roles

| | Holds | Does |
|---|---|---|
| **Validator client (VC) or its signer** | one key share, the leaf record, slashing protection | posts round-1 shares, checks every commitment by proof, records each leaf before it opens it, signs partials |
| **charon** | the cluster lock, the public cache, round-1 shares in memory while a duty is in flight | agrees duty data in QBFT, allocates leaves, combines partials from public data, verifies and publishes |
| **Beacon node** | nothing new | serves duties and receives a standard leanXMSS signature |

**charon is a public-data combiner.** It opens the public cache and the keystore's clear fields, never a password or a
share. A compromised charon can cost its operator duties. It can't extract a share or make the cluster sign two
messages at one leaf, because the other operators' leaf records and QBFT stop that.

## Signing: PRAWNS in two steps

Threshold signing uses the hash-only instantiation of PRAWNS[^prawns] ([`prawns.md`](prawns.md)). The key ceremony
computes every hash-chain value jointly and publishes each one masked by a threshold PRF. That masked table, with a
20 B commitment to each leaf's randomness, is the **public cache**: 4,820 B per leaf, identical at every operator.
Signing then hashes no secret:

1. **Round 1: randomness.** At slot 20 of epoch E, each VC posts its round-1 shares for E + 1's duties, one per QBFT
   round 0..K and quorum: 240 B per attestation at 3-of-4 with K = 3, each masked under a context derived from the
   tag `threshold-leanxmss/v1` and the duty. The shares ride on charon's QBFT **COMMIT**
   messages, so the combined randomness ρ forms only once the cluster has locked the duty data. charon checks ρ
   against the leaf's commitment. If a quorum committed without enough shares, a post-decision round 0 covers it, and
   only a node holding the decision certificate releases.
2. **Round 2: opening.** The VC fetches the duty data. An `Eth-DV-Selections` header carries the signing root, the
   leaf, ρ and the quorums. The VC checks ρ, records the leaf durably, and submits a partial through the usual submit
   endpoint. charon combines a complete quorum from the public cache, verifies the result and publishes a standard
   2,264 B signature, which the unmodified verifier accepts.

PRAWNS needs `t > (n + f)/2`, which charon's `t = ceil(2n/3)` meets at BFT `f`.

![Critical path of a PQ attestation duty](fig/pq-round1-critical-path.svg)

**Round 1 stays on COMMIT.** The alternative carries the VC's round-1 shares as a request header on
`GET attestation_data`, with charon exchanging them after the decision. It needs no epoch-ahead POST and no state
between epochs, which is simpler for VC teams, and ρ forms only after the decision. But since Gloas charon starts
attester consensus at slot start and usually decides around 1 s, before VCs ask at about 3 s. On COMMIT, ρ is ready
with the decision. In headers, the extra exchange starts only with the VC's fetch, and publishing lands about
0.4–0.7 s later. charon can serve both, since the round-0 exchange already exists, and the first devnet trial measures
both on the same duties.

## The VC never holds the cache

A signer must check ρ against the leaf's 20 B commitment before round 2. The full cache is ~81 MB for an eight-week
devnet key and ~1.5 GB for three years, which no VC should carry. So:
- at the key ceremony, every operator validates the full cache and signs its SHA-256 and SSZ `hash_tree_root` in the
  cluster lock;
- in its reply to the round-1 POST, charon returns each leaf's commitment with an SSZ proof against that root (532 B
  per entry in charon's reply for an eight-week key, 660 B for three years);
- the VC checks the proof against the root pinned from the signed lock, then keeps that commitment fixed for the leaf.

There is no mode where a signer trusts charon's commitment unchecked: trusting charon's decided data doesn't give it
authority to choose which chain positions a share opens. A signer that can hold the whole cache, such as a TEE, may
verify it once and seal the commitments instead.

## Leaf layouts

Each leaf signs once, so every operator must place duties on leaves the same way. A layout does that
deterministically (tlxmss `src/layout.rs`, charon `eth2util/dvlayout`):

| Leaves | `gasper-v0` (the `pq` branch) | `orbit-v0` (Izar) |
|---|---|---|
| 0 | proof of possession (EIP-8483) | the same |
| 1 | deposit binding (EIP-8394 as revised) | the same, dormant by default |
| 2 | voluntary exit | the same, dormant by default |
| 3 and up | spare one-offs, to 255 | spare one-offs, to 15 |
| 2²⁴ + (e − e₀) | the attestation of epoch e | the same, for core and orbit keys alike |
| 2³⁰ + class × 2¹⁶ | proposer, proposer preferences, PTC, aggregates | proposer, proposer preferences, PTC; no aggregates |

- **One-offs have fixed leaves.** The proof of possession and the exit are canonical messages, so re-signing is
  idempotent. The deposit binding is signed once. Spare leaves take only an explicit re-bind. Leaves 1 and 2 stay
  reserved and sign nothing for now: Izar's EIP-8394 deposits need a proof of possession, but the contract isn't final,
  and validators exit with an EL withdrawal request. Details are in
  [`registration-and-deposits.md`](registration-and-deposits.md#fixed-one-off-leaves).
- **Every orbit-v0 key gets the epoch-indexed attestation window,** and signs an epoch's leaf only when selected. A
  counter sized for expected orbit draws has about even odds of running out over a key's life, and breaks under
  promotion and demotion. We pay for unused epochs instead.
- **Rare duties take leaves from a counter** per class that the operators agree in consensus. Planned classes
  (proposer, PTC) come from the lookahead; just-in-time ones (proposer preferences) in QBFT's order.
- **Sizes.** Class sizes scale with the key's lifetime: 2¹⁴ leaves per class for 3 years, 1,024 for the 12,600-epoch
  devnet lifetime. A devnet `orbit-v0` key is 16,712 leaves, a 3-year `gasper-v0` key 312,336. Costs are in
  [`costs.md`](costs.md).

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
  that may have started before boot: a persisted participation fence plus a clock fence. A missing fence file needs an
  explicit recovery mode.

## Cluster shapes and security

This is the one place for cluster shapes; other docs link here. **The targeted shapes are 2-of-3 (tests), 3-of-4,
4-of-6 and 5-of-7. No three-Byzantine shape is supported in this release.**

| Shape | Q | f | A | S | E | Offline capacity | DKG holder check (H > m) | Terms per node (signing / MPC) | Targeted | Library accepts | Integrated test |
|---|---:|---:|---:|---:|---:|---:|---|---:|---|---|---|
| 2-of-3 | 2 | 0 | 0 | 0 | 0 | 1 | 2 > 1 pass | 2 / 2 | tests only | tlxmss main | no |
| **3-of-4** | 3 | 1 | 1 | 1 | 1 | 1 | 2 > 1 pass | 3 / 3 | **yes** | tlxmss main | **passed** (charon readiness test) |
| **4-of-6** | 4 | 1 | 1 | 1 | 1 | 2 | 3 > 2 pass | 10 / 10 | **yes** | tlxmss main; every-quorum DKG and dealer tests on `shapes-4of6-5of7` | not yet |
| **5-of-7** | 5 | 2 | 2 | 2 | 2 | 2 | 3 = 3 fail | 15 / 20 | **yes, conditional** | tlxmss `shapes-4of6-5of7` (7959f7b), as a named exception; every-quorum DKG and dealer tests | not yet |
| 3-of-5 | 4 | 1 | 2 | 0 | 1 | 1 | 3 > 2 pass | 6 / 6 | no | tlxmss main | no |
| 4-of-7 | 5 | 2 | 2 | 0 | 1 | 2 | 4 > 3 pass | 20 / 20 | no | tlxmss main; every-quorum tests on `shapes-4of6-5of7` | no |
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
dealer (`tlxmss deal`, charon's explicit dealer mode) sees every secret, so it's only for disposable keys; the lock
records each key's origin.

## Transport and identity

charon's PQ branch requires hybrid TLS 1.3 with X25519MLKEM768 on every p2p link by default, with no Noise and no
classical fallback, so recorded key-generation traffic stays confidential against a future quantum computer. That has to
be in place before any PQ key ceremony runs. Released charon already negotiates X25519MLKEM768 by default on TCP and
QUIC, through Go's TLS defaults, but an active attacker could still force the Noise fallback. Peer identities are still
secp256k1. A forged identity is one more faulty peer, which QBFT tolerates, so post-quantum node identities (ML-DSA) are
wanted but not urgent.

## Readiness

`TestPQDVReadiness` in charon runs a 3-of-4 cluster in process: the PQ DKG for 32 `orbit-v0` keys, four charon nodes
with QBFT, an Izar beacon mock and four mock PQ VCs holding shares, over full 32-slot epochs on the wall clock with
Gloas timing. One node crashes mid-duty and restarts, and in the next epoch another node is offline. Every
attestation combined and verified before its deadline at every node that was up, and no leaf was opened for two
roots. At 8 s slots, the combined signature landed at 2.11 s from slot start at p50 and 3.22 s at most, against a
4.4 s deadline.

A real PQ validator client runs in the same test. `silver-vc --distributed`, from our
[public fork of Silver](https://github.com/ObolNetwork/pq-silver/tree/distributed-mode-devnet1) (an Izar client),
attests through charon's validator API in place of the mock VC. charon and Silver compute the same signing roots. With
Silver on the restarted node, all 48 attestations combined and verified in time: 2.10 s p50 and 3.17 s at most from
slot start, at 8 s slots (December 2026). Per signature, a validator client spends about 18 ms of CPU for one quorum
and charon about 9 ms to combine (medians, tlxmss `signing_step_timings`).

Not yet: `charon run` wiring (the PQ scheduler, deadlines and broadcast), a multi-host devnet, every node on a real
validator client, and duties other than attestations.

[^prawns]: Boneh, Bünz, Justin D., Litchev, Nazirkhanova. *PRAWNS: Threshold Hash-Based Signatures from Threshold
    PRFs*. IACR ePrint 2026/2142. <https://eprint.iacr.org/2026/2142>
[^eip8559]: EIP-8559 (Draft), leaf-record interchange. <https://github.com/ethereum/EIPs/pull/12926>
