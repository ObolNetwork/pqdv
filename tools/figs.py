"""Figures for the pqdv README / docs. Run from tools/: python3 figs.py  -> ../docs/fig/*.svg (superseded ones -> ../docs/history/fig/)"""
import sys
sys.path.insert(0, '.')
from svgplot import Svg, gantt, SERIES, INK, INK2, MUTED, GRID

CRIT, OFF, EXT, RISK = SERIES[1], SERIES[0], '#b9b8b2', SERIES[7]
TOP, ACTIVE, NEXT, BUILD = SERIES[6], SERIES[0], SERIES[2], SERIES[3]


# ---------------------------------------------------------------------------------------------------------
# 1. The two-layer key
def keys(path):
    w, h = 1100, 520
    s = Svg(w, h)
    s.text(16, 26, 'A two-layer validator key (EIP-8450 leanXMSS)', size=15, fill=INK, weight='bold')
    s.text(16, 44, 'The registered public key commits only to the top layer. Each bottom tree is built when needed and '
                   'certified once by one top-layer one-time key.', size=11, fill=MUTED)
    s.rect(455, 62, 190, 30, INK, rx=4)
    s.text(550, 82, 'registered public key (32 B)', size=11, fill='#ffffff', anchor='middle', weight='bold')
    s.add(f'<path d="M550,98 L300,210 L800,210 Z" fill="{TOP}" fill-opacity="0.15" stroke="{TOP}" stroke-width="2"/>')
    s.text(550, 160, 'top layer: 65,536 one-time keys', size=11.5, fill=INK, anchor='middle', weight='bold')
    s.text(550, 177, 'built once, jointly (MPC); top key b certifies bottom tree b', size=10.5, fill=INK2, anchor='middle')
    leaves = [(360, 'bottom tree 1', ACTIVE, 'signing now'), (550, 'bottom tree 2', NEXT, 'ready'),
              (740, 'bottom tree 3', BUILD, 'being built')]
    for x, name, col, state in leaves:
        s.dot(x, 210, col, r=7)
        s.line(x, 217, x, 300, stroke=col, width=2, dash=None if col != BUILD else '5,4')
        s.text(x + 8, 262, 'certification', size=9.5, fill=INK2)
        s.text(x + 8, 274, '(computed once)', size=9.5, fill=MUTED)
        dash = ' stroke-dasharray="6,4"' if col == BUILD else ''
        s.add(f'<path d="M{x},300 L{x - 85},400 L{x + 85},400 Z" fill="{col}" fill-opacity="0.18" stroke="{col}" '
              f'stroke-width="2"{dash}/>')
        s.text(x, 372, name, size=11, fill=INK, anchor='middle', weight='bold')
        s.text(x, 388, state, size=10, fill=INK2, anchor='middle')
        s.text(x, 418, '65,536 one-time keys', size=10, fill=INK2, anchor='middle')
        s.text(x, 432, '(one per signature)', size=10, fill=MUTED, anchor='middle')
    s.text(840, 352, '… 65,536 bottom trees', size=11, fill=MUTED)
    s.text(840, 368, '= 2³² leaf indices', size=11, fill=MUTED)
    s.text(16, 470, 'Signature (2,404 B): the bottom one-time signature + its 16-level path, then the top certification '
                    '+ its 16-level path.', size=11, fill=INK2)
    s.text(16, 488, 'The certification is computed once per bottom tree and reused in every signature from it, so the '
                    'top secrets can stay cold.', size=11, fill=INK2)
    s.text(16, 506, 'A single tree of height 32 would sign in 1,460 B, but its key generation covers all 2³² one-time '
                    'keys up front.', size=11, fill=MUTED)
    s.save(path, 'Illustrative structure; EIP-8450 parameters (Keccak-256, 58 chains, 16-byte values).')


# ---------------------------------------------------------------------------------------------------------
# 2. Key generation pipeline: a steady background job
def pipeline(path):
    d = lambda x: (x + 1) * 1000  # days after the switch -> gantt units (one day of lead-in)
    W = 3.03
    lanes = [dict(label='SIGNING (PRAWNS, every 4 s slot)', header=True)]
    for k in range(4):
        lanes.append(dict(label=f'bottom tree {k + 1} in use', bars=[(d(k * W), d((k + 1) * W), NEXT, f'tree {k + 1}')]))
    lanes.append(dict(label='KEY GENERATION (background MPC)', header=True))
    lanes.append(dict(label='registration: top layer + proof of possession', bars=[(d(-0.6), d(-0.55), CRIT, '2–7 min, any time before')]))
    lanes.append(dict(label='at the switch: bottom tree 1', bars=[(d(-0.3), d(-0.224), CRIT, '36–109 min')]))
    for k in range(1, 4):
        start = (k - 1) * W + 0.3
        lanes.append(dict(label=f'build + certify bottom tree {k + 1}', bars=[(d(start), d(start + 0.076), OFF, '36–109 min')]))
    gantt(path, 'Key generation runs in the background, one bottom tree ahead',
          'Worst case shown: attesting every 4 s slot, one leaf per signature, so a tree lasts ~3 days. At today\'s '
          'once-per-epoch cadence a tree lasts ~5 months. Bars to scale at 200 Mbps, per validator.',
          lanes, xmax=d(12.2), xstep=1000, lane_h=26, w=1100,
          tickfmt=lambda v: 'switch' if round(v) == 1000 else ('' if v < 1000 else f'day {v / 1000 - 1:g}'),
          comment='tools/cost_model.py --primary',
          legend=[(CRIT, 'one-off'), (OFF, 'background MPC job'), (NEXT, 'signing with a bottom tree')],
          label_w=300)


# ---------------------------------------------------------------------------------------------------------
# 3. Validator lifecycle (two-layer keys)
STAGES = ['Cluster\nformation', 'Register\n(EIP-8450)', 'Dormant\n(BLS signs)', 'Switch\nfork',
          'Every\nsignature', 'New bottom\ntree', 'Operator\nchange']
ROWS = [  # label, first stage, last stage, colour, bar text
    ('Agree cluster config, threshold, operators', 0, 0, CRIT, 'minutes (as today)'),
    ('MPC: top layer + proof of possession', 1, 1, CRIT, '2–7 min @200M'),
    ('BLS-sign the registration, once', 1, 1, CRIT, 'one-shot'),
    ('Reshare top-layer shares', 2, 2, OFF, 'keys stay registered'),
    ('MPC: first bottom tree; top key certifies it', 3, 3, CRIT, '36–109 min @200M'),
    ('Agree message (QBFT, as today)', 4, 4, CRIT, '≤ ~200 ms'),
    ('Randomness: threshold PRF on QBFT commits', 4, 4, CRIT, 'no extra round'),
    ('Grind the randomizer (~2^20 Keccak)', 4, 4, CRIT, '~0.1 s CPU'),
    ('PRF shares → combine → publish', 4, 4, CRIT, '~1–2 KiB / node'),
    ('MPC: build next bottom tree (background)', 5, 5, OFF, '36–109 min @200M'),
    ('Reshare top layer; new set builds next tree', 6, 6, OFF, 'same key'),
    ('Never-sign-twice (leaves, certifications)', 1, 6, OFF, 'like a slashing DB'),
    ('Key material held per node', 1, 6, OFF, '≤ 0.55 GB per validator'),
]


