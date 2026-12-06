#!/usr/bin/env python3
"""Rend le rapport d'analyse de tickers en HTML autonome a partir d'un JSON.

Usage :
    python render_report.py analyse.json --repo /chemin/vers/Claude-Code [--dry-run]

Le JSON suit references/schema.md (v2). Le script :
  1. valide le JSON (champs requis, dates, tons, notes, URLs) et s'arrete sur la
     premiere erreur bloquante, sans rien ecrire ;
  2. echappe tout le texte (aucun HTML injecte depuis le JSON) ;
  3. construit le resume global + le tableau de synthese a partir des fiches ;
  4. ecrit Rapport_cat/rapport_<category>_<AAAA-MM-JJ>.html et
     Rapport_cat/latest.html (meme contenu) ;
  5. affiche les deux chemins ecrits, pour l'etape git.

Pas de JavaScript : les sections depliables utilisent <details>/<summary>.
"""
import argparse
import html
import json
import re
import sys
import unicodedata
from datetime import date
from pathlib import Path

TONES = {"good", "bad", "neutral"}
CONFIDENCE = {"high", "medium", "low"}

# Echelle d'avis a 5 niveaux (cle JSON -> libelle, ton CSS)
RATINGS = {
    "strong_buy": ("Achat fort", "r5"),
    "buy": ("Achat", "r4"),
    "hold": ("Conserver / neutre", "r3"),
    "reduce": ("Alléger", "r2"),
    "sell": ("Vente", "r1"),
}
RATING_SCORE = {"strong_buy": 5, "buy": 4, "hold": 3, "reduce": 2, "sell": 1}

VALUATION = {  # verdict de valorisation
    "undervalued": ("Sous-cotée", "good"),
    "fair": ("Correctement valorisée", "neutral"),
    "overvalued": ("Chère", "bad"),
    "unclear": ("Indéterminée", "neutral"),
}
HEALTH = {
    "solid": ("Solide", "good"),
    "correct": ("Correcte", "neutral"),
    "fragile": ("Fragile", "bad"),
}
STANCE = {"positive": "Favorable", "neutral": "Neutre", "negative": "Défavorable"}

# Metriques que chaque fiche doit contenir (prefixe du label, insensible a la casse)
REQUIRED_METRICS = ["prix", "rel perf", "per", "rev growth", "op margin", "vs ma200"]

