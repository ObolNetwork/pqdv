# Lean Ethereum design decisions that make or break distributed validators

> **History.** This page records our ranked asks of Ethereum as of 7 December 2026; what is still open is in [`../pq-fork.md`](../pq-fork.md).

Ranked by impact on whether threshold leanXMSS (PRAWNS signing plus MPC key generation) is viable. Numbers come from [`dkg-and-mpc-costs.md`](dkg-and-mpc-costs.md) (`tools/cost_model.py`).

## Ranked list

We keep the asks light. With PQ-Gasper likely to ship single-layer keys, three things decide whether DKG-based DVs
stay viable, and all are attainable. Everything else helps but isn't worth trading against them. Ranked as of 7 December 2026:

| # | Priority | Decision | Why it matters | Current state |
|---|---|---|---|---|
| 1 | **Ask** | **Let validators allocate leaves densely,** one per signature made, with an ERC specifying the DV allocation | Every leaf a DV builds is MPC. Dense leaves need ~1.3 trees per key per year under PQ-Gasper; 8 fixed leaves per slot need ~322, ~250× more. A written allocation also lets validator clients hold their own shares in a DV | ✅ Adopted in the `pq` branch (2026-12-05): verifiers no longer check leaves, and the guide's counter is an example |
| 2 | **Ask** | **Allow pruned keys:** leaves a validator never opens may be arbitrary | A single-layer DV key covers ~3 years of real leaves (~335–400 GB of MPC per operator at 3-of-4), not 2³² | ✅ The reference library builds pruned keys over a leaf range (py-lean-pq 0.22) |
| 3 | **Ask** | **A path to a new key:** cheap rotation under decoupled consensus | Under PQ-Gasper, an operator change or key expiry means a new validator plus consolidation | EIP-8483 overwrites only before the fork |
| 4 | Conditional | **Keep two-layer keys** (2¹⁶ × 2¹⁶) if PQ-Gasper is long-lived | Register with ~1 GB of key generation, build trees in the background, and reshare only the top layer on operator changes. Pre-aggregating the top layer gives the network roughly single-layer costs | Not adopted: the `pq` and `pq-orbit` branches use a single layer of height 32 (December 2026; 2,264 B signatures at 160-bit) |
| 5 | Helps | **A higher maximum effective balance: 2048 → 2¹⁷–2²⁰ ETH** | Every post-quantum cost is per key: registrations, registry state, 2.4 KB signatures to aggregate, grinding, and for DVs the MPC. Consolidated stake needs 64–512× fewer keys | 2048 ETH |
| 6 | Helps | **State the bottom-tree rule as an outcome**: a top key never certifies two roots, and the signer records a certification before releasing signatures from the tree | Threshold signers have no seed to derive bottom trees from | EthLib derives every secret from one seed |
| 7 | Helps | **A threshold profile for PQ keystores** (ERC-8519, EIP-8310) | Shares, public tables and certification records instead of a seed | ERC-8517 (seed derivation) and ERC-8519 (keystore) are Drafts, merged 2026-12-01; ERC-8517 allows a PQ mnemonic separate from the BLS one. pq-devnet-2 derives its keys with ERC-8517 |
| 8 | Helps | **Weigh grinding against verification** | 2²⁰ trials per signature (0.07–0.4 s of CPU) sit after consensus for threshold signers | ~2²⁰ trials |
| 9 | Principle | **Keep staking in groups an explicit design goal** | Keeps every other choice compatible by default | DVs named in EIP-8450's October draft; leanVM's leanXMSS write-up sketches a threshold signer |
| — | Not asked | Key-authorized replacement (a registered key signs its successor) | Without it, a bad key after the fork means an exit. It's close to the most requested change in Ladislaus's operator survey, withdrawal-credential rotation | EIP-8483: the withdrawal address registers and can overwrite until the fork |
| — | Not asked | A secret, threshold-built VRF tree | The VRF only feeds RANDAO reveals, so operators can share its seed and build it in the clear in about an hour of CPU | `pq`: depth 31, one leaf per slot, root frozen from the fork |
| — | ✅ settled | Threshold-derived randomness, ρ = threshold-PRF(key, message) + i | Grinding becomes public; shares ride on QBFT commits | leanXMSS threshold sketch; "not consensus-critical" |
| — | ✅ settled | One key for all duties | Replaces the attestation/proposal key pair, halving DV key generation | EIP-8450, EIP-8483 |
| — | ✅ settled | Classic hash, standard signature format | Keccak-f has AND-depth 24, so DV key generation is a few dozen MPC rounds | Keccak-256 |
| — | dropped | Certified windows ("option B") | Same MPC as the stateless form; only signature size differs | EIP-8450 chose stateless: +944 B per signature, no per-block certifications |

