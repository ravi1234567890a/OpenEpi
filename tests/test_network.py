import numpy as np
import pytest

from openepi.models import network as net


@pytest.mark.parametrize("kind", net.NETWORKS)
def test_networks_are_simple_and_have_the_asked_degree(kind):
    a = net.make_network(kind, 1500, 8, seed=1)
    assert (a != a.T).nnz == 0
    assert a.diagonal().sum() == 0
    assert set(np.unique(a.data)) == {1.0}
    assert net.degrees(a).mean() == pytest.approx(8, rel=0.06)


def test_network_shapes_differ_as_they_should():
    r, s, h = (net.describe(net.make_network(k, 2000, 8, seed=2))
               for k in ("random", "small_world", "scale_free"))
    assert s["clustering"] > 10 * r["clustering"]
    assert h["degree_variance"] > 5 * r["degree_variance"]


def test_outbreak_needs_r0_above_one():
    a = net.make_network("random", 3000, 8, seed=3)

    def attack(rate):
        r = net.simulate_network(a, rate, 5, days=200, runs=20, seed=1)
        return 1 - r.susceptible[-1].mean() / 3000

    assert net.network_r0(a, 0.012, 5) < 1 and attack(0.012) < 0.03
    assert net.network_r0(a, 0.08, 5) > 2 and attack(0.08) > 0.6


def test_vaccinating_hubs_beats_vaccinating_at_random():
    a = net.make_network("scale_free", 2000, 6, seed=4)
    kw = dict(per_contact_rate=0.06, infectious_period=5, immunise=0.15, runs=20, seed=2)
    x = [np.mean(net.simulate_network(a, target_hubs=h, **kw).recovered[-1]) for h in (False, True)]
    assert x[1] < 0.6 * x[0]


def test_people_are_conserved():
    a = net.make_network("random", 500, 6, seed=1)
    r = net.simulate_network(a, 0.1, 5, latent_period=3, runs=5, seed=1)
    assert np.all(r.susceptible + r.exposed + r.infectious + r.recovered == 500)
    assert r.exposed.max() > 0
