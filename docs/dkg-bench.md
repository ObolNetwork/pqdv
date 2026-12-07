# A dealerless threshold leanXMSS DKG, measured (early results, December 2026)

We ported han0110/threshold-lean-xmss to the single-layer leanXMSS of the consensus-specs `pq` branch: one tree of height
32, 64 chains, 1,556 B signatures. Then we measured its DKG. The port isn't published yet. These are early numbers
from one machine, to calibrate the cost model in [economics](economics.md) and [dv-architecture](dv-architecture.md).
They aren't a product benchmark.

## What runs

- **A 2-of-3 cluster with no dealer:**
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
  - a DKG, then the proof of possession at leaf 0, the preregistration at leaf 1 and pre-signed exits at the leaves
    after it;
  - the preregistration signs over the cluster's VRF root;
  - the proof-of-possession and exit messages are provisional, because the spec doesn't define them yet.

## Method

[`data/dkg-bench`](../data/dkg-bench) has every run as CSV. Each run:
- starts 3 operators on one host (12 vCPUs, 31 GB);
- runs one DKG;
- signs 4–16 messages at spread-out leaves;
- verifies them.

Bandwidth and latency are emulated in the transport. Each operator gets one upload cap shared by its peers, plus half
the RTT of delay on each frame. At 100 Mbps, a 1,024-leaf DKG took 73.1 s, against 72.4 s predicted from the bytes it
sent.

## Results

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

**On dedicated hardware with good links, a 3-year key takes under an hour:**
- ~31 min at 1 Gbps and 3–15 ms RTT, where upload is the floor;
- ~1 h at 35 ms.

With more RAM, more batches in flight would bring the 35 ms case toward the upload floor. 150 such keys take ~6 days
at 1 Gbps, against ~32 days at 100 Mbps.

## Caveats

- **2-of-3 only.** 3-of-4, 5-of-7 and 5-of-6 need the MPC to run on a different sharing from signing, which the code
  doesn't do yet. A PQ threshold key in those shapes can be forged by 2 (3-of-4), 3 (5-of-7) or 2 (5-of-6) compromised
  operators, through the DKG's honest-majority bound or through equivocation at one leaf (see
  [dv-architecture](dv-architecture.md)).
- **No resume.** A failed ceremony restarts from the beginning. Building a key as smaller ceremonies, each restartable
  on its own, would bound the loss.
- **The vote isn't on a true broadcast.** The unanimous vote at the end of a ceremony runs over point-to-point
  channels.
- **The proofs cover the two-layer protocol.** Han's Lean proofs model it, not this single-tree port.
