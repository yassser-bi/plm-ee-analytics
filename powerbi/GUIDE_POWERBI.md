# Dashboard Power BI — « Qualité EE & pilotage des ECR »

## 1. Connexion aux données

### Option A — Connecteur Databricks (ce qu'on fait en entreprise)
1. Dans Databricks : **SQL Warehouses** → ouvrez le warehouse → onglet **Connection details** → notez *Server hostname* et *HTTP path*.
2. Avatar → **Settings → Developer → Access tokens** → générez un token personnel.
3. Power BI Desktop → **Obtenir des données → Azure Databricks** → collez hostname + HTTP path → mode **Import** → authentification *Personal Access Token*.
4. Sélectionnez `workspace > plm > gold_*` (toutes les tables `gold_`).

### Option B — CSV (si le connecteur pose problème)
Lancez le notebook `05_export_powerbi`, téléchargez les CSV du volume `exports`, puis **Obtenir des données → Texte/CSV**.

## 2. Modèle en étoile (vue Modèle)

Créez une table calendrier : **Modélisation → Nouvelle table**
```DAX
Calendrier =
ADDCOLUMNS (
    CALENDAR ( DATE ( 2023, 1, 1 ), DATE ( 2026, 12, 31 ) ),
    "Année", YEAR ( [Date] ),
    "Mois", FORMAT ( [Date], "yyyy-mm" ),
    "Trimestre", "T" & QUARTER ( [Date] )
)
```
Marquez-la comme table de dates, puis créez les relations (cardinalité *plusieurs à un*, filtre unidirectionnel) :

| Depuis (fait) | Vers (dimension) |
|---|---|
| `gold_fact_ecr[part_number]` | `gold_dim_part[part_number]` |
| `gold_fact_ecr[project_code]` | `gold_dim_project[project_code]` |
| `gold_fact_ecr[opened_date]` | `Calendrier[Date]` |
| `gold_fact_tests_daily[part_number]` | `gold_dim_part[part_number]` |
| `gold_fact_tests_daily[test_date]` | `Calendrier[Date]` |
| `gold_fact_dtc_monthly[part_number]` | `gold_dim_part[part_number]` |
| `gold_fact_dtc_monthly[project_code]` | `gold_dim_project[project_code]` |
| `gold_fact_dtc_monthly[month]` | `Calendrier[Date]` |
| `gold_ml_ecr_risk[ecr_id]` | `gold_fact_ecr[ecr_id]` (1-1) |

> ⚠️ `gold_fact_ecr` contient aussi `domain` et `supplier` (dénormalisés) : dans les visuels, utilisez plutôt ceux de `gold_dim_part` pour que les filtres agissent sur **tous** les faits.

## 3. Mesures DAX (créez une table vide « _Mesures » pour les ranger)

```DAX
Nb tests = SUM ( gold_fact_tests_daily[n_tests] )
Nb échecs = SUM ( gold_fact_tests_daily[n_fail] )
Taux échec test = DIVIDE ( [Nb échecs], [Nb tests] )

Nb DTC = SUM ( gold_fact_dtc_monthly[n_events] )
DTC critiques = SUM ( gold_fact_dtc_monthly[n_critical] )

Nb ECR = COUNTROWS ( gold_fact_ecr )
ECR ouvertes = CALCULATE ( [Nb ECR], gold_fact_ecr[status] IN { "Open", "In Review" } )
ECR clôturées = CALCULATE ( [Nb ECR], gold_fact_ecr[status] = "Closed" )
% ECR en retard = DIVIDE ( CALCULATE ( [Nb ECR], gold_fact_ecr[is_late] = 1 ), [ECR clôturées] )
Délai moyen ECR (j) = AVERAGE ( gold_fact_ecr[lead_time_days] )

ECR à risque élevé = CALCULATE ( COUNTROWS ( gold_ml_ecr_risk ), gold_ml_ecr_risk[risk_level] = "Élevé" )

-- Time intelligence
Nb DTC M-1 = CALCULATE ( [Nb DTC], DATEADD ( Calendrier[Date], -1, MONTH ) )
Évolution DTC % = DIVIDE ( [Nb DTC] - [Nb DTC M-1], [Nb DTC M-1] )
Nb DTC cumul annuel = TOTALYTD ( [Nb DTC], Calendrier[Date] )

-- Classement (utile dans un tableau par fournisseur)
Rang fournisseur (échec) = RANKX ( ALL ( gold_dim_part[supplier] ), [Taux échec test], , DESC )
```

## 4. Pages du rapport

| Page | Visuels | Question métier |
|---|---|---|
| **1. Vue d'ensemble** | 4 cartes KPI (Taux échec test, Nb DTC, ECR ouvertes, % ECR en retard) ; courbe Nb DTC par mois ; segments Domaine / Projet / Année | « Comment va la qualité EE ce mois-ci ? » |
| **2. Qualité composants** | Matrice domaine → ECU avec mise en forme conditionnelle sur Taux échec ; nuage de points `test_fail_rate` × `dtc_per_1000_vehicles` (table `gold_part_quality`) | « Quels ECU sont à surveiller ? Le banc prédit-il le terrain ? » |
| **3. Fournisseurs** | Tableau `gold_supplier_scorecard` + barres Taux échec par fournisseur | « Quel fournisseur dégrade la qualité ? » |
| **4. Pilotage ECR** | Courbe ouvertes vs clôturées par mois ; barres délai moyen par raison ; jauge % en retard | « Le processus de changement est-il maîtrisé ? » |
| **5. Risque ML** | Tableau des ECR ouvertes trié par `risk_score` (mise en forme rouge/orange/vert sur `risk_level`), filtres fournisseur/priorité | « Quelles ECR relancer cette semaine ? » |

## 5. Bonnes pratiques
- **Modèle en étoile** plutôt qu'une grosse table plate : plus rapide, mesures plus simples.
- **Import vs DirectQuery** : Import = rapide, données figées au refresh ; DirectQuery = temps réel, dépend du warehouse.
- **Mesures** (calculées au moment du filtre) vs **colonnes calculées** (stockées) : préférez les mesures.
- `CALCULATE` modifie le **contexte de filtre** ; `DIVIDE` évite les divisions par zéro.
- Publication sur Power BI Service + **actualisation planifiée** + **RLS** (sécurité au niveau des lignes, ex. un fournisseur ne voit que ses pièces).
