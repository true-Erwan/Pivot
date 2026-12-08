# Explication simple du Scoring Pivot (`n8n` + Supabase)

Le script [pivot_n8n_scoring.py](./pivot_n8n_scoring.py) note automatiquement vos prospects, comptes clients et deals sur **100** pour répondre chaque semaine à une seule question :

> **« Qui appelle-t-on en priorité cette semaine, quels dossiers ont une erreur, et combien peut-on signer avant le 31 décembre ? »**

---

## 1. En bref : ce que le script fait sur vos tables

| Table(s) lue(s) | Ce que ça calcule | Ce que ça alimente dans Supabase |
|---|---|---|
| **`leads_raw` / `leads`** | Note le prospect (`lead_score` /100), repère les erreurs d'email ou doublons (`needs_verification`) et dit qui appeler (`P1`, `P2`, `P3`) | `v_a_appeler_semaine`, `v_leads_a_verifier` |
| **`companies` + `entities` + `contacts`** | Note le compte client (`account_score`), repère les onboardings en retard (`≥ 45j` sans 1re facture) et estime l'upsell sur les filiales non équipées | `v_onboarding_clients`, `v_potentiel_extension` |
| **`deals` + `activities` + `deal_contacts`** | Note la santé du deal (`deal_health_score`), repère les deals endormis (`≥ 45j` sans action) et calcule le chiffre d'affaires pondéré signable cette année | `v_deals`, `v_deals_qui_dorment`, `v_signable_fin_annee`, `v_kpis` |

---

## 2. Comment un Lead est noté (sur 100 points)

On note ce qui rapporte vraiment du business chez Pivot : **des groupes multi-entités autour de 100 k€/an**.

