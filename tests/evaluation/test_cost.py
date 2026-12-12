"""Pruebas del contador persistente y los topes por proveedor (T5.0a3)."""

import json
import os
from pathlib import Path

import pytest

from campaignpilot.evaluation.cost import BudgetExceededError, CostLedger


def _record_spend(ledger: CostLedger, provider: str, amount_usd: float) -> None:
    """Registra un importe exacto usando tokens de entrada a un dólar por MTok."""
    ledger.record(provider, round(amount_usd * 1_000_000), 0, 1.0, 0.0)


def test_cost_ledger_persists_provider_totals_and_global_total(tmp_path):
    path = tmp_path / "cost.json"
    ledger = CostLedger(path, {"bench_anthropic": 15.0, "bench_openrouter": 5.0}, 25.0)

    _record_spend(ledger, "bench_anthropic", 1.25)
    _record_spend(ledger, "bench_openrouter", 0.75)

    persisted = json.loads(path.read_text(encoding="utf-8"))
    assert persisted["spent_by_provider"] == {
        "bench_anthropic": pytest.approx(1.25),
        "bench_openrouter": pytest.approx(0.75),
    }
    assert persisted["spent_usd"] == pytest.approx(2.0)
    assert not list(tmp_path.glob("*.tmp"))

    resumed = CostLedger(path, {"bench_anthropic": 15.0, "bench_openrouter": 5.0}, 25.0)
    assert resumed.spent_by_provider == pytest.approx(
        {"bench_anthropic": 1.25, "bench_openrouter": 0.75}
    )
    assert resumed.spent_usd == pytest.approx(2.0)
    assert resumed.record("bench_anthropic", 1_000_000, 0, 1.0, 0.0) == pytest.approx(3.0)


def test_cost_ledger_persists_through_atomic_replace(tmp_path, monkeypatch):
    path = tmp_path / "cost.json"
    replacements = []
    actual_replace = os.replace

    def observe_replace(source, destination):
        replacements.append((Path(source).parent, Path(destination)))
        actual_replace(source, destination)

    monkeypatch.setattr(os, "replace", observe_replace)
    ledger = CostLedger(path, {"bench_anthropic": 15.0}, global_cap_usd=25.0)
    _record_spend(ledger, "bench_anthropic", 1.0)

    assert replacements == [(tmp_path, path)]


@pytest.mark.parametrize(("amount", "raises"), [(7.99, False), (8.0, True), (8.01, True)])
def test_cost_ledger_enforces_provider_cut_at_inclusive_boundary(tmp_path, amount, raises):
    ledger = CostLedger(
        tmp_path / "cost.json",
        {"bench_anthropic": 10.0, "bench_openrouter": 10.0},
        global_cap_usd=100.0,
    )
    _record_spend(ledger, "bench_anthropic", amount)

    if raises:
        with pytest.raises(BudgetExceededError):
            ledger.check("bench_anthropic")
    else:
        ledger.check("bench_anthropic")


@pytest.mark.parametrize(("amount", "raises"), [(7.99, False), (8.0, True), (8.01, True)])
def test_cost_ledger_enforces_global_cut_at_inclusive_boundary(tmp_path, amount, raises):
    ledger = CostLedger(
        tmp_path / "cost.json",
        {"bench_anthropic": 100.0, "bench_openrouter": 100.0},
        global_cap_usd=10.0,
    )
    _record_spend(ledger, "bench_anthropic", amount)

    if raises:
        with pytest.raises(BudgetExceededError):
            ledger.check("bench_openrouter")
    else:
        ledger.check("bench_openrouter")


@pytest.mark.parametrize("provider", ["bench_unknown", ""])
def test_cost_ledger_requires_a_configured_provider_to_record_or_check(tmp_path, provider):
    ledger = CostLedger(
        tmp_path / "cost.json",
        {"bench_anthropic": 15.0},
        global_cap_usd=25.0,
    )

    with pytest.raises(ValueError):
        ledger.record(provider, 1, 0, 1.0, 0.0)
    with pytest.raises(ValueError):
        ledger.check(provider)


@pytest.mark.parametrize(
    ("caps", "global_cap"),
    [
        ({}, 10.0),
        ({"bench_anthropic": 0.0}, 10.0),
        ({"bench_anthropic": -1.0}, 10.0),
        ({"bench_anthropic": 10.0}, 0.0),
        ({"bench_anthropic": 10.0}, -1.0),
    ],
)
def test_cost_ledger_rejects_missing_or_nonpositive_caps(tmp_path, caps, global_cap):
    with pytest.raises(ValueError):
        CostLedger(tmp_path / "cost.json", caps, global_cap)


def test_cost_ledger_rejects_corrupt_persisted_json(tmp_path):
    path = tmp_path / "cost.json"
    path.write_text("{no es json", encoding="utf-8")

    with pytest.raises(ValueError):
        CostLedger(path, {"bench_anthropic": 15.0}, global_cap_usd=25.0)


def test_cost_ledger_openrouter_limit_does_not_trip_other_provider_when_global_is_safe(tmp_path):
    """Gastar el 80 % solo en OpenRouter bloquea OpenRouter, no Anthropic."""
    ledger = CostLedger(
        tmp_path / "cost.json",
        {"bench_anthropic": 15.0, "bench_openrouter": 5.0},
        global_cap_usd=25.0,
    )
    _record_spend(ledger, "bench_openrouter", 4.0)

    with pytest.raises(BudgetExceededError):
        ledger.check("bench_openrouter")
    ledger.check("bench_anthropic")