CSS = """
:root{--bg:#f6f7f9;--card:#fff;--ink:#1d2330;--muted:#6b7385;--line:#e3e6ec;
--good:#1a7f43;--good-bg:#e8f5ee;--bad:#b42318;--bad-bg:#fdecea;
--neu:#5b6475;--neu-bg:#eef0f3;--accent:#2f5bd3;--warn:#9a5b00;--warn-bg:#fff4e0}
*{box-sizing:border-box}
body{margin:0;background:var(--bg);color:var(--ink);
font:15px/1.5 -apple-system,BlinkMacSystemFont,"Segoe UI",Roboto,Helvetica,Arial,sans-serif}
main{max-width:960px;margin:0 auto;padding:32px 16px 48px}
header h1{margin:0;font-size:26px;letter-spacing:-.01em}
header p{margin:4px 0 24px;color:var(--muted)}
.card{background:var(--card);border:1px solid var(--line);border-radius:12px;
box-shadow:0 1px 3px rgba(20,30,50,.06);padding:20px 22px;margin-bottom:20px}
.top{display:flex;justify-content:space-between;align-items:flex-start;gap:12px}
.ticker{font-size:28px;font-weight:700;letter-spacing:.02em}
.ticker small{font-size:15px;font-weight:400;color:var(--muted);margin-left:8px;letter-spacing:0}
.conf{text-align:right}
.badge{display:inline-block;padding:2px 10px;border-radius:999px;font-size:12px;
font-weight:600;text-transform:uppercase;letter-spacing:.04em}
.badge.high{background:var(--good-bg);color:var(--good)}
.badge.medium{background:var(--warn-bg);color:var(--warn)}
.badge.low{background:var(--bad-bg);color:var(--bad)}
.conf small{display:block;color:var(--muted);font-size:12px;max-width:320px;margin-top:4px}
.meta{color:var(--muted);font-size:13px;margin:2px 0 14px}
.metrics{display:flex;flex-wrap:wrap;gap:8px;margin-bottom:16px}
.m{flex:1 1 120px;border-radius:8px;padding:8px 10px}
.m span{display:block;font-size:11px;text-transform:uppercase;letter-spacing:.04em;opacity:.8}
.m b{font-size:16px}
.m.good{background:var(--good-bg);color:var(--good)}
.m.bad{background:var(--bad-bg);color:var(--bad)}
.m.neutral{background:var(--neu-bg);color:var(--neu)}
.verdicts{display:grid;grid-template-columns:1fr 1fr;gap:12px;margin-bottom:16px}
.v{border:1px solid var(--line);border-radius:10px;padding:10px 12px}
.v h3{margin:0 0 4px}
.rate{display:inline-block;padding:3px 12px;border-radius:999px;font-weight:700;font-size:14px}
.r5{background:#d3eedd;color:#0f5c2f}.r4{background:var(--good-bg);color:var(--good)}
.r3{background:var(--neu-bg);color:var(--neu)}
.r2{background:var(--warn-bg);color:var(--warn)}.r1{background:var(--bad-bg);color:var(--bad)}
.v p{margin:6px 0 0;font-size:14px}
.v .hz{color:var(--muted);font-size:12px;margin-left:6px}
.thesis{background:#f1f5ff;border-left:4px solid var(--accent);padding:10px 14px;border-radius:6px;margin-bottom:14px}
.thesis b{display:block;font-size:12px;text-transform:uppercase;letter-spacing:.04em;color:var(--accent);margin-bottom:2px}
.invalid{margin-top:8px;font-size:14px}
.cols{display:grid;grid-template-columns:1fr 1fr;gap:16px}
h3{font-size:13px;text-transform:uppercase;letter-spacing:.05em;margin:0 0 6px;color:var(--muted)}
.pos h3{color:var(--good)}.neg h3{color:var(--bad)}
ul{margin:0;padding-left:18px}li{margin:3px 0}
.risk{margin-top:16px;background:#fff8eb;border-left:4px solid #d98a00;
padding:10px 14px;border-radius:6px;font-size:14px}
.risk b{display:block;font-size:12px;text-transform:uppercase;letter-spacing:.04em;color:var(--warn);margin-bottom:2px}
details{margin-top:12px;border:1px solid var(--line);border-radius:8px;background:#fafbfc}
details>summary{cursor:pointer;padding:8px 12px;font-weight:600;font-size:14px;list-style:none;
display:flex;align-items:center;gap:8px}
details>summary::-webkit-details-marker{display:none}
details>summary::before{content:"▸";color:var(--muted);transition:transform .15s}
details[open]>summary::before{transform:rotate(90deg)}
details .body{padding:2px 14px 12px}
.tag{font-size:11px;font-weight:700;padding:1px 8px;border-radius:999px;text-transform:uppercase;letter-spacing:.04em}
.tag.good{background:var(--good-bg);color:var(--good)}.tag.bad{background:var(--bad-bg);color:var(--bad)}
.tag.neutral{background:var(--neu-bg);color:var(--neu)}
.note{color:var(--muted);font-size:13px;margin:8px 0 0}
.news li,.src-list li{margin-bottom:8px}
a{color:var(--accent);text-decoration:none;font-weight:600}a:hover{text-decoration:underline}
.src{color:var(--muted);font-size:12px;font-weight:400}
.summary{border-top:4px solid var(--accent)}
.summary h2{margin:0 0 8px;font-size:20px}
table{width:100%;border-collapse:collapse;margin:12px 0;font-size:14px}
th{font-size:11px;text-transform:uppercase;letter-spacing:.04em;color:var(--muted);text-align:left;
padding:6px 8px;border-bottom:2px solid var(--line)}
td{padding:7px 8px;border-bottom:1px solid var(--line);vertical-align:top}
td.t{font-weight:700}
.ideas{display:grid;grid-template-columns:1fr 1fr;gap:12px;margin-top:8px}
.idea{border-radius:8px;padding:10px 12px;font-size:14px}
.idea b{display:block;font-size:12px;text-transform:uppercase;letter-spacing:.04em;margin-bottom:2px}
.idea.best{background:var(--good-bg);color:var(--good)}.idea.worst{background:#fff8eb;color:var(--warn)}
.disc{color:var(--muted);font-size:12px;margin-top:10px}
footer{color:var(--muted);font-size:12px;text-align:center;margin-top:32px;border-top:1px solid var(--line);padding-top:14px}
@media(max-width:700px){.cols,.verdicts,.ideas{grid-template-columns:1fr}.top{flex-direction:column}
.conf{text-align:left}table{font-size:13px}}
@media print{body{background:#fff}main{padding:0}
.card{box-shadow:none;break-inside:avoid;page-break-inside:avoid}}
"""


