# Costs: key generation, storage and memory

*January 2027, at 160-bit leanXMSS. Figures are per validator key, per operator, from
[tlxmss](https://github.com/ObolNetwork/tlxmss) as it stands. Where we haven't measured something, we say so.*

A DV's costs are in key generation. Signing is cheap: no secret is hashed at signing time
([`dv-architecture.md`](dv-architecture.md)). Without a trusted dealer, every hash chain behind a key has to be
computed on secret data inside MPC. There's no shortcut: hashing secrets in the clear provably leaks enough for a
minority to forge ([`prawns.md`](prawns.md#5-kondikumar-why-the-hashing-must-be-inside-mpc)).

## Key generation

**Measured at 3-of-4: 1.42 MB of traffic per leaf per operator.** Cost is linear in the leaves, wherever they sit in
the tree, so a key's cost is its layout's leaf count times 1.42 MB:

| Key (`orbit-v0`) | Leaves | Traffic per operator | Public cache (4,820 B per leaf) |
|---|---:|---:|---:|
| 8 weeks, mainnet-class | 25,972 | ~37 GB | 125 MB |
| 8 weeks, mainnet-class, `--minimal` | 13,372 | ~19 GB | 64 MB |
| 8 weeks, devnet | 31,360 | ~45 GB | 151 MB |
| 1 year, mainnet-class | 169,304 | ~242 GB | 816 MB |
| 1 year, mainnet-class, `--minimal` | 87,123 | ~124 GB | 420 MB |
| 3 years, mainnet-class | 507,878 | ~725 GB | 2.45 GB |
| 3 years, mainnet-class, `--minimal` | 261,334 | ~373 GB | 1.26 GB |

**What's in a key.** The one-off leaves, one attestation leaf per epoch, the proposer (block and envelope) and
preferences classes, and one PTC leaf per epoch. The attestation and PTC windows dominate: on a mainnet-class key the
proposer and preferences classes are under 3% each. Mainnet-class keys (pre-defined networks) size those classes for
twice the expected proposals of an 8,192 ETH validator on 35M ETH; devnet keys (custom networks) get larger classes,
because small networks propose far more often. `--minimal` leaves out the PTC window, which earns no rewards in Izar,
and roughly halves a key. Izar has no key rotation, so charon's default lifetime is 3 years; cost is linear in it.

Time is set by upload, unless round trips are slow. A full 3-year key's upload alone takes at least 1.6 hours per
operator at 1 Gbps, and a host run with every operator on one 6-core machine projects about 4.7 hours at 500 Mbps and
35 ms RTT (2.4 hours with `--minimal`). The figure below models the earlier 312,336-leaf key, so scale its times by
the leaf counts above:

![How long a DV takes to make 3 years of keys](fig/keygen-time.svg)

- **Egress.** At marginal rates of ~$0.01/GB on a metered VPS and ~$0.09/GB at a big cloud provider, a full 3-year
  key's ~725 GB costs ~$7 or ~$65 per operator (about half with `--minimal`).
- **Round trips.** At real cluster RTTs, round trips rather than bandwidth can set the pace; enough batches in flight
  hide them until compute is the limit (measurements below).
- **A ceremony has a deadline.** Validators that aren't registered by the fork are exited, and a ceremony runs for hours
  ([`pq-fork.md`](pq-fork.md#registration-and-the-fork)).
- **What sets the leaf count** is the fork: how often a validator signs, and how large its stake can be. Izar's
  capped attester set and 8,192 ETH maximum keep it small; faster finality would multiply it
  ([`history/asks-and-cadence-2026-12.md`](history/asks-and-cadence-2026-12.md)).

## Who holds what

```mermaid
flowchart LR
  subgraph op[One operator]
    VC[VC + signer<br/>share, leaf record,<br/>commitments by proof]
    C[charon<br/>public cache on disk,<br/>tree levels in RAM]
  end
  C -- commitment + SSZ proof<br/>per leaf, an epoch ahead --> VC
  VC -- partial signatures --> C
```

| Item | Size per 3-year key | Held by | Where |
|---|---|---|---|
| Secret share | ~0.3 KB | signer | encrypted keystore |
| Leaf records | ~14 KB (2,754 B per partition) | signer | disk, synced before each disclosure; moved between signers as EIP-8559 files |
| One-off ρ, made at key generation (proposed) | 320 B (20 B for each of 16 one-off leaves) | every operator | with the cluster files |
| Commitments a signer has asked for | 20 B each, plus a 660 B proof to check | signer | memory |
| Public cache rows | 4,820 B per leaf (~2.4 GB for a full 3-year key) | charon | **disk**, read per signature |
| Merkle levels of the key's tree | ~12.5 MB (about 2 × 20 B per leaf) | charon | memory today |
| Commitments from the verified scan | ~6.2 MB (20 B per leaf) | charon | memory |
| SSZ tree for serving commitment proofs | ~10 MB (32 B per leaf) | charon | memory today |

A validator client with a signer never needs the cache. It takes each leaf's 20-byte commitment with an SSZ proof
against a root that every operator signed at key generation.

**Memory today.** charon keeps about **29 MB per loaded key**: the tree levels, the commitments and the proof tree.
That's about 2.9 GB for 100 keys. Only keys with live validators need to be loaded.

**The access pattern is sequential and known ahead.** Attestation leaves are indexed by epoch, so a key moves through
its cache in order, one 4.8 KB record per epoch, and the leaf for epoch E + 1 is fixed during E. A read-ahead an epoch
early hides storage latency, which makes a networked volume workable. The cache is public and authenticated, so a
misbehaving store can only cost liveness.

**Planned:**

| Change | Effect | Status |
|---|---|---|
| Read-ahead of the next epoch's records | hides disk or network latency | planned, small |
| Tree levels and the SSZ proof tree on disk, memory-mapped | RAM per key from ~29 MB to ~6 MB, or KBs with the commitments on disk too | planned |
| Derived levels cached under a digest of their inputs | a restart skips the full scan and tree rebuild | planned |
| Pruning records behind the current epoch | the cache shrinks over the key's life | planned |
| Shorter key lifetimes for small validators | cache and key generation scale with lifetime | available: lifetime is a layout parameter |
| Cache replication between a cluster's peers | a lost disk or a new machine fetches leaf ranges from each peer in parallel, each checked against the cache's SSZ root | proposed |

## Measurements

The runs below are from early December 2026, mostly at the parameters of the time: 64 chains and 1,556 B signatures
(the 3-of-4 runs at 1,110,804 B per leaf). Per-leaf traffic grew with the parameters: 1.28 MB at 144-bit (72 chains)
and **1.42 MB at 160-bit** (80 chains), re-measured at 3-of-4. Scale the traffic and upload-bound times below by about
1.28 to 160-bit. The ratios, scaling and latency behaviour carry over. Raw data is in
[`data/dkg-bench`](../data/dkg-bench).

We ported han0110/threshold-lean-xmss to single-layer leanXMSS: [tlxmss](https://github.com/ObolNetwork/tlxmss), an
experimental open-source library. These are numbers from one machine, not a product benchmark.

### What ran

- **2-of-3, 3-of-5 and 3-of-4 clusters with no dealer** (3-of-4 since 12-07: see [3-of-4](#3-of-4)):
  - key generation is an MPC with only symmetric primitives (CDI05 replicated sharing plus a Keccak circuit);
  - the Goyal–Song check aborts if an operator cheats;
  - signing uses the PRAWNS threshold PRF in two rounds, with no MPC.
- **Pruned keys:** a key covers a power-of-two prefix of leaves, from leaf 0. Everything outside the prefix is a
  public surrogate node.
- **Signatures any client accepts:** every signature passes leanVM's `lean_xmss::verify` and py-lean-pq's
  `xmss_verify` unmodified. Signing a second message at a used leaf is refused.
- **A shared VRF:** the operators draw a VRF seed together. They all know it, no single operator chooses it, and its
  tree needs no MPC. Its root is checked with py-lean-pq.
- **A pre-registration demo:**
  - a DKG, then the proof of possession at leaf 0, the preregistration (then EIP-8205) at leaf 1 and pre-signed exits
    at the leaves after it;
  - the preregistration signs over the cluster's VRF root;
  - the proof-of-possession and exit messages are provisional, because the spec doesn't define them yet.

### Method

[`data/dkg-bench`](../data/dkg-bench) has every run as CSV. Each run:
- starts 3 operators on one host (12 vCPUs, 31 GB);
- runs one DKG;
- signs 4–16 messages at spread-out leaves;
- verifies them.

Bandwidth and latency are emulated in the transport. Each operator gets one upload cap shared by its peers, plus half
the RTT of delay on each frame. At 100 Mbps, a 1,024-leaf DKG took 73.1 s, against 72.4 s predicted from the bytes it
sent.

### Results

![DKG cost against key size](fig/dkg-scaling.svg)

- **Cost is linear in the leaves:**
  - 883 KB sent per leaf per operator;
  - 8.8 ms of compute per leaf with three operators sharing the host;
  - under 2 GB of RAM, even for the largest key.
- **A ~3-year key** (262,144 leaves):
  - built in 38.5 min, sending 231.5 GB per operator;
  - each operator then stores a 781 MB public cache and a 178 B secret;
  - all 16 test signatures verified.
- **The traffic matches pqdv's formula:** 57.88 GB measured per 65,536 leaves, against 57.8 GB modelled.

![DKG time against RTT](fig/dkg-latency.svg)

**At real cluster RTTs, round trips set the pace, not bandwidth.**
- Each batch of 128 chains needs ~200 MPC rounds. A ceremony therefore costs about 110 round trips per wave of batches
  in flight.
- Signing took 30–50 ms on a fast link. At higher RTTs it takes about two round trips plus an acknowledgement: 346 ms
  at 140 ms RTT, 260 ms at 35 ms.

**Real RTTs are lower than the 140 ms we first assumed.** Obol's monitoring, over 24 hours in December 2026, shows:

| clusters | median peer RTT |
|---|---|
| most large 6–7-operator mainnet clusters | 14–38 ms |
| two other large clusters | 59–66 ms |
| a co-located 6-operator cluster | 2.9 ms |
| a few small clusters | over 130 ms |

![DKG time against batches in flight](fig/dkg-inflight.svg)

**More batches in flight hide the round trips until compute is the limit.**
- At 35 ms, raising the batches in flight from 24 to 144 cut a 4,096-leaf DKG from 309 s to 68 s.
- At 15 ms, 144 in flight reached 47 s, close to this host's compute floor of 38 s.
- Each batch in flight costs ~14 MB of RAM per operator, 2.3 GB at 144.
- Compute and round trips overlap only partly. Their quadrature sum, √(compute² + latency²), fits every run within
  ~10%, except two compute-bound runs slowed by another job on the host.

![3-year key time by link](fig/dkg-heat-link.svg)

![3 years of keys per node](fig/dkg-heat-keys.svg)

**The heatmaps project these runs to a 3-year key** with 144 batches in flight. Time is the larger of two terms:
- upload, from the measured bytes per leaf;
- the quadrature sum of compute and round trips.

The bottom row of the first heatmap uses Han's 2-of-3 runs on one 8-vCPU machine per operator, about 3.5× our
per-leaf compute.

**Upload sets a hard floor.** At 1.42 MB per leaf per operator, a full 3-year mainnet-class key (507,878 leaves,
~725 GB) needs at least ~1.6 hours of upload at 1 Gbps, and a `--minimal` one (~373 GB) ~50 minutes; at 100 Mbps,
ten times that. Earlier projections of "under an hour" for a 3-year key fell below this floor and are withdrawn. With
enough RAM for more batches in flight, a well-connected ceremony approaches the upload floor; round trips and compute
add to it otherwise.

### 3-of-4

3-of-4 is the BFT shape charon runs, and the first one where n ≠ 2t − 1.
- **Two sharings.** Signing keeps its 3-of-4 replicated sharing: six two-member terms, each held by two operators.
  The MPC needs a sharing that can multiply, so it runs on a second one with privacy 1: four one-member terms, each
  held by three operators.
- **The conversion.**
  - For every signing term and hash input, both holders compute the term's PRF output locally.
  - They split it across the MPC terms with a fresh mask, and one of them sends a 16 B correction to the operator who
    lacks it.
  - The correction joins the existing cheating check, so a holder that feeds the MPC a value inconsistent with its
    co-holder makes every honest operator abort before anything is opened.
  - The MPC-only keys are erased after the final vote.
- **The cheating check carries over.** The Goyal–Song batch check holds at four operators with privacy 1 because
  products of degree-1 shares have degree 2 ≤ n − 1. This is argued, not formally proven.
- **Tested.**
  - All four 3-member quorums sign every tested leaf with byte-identical signatures that leanVM accepts.
  - Each operator in turn was made to cheat in the conversion, and every honest operator aborted.

| leaves | sent per leaf per operator | peak RAM per operator | wall time (shared host) |
|---|---|---|---|
| 1,024 | 1,110,804 B (mean) | 0.82–0.91 GB | 24.9 s |
| 4,096 | 1,110,804 B (mean) | 0.90–1.04 GB | 89.4 s |

That is 1.26× 2-of-3 and within 0.24% of our traffic model (1,108,206 B), so a ~3-year 3-of-4 key sends ~275 GB per
operator. The model replaces pqdv's earlier formula, which was exact only for n = 2t − 1 and understated 3-of-4 at its
low end. Data: [`data/dkg-bench/3of4.csv`](../data/dkg-bench/3of4.csv).

### Signing in a slot

**Status (January 2027).** charon's duty path runs with leanXMSS on its `oisin/pqdv` branch.
- QBFT decides (signing root, leaf), each node's round-1 share rides on its COMMIT, and one round-2 exchange produces
  a standard 2,264 B signature.
- Tested at 2-of-3 and 3-of-4, with:
  - crash tests (any one node down);
  - Byzantine tests (equivocating leaders, bad shares, round changes);
  - checks that no round-1 share leaves before the value is locked, and that no leaf signs twice.
- charon's readiness test runs a 3-of-4 cluster over full epochs with a restart and an offline node, with mock PQ
  validator clients or real ones (`silver-vc --distributed`, embedded or keyless with DVTEE), for attestations and
  PTC votes.
- On local devnets against real beacon nodes, every DV attestation was included, and the combined attestation reached
  the beacon node about 0.2 s into the slot at the median, about 2.8 s before the 3 s due time.
- None of it runs on a public chain yet.

**Measured:**

| What | Number | How |
|---|---|---|
| VC request → combined signature | ~110 ms (p50) | charon readiness test, 3-of-4, 32 validators, 8 s slots, one 12-core host |
| Combined signature, from slot start | 2.11 s p50, 3.22 s max, against a 4.4 s deadline | same, with a mid-duty restart and an offline node |
| VC round 2 for one quorum, with the durable leaf record | 18 ms p50, 46 ms p95 | tlxmss `signing_step_timings`, AMD Ryzen 5 3600 shared with other jobs |
| charon combine from public data | 9 ms p50, 37 ms p95 | same |
| Verify | 28 µs | same |
| Each further quorum the VC signs for, at the same leaf | 0.15 ms p50 | tlxmss, same host, 12-29: no second leaf-record write |
| Combined signature from slot start, 12 s slots | 3.10 s p50, 4.26 s max, against 6.6 s | charon readiness test on the same CPU, 12-29 |
| The same with real Silver VCs on all 4 nodes, 8 s slots | 835 ms p50, 3.20 s max | 12-29. Silver signs when the block arrives, not at the due time |

**Against BLS on the same CPU: about 30 ms more on the hot path, against seconds of slack.**
- Once the validator client has the data, a PQ DV attestation takes about 53 ms at 35 ms RTT, against 22 ms for a
  BLS DV and 0.4 ms for a solo BLS validator. At 140 ms RTT it's 105 ms against 74 ms.
- The difference is the VC's round 2, which includes the randomizer search and the durable leaf record write, and
  charon's combine. The network hop is the same, and a 2,264 B partial adds under 0.2 ms at 100 Mbps.
- Verification is lighter for PQ: 0.04 ms for a leanXMSS signature against 1.16 ms for BLS, and charon checks no
  signature per partial. That doesn't make the PQ path faster overall, because signing and combining cost more.

![An attestation's hot path: solo BLS, a BLS DV and a PQ DV](fig/hot-path-pq-vs-bls.svg)

| Step | BLS | PQ (PRAWNS) | Source |
|---|---|---|---|
| VC signs | 0.41 ms | 24.3 ms first quorum (randomizer search and durable leaf record), +0.15 ms per further quorum | BLS: charon `tbls` (herumi) Go benchmark; PQ: tlxmss `signing_step_timings`. Both 12-29, AMD Ryzen 5 3600 shared with other jobs, medians of 3 runs |
| charon checks the VC's partial | 1.13 ms (BLS verify) | format checks only | charon `validatorapi` and `parsigex` |
| One network hop | RTT / 2, +0.008 ms to serialise 96 B | RTT / 2, +0.18 ms to serialise 2,264 B | derived, at 100 Mbps |
| charon verifies peers' partials and aggregates | 1.13 + 0.35 + 1.16 ms (peer partial, threshold aggregate, verify the aggregate) | 10.5 ms combine + 0.042 ms verify | same benchmarks |
| QBFT agreement | the same | the same, plus round-1 shares on COMMIT: about 146 B per DV (key, 3 × 20 B shares), ~4.5 KB a COMMIT for 31 DVs a slot | derived from charon's message format |

Quieter runs of the same tlxmss timing gave 16–18 ms for round 2 and 8–9 ms for the combine (the rows above), so these
figures are on the slow side.

The figure below is older and wider in scope: from the due time it also counts the BN fetch and QBFT's three hops,
which under Gloas timing finish before the VC asks at 3 s.

![A DV attestation after its due time](fig/attestation-timing.svg)

**Modelled against BLS.** The BLS column is measured on a 4-of-6 cluster on Sepolia (co-located, 2.6 ms RTT). The
other columns are modelled at 35 ms, typical for large mainnet clusters, and at 140 ms, the slow tail. The PQ columns
use the spike's QBFT and signing times at the parameters of early December (3-of-4, emulated links; 1,556 B
signatures, a little cheaper than today's).

| median RTT between operators | BLS (modelled) | PQ, two rounds after agreement | PQ, round 1 on QBFT COMMIT |
|---|---|---|---|
| 35 ms | ~94 ms | ~160 ms | ~143 ms |
| 140 ms | ~304 ms | ~423 ms | ~353 ms |

**Is it worrying? No.**
- **The window.** At Izar's Gloas timing, attestations are due at 25% of the slot (3 s at 12 s slots), and charon
  publishes until 55% (6.6 s). Izar has no aggregation: the next proposer includes `SingleAttestation`s directly.
- **The duty after its due time.** With Gloas timing, charon decides before the validator client asks at 3 s, and ρ
  is ready with the decision. What follows the request is:
  - the VC's round 2: about 25 ms for the first quorum and 0.15 ms for each further one;
  - one network hop (about 70 ms at 140 ms RTT);
  - charon's combine (about 9 ms).

  That's about 0.1 s, a few percent of the window (derived from the measured rows above).
- **PQ signing costs about one network hop over BLS.** BLS needs one partial-signature exchange after agreement, and
  so does PRAWNS once round 1 rides on the QBFT COMMIT, plus tens of ms of compute.
- **The tail is QBFT's, not the signature's.** If QBFT's first round times out, the duty decides about a second later,
  for BLS and PQ alike.
- **Load is bounded.** Izar caps the attesting set at 6,144 validators an epoch, about 192 attestations a slot across
  the whole network, and a validator signs at most once an epoch. A node with 1,000 validators signs about 31 a slot:
  about 0.8 s of VC CPU and 0.3 s of charon CPU per 12 s slot, spread over cores (derived).
- **Not yet measured:**
  - multiple hosts and real links;
  - a real beacon node;
  - mainnet-sized keys loaded in charon;
  - proposals (block plus payload envelope, both on the hot path).

### Caveats

- **Cluster shapes.** Supported, next and refused shapes, with their Byzantine and offline tolerances, are in
  [`dv-architecture.md`](dv-architecture.md#cluster-shapes-and-security).
- **No resume.** A failed ceremony restarts from the beginning. Building a key as smaller ceremonies, each restartable
  on its own, would bound the loss.
- **The vote isn't on a true broadcast.** The unanimous vote at the end of a ceremony runs over point-to-point
  channels.
- **The proofs cover the two-layer protocol.** Han's Lean proofs model it, not this single-tree port.
