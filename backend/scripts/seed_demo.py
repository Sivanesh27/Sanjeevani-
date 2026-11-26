"""Create 10 DUMMY patient profiles for testing (fictional people - not real patient data).

    cd backend && python scripts/seed_demo.py            # create (skips ones that already exist)
    cd backend && python scripts/seed_demo.py --reset    # delete the demo patients and recreate them

All demo logins:  <email below>  /  Demo@12345
Face login is NOT enrolled for demo patients (needs a real camera) - use password, or enrol from Settings.
Each profile is built to exercise specific features - see TESTING.md.
"""
import os, sys, argparse
from datetime import date
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from fastapi.encoders import jsonable_encoder
from sqlalchemy import select
from app.db import Base, engine as db_engine, SessionLocal
from app import models  # noqa: F401  (register tables)
from app.models import User, PatientProfile, Medication, Condition, Allergy, AnalysisRun, Document, utcnow
from app.security import hash_password
from app.services import kb as kbsvc, engine
from app.routers.patient_data import guess_condition_key

PASSWORD = "Demo@12345"
D = lambda y, m, d: date(y, m, d)

PATIENTS = [
    dict(email="ramesh.demo@sanjeevani.test", analyse=True,
         profile=dict(full_name="Ramesh Iyer", dob=D(1957, 3, 14), sex="male", blood_group="O+", city="Chennai", state="Tamil Nadu", country="India",
                      phone="+91 90000 00001", height_cm=168, weight_kg=82, smoker="former", alcohol="occasional", diet_preference="vegetarian",
                      serum_creatinine=1.9, potassium=5.4, hba1c=8.6, systolic_bp=152, diastolic_bp=92, heart_rate=78,
                      notes="DEMO: CKD + diabetes + 'triple whammy' NSAID. Tests FDC expansion, eGFR estimation, hyperkalaemia."),
         meds=[("Glycomet GP 2", "1 tab", "BD"), ("Telma-H 40", "1 tab", "OD"), ("Ecosprin 75", "75 mg", "OD"), ("Brufen 400", "400 mg", "SOS"), ("Dolo 650", "650 mg", "SOS")],
         conds=["Type 2 diabetes", "Hypertension", "Chronic kidney disease"], allergies=[]),

    dict(email="lakshmi.demo@sanjeevani.test", analyse=True,
         profile=dict(full_name="Lakshmi Narayanan", dob=D(1953, 8, 2), sex="female", blood_group="B+", city="Coimbatore", state="Tamil Nadu", country="India",
                      height_cm=152, weight_kg=58, smoker="never", alcohol="none", inr=3.4, heart_rate=88,
                      notes="DEMO: atrial fibrillation on acenocoumarol + metronidazole. Tests INR factor, ulcer history, nitroimidazole diet rule."),
         meds=[("Acitrom 2", "2 mg", "OD"), ("Metrogyl 400", "400 mg", "TDS"), ("Pan 40", "40 mg", "OD"), ("Shelcal 500", "500 mg", "OD"), ("Garlic pearls", "1 cap", "OD")],
         conds=["Atrial fibrillation", "Peptic ulcer"], allergies=[]),

    dict(email="arjun.demo@sanjeevani.test", analyse=False,
         profile=dict(full_name="Arjun Mehta", dob=D(1991, 11, 20), sex="male", blood_group="A+", city="Mumbai", state="Maharashtra", country="India",
                      height_cm=176, weight_kg=74, smoker="current", alcohol="heavy",
                      notes="DEMO: serotonin-syndrome risk (SSRI + tramadol + linezolid), heavy alcohol. Not pre-analysed - run it yourself."),
         meds=[("Nexito Plus", "1 tab", "HS"), ("Ultracet", "1 tab", "BD"), ("Lizolid 600", "600 mg", "BD"), ("Sumatriptan 50", "50 mg", "SOS")],
         conds=["Depression", "Migraine"], allergies=[]),

    dict(email="priya.demo@sanjeevani.test", analyse=True,
         profile=dict(full_name="Priya Sharma", dob=D(1996, 6, 9), sex="female", blood_group="AB+", city="Jaipur", state="Rajasthan", country="India",
                      height_cm=160, weight_kg=63, smoker="never", alcohol="none", pregnant=True, systolic_bp=146, diastolic_bp=94,
                      notes="DEMO: pregnancy (ARB = Critical), penicillin allergy vs Augmentin, levothyroxine timing with calcium/iron."),
         meds=[("Telma 40", "40 mg", "OD"), ("Thyronorm 50", "50 mcg", "OD empty stomach"), ("Shelcal 500", "500 mg", "OD"), ("Orofer-XT", "1 tab", "OD"), ("Augmentin 625", "625 mg", "BD")],
         conds=["Pregnancy", "Hypothyroidism", "Hypertension"], allergies=[("Penicillin", "Hives", "High")]),

    dict(email="fatima.demo@sanjeevani.test", analyse=False,
         profile=dict(full_name="Fatima Sheikh", dob=D(1994, 1, 27), sex="female", blood_group="O-", city="Hyderabad", state="Telangana", country="India",
                      height_cm=158, weight_kg=46, smoker="never", alcohol="none", alt=96, ast=88,
                      notes="DEMO: TB on AKT-4 kit + oral contraceptive (contraceptive failure) + paracetamol (liver)."),
         meds=[("AKT-4", "1 kit", "OD empty stomach"), ("Mala-D", "1 tab", "OD"), ("Dolo 650", "650 mg", "TDS"), ("Pan 40", "40 mg", "OD")],
         conds=["Pulmonary tuberculosis"], allergies=[]),

    dict(email="suresh.demo@sanjeevani.test", analyse=True,
         profile=dict(full_name="Suresh Reddy", dob=D(1967, 4, 3), sex="male", blood_group="B-", city="Bengaluru", state="Karnataka", country="India",
                      height_cm=172, weight_kg=90, smoker="current", alcohol="moderate", systolic_bp=98, diastolic_bp=62, heart_rate=56,
                      notes="DEMO: post-stent CAD. Nitrate + PDE5 (contraindicated), clopidogrel + omeprazole, low BP/HR factors."),
         meds=[("Deplatt-A", "1 tab", "OD"), ("Atorva 40", "40 mg", "HS"), ("Omez 20", "20 mg", "OD"), ("Sorbitrate 5", "5 mg", "SOS"), ("Manforce 50", "50 mg", "SOS"), ("Ivabrad 5", "5 mg", "BD"), ("Met XL 25", "25 mg", "OD")],
         conds=["Coronary artery disease", "Obesity"], allergies=[]),

    dict(email="anita.demo@sanjeevani.test", analyse=False,
         profile=dict(full_name="Anita Desai", dob=D(1962, 9, 18), sex="female", blood_group="A-", city="Pune", state="Maharashtra", country="India",
                      height_cm=155, weight_kg=60, smoker="never", alcohol="none", potassium=3.3,
                      notes="DEMO: rheumatoid arthritis + asthma. Methotrexate + co-trimoxazole, HCQ + azithromycin (QT), sulfa allergy."),
         meds=[("Folitrax 15", "15 mg", "weekly"), ("Septran DS", "1 tab", "BD"), ("HCQS 200", "200 mg", "BD"), ("Azee 500", "500 mg", "OD"), ("Deriphyllin", "1 tab", "BD"), ("Ciplox 500", "500 mg", "BD")],
         conds=["Rheumatoid arthritis", "Asthma"], allergies=[("Sulfa drugs", "Rash", "Moderate")]),

    dict(email="vikram.demo@sanjeevani.test", analyse=True,
         profile=dict(full_name="Vikram Singh", dob=D(1985, 12, 1), sex="male", blood_group="O+", city="Delhi", state="Delhi", country="India",
                      height_cm=180, weight_kg=76, smoker="never", alcohol="occasional",
                      notes="DEMO: control patient - low-risk meds only. Expect 'no interactions found' messaging."),
         meds=[("Montair-LC", "1 tab", "HS"), ("D-Rise 60K", "1 sachet", "weekly")],
         conds=["Allergic rhinitis"], allergies=[]),

    dict(email="kavya.demo@sanjeevani.test", analyse=False,
         profile=dict(full_name="Kavya Pillai", dob=D(1999, 2, 14), sex="female", blood_group="B+", city="Kochi", state="Kerala", country="India",
                      height_cm=162, weight_kg=55, smoker="never", alcohol="none",
                      notes="DEMO: epilepsy. Valproate + lamotrigine (drug-level rule), etizolam sedation, ofloxacin seizure precaution."),
         meds=[("Valparin 500", "500 mg", "BD"), ("Lamitor 50", "50 mg", "BD"), ("Etizola 0.5", "0.5 mg", "HS"), ("Zanocin 200", "200 mg", "BD")],
         conds=["Epilepsy"], allergies=[("Carbamazepine", "Rash", "High")]),

    dict(email="gopal.demo@sanjeevani.test", analyse=False,
         profile=dict(full_name="Gopal Krishnan", dob=D(1944, 7, 7), sex="male", blood_group="A+", city="Madurai", state="Tamil Nadu", country="India",
                      height_cm=165, weight_kg=61, smoker="former", alcohol="none", serum_creatinine=1.4, systolic_bp=104, heart_rate=62,
                      notes="DEMO: 81-year-old polypharmacy (10+ meds). Sedative/anticholinergic burden, glaucoma, sleep apnea, unknown herbal (Liv.52)."),
         meds=[("Alprax 0.25", "0.25 mg", "HS"), ("Zolfresh 5", "5 mg", "HS"), ("Tryptomer 10", "10 mg", "HS"), ("Avil 25", "25 mg", "BD"), ("Urimax 0.4", "0.4 mg", "HS"),
               ("Pregalin 75", "75 mg", "BD"), ("Pan-D", "1 cap", "OD"), ("Amlong 5", "5 mg", "OD"), ("Thyronorm 25", "25 mcg", "OD"), ("Liv.52", "2 tab", "BD"), ("Ashwagandha", "1 cap", "OD")],
         conds=["Glaucoma", "Sleep apnea", "Hypothyroidism", "Benign prostatic hyperplasia"], allergies=[("NSAIDs", "Bronchospasm", "High")]),
]

