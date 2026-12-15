# SPDX-License-Identifier: MPL-2.0
import numpy as np
from empirical_lawhood.domains.matrix.cc1_response import matched


def test_matched_intervention():
    x = matched.start(470001, 1.0, 1.0)
    assert np.array_equal(*x["pair"][:, :, 0]) and np.array_equal(
        x["pair"][0, :, 1], -x["pair"][1, :, 1]
    )
    assert x["choices"][0, 0] == x["choices"][1, 0]
    assert set(x["choices"][:, 1]) == {0, 1}
    assert np.array_equal(x["choices"][:, 1], x["choices"][:, 4])
    assert np.array_equal(x["choices"][:, 1], x["choices"][::-1, 5])