## Two-layer validator keys

The structure has its own page: [`two-layer-keys.md`](two-layer-keys.md). It covers the explanation, the stateless and
certified options, safety rules, the DV design, costs and prior art. The DV reading of EIP-8450 is in
[`eip-8450.md`](eip-8450.md).

## Higher maximum balance

Post-quantum signatures make every validator key expensive, for everyone. Under EIP-8450 (since superseded; single-layer
signatures are now 2,264 B), each key costs:

| cost | per key | at a million keys |
|---|---|---|
| Registration on-chain | 2,580 B, capped at 8 per block | ~17 days of full blocks |
| Registry state | 72 B | 72 MB |
| Each signature to aggregate | 2,404 B, 186 Keccak-f to prove | 2.4 GB of signatures per attestation round |
| Signing | ~2²⁰ Keccak-f of grinding | |
| DV key generation | 55–164 GB of MPC per bottom tree, per node | |

None of these depend on stake. Raising the cap from 2048 ETH to 2¹⁷–2²⁰ ETH (131,072–1,048,576) lets consolidated stake
run on **64–512× fewer keys**.
- **For DVs:** a cluster that runs sixteen 2048-ETH keys today could run one, cutting its MPC sixteen-fold. Registration
  becomes one ceremony per operator, not per 2048 ETH.
- **For Ethereum:** fewer signatures per slot to aggregate is the most direct lever on proving cost, independent of any
  signature-scheme tuning.

**The trade-offs:**
- **More value behind each key.** That makes custody matter more. It's an argument for threshold keys and cold top
  layers, and against black-box or TEE shortcuts.
- **Consolidation is voluntary.** The saving depends on operators consolidating; small stakers are unaffected.
- **Per-key penalties grow with balance.** Slashing and correlation penalties scale with balance, which may slow
  institutional uptake.

## Would "equivocation requires both payloads valid" remove the framing risk?

No. The framing attack in [`prawns.md`](../prawns.md) §5.1 needs a message whose *encoding* dominates the honest
signature's on the chains the attacker doesn't know. The attacker doesn't grind the message, it grinds the
randomizer ρ, which is part of the signature and chosen freely by the signer. So it can take any valid alternative
payload (e.g. an attestation for another known head) and grind ρ alone. Grinding valid and invalid payloads costs
the same.

It would only help if ρ were fixed by the protocol, but then a Byzantine leader could search for two messages with
the same encoding (≈ 2⁶⁴), so that trade isn't attractive. The real fix stays the same: never use a black-box key
generation.

## PQ Orbit (Ethereum Magicians, December 2026)

