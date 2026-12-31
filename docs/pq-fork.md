# The post-quantum fork, read for distributed validators

*December 2026. Written against consensus-specs [v1.7.3](https://github.com/ethereum/consensus-specs/tree/v1.7.3/specs/izar)
(`specs/izar`, orbit included, the base of orb-devnet-1), updated for master on 12-31 (v1.7.4 and later: #6117
EIP-8394 deposits, #6137 a core of 5,120, #6136 a PTC of 64, #6135, #6138), EIP-8483, and leanXMSS as in
[lean-xmss](https://github.com/ethereum/lean-xmss) and leanVM 0.25–0.26. All of these are drafts.*

## The fork

**Izar** is the agreed post-quantum base fork. It replaces BLS with leanXMSS for every validator message. Since
consensus-specs v1.7.3 it includes **orbit** (EIP-8558), which supersedes the `pq-orbit` branch.

| | Izar (consensus-specs master, 12-31) |
|---|---|
| Signature | leanXMSS, 2,264 B |
| Attestations | each attestation carries every participant's signature (`XMSSSignatures`); no aggregation |
| Attesters | a capped set of 6,144 per epoch: a **core** of 5,120 ranked by balance, and an **orbit** of 1,024 drawn from the rest |
| Lookahead | the attesting set of epoch E + 1 is fixed at the start of E |
| Aggregation, sync committees | none |
| RANDAO | a VRF secret plus its Merkle branch, from a registered VRF tree of depth 32 |
| Maximum effective balance | 8,192 ETH |
| PTC | 64 members |
| Attester slashings | disabled, as in Gloas (#6135); a later upgrade enables them |
| Deposits | through the EIP-8394 contract, which verifies a leanXMSS proof of possession on-chain; the request carries no signature (#6117). The contract isn't final |
| Exits | no voluntary exits: a full-exit EL withdrawal request from the validator's execution address, with no validator signature |

There is no leanVM signature aggregation. The `pq` branch, which keeps Gasper and proves signatures with
leanVM, and decoupled consensus (`pq-dc`) are later or alternative targets. Their earlier analysis is in
[`history/pq-branch-2026-11.md`](history/pq-branch-2026-11.md).

## The key

One single-layer **leanXMSS** key per validator: a Merkle tree of height 32 over one-time WOTS+C keys.

| Item | Value |
|---|---|
| Parameters | `N = 20` (160-bit), `V = 80` chains, `W = 4`, target sum 160, `H = 32` |
| Public key | 40 B: `P ‖ root`, the 20 B public parameter then the 20 B Merkle root |
| Signature | 2,264 B: `e ‖ R ‖ 80 chain values ‖ 32 siblings`, where `e` is the leaf index, 4 B big-endian |
| Message | 40 B: the 32 B SSZ signing root and 8 zero bytes (Izar's `compute_signing_root`) |
| Context | `leanXMSS:160-v1` and 3 zero bytes |

tlxmss and charon are pinned to leanVM `bindings-v0.26.0`, which signs this format. leanVM 0.24 had the same sizes
but the older byte order (`root ‖ P`, a little-endian index), and doesn't interoperate.

Two properties make the key work for DVs:
- **Any leaf verifies, and the signer chooses which.** The verifier reads the leaf index from the signature. The
  validator guide leaves leaf allocation to clients, so a DV spends one leaf per signature it actually makes.
- **Pruned keys.** The verifier checks a signature against `(P, root)` only, so a key can be built over just the
  leaves it will use, with public surrogates for the rest of the tree. The lean-xmss specification defines pruning
  to a prefix `[0, 2^b)`; a DV's ceremony builds a key over several leaf ranges in the same way, and its signatures
  verify unmodified. A DV builds a few hundred thousand leaves for three years, not 2³².

Our layouts, `gasper-v0` and `orbit-v0`, place a validator's duties on leaves deterministically
([`dv-architecture.md`](dv-architecture.md#leaf-layouts)).

## The VRF tree

Each validator registers a 40 B VRF root next to its key. RANDAO reveals open one secret of that tree with its Merkle
branch, and there are no selection proofs. Every VRF leaf hashes a secret, so a threshold-built tree would cost MPC
per leaf. Instead a cluster's operators draw a VRF seed together and each builds the tree in the clear. Any one
operator can then predict the validator's reveals, as a solo staker can its own. That gives up a threshold property
but costs no safety.

## Registration and the fork

- **EIP-8483, in Heze.** An existing validator registers 80 B of `pq_data` (the XMSS key and the VRF root) from its
  **withdrawal address**, with a leanXMSS proof of possession, at leaf 0 by convention. A validator can instead
  register a **consolidation** into a target that has registered itself; that entry carries no PQ material and no
  signature.
- **Finality decides.** A registration counts only once finalised: it has to be written by the first slot of epoch
  `IZAR_FORK_EPOCH − 2`, or earlier if finality lags. A registration can be overwritten, but one last written after the
  finalised slot is dropped at the fork, even if an earlier version of it was finalised.
- **Unregistered validators are exited at the fork.** They get a key derived from their BLS key that nobody can sign
  with, exit at the fork epoch and become withdrawable 2,048 epochs later (#6138).
- **Consolidation at the fork.** A registered consolidation folds its source into its target at the fork, if the source
  has activated. Validators that share a withdrawal address can therefore run one key ceremony between them.

For a DV this has a deadline: a key ceremony takes hours, and the cluster's keys must be registered, through the stake
owner's withdrawal address, before the fork. New validators after the fork deposit through the EIP-8394
contract, with a proof of possession the contract checks. Its design isn't final: ethereum/EIPs#12968 revises it to a
registry with preregistration, which we'd like. Both flows are in
[`registration-and-deposits.md`](registration-and-deposits.md).

## What's settled, and what's still open

Settled, and what we asked for:
- signer-chosen leaves, so a DV allocates leaves densely;
- pruned keys;
- one key for all duties, with a classic hash (Keccak) and the standard signature format;
- consolidations that need no proof of possession and burn no leaf of the target (consensus-specs #5987);
- a leaf-record interchange that fits threshold signers: EIP-8559 (a draft) carries used-leaf ranges, and we use it.

Still open:
- **Deposits.** The final EIP-8394 contract: #12968's registry, the top-up rule, caps and a minimum deposit.
- **A path to a new key.** A single-layer key's leaves are built before it registers. When they run low, or its
  operators change, the only route today is a new validator plus a consolidation. A cheap rotation would help every
  staker.
- **Leaf-protection rules that read naturally for threshold signers.** The leaf is agreed by the cluster's consensus,
  each operator records it before releasing its share, and a pruned key's bound is its own range, not 2³².
- **An ERC for the DV leaf allocation,** so validator clients can hold their own shares in a DV. The share keystore is a
  draft, [ObolNetwork/ERCs#1](https://github.com/ObolNetwork/ERCs/pull/1).
- **The fork's cadence.** How often a validator signs, and how big its stake can be, decide how many leaves a cluster
  builds. Izar's capped set and 8,192 ETH maximum keep that small. A faster finality cadence multiplies it; the
  analysis is in [`history/asks-and-cadence-2026-12.md`](history/asks-and-cadence-2026-12.md).

**DVs help a capped attester set stay decentralised.** A capped set rewards consolidation. DVs let smaller holders
pool stake into core-sized validators while the key stays split across independent operators.
