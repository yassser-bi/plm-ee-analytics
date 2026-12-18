# Guide utilisateur — Dashboard « Qualité EE & pilotage des ECR »

*Support de formation pour les équipes métier (architectes EE, responsables qualité, pilotes ECR). Durée : 30 min.*

## À qui sert ce dashboard ?
| Profil | Usage principal |
|---|---|
| Responsable qualité | Repérer les ECU et fournisseurs qui dérivent (pages 2–3) |
| Pilote ECR / chef de projet | Savoir quelles demandes de modification relancer (pages 4–5) |
| Management | Vue synthétique mensuelle (page 1) |

## Données
- Mises à jour **chaque jour à 6h**. La date de dernière actualisation est affichée en haut à droite.
- Sources : PLM (pièces, nomenclatures, ECR), bancs de validation, remontées terrain (DTC).

## Lire les indicateurs
| Indicateur | Définition | Bon signe |
|---|---|---|
| Taux d'échec test | % de tests banc en échec | en baisse |
| DTC / 1000 véhicules | véhicules ayant remonté un défaut pour 1000 véhicules équipés | < moyenne du domaine |
| % ECR en retard | ECR clôturées après leur échéance (SLA selon priorité) | < 20 % |
| Risque ML | probabilité estimée qu'une ECR ouverte dépasse son échéance | — |

## Pas à pas
1. **Page Vue d'ensemble** : choisissez le *Domaine* et l'*Année* dans les segments à gauche.
2. Cliquez sur une barre ou un point : tous les visuels se filtrent (cliquez à nouveau pour annuler).
3. **Clic droit → Explorer** sur un ECU pour voir le détail de ses tests et défauts.
4. **Page Risque ML** : triez par *risk_score*. Les ECR en rouge sont à traiter en priorité.
5. Export : `…` sur un visuel → *Exporter les données* (Excel).

## ⚠️ Limites à connaître
- Le score de risque est une **aide à la décision**, pas une certitude : il se trompe environ 1 fois sur 4–5.
- Le parc « véhicules équipés » est **estimé** à partir des volumes planifiés des projets.
- Un ECU sans test n'apparaît pas dans le taux d'échec : vérifiez la colonne *Nb tests*.

## FAQ
- *Un chiffre me paraît faux* → notez la page, les filtres et la valeur, et contactez l'équipe data.
- *Je veux un nouvel indicateur* → décrivez la question métier à laquelle il répond.
