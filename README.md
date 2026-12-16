# pqdv: post-quantum distributed validators

**Distributed validators carry over to post-quantum Ethereum.** This repo shows how: how a cluster signs, how it
makes keys without anyone ever holding them, what it costs, and the protocol choices that make it smooth. Ethereum's
post-quantum key registry, [EIP-8450](docs/eip-8450.md), has now adopted the key structure this depends on. A second
design, [EIP-8483 and the consensus-specs `pq` emergency fork](docs/pq-fork.md), uses the same keys but allocates leaves
in a way that costs DVs far more.

## TL;DR

- **Threshold signing is solved.** With PRAWNS[^prawns], each node contributes its share alone, with no multi-party
  computation (MPC) and no hashing of secrets at signing time. The combined output is a **standard signature**, so
  aggregation and verification are unchanged.
- **Ethereum's key is DV-ready.** EIP-8450 registers one **two-layer leanXMSS key** per validator: a long-lived top
  key certifies a fresh bottom tree of 65,536 one-time keys whenever one is needed. leanVM's leanXMSS write-up
  sketched the same threshold signer we propose.
- **New: a VRF root per validator.** In EIP-8450 it replaces BLS selection proofs; in the `pq` branch it gives RANDAO
  reveals instead, and there are no selection proofs. Every leaf hashes a secret,
  so a threshold-built tree is MPC per leaf. Its size isn't fixed yet; the `pq` branch's one-leaf-per-slot tree would
  cost 0.6–3.9 TB per validator per node for 51 years of leaves. As we read the `pq` spec, one tree could serve every
  validator in a cluster, which makes that cost once per cluster. If the operators share the VRF seed, there's no MPC,
  but any one operator can predict the openings.
- **Keys are made jointly, in the background.** A cluster generates keys by MPC, so no machine ever holds a full key.
  Per validator, per node, at 200 Mbps:
  - **register a key:** 2–7 minutes;
  - **each bottom tree:** 36–109 minutes, built one ahead. It's needed every few months at today's duty cadence, or
    every 3 days if attestations move to every 4-second slot;
  - **stored:** about 0.4–0.55 GB.

  No key lifetime to pick, and operator changes keep the same registered key. This assumes leaves allocated per duty. The
  `pq` branch's fixed 8 leaves per slot needs a tree every 27 hours, about 250× the MPC of leaves allocated per duty.
