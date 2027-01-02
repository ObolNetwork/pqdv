# pqdv: post-quantum distributed validators

**Distributed validators carry over to post-quantum Ethereum.** This repo shows how a cluster of operators runs one
post-quantum validator key: how it makes the key without anyone ever holding it, how it signs, what it costs, and how
the key gets registered. The reference code is [tlxmss](https://github.com/ObolNetwork/tlxmss), a threshold leanXMSS
library, and charon's experimental [`oisin/pqdv`](https://github.com/ObolNetwork/charon/tree/oisin/pqdv) branch. Both
are research code with no audit.

**Where it stands.** The signing path works on local devnets; key generation and stateful custody are the open costs.
- **On a local Izar devnet with real Silver beacon nodes,** a 3-of-4 DV cluster (`charon run`, keyless `silver-vc`
  on our Silver fork, the shares in a remote signer) had every attestation included on chain. The combined signature
  reached the beacon node about **0.2 s into the slot** at the median, 2.8 s before the 3 s due time, because charon
  starts attester duties at slot start and the VC signs on the head event.
- **On a local replica of orb-devnet-2,** charon fronting Lighthouse and Prysm beacon nodes also had every DV
  attestation included. Teku and Lodestar fronts need fixes.
- **PTC votes** are signed as well as attestations. Proposals are next.
- A signature costs about 24 ms of CPU at a validator client and 10 ms in charon (medians on a loaded desktop CPU).
- Izar caps attesters at 6,144 an epoch (a core of 5,120 and an orbit of 1,024), about 192 attestations a slot
  network-wide, so per-node signing load stays small.
- The real cost is key generation, once per key: [`docs/costs.md`](docs/costs.md).
- It's research code: no audit, local devnets only so far, and the threshold construction and key ceremony need
  independent sign-off before production.

Numbers and sources:
[charon `docs/pqdv.md`](https://github.com/ObolNetwork/charon/blob/oisin/pqdv/docs/pqdv.md#what-works-today).

## The design

**The key.** At the post-quantum fork, **Izar**, every validator signs with one single-layer **leanXMSS** key: a Merkle
tree of height 32 over one-time keys, 160-bit, with 40 B public keys and 2,264 B signatures. Izar in consensus-specs
(v1.7.4 and master) includes **orbit** (EIP-8558): a capped attester set of 5,120 core and 1,024 orbit validators per
epoch, and no signature aggregation. Any leaf verifies and the signer chooses which, so a DV builds a **pruned key** over only the
leaves it will use. RANDAO comes from a VRF tree, which the operators build in the clear from a seed they draw together.
→ [`docs/pq-fork.md`](docs/pq-fork.md)

**Signing.** With PRAWNS[^prawns], the key ceremony precomputes every hash-chain value and publishes it masked, so
signing hashes no secret. Each validator client (VC) holds one share. Round 1's randomness shares ride on charon's
QBFT COMMIT messages, so the randomness exists only once the cluster has locked the duty data. In round 2 each VC
opens its share. charon combines the partials from public data alone and publishes a **standard signature**, which the
unmodified verifier accepts. The VC checks every commitment by SSZ proof and never holds the public cache. Leaves
follow a deterministic layout (`orbit-v0`), with fixed one-off leaves: 0 for the EIP-8483 proof of possession, 1 for
the EIP-8394 deposit proof of possession, and 2 reserved for a future exit request (Izar has no signed voluntary
exits). Leaf records move between signers as EIP-8559 files, and a signer that can't trust its record restarts behind
a fence at epoch C + 3. → [`docs/dv-architecture.md`](docs/dv-architecture.md),
[`docs/prawns.md`](docs/prawns.md)

**Key generation and costs.** Without a trusted dealer, the hash chains have to be computed inside MPC, so key
generation is where a DV's costs are. Measured at 3-of-4, per validator, per operator:
- **traffic:** 1.42 MB per leaf;
- **an 8-week mainnet-class key:** 25,972 leaves, ~37 GB (13,372 leaves and ~19 GB with `--minimal`);
- **a 3-year mainnet-class key:** 507,878 leaves, ~725 GB (261,334 leaves and ~373 GB with `--minimal`). The upload
  alone takes at least 1.6 hours at 1 Gbps;
- **stored:** a public cache of 4,820 B per leaf (~2.4 GB per full 3-year key), held by charon.

Keys carry the one-off leaves, one attestation leaf per epoch, proposer and preferences classes sized by the network,
and one PTC leaf per epoch. `--minimal` leaves out the PTC leaves, which roughly halves a key: those validators don't
take part in the PTC, which earns no rewards in Izar. Izar has no key rotation, so charon's default key lifetime is 3
years; shorter keys cost proportionally less.

![How long a DV takes to make 3 years of keys](docs/fig/keygen-time.svg)

→ [`docs/costs.md`](docs/costs.md)

**Registration and deposits.** Existing BLS validators register their PQ key through **EIP-8483**, sent from the
withdrawal address, with a proof of possession at leaf 0. Validators that share a withdrawal address can register
**consolidation entries** with no signature, so one key ceremony covers them. Unregistered validators are exited at the
fork. New validators deposit through the **EIP-8394** contract, which Izar adopted on consensus-specs master
(#6117): it verifies a leanXMSS proof of possession over the key, its VRF data and its withdrawal credentials, and the
beacon chain request carries no signature. The contract isn't final; **ethereum/EIPs#12968** revises it to a registry
with preregistration, the design we'd like, where any deposit with other credentials reverts. charon signs the
deposit proof at leaf 1 following an older draft of that revision, which doesn't yet match the merged EIP. Validators
exit with an EL withdrawal request, so a cluster signs no exit today; leaf 2 is reserved for the exit execution request
the spec says will come later.
→ [`docs/registration-and-deposits.md`](docs/registration-and-deposits.md)

**Validator clients and signers.** What a VC or remote signer implements to hold a share: typed calls for reserve
(round 1) and sign (round 2), commitments by proof, leaf records and restart levels, keystores and import. A VC that
already runs distributed duties can keep no share at all and forward the two calls to a remote signer; our
[DVTEE](https://github.com/ObolNetwork/dvtee) signer implements them for attestations and PTC votes, and our Silver
fork's keyless mode uses it. Supporting distributed duties from scratch is more work than those two calls. The
upstream drafts are [remote-signing-api#40](https://github.com/ethereum/remote-signing-api/pull/40) and
[keymanager-APIs#101](https://github.com/ethereum/keymanager-APIs/pull/101).
→ [`docs/signer-api.md`](docs/signer-api.md)

## Status

| | |
|---|---|
| **tlxmss** | dealerless key generation (3-of-4, 4-of-6, and 5-of-7 as a conditional exception); a trusted dealer for disposable keys (`tlxmss deal`); one-off records and round 1 precomputed at key generation; PRAWNS signing; the `orbit-v0` layout with network key plans and `orbit-v0-minimal`; a threshold keystore and an SSZ public cache; a signer that takes commitments by proof; EIP-8559 export and import; a C interface |
| **charon** | `charon dkg` over charon's p2p; `charon create cluster` as a trusted dealer, as in v1; `charon run` serving v2 locks: attestations and PTC votes through the normal scheduler, consensus and broadcast; round 1 on COMMIT; combining from public data; restart fences; `--minimal` and `--key-lifetime`, with key-expiry warnings; cold one-off signing (`charon create registration`, `charon create deposit`) and a read-only `charon alpha test registration`; hybrid post-quantum TLS required on all p2p links |
| **Signers** | [DVTEE](https://github.com/ObolNetwork/dvtee) holds threshold shares for keyless VCs (attestations and PTC votes), recovering on every start with trusted time |
| **Tested** | in process: a 3-of-4 cluster signs every attestation and PTC vote over full epochs, through a mid-duty restart and an offline node, with mock VCs, `silver-vc --distributed` on our [public Silver fork](https://github.com/ObolNetwork/pq-silver/tree/distributed-mode-devnet1), or keyless Silver with DVTEE. On local devnets: every DV attestation included, against Silver beacon nodes and against Lighthouse and Prysm on an orb-devnet-2 replica ([`docs/dv-architecture.md`](docs/dv-architecture.md#readiness)) |
| **Not yet** | proposals and proposer preferences, a public devnet, multi-host clusters over real links, an audit |

Formats are v0 and change without migrations until something runs on a public devnet. tlxmss and charon are pinned to
leanVM `bindings-v0.26.0`, the lean-xmss format of leanVM 0.25 and later: 40 B `P ‖ root` keys, 2,264 B signatures with
a big-endian leaf index, and the context `leanXMSS:160-v1`. It doesn't interoperate with the 0.24 format.

## Roadmap toward Izar

Done: the devnet leanXMSS format across tlxmss, charon and the keystore ERC; the trusted dealer; registration and
deposit tooling over files between cold machines (the p2p ceremony and the Obol API transport are stubs); `charon run`
for attestations and PTC votes; a keyless remote signer; local devnet runs with every DV attestation included.

1. **A DV on a public devnet:** genesis slots or registration on an orb devnet, four operators on separate hosts.
2. **Proposals** (block and payload envelope) and proposer preferences. The keys already carry their leaves.
3. **Then:** EIP-8559 files from charon's tools; resumable key ceremonies; a threshold security proof for single-layer
   keys; audit and hardening. For production we may use tlxmss, or another implementation: Project
   Eleven's [Strongpoint MPC](https://research.projecteleven.com/articles/introducing-strongpoint-mpc) exists, and
   we're exploring it.

Every cluster has to finish its key ceremony and hand registrations to its stake owners before Izar: a registration
counts only once finalised, so it must be written by the first slot of epoch `IZAR_FORK_EPOCH − 2`, or earlier if
finality lags.

## Open questions

- **A path to a new key.** Izar has no key rotation: when a key's leaves run out or its operators change, the route is
  a new validator plus a consolidation. EIP-8581 (Draft, December 2026) proposes rotating a validator's XMSS key from
  its execution address without exiting, which is why charon's default key lifetime is 3 years rather than longer.
  Rotation would also let a solo validator move into a DV with a fresh dealerless key.
- **Timing.** When Izar forks, and so how long clusters have to run their ceremonies after EIP-8483 goes live.
- **Deposits.** EIP-8394 is in Izar but not final: #12968's registry design, whether top-ups need a proof of
  possession (consensus-specs #6117 assumes every deposit does; the EIP has signature-less top-ups), the contract
  address, caps and a minimum deposit are open. charon's deposit signing returns once the contract settles.
- **Signer hardening.** Whether a signer should check the cluster's signed COMMITs before round 2, and whether duty
  leaves could get their randomness at key generation, as one-off leaves do.
- **Ceremonies at scale.** Resume after a failure, progress across hours-long runs, and integrated runs of shapes
  beyond 3-of-4.
- **Custody.** Restoring an old backup or cloning a signer can look like a normal resume. Signers need their own
  rollback protection and exclusive ownership of each share; DVTEE treats every start as a recovery.

## Docs

| | |
|---|---|
| [`docs/pq-fork.md`](docs/pq-fork.md) | Izar (consensus-specs v1.7.3, orbit included) read for DVs: the key format, signer-chosen leaves, pruned keys, the VRF tree, registration at the fork, what's still open |
| [`docs/dv-architecture.md`](docs/dv-architecture.md) | how a DV runs: roles, the two signing rounds, commitments by proof, leaf layouts, leaf records and restart fences, cluster security, readiness |
| [`docs/prawns.md`](docs/prawns.md) | PRAWNS and Kondi–Kumar: the construction, the threshold condition, the randomness, why key generation needs MPC |
| [`docs/costs.md`](docs/costs.md) | key generation traffic and time, storage and memory per key, and the measurements behind them, with data in [`data/dkg-bench`](data/dkg-bench) |
| [`docs/registration-and-deposits.md`](docs/registration-and-deposits.md) | EIP-8483 registration and consolidation, Izar's EIP-8394 deposits, the registry revision we'd like, one-off signing, the attacks closed and what remains |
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
ePrint 2026/2194 <https://eprint.iacr.org/2026/2194>. It rules out key generation that hashes secrets in the clear.
Ours hashes inside MPC, and PRAWNS signing hashes no secret, so it doesn't apply to this design
([`docs/prawns.md`](docs/prawns.md#5-kondikumar-why-the-hashing-must-be-inside-mpc)) · consensus-specs v1.7.3 Izar
<https://github.com/ethereum/consensus-specs/tree/v1.7.3/specs/izar> · leanXMSS
<https://github.com/ethereum/lean-xmss> · *EIP-8483: Post-Quantum Material Registration* (Draft, EIPs PR #12609) ·
EIP-8394 as revised by <https://github.com/ethereum/EIPs/pull/12968> · *EIP-8559* (Draft, leaf-record interchange)
<https://github.com/ethereum/EIPs/pull/12926> · threshold keystore ERC (draft)
<https://github.com/ObolNetwork/ERCs/pull/1> · remote-signing-api#40
<https://github.com/ethereum/remote-signing-api/pull/40> · keymanager-APIs#101
<https://github.com/ethereum/keymanager-APIs/pull/101> · ethPandaOps PQ devnets <https://github.com/ethpandaops/pq-devnets>
