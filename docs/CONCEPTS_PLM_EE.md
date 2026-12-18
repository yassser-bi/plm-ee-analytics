# Concepts métier : PLM & architecture EE automobile

L'offre mentionne « Connaissance PLM souhaitable » et « architecture EE ». Voici le minimum à savoir expliquer.

## PLM (Product Lifecycle Management)
Système qui gère **toute la vie d'une pièce** : conception → validation → production → maintenance → fin de vie.
Outils courants : Siemens Teamcenter, Dassault 3DEXPERIENCE/ENOVIA, PTC Windchill.

| Terme | Signification | Dans le projet |
|---|---|---|
| **Part / Article** | Une pièce référencée, avec un numéro unique | `ecu_parts.part_number` |
| **Révision** | Version matérielle d'une pièce (A, B, C…) | `hw_revision` |
| **Lifecycle state** | État de maturité : *In Work* → *Released* → *Obsolete* | `lifecycle_state` |
| **BOM** (Bill of Materials) | Nomenclature : quelles pièces composent un produit. *EBOM* = vue ingénierie, *MBOM* = vue fabrication | `bom.csv` |
| **ECR** (Engineering Change Request) | Demande de modification d'une pièce (bug, coût, réglementation…) | `change_requests.csv` |
| **ECO / ECN** | Ordre / notification de modification, une fois l'ECR approuvée | — |
| **SOP** (Start Of Production) | Date de démarrage de la production en série d'un véhicule | `vehicle_projects.sop_date` |

## Architecture EE (électrique / électronique)
L'ensemble des **calculateurs**, **capteurs**, **réseaux** et **logiciels** d'un véhicule (souvent 70 à 150 calculateurs).

| Terme | Signification |
|---|---|
| **ECU** (Electronic Control Unit) | Calculateur : BCM (carrosserie), BMS (batterie), ECU moteur, caméra ADAS, gateway… |
| **Domaines** | Regroupement fonctionnel : Body, ADAS, Powertrain, Chassis, Infotainment, Connectivity |
| **Architecture zonale / domaine** | Tendance actuelle : moins d'ECU, plus puissants (domain controllers), regroupés par zone physique |
| **CAN / CAN-FD** | Bus de communication historique, robuste, ~1–5 Mbit/s |
| **LIN** | Bus lent et peu cher (lève-vitre, sièges) |
| **Automotive Ethernet** | Haut débit (ADAS, infotainment), de plus en plus central |
| **FlexRay** | Bus déterministe (châssis, sécurité), en déclin |
| **Gateway** | ECU central qui route les messages entre réseaux |
| **DTC** (Diagnostic Trouble Code) | Code défaut stocké par un ECU. 1re lettre : **P** powertrain, **C** chassis, **B** body, **U** réseau |
| **HIL** (Hardware-In-the-Loop) | Banc de test : l'ECU réel est connecté à un simulateur du véhicule |
| **CEM / EMC** | Compatibilité électromagnétique : l'ECU ne doit ni perturber ni être perturbé |
| **OTA** | Mise à jour logicielle à distance (Over-The-Air) |

## Pourquoi la data compte ici
- Relier **tests banc** ↔ **défauts terrain** : les tests détectent-ils les vrais problèmes ?
- Piloter les **ECR** : un retard d'ECR peut décaler une SOP (coût énorme).
- Évaluer les **fournisseurs** sur des faits.
- Suivre la **maturité** de l'architecture avant SOP (nombre de pièces *Released*, ECR ouvertes…).