- **Ethereum's choices decide whether DVT survives.** For 150 keys per node, two layers with leaves allocated per duty
  need ~3 Mbps of upload at today's finality interval, which fits today's recommended node; faster finality scales
  that up. The `pq` branch's 8 leaves per slot need ~0.8 Gbps, and
  single-layer keys with slot-indexed leaves expire once their pre-built leaves run out. Without a PQ-signed rotation,
  that forces an exit ([table](#7-what-we-ask-of-ethereum)).
- **Where Ethereum stands (December 2026).** The consensus-specs `pq` branch has adopted most of what DVs need:
  1. **single-layer leanXMSS:** one tree of height 32, 80 chains per one-time key, 2,264 B signatures and 40 B keys
     (160-bit, leanVM `bindings-v0.24.0-beta.1`, the pq-orbit spec as of 15 December 2026; earlier figures here used
     72 chains and 1,894 B at 144-bit, and before that 64 chains and 1,556 B);
  2. **leaves chosen by the signer:** verifiers no longer check which leaf a message uses, and the validator guide
     gives a simple counter as an example. DVs can allocate densely, one leaf per signature made;
  3. **pruned keys:** the reference library builds a key over a chosen range of leaves, so a DV builds ~3 years of
     leaves, not 2³².

  **What's left to ask:**
  - **a way to move to a new key:** cheap rotation under decoupled consensus, and under PQ-Gasper a new validator
    plus consolidation;
  - **leaf-protection rules that fit threshold signers** (consensus-specs #5964 and #5951);
  - **an ERC for the DV leaf allocation,** so validator clients can hold their own shares.

  A 3-of-4 cluster makes 3 years of keys for 150 validators in ~8 days at 500 Mbps (measured traffic, upload-bound):

  ![How long a DV takes to make 3 years of keys](docs/fig/keygen-time.svg)
- **Status:** the cryptography exists, the costs are known, and a registry lets DV keys go on-chain long before they
  sign anything.
  - **The registry.** EIP-8483 looks set to supersede EIP-8450. It still registers a two-layer leanXMSS key, but the
    withdrawal address submits it, which works for us. The `pq` branch exits validators that didn't register.
  - **The timing.** We expect the registration contract to go live at least ~2 months before the consensus layer starts
    reading registrations, and possibly ~9 months, depending on how much that hard fork attempts. That window is when
    clusters run their key generation and hand registrations to stake owners. Overwrites are allowed until the
    consensus layer reads them.
  - The [roadmap](#8-roadmap) starts with registration.

---

## 1. Why BLS made distributed validators easy

A BLS key is a number, and everything about it is **linear**. Shamir-split the key and any `t` partial signatures
combine into the signature the public key expects. A distributed key generation (DKG) takes seconds, and thousands of
signatures add up into one. The protocol never needs to know a validator is distributed.

## 2. What changes after the post-quantum switch

Ethereum replaces BLS with **leanXMSS**, a hash-based signature (two-layer XMSS over Keccak-256). Proofs replace
pairing-based aggregation.

| | BLS (today) | leanXMSS (post-quantum) |
|---|---|---|
| Secret | one number | a seed expanding into 2³² one-time keys, each 58 hash chains |
| Signature | algebraic, 96 B | reveals points on hash chains, plus two Merkle paths: 2,404 B |
| State | slashing protection | each leaf signs once, ever |
| Aggregation | add signatures | a zk proof that many standard signatures verify |
| Threshold signing | algebra | needs a new idea: **PRAWNS** |
| Distributed key generation | seconds | hashing secrets inside MPC: needs a key structure that allows background generation |
| Selection proofs, RANDAO | BLS signatures (unique) | a registered VRF tree: one secret per index, opened with its Merkle branch |

EIP-8450 registers these keys in one fork while BLS still signs every duty. A later fork switches duties to them.
EIP-8483 does the same through the withdrawal address, and the consensus-specs `pq` branch drafts a switch on top of it
([`docs/pq-fork.md`](docs/pq-fork.md)).

## 3. How a DV signs

![One lean slot](docs/fig/slot.svg)

**PRAWNS** precomputes every hash-chain value at key generation and publishes each one *masked* by a threshold
pseudorandom function (PRF). To sign, nodes send PRF shares for the positions the message selects; a combiner unmasks
those positions and outputs an ordinary leanXMSS signature. No secret is hashed at signing time.

- **Randomness.** Signatures include a randomizer ρ. A DV uses ρ = threshold-PRF(key, message) + i, where i is the
  first value that makes the encoding valid. Nodes attach their PRF shares to the QBFT commit messages they already
  send, so this costs no extra round. It is unbiasable and deterministic, and verifiers can't tell it apart.
  - The leanXMSS threshold sketch derives ρ the same way, and EIP-8450 makes randomizer derivation
    non-consensus-critical.
- **Grinding.** Finding i takes about 2²⁰ Keccak permutations: we measured 0.12 s on five cores. It runs after the
  cluster agrees the message.
- **Threshold.** PRAWNS needs `t > (n + f)/2`, which charon's `ceil(2n/3)` already meets.
- **State.** Each node keeps a never-sign-twice record per leaf, like today's slashing protection.

Details: [`docs/prawns.md`](docs/prawns.md).

## 4. Two-layer keys, in plain terms

![Two-layer key](docs/fig/keys.svg)

**A single-tree key** is a book of 4 billion single-use tickets. The public key fingerprints the whole book, so every
ticket must be printed before the key can be published.

**A two-layer key** works like a certificate chain:
- **Top layer:** a master book of 65,536 single-use stamps. The public key fingerprints only this book.
- **Bottom layer:** when the current ticket book runs out, a fresh book of 65,536 tickets is printed and stamped once
  by one master stamp.
- **Validity:** every signature carries its ticket, its book's stamp, and both fingerprint paths.

Same 2³² tickets, but only the master book plus the current ticket book ever need to exist.

| | single tree (height 32) | two layers (EIP-8450) |
|---|---|---|
| Signature | 1,460 B | 2,404 B |
| Verification (Keccak-f permutations) | 109 | 186 |
| Key generation, any validator | 2³² one-time keys: infeasible without a range | 2¹⁶ one-time keys: seconds |
| Key lifetime chosen up front | yes | no |
| Long-lived key | used for every signature | signs once per bottom tree, so it can stay **cold** |
| Distributed key generation | every leaf in the range, up front | the top layer once, then one bottom tree at a time |

Full analysis: [`docs/two-layer-keys.md`](docs/two-layer-keys.md). What EIP-8450 means for DVs:
[`docs/eip-8450.md`](docs/eip-8450.md).

## 5. How a DV makes keys

Without a trusted dealer, the hash chains behind each key have to be computed on secret data **inside MPC**. There is
no shortcut: hashing in the clear provably leaks enough for a minority to forge[^kk]. Two-layer keys make that MPC
small and steady:

![Key generation pipeline](docs/fig/pipeline.svg)

Per validator, per node, Keccak-f in 3–4-party Boolean MPC:

| step | MPC traffic | at 200 Mbps | at 1 Gbps |
|---|---|---|---|
| **Registration:** top layer (2¹² real top keys) + proof of possession | 3.4–10 GB | **2–7 min** | 27–82 s |
| **Registration:** VRF tree, 2²³–2²⁷ real leaves (3–51 years of 12 s slots) | 40 GB–3.9 TB | 27 min–43 h | 5 min–8.6 h |
| …with the full 2¹⁶ top tree | 55–164 GB | 36–109 min | 7–22 min |
| **Each bottom tree**, built one ahead | 55–164 GB | **36–109 min** | 7–22 min |

- **How often a bottom tree is needed** depends on duty cadence and on leaf allocation. With one leaf per signature:
  - today's chain (attest once per epoch): every ~5 months, about 0.1 Mbps;
  - per-slot attesting at 4 s: every 3 days, 1.7–5 Mbps, or 20–60 validators per node on half a 200 Mbps link.

  A fixed schedule of 8 leaves per slot would multiply these by 8 to 128.
- **Planning case: a tree every ~3 days.** With decoupled consensus (EIP-8453), head-vote committees are sampled by
  balance, so a large-balance key signs nearly every slot. That cost no longer grows with the key's ETH, which is why
  a higher maximum balance helps so much.
- **The top range.** Top keys that will never certify a tree can be random filler. 2¹² real ones last ≥ 34 years at
  4 s slots, at 1/16 of the cost.
- **Latency doesn't matter.** Keccak has AND-depth 24, so a whole tree is about 72 MPC rounds deep.
- **Storage:** about 0.4–0.55 GB per validator per node:
  - top-layer secret shares, kept for life (11–182 MB);
  - two bottom trees' signing tables (365 MB).
- **Operator changes:** reshare the top-layer shares (a standard Shamir reshare), and the new operator set builds the
  next bottom tree. Same validator, same registered key.

Model and assumptions: [`docs/dkg-and-mpc-costs.md`](docs/dkg-and-mpc-costs.md).

**Measured (December 2026).** Our port of a dealerless threshold leanXMSS DKG to single-layer keys built a ~3-year
2-of-3 key (262,144 leaves) in 38.5 min. It sent 231.5 GB per operator, which matches the traffic model above, and every
test signature verified with leanVM. A 3-of-4 cluster, the BFT shape, now works too, sending 1.26× as much. At real
cluster round-trip times, latency rather than bandwidth sets the pace. A charon spike signs a PQ attestation in
~0.14 s at 35 ms RTT (~0.35 s at 140 ms) against a 1.8 s window: [`docs/dkg-bench.md`](docs/dkg-bench.md).

## 6. A validator's life

![Lifecycle](docs/fig/lifecycle.svg)

| stage | what happens | resources (per validator, per node) |
|---|---|---|
| Cluster formation | agree config, threshold, operators | as today |
| Registration (EIP-8450 or EIP-8483 fork) | MPC builds the top layer and the VRF tree, signs a proof of possession; the cluster BLS-signs the registration (EIP-8450) or hands it to the withdrawal address (EIP-8483) | 2–7 min at 200 Mbps, plus the VRF tree |
| Dormant period | keys registered, BLS still signs duties; reshare on operator changes | none |
| Switch fork | MPC builds the first bottom tree; the top key certifies it | 36–109 min at 200 Mbps |
| Every signature | QBFT → threshold randomness on commits → grind → PRF shares → combine → publish | ~1–2 KiB, ~0.1 s CPU |
| Each new bottom tree | built in the background one tree ahead | 36–109 min at 200 Mbps |
| Always | never-sign-twice records for leaves and certifications; ≤ 0.55 GB key material | |

## 7. What we ask of Ethereum

### Ethereum's choices set the cost of DVT key generation

Two things set the cost:
- **How often a validator votes for finality.** Today that's once per 6.4-minute epoch. The long-run aim is finality
  in tens of seconds or less; decoupled consensus (EIP-8453) as specified votes every 12 s.
- **How the key spends its leaves.** One or two layers, and leaves per duty or fixed per slot.

![MPC upload per node against keys per node, for 3-of-4 and 5-of-7 clusters](docs/fig/bandwidth.svg)

**What that upload costs in egress.** These are yearly figures for a 3-of-4 node, at marginal rates: ~$0.01/GB on a
metered VPS and ~$0.09/GB at a big cloud provider.

| option | 1 key: data / VPS / cloud | 150 keys: data / VPS / cloud |
|---|---|---|
| PQ-Gasper, dense | 0.08 TB / ~$1 / ~$7 | 12.5 TB / ~$125 / ~$1,100 |
| PQ-DC (12 s), dense | 2.6 TB / ~$26 / ~$240 | ~400 TB / ~$4,000 / ~$36,000 |
| PQ-Gasper, sparse | 21 TB / ~$210 / ~$1,900 | 3.2 PB / ~$32,000 / ~$290,000 |
| PQ-DC (12 s), sparse | 24 TB / ~$240 / ~$2,100 | 3.6 PB / ~$36,000 / ~$320,000 |

A 5-of-7 node sends about 1.08× more. These use our measured traffic model, which matches a 3-of-4 run to 0.24%. Revenue comparisons are in [`docs/economics.md`](docs/economics.md).

**At a glance.** Average MPC upload per node for a 3-of-4 cluster with **150 keys** (enterprise-capable), by
finality-vote interval. Divide by 150 for one key.

| leaf layout | every 6.4 min (today) | every 36 s | every 12 s | every 6 s |
|---|---|---|---|---|
| **two layers, leaves per duty** | ✅ **2–4 Mbps** | ⚠️ 20–41 Mbps | ⚠️ 61–122 Mbps | ❌ 122–244 Mbps |
| single layer, leaves per duty, re-keyed quarterly | as above, plus ~18–35 days at 10 Mbps to build the first quarter before registering | as above, plus ~6–12 months up front | as above, plus ~1.5–3 years up front | as above, plus ~3–6 years up front |
| two layers, six fixed leaves per finality round (one per duty type) | ✅ 11–23 Mbps | ❌ 122–244 Mbps | ❌ 366–732 Mbps | ❌ 732–1,465 Mbps |
| two layers, **8 fixed leaves per slot** (the `pq` branch today) | ❌ **490–980 Mbps** | ❌ 509–1,017 Mbps | ❌ 549–1,099 Mbps | ❌ 610–1,221 Mbps |
| single layer, leaves fixed per slot | ❌ key expires; needs a rotation | ❌ | ❌ | ❌ |

**Reading the table:**
- **EIP-7870's attester node has ~10 Mbps of upload to spare.**
- **Faster finality is the cost driver.** With efficient leaves, upload scales with the vote rate.
- **Fixed per-slot leaves are expensive at any finality speed.** Fixed per-round leaves get worse as rounds shorten.
- **A single layer costs the same on average as two layers with per-duty leaves.** The difference is that each key's
  next period has to be built before it is registered or rotated in. At 10 Mbps of spare upload, onboarding 150 keys
  takes from weeks (today) to years (fast finality).
- **Under fast finality, a bigger maximum balance is the lever.** 150 keys of 2048 ETH is ~307,000 ETH per node. At
  12 s finality, the ~10 Mbps budget covers 12–25 keys, so the same stake fits if keys can hold ~12,000–25,000 ETH.
  - **PQ-Gasper** is very unlikely to change the 2048-ETH maximum.
  - **PQ-DC** may be less constrained. With a maximum near 2²⁰ ETH (~1M), one key covers that whole node: 12 s
    finality would cost ~0.4–0.8 Mbps per node, and 6 s ~0.8–1.6 Mbps.
  - That makes fast finality cheap for DVs as well as for the network's aggregation load.

These are the background key generation costs per node for a 3-of-4 cluster, for **1 key** and for **150 keys**.
Keys are 0x02 with 2048 ETH each. Rows run from best case to worst.

| | key structure, leaf layout and finality interval | MPC per node per year: 1 key / 150 keys | average upload per node: 1 key / 150 keys | keys per node on 10 Mbps spare upload | before registering: 1 key / 150 keys | DVT viable? |
|---|---|---|---|---|---|---|
| 1 | **two layers, leaves per duty, finality every 6.4 min** (today's cadence): attestations one leaf per epoch, other duties take leaves in order | 50–100 GB / 8–15 TB | 13–26 kbps / **2–4 Mbps** | **~400–800** | ~1 GB / ~150 GB | ✅ enterprise-capable on [EIP-7870](https://eips.ethereum.org/EIPS/eip-7870)'s attester node as it is |
| 2 | **two layers, leaves per duty, finality every 12 s** | 1.6–3.2 TB / 240–480 TB | 0.4–0.8 Mbps / 61–122 Mbps | ~12–25 | ~1 GB / ~150 GB | ⚠️ fine for one key; enterprise scale needs bigger keys or more bandwidth |
| 3 | single layer, leaves per duty, re-keyed quarterly with a PQ-signed rotation, finality every 6.4 min | as row 1 | as row 1 | as row 1 | the first quarter's leaves: 13–25 GB / 1.9–3.8 TB (18–35 days at 10 Mbps) | ⚠️ works, but each key needs a long DKG and an on-chain key change every quarter |
| 4 | single layer, leaves per duty, re-keyed quarterly, finality every 12 s | as row 2 | as row 2 | as row 2 | 0.4–0.8 TB / 60–120 TB: 1.5–3 years at 10 Mbps, 6–11 days at 1 Gbps | ⚠️ one key is fine; enterprise scale needs gigabit links just to onboard |
| 5 | two layers, six fixed leaves per epoch (one per duty type), finality every 6.4 min | 300–600 GB / 45–90 TB | 76–153 kbps / 11–23 Mbps | ~65–130 | ~1 GB / ~150 GB | ✅ enterprise-capable with a ~35 Mbps upload line for DV operators; ❌ once rounds shorten |
| 6 | two layers, **8 fixed leaves per slot** (the consensus-specs `pq` branch today) | 13–26 TB / 1.9–3.9 PB | 3.3–6.5 Mbps / **490–980 Mbps** | **~2** | ~1 GB / ~150 GB | ❌ one key strains a home connection; enterprise scale is uneconomic |
| 7 | single layer, leaves fixed per slot | n/a | n/a | n/a | every leaf the key will ever use, before it registers | ❌ the key expires once its pre-built leaves run out. Without a PQ-signed rotation the validator must exit; with one, the cluster is always generating its next key (a lifetime of about 2–3× its keygen time), at row-6 bandwidth of ~0.5–1 Gbps for 150 keys |

**Naming.** *PQ-Gasper* (today's consensus with PQ signatures) votes once per epoch, as in rows 1, 3, 5 and 6.
*PQ-DC* (decoupled consensus) as specified votes every 12 s, as in rows 2 and 4. Its sampled head votes add a little
more, which isn't counted. What matters for DVs is the vote interval, whichever design delivers it.

**Is it economic?** For delegated stake on a 150-key node, at $1,700/ETH, with each of four operators taking at
most 0.5% of rewards (2% across the cluster):
- **Leaves per duty at today's finality interval** costs 3–6% of revenue on a VPS, the same as today. Delegated DVT
  stays as economic as it is now.
- **Leaves per duty with 12 s finality** costs 6–20% of revenue on a VPS and is loss-making in the cloud, at today's
  2048-ETH maximum. If PQ-DC raised the maximum towards 2²⁰ ETH, the MPC cost per ETH would become negligible.
- **The `pq` branch's 8 leaves per slot** costs more than an operator earns on cloud or metered VPS. On dedicated
  hardware it fills a gigabit port.
- **Running your own stake on four home nodes** stays under 10% of rewards from ~500 ETH for every row except
  single-layer keys with leaves fixed per slot.

- **Proposals to cut issuance to zero** would make almost every kind of staking uneconomic except delegating to large,
  centralised operators.

Details, prices, the solo case and issuance are in [`docs/economics.md`](docs/economics.md).

**What sets the cost:** how many bottom trees a key consumes.
- Row 1 needs 1.26 trees per key per year: one leaf per 384 s epoch, plus ~560 other signatures a year for a
  2048-ETH key.
- Row 2 needs 40: one leaf per 12 s round.
- Row 6 needs 322.

**Assumptions:**
- MPC traffic is 40–80 GB per bottom tree per operator. That comes from
  [threshold-lean-xmss](https://github.com/han0110/threshold-lean-xmss)'s traffic formula for 3-of-4; it measured
  52.5–81.4 GB for 2-of-3 up to 5-of-9.
- EIP-7870's attester node has 25 Mbps of upload, of which the node itself needs ~15, leaving ~10 Mbps spare.
- A pruned top tree with 2^10 leaves and a one-leaf first bottom tree make registration ~1/64 of a tree.
- Compute and memory don't bind for one key: about 25 single-thread minutes and up to 38 GiB of RAM per tree.
- The 8-leaves-per-slot row keeps 12 s slots at every finality interval.
- Single-layer keys are re-keyed every quarter, so a key's next quarter is built while the current one signs.
- The VRF tree isn't counted. Here it only feeds RANDAO reveals (or, in EIP-8450, aggregator selection), so all
  operators share its seed and build it in the clear in about an hour of CPU.
  - Any operator can then work out the validator's future VRF values, as a solo staker can for its own.
  - Building it in MPC instead would add 0.6–3.9 TB once per validator, or once per cluster if validators may share a
    VRF root.

**Two layers also cost the network nothing extra.** Publishing and pre-aggregating each top-layer signature ahead of
time recovers most of the signature-size and aggregation gain of a single layer. The signature over a bottom root
exists as soon as that tree is built, so this works with threshold keys as well.

**One layer or two: who pays, and when.** Smaller signatures cut the network's bandwidth and proving together.
The choice is between the network paying on every signature and the signer paying before the key goes live.

![One layer or two: network cost per signature against up-front key generation](docs/fig/layers.svg)

| | network bytes per signature | network proving per signature | before the key goes live |
|---|---|---|---|
| two layers, stateless (today) | 2,404 B | ~2× | ~1 GB of DKG to register; trees built in the background |
| two layers, top layer pre-aggregated | ~1,200 B | ~1× | as above, plus published top-layer certificates and a 0.5–1 GB cache per node |
| single layer (height 32, now in the spec) | 2,264 B | ~1× (100 Keccak-f per verify, against 186) | the whole key lifetime: ~0.9 TB per DV key for 10 years at today's finality, ~29 TB at 12 s |

- **Proving fits even at 1.4M validators.** Under PQ-Gasper, with leanVM's benchmark of ~2,000 aggregations per
  second on a 12-core machine, proving a committee takes 0.5–1.4 s against a 2.4 s budget.
- **Attestation gossip is the likelier bottleneck on home-scale nodes.** At 1M validators a subnet carries ~5 MB per
  slot, arriving in about 1.8 s.
- **Pre-aggregating the top layer gives the network roughly single-layer costs** without single-layer keys.
- **A higher maximum balance cuts both,** because there are fewer signatures in total.
- **Caveats.** The proving numbers come from one benchmark and assume each aggregator proves its whole committee.
  Gossip duplication isn't modelled, and the pre-aggregated figures are Tom's estimate, not a benchmark.

**Our asks.** The first two are now in the consensus-specs `pq` branch (December 2026):

| | ask | status |
|---|---|---|
| 1 | **Let validators allocate leaves densely,** one per signature made | ✅ verifiers no longer check leaves, and signers choose them (a counter is the guide's example). Dense leaves need ~1.3 trees' worth of one-time keys per key per year, against ~322 for the old 8 leaves per slot |
| 2 | **Allow pruned keys:** leaves a validator never opens may be arbitrary | ✅ the reference library builds pruned keys. A 3-year 3-of-4 DV key is ~335 GB of MPC per operator (262,144 leaves; ~400 GB for the 312k-leaf `gasper-v0` layout), not 2³² leaves |
| 3 | **A path to a new key:** cheap rotation under decoupled consensus | open. Under PQ-Gasper, an operator change or key expiry means a new validator plus consolidation (~$300–450 per key in forgone rewards, [`docs/economics.md`](docs/economics.md)) |
| 4 | **Leaf-protection rules that fit threshold signers** | open. #5964 makes the rules normative, and #5951 bounds the counter by the key's leaves. Both should allow leaves agreed by a cluster's consensus, and a pruned key's own range |
| 5 | **An ERC for the DV leaf allocation** | ours to write. It lets validator clients hold their own shares in a DV |

**Two layers** would still suit DVs better if PQ-Gasper turns out to be long-lived: register with ~1 GB of key
generation, build trees in the background, and reshare only the top layer on operator changes.

Smaller points, the things we no longer ask for, and the earlier asks are in
[`docs/ethereum-design-decisions.md`](docs/ethereum-design-decisions.md).

Why two-layer keys make staking more secure:
- **No forced single point of failure.** Without a threshold-friendly key structure, every post-quantum validator key
  would have to live whole on one machine. One compromise could make it slashable, and one outage takes it offline.
- **A cold root for everyone.** The long-lived top key signs once per bottom tree, so it can stay offline. A hot-machine
  compromise exposes only the trees that machine holds.

More detail: [`docs/ethereum-design-decisions.md`](docs/ethereum-design-decisions.md).

## 8. Roadmap

![Roadmap](docs/fig/roadmap.svg)

The critical path, registration first:
1. **Top-layer MPC key generation** and the proof of possession. Test with dealer keys on devnets.
2. **charon: registration.** Hand the 64 bytes and the proof of possession to the withdrawal address (EIP-8483, the
   likely registry), ready for when the registration contract goes live. That's expected at least ~2 months, and
   possibly ~9 months, before the consensus layer reads registrations. Under EIP-8450 it would instead be one
   `PQKeyRegistration` signature per change epoch.
3. **VRF tree:** built in the clear from a seed the operators share. It only feeds RANDAO reveals.
4. **Top-layer resharing** across the dormant period, and leanXMSS pre-signed exits for the `pq` design.
5. **Then, as the switch fork takes shape:** bottom-tree MPC, PRAWNS signing, the leaf allocator, and a threshold
   two-layer security proof. Audit and hardening.

**Near-term objective:** run a charon cluster on a public PQ devnet. ethpandaops'
[pq-devnet-1](https://github.com/ethpandaops/pq-devnets) has run the `pq` branch since 2026-11-27. The
architecture is in [`docs/dv-architecture.md`](docs/dv-architecture.md):
- the VC's signature serves as an authorization;
- the shares live in charon, a TEE signer or a VC hook;
- proving is best effort, covered by every capable node;
- charon gets an ML-DSA node identity;
- M0–M6 milestones lead to a devnet cluster.

How a VC and its remote signer hold a share, call by call: [`docs/signer-api.md`](docs/signer-api.md).

## 9. Open questions

- **The switch fork's duty cadence and leaf map:** once per epoch or every slot, dense or fixed. Together they set the
  DV's MPC rate by up to ~250×.
- **Registry timing:** EIP-8483 looks likely over EIP-8450. How long between the contract going live and the
  consensus layer reading registrations: ~2 or ~9 months?
- **Final parameters:** EIP-8450 is a Draft pinned to EthLib's Lean leanXMSS. Build the MPC parametric in the hash.
- **Real-network MPC throughput:** bits per AND gate for a production 3–4-party protocol. Our range assumes 1–3 bits.
- **Ceremony UX:** progress, checkpointing and failure handling, and one-shot registration signing.

## 10. Verdict

- **Signing: ready.** Non-interactive, cheap, standard output.
- **Keys: viable and simple** on two-layer keys: minutes to register, then a background job per bottom tree.
  No single machine ever holds a key, and operator changes keep the validator.
- **The risk is in the protocol's details, not the cryptography.** Single-layer keys or fixed per-slot leaves would
  make DKG-based DVs uneconomic. Two layers with leaves per duty keep them cheap.
- **Distributed validators in post-quantum Ethereum are a *when*, not an *if*.** The key structure is in the EIP; the
  remaining steps are known engineering, a proof, and a few clarifications that help every staker.

## Further reading

| | |
|---|---|
| [`docs/eip-8450.md`](docs/eip-8450.md) | EIP-8450 read for DVs: issues, opportunities, what to build now, asks |
| [`docs/resources.md`](docs/resources.md) | memory, disk and caching per threshold key at 160-bit: who holds what, the sequential access pattern, read-ahead, and plans to shrink RAM and share the cache |
| [`docs/pq-fork.md`](docs/pq-fork.md) | EIP-8483 and the consensus-specs `pq` emergency fork read for DVs: leaf allocation, VRF tree, withdrawal-address registration |
| [`docs/economics.md`](docs/economics.md) | whether PQ DVs stay economic: hosting and egress against operator revenue (delegated) and the 10% rule (own stake), at $1,700/ETH |
| [`docs/dv-architecture.md`](docs/dv-architecture.md) | how charon runs a PQ DV: VC middleware, where shares live, who proves, PQ transport and node identity, devnet milestones |
| [`docs/signer-api.md`](docs/signer-api.md) | for VC and remote-signer teams: who calls whom, typed solo and threshold signer calls, commitments by proof, keystores and import, remote-signer config per client |
| [`docs/two-layer-keys.md`](docs/two-layer-keys.md) | the two-layer design: options, sizes, security rules, DV design, prior art |
| [`docs/prawns.md`](docs/prawns.md) | PRAWNS construction, threshold condition, randomness, why key generation needs MPC |
| [`docs/dkg-bench.md`](docs/dkg-bench.md) | measured: a dealerless 2-of-3 DKG on single-layer leanXMSS, its scaling, latency and 3-year projections, with data in [`data/dkg-bench`](data/dkg-bench) |
| [`docs/dkg-and-mpc-costs.md`](docs/dkg-and-mpc-costs.md) | cost model: per-hash MPC costs, key generation, storage, earlier BLAKE2s and Poseidon estimates |
| [`docs/ethereum-design-decisions.md`](docs/ethereum-design-decisions.md) | the two asks and smaller points, maximum balance, equivocation rules, The Extremely Lean Chain |
| [`docs/alternatives.md`](docs/alternatives.md) | helpers that may only cost liveness, TEE, FHE, Stoffel MPC, Flock, Project Eleven's announced Strongpoint MPC |
| [`docs/leansig.md`](docs/leansig.md) | leanXMSS and earlier leanSig parameter sets, key generation structure, slot usage |
| [`tools/`](tools/) | `cost_model.py --primary` (this page's numbers), `--pq` (fixed allocation, VRF tree), `--option-b`, `--blake`, `kk_leak.py`, `kk_multitarget.py`, `figs.py` |
| [`doc/`](doc/), [`mpspdz/`](mpspdz/) | prior work (2025): *Towards Threshold Hash-Based Signatures for Post-Quantum Distributed Validators*, with MP-SPDZ benchmarks that calibrate our MPC costs |

## References

[^prawns]: Boneh, Bünz, Justin D., Litchev, Nazirkhanova. *PRAWNS: Threshold Hash-Based Signatures from Threshold PRFs*. IACR ePrint 2026/2142. <https://eprint.iacr.org/2026/2142>
[^kk]: Kondi, Kumar. *A Black-Box Impossibility Result for Threshold Signing Standard Hash-Based Signatures*. IACR ePrint 2026/2194. <https://eprint.iacr.org/2026/2194>

Also: *EIP-8450: Post-Quantum Consensus Key Registry* <https://eips.ethereum.org/EIPS/eip-8450> · *EIP-8483:
Post-Quantum Material Registration* (Draft, EIPs PR #12609) · consensus-specs `pq` branch
<https://github.com/ethereum/consensus-specs/tree/pq/specs/_features/pq> · Project Eleven, *Introducing Strongpoint
MPC* <https://research.projecteleven.com/articles/introducing-strongpoint-mpc> · *EIP-8310:
Post-Quantum Keystore for Stateful Keys* <https://eips.ethereum.org/EIPS/eip-8310> · *The Extremely Lean Chain*,
ethresear.ch, July 2026 <https://ethresear.ch/t/the-extremely-lean-chain/25369> · *Flock: Fast Proving for Batch
Boolean Computations*, ePrint 2026/1329 <https://eprint.iacr.org/2026/1329> · leanVM (leanXMSS)
<https://github.com/leanEthereum/leanVM> · leanSig <https://github.com/leanEthereum/leanSig> · leanSpec
<https://github.com/leanEthereum/leanSpec> · HoneyBadgerMPC, ePrint 2019/883 <https://eprint.iacr.org/2019/883>
