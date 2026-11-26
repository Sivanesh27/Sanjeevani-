# Testing Sanjeevani AI - feature by feature

All patient data below is **fictional demo data**.

## 0. One-time setup

```powershell
# backend (Windows PowerShell)
cd backend
python -m venv .venv                      # already created
.\.venv\Scripts\pip install -r requirements.txt
python scripts/generate_secrets.py        # copy SECRET_KEY + FIELD_ENCRYPTION_KEYS into backend/.env
copy .env.example .env                    # then edit: paste the keys, set ADMIN_EMAIL / ADMIN_PASSWORD
                                          # leave DATABASE_URL empty for local SQLite
.\.venv\Scripts\python scripts/seed_demo.py          # creates the 10 demo patients (add --reset to recreate)
.\.venv\Scripts\uvicorn app.main:app --reload --port 8000

# frontend (new terminal)
cd frontend
npm install
npm run dev                               # http://localhost:5173
```

**Already have a database from before this update?** The KB only auto-seeds into an empty table. Run
`.\.venv\Scripts\python scripts/import_kb.py`, then press **Reload KB** in the doctor console (or restart the API).

Automated tests: `cd backend; .\.venv\Scripts\python -m pytest -q` → expect **40 passed**.

## 1. Demo logins (password for all: `Demo@12345`)

| # | Login e-mail | Who | What it is built to show | Pre-analysed? |
|---|---|---|---|---|
| 1 | ramesh.demo@sanjeevani.test | 68 M, CKD + DM + HTN | FDCs (Glycomet-GP, Telma-H), eGFR **estimated** from creatinine 1.9, K⁺ 5.4, NSAID + CKD, pending report in Medical | Yes |
| 2 | lakshmi.demo@sanjeevani.test | 72 F, AF | Acitrom + Metrogyl (Major), INR 3.4 factor, ulcer history, garlic supplement, "no alcohol 72 h" diet rule | Yes |
| 3 | arjun.demo@sanjeevani.test | 34 M | Serotonin syndrome: Nexito Plus + Ultracet + Linezolid + Sumatriptan; heavy alcohol, smoker | No - run it |
| 4 | priya.demo@sanjeevani.test | 29 F, **pregnant** | Telma in pregnancy = Critical; **penicillin allergy vs Augmentin**; thyroxine timing with Shelcal/Orofer | Yes |
| 5 | fatima.demo@sanjeevani.test | 31 F, TB | AKT-4 kit expands to 4 drugs; rifampicin + Mala-D (contraceptive failure); paracetamol + INH; raised ALT/AST | No |
| 6 | suresh.demo@sanjeevani.test | 58 M, CAD | Sorbitrate + Manforce (nitrate + sildenafil, contraindicated); clopidogrel + omeprazole; low BP 98 & HR 56 | Yes |
| 7 | anita.demo@sanjeevani.test | 63 F, RA + asthma | Methotrexate + Septran (Major); HCQ + Azee (QT); **sulfa allergy vs Septran**; low K⁺ 3.3 | No |
| 8 | vikram.demo@sanjeevani.test | 40 M | **Control**: Montair-LC + vitamin D. Expect level **None** with "not proof of safety" wording | Yes |
| 9 | kavya.demo@sanjeevani.test | 26 F, epilepsy | Valparin + Lamitor (drug-level rule), Etizola, ofloxacin + seizures, carbamazepine allergy | No |
| 10 | gopal.demo@sanjeevani.test | 81 M | 11 medicines (polypharmacy points), sedative + anticholinergic load, glaucoma, sleep apnea, **Liv.52 = "not checked"** | No |

Demo patients have **no face enrolled** - sign in with password. To test face features, register a new account yourself (section 3).

## 2. Patient features

Tick each box as you go. "Expected" is what a pass looks like.