[The fastest path to PQ consensus: pq-orbit](https://ethereum-magicians.org/t/the-fastest-path-to-pqai-consensus-pq-orbit/30718)
keeps Gasper and swaps BLS for leanXMSS, without leanVM aggregation. A candidate landing zone for the I* architecture.
- **A capped attester set.** About 8,192 attesters per epoch: 7 seats in 8 go to the top validators by stake (the
  core), and 1 in 8 is sampled uniformly from the rest (the orbit). Proposers are still drawn from the whole set.
- **Consolidation.** The maximum effective balance rises to 8,192 ETH, with consolidation at the fork that skips the
  churn queue.
- **Preregistration.** Validators register a PQ key before the fork, or are exited at it. A validator can instead
  register a consolidation entry naming a target by its BLS public key. The target must hold a key registration,
  compounding withdrawal credentials and the same withdrawal address. It is merged into the target at the fork, with
  no churn ([spec branch](https://github.com/ethlabs-org/consensus-specs/tree/pq-fast/gloas-min-ring),
  `merge_consolidation_registrations`).
- **Timeline.** It targets a devnet within weeks and a testnet in about two months.

**What it means for DVs.**

*Dated (early December 2026):* our layouts have since become `gasper-v0` and `orbit-v0`; `orbit-v0` takes attestation
leaves from an epoch-indexed window ([`signer-api.md`](../signer-api.md), tlxmss `src/layout.rs`). The `dv-v1` reasoning
below is kept for the record.

- **Selection is compatible.** In the spec branch, the core is ranked by effective balance, with ties broken by a
  hash of the epoch's orbit seed and the index. The orbit is shuffled by index from the same seed, a `get_seed` with
  `DOMAIN_ORBIT`. Neither uses the public key. The attesting set is fixed an epoch ahead (`CORE_SIZE` 7,168,
  `ORBIT_SIZE` 1,024, as of `pq-orbit` eda0e51e).
- **Leaf use depends on the tier.**
  - A core validator attests every epoch, so the epoch-indexed attestation region of our `dv-v1` layout fits.
  - An orbit validator attests about once a day or less, at epochs it can't know in advance. An epoch-indexed layout
    would then spend most of a DV's key generation on leaves it never opens. Orbit DVs need attestation leaves taken
    in order from a counter agreed in consensus, as our rare duties already are. The set is fixed an epoch ahead,
    so those leaves can be planned like our other planned duties. The cost is the clock-based
    fresh start.
- **Consolidation entries could make DV keys much cheaper.** A cluster whose validators share a withdrawal address
  can generate one threshold key for a target validator and register consolidation entries for the rest. That is one
  key generation per withdrawal address instead of one per validator.
  - Every validator must be registered or consolidated before the fork, or it is exited.
  - DV key generation takes hours, so the preregistration window matters.
- **Any leaf verifies.** The spec briefly reserved leaves below 2^15 for system-contract messages, then dropped the
  reserved range on 11 December. Leaf 0 signs the proof of possession by convention, and exits and preregistrations
  take any new leaf, so our layouts' one-off range after leaf 0 fits as it is.
- **DVs help a capped set stay decentralised.** A capped set rewards consolidation. DVs let smaller holders pool stake
  into core-sized validators while the key stays split across independent operators. They keep small operators in the
  core rather than in the orbit, where rewards are lumpier (about 6% yearly variance, by the proposal's estimate), and
  they spread a consolidated core across more operators. DV key generation costs per key, so consolidation also makes
  it cheaper per ETH.
- **Our preference: a smaller core.** We'd rather see the core hold under half the seats and the orbit over half. A
  higher maximum effective balance would keep each seat's stake weight up while more of the set takes part.

## The Extremely Lean Chain (ethresear.ch, July 2026)

The proposal:
- **Phase 1** removes per-validator state: the public key lives in the deposit tree and signatures carry a Merkle
  proof; validators ZK-prove their own balance daily.
- **Phase 2** adds privacy: every validator registers a **fresh public key every day**, proven to descend from its
  deposit.

To keep slashing possible it suggests either:
1. deterministic daily keys from a seed fixed at deposit; or
2. a proof that walks previous slashings. This one "enables key rotation without a withdraw-and-deposit loop".

**What daily keys would mean for DVs** (earlier BLAKE2s estimate with two keys; needs a smaller-tree parameter set):

| | Yearly key | Daily key |
|---|---|---|
| MPC key generation per node | 12–35 TB, about 1–3 days at 1 Gbps | **32–96 GB, about 4–13 min at 1 Gbps** |
| Amortised bandwidth | 3–9 Mbps per validator | the same: 3–9 Mbps per validator |
| Public table to store | 74 GB per validator-year | **≈ 0.2 GB per validator, rolling** |
| Operator change | wait for rotation | next day |
| Long-lived key risk | up to a year | a day |
| New liveness duty | yearly key generation | **daily** key generation, and a daily balance-update STARK |

- **It's more appealing on several axes:** storage disappears, lumps become minutes, operator changes become routine
  and long-lived keys go away. Total work is unchanged.
- **Daily is a different operating model.** Every node must take part in a short MPC every day. A failed day means
  that day isn't attested, not slashing: the post says a validator that misses its proof simply can't attest until it
  submits.
- **The daily STARK needs no MPC** if its witness (the link between yesterday's and today's identity, balances,
  slashing scans) is known to all of the cluster's nodes. That is private towards the public, not between
  co-operators. Option 1 (keys derived from a deposit-time *seed*) is bad for DVs: proving would need the seed as a
  witness, so we'd prefer option 2.
- **Privacy versus DVT transparency.** Daily unlinkable keys hide cluster identity on-chain, which cuts both ways for
  monitoring and decentralisation metrics.

**How it fits two-layer keys.**
- **A natural home for certified roots.** EIP-8450 carries the top certification in every signature. If a later key
  version moves to certified roots ([option B](two-layer-keys.md#2-two-ways-to-verify)), the once-per-period proof is
  where the certificate can be checked, *privately*: "I hold a valid top-layer certificate for this new root, under
  some registered key".
- **What a DV needs:**
  - the per-period key generation is the two-layer bottom tree;
  - the proof's inputs are known to every node in the cluster, so no MPC proving is needed.

**Ask.** If this direction proceeds:
- check certified roots inside the periodic proof, if a later key version uses them;
- prefer option 2 (rotation by proof) over seed-derived keys;
- keep a grace window so a late key generation costs one missed period at most.
