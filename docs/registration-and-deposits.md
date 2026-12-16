# Registration and deposits for post-quantum validators

*December 2026, written against the consensus-specs `pq-orbit` branch (orb-devnet-0), EIP-8483, EIP-8205 as adopted
there, and consensus-specs #5987. These specs change often. Message formats marked provisional aren't pinned yet.
This is our working model, including for charon. It is meant to become operator guides later.*

## The pieces

| Step | What it does | Signed by | Sent by |
|---|---|---|---|
| **Migration registration** (EIP-8483, in Heze) | gives an existing BLS validator its PQ key: 80 B `pq_data`, the XMSS key plus the VRF root | the XMSS key: a proof of possession over (chain, BLS key, XMSS key), at leaf 0 by convention | the validator's withdrawal address |
| **Consolidation registration** (EIP-8483 with #5987) | a BLS validator asks to fold into a target that already registered | nothing: no PQ signature, no leaf used | the source's withdrawal address |
| **Preregistration** (EIP-8205, in pq-orbit) | binds a new key to (withdrawal credentials, VRF root) for 8,192 epochs, about 36 days | the XMSS key, at its preregistration leaf | anyone holding the signed request |
| **Deposit** (in pq-orbit) | creates or tops up a validator | **nothing**: PQ deposits are unsigned | anyone |

Two consequences shape everything below.
- **Deposits are unsigned.** Today a BLS deposit is signed, so only the key holder can front-run it. A PQ deposit can be
  front-run by anyone who knows the public key. The preregistration, signed by the key, is what restores today's trust
  model, so treat it as mandatory, not optional.
- **One preregistration per key.** A binding names the withdrawal credentials, so each different binding is a different
  message, and one leaf must never sign two messages. A second binding at a spare leaf is safe cryptographically but
  useless, because anyone holding the first can submit it, and resubmit it after it expires. Changing the destination
  means a new key.

## Fixed one-off leaves

Each key reserves a few leaves for one-off messages, never used by duties.

| Leaf | Message | Notes |
|---|---|---|
| 0 | migration proof of possession (EIP-8483) | one canonical message per key; signing it again is harmless |
| 1 | preregistration (EIP-8205) | one binding per key; the leaf record refuses a different one |
| 2 | voluntary exit | one canonical message: fixed domain, epoch fixed to the PQ fork epoch |
| 3+ | spare | a re-bind only behind an explicit flag, with the warning above |

The leaf record of the one-off region is a separate guard partition. It travels with the key share used for one-off
signing, which may be a cold copy. Signing one-offs always uses that same record.

## Creating keys

- **Bound at creation.** If the withdrawal credentials are known, cluster creation also signs the preregistration.
- **Unbound (the "no deposit" mode).** If they aren't known yet, the key, its public data and its migration proof are
  made, but no preregistration. The key is bound later, once its destination is chosen.
- **Never bind to a placeholder address.** A binding is effectively permanent, so a placeholder locks the key to it.
- **Precomputed randomness for one-offs.** The first signing round of a leaf doesn't depend on the message. So key
  generation can produce it for the whole one-off region and store it with the cluster files. Later one-off signatures
  then take a single pass, which matters for cold machines. This applies to one-off leaves only, not duties.

## Signing a one-off: three ways

All three use the same request and partial formats, and every share checks the message against the policy and its own
one-off record before it signs.

```mermaid
flowchart LR
  R[request: key, leaf, exact message,<br/>quorum, randomness, leaf public data + proof]
  R --> A[1. local:<br/>all shares on one machine]
  R --> B[2. remote, sync:<br/>p2p cluster ceremony]
  R --> C[3. remote, async:<br/>Obol API or files]
  A --> S[full signature]
  B --> S
  C --> S
```

1. **Local, all shares on one machine.** For a single-entity setup, such as a dealer on a cold machine.
   `charon deposit sign --offline --validator-private-keys ks0,ks1,ks2 --lock cluster-lock.json --withdrawal-address 0x…`
   signs with each share and combines on the spot. Each share updates its own one-off record.
2. **Remote, synchronous.** Like `charon alpha proposer edit`: the operators run the command together, and their charon
   nodes exchange both rounds over the cluster's authenticated p2p connections. No dependency on Obol.
3. **Remote, asynchronous.** For operators who can't be online together or who keep keys cold:
   - **through the Obol API:** each operator posts a partial with `charon deposit sign`, and anyone collects the full
     signature with `charon deposit fetch`; external systems can fetch it too;
   - **through files:** `charon deposit prepare` writes `request.json`; each cold machine runs
     `charon deposit sign --offline --request request.json` and writes `partial-N.json`; `charon deposit combine`
     checks the partials against the lock and writes the result.

**Secure by default.** `deposit sign` refuses if a share's one-off record is missing or belongs to another key or chain.
It also refuses while a running validator holds the records directory. A loudly named developer flag overrides these
checks.

**Outputs.** They follow ethstaker-deposit-cli's layout, so the same tools read them:
- `pq_registrations/pq_registration_data-<timestamp>.json` for migration and consolidation registrations;
- `deposit_registrations/deposit_registration_data-<timestamp>.json` for preregistrations (provisional).

Each entry carries the calldata to send.

## Submitting, then depositing

```mermaid
sequenceDiagram
  participant O as Owner
  participant M as Private relay / builder
  participant EL as Execution layer
  participant CL as Beacon state
  O->>M: preregistration tx (not the public mempool)
  M->>EL: included
  EL->>CL: dequeued, processed next slot
  O->>CL: wait: binding present, matches, finalised
  O->>EL: deposit (credentials match the binding)
  EL->>CL: deposit accepted against the binding
```

1. **Send the preregistration privately,** through a private relay or builder. The public mempool reveals the key before
   the binding lands, and anyone can then deposit to it first.
2. **Wait until the binding is in beacon state and finalised.** Seeing it in a block isn't enough: a reorg could drop the
   preregistration and replay your deposit without it.
3. **Check the deposit matches the binding:** the same withdrawal credentials and VRF root. A mismatched deposit is
   silently ignored, and its amount is not credited.
4. **Deposit before the binding expires** (8,192 epochs). To renew, resubmit the same signed request after expiry.
5. **Never deposit to an unbound key.**

Our tooling enforces 2 to 5. `charon alpha test registration` checks the request, simulates it against the execution
layer, and reads the beacon state to confirm the binding and its finality, without sending anything.

## Why these rules: the attacks

| Attack | How | Defence |
|---|---|---|
| **Front-run an unbound key** | anyone deposits 1 ETH with their own credentials before your deposit, and your stake tops up their validator | always preregister first; never deposit to an unbound key |
| **Front-run the preregistration** | someone who sees your preregistration in the public mempool deposits to the key first. Within a block, deposits are processed before preregistrations, and preregistrations queue. Your binding is then ignored. That's griefing, not theft: the key is burned and your stake stays with you | send the preregistration privately |
| **Reorg theft** | a proposer able to reorg rebuilds from before your preregistration, leaves it out, puts their deposit first and replays yours. Your stake tops up their validator. The prize is the deposit, up to 2,048 ETH | deposit only after the preregistration is finalised |
| **Lost deposit** | a deposit whose credentials differ from the binding is ignored and not credited | check against the on-chain binding before sending |

## Open points

- The preregistration message and its system contract aren't pinned in pq-orbit yet.
- EIP-8483's per-target consolidation cap (63 in the deposit-cli) needs confirming against the final contract.
- Upstream: EIP-8205's security section, and the validator guide, should cover the wider front-running surface and the
  reorg risk under unsigned deposits. Signed, credential-binding deposits (as in EIP-8394) would close both.
