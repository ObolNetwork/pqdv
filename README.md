# pqdv: post-quantum distributed validators

**Distributed validators carry over to post-quantum Ethereum.** This repo shows how a cluster of operators runs one
post-quantum validator key: how it makes the key without anyone ever holding it, how it signs, what it costs, and how
the key gets registered. The reference code is [tlxmss](https://github.com/ObolNetwork/tlxmss), a threshold leanXMSS
library, and charon's experimental [`oisin/pqdv`](https://github.com/ObolNetwork/charon/tree/oisin/pqdv) branch. Both
are research code with no audit.

## The design

**The key.** At the post-quantum fork, **Izar**, every validator signs with one single-layer **leanXMSS** key: a
Merkle tree of height 32 over one-time keys, 160-bit, with 40 B public keys and 2,264 B signatures. We expect the
**pq-orbit** variant to ship first: a capped attester set of 7,168 core and 1,024 orbit validators per epoch, and no
signature aggregation. Any leaf verifies and the signer chooses which, so a DV builds a **pruned key** over only the
leaves it will use. RANDAO comes from a VRF tree, which the operators build in the clear from a seed they draw
together. → [`docs/pq-fork.md`](docs/pq-fork.md)

**Signing.** With PRAWNS[^prawns], the key ceremony precomputes every hash-chain value and publishes it masked, so
signing hashes no secret. Each validator client (VC) holds one share. Round 1's randomness shares ride on charon's
QBFT COMMIT messages, so the randomness exists only once the cluster has locked the duty data. In round 2 each VC
opens its share. charon combines the partials from public data alone and publishes a **standard signature**, which the
unmodified verifier accepts. The VC checks every commitment by SSZ proof and never holds the public cache. Leaves
follow a deterministic layout (`gasper-v0` or `orbit-v0`), with fixed one-off leaves: 0 for the proof of possession,
1 for the deposit binding, 2 for the exit. Leaf records move between signers as EIP-8559 files, and a signer that
can't trust its record restarts behind a fence at epoch C + 3. → [`docs/dv-architecture.md`](docs/dv-architecture.md),
[`docs/prawns.md`](docs/prawns.md)

**Key generation and costs.** Without a dealer, the hash chains have to be computed inside MPC, so key generation is
where a DV's costs are. Measured at 3-of-4, per validator, per operator:
- **traffic:** 1.42 MB per leaf;
- **an 8-week devnet key** (`orbit-v0`, 16,712 leaves): ~24 GB;
- **a 3-year key** (`gasper-v0`, 312,336 leaves): ~440 GB, about 2 hours at 500 Mbps if upload-bound;
- **stored:** a public cache of 4,820 B per leaf (~1.5 GB per 3-year key), held by charon.

![How long a DV takes to make 3 years of keys](docs/fig/keygen-time.svg)

→ [`docs/costs.md`](docs/costs.md)

**Registration and deposits.** Existing BLS validators register their PQ key through **EIP-8483**, sent from the
withdrawal address, with a proof of possession at leaf 0. Validators that share a withdrawal address can register
**consolidation entries** with no signature, so one key ceremony covers them. Unregistered validators are exited at
the fork. New validators deposit with a signed message: we assume **EIP-8394 as revised by ethereum/EIPs#12968**, where
the key signs a binding to its withdrawal credentials, an EL registry reverts any repeat deposit, and an optional
preregistration is set once and never expires. → [`docs/registration-and-deposits.md`](docs/registration-and-deposits.md)

**Validator clients and signers.** What a VC or remote signer implements to hold a share: typed calls for reserve
(round 1) and sign (round 2), commitments by proof, leaf records and restart levels, keystores and import.
→ [`docs/signer-api.md`](docs/signer-api.md)

## Status

| | |
|---|---|
| **tlxmss** | dealerless key generation at 2-of-3, 3-of-5 and 3-of-4; PRAWNS signing; `gasper-v0` and `orbit-v0` layouts; a threshold keystore and an SSZ public cache; a signer that takes commitments by proof; a C interface |
| **charon** | `charon alpha pq dkg` over charon's p2p; signing with round 1 on COMMIT; combining from public data; restart fences; hybrid post-quantum TLS on all p2p links |
| **Readiness** | an in-process 3-of-4 cluster signs every attestation over two full epochs, through a mid-duty restart and with a node offline ([`docs/dv-architecture.md`](docs/dv-architecture.md#readiness)) |
| **Not yet** | `charon run` wiring, a real validator client, a public devnet, duties other than attestations |

Formats are v0 and change without migrations until something runs on a public devnet. tlxmss and charon are pinned to
leanVM `bindings-v0.24.0-beta.1`. The next pq-orbit devnet is expected to use the lean-xmss format of leanVM 0.25 and later, which
has the same sizes and a different byte order.

## Roadmap toward Izar

1. **The devnet leanXMSS format** across tlxmss, charon and the keystore ERC.
2. **Registration and deposit tooling:** `charon create registration` for EIP-8483, one-off signing for EIP-8394
   deposits and preregistrations (in a p2p ceremony, through the Obol API, or with files between cold machines), and a
   read-only `charon alpha test registration`.
3. **A cluster on a public pq-orbit devnet:** a PQ validator mock over full epochs, `charon run` wiring, a
   PQ-capable validator client, and a trial of the round-1 carrier on real duties.
4. **Then:** proposals, PTC and proposer preferences; EIP-8559 export and import; a threshold security proof for
   single-layer keys; audit and hardening. For production we may use tlxmss, or another implementation: Project
   Eleven's [Strongpoint MPC](https://research.projecteleven.com/articles/introducing-strongpoint-mpc) exists, and
   we're exploring it.

Every cluster has to finish its key ceremony and hand registrations to its stake owners before Izar: a registration
counts only once finalised, so it must be written by the first slot of epoch `IZAR_FORK_EPOCH − 2`, or earlier if
finality lags.

## Open questions

- **A path to a new key.** When a key's leaves run low or its operators change, today's only route is a new validator
  plus a consolidation. A cheap rotation would help every staker.
- **Timing.** When Izar forks, and so how long clusters have to run their ceremonies after EIP-8483 goes live.
- **EIP-8394 details.** The contract address is part of every deposit binding, and it, the caps and a possible minimum
  deposit are still open in #12968.
- **Signer hardening.** Whether a signer should check the cluster's signed COMMITs before round 2, and whether duty
  leaves could get their randomness at key generation, as one-off leaves do.
- **Ceremonies at scale.** Resume after a failure, progress across hours-long runs, and shapes beyond 3-of-4.

## Docs

| | |
|---|---|
| [`docs/pq-fork.md`](docs/pq-fork.md) | Izar and pq-orbit read for DVs: the key format, signer-chosen leaves, pruned keys, the VRF tree, registration at the fork, what's still open |
| [`docs/dv-architecture.md`](docs/dv-architecture.md) | how a DV runs: roles, the two signing rounds, commitments by proof, leaf layouts, leaf records and restart fences, cluster security, readiness |
| [`docs/prawns.md`](docs/prawns.md) | PRAWNS and Kondi–Kumar: the construction, the threshold condition, the randomness, why key generation needs MPC |
| [`docs/costs.md`](docs/costs.md) | key generation traffic and time, storage and memory per key, and the measurements behind them, with data in [`data/dkg-bench`](data/dkg-bench) |
| [`docs/registration-and-deposits.md`](docs/registration-and-deposits.md) | EIP-8483 registration and consolidation, EIP-8394 signed deposits and preregistration, one-off signing, the attacks closed and what remains |
| [`docs/signer-api.md`](docs/signer-api.md) | for VC and remote-signer teams: who calls whom, typed signer calls, commitments by proof, leaf records, keystores, remote-signer config per client |
| [`docs/alternatives.md`](docs/alternatives.md) | helpers that may cost only liveness: TEE, FHE, other MPC libraries |
| [`tools/`](tools/) | `figs.py` for the figures; `kk_leak.py`, `kk_multitarget.py` and `two_sig_forgery.py` for the security estimates; `cost_model.py`, the two-layer-era model |
| [`doc/`](doc/), [`mpspdz/`](mpspdz/) | prior work (2025): *Towards Threshold Hash-Based Signatures for Post-Quantum Distributed Validators*, with MP-SPDZ benchmarks |

**History.** Superseded designs and analyses, including the two-layer keys we argued for, EIP-8450, fixed per-slot
leaves, the finality-cadence comparisons and our earlier asks, are in [`docs/history/`](docs/history/README.md). The
design is explained for a wider audience in
[Distributed validator middlewares and post-quantum signatures](https://ethresear.ch/t/26391) on ethresear.ch.

## References

[^prawns]: Boneh, Bünz, Justin D., Litchev, Nazirkhanova. *PRAWNS: Threshold Hash-Based Signatures from Threshold PRFs*. IACR ePrint 2026/2142. <https://eprint.iacr.org/2026/2142>

Also: Kondi, Kumar, *A Black-Box Impossibility Result for Threshold Signing Standard Hash-Based Signatures*, IACR
ePrint 2026/2194 <https://eprint.iacr.org/2026/2194> · consensus-specs Izar
<https://github.com/ethereum/consensus-specs/tree/master/specs/izar> and `pq-orbit`
<https://github.com/ethereum/consensus-specs/tree/pq-orbit/specs/_features/pq> · leanXMSS
<https://github.com/ethereum/lean-xmss> · *EIP-8483: Post-Quantum Material Registration* (Draft, EIPs PR #12609) ·
EIP-8394 as revised by <https://github.com/ethereum/EIPs/pull/12968> · *EIP-8559* (Draft, leaf-record interchange)
<https://github.com/ethereum/EIPs/pull/12926> · threshold keystore ERC (draft)
<https://github.com/ObolNetwork/ERCs/pull/1> · ethPandaOps PQ devnets <https://github.com/ethpandaops/pq-devnets>