def lifecycle(path):
    L, T, colw, rowh = 320, 96, 124, 30
    w = L + colw * len(STAGES) + 20
    h = T + rowh * len(ROWS) + 70
    s = Svg(w, h)
    s.text(16, 26, "A distributed validator's life with EIP-8450 keys", size=15, fill=INK, weight='bold')
    s.text(16, 44, 'Columns are lifecycle stages (not to scale). Orange = on the critical path to signing; '
                   'blue = background work.', size=11, fill=MUTED)
    for i, st in enumerate(STAGES):
        x = L + i * colw
        s.rect(x + 1, T - 40, colw - 2, 34, '#f3f2ef', rx=3)
        for k, line in enumerate(st.split('\n')):
            s.text(x + colw / 2, T - 26 + 13 * k, line, size=10.5, fill=INK, anchor='middle', weight='bold')
        s.line(x, T - 4, x, T + rowh * len(ROWS), stroke=GRID)
    for r, (label, a, b, col, txt) in enumerate(ROWS):
        y = T + r * rowh
        s.text(16, y + rowh * 0.65, label, size=11, fill=INK2)
        x0, x1 = L + a * colw + 3, L + (b + 1) * colw - 3
        s.rect(x0, y + 5, x1 - x0, rowh - 10, col, rx=3, opacity=0.9)
        s.text((x0 + x1) / 2, y + rowh * 0.66, txt, size=9.5, fill='#ffffff', anchor='middle')
    ly, lx = T + rowh * len(ROWS) + 30, L
    for col, lab in ((CRIT, 'on the critical path'), (OFF, 'background / off the critical path')):
        s.rect(lx, ly - 10, 14, 10, col, rx=2)
        s.text(lx + 19, ly - 1, lab, size=10.5, fill=INK2)
        lx += 40 + 6.4 * len(lab)
    s.save(path, 'Sources: EIP-8450, PRAWNS (ePrint 2026/2142), tools/cost_model.py --primary')


# ---------------------------------------------------------------------------------------------------------
# 4. One 4-second lean slot
def slot(path):
    P = [SERIES[6], SERIES[0], SERIES[2], SERIES[3], SERIES[4]]
    lanes = [
        dict(label='LEAN CONSENSUS SLOT (5 × 800 ms)', header=True),
        dict(label='protocol schedule', bars=[(0, 800, P[0], 'propose'), (800, 1600, P[1], 'attest'),
                                              (1600, 2400, P[2], 'aggregate'), (2400, 3200, P[3], 'confirm'),
                                              (3200, 4000, P[4], 'ingest')]),
        dict(label='DV ATTESTATION WITH PRAWNS', header=True),
        dict(label='agree on the message (QBFT)', bars=[(800, 1000, CRIT, 'QBFT')]),
        dict(label='rho = tPRF(msg) + i (shares on commits)', bars=[(1000, 1120, CRIT, 'grind 2^20, ~0.1 s')]),
        dict(label='each node: PRF shares (no hashing)', bars=[(1120, 1135, CRIT, '')]),
        dict(label='send shares to combiner (1 RTT)', bars=[(1135, 1220, CRIT, '')]),
        dict(label='combine, look up table, publish', bars=[(1220, 1320, CRIT, 'sign')]),
        dict(label='background: never-sign-twice record', bars=[(0, 4000, OFF, 'persisted before shares leave the node', 0.35)]),
        dict(label='IF WE HAD TO SIGN INSIDE MPC', header=True),
        dict(label='Keccak chains in MPC (72 rounds)', bars=[(1000, 4000, RISK, '→ 1.4–7 s at 20–100 ms RTT: misses the slot', 0.85)]),
        dict(label='rho grinding in MPC (2^20 Keccak)', bars=[(1000, 4000, RISK, '→ 5–15 GB of MPC traffic per signature', 0.85)]),
    ]
    gantt(path, 'One lean slot: where a threshold signature has to fit',
          'PRAWNS keeps all hashing off the slot\'s critical path; signing inside MPC cannot meet the 1.6 s aggregation point.',
          lanes, xmax=4000, xstep=400, vlines=[(800, 'attest'), (1600, 'aggregators')], lane_h=26, w=1100,
          comment='Durations for the PRAWNS path are illustrative (charon QBFT ~tens-hundreds of ms); MPC rows from tools/cost_model.py',
          legend=[(CRIT, 'critical path'), (OFF, 'background'), (RISK, 'does not fit')], label_w=300)


# ---------------------------------------------------------------------------------------------------------
# 5. Roadmap
def roadmap(path):
    m = lambda x: x * 1000
    lanes = [
        dict(label='ETHEREUM (external, dates unknown)', header=True),
        dict(label='registry fork: EIP-8450 or EIP-8483', bars=[(m(0), m(24), EXT, 'Draft → devnets → mainnet; dormant keys', 0.6)]),
        dict(label='switch fork: duties move to PQ keys', bars=[(m(12), m(24), EXT, 'duty set, cadence, aggregation', 0.6)]),
        dict(label='SPEC INPUT', header=True),
        dict(label='asks: dense allocation, VRF tree, replacement', bars=[(m(0), m(6), CRIT, 'EIP threads, pq branch')]),
        dict(label='threshold profile for EIP-8310 keystores', bars=[(m(1), m(6), OFF, 'with client teams')]),
        dict(label='BUILD: REGISTRATION', header=True),
        dict(label='charon: registration (BLS or owner hand-off)', bars=[(m(0), m(3), CRIT, 'dealer keys on devnets')]),
        dict(label='top-layer Keccak MPC + proof of possession', bars=[(m(1), m(8), CRIT, '2^12 range; PRSS/DN07')]),
        dict(label='VRF tree', bars=[(m(2), m(8), OFF, 'shared seed first, then MPC')]),
        dict(label='top-layer resharing', bars=[(m(6), m(12), OFF, 'operator changes while dormant')]),
        dict(label='BUILD: SIGNING', header=True),
        dict(label='bottom-tree MPC + PRAWNS signing + leaf allocator', bars=[(m(9), m(20), CRIT, 'as the switch fork takes shape')]),
        dict(label='threshold two-layer proof; Lean proofs', bars=[(m(4), m(16), OFF, 'PRAWNS + leanXMSS')]),
        dict(label='robustness / identifiable abort', bars=[(m(8), m(16), OFF, 'evict a faulty node')]),
        dict(label='SHIP', header=True),
        dict(label='audit; register on devnets, then mainnet', bars=[(m(8), m(14), CRIT, 'ready for the registry fork')]),
    ]
    gantt(path, 'The road to post-quantum distributed validators (illustrative, months from now)',
          'Orange = critical path. Grey = Ethereum timelines we do not control. Durations are engineering estimates.',
          lanes, xmax=m(24), xstep=m(3), lane_h=26, w=1100, tickfmt=lambda v: f'{v / 1000:g} mo',
          comment='Illustrative sequencing, not a commitment.',
          legend=[(CRIT, 'critical path'), (OFF, 'off the critical path'), (EXT, 'external dependency')], label_w=330)


# ---------------------------------------------------------------------------------------------------------
# 6. MPC upload per node against keys per node, for each near-term protocol option
def _bytes_per_leaf(n, t, chains=64):
    """MPC bytes each operator sends per one-time key in a t-of-n DKG with an honest-majority MPC (m = floor((n-1)/2)),
    collector mode: AND gates, Rerand, opening copies, and, when t-1 > m, the conversion from the signing sharing to the
    MPC sharing. Matches our measurements: 883,199 B measured against 881,624 modelled (2-of-3), and 1,110,804 against
    1,108,206 (3-of-4), both with 64 chains. Model from our design note on BFT shapes; collector traffic checked
    against threshold-lean-xmss's reshare."""
    from math import comb
    m = (n - 1) // 2
    steps = chains * 3 + 1                                         # hashes per one-time key: 3 per chain, plus the leaf
    G, W = steps * 36288, chains * 48 + 16                         # AND gates; public output bytes per key
    a = min(n - m - 1, (2 * n - m - 2) / n)                        # bits per AND per operator (peer or collector mode)
    return G * a / 8 + (n - m - 1) * W + m * comb(n, m) / n * W + comb(n, t - 1) * (t - 1 - m) / n * 16 * steps


def _gb_per_tree(n, t, chains=64):
    """GB each operator sends per 65,536 one-time keys (one tree's worth). chains: 58 in the two-layer leanXMSS,
    64 in the single-layer one (Dec 2026)."""
    return _bytes_per_leaf(n, t, chains) * 2 ** 16 / 1e9


