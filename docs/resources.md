# Resources: memory, disk and caching for threshold leanXMSS keys

*December 2026, at 160-bit leanXMSS (leanVM `bindings-v0.24.0-beta.1`). The figures are per key, per operator, from
[tlxmss](https://github.com/ObolNetwork/tlxmss) as it stands. Where we haven't measured something, we say so.*

A threshold key keeps two kinds of data. The **secret share** is tiny and lives with the signer. The **public cache**
is large and identical at every operator. The cache holds one record per one-time key (a "leaf"), produced by key
generation, that the middleware needs to combine signatures. Most of the resource question is about the cache.

## Key size

A key covers a set of leaves, chosen by its layout ([`signer-api.md`](signer-api.md), tlxmss `src/layout.rs`):

| Key | Leaves | Public cache (4,820 B per leaf) |
|---|---:|---:|
| 8-week devnet key, `orbit-v0` | 16,712 | 80.6 MB |
| 3 years, attestations only | ≈246,560 | ≈1.19 GB |
| 3 years, `gasper-v0` with all duty classes | 312,336 | 1.51 GB |
| 3 years, `orbit-v0` with all duty classes | ≈328,096 (from the layout rules, not yet generated) | ≈1.58 GB |

Key generation sends about 1.42 MB per leaf per operator at 3-of-4 (measured), so a 3-year key is several hundred GB
of traffic per operator. That cost, not storage, limits how many keys are worth making ahead of time. See
[`dkg-bench.md`](dkg-bench.md).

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
| Public cache rows | 4,800 B per leaf (~1.5 GB) | charon | **disk**, read per signature |
| Merkle levels of the key's tree | ~12.5 MB (about 2 × 20 B per leaf) | charon | memory today |
| Commitments from the verified scan | ~6.2 MB (20 B per leaf) | charon | memory |
| SSZ tree for serving commitment proofs | ~10 MB (32 B per leaf) | charon | memory today |

A validator client with a signer never needs the cache. It takes each leaf's 20-byte commitment with an SSZ proof
against a root that every operator signed at key generation.

## Memory today

Charon keeps about **29 MB per loaded key**: the tree levels, the commitments and the proof tree. That's fine for a
handful of keys, and it adds up for many: about 2.9 GB for 100 keys, or 29 GB for 1,000. Only keys with live
validators need to be loaded; generated but unused keys can stay on disk.

## Access pattern: sequential and known ahead

Cache reads aren't random.
- Attestation leaves are indexed by epoch. A key moves through its file in order, one record per epoch (6.4 minutes),
  and records behind the current epoch are never read again.
- The leaf for epoch E+1 is fixed during epoch E, when the validator client posts its first-round randomness. Proposer
  and PTC leaves come from the duty lookahead.
- Combining one signature reads one record, about 4.8 KB at a known offset, plus a 32-node path from memory. Each
  validator attests once per epoch, so 100 validators need about three record reads per slot.

So a read-ahead an epoch early hides storage latency entirely: about 4.8 KB per validator per epoch, or roughly 480 KB
for 100 keys. That also makes slower storage, such as a networked volume, workable. The cache is public and
authenticated, so a misbehaving store can only cause liveness failures. It can't change what gets signed.

## What we plan to improve

| Change | Effect | Status |
|---|---|---|
| Read-ahead of the next epoch's records (`posix_fadvise` or a small buffer) | hides disk or network latency | planned, small |
| Tree levels and the SSZ proof tree on disk, memory-mapped, keeping only the next epoch's paths hot | RAM per key from ~29 MB to ~6 MB (or KBs with the commitments on disk too) | planned |
| Derived levels cached under a digest of their inputs | a restart skips the full 1.5 GB scan and tree rebuild | planned |
| Pruning records behind the current epoch | the cache shrinks over the key's life | planned |
| Shorter key lifetimes for small validators | cache and key generation scale with lifetime | available: lifetime is a layout parameter |
| Erasure-coded sharing across a cluster's operators | each operator stores about 1/t of the cache plus parity, and fetches missing ranges from peers, checked against the cache's SSZ root | design, see [`signer-api.md`](signer-api.md) |

The disk figures stay large at scale (about 1.5 GB per 3-year key), but they're cheap bulk storage, read
sequentially. Memory is the part to keep small, and the changes above aim it at kilobytes per key.
