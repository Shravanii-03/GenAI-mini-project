"""
tests/test_baseline_comparison.py — E19: the attack-aware bound against the standard analysis on the same attacked runs.
"""
import os
import sys

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "experiments"))

from e19_baseline_comparison import ANALYSES, evaluate


@pytest.fixture(scope="module")
def table():
    return evaluate("none", scenarios=1, samples=30, seed=3)


def total(table, analysis, key):
    return sum(row[analysis][key] for row in table.values())


def test_the_attack_aware_bound_is_never_violated_and_never_falsely_safe(table):
    assert total(table, "attack-aware", "violations") == 0 and total(table, "attack-aware", "false_safe") == 0


def test_the_standard_analysis_misses_attacks(table):
    assert total(table, "standard", "false_safe") > 0
    assert total(table, "standard", "violations") > total(table, "attack-aware", "violations")


def test_the_flooder_extension_only_changes_the_constant_rate_floods(table):
    for family, row in table.items():
        if family not in ("dos_flood", "priority_abuse"):
            assert row["standard+flooder"] == row["standard"], family
    assert set(ANALYSES) <= set(next(iter(table.values())))