def bandwidth(path):
    import math
    YEAR, TREE, OTHER = 365 * 86400, 2 ** 16, 560          # seconds, leaves per bottom tree, non-attestation sigs/yr
    epoch_round = (YEAR / 384 + OTHER) / TREE                   # PQ-Gasper, leaves per duty
    gasper_slot = (YEAR / 384 + 8 * YEAR / 12) / TREE           # PQ-Gasper, 8 fixed leaves per slot (`pq` branch)
    dc_dense = (YEAR / 12 + OTHER) / TREE                       # PQ-DC, a vote every 12 s, leaves per duty
    dc_slot = (YEAR / 12 + 8 * YEAR / 12) / TREE                # PQ-DC, plus 8 fixed leaves per slot
    options = [  # fixed colour order; dashes mark the layouts that reserve leaves they never use
        ('PQ-Gasper, dense', epoch_round, SERIES[0], None),
        ('PQ-DC (12 s), dense', dc_dense, SERIES[2], None),
        ('PQ-Gasper, sparse', gasper_slot, SERIES[1], '6 4'),
        ('PQ-DC (12 s), sparse', dc_slot, SERIES[3], '6 4'),
    ]
    clusters = [('3-of-4', _gb_per_tree(4, 3, 58), _gb_per_tree(4, 3, 58)),
                ('5-of-7', _gb_per_tree(7, 5, 58), _gb_per_tree(7, 5, 58))]
    mbps = lambda trees, gb, keys: keys * trees * gb * 8e3 / YEAR

    W_, H_ = 1100, 540
    L, T, B, gap, legend_w = 78, 112, 56, 84, 220
    pw = (W_ - L - legend_w - gap) / 2
    ph = H_ - T - B
    xlo, xhi, ylo, yhi = 0, 3, -2, 4                            # log10 bounds: 1..1000 keys, 0.01..10,000 Mbps
    s = Svg(W_, H_)
    s.text(L, 28, 'Extra upload each node needs to keep making a DV\'s signing keys, by protocol option', size=16, fill=INK,
           weight='bold')
    s.text(L, 48, 'Average extra bandwidth used to generate group validator keys. One key = one validator of up to 2048 ETH. '
                  'Log scales on both axes.', size=11, fill=MUTED)
    s.text(L, 64, 'Solid: leaves spent only on signatures actually made (dense). '
                  'Dashed: 8 leaves reserved for every type of duty in every slot (sparse).', size=11, fill=MUTED)
    for ci, (cname, gb_lo, gb_hi) in enumerate(clusters):
        x0 = L + ci * (pw + gap)
        X = lambda k: x0 + pw * (math.log10(k) - xlo) / (xhi - xlo)
        Y = lambda v: T + ph * (1 - (min(max(math.log10(v), ylo), yhi) - ylo) / (yhi - ylo))
        s.text(x0, T - 26, f'{cname} cluster', size=12, fill=INK, weight='bold')
        s.text(x0, T - 10, f'{gb_lo:.0f} GB to prepare each batch of 65,536 one-time keys', size=10, fill=MUTED)
        for e in range(ylo, yhi + 1):
            v = 10 ** e
            s.line(x0, Y(v), x0 + pw, Y(v), stroke=GRID)
            lab = {-2: '0.01 Mbps', -1: '0.1 Mbps', 0: '1 Mbps', 1: '10 Mbps', 2: '100 Mbps', 3: '1 Gbps',
                   4: '10 Gbps'}[e]
            s.text(x0 - 6, Y(v) + 4, lab, size=10, fill=MUTED, anchor='end')
        for k in (1, 10, 100, 1000):
            s.line(X(k), T, X(k), T + ph, stroke=GRID)
            s.text(X(k), T + ph + 16, f'{k:,}', size=10, fill=MUTED, anchor='middle')
        s.text(x0 + pw / 2, T + ph + 36, 'validator keys per node (1 key = one validator, up to 2048 ETH)', size=11,
               fill=INK2, anchor='middle')
        # budgets
        s.line(x0, Y(10), x0 + pw, Y(10), stroke=INK2, width=1, dash='3 3')
        s.text(x0 + 4, Y(10) - 5, 'spare upload on a standard node (~10 Mbps)', size=10, fill=INK2)
        s.line(x0, Y(1000), x0 + pw, Y(1000), stroke=INK2, width=1, dash='3 3')
        s.text(x0 + 4, Y(1000) - 5, 'a whole 1 Gbps port', size=10, fill=INK2)
        s.line(X(150), T, X(150), T + ph, stroke=INK2, width=1, dash='1 3')
        s.text(X(150) + 4, T + 12, '150 keys (~307k ETH)', size=10, fill=INK2)
        ks = [10 ** (i / 20) for i in range(0, 61)]
        for name, trees, color, dash in options:
            lo = [(X(k), Y(mbps(trees, gb_lo, k))) for k in ks]
            hi = [(X(k), Y(mbps(trees, gb_hi, k))) for k in ks]
            d = 'M' + ' L'.join(f'{x:.1f},{y:.1f}' for x, y in lo + hi[::-1]) + ' Z'
            s.add(f'<path d="{d}" fill="{color}" fill-opacity="0.14" stroke="none"/>')
            mid = [(X(k), Y(mbps(trees, math.sqrt(gb_lo * gb_hi), k))) for k in ks]
            s.path(mid, color, width=2, dash=dash)
            m150 = mbps(trees, math.sqrt(gb_lo * gb_hi), 150)
            s.dot(X(150), Y(m150), color, r=4)
    # legend with the 150-key value for each option, per cluster
    lx = W_ - legend_w + 8
    s.text(lx, T - 26, 'At 150 keys per node', size=12, fill=INK, weight='bold')
    y = T + 10
    for name, trees, color, dash in options:
        s.line(lx, y - 4, lx + 22, y - 4, stroke=color, width=3, dash=dash)
        s.text(lx + 30, y, name, size=11, fill=INK)
        for cname, gb_lo, gb_hi in clusters:
            y += 16
            a, b = mbps(trees, gb_lo, 150), mbps(trees, gb_hi, 150)
            fmt = lambda v: f'{v:,.0f}' if v >= 10 else f'{v:.1f}'
            s.text(lx + 30, y, f'{cname}: {fmt(a)}-{fmt(b)} Mbps', size=10, fill=INK2)
        y += 26
    s.text(lx, y + 6, 'PQ-Gasper: one attestation per', size=10, fill=MUTED)
    s.text(lx, y + 20, '6.4-min epoch. PQ-DC: a finality', size=10, fill=MUTED)
    s.text(lx, y + 34, 'vote every 12 s. Today\'s 2048-ETH', size=10, fill=MUTED)
    s.text(lx, y + 48, 'maximum; bigger keys shift lines left.', size=10, fill=MUTED)
    s.save(path, comment='Generated by tools/figs.py bandwidth(); traffic per tree from han0110/threshold-lean-xmss.')


