-- =====================================================================
--  Requêtes d'analyse SQL — à exécuter dans le SQL Editor Databricks
--  (USE CATALOG workspace; USE SCHEMA plm;)
-- =====================================================================
USE CATALOG workspace;
USE SCHEMA plm;

-- ---------------------------------------------------------------------
-- 1. agrégations & jointures
-- ---------------------------------------------------------------------
-- Q1. Nombre d'ECU par domaine et par état de cycle de vie.
SELECT domain, lifecycle_state, COUNT(*) AS nb
FROM silver_parts
GROUP BY domain, lifecycle_state
ORDER BY domain, nb DESC;

-- Q2. Taux d'échec des tests par type de test, du pire au meilleur.
SELECT test_type, COUNT(*) AS n, ROUND(AVG(is_fail) * 100, 2) AS fail_pct
FROM silver_tests
GROUP BY test_type
ORDER BY fail_pct DESC;

-- Q3. Les ECU présents dans la BOM d'au moins 3 projets.
SELECT part_number, COUNT(DISTINCT project_code) AS nb_projects
FROM silver_bom
GROUP BY part_number
HAVING COUNT(DISTINCT project_code) >= 3
ORDER BY nb_projects DESC;

-- Q4. ECU sans aucun test de validation (anti-jointure) : risque qualité !
SELECT p.part_number, p.part_name, p.lifecycle_state
FROM silver_parts p
LEFT ANTI JOIN silver_tests t ON p.part_number = t.part_number;

-- ---------------------------------------------------------------------
-- 2. CTE, CASE, dates
-- ---------------------------------------------------------------------
-- Q5. Par mois d'ouverture : ECR ouvertes, clôturées, % en retard.
SELECT date_trunc('MONTH', opened_date) AS month,
       COUNT(*) AS opened,
       COUNT_IF(status = 'Closed') AS closed,
       ROUND(AVG(is_late) * 100, 1) AS late_pct
FROM silver_ecr
GROUP BY ALL
ORDER BY month;

-- Q6. Délai moyen de traitement des ECR par raison et priorité (seulement les clôturées).
SELECT reason, priority, ROUND(AVG(lead_time_days), 1) AS avg_lead, COUNT(*) AS n
FROM silver_ecr
WHERE status = 'Closed'
GROUP BY reason, priority
ORDER BY avg_lead DESC;

-- ---------------------------------------------------------------------
-- 3. Window functions
-- ---------------------------------------------------------------------
-- Q7. Top 3 des ECU les plus défaillants (DTC) dans chaque domaine.
WITH d AS (
  SELECT p.domain, p.part_number, p.part_name, COUNT(*) AS n_dtc
  FROM silver_dtc e JOIN silver_parts p USING (part_number)
  GROUP BY ALL
)
SELECT * FROM (
  SELECT d.*, ROW_NUMBER() OVER (PARTITION BY domain ORDER BY n_dtc DESC) AS rn
  FROM d
) WHERE rn <= 3;
-- variante Databricks : ... QUALIFY ROW_NUMBER() OVER (...) <= 3

-- Q8. Évolution mensuelle des DTC + moyenne glissante sur 3 mois + variation vs mois précédent.
WITH m AS (
  SELECT date_trunc('MONTH', event_date) AS month, COUNT(*) AS n
  FROM silver_dtc GROUP BY ALL
)
SELECT month, n,
       ROUND(AVG(n) OVER (ORDER BY month ROWS BETWEEN 2 PRECEDING AND CURRENT ROW), 0) AS moving_avg_3m,
       n - LAG(n) OVER (ORDER BY month) AS delta_vs_prev
FROM m ORDER BY month;

-- Q9. Pour chaque VIN, le délai (en km) entre deux DTC consécutifs : détecter les véhicules "récidivistes".
SELECT vin, event_ts, dtc_code, mileage_km,
       mileage_km - LAG(mileage_km) OVER (PARTITION BY vin ORDER BY event_ts) AS km_since_prev_dtc
FROM silver_dtc
QUALIFY COUNT(*) OVER (PARTITION BY vin) > 1
ORDER BY vin, event_ts;
