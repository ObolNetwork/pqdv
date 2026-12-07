"""Work to forge a third message from two leanXMSS signatures at the same leaf.

Single-layer leanXMSS: 64 chains of length 4 (digits 0..3), encodings whose digits sum to TARGET_SUM = 133. A signature
reveals, for each chain, the value at its digit's position; anyone can hash it forward. Two signatures at one leaf
therefore reveal min(p1, p2) per chain, and a third message is forgeable if its encoding is >= that on every chain.
Samples pairs of uniformly random encodings and reports the work in hashes (encodings tried / P[digest is an encoding]).

Run: python3 tools/two_sig_forgery.py   (about 1 minute)
"""
import random, math
V, W, TS = 64, 4, 133
N = [[0]*(TS+1) for _ in range(V+1)]; N[V][0] = 1
for i in range(V-1, -1, -1):
    for s in range(TS+1):
        N[i][s] = sum(N[i+1][s-d] for d in range(W) if s-d >= 0)
total = N[0][TS]
def sample():
    p, s = [], TS
    for i in range(V):
        r = random.randrange(N[i][s])
        for d in range(W):
            if s-d >= 0:
                if r < N[i+1][s-d]: p.append(d); s -= d; break
                r -= N[i+1][s-d]
    return p
def count(lo):
    f = [0]*(TS+1); f[0] = 1
    for a in lo:
        g = [0]*(TS+1)
        for s in range(TS+1):
            if f[s]:
                for d in range(a, W):
                    if s+d <= TS: g[s+d] += f[s]
        f = g
    return f[TS]
random.seed(1)
res = sorted(math.log2(count([min(a,b) for a,b in zip(sample(), sample())]) / total) for _ in range(2000))
pc = math.log2(total) - 2*V
print(f"codeword space 2^{math.log2(total):.1f}; P[digest is codeword] 2^{pc:.1f}")
print(f"P[codeword covered by 2 sigs at one leaf]: median 2^{res[1000]:.1f}, 1%-best 2^{res[-20]:.1f}, best 2^{res[-1]:.1f}")
print(f"forgery work (hashes): median 2^{-res[1000]-pc:.1f}, 1%-best 2^{-res[-20]-pc:.1f}, best 2^{-res[-1]-pc:.1f}")