# ---------------------------------------------------------------------------------------------------------
# 7. One layer or two: who pays, and when
def layers(path):
    import math
    YEAR = 365 * 86400
    schemes = [  # (label, signature bytes, aggregation throughput sig/s on leanVM's M4 Max benchmark, colour)
        ('two layers, stateless (today)', 2404, 2000, SERIES[0]),
        ('two layers, top layer pre-aggregated', 1200, 4000, SERIES[6]),
        ('single layer, height 32 (spec)', 1556, 3700, SERIES[2]),
    ]
    W_, H_ = 1100, 500
    L, T, B, gap = 70, 118, 70, 70
    pw = (W_ - L - 2 * gap - 20) / 3
    ph = H_ - T - B
    s = Svg(W_, H_)
    s.text(L, 28, 'One layer or two: the network pays per signature, the signer pays up front', size=16, fill=INK,
           weight='bold')
    s.text(L, 48, 'PQ-Gasper: one attestation per validator per epoch, 16 committees per slot. Proving uses leanVM\'s '
                  'benchmark (12-core M4 Max); a 16-thread node is about half as fast.', size=11, fill=MUTED)
    s.text(L, 64, 'Pre-aggregating the top layer gives the network about the single-layer cost; it adds published '
                  'top-layer certificates and a 0.5-1 GB cache per node.', size=11, fill=MUTED)

    def panel(i, title, sub, xs, xlo, xhi, ylo, yhi, xticks, yticks, xlab, ylab, ylog=False, xlog=True):
        x0 = L + i * (pw + gap)
        fx = (lambda v: math.log10(v)) if xlog else (lambda v: v)
        fy = (lambda v: math.log10(v)) if ylog else (lambda v: v)
        X = lambda v: x0 + pw * (fx(v) - fx(xlo)) / (fx(xhi) - fx(xlo))
        Y = lambda v: T + ph * (1 - (min(max(fy(v), fy(ylo)), fy(yhi)) - fy(ylo)) / (fy(yhi) - fy(ylo)))
        s.text(x0, T - 26, title, size=12, fill=INK, weight='bold')
        s.text(x0, T - 10, sub, size=10, fill=MUTED)
        for v, lab in yticks:
            s.line(x0, Y(v), x0 + pw, Y(v), stroke=GRID)
            s.text(x0 - 6, Y(v) + 4, lab, size=10, fill=MUTED, anchor='end')
        for v, lab in xticks:
            s.line(X(v), T, X(v), T + ph, stroke=GRID)
            s.text(X(v), T + ph + 16, lab, size=10, fill=MUTED, anchor='middle')
        s.text(x0 + pw / 2, T + ph + 34, xlab, size=11, fill=INK2, anchor='middle')
        return X, Y, x0

    ns = [10 ** (5 + i / 40) for i in range(0, 53)]          # 100k .. ~2M validators
    nt = [(1e5, '100k'), (3e5, '300k'), (1e6, '1M'), (2e6, '2M')]
    # 1. aggregator proving time per committee
    X, Y, x0 = panel(0, 'Aggregator proving per committee', 'must finish in the 2.4 s budget', ns, 1e5, 2e6, 0, 3,
                     nt, [(0, '0 s'), (1, '1 s'), (2, '2 s'), (3, '3 s')], 'active validators', 's', xlog=True)
    s.line(x0, Y(2.4), x0 + pw, Y(2.4), stroke=INK2, dash='3 3')
    s.text(x0 + 4, Y(2.4) - 5, '2.4 s proving budget', size=10, fill=INK2)
    for name, b, thr, c in schemes:
        s.path([(X(n), Y(n / 512 / thr)) for n in ns], c, width=2)
    # 2. attestation bytes per subnet per slot
    X, Y, x0 = panel(1, 'Attestation traffic per subnet', 'per slot, arriving in the ~1.8 s before aggregation',
                     ns, 1e5, 2e6, 0, 12, nt, [(0, '0 MB'), (4, '4 MB'), (8, '8 MB'), (12, '12 MB')],
                     'active validators', 'MB', xlog=True)
    s.line(x0, Y(50 / 8 * 1.8), x0 + pw, Y(50 / 8 * 1.8), stroke=INK2, dash='3 3')
    s.text(x0 + 4, Y(50 / 8 * 1.8) - 5, '50 Mbps for 1.8 s (devnet-2 small node)', size=10, fill=INK2)
    for name, b, thr, c in schemes:
        s.path([(X(n), Y(n / 512 * (b + 200) / 1e6)) for n in ns], c, width=2)
    # 3. DV key material to build before registering (3-of-4 DKG), per key, vs planned key lifetime
    gb = _gb_per_tree(4, 3, 64)
    lts = [10 ** (-1 + i / 20) for i in range(0, 41)]       # 0.1 .. 10 years
    X, Y, x0 = panel(2, 'DV keygen before registering, per key', '3-of-4 DKG; leaves per duty', lts, 0.1, 10, 0.1,
                     100000, [(0.1, '5 wk'), (1, '1 yr'), (10, '10 yr')],
                     [(0.1, '0.1 GB'), (10, '10 GB'), (1000, '1 TB'), (100000, '100 TB')], 'key lifetime built up front',
                     'GB', ylog=True)
    s.path([(X(l), Y(gb / 64)) for l in lts], SERIES[0], width=2)
    s.path([(X(l), Y((l * YEAR / 384 + 560 * l) / 2 ** 16 * gb)) for l in lts], SERIES[2], width=2)
    s.path([(X(l), Y((l * YEAR / 12 + 560 * l) / 2 ** 16 * gb)) for l in lts], SERIES[2], width=2, dash='6 4')
    s.text(X(0.12), Y(gb / 64) - 6, 'two layers: ~1 GB, then trees in the background', size=10, fill=INK2)
    # legend
    ly = H_ - 18
    lx = L
    for name, b, thr, c in schemes:
        s.line(lx, ly - 4, lx + 22, ly - 4, stroke=c, width=3)
        s.text(lx + 28, ly, f'{name} ({b:,} B)', size=11, fill=INK)
        lx += 70 + len(name) * 6.2
    s.line(lx, ly - 4, lx + 22, ly - 4, stroke=SERIES[2], width=3, dash='6 4')
    s.text(lx + 28, ly, 'single layer, 12 s finality', size=11, fill=INK)
    s.save(path, comment='Generated by tools/figs.py layers(); leanVM README benchmarks, threshold-lean-xmss traffic.')


# ---------------------------------------------------------------------------------------------------------
# 8. How long DKG takes for 3-year keys: keys per node x bandwidth available for MPC
def keygen_time(path):
    import math
    YEAR = 365 * 86400
    # A 3-year `gasper-v0` key (312,336 leaves, tlxmss src/layout.rs) at the measured 3-of-4 traffic of 160-bit
    # leanXMSS (leanVM bindings-v0.24.0-beta.1): 1.42 MB per leaf per operator (dkg-bench.md).
    LEAVES, MB_PER_LEAF = 312_336, 1.42
    trees = 1
    lo = hi = LEAVES * MB_PER_LEAF / 1e3                         # GB per key per operator
    keys = [1, 10, 50, 100, 150, 200]
    bws = [10, 25, 100, 500, 1000]                               # Mbps

    def fmt(sec):
        if sec < 3600: return f'{sec / 60:.0f} min'
        if sec < 2 * 86400: return f'{sec / 3600:.0f} h'
        if sec < 60 * 86400: return f'{sec / 86400:.0f} d'
        return f'{sec / 86400 / 30.4:.0f} mo'

    def tb(gb):
        return f'{gb / 1000:.1f} TB' if gb < 10000 else f'{gb / 1000:.0f} TB'

    # sequential single-hue ramp (light = quick, dark = slow), bucketed by the slow end
    ramp = ['#e8f1fb', '#c5dcf4', '#93bde9', '#5c98d9', '#2f6fb8', '#1c4c86']
    edges = [3600, 86400, 7 * 86400, 30 * 86400, 120 * 86400]     # 1 h, 1 d, 1 wk, 1 mo, 4 mo
    W_, H_ = 1000, 420
    L, T, cw, ch = 170, 120, 160, 44
    s = Svg(W_, H_)
    s.text(24, 30, 'How long a DV takes to make 3 years of keys', size=16, fill=INK, weight='bold')
    s.text(24, 50, 'Time for one operator, 3-of-4 cluster, 160-bit leanXMSS: a 3-year gasper-v0 key of 312,336 leaves, '
                   '~440 GB of MPC each (1.42 MB per leaf, measured).', size=11, fill=MUTED)
    s.text(24, 66, 'Under each key count: the total data each operator sends. Upload-bound; at 1 Gbps round trips can dominate (dkg-bench).',
           size=11, fill=MUTED)
    s.text(L + cw * len(bws) / 2, T - 26, 'upload available for key generation', size=11, fill=INK2, anchor='middle')
    for j, b in enumerate(bws):
        s.text(L + cw * j + cw / 2, T - 8, f'{b} Mbps' if b < 1000 else '1 Gbps', size=12, fill=INK, anchor='middle',
               weight='bold')
    s.text(24, T - 8, 'keys per node', size=11, fill=INK2)
    for i, k in enumerate(keys):
        y = T + ch * i
        s.text(L - 14, y + 19, f'{k}' + '', size=12, fill=INK, anchor='end',
               weight='bold')
        s.text(L - 14, y + 34, f'{tb(k * lo * trees)} sent', size=10, fill=INK2, anchor='end')
        for j, b in enumerate(bws):
            a, c = (k * g * trees * 8 / (b / 1000) for g in (lo, hi))
            idx = sum(c > e for e in edges)
            fill = ramp[idx]
            s.rect(L + cw * j + 1, y + 1, cw - 2, ch - 2, fill, rx=4)
            ink = '#ffffff' if idx >= 4 else INK
            s.text(L + cw * j + cw / 2, y + ch / 2 + 5, f'{fmt(a)}', size=13, fill=ink, anchor='middle',
                   weight='bold')
    ly = T + ch * len(keys) + 26
    labels = ['under 1 h', 'under 1 day', 'under 1 week', 'under 1 month', 'under 4 months', 'longer']
    x = L
    for c, lab in zip(ramp, labels):
        s.rect(x, ly - 10, 14, 12, c, rx=2)
        s.text(x + 20, ly, lab, size=11, fill=INK2)
        x += 120
    s.save(path, comment='Generated by tools/figs.py keygen_time(); measured 3-of-4 traffic per leaf at leanVM bindings-v0.24.0-beta.1.')


