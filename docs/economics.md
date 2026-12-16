# Is a post-quantum DV economic?

> **Dated analysis (early December 2026).** The rows compare two-layer keys and fixed per-slot leaves at the earlier
> 64-chain parameters. The spec has since chosen single-layer keys with signer-chosen leaves and pruned keys, the
> "single layer, leaves per duty" shape. At 160-bit, DKG traffic is 1.42 MB per leaf per operator at 3-of-4 (about
> 1.28× the figures here). See [`pq-fork.md`](pq-fork.md).

[README §7](../README.md#ethereums-choices-set-the-cost-of-dvt-key-generation) shows which Ethereum choices keep
DKG-based DVs technically viable. This page asks whether they stay **economic**: does the extra bandwidth and hosting
eat the margin, for an operator running delegated stake and for someone running their own stake?

Every row number below refers to the README's detailed table. Rows differ by finality-vote interval: once per 6.4-minute
epoch, as in today's consensus and PQ-Gasper, or every 12 s, as in decoupled consensus as specified. They also differ
by how the key spends its leaves.

## Assumptions

- **ETH at $1,700** and ~2.5% staking rewards, so 2048 ETH earns 51.2 ETH, or $87,000 a year.
- **3-of-4 clusters.** Each operator's node sends 40–80 GB of MPC traffic per bottom tree. The trees needed per key
  per year are 1.26 (rows 1 and 3), 40 (rows 2 and 4, 12 s finality), 7.5 (row 5) and 322 (row 6).
- **The VRF tree is built in the clear** from a seed every operator holds. It only feeds RANDAO reveals.
- **Ingress is free** at clouds and VPS providers, so only egress costs money. MPC traffic is symmetric.
- **Hosting a node to the EIP-7870 attester spec** (8 cores / 16 threads, 64 GB RAM, 4 TB NVMe) costs:
  - **big cloud:** ~$700 a month, ~$8,400 a year. That's an 8 vCPU / 64 GiB instance plus 4 TB of SSD. Egress is
    tiered: $0.09/GB for the first 10 TB a month, falling to ~$0.05/GB.
  - **metered VPS or dedicated server:** ~$150 a month, ~$1,800 a year, with egress at ~$0.01/GB (DigitalOcean,
    Vultr, Linode).
  - **dedicated server with included traffic:** ~$150 a month, with 20 TB a month included and ~€1/TB after that
    (Hetzner EU). The node's own consensus traffic takes ~5 TB of that.
- Prices are approximate list prices from December 2026. Hosting costs don't move with the ETH price, so every
  percentage doubles if ETH halves.

## Delegated stake: a 150-key node

A DV cluster's operators share a fee of about 1–2% of rewards, and 2% is about the most the market bears. Split four
ways, each operator earns 0.25–0.5% of the rewards on the stake its cluster runs.
- Per 2048-ETH key that's $218–435 a year.
- For a 150-key, enterprise-capable node it's **$32,600–65,300 a year**.

Each cell is the node's total cost a year, hosting plus MPC egress, and its share of that revenue in brackets.

The MPC traffic in this table spans the earlier formula's range for 3-of-4. Our measured model puts it at about 84% of
each range's upper end, so read the egress part of each range near its top.

| row | consensus and leaf layout | average upload | big cloud | metered VPS | included-traffic dedicated | verdict |
|---|---|---|---|---|---|---|
| — | **no PQ MPC** (today's baseline) | — | $8,400 (13–26%) | $1,800 (3–6%) | $1,800 (3–6%) | cloud is already marginal |
| 1 | **two layers, leaves per duty, finality every 6.4 min** | 2–4 Mbps | $9,100–9,800 (14–30%) | $1,900–2,000 (3–6%) | $1,800 (3–6%) | ✅ MPC adds 0–4 points |
| 2 | **two layers, leaves per duty, finality every 12 s** | 61–122 Mbps | $29,000–50,000 (45–153%) | $4,200–6,600 (6–20%) | $1,900–2,100 (3–6%) | ⚠️ dedicated or VPS only; ❌ on cloud |
| 3 | single layer, leaves per duty, re-keyed quarterly, finality every 6.4 min | as row 1 | as row 1, plus a one-off 1.9–3.8 TB to build the first quarter | as row 1 | as row 1 | ⚠️ as row 1, plus a key change per key per quarter |
| 4 | single layer, leaves per duty, re-keyed quarterly, finality every 12 s | as row 2 | as row 2, plus a one-off 60–120 TB (~$5,000–10,000 of cloud egress) | as row 2, plus $600–1,200 one-off | as row 2 | ⚠️ needs gigabit links to onboard 150 keys in under two weeks |
| 5 | two layers, six fixed leaves per epoch, finality every 6.4 min | 11–23 Mbps | $12,500–16,500 (19–51%) | $2,300–2,700 (3–8%) | $1,800 (3–6%) | ✅ on VPS; ❌ on cloud |
| 6 | two layers, **8 fixed leaves per slot** (`pq` branch until December 2026) | **490–980 Mbps** | $152,000–248,000 (**232–761%**) | $21,000–40,000 (32–124%) | $3,700–5,800 (6–18%), but it fills a 1 Gbps port | ❌ loss-making on cloud and metered VPS; ~75–150 keys per gigabit at best |
| 7 | single layer, leaves fixed per slot | ~row 6, all built up front | — | — | — | ❌ the key expires once its pre-built leaves run out; staying live needs a PQ-signed rotation and a constant keygen treadmill |

**What this shows:**
- **Margins are thin already.** At these fees, cloud hosting is 13–26% of an operator's revenue even before PQ, so
  DV operators run on VPS or dedicated servers.
- **Row 1 costs almost nothing beyond today's hosting.** Delegated DVT stays as economic as it is now. Row 5 is fine on
  a VPS.
- **12 s finality (row 2) costs up to a fifth of revenue on a VPS** and is loss-making in the cloud. Dedicated servers with included
  traffic absorb it, if their uplink carries 61–122 Mbps.
- **Row 6 makes an operator pay more than it earns** on cloud or metered VPS. On dedicated hardware, bandwidth rather
  than price becomes the limit: about one gigabit port per 75–150 keys.
- **Fixed hosting already needs scale.** Below ~40–80 keys (VPS) or ~190–390 keys (cloud) per node, hosting alone is
  over 10% of an operator's revenue. Any layout that caps keys per node (row 6: ~2 keys on a standard 25 Mbps uplink)
  rules out delegated DVT on standard hardware.

### A bigger maximum balance under PQ-DC

PQ-Gasper is very unlikely to change the 2048-ETH maximum effective balance. PQ-DC may be less constrained, and could
raise it towards 2²⁰ ETH (~1M).
- **One key per node.** With keys that size, a node running ~307,000 ETH needs one key, not 150.
- **The bandwidth becomes negligible.** At 12 s finality that's ~0.4–0.8 Mbps of MPC upload, a few hundred dollars a
  year of egress even in the cloud.
- **The economics hold.** The operator's revenue on that stake is unchanged, so row 2 goes from 6–20% of revenue on a
  VPS to about the no-PQ baseline.
- **Faster finality stays affordable.** A larger maximum balance is the main lever that keeps it affordable for
  delegated DVs.

## How long key generation takes

**Working assumption (December 2026).** PQ-Gasper ships with single-layer keys and lasts under ~2 years. Decoupled
consensus then makes re-keying cheap.
- A DV builds each key for its lifetime up front, pruned to the leaves it will use.
- We plan for **3 years of keys with leaves allocated per duty**: ~248,000 one-time keys, about 3.8 bottom trees'
  worth.
- With the single-layer parameters the spec adopted in December 2026 (64 chains per one-time key), our traffic model
  gives 72.6 GB per 65,536 one-time keys for 3-of-4. That's **~275 GB of MPC traffic per key per operator** at the earlier leanXMSS parameters; at 144-bit security
(1.28 MB per leaf, measured) it is ~335 GB, and at 160-bit (1.42 MB per leaf, measured) about 372 GB.
  - The model matches our measured runs to 0.2–0.3% at 2-of-3 and 3-of-4 ([dkg-bench](dkg-bench.md)).
  - It replaces an earlier formula that was exact only for n = 2t − 1 clusters and gave a 43–87 GB range for 3-of-4.
  - 5-of-7 is ~1.08× 3-of-4.

Key generation is roughly upload-bound up to ~500 Mbps, so the time is that traffic divided by the upload available for
the MPC. At 1 Gbps and above, round trips and compute start to matter ([dkg-bench](dkg-bench.md)):

![How long a DV takes to make 3 years of keys](fig/keygen-time.svg)

| keys per node (data each operator sends) | 10 Mbps | 25 Mbps | 100 Mbps | 500 Mbps | 1 Gbps |
|---|---|---|---|---|---|
| 1 (0.27 TB) | 3 d | 24 h | 6 h | 1 h | 37 min |
| 10 (2.7 TB) | 25 d | 10 d | 3 d | 12 h | 6 h |
| 50 (14 TB) | 4 mo | 51 d | 13 d | 3 d | 31 h |
| 100 (27 TB) | 8 mo | 3 mo | 25 d | 5 d | 3 d |
| 150, Lido-sized (41 TB) | 13 mo | 5 mo | 38 d | 8 d | 4 d |
| 200 (55 TB) | 17 mo | 7 mo | 51 d | 10 d | 5 d |

**What the table shows:**
- **One key is easy on any link.**
- **Enterprise onboarding is tolerable at ~100 Mbps and comfortable at ~500 Mbps.** 150 keys take ~5 weeks at
  100 Mbps and about 8 days at 500 Mbps. Either fits the ~2–9 months between the registration contract going live
  and the consensus layer reading registrations.
- **The bandwidth only has to be temporary.** Onboarding happens once, so the links can be rented for it.
- **Pruning matters as much as layer count.** A two-layer key with an unpruned top tree costs about two trees to
  register, roughly half a 3-year single-layer key. With a pruned top it's about 1/64 of a tree.

**Upload budget at runtime, for context.**
- **EIP-7870's attester spec** is 50 Mbps down and 25 Mbps up, and ethPandaOps found ~15 Mbps up to be the minimum
  that works. A local block builder is 100 Mbps down and 50 Mbps up.
- **Enterprise nodes are supernodes.** A node running validators with ≥ 4,096 ETH must custody all data columns.
  - Steady-state upload is informally estimated in the single-digit Mbps.
  - It bursts when proposing: one early test saw ~32 MB per proposal.
- **With single-layer keys, this keygen happens before runtime, during onboarding.** So it doesn't compete with that
  budget, and it can run on a separate machine (for example, the one running the BLS signer during the transition)
  or over bandwidth rented for the purpose.
- **With two-layer keys,** bottom trees are built in the background and do share the node's upload.

## Operator changes under single-layer PQ-Gasper

A single-layer key can't be reshared cheaply, so changing a cluster's operators means a new key, which means a new
validator:
1. **Generate the new key** by DKG among the new operator set: ~275 GB per key per operator (above).
2. **Deposit 32 ETH** to a new validator and wait out the activation queue.
3. **Consolidate the old validator's remaining ~2,016 ETH** into the new one. The old validator stops earning for
   about 27 hours (256 epochs) before its balance moves across.

Costs per 2048-ETH key, at ~2.5% rewards and $1,700/ETH:

| | cost |
|---|---|
| 2,016 ETH not earning for ~27 h | ~0.16 ETH (~$270) |
| 32 ETH not earning in the activation queue: 7 / 30 / 45 days | ~0.015 / 0.066 / 0.10 ETH (~$25 / $110 / $170) |
| MPC egress for the new key: metered VPS / big cloud | ~$1.6–3.3 / ~$15–30 |
| **total** | **~0.17–0.26 ETH (~$300–450)**, mostly forgone rewards |

For a whole deployment the costs add up:

| | 1 key | 150 keys (Lido-sized) |
|---|---|---|
| onboarding: MPC data each operator sends | 0.16–0.33 TB | 25–49 TB |
| onboarding egress: metered VPS / big cloud | ~$1.6–3.3 / ~$15–30 | ~$250–500 / ~$2,200–4,400 |
| one operator change: forgone rewards (stake owner) | ~0.17–0.26 ETH (~$300–450) | ~26–38 ETH (~$44,000–66,000) |
| one operator change: egress (operators), metered VPS / big cloud | ~$1.6–3.3 / ~$15–30 | ~$250–500 / ~$2,200–4,400 |
| cluster fee for comparison: 2% of rewards, per year | ~1 ETH (~$1,700) | ~154 ETH (~$260,000) |

**Who pays:**
- The stake owner bears the forgone rewards; the operators bear the egress.
- In context: a cluster's fee at 2% of rewards is ~1 ETH a year per 2048-ETH key. So one operator change costs about
  a fifth of a year's cluster fee for that key.
- **Under PQ-DC,** if rotation is cheap, an operator change becomes a DKG plus a key rotation, with no queue or
  consolidation.

## Own stake: four nodes you run yourself

This uses [validatorcosts.kyne.eu](https://validatorcosts.kyne.eu/)'s rule of thumb: if running your own nodes costs
more than ~10% of your rewards, delegating is the better deal.
- **Four home nodes**, using the site's defaults (a $1,000 machine over 4 years, 30 W at $0.18/kWh, $10 a month of
  internet, half an hour a month at $20/h): ~$540 per node, **~$2,150 a year** for the cluster.
- **Below 10% of rewards** from about **500 ETH** at $1,700. That's one 0x02 key.

| row | what the PQ choice adds for one key | stake needed to stay under 10% |
|---|---|---|
| 1, two layers, leaves per duty, 6.4 min finality | nothing you'd notice: ~25 kbps of upload | ~500 ETH |
| 2, two layers, leaves per duty, 12 s finality | ~0.4–0.8 Mbps of upload | ~500 ETH |
| 3 and 4, single layer, leaves per duty | as rows 1 and 2, plus a first quarter built up front: 13–25 GB (6.4 min) or 0.4–0.8 TB (12 s) per node, days on a home line | ~500 ETH |
| 5, two layers, six fixed leaves per epoch | ~0.15 Mbps of upload | ~500 ETH |
| 6, two layers, 8 fixed leaves per slot | 3.3–6.5 Mbps of continuous upload per node. Fine on fibre, tight on cable or DSL. If the nodes are in the cloud, +$4,600–9,300 a year of egress | ~500 ETH at home; ~1,600–2,700 ETH in the cloud |
| 7, single layer, leaves fixed per slot | every leaf built before the key registers; it expires when they run out, so it needs a rotation | — |

Home internet is rarely metered, so the PQ choice mostly decides whether your upload keeps up. It doesn't change the
bill until the nodes move to a cloud. Hardware to the attester spec costs more than the site's $1,000 default, which
raises the ~500 ETH line for every row equally.

## Issuance cuts make all of this worse

There have been proposals to cut issuance to zero.
- **Every figure above scales with rewards.** Operator revenue and the solo 10% line both come from the ~2.5% rewards.
  Hosting, bandwidth and time don't shrink with them.
- **At zero issuance**, rewards fall to priority fees and MEV alone. Almost every way of staking stops covering its
  costs: solo, DVs, and independent operators. What's left is delegating to large, centralised operators that can
  run on scale and other revenue.
- **That locks in what [nakamoto.kyne.eu](https://nakamoto.kyne.eu/) already shows.** Eight operators run half of
  all stake, down from 16 in early 2024. It amounts to accepting centralised control of the chain.
- **Further reading:** how the shape of the issuance curve pushes out small, uncorrelated stakers is in
  [ethereum-issuance](https://github.com/OisinKyne/ethereum-issuance).

## Sources

- Supernode and bandwidth context:
  - [ethPandaOps: Fusaka bandwidth estimation](https://ethpandaops.io/posts/fusaka-bandwidth-estimation/)
  - [ethereum.org: PeerDAS](https://ethereum.org/roadmap/fusaka/peerdas/)
  - [Sigma Prime: distributed blob building](https://blog.sigmaprime.io/peerdas-distributed-blob-building.html)

- Egress prices:
  - [getdeploying: data egress across 34 providers](https://getdeploying.com/reference/data-egress)
  - [egresscost.com](https://egresscost.com/)
  - [Big Iron: cloud egress vs Hetzner](https://www.bigiron.cc/guides/cloud-egress-pricing-math-2026-aws-gcp-azure-vs-hetzner)
  - [CloudBlast: VPS providers 2026](https://cloudblast.io/article/best-vps-hosting-providers-2026)
- Hardware spec: [EIP-7870](https://eips.ethereum.org/EIPS/eip-7870).
- Solo cost defaults: [validatorcosts.kyne.eu](https://validatorcosts.kyne.eu/)
  ([source](https://github.com/KyneSoftware/validator-costs)).
- MPC traffic: [threshold-lean-xmss](https://github.com/han0110/threshold-lean-xmss).
