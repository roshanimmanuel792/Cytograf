"""Leakage guard for the spatial features: neighbours are hexagonal Visium neighbours within the SAME section only."""
import anndata as ad
import numpy as np
import pandas as pd

from omnievidence.spatialrx import neighbour_mean


def test_neighbour_mean_is_hexagonal_and_never_crosses_sections():
    obs = pd.DataFrame({
        "sample": ["A", "A", "A", "B"],
        "array_row": [0, 0, 1, 1],   # B's spot sits where A's neighbour would be, but in another section
        "array_col": [0, 2, 1, 3],
    }, index=["a0", "a1", "a2", "b0"])
    adata = ad.AnnData(np.zeros((4, 1)), obs=obs)
    x = np.array([[1.0], [3.0], [5.0], [100.0]])
    out = neighbour_mean(adata, x)
    assert out[0, 0] == 4.0   # a0 neighbours: a1 (0,2) and a2 (1,1)
    assert out[2, 0] == 2.0   # a2 neighbours: a0 (0,-1+1) and a1 (0,2); b0 at (1,3) is another patient
    assert out[3, 0] == 100.0  # isolated spot keeps its own value