class ReportError(Exception):
    pass


def esc(x) -> str:
    return html.escape(str(x), quote=True)


def slug(text: str) -> str:
    t = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode()
    t = re.sub(r"[^A-Za-z0-9]+", "_", t).strip("_").lower()
    if not t:
        raise ReportError(f"categorie inutilisable pour un nom de fichier : {text!r}")
    return t


def fr_date(iso: str) -> str:
    """AAAA-MM-JJ -> JJ/MM/AAAA (affichage uniquement)."""
    return date.fromisoformat(iso).strftime("%d/%m/%Y")


def need(obj, key: str, where: str):
    if not isinstance(obj, dict) or key not in obj or obj[key] in (None, ""):
        raise ReportError(f"{where} : champ requis manquant '{key}'")
    return obj[key]


def check_date(s: str, where: str) -> str:
    try:
        date.fromisoformat(s)
    except (TypeError, ValueError):
        raise ReportError(f"{where} : date invalide {s!r} (attendu AAAA-MM-JJ)")
    return s


def check_url(u: str, where: str) -> str:
    if not isinstance(u, str) or not re.match(r"^https?://", u):
        raise ReportError(f"{where} : URL non http(s) {u!r}")
    return u


def check_sources(items, where: str) -> None:
    """Chaque source = un document reellement consulte : titre, url, source, date."""
    for s in items or []:
        for k in ("title", "url", "source", "date"):
            need(s, k, where)
        check_url(s["url"], where)
        check_date(s["date"], where)


def check_list(c: dict, key: str, where: str, max_len=None) -> list:
    v = c.get(key, [])
    if not isinstance(v, list):
        raise ReportError(f"{where} : {key} doit etre une liste")
    if max_len and len(v) > max_len:
        raise ReportError(f"{where} : {key} contient plus de {max_len} elements")
    return v


def validate_verdict(v: dict, where: str) -> None:
    need(v, "rating", where)
    if v["rating"] not in RATINGS:
        raise ReportError(f"{where} : rating {v['rating']!r} invalide ({'/'.join(RATINGS)})")
    need(v, "horizon", where)
    need(v, "rationale", where)
    check_list(v, "conditions", where, 3)


