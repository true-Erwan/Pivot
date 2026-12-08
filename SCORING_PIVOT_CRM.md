# Comprendre le Scoring CRM de Pivot (version claire et simple)

Ce document explique **comment fonctionne le score calculé par [pivot_n8n_scoring.py](./pivot_n8n_scoring.py)**, pourquoi chaque critère compte, et comment le brancher dans **n8n** avec vos tables **Supabase**.

L'idée de départ est très simple : un bon CRM ne sert pas juste à stocker des noms. Il doit répondre chaque lundi matin à la question du patron :

> **« Qui est-ce que j'appelle cette semaine, et combien d'euros va-t-on vraiment signer d'ici le 31 décembre ? »**

---

## 1. La logique générale : à quoi sert ce scoring ?

Pivot vend une plateforme qui gère tout le cycle d'achat (*demande → validation → contrat → facture → paiement*).  
Le modèle de croissance (*le pari 2027*) repose sur trois idées :

1. **Viser les bons clients :** des entreprises avec **plusieurs entités/filiales**, un **gros potentiel d'abonnement (~100 k€/an en moyenne)** et un **ERP à brancher**. Une petite boîte avec une seule entité à 20 k€ coûte presque aussi cher à convaincre, mais rapporte 5 fois moins.
2. **S'étendre après la signature (*Land & Expand*) :** souvent, Pivot démarre sur 1 ou 2 entités d'un groupe, puis se déploie sur les 5 ou 10 autres. Ne pas suivre ces entités restantes, c'est laisser de l'argent sur la table.
3. **Stopper les fuites dans le pipeline :** les commerciaux perdent du temps à rappeler les mauvais profils, oublient des leads sans source ou à email cassé, et laissent des deals dormir pendant plus d'un mois et demi.

Le script Python transforme donc vos données brutes en **3 notes faciles à lire (sur 100)** + un **score de propreté des données**, pour trier automatiquement ce qui est urgent de ce qui ne l'est pas.

---

## 2. Comment chaque table de votre Supabase est utilisée

Dans votre capture Supabase, vous avez 8 tables et 8 vues. Voici comment tout s'emboîte sans usine à gaz :

- **`leads_raw` et `leads` :** quand de nouveaux prospects arrivent (comme les 100 leads de `Pivot-leads.csv`), le script note chaque personne de **0 à 100** (`lead_score`), vérifie si sa fiche a des erreurs (`needs_verification`) et dit s'il faut l'appeler cette semaine (`call_this_week`).
  → Ça alimente directement **`v_a_appeler_semaine`** et **`v_leads_a_verifier`**.
- **`companies`, `entities` et `contacts` :** une fois que la boîte est dans votre base, le script regarde sa taille, son ERP, qui vous connaissez dans le comité d'achat (`contacts`), combien d'entités utilisent déjà Pivot et combien restent à équiper (`entities`).
  → Ça alimente **`v_onboarding_clients`** (clients signés qui traînent avant leur 1re facture) et **`v_potentiel_extension`** (clients satisfaits où il reste des filiales à vendre).
- **`deals`, `activities` et `deal_contacts` :** pour chaque opportunité en cours, le script regarde l'avancement, le montant, le nombre de décideurs impliqués et surtout **depuis combien de jours il ne s'est rien passé** (`activities`).
  → Ça alimente **`v_deals`**, **`v_deals_qui_dorment`**, **`v_signable_fin_annee`** et vos chiffres globaux dans **`v_kpis`**.

---

## 3. Le Lead Scoring : comment un prospect est noté sur 100 ?

On a séparé la note en **3 blocs simples** qui reflètent la vraie vie d'un commercial B2B :

### Bloc 1 — Est-ce que l'entreprise correspond à Pivot ? (55 points)
C'est le critère le plus lourd : **même un très bon contact dans une trop petite entreprise ne signera pas un gros contrat**.

- **Budget / potentiel d'ARR (`avg_annual_spend_eur`) — jusqu'à 25 pts :**  
  Plus l'entreprise dépense/représente un potentiel élevé, plus elle rapporte : `120 k€+` = 25 pts, `100–119 k€` = 22 pts, `75–99 k€` = 16 pts, `50–74 k€` = 8 pts, en dessous de 50 k€ = 0 pt.