# ---------------------------------------------------------------------------------------------------------
# Measured: our threshold leanXMSS DKG (a fork of han0110/threshold-lean-xmss on single-layer leanXMSS), 2-of-3.
BENCH = '../data/dkg-bench'
B3Y = 2 ** 18                                                    # leaves of a ~3-year key (248k needed, next power of 2)


def _bench_rows():
    import csv
    rows = []
    for f in ('scale', '3yr', 'latency', 'lowrtt'):
        rows += list(csv.DictReader(open(f'{BENCH}/{f}.csv')))
    for r in rows:
        for k in ('leaves', 'concurrency'):
            r[k] = int(r[k])
        for k in ('upload_mbps', 'rtt_ms', 'dkg_wall_s', 'sent_bytes_max', 'peak_rss_bytes_max', 'sign_ms_median'):
            r[k] = float(r[k])
    return rows


def _bench_model(rows):
    """Fits T = max(upload, hypot(compute, round trips)) to the runs. Compute is seconds per leaf of the largest unshaped
    run (all 3 operators on one 12-vCPU host); upload is the measured bytes per leaf; round trips are k per wave of
    batches in flight, k fitted as the median over the RTT-only runs. Compute and round trips overlap only partly, and
    their quadrature sum matches every run within ~5%."""
    import math
    import statistics
    plain = [r for r in rows if not r['upload_mbps'] and not r['rtt_ms']]
    big = max(plain, key=lambda r: r['leaves'])
    compute = big['dkg_wall_s'] / big['leaves']
    per_leaf = big['sent_bytes_max'] / big['leaves']
    batches = lambda leaves: leaves / 2 + leaves / 128           # chain batches of 128 + key batches of 128
    ks = []
    for r in rows:
        if r['rtt_ms'] >= 15 and not r['upload_mbps']:
            lat = math.sqrt(max(r['dkg_wall_s'] ** 2 - (compute * r['leaves']) ** 2, 0))
            ks.append(lat / (batches(r['leaves']) / r['concurrency'] * r['rtt_ms'] / 1e3))
    k = statistics.median(ks)

    def time(leaves, mbps, rtt_ms, conc=144, compute_scale=1.0):
        c = compute * leaves * compute_scale
        b = per_leaf * leaves * 8 / (mbps * 1e6) if mbps else 0
        lat = k * batches(leaves) / conc * rtt_ms / 1e3
        t = max(b, math.hypot(c, lat))
        why = 'B' if b >= math.hypot(c, lat) else ('L' if lat > c else 'C')
        return t, why
    return time, compute, per_leaf, k


def _fmt_time(sec):
    if sec < 90: return f'{sec:.0f} s'
    if sec < 3600: return f'{sec / 60:.0f} min'
    if sec < 2 * 86400: return f'{sec / 3600:.1f} h'
    if sec < 60 * 86400: return f'{sec / 86400:.0f} d'
    return f'{sec / 86400 / 30.4:.0f} mo'


def bench_scaling(path):
    import math
    rows = _bench_rows()
    plain = sorted((r for r in rows if not r['upload_mbps'] and not r['rtt_ms']), key=lambda r: r['leaves'])
    _, compute, per_leaf, _ = _bench_model(rows)
    model_gb = _bytes_per_leaf(3, 2, 64) / 1e9                   # pqdv's traffic model, GB per leaf
    W_, H_ = 1000, 470
    L, T, B, gap = 80, 112, 80, 90
    pw, ph = (W_ - L - gap - 30) / 2, H_ - T - B
    s = Svg(W_, H_)
    s.text(24, 30, 'Our 2-of-3 DKG, measured: cost grows linearly with the leaves of the key', size=16, fill=INK,
           weight='bold')
    s.text(24, 50, 'Dealerless, single-layer leanXMSS (64 chains). Three operators on one 12-vCPU host, no link '
                   'emulation, 24 batches in flight; each key signed and verified.', size=11,
           fill=MUTED)
    s.text(24, 66, f'A ~3-year key ({B3Y:,} leaves) took {plain[-1]["dkg_wall_s"] / 60:.1f} min, sent '
                   f'{plain[-1]["sent_bytes_max"] / 1e9:.0f} GB per operator and peaked at '
                   f'{plain[-1]["peak_rss_bytes_max"] / 1e9:.1f} GB of RAM; all 16 test signatures verified.',
           size=11, fill=MUTED)
    lo, hi = 2 ** 10, 2 ** 18
    X = lambda x0, v: x0 + pw * (math.log2(v) - 10) / 8
    xt = [2 ** i for i in (10, 12, 14, 16, 18)]
    xl = {1024: '1k', 4096: '4k', 16384: '16k', 65536: '65k', 262144: '262k'}

    def panel(x0, title, ys, yticks, ylabel, fmt, model=None, model_label=''):
        ylo, yhi = yticks[0], yticks[-1]
        Y = lambda v: T + ph * (1 - (math.log10(v) - math.log10(ylo)) / (math.log10(yhi) - math.log10(ylo)))
        s.text(x0, T - 16, title, size=12, fill=INK, weight='bold')
        for v in yticks:
            s.line(x0, Y(v), x0 + pw, Y(v))
            s.text(x0 - 8, Y(v) + 4, fmt(v), size=10, fill=MUTED, anchor='end')
        for v in xt:
            s.text(X(x0, v), T + ph + 16, xl[v], size=10, fill=MUTED, anchor='middle')
        s.text(x0 + pw / 2, T + ph + 36, 'leaves in the key (one per signature)', size=11, fill=INK2, anchor='middle')
        s.text(x0 - 60, T - 16 + 0, '', size=10)
        if model:
            s.path([(X(x0, v), Y(model(v))) for v in (lo, hi)], SERIES[6], width=2, dash='6 4')
            s.text(X(x0, 2 ** 13), Y(model(2 ** 13)) - 10, model_label, size=10, fill=INK2, anchor='middle')
        pts = [(X(x0, l), Y(v)) for l, v in ys]
        s.path(pts, SERIES[0], width=2)
        for x, y in pts:
            s.dot(x, y, SERIES[0], r=4)
        s.text(x0, T + ph + 56, ylabel, size=10, fill=MUTED)
    data_t = [(r['leaves'], r['dkg_wall_s']) for r in plain]
    panel(L, 'DKG wall time', data_t, [1, 10, 100, 1000, 10000], 'measured; seconds, log scale',
          lambda v: _fmt_time(v))
    data_b = [(r['leaves'], r['sent_bytes_max'] / 1e9) for r in plain]
    panel(L + pw + gap, 'Data each operator sends', data_b, [0.1, 1, 10, 100, 1000], 'measured (dots) and pqdv\'s '
          'traffic formula (dashed); GB, log scale', lambda v: f'{v:g} GB', model=lambda l: model_gb * l,
          model_label=f'model: {model_gb * 1e6:.0f} KB per leaf')
    lx = L
    s.line(lx, H_ - 14, lx + 22, H_ - 14, SERIES[0], width=3)
    s.text(lx + 28, H_ - 10, f'measured: {compute * 1e3:.1f} ms and {per_leaf / 1e3:.0f} KB per leaf at the largest key',
           size=11, fill=INK)
    s.line(lx + 420, H_ - 14, lx + 442, H_ - 14, SERIES[6], width=3, dash='6 4')
    s.text(lx + 448, H_ - 10, 'pqdv traffic model, 2-of-3, 64 chains', size=11, fill=INK)
    s.save(path, comment='Generated by tools/figs.py bench_scaling() from data/dkg-bench/*.csv.')


