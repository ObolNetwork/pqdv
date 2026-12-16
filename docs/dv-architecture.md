# Running a post-quantum DV: charon's architecture

How charon (and Pluto, its Rust implementation) could run a distributed validator once validators sign with
leanXMSS. Written 2026-11-29 against the consensus-specs `pq` branch and the proposed validator API,
[beacon-APIs #684](https://github.com/ethereum/beacon-APIs/pull/684). See [`pq-fork.md`](pq-fork.md) for the fork
itself and [`prawns.md`](prawns.md) for the threshold signer.

> **Partly dated.** Where this page mentions a top layer, bottom trees or the `pq` branch's fixed per-slot map, it
> describes the earlier two-layer design. The spec now uses single-layer pruned keys with signer-chosen leaves, so the
> DKG builds one key over the leaves its layout will use ([`pq-fork.md`](pq-fork.md), [`resources.md`](resources.md)).

## TL;DR

- **Keep the middleware model.** charon stays the "beacon node" in front of a stock validator client (VC). The VC
  signs with a local key of its own, and charon treats that signature as the VC's **authorization**, not a share. The
  real signature comes from the cluster's threshold shares.
- **Signing is one-way.** Two flights of shares, the first riding on the QBFT commit. There is no interactive protocol
  between peers at signing time.
- **Three places the shares could live:** charon or Pluto itself, a TEE signer behind a Web3Signer-style API
  ([dvtee](https://github.com/ObolNetwork/dvtee)), or the VC through a threshold hook. They aren't exclusive.
- **Proving is best effort, covered by every capable node.** Only some beacon nodes may prove fast enough, so nodes
  advertise the capability and the cluster picks a coverage strategy.
- **charon's links already resist harvest-now-decrypt-later.** Its TLS and QUIC connections negotiate the hybrid
  X25519MLKEM768 key exchange today, which we checked on a live handshake. Peer authentication is still secp256k1. We
  propose an **ML-DSA node identity** to replace it.
- **The core component is the key-material manager.** It schedules the background MPC, checks the outputs and stores
  the results. Signing is cheap by comparison.

## 1. What carries over

The `pq` fork changes as little as it can, and so can charon:
- **API.** #684 adds no routes. Existing endpoints get PQ variants of their types.
- **Removed duties.** Selection proofs, sync committees and API voluntary exits go away, and charon's duties for them
  with them.
- **Unchanged pieces.** Execution-layer request formats keep their shape: an XMSS key goes in the old 48-byte field,
  and the VRF root in the deposit signature field. Gasper and the deposit contract don't change.
- **What's new for charon:**
  - leaf bookkeeping (the leaf map is fixed by the spec);
  - the RANDAO reveal, which becomes a `VRFProof`;
  - an aggregate that carries a STARK proof the beacon node builds.

## 2. The VC's signature as authorization

XMSS signatures can't be added together, so today's split doesn't carry over: the VC signs with a BLS key share and
charon combines the partial signatures. Instead:
1. **The VC's key.** Each node's VC holds its own XMSS key and VRF seed. This is a per-node identity, never registered
   on chain, playing the role today's public key share plays.
2. **Translation.** charon maps that key to the DV's registered key in duty and validator responses, as charon's
   validator API already does for BLS public key shares.
3. **Authorization.** The VC signs the agreed data at the leaf the spec assigns, and the VC's slashing protection
   applies as usual. charon checks the signature, which shows this VC approved this message at this leaf, and then
   drops it.
4. **The real signature.** charon has the cluster produce it at the same leaf and submits it. For proposals it
   replaces the VC's `VRFProof` with the DV's.

The VC builds its own key trees locally, in the clear: about 16 million Keccak-f per bottom tree, a few seconds. This
needs a VC that accepts arbitrary XMSS keys. The Silver client's draft PQ validator client, for example, takes
`pubkey`, `privkey` and `vrf_seed` per validator.

## 3. Signing flow

The threshold signer's randomizer ρ has to be fixed before the message encoding, and the encoding picks which chain
positions get opened. Signing therefore takes two one-way flights:

| step | who | what |
|---|---|---|
| 1 | every node | QBFT agrees the message; each node attaches its threshold-PRF share of H to its commit |
| 2 | every node | rebuild H, grind ρ = H + i until the encoding is valid (about 2²⁰ Keccak-f, 0.12 s on five cores) |
| 3 | every node | send its shares for the selected positions, one-way, to the combiner(s) |
| 4 | combiner | output a standard leanXMSS signature |

Sending everything in one flight would open every position of the leaf and break its one-time security. That is how
PRAWNS, and Han's [threshold-lean-xmss](https://github.com/han0110/threshold-lean-xmss), work: 2 rounds, or 5δ
against BLS's 4δ under QBFT. Project Eleven says its announced MPC signing takes one round trip. If that holds for
leanXMSS, the gap to BLS closes. We'll compare once their library is public. Each node
records each leaf it contributes to and refuses a second message at that leaf.

## 4. Where the threshold shares live

With the VC holding only its own throwaway key, the shares that matter have to live somewhere that runs the threshold
library. There are three options, and a cluster could mix them across nodes.

| | **A. charon / Pluto** | **B. TEE signer (dvtee), Web3Signer-style API** | **C. VC threshold hook** |
|---|---|---|---|
| Where the shares sit | in charon's process and data directory | in an attested SEV-SNP guest the host can't read | in the VC |
| What calls it | charon itself | charon calls it per flight: H share for (message, leaf), then position shares for (message, leaf, ρ) | charon passes the agreed ρ, and the VC returns shares |
| Leaf protection | charon's leaf record | inside the TEE, as dvtee's slashing database already does for BLS | the VC's slashing protection, extended to leaves |
| Needs from others | nothing | a PQ extension to the Web3Signer signing types | VC teams to adopt a hook; useful to every DVT client, so it's a joint ask |
| Time to a devnet | shortest | medium; dvtee is Rust, like Pluto | longest |
| Main drawback | charon starts holding key material, where today it holds none | an SEV-SNP host; attestation and upgrades to run | a hook in several VCs to keep in step |

- **Suggested order:** A for the first devnet, then B as the hardened option. Keep C on the table as an ask for VC
  teams.
- **Background MPC.** Option B also lets key generation run inside the TEE, so its shares never touch the host.

### Dense leaves, chosen by the validator, specified in an ERC

**Proposed direction (potuz).** The core protocol shouldn't care how a validator allocates its leaves, only that it
never signs two messages at one leaf. Then DVs can use leaves densely, one per signature actually made, even if solo
validators don't.
- **Why it matters.** Dense allocation is what keeps DV key generation small: ~1.3 trees per key per year under
  PQ-Gasper, against ~322 with 8 fixed leaves per slot.
- **Why an ERC.** It would fix exactly how a DV maps duties to leaves:
  - an attestation range indexed by epoch;
  - counters for other duties;
  - recording a leaf before releasing a share;
  - how operators agree on the next free leaf.

  That makes clusters, tools and slashing protection interoperable.
- **What the spec changed (consensus-specs `pq`, 2026-12-04 and 12-05).**
  - Verifiers no longer check which leaf a message is signed at: `xmss_verify` uses the leaf the signature carries,
    and aggregate statements drop their leaf.
  - The leaf layout moved to the honest validator guide, which gives a simple counter (`get_next_xmss_leaf_index`)
    as an example and leaves the details to clients.
  - Dense allocation is therefore already allowed, for attestations as well as other duties.
- **What's still open:**
  - **#5964** makes leaf protection normative. Its rules should read naturally for threshold signers: the leaf is
    agreed by the cluster's consensus, each operator records it durably before releasing its share, and no single
    process ever holds the key.
  - **#5951** bounds the counter by the key's leaves. For a pruned key that's the range the key was built over, not
    2³².
- **Pruned keys are supported** by the reference library (`from_seed_pruned` over a leaf range). A pruned key's public
  key differs from the full key of the same seed, which doesn't matter for registration.
- **It also opens option C.** With a written spec for dense allocation and the share exchange, validator clients could
  take part in a DV directly, holding their own shares, rather than charon holding key material at runtime.

### Cluster shapes: BFT first, with a weaker key bound than BLS

charon needs BFT consensus, so clusters keep the `n = 3f + 1` shapes: 3-of-4 and 5-of-7. A PQ threshold key
tolerates fewer compromised operators than a BLS key of the same shape, for two reasons:
1. **Key generation by MPC built only on hashes** is safe only while fewer than half the operators are corrupt.
2. **Equivocation breaks a one-time key** (see below). With f+1 corrupt operators, consensus safety fails and two
   quorums can sign two different messages at the same leaf. With BLS that is a slashable double vote. With a one-time
   key, it lets anyone forge further messages at that leaf, offline.

| cluster | BLS key: compromised operators to forge | PQ threshold key: compromised operators to forge | consensus safety (f) | liveness |
|---|---|---|---|---|
| 3-of-4 | 3 | **2** | 1 | 1 |
| 5-of-7 | 5 | **3** | 2 | 2 |
| 5-of-6 (a 5f+1 consensus such as Minimmit) | 5 | **2** | 1 | 1 |

The PQ column is the smaller of two bounds:
- the DKG's honest-majority bound, `floor((n-1)/2) + 1`;
- the equivocation bound, `f + 1`.

For 3-of-4 they coincide. For 5-of-7 and 5-of-6, equivocation is the tighter bound, and it applies even with a trusted
dealer.

**Why equivocation is a forgery, not just a slashing.**
- leanXMSS signs one message per leaf, and a signature reveals one chain value per chain. Anyone can hash those values
  forward.
- Two signatures at one leaf reveal, per chain, the lower of their two positions. A third message can be forged if its
  encoding sits at or above those positions on every chain.
- For single-layer leanXMSS (64 chains, `TARGET_SUM` 133), our calculation
  ([`tools/two_sig_forgery.py`](../tools/two_sig_forgery.py)) puts the work for such a forgery at about 2⁶² hashes for
  a typical pair of signatures, and 2⁵⁴ for the most favourable 1% of pairs.
- Attackers who choose the second message after seeing the first can push it lower.
- The forgery is computed offline, with no deadline, and verifiers no longer check which leaf a message uses. So it can
  be any message:
  - a voluntary exit;
  - slashing evidence;
  - proposer preferences that redirect a future proposal's fee recipient.

**Raising the bound.**
- An authorisation rule restores the DKG bound for 5-of-7: honest operators release shares only after `6` of `7` agree
  on the leaf and message (an agreement quorum above `(n + corrupt)/2`). The cost is that liveness falls to one offline
  operator.
- 4-of-7 avoids the DKG's integrity gap, but not equivocation.

- **The trade.** In a 3-of-4 cluster, two colluding operators can learn the key, where BLS needed three. 5-of-7 needs
  three, or four with the stricter authorisation rule.
- **5-of-6** pairs with the newer `n = 5f + 1` consensus protocols, such as Commonware's Minimmit; Solana's Alpenglow
  takes a related approach. They finalise in fewer rounds, but their consensus breaks at two corrupt operators, so the key tolerates only one.
- **What libraries must support.** Libraries that only offer `n = 2t − 1` shapes (2-of-3, 3-of-5, 4-of-7) need these
  BFT shapes added. The MPC runs at its honest-majority limit, and the signing threshold stays `t`.
- **Security bar.**
  - Key generation must abort if any party deviates (malicious security with abort). Identifying the culprit is a
    nice-to-have.
  - Dealerless only: no dealer ever sees a key.
  - No coordinator the cluster depends on. Any operator can play that role, or the cluster's consensus decides, so
    no single party or service is a point of trust or of liveness failure.

## 5. Who proves

The signed aggregate includes the STARK proof the beacon node builds, and not every operator's beacon node will prove
within the 2.4 s budget (hardware, or a missing leanVM sidecar).
- **Advertising.** Each node reports a `prover` capability and its recent proof latency in charon's per-peer info.
  The cluster-wide agreement protocol keeps only values a threshold of peers share, so it would drop a capability only
  a minority has.
- **Strategies:**

  | strategy | who proves | cost |
  |---|---|---|
  | leader | the duty's leader if capable, else the next capable node in round-robin order | one proof; a slow prover loses the aggregate |
  | hedged (k = 2) | the first k capable nodes in a slot-seeded order, fastest first | k proofs |
  | all | every capable node, capped per node per slot | the most robust |

- **Proposals use hedged or all.** A block carries one merged proof of its attestations. If none arrives in time,
  propose with fewer or no attestations rather than miss the slot.
- **Agree early, pull once.** QBFT agrees the aggregate's data and bits at the collection cutoff and then the proof's
  hash. The proof bytes, up to about 1 MiB, are pulled once from whoever proved. Each node verifies before signing,
  and verification is cheap.
- **One aggregate per committee.** Send one aggregate per committee per slot across all the cluster's validators,
  from the earliest seat. Gossip would drop the others as redundant.

## 6. P2P and node identity

Two threats are worth keeping apart:

| threat | needs | what it gets | status in charon |
|---|---|---|---|
| **harvest now, decrypt later** | a recording now, and a quantum computer someday | the contents of past sessions, including key-generation traffic | **covered** on TLS and QUIC links by hybrid ML-KEM |
| **break a session live** | the ephemeral key exchange broken within the handshake | to impersonate or tamper with one session | out of reach even then, on hybrid links |
| **forge a node's identity** | a node's long-term secp256k1 key recovered from its public ENR, offline | to impersonate that node | the open gap |

- **What we checked.** charon (go-libp2p v0.48, built with Go 1.27) prefers TLS on TCP and also runs QUIC. libp2p
  leaves the TLS key-exchange list unset, and from Go 1.24 the default includes X25519MLKEM768.
  - A live TCP+TLS handshake and a QUIC handshake, both using libp2p's TLS configuration, negotiated X25519MLKEM768.
  - That holds for any two charon nodes on v1.4.0 (May 2025) or later.
  - The Noise fallback is still classical.
  - Pluto picks up the hybrid key exchange in its transport refresh for the Glamsterdam release.
- **Why the KEM matters most.** Post-quantum key generation sends MPC traffic between nodes. If that traffic is
  recorded and decrypted later, it could expose shares of a key that is still in use. Hybrid encryption has to be in
  place before any PQ key generation runs.
- **Why identity is less urgent.** A forged identity is one more faulty peer. QBFT tolerates f of them, and the shares
  never cross the wire in the clear, so a single forged node can disrupt the cluster but can't steal keys. Forging a
  threshold of nodes is a liveness and consensus attack, and each signer's leaf protection still blocks double signing.
- **Proposal: an ML-DSA node key.**
  - Use ML-DSA (FIPS 204) for charon's node identity, alongside secp256k1 during the transition. It authenticates
    QBFT messages, lock signatures and key-generation sessions.
  - Not leanXMSS: QBFT signs constantly, and a stateless scheme avoids keeping leaf state that a restore could roll
    back.
  - Follow libp2p's ML-DSA peer identity RFC ([specs #710](https://github.com/libp2p/specs/pull/710)) so the same key
    can become the libp2p peer ID.
  - **Related work:** hybrid Noise ([specs #727](https://github.com/libp2p/specs/pull/727)), and devp2p's proposal to
    replace the ENR signature with a PQ key hash bound through the TLS certificate
    ([devp2p #294](https://github.com/ethereum/devp2p/issues/294)). charon doesn't use discv5 discovery, so only the
    identity key matters here.

## 7. A devnet path

The goal: a t-of-n cluster runs a validator on a public PQ devnet, no node holds the whole key, and stock beacon nodes
accept its messages. Each step passes only when unmodified clients accept the result.

| step | what | passes when |
|---|---|---|
| M0 | Run ethereum-package's `pq` branch in kurtosis-charon. Activate a key we generated through a deposit: padded XMSS key, VRF root in the signature field | the key activates, attests and proposes |
| M1 | PQ types for the #684 API in Go; charon with n = 1 in front of a PQ VC, translating keys | a one-node cluster validates in Kurtosis |
| M2 | four nodes, each with the full key; QBFT agrees message and leaf; deterministic ρ | no leaf ever signs two different messages; one node can be down |
| M3 | dealer-split threshold shares, the PQ analogue of `charon create cluster` | 3-of-4 signatures verify in two clients; no node holds the key |
| M4 | M3 on a public pq-devnet, through a genesis validator range or a deposit | effective for the devnet's life; at least one proposal |
| M5 | MPC top layer and proof of possession, VRF on a shared seed | M4 with no dealer for the top layer |
| M6 | MPC bottom trees | M4 with no dealer at all |

Devnets so far live for days, and each one pins its own leanVM version (pq-devnet-0 used v0.15, pq-devnet-1 v0.17 to
v0.19), so pin per devnet as the clients do. leanVM's leanXMSS is the Keccak scheme our cost model uses, so the
numbers carry over.

## 8. The key-material manager

Signing is cheap; the work is in the key material. The manager:
- runs the top-layer MPC at registration, along with the proof of possession;
- builds each bottom tree before its window opens: every 27 hours for slot duties under the `pq` branch's fixed map,
  about every 291 days for attestations;
- builds the VRF tree, possibly once per cluster;
- reshares keys when operators change;
- checkpoints and resumes jobs, and budgets bandwidth;
- checks every output against the registered roots;
- stores the public combiner tables (about 200 MB per bottom tree) next to the constant-size secret shares.