SAMPLE_REPORT = """DISCHARGE SUMMARY - DEMO
Diagnosis: Type 2 diabetes mellitus, hypertension, CKD stage 3.
Allergies: Sulfa drugs (rash).
Medications on discharge:
1. Tab Glycomet GP 2 1-0-1
2. Tab Telma-H 40 OD
3. Tab Ecosprin 75 OD after lunch
4. Tab Atorva 20 HS
Stopped: Brufen.
Family history: mother had epilepsy.
Labs: Creatinine 1.8 mg/dL, Potassium 5.2 mmol/L, HbA1c 8.4 %, BP 150/90 mmHg.
"""


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--reset", action="store_true"); args = ap.parse_args()
    from app.config import get_settings
    if not get_settings().field_encryption_keys.strip():
        sys.exit("FIELD_ENCRYPTION_KEYS is not set in backend/.env. Without a fixed key the API generates a new random key on every start,\n"
                 "so encrypted fields (phone, notes, report text) seeded now could not be read later. Run: python scripts/generate_secrets.py")
    Base.metadata.create_all(db_engine)
    with SessionLocal() as db:
        kbsvc.seed_kb(db)
        seed_patients(db, reset=args.reset)


def seed_patients(db, reset=False):
    """Create the demo patients that don't exist yet (also called at API start when SEED_DEMO_PATIENTS=true)."""
    if True:
        kb = kbsvc.get_kb(db)
        emails = [p["email"] for p in PATIENTS]
        if reset:
            for u in db.scalars(select(User).where(User.email.in_(emails))):
                db.delete(u)
            db.commit()
        made = 0
        for spec in PATIENTS:
            if db.scalar(select(User).where(User.email == spec["email"])):
                print("exists  ", spec["email"]); continue
            p = spec["profile"]
            u = User(email=spec["email"], password_hash=hash_password(PASSWORD), role="patient", display_name=p["full_name"],
                     email_verified=True, is_active=True, consent_at=utcnow())
            db.add(u); db.flush()
            db.add(PatientProfile(user_id=u.id, **p))
            for name, dose, freq in spec["meds"]:
                db.add(Medication(user_id=u.id, name=name, normalized_name=kb.normalized_name(name), dose=dose, frequency=freq, status="active", source="manual"))
            for c in spec["conds"]:
                db.add(Condition(user_id=u.id, name=c, condition_key=guess_condition_key(c), status="active", source="manual"))
            for a, react, sev in spec["allergies"]:
                db.add(Allergy(user_id=u.id, allergen=a, reaction=react, severity=sev, source="manual"))
            if spec["email"].startswith("ramesh"):
                db.add(Document(user_id=u.id, filename="demo-discharge-summary.txt", content_type="text/plain", text=SAMPLE_REPORT, status="pending"))
            db.flush()
            if spec["analyse"]:
                prof = {**p, "age": engine.age_from(p["dob"])}
                meds = [{"name": n, "dose": d, "frequency": f, "status": "active"} for n, d, f in spec["meds"]]
                conds = [{"name": c, "condition_key": guess_condition_key(c), "status": "active"} for c in spec["conds"]]
                alls = [{"allergen": a, "reaction": r} for a, r, _ in spec["allergies"]]
                res = engine.analyze(kb, prof, meds, conds, alls)
                db.add(AnalysisRun(user_id=u.id, score=res["overall"]["score"], level=res["overall"]["level"], result=jsonable_encoder(res),
                                   snapshot=jsonable_encoder({"profile": prof, "medications": meds, "conditions": conds, "allergies": alls})))
            db.commit(); made += 1
            unk = [n for n, *_ in spec["meds"] if not kb.normalized_name(n)]
            print(f"created  {spec['email']:34s} {p['full_name']:18s} meds={len(spec['meds'])}" + (f"  not-in-KB={unk}" if unk else ""))
    print(f"\n{made} demo patients created. Password for all: {PASSWORD}")


if __name__ == "__main__":
    main()
