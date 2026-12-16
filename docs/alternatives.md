# Alternatives and building blocks

Design rule: **a helper may cost liveness, never safety.** If it misbehaves, the worst outcome should be a missed
duty or a failed key generation, never a key compromise or a forgeable validator.

## 1. Which helpers fit the rule

| Helper | Sees secrets? | Failure mode | Verdict |
|---|---|---|---|
| Host or CDN for the public combiner table | no (public) | serves bad or no data, so signatures fail to verify | ✓ liveness only. Commit to the table's hash at key generation so tampering is detectable |
| Network relays | no | drops messages | ✓ liveness only |
| Untrusted FHE evaluator (keys threshold-shared in the cluster) | no (ciphertexts only) | wrong output, so the key or table is broken | ✓ liveness only, *if* the FHE decryption key stays with the cluster (§3) |
| PRAWNS dealer | yes (master key) | can forge anything until it erases | ✗ safety |
| Dealer inside a TEE | yes, behind hardware | enclave break or side channel means compromise | ✗ safety rests on hardware; **prototype step only** |
| Third party supplying MPC multiplication triples | yes, in effect: triples plus the values opened during MPC reveal the secrets | can learn every secret | ✗ safety. Nodes must generate their own preprocessing, ideally silently (PRSS/PCG). The 2025 doc in `../doc/` suggests otherwise; that is superseded |
| FHE provider whose own key-management network decrypts | yes, via its key holders | its key holders can decrypt | ✗ safety |

## 2. TEE dealer

- **Fastest path to a working prototype.** One machine generates the key, the shares and the public table, then
  erases. Compute is minutes per validator-year in plaintext.
- **Not a production answer.** Safety would rest on enclave integrity, attestation and erasure.
- **Windows limit the damage.** With two-layer keys (a superseded design; the spec chose single-layer pruned keys), a prototype-era dealer only ever sees the windows it built; a
  later move to MPC key generation takes over from the next window (and the top layer can be re-generated).

## 3. FHE: an untrusted evaluator instead of a dealer

**Design.**
1. Nodes run a threshold-FHE key setup (lattice-based, linear, so cheap; Lattigo and OpenFHE ship multiparty modes)
   and encrypt their local PRF contributions.
2. An untrusted server evaluates the hash chains on ciphertexts.
3. Nodes threshold-decrypt **only the public outputs**: chain tops and the masked table.

Two independent evaluators running the same deterministic evaluation can be compared. Alternatively, spot-check by
decrypting a few hundred random slots and discarding them (they become unusable) before deposit.

**Blast radius.**
- **Evaluator misbehaves:** liveness only.
- **≥ t nodes collude:** the same assumption as the cluster itself.
- **FHE scheme broken:** a lattice-assumption failure, the same family as ML-KEM/ML-DSA.

**Cost decides it.** The work to hide is everything the dealer does on secret data, which is essentially all the
chain hashing:
- **BLAKE2s (expected):** about 4.6 × 10⁹ compressions, or roughly 10¹⁴ binary gates, per validator-year. That's
  about 15 CPU-minutes in the clear. Under FHE (gate bootstrapping, or bit-sliced BGV), our rough estimate is **months
  to years of GPU time per validator-year**. Today's FHE coprocessors and providers don't run anywhere near 10¹⁴ gates
  per validator-year.
- **Poseidon over KoalaBear (if kept):** KoalaBear's p − 1 = 2²⁴·127 suits BGV/BFV batching well. Packing one state
  word per ciphertext across ~32k chains avoids rotations. That's still about 10⁷ bootstraps per validator-year,
  roughly weeks to months of GPU time at 0.1–1 s per bootstrap. Highly uncertain; needs a benchmark.

**Verdict.** Under BLAKE, prefer the Boolean MPC key generation. FHE becomes interesting only if Ethereum keeps an
arithmetic-friendly hash. Then a 1–2 week spike measuring amortised Poseidon-16 over KoalaBear in multiparty BGV/BFV
on one GPU settles it. A third-party FHE provider is acceptable for *evaluation* only, with decryption keys held by
the cluster.

## 4. Stoffel MPC (stoffelmpc.com)

**What it is.** Stoffel Labs, founded 2025, about $1.6M pre-seed. An Apache-2.0 Rust reimplementation of
HoneyBadgerMPC (Lu et al., ePrint 2019/883), plus a DSL, a VM, SDKs and a QUIC networking crate.
- Version v0.1.x; about 230 commits on the MPC crate.
- An external audit is in progress, with findings numbered up to ~278, some high severity. No report is published yet.

**As a building block: weak fit.**
- No KoalaBear field. The VM/DSL is tied to ~255-bit curve fields; the engine is generic, but untested off them.
- Scalar per-share data structures with no SIMD; we estimate 10⁵–10⁶ multiplications per second per node.
- At n = 3t+1 (our 4/7/10-node clusters), preprocessing is detect-and-abort, not robust. Robust needs n ≥ 4t+1.
- The AVSS backend is passively secure by its own docs.
- Boolean/GF(2^k) support exists only on unmerged branches.
- QUIC TLS verification is skipped, and peer pinning is off by default.

