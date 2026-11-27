"""Two-terminal resistance of a linear resistor network (nodal analysis).

Used to compute what an ohmmeter reads between two nodes of a de-energised board.
The network is small (tens of nodes), so a dense Gaussian elimination in pure Python is
fast enough and keeps the simulator dependency-free.
"""

from __future__ import annotations

from collections import defaultdict, deque

Element = tuple[str, str, float]  # (node_a, node_b, ohms)


def _connected_component(elements: list[Element], start: str) -> set[str]:
    adjacency: dict[str, set[str]] = defaultdict(set)
    for a, b, _ in elements:
        adjacency[a].add(b)
        adjacency[b].add(a)
    seen = {start}
    queue = deque([start])
    while queue:
        node = queue.popleft()
        for nxt in adjacency[node]:
            if nxt not in seen:
                seen.add(nxt)
                queue.append(nxt)
    return seen


def resistance_between(elements: list[Element], node_a: str, node_b: str) -> float | None:
    """Return the equivalent resistance in ohms, or ``None`` if there is no DC path."""
    if node_a == node_b:
        return 0.0
    usable = [(a, b, r) for a, b, r in elements if a != b and r > 0]
    component = _connected_component(usable, node_a)
    if node_b not in component:
        return None

    # Nodal analysis: ground node_b, inject 1 A into node_a, solve G * v = i.
    nodes = sorted(n for n in component if n != node_b)
    index = {n: i for i, n in enumerate(nodes)}
    size = len(nodes)
    g = [[0.0] * size for _ in range(size)]
    for a, b, r in usable:
        if a not in component:
            continue
        cond = 1.0 / r
        ia = index.get(a)
        ib = index.get(b)
        if ia is not None:
            g[ia][ia] += cond
        if ib is not None:
            g[ib][ib] += cond
        if ia is not None and ib is not None:
            g[ia][ib] -= cond
            g[ib][ia] -= cond
    current = [0.0] * size
    current[index[node_a]] = 1.0

    # Gaussian elimination with partial pivoting.
    for col in range(size):
        pivot = max(range(col, size), key=lambda r: abs(g[r][col]))
        if abs(g[pivot][col]) < 1e-15:
            return None
        g[col], g[pivot] = g[pivot], g[col]
        current[col], current[pivot] = current[pivot], current[col]
        for row in range(col + 1, size):
            factor = g[row][col] / g[col][col]
            if factor == 0.0:
                continue
            for k in range(col, size):
                g[row][k] -= factor * g[col][k]
            current[row] -= factor * current[col]
    voltages = [0.0] * size
    for row in range(size - 1, -1, -1):
        acc = current[row] - sum(g[row][k] * voltages[k] for k in range(row + 1, size))
        voltages[row] = acc / g[row][row]
    return voltages[index[node_a]]
