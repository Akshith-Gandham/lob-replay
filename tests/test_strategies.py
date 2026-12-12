import numpy as np

from lobreplay.strategies import AvellanedaStoikov, InventorySkew


def obs(inv_frac, tau=1.0):
    return np.array([0.0, 0.0, inv_frac, tau, 0.02], dtype=np.float32)


def test_as_skew_is_invisible_at_realistic_vol_and_small_gamma():
    s = AvellanedaStoikov(0.1, 20.0, 0.017)
    assert s.act(obs(1.0)) == s.act(obs(-1.0)) == s.act(obs(0.0))


def test_as_skew_appears_with_large_gamma():
    s = AvellanedaStoikov(1000.0, 500.0, 0.017)
    bid, ask = s.act(obs(1.0))
    assert bid > ask


def test_inventory_skew_pushes_toward_flat():
    s = InventorySkew(2, 0.25)
    assert s.act(obs(0.0)) == (2, 2)
    bid, ask = s.act(obs(1.0))
    assert bid > 2 > ask
    bid, ask = s.act(obs(-1.0))
    assert bid < 2 < ask