def bench_latency(path):
    rows = _bench_rows()
    time, *_ = _bench_model(rows)
    lat = [r for r in rows if r['leaves'] == 1024 and not r['upload_mbps']]
    W_, H_ = 1000, 470
    L, T, B = 90, 112, 80
    pw, ph = W_ - L - 210, H_ - T - B
    s = Svg(W_, H_)
    s.text(24, 30, 'At real cluster latencies the DKG waits on round trips; more batches in flight hide them',
           size=16, fill=INK, weight='bold')
    s.text(24, 50, '2-of-3, a 1,024-leaf key, emulated RTT, no bandwidth cap. A batch of 128 chains needs ~200 MPC '
                   'rounds, so time = waves of batches x ~100 round trips.', size=11, fill=MUTED)
    s.text(24, 66, 'Batches in flight cost RAM: ~1 GB per operator at 24, ~1.8 GB at 96. The Lido/Obol cluster '
                   'average RTT is 140 ms; Lido Simple DVT recommends under 235 ms.', size=11, fill=MUTED)
    xmax, ymax = 300, 700
    X = lambda v: L + pw * v / xmax
    Y = lambda v: T + ph * (1 - v / ymax)
    for v in range(0, ymax + 1, 100):
        s.line(L, Y(v), L + pw, Y(v))
        s.text(L - 8, Y(v) + 4, f'{v} s', size=10, fill=MUTED, anchor='end')
    for v in (0, 50, 100, 140, 200, 235, 280):
        s.text(X(v), T + ph + 16, f'{v}', size=10, fill=MUTED, anchor='middle')
    s.text(L + pw / 2, T + ph + 36, 'round-trip time between operators (ms)', size=11, fill=INK2, anchor='middle')
    for v in (140, 235):
        s.line(X(v), T, X(v), T + ph, stroke='#b9b8b2', dash='3 3')
    s.text(X(140) + 4, T + 12, 'Lido/Obol average', size=10, fill=INK2)
    s.text(X(235) + 4, T + 12, 'Simple DVT limit', size=10, fill=INK2)
    plain = [r for r in rows if r['leaves'] == 1024 and not r['upload_mbps'] and not r['rtt_ms']][0]['dkg_wall_s']
    for conc, colour in ((24, SERIES[1]), (96, SERIES[0])):
        pts = [(0, plain)] + sorted((r['rtt_ms'], r['dkg_wall_s']) for r in lat if r['concurrency'] == conc and r['rtt_ms'])
        s.path([(X(a), Y(b)) for a, b in pts], colour, width=2)
        for a, b in pts:
            s.dot(X(a), Y(b), colour, r=4)
        a, b = pts[-1]
        s.text(X(a) + 10, Y(b) + 4, f'{conc} batches in flight: {b:.0f} s', size=11, fill=INK)
    s.line(L, H_ - 14, L + 22, H_ - 14, SERIES[1], width=3)
    s.text(L + 28, H_ - 10, '24 in flight (default)', size=11, fill=INK)
    s.line(L + 200, H_ - 14, L + 222, H_ - 14, SERIES[0], width=3)
    s.text(L + 228, H_ - 10, '96 in flight', size=11, fill=INK)
    s.save(path, comment='Generated by tools/figs.py bench_latency() from data/dkg-bench/latency.csv.')


def bench_inflight(path):
    import math
    rows = [r for r in _bench_rows() if r['leaves'] == 4096 and not r['upload_mbps']]
    floor = [r for r in rows if not r['rtt_ms']][0]['dkg_wall_s']
    W_, H_ = 1000, 470
    L, T, B = 90, 112, 80
    pw, ph = W_ - L - 230, H_ - T - B
    s = Svg(W_, H_)
    s.text(24, 30, 'More batches in flight hide round trips until compute is the limit', size=16, fill=INK,
           weight='bold')
    s.text(24, 50, '2-of-3, a 4,096-leaf key, emulated RTT. Each batch of 128 chains in flight costs ~14 MB of RAM per '
                   'operator: 2.3 GB at 144.', size=11, fill=MUTED)
    s.text(24, 66, 'Dashed: the same key with no RTT, three operators sharing one 12-vCPU host (plus another job), the '
                   'compute floor here.', size=11, fill=MUTED)
    xs = [24, 48, 96, 144]
    X = lambda v: L + pw * (v - 24) / (144 - 24)
    ymax = 320
    Y = lambda v: T + ph * (1 - v / ymax)
    for v in range(0, ymax + 1, 50):
        s.line(L, Y(v), L + pw, Y(v))
        s.text(L - 8, Y(v) + 4, f'{v} s', size=10, fill=MUTED, anchor='end')
    for v in xs:
        s.text(X(v), T + ph + 16, f'{v}', size=10, fill=MUTED, anchor='middle')
    s.text(L + pw / 2, T + ph + 36, 'batches in flight per operator', size=11, fill=INK2, anchor='middle')
    s.line(L, Y(floor), L + pw, Y(floor), stroke=INK2, dash='6 4')
    s.text(L + pw + 10, Y(floor) + 4, f'compute floor: {floor:.0f} s', size=11, fill=INK)
    for rtt, colour in ((35, SERIES[1]), (15, SERIES[0]), (3, SERIES[2])):
        pts = sorted((r['concurrency'], r['dkg_wall_s']) for r in rows if r['rtt_ms'] == rtt)
        s.path([(X(a), Y(b)) for a, b in pts], colour, width=2)
        for a, b in pts:
            s.dot(X(a), Y(b), colour, r=4)
        a, b = pts[0]
        s.text(X(a) + 10, Y(b) - 8, f'{rtt} ms RTT', size=11, fill=INK)
    x = L
    for rtt, colour in ((3, SERIES[2]), (15, SERIES[0]), (35, SERIES[1])):
        s.line(x, H_ - 14, x + 22, H_ - 14, colour, width=3)
        s.text(x + 28, H_ - 10, f'{rtt} ms RTT', size=11, fill=INK)
        x += 140
    s.save(path, comment='Generated by tools/figs.py bench_inflight() from data/dkg-bench/lowrtt.csv.')


def _heat(s, L, T, cw, ch, rows_, cols, cell, row_label, col_label, col_title, row_title):
    ramp = ['#e8f1fb', '#c5dcf4', '#93bde9', '#5c98d9', '#2f6fb8', '#1c4c86']
    edges = [3600, 86400, 7 * 86400, 30 * 86400, 120 * 86400]
    s.text(L + cw * len(cols) / 2, T - 26, col_title, size=11, fill=INK2, anchor='middle')
    s.text(24, T - 8, row_title, size=11, fill=INK2)
    for j, c in enumerate(cols):
        s.text(L + cw * j + cw / 2, T - 8, col_label(c), size=12, fill=INK, anchor='middle', weight='bold')
    for i, r in enumerate(rows_):
        y = T + ch * i
        s.text(L - 14, y + ch / 2 + 5, row_label(r), size=12, fill=INK, anchor='end', weight='bold')
        for j, c in enumerate(cols):
            sec, why = cell(r, c)
            idx = sum(sec > e for e in edges)
            s.rect(L + cw * j + 1, y + 1, cw - 2, ch - 2, ramp[idx], rx=4)
            ink = '#ffffff' if idx >= 4 else INK
            s.text(L + cw * j + cw / 2, y + ch / 2 + 1, _fmt_time(sec), size=13, fill=ink, anchor='middle',
                   weight='bold')
            s.text(L + cw * j + cw / 2, y + ch / 2 + 15, {'B': 'bandwidth', 'L': 'latency', 'C': 'compute'}[why],
                   size=9, fill=ink, anchor='middle')
    ly = T + ch * len(rows_) + 26
    x = L
    for c, lab in zip(ramp, ['under 1 h', 'under 1 day', 'under 1 week', 'under 1 month', 'under 4 months', 'longer']):
        s.rect(x, ly - 10, 14, 12, c, rx=2)
        s.text(x + 20, ly, lab, size=11, fill=INK2)
        x += 120