### Sign-in and session
- [ ] **Password login** - `/login` as Ramesh → lands on `/app` dashboard.
- [ ] **Wrong password lockout** - 5 wrong passwords on Kavya → account locked message; the 6th attempt fails even with the right password. (To reset it: doctor console → Patients → Kavya → reset/unlock.)
- [ ] **Logout** and use the browser Back button → you are sent back to login, not shown data.
- [ ] **Forgot password** - `/forgot` → always shows the same generic message, even for an unknown e-mail (no account enumeration). Actually sending e-mail needs Brevo keys.

### Dashboard (`/app`)
- [ ] Ramesh: shows latest analysis **Critical**, profile completeness %, counts of meds/conditions.
- [ ] Arjun: shows "never analysed" / prompts you to run an analysis.

### Profile (`/app/profile`)
- [ ] Edit Ramesh's weight 82 → 95 and save → BMI updates (≈33.7); re-run analysis → "Obesity" appears under derived conditions.
- [ ] Clear serum creatinine → eGFR disappears from the analysis' patient panel.

### Medical records (`/app/medical`)
- [ ] **Brand + dose recognised** - add `Tab. Wysolone 10 mg` → saved with the green "in KB" mark as Prednisolone.
- [ ] **FDC recognised** - add `Telmikind-AM 40` → normalised to "Telmisartan + Amlodipine".
- [ ] **Typo recognised** - add `Metfromin` → resolves to Metformin.
- [ ] **Unknown medicine** - add `Liv.52` → saved but marked not in the knowledge base.
- [ ] Mark a medicine **stopped** → it disappears from the next analysis.
- [ ] Add/edit/delete a condition and an allergy.

### Report → NER (`/app/medical`, report section)
Ramesh already has a pending `demo-discharge-summary.txt`. To test from scratch, paste this as any patient:

```
DISCHARGE SUMMARY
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
```
Expected:
- [ ] Medicines: **Metformin + Glimepiride**, **Telmisartan + Hydrochlorothiazide**, Aspirin, Atorvastatin, with OD/BD/HS frequency.
- [ ] Brufen flagged as **stopped**, not added as active.
- [ ] Epilepsy flagged as **family history**, not the patient's own condition.
- [ ] Allergy: Sulfa. Labs: creatinine, K⁺, HbA1c, BP filled in.
- [ ] Untick one item → **Apply** → only the ticked items are saved; applying twice does not duplicate.
- [ ] Upload a **text-based PDF** → same extraction. Upload a scanned/photo PDF → clear "no text / OCR not enabled" error. Upload a `.docx` → "Supported files" error.

### Analysis (`/app/analysis`) - the core feature
Run it for each profile and check:

| Profile | Must see |
|---|---|
| Ramesh | Critical; Telma-H and Glycomet-GP split into their parts; eGFR shown as **est.**; NSAID + kidney disease precaution; potassium foods + "low-sodium salt" in **avoid**; "+ points" factors listed under each interaction |
| Lakshmi | Acenocoumarol + Metronidazole **Major**; "INR already high (3.4)" factor; garlic supplement + anticoagulant; diet: no alcohol for 72 h |
| Arjun | Linezolid + Escitalopram **Major** (serotonin syndrome); Tramadol + Escitalopram; heavy-alcohol factor |
| Priya | Precaution **Critical**: Telmisartan in pregnancy; allergy alert **High** for Amoxicillin/Clavulanate; timing advice for levothyroxine vs calcium/iron |
| Fatima | AKT-4 shown as Rifampin, Isoniazid, Pyrazinamide, Ethambutol; Rifampin + oral contraceptive **Major**; liver-test monitoring; rifampicin empty-stomach timing |
| Suresh | Isosorbide dinitrate + Sildenafil **Major** (rated High); Ivabradine + Metoprolol; Clopidogrel + Omeprazole; "Low blood pressure (98)" and "Slow pulse (56)" factors |
| Anita | Methotrexate + Cotrimoxazole **Major**; HCQ + Azithromycin **Major**; sulfa allergy → **High** alert on Cotrimoxazole; low-K⁺ factor; ECG + retina-exam monitoring |
| Vikram | Level **None**, and the "no interaction found does not prove safety" disclaimer |
| Kavya | Valproate + Lamotrigine **Major** (rash/SJS); Ofloxacin precaution for seizure disorder; carbamazepine-allergy note on Lamotrigine (soft) |
| Gopal | Polypharmacy factor ("11 medicines"); sedatives in elderly **High**; anticholinergics + glaucoma **High**; sleep apnea + sedatives; **Liv.52 under "not checked"** and in questions for the doctor |

