# History

Designs, analyses and asks that the current design has replaced. They're kept so the reasoning behind today's choices
can be traced, but their numbers are at the parameters of the time and their recommendations may no longer hold. The
current design starts at the [README](../../README.md).

| Page | What it records | Replaced by |
|---|---|---|
| [`two-layer-keys.md`](two-layer-keys.md) | the two-layer key we argued for: a cold top tree certifying bottom trees built in the background | single-layer keys with signer-chosen leaves and pruned keys |
| [`eip-8450.md`](eip-8450.md) | EIP-8450, the two-layer key registry, read for DVs | EIP-8483 |
| [`leansig.md`](leansig.md) | leanSig and leanXMSS parameter sets as of October 2026 | 160-bit leanXMSS ([`../pq-fork.md`](../pq-fork.md)) |
| [`pq-branch-2026-11.md`](pq-branch-2026-11.md) | the consensus-specs `pq` branch in November 2026: 8 fixed leaves per slot, unsigned deposits, STARK aggregation | Izar and `pq-orbit` ([`../pq-fork.md`](../pq-fork.md)) |
| [`dv-architecture-2026-11.md`](dv-architecture-2026-11.md) | the first charon sketch: the VC's own key as an authorization, shares in charon or a TEE, best-effort proving, milestones M0–M6 | the VC or its signer holds the share and charon combines public data ([`../dv-architecture.md`](../dv-architecture.md)) |
| [`asks-and-cadence-2026-12.md`](asks-and-cadence-2026-12.md) | one layer or two, fixed or per-duty leaves, and finality cadence against DKG bandwidth; our asks as of mid-December | the asks that were adopted, and the open ones in [`../pq-fork.md`](../pq-fork.md) |
| [`ethereum-design-decisions.md`](ethereum-design-decisions.md) | the ranked asks of 7 December, maximum balance, framing risk, The Extremely Lean Chain | [`../pq-fork.md`](../pq-fork.md) |
| [`dkg-and-mpc-costs.md`](dkg-and-mpc-costs.md) | the cost model behind `tools/cost_model.py`: two-layer keys, BLAKE2s and Poseidon estimates | measured costs ([`../costs.md`](../costs.md)) |
| [`economics.md`](economics.md) | hosting and egress against operator revenue, at the early-December assumptions | [`../costs.md`](../costs.md) |

Superseded figures are in [`fig/`](fig/): the two-layer key, its pipeline and lifecycle, the bandwidth and layer
comparisons, the EIP-8450-era roadmap, and a 4 s lean-consensus slot.

Two predecessors of the current registration and deposit design are described where they're replaced, in
[`../registration-and-deposits.md`](../registration-and-deposits.md#predecessors): unsigned deposits with an EIP-8205
preregistration, and the original EIP-8394.