- **Nombre d'entités (`nb_entities`) — jusqu'à 15 pts :**  
  C'est la raison d'être de Pivot : `10 entités ou plus` = 15 pts, `6–9` = 12 pts, `3–5` = 8 pts, `2` = 4 pts, `1 seule entité` = 0 pt.
- **Taille de l'entreprise (`company_size`) — jusqu'à 10 pts :**  
  Plus il y a de salariés (`5 000+` = 10 pts, `2 000+` = 8 pts...), plus les circuits de validation et les volumes de factures justifient Pivot.
- **Pays / Marché (`market`) — jusqu'à 5 pts :**  
  `5 pts` pour les **États-Unis** et `3 pts` pour la **France**. L'objectif 2027 mise sur l'ouverture US, donc on donne un léger coup de pouce aux leads US sans jamais bloquer les beaux dossiers français.

> **La règle anti-perte de temps :** si une entreprise n'a qu'**une seule entité**, moins de **50 k€** de potentiel et **≤ 500 salariés**, son score est **bloqué à 45/100 maximum** (`is_icp_pivot = false`). Comme ça, les commerciaux ne passent jamais leur journée sur des petits dossiers hors-cible.

### Bloc 2 — Est-ce qu'on parle à la bonne personne ? (25 points)
- **Son rôle dans la décision (`role_in_deal`) — jusqu'à 15 pts :**  
  Un **Décideur** (15 pts) ou un **Champion** interne (13 pts) fait avancer un contrat. Un **Influenceur** aide un peu (8 pts). Un simple **Utilisateur** (3 pts) ne peut pas signer.
- **Son poste (`job_title`) — jusqu'à 10 pts :**  
  Les dirigeants (`CFO`, `COO` = 10 pts) et directeurs (`VP Finance`, `Head of Procurement`, `Directeur des achats` = 8 pts) ont plus de poids qu'un `Manager` (4 pts).