def validate(data: dict) -> None:
    need(data, "category", "racine")
    check_date(need(data, "date", "racine"), "racine.date")
    need(data, "period", "racine")
    companies = need(data, "companies", "racine")
    if not isinstance(companies, list) or not companies:
        raise ReportError("racine.companies doit etre une liste non vide")

    s = need(data, "summary", "racine")
    for k in ("overview", "best_idea", "main_risk"):
        need(s, k, "summary")
    tickers = {c.get("ticker") for c in companies}
    for k in ("best_idea", "worst_idea"):
        t = (s.get(k) or {}).get("ticker") if isinstance(s.get(k), dict) else None
        if k == "best_idea" and t is None:
            raise ReportError("summary.best_idea doit etre {ticker, why}")
        if t is not None and t not in tickers:
            raise ReportError(f"summary.{k}.ticker {t!r} absent de companies")
    for g in s.get("correlation", []):
        need(g, "tickers", "summary.correlation")
        need(g, "why", "summary.correlation")
        for t in g["tickers"]:
            if t not in tickers:
                raise ReportError(f"summary.correlation : ticker {t!r} absent de companies")
    check_sources(s.get("sources"), "summary.sources")

    for i, c in enumerate(companies):
        w = f"companies[{i}] ({c.get('ticker', '?')})"
        need(c, "ticker", w)
        if need(c, "confidence", w) not in CONFIDENCE:
            raise ReportError(f"{w} : confidence doit etre high/medium/low")
        need(c, "confidence_reason", w)
        for k in ("name", "sector", "industry", "activity", "main_risk", "thesis"):
            need(c, k, w)
        metrics = need(c, "metrics", w)
        if not 6 <= len(metrics) <= 10:
            raise ReportError(f"{w} : {len(metrics)} metriques, attendu 6 a 10")
        labels = [str(m.get("label", "")).lower() for m in metrics]
        for req in REQUIRED_METRICS:
            if not any(lb == req or lb.startswith(req + " ") or lb.startswith(req + "(") for lb in labels):
                raise ReportError(f"{w} : metrique obligatoire absente : {req!r}")
        for m in metrics:
            for k in ("label", "value", "tone"):
                need(m, k, f"{w}.metrics")
            if m["tone"] not in TONES:
                raise ReportError(f"{w} : tone {m['tone']!r} invalide (good/bad/neutral)")

        need(c, "short_term", w)
        validate_verdict(c["short_term"], f"{w}.short_term")
        need(c, "long_term", w)
        validate_verdict(c["long_term"], f"{w}.long_term")
        if check_list(c, "invalidation", w, 4) == []:
            raise ReportError(f"{w} : invalidation vide (ce qui invaliderait la these est obligatoire)")
        for k in ("positives", "negatives"):
            check_list(c, k, w, 4)
        check_list(c, "notes", w)

        val = need(c, "valuation", w)
        if need(val, "verdict", f"{w}.valuation") not in VALUATION:
            raise ReportError(f"{w}.valuation : verdict invalide ({'/'.join(VALUATION)})")
        need(val, "summary", f"{w}.valuation")
        check_list(val, "points", f"{w}.valuation", 5)

        h = need(c, "health", w)
        if need(h, "verdict", f"{w}.health") not in HEALTH:
            raise ReportError(f"{w}.health : verdict invalide ({'/'.join(HEALTH)})")
        need(h, "summary", f"{w}.health")
        check_list(h, "points", f"{w}.health", 5)

        # Sections optionnelles : omises si rien de verifie n'a ete trouve
        a = c.get("analysts")
        if a:
            need(a, "summary", f"{w}.analysts")
            check_sources(a.get("sources"), f"{w}.analysts.sources")
        for inv in c.get("investors", []):
            for k in ("name", "stance", "summary", "url", "source", "date"):
                need(inv, k, f"{w}.investors")
            if inv["stance"] not in STANCE:
                raise ReportError(f"{w}.investors : stance invalide ({'/'.join(STANCE)})")
            check_url(inv["url"], f"{w}.investors")
            check_date(inv["date"], f"{w}.investors")
        ins = c.get("insiders")
        if ins:
            need(ins, "summary", f"{w}.insiders")
            check_sources(ins.get("sources"), f"{w}.insiders.sources")
        d = c.get("dividend")
        if d:
            need(d, "summary", f"{w}.dividend")
            if d.get("sustainable") not in (None, "yes", "no", "unclear"):
                raise ReportError(f"{w}.dividend : sustainable doit etre yes/no/unclear")
        for n in c.get("news", []):
            for k in ("title", "url", "source", "date", "impact"):
                need(n, k, f"{w}.news")
            check_url(n["url"], f"{w}.news")
            check_date(n["date"], f"{w}.news")


# --------------------------------------------------------------------------
#  Rendu
# --------------------------------------------------------------------------
def ul(items) -> str:
    return "<ul>" + "".join(f"<li>{esc(x)}</li>" for x in items) + "</ul>"


def rate_pill(key: str) -> str:
    label, cls = RATINGS[key]
    return f'<span class="rate {cls}">{esc(label)}</span>'


def src_list(sources) -> str:
    if not sources:
        return ""
    items = "".join(
        f'<li><a href="{esc(s["url"])}" rel="noopener">{esc(s["title"])}</a>'
        f'<div class="src">{esc(s["source"])} · {fr_date(s["date"])}</div></li>'
        for s in sources
    )
    return f'<h3 style="margin-top:10px">Sources consultées</h3><ul class="src-list">{items}</ul>'


def fold(title: str, inner: str, tag: str = "", open_: bool = False) -> str:
    return (f'<details{" open" if open_ else ""}><summary>{esc(title)}{tag}</summary>'
            f'<div class="body">{inner}</div></details>')


def tag(text: str, tone: str) -> str:
    return f'<span class="tag {esc(tone)}">{esc(text)}</span>'


def verdict_box(title: str, v: dict) -> str:
    cond = ""
    if v.get("conditions"):
        cond = '<p class="src">Conditions : ' + " · ".join(esc(x) for x in v["conditions"]) + "</p>"
    return (f'<div class="v"><h3>{esc(title)}<span class="hz">{esc(v["horizon"])}</span></h3>'
            f'{rate_pill(v["rating"])}<p>{esc(v["rationale"])}</p>{cond}</div>')


