"""Runtime knowledge base: drugs/foods, curated interaction rules (editable in the admin console) and the ML fallback."""
import json, os, re, threading, logging
import numpy as np
from rapidfuzz import process, fuzz
from sqlalchemy import select, func
from sqlalchemy.orm import Session
from ..models import KBDrug, KBInteraction

log = logging.getLogger("sanjeevani.kb")
HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA = os.path.join(HERE, "data")
ART = os.path.join(HERE, "ml_artifacts")
_lock = threading.Lock()
_kb = None


def norm(s: str) -> str:
    return " ".join((s or "").lower().replace("_", " ").split())


# "Tab. Telma 40 mg", "cap omez 20", "inj monocef 1 g", "Dolo-650", "Glycomet GP 2" -> brand stem
_FORM = re.compile(r"^(?:tab|tabs|tablet|cap|caps|capsule|inj|injection|syp|syrup|susp|t|c)\.?\s+")
_DOSE = re.compile(r"[\s-]*\d+(?:\.\d+)?(?:\s*/\s*\d+(?:\.\d+)?)*\s*(?:mg|mcg|µg|ug|g|ml|iu|k|units?|%)?\s*$")
_RELEASE = re.compile(r"[\s-]+(?:sr|er|xr|xl|cr|od|mr|la|ds|forte|plus)$")


def _stems(key: str):
    """Progressively strip dosage-form prefix, strength and release suffix. Yields candidate lookup keys."""
    seen = []
    k = key
    for step in (lambda s: _FORM.sub("", s), lambda s: _DOSE.sub("", s).strip(), lambda s: _RELEASE.sub("", s).strip(), lambda s: _DOSE.sub("", s).strip()):
        k = step(k)
        if k and k not in seen and k != key:
            seen.append(k)
    return seen


FDC_FILE = os.path.join(DATA, "fdc.json")


class MLModel:
    def __init__(self):
        import xgboost as xgb
        self.xgb = xgb
        self.meta = json.load(open(os.path.join(ART, "meta.json")))
        self.metrics = json.load(open(os.path.join(ART, "metrics.json")))
        self.booster = xgb.Booster(); self.booster.load_model(os.path.join(ART, "model.json"))
        self.tag_i = {t: i for i, t in enumerate(self.meta["tags"])}
        self.cls_i = {c: i for i, c in enumerate(self.meta["classes"])}

    def predict(self, da: dict, db: dict):
        n = len(self.tag_i)
        a = np.zeros(n); b = np.zeros(n)
        for t in da["tags"]:
            if t in self.tag_i: a[self.tag_i[t]] = 1
        for t in db["tags"]:
            if t in self.tag_i: b[self.tag_i[t]] = 1
        ci = sorted([self.cls_i.get(da["class_name"], 0), self.cls_i.get(db["class_name"], 0)])
        x = np.concatenate([np.maximum(a, b), np.minimum(a, b), ci]).reshape(1, -1)
        p = self.booster.predict(self.xgb.DMatrix(x))[0]
        k = int(np.argmax(p))
        return self.meta["labels"][k], float(p[k])


