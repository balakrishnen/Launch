"""Prediction formulas in the shipped examples evaluate, including ids with several hyphens (P-LAL-MOT.kt_nm_a)."""
import os, yaml, pytest
from sethread import montecarlo as MC, derivation as DV

EX = os.path.join(os.path.dirname(__file__), "..", "examples")

def test_ref_pattern_keeps_multi_hyphen_ids():
    assert [m.group(1) for m in DV.REF.finditer("2 * P-LAL-SCR.eff / P-LAL-SCR.lead_m - UC-01.t_amb_c - 25")] == ["P-LAL-SCR.eff", "P-LAL-SCR.lead_m", "UC-01.t_amb_c"]

@pytest.mark.parametrize("ex", sorted(d for d in os.listdir(EX) if os.path.exists(os.path.join(EX, d, "model.yaml"))))
def test_example_predictions_evaluate(ex):
    m = yaml.safe_load(open(os.path.join(EX, ex, "model.yaml")))
    if not (m.get("meta") or {}).get("uncertainty"): pytest.skip("no uncertainty in this example")
    r = MC.requirements(m, n=200)
    assert r["errors"] == [] and r["rows"]
