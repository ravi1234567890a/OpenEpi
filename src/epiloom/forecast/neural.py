"""A small neural forecaster trained on many series at once. Needs the ``ml`` extra (PyTorch).

It sees the last ``WINDOW`` weekly counts on a log scale, relative to the latest one, and predicts
quantiles of the log change 1 to ``horizon`` weeks ahead. Training minimises quantile loss, which
is what the weighted interval score measures.
"""

from __future__ import annotations

import numpy as np

from ..stats.metrics import LEVELS

WINDOW = 10


def features(y: np.ndarray, population: float) -> np.ndarray | None:
    """Inputs from the last WINDOW counts, or None if too many are missing."""
    w = np.asarray(y[-WINDOW:], dtype=float)
    if len(w) < WINDOW or np.isnan(w).sum() > 2 or np.isnan(w[-1]):
        return None
    if np.isnan(w).any():
        ok = ~np.isnan(w)
        w = np.interp(np.arange(WINDOW), np.flatnonzero(ok), w[ok])
    z = np.log1p(w)
    # Level matters as well as shape: small counts are noisier, and high rates tend to fall.
    return np.concatenate([z[:-1] - z[-1], [z[-1] / 10, np.log1p(w[-1] / population * 1e5) / 7]])


def windows(y, population, horizon, first, last):
    """Training pairs whose targets all lie before index ``last``."""
    for o in range(max(first, WINDOW), last - horizon + 1):
        x, t = features(y[:o], population), y[o:o + horizon]
        if x is not None and not np.isnan(t).any() and np.nansum(y[o - WINDOW:o]) >= 10:
            yield x, np.log1p(t) - np.log1p(y[o - 1])


class NeuralForecaster:
    def __init__(self, horizon=4, hidden=64, members=5, seed=0):
        self.horizon, self.hidden, self.members, self.seed = horizon, hidden, members, seed
        self.nets, self.history = [], []

    def _net(self, n_in):
        import torch
        return torch.nn.Sequential(
            torch.nn.Linear(n_in, self.hidden), torch.nn.GELU(), torch.nn.Dropout(0.1),
            torch.nn.Linear(self.hidden, self.hidden), torch.nn.GELU(),
            torch.nn.Linear(self.hidden, self.horizon * len(LEVELS)))

    def fit(self, x, t, x_val, t_val, epochs=200, patience=15):
        """Train an ensemble, stopping each member when the validation loss stops improving."""
        import torch
        torch.manual_seed(self.seed)
        lv = torch.tensor(LEVELS, dtype=torch.float32)
        x, t, x_val, t_val = (torch.tensor(np.asarray(a), dtype=torch.float32)
                              for a in (x, t, x_val, t_val))

        def loss(net, a, b):
            e = b[:, :, None] - net(a).reshape(-1, self.horizon, len(LEVELS))
            return torch.maximum(lv * e, (lv - 1) * e).mean()

        for _ in range(self.members):
            net = self._net(x.shape[1])
            opt = torch.optim.AdamW(net.parameters(), lr=1e-3, weight_decay=1e-2)
            best, best_state, wait = np.inf, None, 0
            for epoch in range(epochs):
                net.train()
                for b in torch.randperm(len(x)).split(256):
                    opt.zero_grad()
                    loss(net, x[b], t[b]).backward()
                    opt.step()
                net.eval()
                with torch.no_grad():
                    v = float(loss(net, x_val, t_val))
                if v < best - 1e-5:
                    best, wait = v, 0
                    best_state = {k: p.clone() for k, p in net.state_dict().items()}
                else:
                    wait += 1
                    if wait >= patience:
                        break
            net.load_state_dict(best_state)
            net.eval()
            self.nets.append(net)
            self.history.append({"epochs": epoch + 1, "validation_loss": best})
        return self

    def predict(self, y, population) -> np.ndarray | None:
        """Quantiles of shape (horizon, levels), or None when recent data are too incomplete."""
        import torch
        f = features(y, population)
        if f is None:
            return None
        with torch.no_grad():
            z = torch.stack([n(torch.tensor(f[None], dtype=torch.float32)) for n in self.nets])
        q = np.sort(z.mean(0).numpy().reshape(self.horizon, len(LEVELS)).astype(float), axis=1)
        return np.maximum(np.expm1(q + np.log1p(y[-1])), 0)
