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
  idempotent. The deposit binding is signed once. Spare leaves take only an explicit re-bind. Izar has no consumer for
  leaves 1 and 2 (its deposits are unsigned, and validators exit with an EL withdrawal request), so they stay reserved
  and sign nothing unless explicitly enabled. Details are in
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

This is the one place for cluster shapes; other docs link here. **The supported shapes are 2-of-3 (tests), 3-of-4,
4-of-6 and 5-of-7 (with a caveat). No shape tolerates three Byzantine operators.**

| Shape | Byzantine tolerated (no forgery) | Agreement protects up to | Signing overlap protects up to | Corrupt operators to forge (BLS) | Offline tolerated | DKG integrity (n−t+1 > m) | Terms per node (signing / MPC) | Target | Today |
|---|---|---|---|---|---|---|---|---|---|
| 2-of-3 | 0 | 0 | 0 | 1 (2) | 1 | yes | 2 / 2 | tests only | supported |
| **3-of-4** | **1** | 1 | 1 | **2** (3) | 1 | yes | 3 / 3 | **supported** | supported, tested end to end |
| **4-of-6** | **1** | 1 | 1 | **2** (4) | **2** | yes | 10 / 10 | **supported** | DKG and dealer keys sign with every quorum (library tests); 1.56 MB per leaf per operator |
| **5-of-7** | **2** | 2 | 2 | **3** (5) | **2** | **no** (gap) | 15 / 20 | **supported, with the caveat below** | accepted by the library; DKG and dealer keys sign with every quorum (library tests) |
| 4-of-7 | 2 | 2 | 0 | 3 (4) | 2 | yes | 20 / 20 | not targeted: only agreement protects at two | DKG and dealer keys sign with every quorum (library tests); 1.55 MB per leaf per operator |
| 3-of-5 | 2 | 2 | 0 | 3 (3) | 1 | yes | 6 / 6 | not targeted | allowed by the library; key generation measured |
| 4-of-5 | 2 | 2 | 2 | 3 (4) | 1 | no (gap) | 4 / 6 | not targeted | refused |
| 5-of-6 | 2 | 1 | 3 | 3 (5) | 1 | no (gap) | 5 / 10 | not targeted | refused |
| 7-of-10 | 3 | 3 | 3 | 4 (7) | 3 | no (gap) | 84 / 126 | not targeted: the same gap, and 84 terms per node | refused |

**Why 5-of-7 and not 4-of-7.**
- Both tolerate two Byzantine operators and two offline.
- At 4-of-7, only QBFT agreement protects at two. Its signing quorums overlap in one operator, so a consensus split
  (a bug, or a compromised charon at an honest operator) plus one corrupt operator gets two messages signed at one
  leaf.
- At 5-of-7 the signing quorums overlap in three operators, so two corrupt operators can't do it even through a
  split.
- Safety comes first, so 5-of-7 it is.

**The 5-of-7 caveat.** Exactly 3 operators colluding during key generation can plant leaves that later fail to sign,
or that sign only with their help. That's already beyond the shape's two-Byzantine tolerance, and it doesn't lower the
forgery bound: see "DKG integrity" below.

**How the columns are computed.** Each row has n operators and threshold t, with these quantities:
- m = ⌊(n−1)/2⌋, the hash-only MPC's honest-majority bound;
- Q = ⌈2n/3⌉, charon's QBFT quorum.

The columns:
- **Agreement protects up to** 2Q − n − 1, and **signing overlap protects up to** 2t − n − 1. A forgery at one leaf
  needs both to fail.
- **Byzantine tolerated** = min(t − 1, m, max(2Q − n − 1, 2t − n − 1)). It's the largest number of corrupt operators
  that can't produce a forgery.
  - **t − 1, the threshold.** Fewer than t operators can't sign.
  - **m, the key ceremony.** m + 1 operators corrupted during key generation, or holding its recorded state, read every
    MPC wire and learn the whole key. After the ceremony erases its state, a later compromise faces only t − 1.
  - **The leaf.** A forgery also follows from two messages signed at one leaf. Every honest operator's VC signs only its
    own charon's decided data, once per leaf, so two quorums can sign two messages only if:
    - QBFT agreement breaks, which takes 2Q − n corrupt operators; and
    - the two signing quorums share only corrupt operators, which takes 2t − n.
- **Corrupt operators to forge** is one more than that. BLS needs t.
- **Offline tolerated** = min(n − t, n − Q). Beyond that, QBFT or the signing quorum stalls, and duties are missed.
- **DKG integrity** needs an honest holder of every signing term: n − t + 1 > m.
  - Without it, m operators who hold one term between them can feed the MPC a wrong value. That kills chosen leaves:
    duties fail there, and an abort can hide a signature that secretly succeeded.
  - It doesn't lower the forgery bound: that coalition already sits in every signing quorum.
  - The library refuses these shapes, except 5-of-7, which it accepts with the caveat above.
- **Terms per node** drive key-generation cost:
  - signing terms per node are C(n−1, t−1);
  - MPC terms per node are C(n−1, m).

  Cost per leaf grows with these: 3-of-4 sends 1.42 MB per leaf per operator ([costs](costs.md)).

**What this means:**
- **No shape gets far past f + 1.** A PQ threshold key is forged by about f + 1 operators, not t. Two limits are the
  reason: the MPC's honest majority, and the one-time key, where two messages at one leaf open a forgery.
- **4-of-6** keeps 3-of-4's safety and survives two operators offline.
- **5-of-7** tolerates two Byzantine operators and two offline, with both agreement and signing overlap protecting
  at two, and the key-generation caveat above.
- **4-of-7 and 3-of-5** reach two Byzantine through agreement alone. Their signing quorums overlap in a single
  operator, or none, so they aren't targeted.
- **An outsider can't add to the count.** Grinding a forgery needs two signatures at one leaf, and those need more
  corrupt operators than the "tolerated" column allows. Once they exist, anyone can grind: at the 160-bit parameters,
  about 2⁷² hashes for a typical pair and about 2⁶⁰ for the easiest of 300 sampled pairs. A third signature at the leaf
  brings it to about 2⁴⁹.

The key ceremony aborts if any party deviates, runs with no dealer and no coordinator, and erases its MPC keys at the
end. A trusted dealer (`tlxmss deal`, charon's explicit dealer mode) sees every secret, so it's only for disposable
keys; the lock records each key's origin.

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
