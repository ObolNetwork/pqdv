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

**Latency, not bandwidth, sets the pace at real cluster RTTs.**
- Each batch of 128 chains needs ~200 MPC rounds, so a ceremony costs about 100–120 round trips per wave of batches in
  flight.
- Raising the batches in flight from 24 to 96 cut a 1,024-leaf DKG at 140 ms from 308 s to 86 s, for ~0.8 GB more RAM
  per operator.
- Signing took 30–50 ms on a fast link and about two round trips plus an acknowledgement at higher RTTs (346 ms at
  140 ms RTT).

![3-year key time by link](fig/dkg-heat-link.svg)

![3 years of keys per node](fig/dkg-heat-keys.svg)

The two heatmaps project these runs to a 3-year key. Time is the slowest of three parts, each calibrated on the runs
above:
- compute;
- upload, from the bytes per leaf;
- round trips, from the round trips per wave.

The compute figure comes from three operators sharing one host, so the projection is pessimistic wherever compute is
the limit.

## Caveats

- **2-of-3 only.** 3-of-4, 5-of-7 and 5-of-6 need the MPC to run on a different sharing from signing, which the code
  doesn't do yet. Their DKG key falls to `floor((n-1)/2)` compromised operators (see
  [dv-architecture](dv-architecture.md)).
- **No resume.** A failed ceremony restarts from the beginning. Building a key as smaller ceremonies, each restartable
  on its own, would bound the loss.
- **The vote isn't on a true broadcast.** The unanimous vote at the end of a ceremony runs over point-to-point
  channels.
- **The proofs cover the two-layer protocol.** Han's Lean proofs model it, not this single-tree port.