**As something to learn from: good.**
1. **PRSS + DN07 preprocessing at n = 3t+1.** It detects cheating by up to t parties with probability 1, with no
   MACs, at about 2.7–2.9 elements per node per multiplication. It also shares PRAWNS `F_hash`'s key structure (one PRF
   key per subset of nodes), so one key-distribution step could serve both signing and key-generation preprocessing.
2. **A robust asynchronous online phase over abortable synchronous preprocessing**, with an explicit n ≥ 4t+1
   versus 3t+1 analysis.
3. **edaBit and Boolean/arithmetic conversion constructions**, if parts of the computation need both worlds.
4. **The audit-finding catalogue** as a pitfall checklist: sender-ID spoofing, session-ID aliasing, unbound
   execution context, and error correction "repairing" a malicious dealer's shares.

## 5. Flock (ePrint 2026/1329)

Bünz, Rothblum, Wang: a hash-based SNARK for batches of standard Boolean hashes. It proves 82k BLAKE3 compressions
per second on one M4 Max core (under 250× native), and covers hash chains and Merkle paths.

**Why it matters to us.** It explains Ethereum's drift from zk-friendly hashes (Poseidon2 → Poseidon1 → BLAKE):
aggregation can prove classic hashes efficiently. That pushes our key generation into Boolean MPC.

**What it doesn't do.** Proving isn't hiding, so it doesn't make hashing secrets in MPC or FHE cheaper. Its one
plausible use for us is making an evaluator's *public* outputs checkable. That can't remove the safety problem of a
helper that sees the secrets.

## 6. Project Eleven: Strongpoint MPC and SPHINCS-G (announced, not yet public)

**What's claimed.** These are Project Eleven's own claims, from dated posts; we haven't seen code or a paper.
- *[Introducing Strongpoint MPC](https://research.projecteleven.com/articles/introducing-strongpoint-mpc)*
  (12 November 2026):
  - dealerless threshold signing for hash-based signatures, starting with leanSPHINCS and leanXMSS;
  - a full threshold signature in under a second, depending on the setup;
  - it ships inside their Strongpoint custody product, with papers to follow.
- *[SPHINCS-G benchmarks](https://research.projecteleven.com/articles/sphincs-g-benchmarks)* (16 November 2026):
  - SPHINCS-G is their SPHINCS+ signing variant, with WOTS+C and 16-byte hashes;
  - a **2-of-3** benchmark across three servers, about 1 ms apart, signs in 0.53–0.81 s;
  - the paper is still to come.

**Status, 24 November 2026.** There's no repository, package or paper. Their GitHub organization (`p-11`) has no MPC or
SPHINCS-G code.

**Why it matters to us.** Dealerless threshold leanXMSS is exactly our problem, and theirs is the first announced
implementation.
- **What to compare** once it's public:
  - whether they sign by MPC per signature or precompute like PRAWNS;
  - what their key generation costs per leaf;
  - how they handle leaf state and resharing;
  - whether their threshold scheme generalizes past 2-of-3.
- **Licensing.** It is a commercial custody product, so the licence matters as much as the cryptography.
- **Our plan.** We're exploring building on the Strongpoint MPC library for production DVs once it's available. Our own
  threshold leanXMSS library, tlxmss, is an experimental research implementation that we intend to open source; for
  production we may adopt Strongpoint MPC or another implementation instead.

## 7. Silence Laboratories: pre-signing under MPC

**What's described.**
- *[Decentralized signing for hash-based signatures](https://silencelaboratories.com/blog/decentralized-signing-for-hash-based-signatures)*
  (Silence Laboratories, November 2026), a high-level post by Yashvanth Kondi, co-author of the black-box impossibility
  result ([ePrint 2026/2194](https://eprint.iacr.org/2026/2194)). Protocol details are promised for a later post.
- **Scheme:** dealerless (2,3) threshold signing with an honest majority, demonstrated on FXMSS, the stateful component
  of the SHRINCS proposal. It isn't leanXMSS.
- **MPC:** generic two-party tools, garbled circuits and OT extension, that evaluate the hash inside the MPC.
  Signatures are pre-signed under MPC before the message exists; the message then selects which values to reveal.
- **Cost:** in a local network, "each extra pre-signature adds around 200ms". The post stresses that online signing time
  alone is misleading, because the preprocessing behind it dominates.

**Why it matters to us.**
- It's the same shape as PRAWNS: do the heavy MPC up front, and reveal on the message.
- The threshold-PRF approach we use avoids hashing inside garbled circuits. Our measured 3-of-4 key generation
  amortises to roughly 9 ms per leaf when batched: a 312k-leaf key in about 46 minutes at 1 Gbps. The figures aren't
  directly comparable until their protocol details and hardware are published.
- They name throughput with only two of three signers active as open work. Our 3-of-4 profile is designed to sign
  with one operator down.