Also check:
- [ ] "Possible interactions (unverified estimate)" section only shows model estimates, capped at Moderate.
- [ ] **Print / PDF** button produces a readable report.
- [ ] Analysis history keeps earlier runs.

### Settings (`/app/settings`)
- [ ] Change password → old one stops working.
- [ ] **Export my data** → JSON download containing profile, meds, analyses.
- [ ] Theme toggle light/dark.
- [ ] **Delete account** (try on a throwaway account) → you can't log in again; doctor console no longer lists it.

## 3. Face features (needs a webcam; `localhost` or HTTPS)
- [ ] **Register** at `/register` with a new e-mail → profile step → face step: allow camera, align face, complete the random **blink or head-turn** challenge.
- [ ] Holding up a **printed photo** should fail the liveness step.
- [ ] Log out → `/login` → **Sign in with face** → works for you; a different person's face is rejected.
- [ ] Settings → **Require face check** on → password login now also asks for the face (2-factor).
- [ ] Doctor console → that patient → face photo is visible.

## 4. Doctor console (`/admin/login`)
Log in with `ADMIN_EMAIL` / `ADMIN_PASSWORD` from `backend/.env`. There is no doctor registration, by design.

- [ ] **Overview** - patient count (≥10), KB counts show **368 drugs / ~3,945 interactions**, "never analysed" = 5 after a fresh seed.
- [ ] **Patients** - search "Iyer" → Ramesh; open him → edit a medicine, run an analysis on his behalf.
- [ ] Disable Vikram → he can't log in; enable → he can again. Reset a locked account (Kavya from section 2).
- [ ] **Data Explorer** (`/admin/data`) - open `kb_interactions`, search "Lamotrigine", edit the management text, then **Reload KB** on the overview → the new text appears in Kavya's next analysis.
- [ ] Add a brand synonym: `kb_drugs` → open Telmisartan → add `"telmisartan-new-brand"` to synonyms → Reload KB → adding that name as a medicine now shows it as in the KB.
- [ ] **Audit log** (`/admin/audit`) - every view and edit above is listed with doctor e-mail, action and time, and it cannot be edited.
- [ ] Doctor session idle 30 min → logged out.
- [ ] Optional: `ADMIN_REQUIRE_OTP=true` + Brevo keys → login asks for an e-mailed code.

## 5. Security / isolation spot checks
- [ ] Logged in as Ramesh, call `GET /api/patient/...` endpoints in the browser devtools; there is no way to pass another patient's id - you only ever get your own data.
- [ ] A patient opening `/admin` is redirected away.
- [ ] Any POST without the `X-CSRF-Token` header (e.g. from devtools `fetch`) → 403.
- [ ] Database file: phone, address, notes, report text and face data columns are encrypted gibberish, not plain text.

## 6. Mobile / responsive
- [ ] Chrome devtools device mode (iPhone, Pixel): bottom tab bar, no sideways scrolling on Analysis and Medical.
- [ ] On a real phone you need HTTPS for the camera: `cloudflared tunnel --url http://localhost:5173` (or deploy to Vercel).
- [ ] "Add to home screen" installs it as an app (PWA).

## What the KB now covers (and doesn't)
- 368 drugs/foods in 122 classes, ~3,945 interaction records, 731 brand names (many Indian), 56 Indian combination brands.
- It is **not every drug sold in India**. Anything it doesn't know is shown as "not checked" - never as safe.
- The new rules were written from standard pharmacology references but **have not been clinically reviewed**. Have a pharmacist audit `ml/kb_india.py` before real use.
