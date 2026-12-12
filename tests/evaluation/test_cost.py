"""Pruebas del contador persistente y el corte de gasto (T5.0a2)."""

import json

import pytest

from campaignpilot.evaluation.cost import BudgetExceededError, CostLedger


def test_cost_ledger_records_usd_and_persists_atomically(tmp_path):
    """Registra coste de entrada y salida y lo recupera desde una nueva instancia."""
    path = tmp_path / "cost.json"
    ledger = CostLedger(path, net_balance_usd=10.0)

    spent = ledger.record(1_000_000, 2_000_000, 0.5, 1.25)

    assert spent == pytest.approx(3.0)
    assert json.loads(path.read_text(encoding="utf-8"))["spent_usd"] == pytest.approx(3.0)
    resumed = CostLedger(path, net_balance_usd=10.0)
    assert resumed.spent_usd == pytest.approx(3.0)
    assert resumed.record(2_000_000, 0, 0.5, 1.25) == pytest.approx(4.0)


@pytest.mark.parametrize(("spent", "raises"), [(7.99, False), (8.0, True), (8.01, True)])
def test_cost_ledger_checks_exact_stop_boundary(tmp_path, spent, raises):
    """El límite es inclusivo: justo debajo sigue y en el 80 % se detiene."""
    ledger = CostLedger(tmp_path / "cost.json", net_balance_usd=10.0)
    ledger.record(int(spent * 1_000_000), 0, 1.0, 0.0)

    if raises:
        with pytest.raises(BudgetExceededError) as error:
            ledger.check()
        assert (
            "presupuesto" in str(error.value).casefold() or "coste" in str(error.value).casefold()
        )
    else:
        ledger.check()


def test_cost_ledger_rejects_nonpositive_net_balance(tmp_path):
    """Un saldo neto cero o negativo no puede habilitar una ejecución."""
    for balance in (0.0, -0.01):
        with pytest.raises(ValueError):
            CostLedger(tmp_path / "cost.json", net_balance_usd=balance)


def test_cost_ledger_does_not_reset_corrupt_persisted_state(tmp_path):
    """El JSON truncado genera un error explícito y no se interpreta como coste cero."""
    path = tmp_path / "cost.json"
    path.write_text("{no es json", encoding="utf-8")

    with pytest.raises((ValueError, json.JSONDecodeError)):
        CostLedger(path, net_balance_usd=10.0)
