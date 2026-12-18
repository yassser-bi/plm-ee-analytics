"""
Générateur de données synthétiques PLM / architecture EE automobile.

Produit 6 fichiers CSV "bruts" (volontairement sales, comme en vrai) :
  - ecu_parts.csv         : référentiel PLM des calculateurs (ECU)
  - vehicle_projects.csv  : projets véhicules (plateforme, usine, SOP)
  - bom.csv               : nomenclature (quels ECU dans quel projet)
  - test_results.csv      : résultats de validation banc (HIL, CEM, thermique...)
  - dtc_events.csv        : codes défauts remontés du terrain (DTC)
  - change_requests.csv   : demandes de modification (ECR) — cible du modèle ML

Aucune dépendance externe (stdlib uniquement) : fonctionne en local et sur Databricks.

Usage local :
    python src/plm/generate_data.py --out data/raw
"""
import argparse
import csv
import os
import random
from datetime import date, datetime, timedelta

SEED = 42

DOMAINS = {
    "Body": ["BCM - Body Control Module", "Door Control Unit", "Seat Control Module"],
    "ADAS": ["Front Camera ECU", "Radar Control Unit", "ADAS Domain Controller"],
    "Powertrain": ["Engine Control Unit", "BMS - Battery Management", "Inverter Control Unit"],
    "Chassis": ["EPS Control Unit", "ABS/ESP Module", "Airbag Control Unit"],
    "Infotainment": ["Head Unit", "Instrument Cluster", "Audio Amplifier"],
    "Connectivity": ["Central Gateway", "Telematics Control Unit", "V2X Module"],
}
# Fournisseurs fictifs + facteur qualité caché (1.0 = moyen, >1 = plus de défauts)
SUPPLIERS = {
    "Voltara Systems": 0.7,
    "Nexum Electronics": 1.0,
    "Kairo Automotive": 1.4,
    "Altis Components": 0.9,
    "Mekra Electronics": 1.8,
    "Orionis Tech": 1.1,
}
NETWORKS = ["CAN", "CAN-FD", "LIN", "Ethernet", "FlexRay"]
DTC_BY_DOMAIN = {
    "Body": ["B1001", "B1342", "B2210", "U0140"],
    "ADAS": ["C1A01", "C1A45", "U0235", "U0428"],
    "Powertrain": ["P0A80", "P0AFA", "P1E00", "U0111"],
    "Chassis": ["C0035", "C0550", "B0001", "U0126"],
    "Infotainment": ["B1500", "U0155", "U0184", "B15FF"],
    "Connectivity": ["U0100", "U0001", "U0198", "U3000"],
}
TEST_TYPES = {"HIL": 0.06, "Functional": 0.05, "EMC": 0.09, "Thermal": 0.07, "Vibration": 0.04}
ECR_REASONS = {  # raison -> (effet sur délai en jours)
    "Software bug": 4,
    "Cost reduction": 10,
    "Supplier change": 22,
    "Regulation": 12,
    "Obsolescence": 18,
    "Performance improvement": 6,
}
PRIORITY_SLA = {"Critical": 10, "High": 20, "Medium": 35, "Low": 60}  # jours cibles
PLANTS = ["Tanger", "Kenitra", "Sochaux", "Vigo", "Trnava"]


def _dirty_domain(domain: str, rnd: random.Random) -> str:
    """Simule une saisie manuelle incohérente dans le PLM."""
    r = rnd.random()
    if r < 0.10:
        return domain.lower()
    if r < 0.18:
        return f" {domain.upper()} "
    return domain


def _dirty_date(d: date, rnd: random.Random) -> str:
    """Deux formats de date mélangés (export de deux outils différents)."""
    return d.strftime("%d/%m/%Y") if rnd.random() < 0.25 else d.isoformat()


def _rand_date(rnd: random.Random, start: date, end: date) -> date:
    return start + timedelta(days=rnd.randint(0, (end - start).days))


def _write(path: str, header: list, rows: list) -> None:
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(header)
        w.writerows(rows)