def bench_heat_link(path):
    time, *_ = _bench_model(_bench_rows())
    # Han's 2-of-3 runs, one 8-vCPU c4-highmem-8 per operator: 2^16 keys in 2.5 min at 58 chains (his README).
    own = 2.5 * 60 / 2 ** 16 * 64 / 58 / _bench_model(_bench_rows())[1]
    mbps, rtts = [25, 100, 1000, -1000], [3, 15, 35, 65, 140]
    s = Svg(1000, 420)
    s.text(24, 30, 'How long one ~3-year key takes, by link: modelled from our measurements', size=16, fill=INK,
           weight='bold')
    s.text(24, 50, f'2-of-3 DKG of {B3Y:,} leaves, 144 batches in flight (~2.3 GB RAM per operator), fitted to our '
                   'runs. RTTs span mainnet DV clusters: 3 ms co-located, 15-38 ms', size=11, fill=MUTED)
    s.text(24, 66, 'most large clusters, 140 ms the slow tail. Compute is three operators sharing one '
                   '12-vCPU host; the last row uses Han\'s 8-vCPU-per-operator runs (~3.5x).', size=11, fill=MUTED)
    _heat(s, 230, 120, 150, 50, mbps, rtts,
          lambda m, r: time(B3Y, abs(m), r, compute_scale=own if m < 0 else 1.0),
          lambda m: '1 Gbps, own 8-vCPU host' if m < 0 else (f'{m} Mbps' if m < 1000 else '1 Gbps'),
          lambda r: f'{r} ms RTT',
          'round-trip time between operators', 'upload')
    s.save(path, comment='Generated by tools/figs.py bench_heat_link() from data/dkg-bench/*.csv.')


def bench_heat_keys(path):
    time, *_ = _bench_model(_bench_rows())
    keys, mbps = [1, 10, 50, 100, 150, 200], [25, 100, 500, 1000]
    s = Svg(1000, 470)
    s.text(24, 30, 'How long a node takes to make ~3 years of keys for its validators, from our measurements',
           size=16, fill=INK, weight='bold')
    s.text(24, 50, f'2-of-3 DKG, {B3Y:,} leaves per key, 35 ms RTT (a typical large mainnet cluster), 144 batches '
                   'in flight; keys made one after another.', size=11, fill=MUTED)
    s.text(24, 66, 'Larger clusters send more: 3-of-4 is ~1-1.5x and 5-of-7 ~2x the traffic of 2-of-3 (pqdv '
                   'model), and their MPC needs a step our code does not have yet.', size=11, fill=MUTED)
    _heat(s, 190, 120, 180, 44, keys, mbps, lambda k, m: (lambda t: (k * t[0], t[1]))(time(B3Y, m, 35)),
          lambda k: f'{k}' + '', lambda m: f'{m} Mbps' if m < 1000 else '1 Gbps',
          'upload available for key generation', 'keys per node')
    s.save(path, comment='Generated by tools/figs.py bench_heat_keys() from data/dkg-bench/*.csv.')


def attestation_timing(path):
    """A DV's attestation after the 3.0 s due time. Izar has no aggregation; charon publishes until 55% of the slot
    (6.6 s at 12 s slots), far right of the plotted range.
    BLS (measured): a 4-of-6 charon v2.0.0-rc2 cluster on Sepolia (Glamsterdam), co-located (2.6 ms RTT), last 24 h:
    broadcast 27 ms after the due time at p50, 49 ms at p90; BN attestation_data 14 ms p50.
    PQ rows: our charon spike (QBFT + tlxmss via cgo, 3-of-4, emulated delay): QBFT decides in 55 ms at 17.5 ms one-way
    (35 ms RTT); signature at all nodes 124 ms with round 1 on COMMIT, 145 ms with two separate rounds. The 140 ms RTT
    rows scale the hops (3 for QBFT, 1 or 2 for signing) and keep the measured compute. Modelled BLS rows: fetch, 3 QBFT
    hops, one partial-signature hop, ~3 ms to aggregate."""
    F, Q, S, X, B = SERIES[6], SERIES[0], SERIES[2], SERIES[3], SERIES[1]
    fetch = 14
    def pq_rows(rtt, commit_ride):
        one_way = rtt / 2
        decide = 3 * one_way + 2.2                     # 3 hops; at 17.5 ms one-way the spike measured 54.7 ms
        compute = 124 - 54.7 - 17.5                    # spike: round-2 hop plus Rust (grind, shares, fsync, combine, verify)
        t1 = fetch + decide
        bars = [(0, fetch, F, ''), (fetch, t1, Q, 'QBFT' + (' + round 1' if commit_ride else ''))]
        if not commit_ride:
            bars.append((t1, t1 + one_way, X, 'r1'))
            t1 += one_way
        bars.append((t1, t1 + one_way + compute, S, 'round 2 + compute'))
        end = t1 + one_way + compute
        bars.append((end, end + 5, B, f'{end + 5:.0f} ms'))
        return bars
    def bls_rows(rtt):
        one_way = rtt / 2
        t1 = fetch + 3 * one_way + 2.2
        end = t1 + one_way + 3                         # one partial-signature hop, aggregate
        return [(0, fetch, F, ''), (fetch, t1, Q, 'QBFT'), (t1, end, S, ''), (end, end + 5, B, f'{end + 5:.0f} ms')]
    lanes = [
        dict(label='BLS TODAY (measured, then modelled)', header=True),
        dict(label='Sepolia 4-of-6, 2.6 ms RTT, p50 (p90 ×)', bars=[(0, 27, Q, '27 ms')], marks=[(49, '')]),
        dict(label='35 ms RTT (modelled)', bars=bls_rows(35)),
        dict(label='140 ms RTT (modelled)', bars=bls_rows(140)),
        dict(label='POST-QUANTUM, PRAWNS (spike, 3-of-4)', header=True),
        dict(label='35 ms RTT, two rounds after agreement', bars=pq_rows(35, False)),
        dict(label='35 ms RTT, round 1 on QBFT COMMIT', bars=pq_rows(35, True)),
        dict(label='140 ms RTT, two rounds after agreement', bars=pq_rows(140, False)),
        dict(label='140 ms RTT, round 1 on QBFT COMMIT', bars=pq_rows(140, True)),
        dict(label='IF QBFT NEEDS A SECOND ROUND', header=True),
        dict(label='round 1 times out at +1 s (any scheme, BLS too)', bars=[(0, 1000, OFF, 'round 1 timeout', 0.5),
                                                                          (1000, 1200, Q, ''), (1200, 1280, S, '1.28 s')]),
    ]
    gantt(path, 'A DV attestation after its due time: BLS today against post-quantum PRAWNS',
          'Milliseconds after the 3.0 s due time (12 s slots); charon publishes until 6.6 s, off the right edge. PQ rows: our charon spike.',
          lanes, xmax=2100, xstep=300, vlines=[], lane_h=26, w=1100,
          tickfmt=lambda v: f'{v:.0f} ms',
          comment='Generated by tools/figs.py attestation_timing(); BLS from Obol monitoring (Sepolia, 24 h); PQ from the '
                  'charon spike (testutil/pqspike) with the tlxmss library.',
          legend=[(F, 'BN fetch'), (Q, 'QBFT agreement'), (X, 'extra signing round'), (S, 'signing round + compute'),
                  (B, 'broadcast')], label_w=330)