1. **L'entreprise est-elle une bonne cible ? — 55 pts**
   - **Budget potentiel (`avg_annual_spend_eur`) :** jusqu'à **25 pts** (`120 k€+` = 25, `100 k€+` = 22, `< 50 k€` = 0).
   - **Nombre d'entités (`nb_entities`) :** jusqu'à **15 pts** (`10+` = 15, `6–9` = 12, `1 seule` = 0). *Pivot vit du multi-entités.*
   - **Taille (`company_size`) :** jusqu'à **10 pts** (`5 000+` = 10 pts).
   - **Marché (`market`) :** **5 pts** pour **US**, **3 pts** pour **FR** (bonus léger pour l'ouverture US du pari 2027).
   - **Garde-fou :** une petite entreprise avec **1 seule entité**, `< 50 k€` et `≤ 500` salariés est **plafonnée à 45/100** pour éviter que les commerciaux perdent leur temps dessus.

2. **Parle-t-on à la bonne personne ? — 25 pts**
   - **Rôle (`role_in_deal`) :** Décideur (**15 pts**), Champion (**13 pts**), Influenceur (8 pts), Utilisateur (3 pts).
   - **Poste (`job_title`) :** C-Level `CFO/COO` (**10 pts**), VP / Directeur (**8 pts**), Responsable groupe / Adjoint (6 pts), Manager (4 pts).

3. **D'où vient-il et peut-on le joindre ? — 20 pts**
   - **Source (`lead_source`) :** Recommandation (**15 pts**), Inbound site web (**13 pts**), Événement (10 pts), LinkedIn ABM (7 pts), vide (0 pt).
   - **Contactable :** Email pro + téléphone valides = **5 pts**.

### Les 4 Tiers et priorités d'appel
- **Tier A (`80–100`) → `P1` :** À appeler cette semaine en priorité absolue.
- **Tier B (`60–79`) → `P2` ou `P3` :** Bon compte. `P2` si Décideur/Champion, sinon chercher d'autres contacts dans la boîte (`P3`).
- **Tier C (`40–59`) :** À enrichir avant d'appeler.
- **Tier D (`0–39`) :** Hors cible → séquence email automatique uniquement.

### Pourquoi les erreurs d'email sont dans un score séparé (`data_quality_score`) ?
Un gros prospect à `90/100` qui a juste un accent dans son email (`inès@...`) ou un Gmail perso reste très intéressant !  
On garde donc son **`lead_score` intact**, mais on met **`needs_verification = true`** pour que sa fiche passe dans `v_leads_a_verifier` (et le script nettoie déjà l'email dans `email_clean` + repère les doublons).

---

## 3. Comment sont notés les Comptes Clients et les Deals

- **Onboarding (`v_onboarding_clients`) :** compte les jours entre la signature et la 1re facture (`days_to_first_invoice`). Au-delà de **45 jours sans facture** → `onboarding_at_risk = true`.
- **Expansion (`v_potentiel_extension`) :** si le client a déjà au moins 1 entité active et qu'il lui reste des filiales non équipées, le script calcule l'argent estimé à aller chercher (`estimated_expansion_arr_eur`). *S'il y a un souci d'onboarding, on bloque l'upsell tant que ce n'est pas réglé.*
- **Santé des Deals (`v_deals` & `v_deals_qui_dorment`) :** Stage (30 pts) + Montant (20 pts) + Activité récente (25 pts) + Comité d'achat (15 pts) + Proximité closing (10 pts).  
  **Si aucune activité depuis ≥ 45 jours → `is_sleeping_deal = true`** et sortie du forecast fiable (`signable_fin_annee = false`).

---

## 4. Résultat sur les 100 leads de `Pivot-leads.csv`

- **29 Tier A** (`12 US`, `17 FR`) → **28 prêts à appeler (`P1`)**, 1 doublon écarté.
- **54 Tier B**, **11 Tier C**, **6 Tier D**.
- **15 petits comptes hors-ICP** automatiquement bloqués à `≤ 45/100`.
- **22 fiches envoyées en vérification** (10 emails perso, 5 sources vides, 3 emails invalides, 2 emails avec accents réparés dans `email_clean`, 2 doublons).

---

## 5. Branchement rapide dans Supabase + n8n

### Colonnes à ajouter dans Supabase (SQL Editor)
```sql
ALTER TABLE public.leads
  ADD COLUMN IF NOT EXISTS lead_score integer,
  ADD COLUMN IF NOT EXISTS lead_tier text,
  ADD COLUMN IF NOT EXISTS is_icp_pivot boolean DEFAULT true,
  ADD COLUMN IF NOT EXISTS data_quality_score integer,
  ADD COLUMN IF NOT EXISTS needs_verification boolean DEFAULT false,
  ADD COLUMN IF NOT EXISTS data_quality_flags jsonb DEFAULT '[]'::jsonb,
  ADD COLUMN IF NOT EXISTS email_clean text,
  ADD COLUMN IF NOT EXISTS call_this_week boolean DEFAULT false,
  ADD COLUMN IF NOT EXISTS call_priority text,
  ADD COLUMN IF NOT EXISTS recommended_action text,
  ADD COLUMN IF NOT EXISTS scored_at timestamptz;

ALTER TABLE public.companies
  ADD COLUMN IF NOT EXISTS account_score integer,
  ADD COLUMN IF NOT EXISTS account_tier text,
  ADD COLUMN IF NOT EXISTS buying_committee_score integer,
  ADD COLUMN IF NOT EXISTS expansion_score integer,
  ADD COLUMN IF NOT EXISTS estimated_expansion_arr_eur numeric,
  ADD COLUMN IF NOT EXISTS days_to_first_invoice integer,
  ADD COLUMN IF NOT EXISTS onboarding_at_risk boolean DEFAULT false,
  ADD COLUMN IF NOT EXISTS scored_at timestamptz;

ALTER TABLE public.deals
  ADD COLUMN IF NOT EXISTS deal_health_score integer,
  ADD COLUMN IF NOT EXISTS deal_tier text,
  ADD COLUMN IF NOT EXISTS adjusted_win_probability numeric,
  ADD COLUMN IF NOT EXISTS weighted_arr_eur numeric,
  ADD COLUMN IF NOT EXISTS days_since_last_activity integer,
  ADD COLUMN IF NOT EXISTS is_sleeping_deal boolean DEFAULT false,
  ADD COLUMN IF NOT EXISTS signable_fin_annee boolean DEFAULT false,
  ADD COLUMN IF NOT EXISTS call_priority text,
  ADD COLUMN IF NOT EXISTS recommended_action text,
  ADD COLUMN IF NOT EXISTS scored_at timestamptz;
```

### Dans n8n (4 nœuds)
1. **Trigger :** `Schedule` (ex. chaque matin) ou `Webhook`.
2. **Supabase (`Get Many`) :** lire `leads` (ou `deals` avec `activities(*),deal_contacts(*,contacts(*))`).
3. **Nœud `Code` (Python, Mode `Run Once for All Items`) :** coller [pivot_n8n_scoring.py](./pivot_n8n_scoring.py).
4. **Supabase (`Update` / `Upsert`) :** enregistrer les scores sur `id` (+ alerte Slack/Mail si `P1` ou `needs_verification`).