def render_company(c: dict) -> str:
    metrics = "".join(
        f'<div class="m {esc(m["tone"])}"><span>{esc(m["label"])}</span><b>{esc(m["value"])}</b></div>'
        for m in c["metrics"]
    )
    cols = ""
    if c.get("positives") or c.get("negatives"):
        pos = f'<div class="pos"><h3>Points positifs</h3>{ul(c["positives"])}</div>' if c.get("positives") else "<div></div>"
        neg = f'<div class="neg"><h3>Points négatifs</h3>{ul(c["negatives"])}</div>' if c.get("negatives") else "<div></div>"
        cols = f'<div class="cols">{pos}{neg}</div>'

    inval = "<ul>" + "".join(f"<li>{esc(x)}</li>" for x in c["invalidation"]) + "</ul>"
    thesis = (f'<div class="thesis"><b>Thèse d\'investissement</b>{esc(c["thesis"])}'
              f'<div class="invalid"><b style="display:inline">Ce qui l\'invaliderait :</b>{inval}</div></div>')

    folds = []
    val = c["valuation"]
    vl, vt = VALUATION[val["verdict"]]
    folds.append(fold("Valorisation", f'<p>{esc(val["summary"])}</p>' + (ul(val["points"]) if val.get("points") else ""),
                      tag(vl, vt)))
    h = c["health"]
    hl, ht = HEALTH[h["verdict"]]
    folds.append(fold("Santé financière", f'<p>{esc(h["summary"])}</p>' + (ul(h["points"]) if h.get("points") else ""),
                      tag(hl, ht)))
    if c.get("analysts") or c.get("investors"):
        inner = ""
        if c.get("analysts"):
            inner += f'<p>{esc(c["analysts"]["summary"])}</p>' + src_list(c["analysts"].get("sources"))
        if c.get("investors"):
            inner += '<h3 style="margin-top:10px">Investisseurs connus</h3><ul>' + "".join(
                f'<li><b>{esc(i["name"])}</b> {tag(STANCE[i["stance"]], {"positive": "good", "negative": "bad"}.get(i["stance"], "neutral"))} '
                f'{esc(i["summary"])} <a href="{esc(i["url"])}" rel="noopener">source</a> '
                f'<span class="src">{esc(i["source"])} · {fr_date(i["date"])}</span></li>'
                for i in c["investors"]) + "</ul>"
        folds.append(fold("Analystes et investisseurs", inner))
    if c.get("insiders"):
        folds.append(fold("Insiders et institutionnels",
                          f'<p>{esc(c["insiders"]["summary"])}</p>' + src_list(c["insiders"].get("sources"))))
    if c.get("dividend"):
        d = c["dividend"]
        t = {"yes": tag("Soutenable", "good"), "no": tag("Fragile", "bad"), "unclear": tag("Incertain", "neutral")}.get(d.get("sustainable"), "")
        folds.append(fold("Dividende", f'<p>{esc(d["summary"])}</p>', t))
    if c.get("news"):
        items = "".join(
            f'<li><a href="{esc(n["url"])}" rel="noopener">{esc(n["title"])}</a>'
            f'<div class="src">{esc(n["source"])} · {fr_date(n["date"])}</div>'
            f'<div>{esc(n["impact"])}</div></li>' for n in c["news"])
        folds.append(fold("Actualités", f'<ul class="news">{items}</ul>'))
    if c.get("notes"):
        folds.append(fold("Notes méthodologiques", "".join(f'<p class="note">{esc(x)}</p>' for x in c["notes"])))

    return f"""<article class="card" id="t-{esc(slug(c["ticker"]))}">
<div class="top"><div class="ticker">{esc(c["ticker"])}<small>{esc(c["name"])}</small></div>
<div class="conf" title="{esc(c["confidence_reason"])}">Confiance <span class="badge {esc(c["confidence"])}">{esc(c["confidence"])}</span>
<small>{esc(c["confidence_reason"])}</small></div></div>
<div class="meta">{esc(c["sector"])} · {esc(c["industry"])} · {esc(c["activity"])}</div>
<div class="metrics">{metrics}</div>
<div class="verdicts">{verdict_box("Court terme", c["short_term"])}{verdict_box("Long terme", c["long_term"])}</div>
{thesis}
{cols}
<div class="risk"><b>Risque principal</b>{esc(c["main_risk"])}</div>
{"".join(folds)}
</article>"""