class KB:
    def __init__(self, drugs, interactions):
        self.drugs, self.alias, self.pairs = {}, {}, {}
        for d in drugs:
            rec = {"name": d.name, "class_name": d.class_name, "kind": d.kind, "tags": list(d.tags or [])}
            self.drugs[norm(d.name)] = rec
            self.alias[norm(d.name)] = norm(d.name)
            for s in d.synonyms or []:
                self.alias.setdefault(norm(s), norm(d.name))
        for r in interactions:
            a, b = norm(r.drug_a), norm(r.drug_b)
            self.pairs[frozenset((a, b))] = {"drug_a": r.drug_a, "drug_b": r.drug_b, "severity": r.severity, "mechanism": r.mechanism,
                                             "effect": r.effect, "management": r.management, "diet_advice": r.diet_advice}
        self.alias_keys = [k for k in self.alias if len(k) >= 5]
        # Indian fixed-dose combinations: brand -> component canonical names (only components present in the KB)
        self.fdc = {}
        try:
            for k, comps in json.load(open(FDC_FILE, encoding="utf-8")).items():
                keep = [norm(c) for c in comps if norm(c) in self.drugs]
                if len(keep) >= 2 and norm(k) not in self.alias:
                    self.fdc[norm(k)] = keep
        except FileNotFoundError:
            pass
        try:
            self.ml = MLModel()
        except Exception as e:  # service keeps working on curated rules only
            log.error("ML model unavailable: %s", e); self.ml = None

    def resolve(self, name: str, fuzzy: bool = True):
        """Map free text (brand, generic, misspelling) to a canonical KB drug record, or None."""
        key = norm(name)
        if key in self.alias:
            return self.drugs[self.alias[key]]
        if key in self.fdc:
            return None  # a combination - use resolve_all()
        for k in _stems(key):
            if k in self.fdc:
                return None  # a combination - use resolve_all()
            if k in self.alias:
                return self.drugs[self.alias[k]]
        if fuzzy:
            k = (_stems(key) or [key])[-1]
            if len(k) >= 5 and " " not in k:
                hit = process.extractOne(k, self.alias_keys, scorer=fuzz.ratio, score_cutoff=88)
                if hit:
                    return self.drugs[self.alias[hit[0]]]
        return None

    def fdc_components(self, name: str):
        key = norm(name)
        for k in [key] + _stems(key):
            if k in self.fdc:
                return [self.drugs[c] for c in self.fdc[k]]
        return None

    def resolve_all(self, name: str, fuzzy: bool = True):
        """Like resolve(), but also expands Indian FDC brands ('Telma-H 40') and 'A + B' entries into their components."""
        d = self.resolve(name, fuzzy)
        if d:
            return [d]
        comps = self.fdc_components(name)
        if comps:
            return comps
        if "+" in name:
            parts = [self.resolve(p.strip(), fuzzy) for p in name.split("+") if p.strip()]
            if parts and all(parts):
                return parts
        return []

    def normalized_name(self, name: str):
        """Canonical label stored on a medication row ('Telmisartan + Hydrochlorothiazide' for an FDC), or None."""
        recs = self.resolve_all(name)
        return " + ".join(r["name"] for r in recs) if recs else None

    def pair(self, a: str, b: str):
        return self.pairs.get(frozenset((norm(a), norm(b))))

    def classes_of(self, name: str):
        d = self.drugs.get(norm(name)); return d["class_name"] if d else None


def seed_kb(db: Session) -> dict:
    """Sync the shipped KB files into the database at every start. Additive only:
    new drugs, new interaction pairs and new synonyms are added; existing rows (including
    doctors' edits in the Data Explorer) are never changed or deleted."""
    syn = json.load(open(os.path.join(DATA, "synonyms.json"), encoding="utf-8"))
    have = {d.name.lower(): d for d in db.scalars(select(KBDrug))}
    nd = ns = ni = 0
    for d in json.load(open(os.path.join(DATA, "kb_drugs.json"), encoding="utf-8")):
        row = have.get(d["name"].lower())
        if row is None:
            db.add(KBDrug(name=d["name"], class_name=d["class_name"], kind=d["kind"], tags=d["tags"], synonyms=syn.get(d["name"], []))); nd += 1
        else:
            cur = list(row.synonyms or [])
            extra = [s for s in syn.get(d["name"], []) if s not in cur]
            if extra:
                row.synonyms = cur + extra; ns += len(extra)
    pairs = {frozenset((a.lower(), b.lower())) for a, b in db.execute(select(KBInteraction.drug_a, KBInteraction.drug_b))}
    for r in json.load(open(os.path.join(DATA, "kb_interactions.json"), encoding="utf-8")):
        k = frozenset((r["drug_a"].lower(), r["drug_b"].lower()))
        if k not in pairs:
            db.add(KBInteraction(**r)); pairs.add(k); ni += 1
    db.commit()
    if nd or ns or ni:
        log.warning("KB sync: +%d drugs, +%d synonyms, +%d interactions", nd, ns, ni)
    return {"drugs": nd, "synonyms": ns, "interactions": ni}


def get_kb(db: Session | None = None) -> KB:
    global _kb
    if _kb is None:
        with _lock:
            if _kb is None:
                from ..db import SessionLocal
                own = db is None
                s = db or SessionLocal()
                try:
                    _kb = KB(s.scalars(select(KBDrug)).all(), s.scalars(select(KBInteraction)).all())
                finally:
                    if own: s.close()
    return _kb


def invalidate():
    global _kb
    with _lock:
        _kb = None
