# Registration and deposits for post-quantum validators

*December 2026. Written against EIP-8483, consensus-specs v1.7.3 (Izar) and #5987, and **EIP-8394 as
ethereum/EIPs#12968 revises it** (an open draft, head `d5a394b6`, 12-18). Izar's devnet deposits are unsigned
([below](#devnet-deposits-unsigned)). The signed revision is the deposit design we'd like for mainnet, and the rest of
this doc describes it. Anything that depends on it is provisional until the PR merges and the contract has an address
and bytecode, and charon's tooling for it stays off behind a flag. This is our working model, including for charon,
and it is meant to become operator guides later.*

## Devnet deposits: unsigned

In consensus-specs v1.7.3 a deposit carries no signature: its 48 B `pubkey` is `0x00×8 ‖ XMSS key`, its `signature`
field holds the VRF root and zero bytes, and the CL checks nothing. The last 20 bytes of the withdrawal credentials
become the validator's execution address, and a deposit to a key already in the registry tops it up. There is no
preregistration either. So nothing binds a key to its withdrawal address before its first deposit lands: anyone who
sees a deposit can send one first with their own credentials, and the victim's deposit tops up their validator. A
reorg that drops the first deposit reopens the race.

Until a binding exists again, our tooling guards against it:
- send deposits through a private transaction RPC or builder, never the public mempool;
- fund a new key with a small first deposit, and send the rest only once it is finalised and the beacon node shows the
  key with your execution address;
- `charon alpha test registration --request izar-deposit` fails a key that the beacon node already knows, or has
  pending, with another execution address, warns while the key's first deposit isn't finalised, and writes the
  unsigned deposits (`--write`).

Details are in charon's
[`docs/pqdv.md`](https://github.com/ObolNetwork/charon/blob/oisin/pqdv/docs/pqdv.md#consensus-specs-v173).

## The pieces

Registrations are live on devnets. The deposit, preregistration and top-up rows are the signed revision.

| Step | What it does | Signed by | Sent by |
|---|---|---|---|
| **Migration registration** (EIP-8483, in Heze) | gives an existing BLS validator its PQ key: 80 B `pq_data`, the XMSS key plus the VRF root | the XMSS key: a proof of possession over (chain, BLS key, XMSS key), at leaf 0 by convention | the validator's withdrawal address |
| **Consolidation registration** (EIP-8483 with #5987) | a BLS validator asks to fold into a target that already registered | nothing: no PQ signature, no leaf used | the source's withdrawal address |
| **Deposit** (EIP-8394) | creates a validator. It reverts if the key is already in the registry | the XMSS key: the deposit message, at leaf 1 by convention. The amount is not signed | anyone holding the signed bytes, with the ETH |
| **Preregistration** (EIP-8394, optional) | reserves an unused key for one binding, with no ETH. It never expires and can't be replaced | the same signature as the deposit | anyone holding the signed bytes |
| **Finalize preregistration** (EIP-8394) | funds a preregistered key with exactly the preregistered binding | nothing | anyone, with the ETH |
| **Top-up** (EIP-8394) | adds ETH to a key that's already occupied | nothing | anyone |

The EL contract keeps **one registry word per 40 B key**: zero for unused, one for occupied, or the 32-byte digest of
a pending preregistration. A deposit or a preregistration needs the word to be zero. A finalization needs the stored
digest to match. A top-up needs the word to be one. The word stays one after the validator exits or the CL rejects
it, and keys that EIP-8483 forwards before the fork are marked occupied too.

Two consequences shape everything below.
- **Deposits would be signed again, and bind the destination.** As with BLS today, only the key holder can make a
  deposit message. A front-run deposit with other credentials reverts instead of silently turning your stake into
  a top-up.
- **One binding per key.** The message names the withdrawal credentials, so each different destination is a
  different message, and one leaf must never sign two messages. A second binding at a spare leaf is safe
  cryptographically but useless: whoever holds the first can claim the key with it first, and a claimed key can't be
  claimed again. Changing the destination means a new key.

### The message and the calls

These are provisional, per #12968.

```
signed_fields = pubkey (40) ‖ vrf_material (40) ‖ withdrawal_credentials (32) ‖ sweep_threshold (8, LE gwei)
record        = signed_fields ‖ amount (8, LE gwei)                                    128 B
digest        = keccak256(POP_DOMAIN ‖ chain_id (32, BE) ‖ contract (20) ‖ signed_fields)
message       = digest ‖ 8 zero bytes                                                 what leanXMSS signs
POP_DOMAIN    = keccak256("PQ validator deposit v1")
```

| Selector | Call | Calldata | Value |
|---|---|---|---|
| `0x00` | deposit | `record ‖ signature`, 2,393 B | `amount` gwei, exactly |
| `0x06` | preregister | `signed_fields ‖ signature`, 2,385 B | none |
| `0x07` | finalize preregistration | `record`, 129 B | `amount` gwei, exactly |
| `0x01` | top-up | `pubkey ‖ amount`, 49 B | `amount` gwei, exactly |
| `0x02` | record keys forwarded by EIP-8483 before the fork (system use) | per #12968 | none |
| `0x03` | occupancy lookup (read) | `pubkey`, 41 B | none; returns 1 for preregistered or occupied |
| `0x04` / `0x05` | remaining deposit / top-up capacity this block (read) | 1 B | none |

The calls use one-byte selectors, not a Solidity ABI, and there's no fee. Notes on the fields:
- `vrf_material` is 40 opaque bytes, the second half of EIP-8483's `pq_data`, whose intended use is VRF data. For
  us that's the key's 40 B VRF root (Izar); the EIP itself doesn't call it a root.
- The sweep threshold is signed here, in gwei as 8 bytes. EIP-8483 carries it unsigned, as 2 bytes of whole ETH.
- The registry slot of a key is `keccak256(keccak256("PQ validator key occupancy") ‖ pubkey)`, read with
  `eth_getStorageAt`, which tells all three states apart.

**The contract address is part of the message,** and the EIP still lists it as TBD, along with the salt, the bytecode,
the request types and the per-block caps. A binding signed against a stand-in or devnet address is worthless on the
real contract, and it uses up the key's sign-once leaf. Don't bind a key you mean to keep until the address is final.

## Fixed one-off leaves

Each key reserves a few leaves for one-off messages, never used by duties.

| Leaf | Message | Notes |
|---|---|---|
| 0 | migration proof of possession (EIP-8483) | one canonical message per key; signing it again is harmless |
| 1 | **deposit binding**: the EIP-8394 deposit or preregistration message (one signature serves both calls) | dormant by default: no consumer at v1.7.3. One per key; re-signing identical bytes is harmless; the leaf record refuses a different one |
| 2 | voluntary exit | dormant by default: Izar has no voluntary exits, and validators exit with an EL withdrawal request. One canonical message: fixed domain, epoch fixed to the PQ fork epoch |
| 3+ | spare | a re-bind only behind an explicit flag (backlog), with the warning above |

A different withdrawal address, sweep threshold, chain or contract means a different message at leaf 1. The answer
is a new key, or the re-bind flag on the backlog. Re-signing the identical binding, for example to rebuild a lost
file, gives the same bytes and is allowed.

Nothing signs leaves 1 and 2 unless dormant one-offs are enabled explicitly (`--enable-dormant-one-offs`, or
`--pq-enable-dormant-one-offs` at creation). The leaves stay reserved, and key generation still precomputes their
round 1.

The leaf record of the one-off region is a separate guard partition. It travels with the key share used for one-off
signing, which may be a cold copy. Signing one-offs always uses that same record.

## Creating keys

```mermaid
flowchart TD
  K[key ceremony: key, cache, VRF root, PoP at leaf 0] --> Q{destination and<br/>contract address known?}
  Q -- yes --> B[bound at creation:<br/>sign the deposit binding at leaf 1]
  Q -- no --> U[no-deposit mode:<br/>key stays unbound]
  U -- destination chosen later --> B
  B --> D[deposit now]
  B --> P[or preregister now,<br/>fund later with finalize]
```

- **Bound at creation.** If the withdrawal credentials (by default the cluster lock's), the sweep threshold and the
  contract address are known, cluster creation can also sign the deposit binding. Today that is the dealer, with
  `--pq-deposit-contract` and `--pq-enable-dormant-one-offs`; by default keys are unbound.
- **Unbound (the "no deposit" mode).** If they aren't known yet, the key, its public data and its migration proof are
  made, but no binding. The binding is signed later, once the destination is chosen. It can then be sent as a
  preregistration, which reserves the key with no ETH, and anyone can fund it later with the finalize call. That
  suits a pool where the operator proves possession when it submits the key, and the pool funds it when it has the
  ETH.
- **Never bind to a placeholder address.** A binding is permanent: a preregistration never expires, and a funded key
  stays occupied.
- **Precomputed randomness for one-offs.** The first signing round of a leaf doesn't depend on the message. So key
  generation can produce it for the whole one-off region and store it with the cluster files. Later one-off signatures
  then take a single pass, which matters for cold machines. This applies to one-off leaves only, not duties.

## Signing a one-off: three ways

All three use the same request and partial formats, and every share checks the message against the policy and its own
one-off record before it signs. The commands below are built on charon's PQ branch
([`oisin/pqdv`](https://github.com/ObolNetwork/charon/tree/oisin/pqdv)) for EIP-8394 deposits as revised by #12968; the
deposit binding commands need `--enable-dormant-one-offs`. Keys from the dealer
(`charon create cluster --pq --dealer`) and from the PQ DKG come with their one-off records and precomputed round-1
randomness, so a fresh key needs no override. The level-2 p2p ceremony and the Obol API endpoints are still stubs.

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
   `charon alpha pq deposit sign --offline --enable-dormant-one-offs --validator-private-keys ks0,ks1,ks2 --deposit-contract 0x…` signs the
   deposit binding with each share and combines on the spot. Each share updates its own one-off record.
   `charon create registration --validator-private-keys …` does the same for the EIP-8483 proof of possession.
2. **Remote, synchronous.** Like `charon alpha proposer edit`: the operators run the command together, and their charon
   nodes exchange both rounds over the cluster's authenticated p2p connections. No dependency on Obol.
3. **Remote, asynchronous.** For operators who can't be online together or who keep keys cold:
   - **through the Obol API:** each operator posts a partial with `charon alpha pq deposit sign`, and anyone collects
     the full signature with `charon alpha pq deposit fetch`; external systems can fetch it too;
   - **through files:** `charon alpha pq deposit prepare` (or `charon create registration --prepare`) writes
     `request.json`; each cold machine runs `charon alpha pq deposit sign --offline --request request.json` and writes
     `partial-N.json`; `charon alpha pq deposit combine` checks the partials against the lock and writes the result.

**Secure by default.** Signing refuses in these cases:
- a share's one-off record is missing, or belongs to another key or chain;
- a running validator holds the records directory;
- the binding names withdrawal credentials other than the cluster lock's, unless every signer passes
  `--unsafe-change-withdrawal-credentials`.

A loudly named developer flag overrides the record checks.

**Outputs.** They follow ethstaker-deposit-cli's layout, so the same tools read them:
- `pq_registrations/pq_registration_data-<timestamp>.json` for migration and consolidation registrations;
- `deposits/deposit_data-<timestamp>.json` for deposit bindings, in the style of the deposit-cli's `deposit_data`
  file (provisional). Each entry has the key, the VRF material, the credentials, the sweep threshold, the amount, the
  signature and the signed digest (`deposit_message_root`). It also carries the calldata of all three calls: deposit,
  preregister and finalize.

## Submitting, then depositing

This is the flow under the signed revision. For Izar's unsigned devnet deposits, use the guards in
[Devnet deposits: unsigned](#devnet-deposits-unsigned) instead.

```mermaid
sequenceDiagram
  participant O as Owner or operator
  participant F as Funder (owner or pool)
  participant EL as EIP-8394 contract
  participant CL as Beacon chain
  O->>O: read the key's registry word: must be zero
  alt deposit now
    F->>EL: deposit (record ‖ signature, amount in ETH)
    EL-->>F: reverts if the key is not unused
  else preregister now, fund later
    O->>EL: preregister (signed fields ‖ signature, no ETH)
    EL-->>O: reverts if the key is not unused
    F->>EL: read the word: equals this binding's digest
    F->>EL: finalize (record, amount in ETH)
  end
  EL->>CL: deposit request (logs, EIP-7685)
  F->>CL: wait: validator exists, credentials as expected, finalised
  F->>EL: later top-ups (unsigned) only then
```

1. **Check the key is unused.** Read its registry word (`charon alpha test registration --request deposit` does).
   - If the word holds this binding's digest, someone already preregistered it for you: fund it with the finalize
     call.
   - If it holds another digest, never fund the key.
   - If it holds one, the key is occupied: maybe by a deposit of your own bytes (below), maybe by someone else's
     binding. Check the beacon chain validator's withdrawal credentials before you send any top-up.
2. **Deposit, or preregister and finalize.** Both revert rather than misdirect your stake, so the public mempool is
   fine and there's no finality wait before funding. The worst a front-runner can do is make your call revert.
3. **The amount is yours to choose.** It isn't signed, and the value sent must equal it exactly.
4. **Top up only an existing validator.** A top-up names only the key. Send one only once the validator is on the
   beacon chain, finalised, with the credentials you expect.

Our tooling checks step 1: `charon alpha test registration` checks the message and all
three calls, reads the registry word, and simulates a preregistration of an unused key. It never sends anything.
Step 4 is only advice for now: a top-up check against the validator's credentials is still to build.

## Why these rules: the attacks

What EIP-8394 as revised eliminates:

| Attack, under unsigned deposits | With the revision |
|---|---|
| **Front-run an unbound key:** anyone deposits 1 ETH with their own credentials first, and your stake tops up their validator | a deposit needs the key's signature over the credentials, and your deposit to a used key reverts |
| **Operator front-run:** the key holder deposits first with their own credentials, and the pool's deposit becomes a top-up | the pool's deposit reverts and the pool keeps its ETH. The operator gains nothing |
| **Front-run the preregistration:** a deposit seen in the mempool lands first and the binding is ignored | the binding is checked in the same call, and there's no separate CL preregistration to race |
| **Reorg theft:** a reorg drops the preregistration and replays your deposit after an attacker's | the binding travels inside the deposit call, so there's nothing to separate |
| **Lost deposit:** a deposit whose credentials differ from the binding is ignored and not credited | a mismatched finalization reverts and keeps the ETH |

What remains:

| Risk | How | Defence |
|---|---|---|
| **Dust deposit with your own bytes** | the amount isn't signed and any positive amount is accepted, so anyone who sees your signed bytes (in the mempool, or a pool that stores them) can deposit 1 gwei to the key first. The key is then occupied with *your* credentials, your deposit reverts, and the rest must arrive as top-ups after the validator appears on the beacon chain | nothing is stolen; read the word, check the validator's credentials, then top up. Keep signed bytes private until you fund, or fund with preregister and finalize in one go. A minimum deposit, discussed in the #12968 review, would make this costly |
| **Griefing a deposit with its own bytes** | anyone who sees your deposit in the mempool can send the same signature as a preregistration first. Your deposit reverts, but the key is reserved for your binding | check the registry word and fund with finalize. Nothing is lost but gas |
| **A wrong binding is forever** | a preregistration never expires and can't be replaced. A binding to a placeholder or a typo locks the key | credentials from the cluster lock by default; never bind a placeholder; bind only against the final contract address |
| **Unsigned top-ups** | a top-up names only the key. If the key is occupied by someone else's deposit, or by an EIP-8483 registration that the CL rejected, the ETH goes there or isn't credited | top up only validators you funded, after they exist on the beacon chain and are finalised with the credentials you expect. Pools should top up only keys they funded |
| **Migrated keys** | a key registered through EIP-8483 before the fork is occupied, even if the CL rejected it | never reuse a migration key for a new deposit; it can only be topped up |
| **Capacity** | per-block caps for deposits and top-ups. Low-value calls can fill the top-up budget | read the remaining capacity; retry in a later block |
| **Leaf reuse** | two different bindings at leaf 1 leak key material | the leaf record and the charon sidecar refuse a second binding |

## Predecessors

- **Unsigned deposits with an EIP-8205 preregistration** (consensus-specs `pq-orbit`, orb-devnet-0). Deposits carried
  no signature, and a signed beacon-state preregistration bound (key, withdrawal credentials, VRF root) for 8,192
  epochs. We dropped it for four reasons:
  - deposits were processed before preregistrations in a block, so a front-run burned the key;
  - a reorg could separate the binding from the deposit;
  - a mismatched deposit was silently not credited;
  - an expired binding could be resubmitted by anyone.

  Safe use needed a private relay, a finality wait and careful checks. EIP-8205 was declined for Hegota, and
  consensus-specs v1.7.3 removed it (#6056). Charon's provisional EIP-8205 path was removed rather than kept as a
  legacy format: two formats competing for one sign-once leaf would be a trap.
- **The original EIP-8394** (before #12968): a queue-based contract with a fee and a 1 ETH minimum. Deposits were
  signed over (chain, key, metadata, credentials), with 36 B keys, but there was no key registry, and the CL could
  credit a signed deposit to an existing validator. A key holder who deposited first under other credentials turned
  a pool's later deposit into a top-up, so the operator front-run stayed open.

## Open points (provisional)

- **#12968 is a draft.** Several things in it may still change:
  - the contract address, salt, bytecode, request types and caps;
  - the per-block budgets and a minimum deposit, which the review discusses;
  - whether top-ups are checked at admission or at CL processing. The author called the admission check a bug;
  - a three-state occupancy lookup, also requested in review;
  - splitting each registry entry over two slots, since 32-byte slot keys give 128-bit collision resistance against
    a 160-bit target.
- **Key format.** #12968's text encodes the key as `root ‖ P` with a little-endian leaf index, as leanVM 0.24 did.
  EIP-8483 on main, consensus-specs and our tools (tlxmss and charon at leanVM `bindings-v0.26.0`) use the lean-xmss
  format: `P ‖ root`, a big-endian index, the `leanXMSS:160-v1` context. #12968 needs the same change.
- EIP-8483's per-target consolidation cap (63 in the deposit-cli) needs confirming against the final contract.
- Upstream: the validator guide should say to top up only finalised validators with known credentials, and to check
  the registry word before funding.
