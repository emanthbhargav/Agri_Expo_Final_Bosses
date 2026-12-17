import os
import sys

import pytest

TESTS_DIR = os.path.dirname(os.path.abspath(__file__))
FIRMWARE_DIR = os.path.dirname(TESTS_DIR)
for p in (FIRMWARE_DIR, TESTS_DIR):
    if p not in sys.path:
        sys.path.insert(0, p)

from agrisync.config import copy_config, load_json_file  # noqa: E402


@pytest.fixture
def cfg():
    return copy_config(load_json_file(os.path.join(FIRMWARE_DIR, "config", "defaults.json")))


@pytest.fixture
def state():
    from helpers import healthy_state
    return healthy_state()
