import copy

import pytest

from src.config import load_config


@pytest.fixture(scope="session")
def cfg():
    return load_config()


@pytest.fixture
def synth_params(cfg):
    return copy.deepcopy(cfg["synthetic"])


def synth_cfg(cfg, out_dir):
    """Config pointing to a synthetic market written in out_dir."""
    c = copy.deepcopy(cfg)
    c["paths"]["bbg_dir"] = str(out_dir / "bbg")
    c["paths"]["options_dir"] = str(out_dir / "options")
    return c