def generate(out_dir: str, n_parts: int = 120, n_tests: int = 15000,
             n_dtc: int = 20000, n_ecr: int = 3000, seed: int = SEED) -> dict:
    rnd = random.Random(seed)
    os.makedirs(out_dir, exist_ok=True)
    today = date(2026, 12, 1)

    # ---------- 1. Référentiel ECU (PLM part master) ----------
    parts = []  # version "propre" gardée en mémoire pour générer le reste
    part_rows = []
    for i in range(n_parts):
        domain = rnd.choice(list(DOMAINS))
        supplier = rnd.choice(list(SUPPLIERS))
        p = {
            "part_number": f"ECU-{10000 + i}",
            "part_name": rnd.choice(DOMAINS[domain]),
            "domain": domain,
            "supplier": supplier,
            "hw_revision": rnd.choice("ABCD"),
            "sw_version": f"v{rnd.randint(1, 5)}.{rnd.randint(0, 9)}.{rnd.randint(0, 20)}",
            "lifecycle_state": rnd.choices(["In Work", "Released", "Obsolete"], [0.25, 0.65, 0.10])[0],
            "created_date": _rand_date(rnd, date(2021, 1, 1), date(2025, 12, 31)),
            "unit_cost_eur": round(rnd.uniform(15, 900), 2),
        }
        parts.append(p)
        cost = f"{p['unit_cost_eur']}".replace(".", ",") if rnd.random() < 0.15 else f"{p['unit_cost_eur']}"
        part_rows.append([
            p["part_number"], p["part_name"], _dirty_domain(domain, rnd),
            "" if rnd.random() < 0.03 else supplier,
            p["hw_revision"], p["sw_version"], p["lifecycle_state"],
            _dirty_date(p["created_date"], rnd), cost,
        ])
    # doublons (même pièce exportée deux fois)
    part_rows += rnd.sample(part_rows, k=max(1, n_parts // 25))
    rnd.shuffle(part_rows)
    _write(os.path.join(out_dir, "ecu_parts.csv"),
           ["part_number", "part_name", "domain", "supplier", "hw_revision", "sw_version",
            "lifecycle_state", "created_date", "unit_cost_eur"], part_rows)

    # ---------- 2. Projets véhicules ----------
    projects = []
    for i, platform in enumerate(["EV-A", "EV-A", "EV-B", "ICE-C", "HEV-D", "EV-B", "HEV-D", "EV-E"]):
        projects.append({
            "project_code": f"PRJ-{platform}-{i + 1:02d}",
            "platform": platform,
            "plant": rnd.choice(PLANTS),
            "sop_date": _rand_date(rnd, date(2022, 1, 1), date(2026, 6, 30)),
            "planned_volume": rnd.choice([40000, 80000, 120000, 200000]),
        })
    _write(os.path.join(out_dir, "vehicle_projects.csv"),
           ["project_code", "platform", "plant", "sop_date", "planned_volume"],
           [[p["project_code"], p["platform"], p["plant"], p["sop_date"].isoformat(), p["planned_volume"]]
            for p in projects])

    # ---------- 3. BOM (nomenclature EE) ----------
    bom_rows, bom = [], {}
    for prj in projects:
        used = rnd.sample(parts, k=rnd.randint(25, 40))
        bom[prj["project_code"]] = used
        for p in used:
            bom_rows.append([prj["project_code"], p["part_number"], rnd.choice([1, 1, 1, 2, 4]),
                             rnd.choice(["CAN", "CAN-FD", "LIN", "Ethernet"])])
    _write(os.path.join(out_dir, "bom.csv"),
           ["project_code", "part_number", "quantity", "main_network"], bom_rows)

    # ---------- 4. Résultats de tests banc ----------
    test_rows = []
    pass_labels = ["PASS", "PASS", "PASS", "Passed", "pass", "OK"]
    fail_labels = ["FAIL", "FAIL", "Failed", "fail", "NOK"]
    for i in range(n_tests):
        p = rnd.choice(parts)
        ttype = rnd.choice(list(TEST_TYPES))
        prob_fail = TEST_TYPES[ttype] * SUPPLIERS[p["supplier"]] * (1.6 if p["hw_revision"] == "A" else 1.0)
        failed = rnd.random() < prob_fail
        result = rnd.choice(fail_labels if failed else pass_labels)
        test_rows.append([
            f"T{100000 + i}", p["part_number"], p["sw_version"],
            _rand_date(rnd, date(2023, 1, 1), today).isoformat(), ttype, result,
            "" if rnd.random() < 0.04 else rnd.randint(5, 240),
            rnd.choice(["Bench-01", "Bench-02", "Bench-03", "HIL-Rack-A", "HIL-Rack-B"]),
        ])
    _write(os.path.join(out_dir, "test_results.csv"),
           ["test_id", "part_number", "sw_version", "test_date", "test_type", "result",
            "duration_min", "bench"], test_rows)

    # ---------- 5. Événements DTC terrain ----------
    dtc_rows = []
    project_codes = list(bom)
    for i in range(n_dtc):
        prj = rnd.choice(project_codes)
        candidates = bom[prj]
        weights = [SUPPLIERS[p["supplier"]] ** 2 for p in candidates]
        p = rnd.choices(candidates, weights)[0]
        ts = datetime.combine(_rand_date(rnd, date(2023, 1, 1), today), datetime.min.time()) \
            + timedelta(seconds=rnd.randint(0, 86399))
        mileage = rnd.randint(0, 180000)
        if rnd.random() < 0.01:
            mileage = -mileage  # capteur odomètre erroné
        dtc_rows.append([
            f"E{1000000 + i}", "VF" + "".join(rnd.choices("ABCDEFGHJKLMNPRSTUVWXYZ0123456789", k=15)),
            prj, p["part_number"], rnd.choice(DTC_BY_DOMAIN[p["domain"]]),
            ts.strftime("%Y-%m-%d %H:%M:%S"), mileage, rnd.choices([1, 2, 3], [0.6, 0.3, 0.1])[0],
        ])
    dtc_rows += rnd.sample(dtc_rows, k=n_dtc // 100)  # doublons de télémétrie
    _write(os.path.join(out_dir, "dtc_events.csv"),
           ["event_id", "vin", "project_code", "part_number", "dtc_code", "event_ts",
            "mileage_km", "severity"], dtc_rows)

    # ---------- 6. Demandes de modification (ECR) ----------
    ecr_rows = []
    for i in range(n_ecr):
        p = rnd.choice(parts)
        prj = rnd.choice(project_codes)
        priority = rnd.choices(list(PRIORITY_SLA), [0.1, 0.25, 0.4, 0.25])[0]
        reason = rnd.choice(list(ECR_REASONS))
        nets = rnd.sample(NETWORKS, k=rnd.choices([1, 2, 3, 4], [0.45, 0.3, 0.18, 0.07])[0])
        effort = rnd.randint(1, 30)
        opened = _rand_date(rnd, date(2023, 1, 1), today)
        # Délai réel = fonction (cachée) des features + bruit -> signal pour le ML
        lead = (effort * 0.9 + ECR_REASONS[reason] + 6 * (len(nets) - 1)
                + 12 * (SUPPLIERS[p["supplier"]] - 1) + (8 if p["domain"] in ("ADAS", "Powertrain") else 0)
                - {"Critical": 12, "High": 6, "Medium": 0, "Low": -5}[priority]
                + rnd.gauss(0, 7))
        lead = max(1, int(lead))
        closed = opened + timedelta(days=lead)
        if rnd.random() < 0.05:
            status, closed_s = "Rejected", (opened + timedelta(days=rnd.randint(1, 10))).isoformat()
        elif closed > today:
            status, closed_s = rnd.choice(["Open", "In Review", "Open"]), ""
        else:
            status, closed_s = "Closed", closed.isoformat()
        ecr_rows.append([
            f"ECR-{2023000 + i}", p["part_number"], prj, priority, reason, "|".join(nets),
            effort, _dirty_date(opened, rnd), closed_s, status,
        ])
    _write(os.path.join(out_dir, "change_requests.csv"),
           ["ecr_id", "part_number", "project_code", "priority", "reason", "impacted_networks",
            "effort_days", "opened_date", "closed_date", "status"], ecr_rows)

    counts = {"ecu_parts": len(part_rows), "vehicle_projects": len(projects), "bom": len(bom_rows),
              "test_results": len(test_rows), "dtc_events": len(dtc_rows), "change_requests": len(ecr_rows)}
    return counts


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=os.path.join("data", "raw"))
    args = ap.parse_args()
    for name, n in generate(args.out).items():
        print(f"{name:<18} {n:>7} lignes")
