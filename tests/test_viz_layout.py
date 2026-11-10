import json
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "viz"))
from layout import LAYOUT, footprint  # noqa: E402

with open(os.path.join(os.path.dirname(__file__), "..", "data", "landmarks.json"), encoding="utf8") as f:
    IDS = [k for k in json.load(f) if not k.startswith("_")]


def test_every_landmark_is_placed():
    assert set(IDS) == set(LAYOUT)


def test_footprints_do_not_overlap():
    items = list(LAYOUT.items())
    for i, (a, (ax, az, _)) in enumerate(items):
        for b, (bx, bz, _) in items[i + 1:]:
            if {a, b} == {"central_plaza", "agent_billboard"}:
                continue
            (ahx, ahz), (bhx, bhz) = footprint(a), footprint(b)
            assert abs(ax - bx) >= ahx + bhx or abs(az - bz) >= ahz + bhz, (a, b)


def test_nothing_in_the_water():
    for name, (x, _, _) in LAYOUT.items():
        assert x + footprint(name)[0] < 120 + 35.5 - 4.5 - 1.8, name