### Bloc 3 — Comment est-il arrivé et peut-on le joindre ? (20 points)
- **La source du lead (`lead_source`) — jusqu'à 15 pts :**  
  - **Recommandation client (15 pts) :** quelqu'un vous recommande → c'est le taux de signature le plus élevé.
  - **Inbound site web (13 pts) :** le prospect vient de demander une démo → il faut le rappeler vite (*règle Speed-to-Lead* : dans l'heure, on qualifie beaucoup mieux).
  - **Événement achats (10 pts) :** vous l'avez croisé sur un salon.
  - **ABM outbound LinkedIn (7 pts) :** prospection sortante, plus froide au départ.
  - **Source vide (0 pt) :** anomalie à corriger (personne ne sait d'où vient le lead).
- **Joignabilité — jusqu'à 5 pts :**  
  Si l'email est professionnel et le téléphone valide, le commercial peut décrocher son téléphone tout de suite (5 pts).

---

### Pourquoi on a mis la propreté des données dans un SCORE SÉPARÉ (`data_quality_score`) ?

Imaginez un **Directeur des achats chez un grand groupe français à 150 k€** avec un seul petit souci : il y a un accent dans son email (`inès.faure@...`) ou il a mis son Gmail perso.

Si on lui retirait 30 points sur son `lead_score`, il descendrait dans le classement et un commercial pourrait le rater !  
À la place :
- Son **score business (`lead_score`) reste intact** (ex. `90/100`, Tier A) ;
- Son **score d'hygiène (`data_quality_score`) baisse** et **`needs_verification` passe à `true`** ;
- Sa fiche part automatiquement dans **`v_leads_a_verifier`** pour qu'on corrige l'email (d'ailleurs le script vous propose déjà l'email réparé dans `email_clean`) ou qu'on fusionne le doublon avant l'appel.

Les erreurs repérées automatiquement :
- Email cassé ou absent (`-40 pts`), doublon exact ou même numéro dans la même boîte (`-30 pts`), accent dans l'email (`-20 pts`), source manquante (`-20 pts`), email personnel type Gmail/Hotmail (`-15 pts`), téléphone invalide (`-15 pts`).

---

### Que signifient les Tiers A, B, C, D et P1, P2, P3 ?

- **Tier A (`80–100`) → Priorité `P1` :** Les pépites. À appeler en priorité absolue cette semaine (sauf s'il y a un doublon ou un email cassé à nettoyer d'abord).
- **Tier B (`60–79`) → Priorité `P2` ou `P3` :** Très bonnes cibles. Si c'est un Décideur ou Champion (`P2`), on appelle cette semaine ; sinon (`P3`), on essaie d'atteindre d'autres personnes de la même entreprise.
- **Tier C (`40–59`) :** Potentiel moyen ou contact trop bas dans l'organigramme → enrichir le compte avant d'appeler.
- **Tier D (`0–39`) :** Hors cible (petite boîte mono-entité) → on met en séquence email automatique sans mobiliser un commercial.

---

## 4. Comptes, Entités et Expansion (`companies` + `entities` + `contacts`)

Ici, on suit le client **avant et surtout après** la signature :

1. **`account_score` (0–100) :** note globale de l'entreprise selon son potentiel ICP (55 pts), la richesse de vos contacts internes (`buying_committee_score`, 30 pts — est-ce qu'on connaît Finance + Achats + Ops ?) et son ERP (15 pts si ERP connu type SAP, NetSuite, Sage, Workday, Cegid...).
2. **Alerte Onboarding (`onboarding_at_risk` → `v_onboarding_clients`) :**  
   Le script calcule **`days_to_first_invoice`** (nombre de jours entre la signature et la première facture). Si **45 jours se sont écoulés sans première facture** (ou ≥ 90 jours au total), le client passe en **risque de churn** : il faut débloquer le déploiement tout de suite.
3. **Potentiel d'Expansion (`expansion_score` → `v_potentiel_extension`) :**  
   Si un client utilise déjà Pivot sur **au moins 1 entité active** et qu'il reste d'autres entités non équipées dans `entities`, le script calcule :
   - le pourcentage d'entités encore à déployer,
   - l'argent supplémentaire estimé (`estimated_expansion_arr_eur`).  
   *Important :* si le client est en difficulté d'onboarding (`onboarding_at_risk = true`), on coupe son bonus d'expansion : **on répare d'abord le déploiement avant d'essayer de lui vendre plus**.

---

## 5. Santé des Deals & Forecast de fin d'année (`deals` + `activities`)

Un commercial dit souvent « ce deal va signer ! » alors qu'il n'y a eu aucun appel depuis deux mois. Ce scoring remet du réalisme dans le pipe :

- **Avancement dans le pipeline (`stage`) — 30 pts :** plus on avance vers la signature (`Qualification` → `Demo` → `Audit ERP` → `Proposal` → `Negotiation` → `Closing`), plus les points montent.
- **Montant (`amount`) — 20 pts :** `100 k€+` = 20 pts.
- **Activité récente (`activities`) — 25 pts :**  
  - Activité il y a ≤ 7 jours = **25 pts** (deal vivant).
  - 8 à 14 jours = 18 pts.
  - 15 à 30 jours = 10 pts (ça refroidit).
  - **≥ 45 jours sans aucune activité = 0 pt + `is_sleeping_deal = true`.** Le deal atterrit dans **`v_deals_qui_dorment`** : soit on le relance d'urgence, soit on le sort du forecast.
- **Comité d'achat (`deal_contacts`) — 15 pts :** un deal avec une seule personne impliquée (`is_single_threaded = true`) est fragile : si cette personne quitte l'entreprise ou part en vacances, le deal bloque.
- **Date de clôture (`close_date`) — 10 pts :** plus elle est proche (≤ 30 jours), plus c'est chaud.

### Le chiffre fiable pour le CEO (`weighted_arr_eur` & `v_signable_fin_annee`)
Plutôt que d'additionner des montants bruts optimistes, le script ajuste la probabilité de gagner selon la vraie santé du deal (`deal_health_score`) et coche **`signable_fin_annee = true`** uniquement si :
1. le deal n'est pas fermé ;
2. sa date de closing est avant le 31 décembre ;
3. il n'est **pas** endormi depuis 45 jours ;
4. il a au moins passé la démo (`stage_pts >= 16`) avec une santé ≥ 55/100.

---

## 6. Ce que ça a donné en vrai sur les 100 leads de `Pivot-leads.csv`

En passant le fichier de Léo dans le script :
- **29 leads Tier A** sortent tout en haut (`12 US` et `17 FR`), dont **28 prêts à être appelés dès cette semaine (`P1`)** — en tête *Brandon Webb* (COO Décideur chez *Driftwood Communications*, US, 8 entités, 135 k€, Recommandation → `97/100`) et *Olivia Griffin* (*Cedar Point Insurance*, US, 14 entités, 115 k€ → `95/100`).
- **54 leads Tier B** (bons comptes multi-entités à appeler ou à travailler par compte).
- **15 leads hors-ICP** (1 seule entité, 200–500 salariés, 20–40 k€) ont été **automatiquement plafonnés à ≤ 45/100** pour ne pas polluer le top du classement.
- **22 fiches ont été envoyées dans « à vérifier » :** 10 emails personnels (`hotmail`, `gmail`, `outlook`, `orange`, `free`), 5 sources vides, 3 emails invalides (`ines.clement.delaneassurances.fr`, un espace dans `trevor fisher@...`, un `.com` manquant sur `natalie.webb@northgatehealth`), 2 emails avec accents (`inès.faure@...`, `élise.noël@...` nettoyés dans `email_clean`), et 2 doublons (*Priya Bennett* en double exact, et *Océ / Océane Mercier* avec le même numéro chez *Kélys Assurances*).

---

## 7. Comment le brancher dans Supabase + n8n

### 1) Ajouter les colonnes dans Supabase (SQL Editor)
```sql
ALTER TABLE public.leads
  ADD COLUMN IF NOT EXISTS lead_score integer,
  ADD COLUMN IF NOT EXISTS lead_tier text,
  ADD COLUMN IF NOT EXISTS icp_fit_score integer,
  ADD COLUMN IF NOT EXISTS persona_score integer,
  ADD COLUMN IF NOT EXISTS intent_reach_score integer,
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
  ADD COLUMN IF NOT EXISTS buying_committee_score integer,
  ADD COLUMN IF NOT EXISTS signable_fin_annee boolean DEFAULT false,
  ADD COLUMN IF NOT EXISTS call_priority text,
  ADD COLUMN IF NOT EXISTS recommended_action text,
  ADD COLUMN IF NOT EXISTS scored_at timestamptz;
```

### 2) Le workflow n8n en 4 nœuds
1. **Déclencheur :** `Schedule Trigger` (par ex. chaque matin à 8h) ou `Webhook` à l'arrivée d'un nouveau lead.
2. **Lire Supabase :** nœud **Supabase (`Get Many`)** ou **HTTP Request** (avec votre clé `sb_secret_...` rangée dans les **Credentials n8n**, jamais écrite dans le code).
   - Pour les `deals` et `companies`, récupérez aussi les tables liées dans `select` :
     - Deals : `select=*,activities(*),deal_contacts(*,contacts(*))`
     - Companies : `select=*,entities(*),contacts(*)`
3. **Nœud Code (Python) :**
   - Choisissez **Mode : `Run Once for All Items`** (important : c'est ce qui permet au script de comparer les lignes entre elles pour trouver les doublons).
   - Choisissez **Language : `Python`**.
   - Collez tel quel tout le code de [pivot_n8n_scoring.py](./pivot_n8n_scoring.py) (aucune librairie à installer).
   - Le script reconnaît tout seul s'il reçoit des `leads`, des `companies` ou des `deals`.
4. **Enregistrer le résultat :** nœud **Supabase (`Update` / `Upsert`)** sur `id` pour écrire les nouveaux scores, puis éventuellement une alerte Slack / Email si `call_priority == "P1"` ou `needs_verification == true`.