def hot_path(path):
    """An attestation's hot path once the VC has the data: solo BLS, a BLS DV and a PQ DV (3-of-4), in ms.
    CPU, medians, all measured 2026-12-29 on one AMD Ryzen 5 3600 (12 threads), shared with other jobs:
    - BLS (herumi via charon tbls, Go benchmark, 3 runs): sign 0.41 ms, verify 1.16 ms (a partial 1.13 ms),
      threshold aggregate of 3 partials 0.35 ms. charon verifies its VC's partial (validatorapi), each peer partial
      (parsigex) and the aggregate (sigagg).
    - PQ (tlxmss signing_step_timings, release, 3 runs, 64 leaves): round 2 for the first quorum, with the randomizer
      search and the durable leaf record, 24.3 ms; each further quorum 0.15 ms (scratch run; no second write);
      combine 10.5 ms; verify 0.042 ms. Quieter runs earlier gave 16-18 ms and 8-9 ms.
    - Network: one hop is half the RTT; serialising a partial at 100 Mbps is 0.008 ms (96 B) or 0.18 ms (2,264 B).
    - Context strip: charon readiness test at 12 s slots on the same host family (mock VCs asking at the due time):
      combined 3.10 s p50, 4.26 s max, against charon's 6.6 s deadline."""
    SIGN, HOP, CHARON = SERIES[0], SERIES[1], SERIES[2]
    bls_sign, bls_ver, bls_agg = 0.41, 1.13, 0.35
    bls_ver_agg = 1.16
    pq_r2 = 24.3 + 2 * 0.15                          # first quorum + two more, as a duty lists up to 3
    pq_comb = 10.5 + 0.042
    ser_bls, ser_pq = 96 * 8 / 100e6 * 1e3, 2264 * 8 / 100e6 * 1e3

    def bls_dv(rtt):
        t = 0.0
        segs = []
        for d, c in [(bls_sign, SIGN), (bls_ver, CHARON), (rtt / 2 + ser_bls, HOP), (bls_ver + bls_agg + bls_ver_agg, CHARON)]:
            segs.append((t, t + d, c))
            t += d
        return segs, t

    def pq_dv(rtt):
        t = 0.0
        segs = []
        for d, c in [(pq_r2, SIGN), (rtt / 2 + ser_pq, HOP), (pq_comb, CHARON)]:
            segs.append((t, t + d, c))
            t += d
        return segs, t

    lanes = [('Solo validator, BLS', [(0, bls_sign, SIGN)], bls_sign)]
    for rtt, head in [(35, '35 ms RTT (typical mainnet cluster)'), (140, '140 ms RTT, the slow tail')]:
        lanes.append((head, None, None))
        segs, tot = bls_dv(rtt)
        lanes.append(('BLS distributed validator', segs, tot))
        segs, tot = pq_dv(rtt)
        lanes.append(('PQ distributed validator', segs, tot))

    w, L, R = 1000, 260, 90
    pw = w - L - R
    lane_h, T = 26, 88
    xmax = 120.0
    X = lambda v: L + pw * min(max(v, 0), xmax) / xmax
    top_bottom = T + lane_h * len(lanes)
    strip_T = top_bottom + 92
    strip_lanes = 2
    sxmax = 12.0
    SX = lambda v: L + pw * min(max(v, 0), sxmax) / sxmax
    strip_bottom = strip_T + lane_h * strip_lanes
    h = strip_bottom + 96
    s = Svg(w, h)
    s.text(16, 26, 'A PQ distributed validator adds about 30 ms to an attestation, against seconds of slack', size=15,
           fill=INK, weight='bold')
    s.text(16, 44, 'Hot path once the validator client has the data. 3-of-4, CPU medians on one desktop CPU, one hop is '
           'half the RTT.', size=11, fill=MUTED)
    s.text(16, 59, 'Publishing to the beacon node is the same for all three and not shown.', size=11, fill=MUTED)
    v = 0
    while v <= xmax + 1e-9:
        s.line(X(v), T - 6, X(v), top_bottom, stroke=GRID)
        s.text(X(v), top_bottom + 16, f'{v:.0f} ms', size=10, fill=MUTED, anchor='middle')
        v += 20
    for i, (label, segs, tot) in enumerate(lanes):
        y = T + i * lane_h
        if segs is None:
            s.text(16, y + lane_h * 0.68, label, size=11.5, fill=INK, weight='bold')
            continue
        s.text(16, y + lane_h * 0.66, label, size=11, fill=INK2)
        for x0, x1, col in segs:
            wpx = X(x1) - X(x0)
            if wpx >= 3:
                s.rect(X(x0) + 1, y + 5, wpx - 2, lane_h - 10, col, rx=3)
            else:
                s.rect(X(x0), y + 5, max(wpx, 1.2), lane_h - 10, col, rx=0)
        s.text(X(tot) + 6, y + lane_h * 0.66, f'{tot:.1f} ms' if tot < 10 else f'{tot:.0f} ms', size=10.5, fill=INK,
               weight='bold')
    lx = L
    for col, lab in [(SIGN, 'validator client signs'), (HOP, 'one network hop'), (CHARON, 'charon verifies or combines')]:
        s.rect(lx, top_bottom + 30, 14, 10, col, rx=2)
        s.text(lx + 19, top_bottom + 39, lab, size=10.5, fill=INK2)
        lx += 34 + 6.2 * len(lab)

    s.text(16, strip_T - 22, 'The same against a 12 s slot (seconds)', size=11.5, fill=INK, weight='bold')
    v = 0
    while v <= sxmax + 1e-9:
        s.line(SX(v), strip_T - 6, SX(v), strip_bottom, stroke=GRID)
        s.text(SX(v), strip_bottom + 16, f'{v:g} s', size=10, fill=MUTED, anchor='middle')
        v += 1
    for vx, vl in [(3.0, 'attestation due 3 s'), (6.6, "charon's deadline 6.6 s")]:
        s.line(SX(vx), strip_T - 10, SX(vx), strip_bottom + 4, stroke=INK2, width=1.5, dash='5,4')
        s.text(SX(vx) + 4, strip_T - 8, vl, size=10, fill=INK2)
    y = strip_T
    s.text(16, y + lane_h * 0.66, 'Readiness test, 12 s slots (measured)', size=11, fill=INK2)
    s.rect(SX(0) + 1, y + 5, SX(3.10) - SX(0) - 2, lane_h - 10, MUTED, rx=3, opacity=0.45)
    mx = SX(4.26)
    s.add(f'<path d="M{mx-5:.1f},{y+5} L{mx+5:.1f},{y+lane_h-5} M{mx+5:.1f},{y+5} L{mx-5:.1f},{y+lane_h-5}" '
          f'stroke="{INK}" stroke-width="2"/>')
    s.text(SX(3.10) - 6, y + lane_h * 0.66, 'combined 3.10 s (p50)', size=10, fill=INK, anchor='end')
    s.text(mx + 9, y + lane_h * 0.66, '4.26 s worst case', size=10, fill=INK)
    y = strip_T + lane_h
    s.text(16, y + lane_h * 0.66, 'PQ DV hot path at 140 ms RTT', size=11, fill=INK2)
    segs, tot = pq_dv(140)
    for x0, x1, col in segs:
        s.rect(SX(3.0 + x0 / 1000), y + 5, max(SX(3.0 + x1 / 1000) - SX(3.0 + x0 / 1000), 1.2), lane_h - 10, col)
    s.text(SX(3.0 + tot / 1000) + 6, y + lane_h * 0.66, f'{tot:.0f} ms after the due time', size=10, fill=INK)
    s.text(16, h - 34, 'With real Silver validator clients on all four nodes (8 s slots), the combined signature lands '
           '835 ms after slot start at the median:', size=10.5, fill=INK2)
    s.text(16, h - 18, 'Silver signs when the block arrives, not at the due time.', size=10.5, fill=INK2)
    s.save(path, 'Generated by tools/figs.py hot_path(); BLS from charon tbls benchmarks, PQ from tlxmss '
                 'signing_step_timings, 2026-12-29, AMD Ryzen 5 3600; the context strip from charon TestPQDVReadiness.')


if __name__ == '__main__':
    keys('../docs/history/fig/keys.svg')
    pipeline('../docs/history/fig/pipeline.svg')
    lifecycle('../docs/history/fig/lifecycle.svg')
    slot('../docs/history/fig/slot.svg')
    roadmap('../docs/history/fig/roadmap.svg')
    bandwidth('../docs/history/fig/bandwidth.svg')
    layers('../docs/history/fig/layers.svg')
    keygen_time('../docs/fig/keygen-time.svg')
    bench_scaling('../docs/fig/dkg-scaling.svg')
    bench_latency('../docs/fig/dkg-latency.svg')
    bench_inflight('../docs/fig/dkg-inflight.svg')
    attestation_timing('../docs/fig/attestation-timing.svg')
    bench_heat_link('../docs/fig/dkg-heat-link.svg')
    bench_heat_keys('../docs/fig/dkg-heat-keys.svg')
    hot_path('../docs/fig/hot-path-pq-vs-bls.svg')
    print('ok')
