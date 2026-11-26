"""India-market KB expansion: brand+dose lookup, FDC expansion, new rules, NER on Indian prescriptions."""
import pytest
from app.db import SessionLocal
from app.services import kb as K, engine, ner


@pytest.fixture(scope="module")
def kb(app):
    K.invalidate()
    with SessionLocal() as db:
        return K.get_kb(db)


@pytest.mark.parametrize("typed,expected", [
    ("Dolo 650", "Acetaminophen"), ("Tab. Telma 40 mg", "Telmisartan"), ("cap omez 20", "Omeprazole"),
    ("Pan 40", "Pantoprazole"), ("Met XL 50", "Metoprolol"), ("Wysolone 10", "Prednisolone"),
    ("Etizola 0.5", "Etizolam"), ("HCQS 200", "Hydroxychloroquine"), ("Septran DS", "Cotrimoxazole"),
])
def test_brand_with_dose_resolves(kb, typed, expected):
    assert kb.resolve(typed)["name"] == expected


@pytest.mark.parametrize("typed,parts", [
    ("Telma-H 40", {"Telmisartan", "Hydrochlorothiazide"}),
    ("Glycomet GP 2", {"Metformin", "Glimepiride"}),
    ("Pan-D", {"Pantoprazole", "Domperidone"}),
    ("Nexito Plus", {"Escitalopram", "Clonazepam"}),
    ("AKT-4", {"Rifampin", "Isoniazid", "Pyrazinamide", "Ethambutol"}),
    ("Telmisartan + Amlodipine", {"Telmisartan", "Amlodipine"}),
])
def test_fdc_expansion(kb, typed, parts):
    assert {d["name"] for d in kb.resolve_all(typed)} == parts
    assert kb.resolve(typed) is None or len(parts) == 1


def test_drug_level_rule_overrides_class(kb):
    assert kb.pair("Valproate", "Lamotrigine")["severity"] == "Major"
    assert kb.pair("Valproate", "Meropenem")["severity"] == "Major"
    assert kb.pair("Levetiracetam", "Meropenem") is None          # class-level rule would have been wrong
    assert kb.pair("Ciprofloxacin", "Tizanidine")["severity"] == "Major"


def test_analysis_expands_fdc_and_flags_new_rules(kb):
    meds = [{"name": "Pan-D"}, {"name": "Azee 500"}, {"name": "Acitrom 2"}, {"name": "Metrogyl 400"}]
    r = engine.analyze(kb, {"age": 70}, meds, [], [])
    names = {m["name"] for m in r["medicines"]}
    assert {"Pantoprazole", "Domperidone", "Azithromycin", "Acenocoumarol", "Metronidazole"} <= names
    pairs = {frozenset((i["drug_a"], i["drug_b"])): i for i in r["interactions"]}
    assert pairs[frozenset(("Domperidone", "Azithromycin"))]["base_severity"] == "Major"
    assert pairs[frozenset(("Acenocoumarol", "Metronidazole"))]["base_severity"] == "Major"
    assert any("alcohol" in x["text"].lower() for x in r["diet"].get("avoid", []))
    assert r["unassessed"] == []


def test_penicillin_allergy_hits_augmentin(kb):
    r = engine.analyze(kb, {}, [{"name": "Augmentin 625"}, {"name": "Cefixime"}], [], [{"allergen": "Penicillin"}])
    lv = {a["drug"]: a["level"] for a in r["allergy_alerts"]}
    assert lv["Amoxicillin/Clavulanate"] == "High" and lv["Cefixime"] == "Moderate"


def test_pregnancy_arb_critical(kb):
    r = engine.analyze(kb, {"pregnant": True}, [{"name": "Telma 40"}], [], [])
    assert any(p["level"] == "Critical" and p["drug"] == "Telmisartan" for p in r["precautions"])


def test_ner_indian_prescription(kb):
    txt = "Rx:\n1. Tab Telma-H 40 OD\n2. Tab Glycomet GP 2 BD\n3. Tab Ecosprin 75 OD\nK/C/O T2DM, HTN. Allergies: Sulfa drugs."
    res = ner.extract(txt, kb)
    meds = {e["normalized"] for e in res["entities"] if e["type"] == "MEDICATION"}
    assert "Telmisartan + Hydrochlorothiazide" in meds and "Metformin + Glimepiride" in meds and "Aspirin" in meds
    assert {e["key"] for e in res["entities"] if e["type"] == "CONDITION"} >= {"diabetes", "hypertension"}
