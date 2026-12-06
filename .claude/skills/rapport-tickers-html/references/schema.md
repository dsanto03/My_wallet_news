# Schéma JSON attendu par `render_report.py` (v2)

Tous les textes sont du texte brut : le script les échappe. N'y mets pas de HTML.
Toutes les dates sont en `AAAA-MM-JJ`. Les sections optionnelles sont **omises** (clé absente ou liste vide) quand
tu n'as rien de vérifié : jamais de phrase du type « aucune information trouvée ».

```json
{
  "category": "Semi-conducteurs",
  "date": "2026-12-05",
  "period": "1y",
  "period_label": "1 an",
  "summary": {
    "overview": "3 à 5 phrases : état de la catégorie, ce qui ressort du classement, divergences métriques/actualités.",
    "best_idea": {"ticker": "ASML", "why": "Une phrase."},
    "main_risk": "Le risque qui touche toute la catégorie, une phrase.",
    "concentration": "Optionnel. Une à deux phrases : à quoi le groupe est exposé en commun.",
    "correlation": [
      {"tickers": ["ASML", "LRCX"], "why": "Même carnet de commandes tiré par les investissements des fonderies."}
    ],
    "sources": [{"title": "…", "url": "https://…", "source": "…", "date": "2026-11-20"}]
  },
  "companies": [
    {
      "ticker": "ASML",
      "name": "ASML Holding N.V.",
      "confidence": "medium",
      "confidence_reason": "Une phrase : complétude des métriques, qualité des sources.",
      "sector": "Technology",
      "industry": "Semiconductor Equipment & Materials",
      "activity": "machines de lithographie EUV",
      "metrics": [
        {"label": "Prix", "value": "612.40 EUR", "tone": "neutral"},
        {"label": "Rel Perf (STOXX 600)", "value": "-8.2 pts", "tone": "bad"},
        {"label": "PER", "value": "31.5", "tone": "neutral"},
        {"label": "Rev Growth", "value": "+12.4 %", "tone": "good"},
        {"label": "Op Margin", "value": "33.1 %", "tone": "good"},
        {"label": "vs MA200", "value": "-4.0 %", "tone": "bad"}
      ],
      "short_term": {
        "rating": "hold", "horizon": "1-3 mois",
        "rationale": "2 à 3 phrases chiffrées.",
        "conditions": ["Ce qui ferait basculer l'avis (0 à 3 éléments)"]
      },
      "long_term": {
        "rating": "buy", "horizon": "3-5 ans",
        "rationale": "2 à 3 phrases : l'entreprise créera-t-elle de la valeur, est-elle sous-cotée ?"
      },
      "thesis": "Deux à trois phrases : pourquoi détenir (ou éviter) cette action.",
      "invalidation": ["Fait observable qui ruinerait la thèse (1 à 4)"],
      "positives": ["2 à 4 puces"],
      "negatives": ["2 à 4 puces"],
      "main_risk": "Une seule phrase.",
      "valuation": {
        "verdict": "fair",
        "summary": "PER, Fwd PER, EV/EBITDA, P/S, FCF Yield rapportés à la croissance et aux marges, comparés au secteur si tu as une source.",
        "points": ["Chiffre concret (0 à 5)"]
      },
      "health": {
        "verdict": "solid",
        "summary": "Bilan, rentabilité, cash-flow.",
        "points": ["Debt-to-Equity, marges, ROE, FCF Yield… (0 à 5)"]
      },
      "analysts": {
        "summary": "Consensus, Target Upside (opinion externe, ignoré si < 5 analystes), révisions récentes.",
        "sources": [{"title": "…", "url": "https://…", "source": "…", "date": "2026-11-20"}]
      },
      "investors": [
        {"name": "Nom de l'investisseur ou du fonds", "stance": "positive",
         "summary": "Ce qu'il a dit ou fait (position, déclaration).",
         "url": "https://…", "source": "…", "date": "2026-10-30"}
      ],
      "insiders": {
        "summary": "Achats/ventes de dirigeants, mouvements institutionnels, short interest, si trouvés.",
        "sources": [{"title": "…", "url": "https://…", "source": "…", "date": "2026-11-12"}]
      },
      "dividend": {"summary": "Rendement, Payout, FCF Yield, couverture.", "sustainable": "yes"},
      "news": [
        {"title": "Titre exact", "url": "https://…", "source": "Reuters", "date": "2026-11-20",
         "impact": "Une phrase : ce que ça change pour l'entreprise."}
      ],
      "notes": ["Remarques de méthode : Debt-to-Equity gonflé par les rachats, comptes dans une autre devise, limite d'accès aux sources…"]
    }
  ]
}
```

## Règles de champs

| Champ | Requis | Contrainte |
|---|---|---|
| `category`, `period`, `date` | oui | repris du prompt ; `date` = `{DATE}` |
| `summary.overview`, `best_idea{ticker,why}`, `main_risk` | oui | `best_idea.ticker` doit exister dans `companies` |
| `summary.correlation[].tickers` | non | tickers présents dans `companies` ; relation **qualitative** (secteur, clients, cycle, facteur macro), à dire dans `why` |
| `ticker`, `name`, `sector`, `industry`, `activity` | oui | sector/industry copiés de la table, jamais corrigés |
| `confidence` | oui | `high`/`medium`/`low` ; reflète la solidité de l'analyse (métriques, nombre et qualité des sources), pas l'opinion |
| `metrics` | oui | 6 à 10 entrées. **Obligatoires** (label commençant par) : `Prix`, `Rel Perf`, `PER`, `Rev Growth`, `Op Margin`, `vs MA200`. Ajouts utiles : Fwd PER, EV/EBITDA, FCF Yield, Debt-to-Equity. `tone` ∈ good/bad/neutral (neutral aussi si NA, valeur `—`) |
| `short_term`, `long_term` | oui | `rating` ∈ `strong_buy` (Achat fort) / `buy` (Achat) / `hold` (Conserver) / `reduce` (Alléger) / `sell` (Vente) ; `horizon` : « 1-3 mois » et « 3-5 ans » ; `rationale` obligatoire ; `conditions` 0 à 3 |
| `thesis`, `invalidation` | oui | `invalidation` : 1 à 4 faits observables et datables (ex. « marge op. sous 20 % deux trimestres de suite ») |
| `valuation.verdict` | oui | `undervalued` / `fair` / `overvalued` / `unclear` |
| `health.verdict` | oui | `solid` / `correct` / `fragile` |
| `analysts`, `investors`, `insiders`, `dividend`, `news`, `notes` | non | omis si rien de vérifié. Chaque source (`sources`, `investors`, `news`) a `title`, `url` http(s), `source`, `date` : uniquement pour un document réellement consulté. `investors[].stance` ∈ positive/neutral/negative. `dividend.sustainable` ∈ yes/no/unclear (omis si pas de dividende) |
| `positives`, `negatives` | non | 0 à 4 puces, liste vide plutôt que remplissage |

Le script construit lui-même le tableau de synthèse (avis court/long terme, valorisation, santé, confiance) à partir des
fiches : ne le réécris pas dans `summary`. Il rend les sections détaillées (valorisation, santé, analystes,
insiders, dividende, actualités, notes) dans des blocs dépliables, sans JavaScript.
