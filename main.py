# Minimum vertex cover: fast exact solver, pure Python standard library.
#
# Strategy (all original work for this bounty):
#   min vertex cover size = N - max independent set size, per connected
#   component.  Each component is solved exactly by branch and bound:
#     * kernelization: a vertex of degree 0 always joins the independent
#       set; a vertex of degree 1 also always joins it (swap its neighbour
#       out), so both it and its neighbour are removed.  Repeated until
#       every remaining vertex has degree >= 2.
#     * the remaining core is solved as a maximum clique on the complement
#       graph with a Tomita-style greedy colouring bound, using Python ints
#       as bitmasks (N <= 40 fits in one machine word of bit operations).
#     * a greedy independent set seeds the incumbent for pruning.
#   Duplicate edge lines are absorbed by the bitmask adjacency build.
#   The program reads its batch from /input/<id>.in (or
#   $MAKEFUN_INPUT_DIR) and writes answers to /output/<id>.out (or
#   $MAKEFUN_OUTPUT_DIR); with no input file it falls back to stdin/stdout
#   so the brief's sample check also works.

import os
import sys


def _greedy_mis_size(la, full):
    """Size of a greedy maximal independent set (lower bound seed)."""
    rem = full
    size = 0
    while rem:
        # take a vertex of minimum degree inside rem
        best_v = -1
        best_d = 1 << 30
        r = rem
        while r:
            lsb = r & -r
            v = lsb.bit_length() - 1
            d = (la[v] & rem).bit_count()
            if d < best_d:
                best_d = d
                best_v = v
                if d == 0:
                    break
            r &= ~lsb
        size += 1
        rem &= ~(1 << best_v)
        rem &= ~la[best_v]
    return size


def _max_clique_complement(la, full, k):
    """Max clique size of the complement graph (== max independent set
    size of the graph with adjacency la).  la[i] is the bitmask of i's
    neighbours inside 0..k-1.  Tomita MCQ with greedy colouring bound."""
    ca = [0] * k
    for i in range(k):
        ca[i] = full ^ la[i] ^ (1 << i)

    best = _greedy_mis_size(la, full)

    # Iterative expansion with an explicit stack is slower in Python than
    # plain recursion for this depth (<= 40); use a nested recursive
    # function with locals bound for speed.
    def color_sort(p):
        # Greedy colouring of the complement graph (colour classes are
        # cliques of G), lowest set bit first.  A maximum-degree-first
        # order was tried and measured: it tightens the bound slightly but
        # its per-call scan costs more than it saves at N <= 40, so the
        # plain order stays.
        order = []
        colors = []
        c = 0
        rem = p
        while rem:
            c += 1
            avail = rem
            while avail:
                lsb = avail & -avail
                v = lsb.bit_length() - 1
                order.append(v)
                colors.append(c)
                rem &= ~lsb
                avail &= ~lsb
                avail &= la[v]
        return order, colors

    sys.setrecursionlimit(10000)

    def expand(p, depth):
        nonlocal best
        order, colors = color_sort(p)
        # Walk from the highest colour down; colour[i] bounds the clique
        # obtainable through vertex i, so stop once it cannot beat best.
        for i in range(len(order) - 1, -1, -1):
            if depth + colors[i] <= best:
                return
            v = order[i]
            new_p = p & ca[v]
            if new_p:
                expand(new_p, depth + 1)
            elif depth + 1 > best:
                best = depth + 1
            p &= ~(1 << v)

    expand(full, 0)
    return best


def _mis_size_component(adj, comp):
    """Max independent set size of the connected component `comp`
    (bitmask over global vertex numbers), adjacency in `adj`."""
    # Kernelization: degree 0 / degree 1 vertices are always safe to take.
    taken = 0
    verts = comp
    while True:
        changed = False
        v = verts
        while v:
            lsb = v & -v
            v &= ~lsb
            if not verts & lsb:
                continue  # already removed by an earlier step this pass
            i = lsb.bit_length() - 1
            d = (adj[i] & verts).bit_count()
            if d == 0:
                taken += 1
                verts &= ~lsb
                changed = True
            elif d == 1:
                taken += 1
                verts &= ~lsb
                verts &= ~(adj[i] & verts)
                changed = True
        if not changed:
            break
    if not verts:
        return taken
    # Remap the surviving core to 0..k-1 and run the clique search.
    idx = []
    v = verts
    while v:
        lsb = v & -v
        idx.append(lsb.bit_length() - 1)
        v &= ~lsb
    k = len(idx)
    pos = {g: j for j, g in enumerate(idx)}
    la = [0] * k
    for j, g in enumerate(idx):
        nb = adj[g] & verts
        m = 0
        while nb:
            lsb = nb & -nb
            m |= 1 << pos[lsb.bit_length() - 1]
            nb &= ~lsb
        la[j] = m
    full = (1 << k) - 1
    # A clique in the graph has independent set size 1; the search handles
    # it, but the check is nearly free and skips the whole search.
    if all(la[j] == (full ^ (1 << j)) for j in range(k)):
        return taken + 1
    return taken + _max_clique_complement(la, full, k)


def solve_graph(n, edge_iter):
    """Minimum vertex cover size of one graph with n vertices."""
    adj = [0] * n
    for u, v in edge_iter:
        adj[u] |= 1 << v
        adj[v] |= 1 << u
    # Vertices that touch at least one edge, split into components.
    remaining = 0
    for i in range(n):
        if adj[i]:
            remaining |= 1 << i
    cover = 0
    while remaining:
        lsb = remaining & -remaining
        comp = 0
        frontier = lsb
        while frontier:
            comp |= frontier
            nxt = 0
            f = frontier
            while f:
                l = f & -f
                nxt |= adj[l.bit_length() - 1]
                f &= ~l
            frontier = nxt & remaining & ~comp
        remaining &= ~comp
        k = comp.bit_count()
        cover += k - _mis_size_component(adj, comp)
    return cover


def solve_batch(data):
    nums = list(map(int, data.split()))
    if not nums:
        return []
    t = nums[0]
    p = 1
    out = []
    for _ in range(t):
        n = nums[p]
        m = nums[p + 1]
        p += 2
        edges = []
        for _ in range(m):
            edges.append((nums[p], nums[p + 1]))
            p += 2
        out.append(str(solve_graph(n, edges)))
    return out


def main():
    in_dir = os.environ.get("MAKEFUN_INPUT_DIR") or "/input"
    out_dir = os.environ.get("MAKEFUN_OUTPUT_DIR") or "/output"
    in_file = None
    if os.path.isdir(in_dir):
        names = sorted(f for f in os.listdir(in_dir) if f.endswith(".in"))
        if names:
            in_file = os.path.join(in_dir, names[0])
    if in_file is not None:
        with open(in_file, "rb") as fh:
            data = fh.read()
        answers = solve_batch(data)
        os.makedirs(out_dir, exist_ok=True)
        out_name = os.path.basename(in_file)[:-3] + ".out"
        with open(os.path.join(out_dir, out_name), "w") as fh:
            fh.write("\n".join(answers))
            if answers:
                fh.write("\n")
    else:
        # Fallback: the brief's sample check reads stdin, writes stdout.
        answers = solve_batch(sys.stdin.buffer.read())
        sys.stdout.write("\n".join(answers))
        if answers:
            sys.stdout.write("\n")


if __name__ == "__main__":
    main()
