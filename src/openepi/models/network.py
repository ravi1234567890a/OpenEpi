"""Epidemics on explicit contact networks, where who meets whom is fixed."""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
from scipy import sparse
from scipy.sparse.csgraph import connected_components

NETWORKS = {
    "random": "Erdős–Rényi: contacts are placed at random, so most people have a similar number.",
    "small_world": "Watts–Strogatz: mostly local contacts with a few long-range shortcuts.",
    "scale_free": "Barabási–Albert: a few hubs have very many contacts.",
}


def _adjacency(n, i, j) -> sparse.csr_matrix:
    a = sparse.coo_matrix((np.ones(len(i), dtype=np.float32), (i, j)), shape=(n, n)).tocsr()
    a = a + a.T
    a.data[:] = 1.0
    a.setdiag(0)
    a.eliminate_zeros()
    return a


def make_network(kind: str, n: int, mean_degree: float, seed=None, rewiring=0.1) -> sparse.csr_matrix:
    """Build a symmetric contact network with ``n`` people and roughly ``mean_degree`` contacts."""
    if n < 10 or not 1 <= mean_degree < n / 2:
        raise ValueError("Need at least 10 people and a mean degree between 1 and half of them.")
    rng = np.random.default_rng(seed)
    if kind == "random":
        m = rng.binomial(n * (n - 1) // 2, mean_degree / (n - 1))
        edges = np.empty(0, dtype=np.int64)
        while len(edges) < m:
            i, j = rng.integers(0, n, (2, 2 * m + 10))
            ok = i != j
            lo, hi = np.minimum(i, j)[ok], np.maximum(i, j)[ok]
            edges = np.unique(np.concatenate([edges, lo * n + hi]))
        edges = rng.permutation(edges)[:m]
        return _adjacency(n, edges // n, edges % n)
    half = max(1, int(round(mean_degree / 2)))
    if kind == "small_world":
        nbrs = [set() for _ in range(n)]
        ring = [(i, (i + d) % n) for d in range(1, half + 1) for i in range(n)]
        for i, j in ring:
            nbrs[i].add(j)
            nbrs[j].add(i)
        for i, j in ring:
            if rng.random() < rewiring:
                new = int(rng.integers(n))
                if new != i and new not in nbrs[i]:
                    nbrs[i].discard(j)
                    nbrs[j].discard(i)
                    nbrs[i].add(new)
                    nbrs[new].add(i)
        pairs = np.array([(i, j) for i in range(n) for j in nbrs[i] if i < j])
        return _adjacency(n, pairs[:, 0], pairs[:, 1])
    if kind == "scale_free":
        # Start from a small complete graph, then attach newcomers in proportion to degree by
        # sampling uniformly from the list of edge endpoints.
        pairs = [(i, j) for i in range(half + 1) for j in range(i)]
        ends = [v for e in pairs for v in e]
        for i in range(half + 1, n):
            chosen: set[int] = set()
            while len(chosen) < half:
                chosen.add(ends[int(rng.integers(len(ends)))])
            for j in chosen:
                pairs.append((i, j))
                ends += [i, j]
        e = np.array(pairs)
        return _adjacency(n, e[:, 0], e[:, 1])
    raise ValueError(f"Unknown network '{kind}'. Choose from {', '.join(NETWORKS)}.")


def degrees(a: sparse.csr_matrix) -> np.ndarray:
    return np.asarray(a.sum(axis=1)).ravel().astype(int)


def clustering(a: sparse.csr_matrix) -> float:
    """Global clustering: how often two of a person's contacts also know each other."""
    d = degrees(a).astype(float)
    triples = np.sum(d * (d - 1))
    return float((a @ a).multiply(a).sum() / triples) if triples else 0.0


def network_r0(a: sparse.csr_matrix, per_contact_rate: float, infectious_period: float) -> float:
    """Expected secondary cases early on: T (<k^2> - <k>) / <k>, for an unclustered network."""
    d = degrees(a).astype(float)
    g = 1 / infectious_period
    return float(per_contact_rate / (per_contact_rate + g) * (np.mean(d**2) - d.mean()) / d.mean())


@dataclass
class NetworkResult:
    t: np.ndarray
    susceptible: np.ndarray  # (time, runs)
    exposed: np.ndarray
    infectious: np.ndarray
    recovered: np.ndarray
    #: Day each person was infected in the first run, or -1.
    infected_on: np.ndarray


def simulate_network(a: sparse.csr_matrix, per_contact_rate: float, infectious_period: float,
                     latent_period: float = 0.0, initial: int = 5, days: int = 120, runs: int = 20,
                     immunise: float = 0.0, target_hubs: bool = False, dt: float = 0.25,
                     seed=None) -> NetworkResult:
    """Stochastic S(E)IR on a network. ``latent_period=0`` gives SIR.

    ``immunise`` removes that share of people before the outbreak, at random or best-connected
    first.
    """
    n = a.shape[0]
    if not 0 <= immunise < 1:
        raise ValueError("Immunised share must be at least 0 and below 1.")
    if per_contact_rate < 0 or infectious_period <= 0 or latent_period < 0:
        raise ValueError("Rates and periods must be positive.")
    n_imm = int(round(immunise * n))
    if not 1 <= initial <= n - n_imm:
        raise ValueError("Initial infections must fit in the people who are not immunised.")
    rng = np.random.default_rng(seed)
    S, E, I, R = 0, 1, 2, 3
    state = np.zeros((n, runs), dtype=np.int8)
    order = np.argsort(-degrees(a) + rng.random(n))
    for r in range(runs):
        if n_imm:
            state[order[:n_imm] if target_hubs else rng.choice(n, n_imm, replace=False), r] = R
        state[rng.choice(np.flatnonzero(state[:, r] == S), initial, replace=False), r] = I
    infected_on = np.where(state[:, 0] == I, 0.0, -1.0)
    steps = int(round(1 / dt))
    p_rec = -np.expm1(-dt / infectious_period)
    p_prog = -np.expm1(-dt / latent_period) if latent_period > 0 else 1.0
    out = np.zeros((days + 1, 4, runs), dtype=int)

    def count(k):
        for s in range(4):
            out[k, s] = (state == s).sum(axis=0)

    count(0)
    for day in range(1, days + 1):
        if out[day - 1, 1:3].sum() == 0:
            out[day] = out[day - 1]
            continue
        for s in range(steps):
            pressure = a @ (state == I).astype(np.float32)
            u = rng.random((n, runs), dtype=np.float32)
            new = (state == S) & (u < -np.expm1(-per_contact_rate * dt * pressure))
            rec = (state == I) & (u < p_rec)
            prog = (state == E) & (u < p_prog)
            state[new] = E if latent_period > 0 else I
            state[rec] = R
            state[prog] = I
            infected_on[new[:, 0]] = day - 1 + (s + 1) * dt
        count(day)
    return NetworkResult(np.arange(days + 1), out[:, 0], out[:, 1], out[:, 2], out[:, 3], infected_on)


def describe(a: sparse.csr_matrix) -> dict:
    d = degrees(a)
    _, labels = connected_components(a, directed=False)
    return {
        "people": int(a.shape[0]),
        "contacts": int(a.nnz // 2),
        "mean_degree": float(d.mean()),
        "max_degree": int(d.max()),
        "degree_variance": float(d.var()),
        "clustering": clustering(a),
        "largest_component": float(np.bincount(labels).max() / a.shape[0]),
    }