def render_summary(data: dict) -> str:
    s = data["summary"]
    rows = []
    for c in data["companies"]:
        vl, vt = VALUATION[c["valuation"]["verdict"]]
        hl, ht = HEALTH[c["health"]["verdict"]]
        rows.append(
            f'<tr><td class="t"><a href="#t-{esc(slug(c["ticker"]))}">{esc(c["ticker"])}</a></td>'
            f'<td>{esc(c["name"])}</td><td>{rate_pill(c["short_term"]["rating"])}</td>'
            f'<td>{rate_pill(c["long_term"]["rating"])}</td><td>{tag(vl, vt)}</td>'
            f'<td>{tag(hl, ht)}</td><td>{esc(c["confidence"])}</td></tr>')
    table = ("<table><thead><tr><th>Ticker</th><th>Société</th><th>Court terme</th><th>Long terme</th>"
             "<th>Valorisation</th><th>Santé</th><th>Confiance</th></tr></thead><tbody>" + "".join(rows) + "</tbody></table>")

    best = s["best_idea"]
    ideas = (f'<div class="idea best"><b>Meilleure idée</b>{esc(best["ticker"])} — {esc(best.get("why", ""))}</div>')
    ideas += f'<div class="idea worst"><b>Risque principal de la catégorie</b>{esc(s["main_risk"])}</div>'

    corr = ""
    if s.get("correlation") or s.get("concentration"):
        inner = ""
        if s.get("concentration"):
            inner += f'<p>{esc(s["concentration"])}</p>'
        if s.get("correlation"):
            inner += "<ul>" + "".join(
                f'<li><b>{esc(" / ".join(g["tickers"]))}</b> : {esc(g["why"])}</li>' for g in s["correlation"]) + "</ul>"
        inner += src_list(s.get("sources"))
        corr = fold("Corrélation et concentration", inner)

    return f"""<section class="card summary"><h2>Résumé global</h2>
<p>{esc(s["overview"])}</p>{table}
<div class="ideas">{ideas}</div>{corr}
<p class="disc">Avis argumentés sur deux horizons (court terme : 1 à 3 mois ; long terme : 3 à 5 ans),
construits à partir des données et sources citées. Ce n'est pas un conseil financier personnalisé.</p></section>"""


def render(data: dict) -> str:
    n = len(data["companies"])
    cards = "\n".join(render_company(c) for c in data["companies"])
    title = f"Analyse -- {data['category']}"
    period = data.get("period_label") or data["period"]
    return f"""<!doctype html>
<html lang="fr"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<meta name="color-scheme" content="light">
<title>{esc(title)}</title><style>{CSS}</style></head>
<body><main>
<header><h1>{esc(title)}</h1>
<p>{fr_date(data["date"])} · Métriques sur {esc(period)} (Yahoo Finance, {fr_date(data["date"])}) · {n} entreprise{"s" if n > 1 else ""} analysée{"s" if n > 1 else ""}</p></header>
{render_summary(data)}
{cards}
<footer>Analyse éducative construite à partir de données publiques (Yahoo Finance et sources citées). Ne constitue pas un conseil financier.</footer>
</main></body></html>
"""


def self_check(page: str) -> None:
    """Garde-fous sur le rendu final : autonomie et absence de JS."""
    low = page.lower()
    if "<script" in low or re.search(r"\son\w+\s*=", low):
        raise ReportError("le HTML contient du JavaScript")
    if re.search(r"<(link|img|iframe)\b", low) or "@import" in low:
        raise ReportError("le HTML contient une dependance externe")


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("json_path")
    ap.add_argument("--repo", default=".", help="racine du depot Claude-Code")
    ap.add_argument("--dry-run", action="store_true", help="valide sans ecrire")
    a = ap.parse_args()

    try:
        data = json.loads(Path(a.json_path).read_text(encoding="utf-8"))
        validate(data)
        page = render(data)
        self_check(page)
    except (ReportError, json.JSONDecodeError, OSError) as e:
        print(f"ERREUR : {e}", file=sys.stderr)
        print("Aucun fichier ecrit.", file=sys.stderr)
        return 1

    out_dir = Path(a.repo) / "Rapport_cat"
    dated = out_dir / f"rapport_{slug(data['category'])}_{data['date']}.html"
    latest = out_dir / "latest.html"
    if a.dry_run:
        print(f"OK (dry-run) : {dated}")
        return 0
    out_dir.mkdir(parents=True, exist_ok=True)
    dated.write_text(page, encoding="utf-8")
    latest.write_text(page, encoding="utf-8")
    print(dated)
    print(latest)
    return 0


if __name__ == "__main__":
    sys.exit(main())
