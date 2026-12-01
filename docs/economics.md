# Is a post-quantum DV economic?

[README §7](../README.md#ethereums-choices-set-the-cost-of-dvt-key-generation) shows which Ethereum choices keep
DKG-based DVs technically viable. This page asks whether they stay **economic**: does the extra bandwidth and hosting
eat the margin, for an operator running delegated stake and for someone running their own stake?

Every row number below refers to the README table. **PQ-Gasper** means 12 s slots with one attestation per validator
every 32 slots. **PQ-DC** means decoupled consensus with a finality vote every 12 s.

## Assumptions

- **ETH at $1,700** and ~2.5% staking rewards, so 2048 ETH earns 51.2 ETH, or $87,000 a year.
- **3-of-4 clusters.** Each operator's node sends 40–80 GB of MPC traffic per bottom tree. The trees needed per key
  per year are 1.26 (row 1), 7.5 (row 2), 40 (row 4, PQ-DC) and 322 (row 5).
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

| row | consensus and leaf layout | average upload | big cloud | metered VPS | included-traffic dedicated | verdict |
|---|---|---|---|---|---|---|
| — | **no PQ MPC** (today's baseline) | — | $8,400 (13–26%) | $1,800 (3–6%) | $1,800 (3–6%) | cloud is already marginal |
| 1 | **PQ-Gasper, leaves per duty** | 2–4 Mbps | $9,100–9,800 (14–30%) | $1,900–2,000 (3–6%) | $1,800 (3–6%) | ✅ MPC adds 0–4 points |
| 2 | PQ-Gasper, six fixed leaves per epoch | 11–23 Mbps | $12,500–16,500 (19–51%) | $2,300–2,700 (3–8%) | $1,800 (3–6%) | ✅ on VPS; ❌ on cloud |
| 4 | **PQ-DC**, leaves per duty | 61–122 Mbps | $29,000–50,000 (45–153%) | $4,200–6,600 (6–20%) | $1,900–2,100 (3–6%) | ⚠️ dedicated or VPS only; ❌ on cloud |
| 5 | PQ-Gasper, **8 fixed leaves per slot** (`pq` branch today) | **490–980 Mbps** | $152,000–248,000 (**232–761%**) | $21,000–40,000 (32–124%) | $3,700–5,800 (6–18%), but it fills a 1 Gbps port | ❌ loss-making on cloud and metered VPS; ~75–150 keys per gigabit at best |
| 6 | single layer, leaves fixed per slot | ~row 5, all built up front | — | — | — | ❌ the key expires once its pre-built leaves run out; staying live needs a PQ-signed rotation and a constant keygen treadmill |

**What this shows:**
- **Margins are thin already.** At these fees, cloud hosting is 13–26% of an operator's revenue even before PQ, so
  DV operators run on VPS or dedicated servers.
- **Row 1 costs almost nothing beyond today's hosting.** Delegated DVT stays as economic as it is now. Row 2 is fine on
  a VPS.
- **PQ-DC costs up to a fifth of revenue on a VPS** and is loss-making in the cloud. Dedicated servers with included
  traffic absorb it, if their uplink carries 61–122 Mbps.
- **Row 5 makes an operator pay more than it earns** on cloud or metered VPS. On dedicated hardware, bandwidth rather
  than price becomes the limit: about one gigabit port per 75–150 keys.
- **Fixed hosting already needs scale.** Below ~40–80 keys (VPS) or ~190–390 keys (cloud) per node, hosting alone is
  over 10% of an operator's revenue. Any layout that caps keys per node (row 5: ~2 keys on a standard 25 Mbps uplink)
  rules out delegated DVT on standard hardware.

## Own stake: four nodes you run yourself

This uses [validatorcosts.kyne.eu](https://validatorcosts.kyne.eu/)'s rule of thumb: if running your own nodes costs
more than ~10% of your rewards, delegating is the better deal.
- **Four home nodes**, using the site's defaults (a $1,000 machine over 4 years, 30 W at $0.18/kWh, $10 a month of
  internet, half an hour a month at $20/h): ~$540 per node, **~$2,150 a year** for the cluster.
- **Below 10% of rewards** from about **500 ETH** at $1,700. That's one 0x02 key.

| row | what the PQ choice adds for one key | stake needed to stay under 10% |
|---|---|---|
| 1, PQ-Gasper, leaves per duty | nothing you'd notice: ~25 kbps of upload | ~500 ETH |
| 2, PQ-Gasper, six fixed leaves per epoch | ~0.15 Mbps of upload | ~500 ETH |
| 4, PQ-DC, leaves per duty | ~0.4–0.8 Mbps of upload | ~500 ETH |
| 5, PQ-Gasper, 8 fixed leaves per slot | 3.3–6.5 Mbps of continuous upload per node. Fine on fibre, tight on cable or DSL. If the nodes are in the cloud, +$4,600–9,300 a year of egress | ~500 ETH at home; ~1,600–2,700 ETH in the cloud |
| 6, single layer, leaves fixed per slot | every leaf built before the key registers; it expires when they run out, so it needs a rotation | — |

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

- Egress prices:
  - [getdeploying: data egress across 34 providers](https://getdeploying.com/reference/data-egress)
  - [egresscost.com](https://egresscost.com/)
  - [Big Iron: cloud egress vs Hetzner](https://www.bigiron.cc/guides/cloud-egress-pricing-math-2026-aws-gcp-azure-vs-hetzner)
  - [CloudBlast: VPS providers 2026](https://cloudblast.io/article/best-vps-hosting-providers-2026)
- Hardware spec: [EIP-7870](https://eips.ethereum.org/EIPS/eip-7870).
- Solo cost defaults: [validatorcosts.kyne.eu](https://validatorcosts.kyne.eu/)
  ([source](https://github.com/KyneSoftware/validator-costs)).
- MPC traffic: [threshold-lean-xmss](https://github.com/han0110/threshold-lean-xmss).
