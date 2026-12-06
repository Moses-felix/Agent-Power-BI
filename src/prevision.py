"""Prévisions des séries de gestion (ventes, chiffre d'affaires, cas...) et mesure du risque des cours.

Prévision : lissage exponentiel de Holt-Winters (tendance amortie, saisonnalité si l'historique le permet),
fourchettes obtenues par simulation, et TEST D'HONNÊTETÉ : la méthode est rejouée sur les dernières
périodes connues et comparée à une référence naïve (« même mois l'an dernier » ou « dernière valeur »).
Si elle ne fait pas mieux que cette référence, la prévision est déclarée non fiable et n'est pas affichée.

Cours de bourse et cryptos : pas de prix futur (ces modèles ne savent pas le prévoir), mais une mesure
du risque calculée sur l'historique : volatilité, variation habituelle sur un mois, plus forte baisse...
"""
from __future__ import annotations

import copy
import math
import re
import warnings
from functools import lru_cache
from typing import Callable

import numpy as np
import pandas as pd

from src.kpi import abrege, formater, nombre_fr

# tableaux de marchés financiers : pas de prévision de prix, mesure du risque à la place
MARCHES = {"nasdaq", "crypto", "bourse", "listes", "marches"}

HORIZON_DEFAUT = {"mois": 6, "trimestre": 4, "annee": 3, "semaine": 8, "jour": 30}
HORIZON_MAX = {"mois": 24, "trimestre": 8, "annee": 5, "semaine": 26, "jour": 90}
MIN_POINTS = {"mois": 12, "trimestre": 8, "annee": 6, "semaine": 16, "jour": 30}
SAISON = {"mois": 12, "trimestre": 4}
# (singulier, pluriel, féminin)
NOMS = {"mois": ("mois", "mois", False), "trimestre": ("trimestre", "trimestres", False), "annee": ("année", "années", True),
        "semaine": ("semaine", "semaines", True), "jour": ("jour", "jours", False)}


class PrevisionImpossible(ValueError):
    pass


def date_reference(tags) -> pd.Timestamp:
    """Date à laquelle une période est « en cours » : date des données (démo figée), au plus aujourd'hui."""
    from src import donnees
    dates = []
    for t in tags:
        try:
            d = donnees.date_donnees(t)
        except Exception:
            d = None
        if d is not None:
            dates.append(pd.Timestamp(d).tz_localize(None) if pd.Timestamp(d).tzinfo is None else pd.Timestamp(d).tz_convert(None))
    maintenant = pd.Timestamp.now()
    return min([maintenant, max(dates)]) if dates else maintenant


def est_marche(tag: str) -> bool:
    return tag in MARCHES


def tags_de_requete(sql: str) -> set[str]:
    """Tableaux cités dans une requête (préfixes « tag. »)."""
    from src.registre import tableaux
    return {t for t in tableaux() if re.search(rf'(?<![\w"]){re.escape(t)}\s*\.\s*"?\w', sql or "", re.I)}


# ---------------------------------------------------------------- dates et périodes
def _dates(etiquettes) -> tuple[pd.DatetimeIndex, str]:
    """Convertit les étiquettes (dates, années entières, textes) et devine la périodicité."""
    s = pd.Series(list(etiquettes))
    if pd.api.types.is_numeric_dtype(s) and s.dropna().between(1800, 2200).all():
        d = pd.to_datetime(s.astype(int).astype(str) + "-01-01", errors="coerce")
        return pd.DatetimeIndex(d), "annee"
    if s.dtype == object and s.astype(str).str.fullmatch(r"\d{4}").all():
        return pd.DatetimeIndex(pd.to_datetime(s.astype(str) + "-01-01", errors="coerce")), "annee"
    d = pd.to_datetime(s, errors="coerce", dayfirst=False)
    if d.isna().mean() > 0.2:
        d2 = pd.to_datetime(s.astype(str), errors="coerce", dayfirst=True)
        d = d2 if d2.isna().mean() < d.isna().mean() else d
    if d.isna().mean() > 0.2:
        raise PrevisionImpossible("La colonne des périodes ne contient pas de dates lisibles.")
    d = pd.DatetimeIndex(d)
    ecarts = _jours_entre(d.dropna())
    med = float(np.median(ecarts)) if len(ecarts) else 30
    p = "jour" if med <= 1.5 else "semaine" if med <= 10 else "mois" if med <= 45 else "trimestre" if med <= 120 else "annee"
    return d, p


def _jours_entre(d) -> np.ndarray:
    """Écarts en jours entre dates triées (indépendant de la résolution interne de pandas)."""
    s = np.sort(np.asarray(d, dtype="datetime64[s]").astype("int64"))
    return np.diff(s) / 86_400


def _decalage(p: str, k: int) -> pd.DateOffset:
    return {"mois": pd.DateOffset(months=k), "trimestre": pd.DateOffset(months=3 * k), "annee": pd.DateOffset(years=k),
            "semaine": pd.DateOffset(weeks=k), "jour": pd.DateOffset(days=k)}[p]


def etiquette(d: pd.Timestamp, p: str) -> str:
    if p == "annee":
        return d.strftime("%Y")
    if p == "mois":
        return d.strftime("%m/%Y")
    if p == "trimestre":
        return f"T{(d.month - 1) // 3 + 1} {d.year}"
    if p == "semaine":
        return "sem. du " + d.strftime("%d/%m/%Y")
    return d.strftime("%d/%m/%Y")


def _futures(dernier: pd.Timestamp, p: str, h: int, ouvres: bool) -> list[pd.Timestamp]:
    if p == "jour" and ouvres:
        return list(pd.bdate_range(dernier + pd.Timedelta(days=1), periods=h))
    return [dernier + _decalage(p, k) for k in range(1, h + 1)]


# ---------------------------------------------------------------- modèle
def _candidats(y: np.ndarray, p: str) -> list[dict]:
    """Variantes du lissage exponentiel essayées (la meilleure au test sur le passé est retenue)."""
    saison = SAISON.get(p)
    c = []
    if saison and len(y) >= 2 * saison + 6:
        positif = bool((y > 0).all())
        for tendance in (dict(trend="add", damped_trend=True), dict(trend=None)):
            if positif:
                c.append({**tendance, "seasonal": "mul", "seasonal_periods": saison})
            c.append({**tendance, "seasonal": "add", "seasonal_periods": saison})
    else:
        c += [dict(trend="add", damped_trend=True), dict(trend="add"), dict(trend=None)]
    return c


def _ajuster(y: np.ndarray, opts: dict):
    from statsmodels.tsa.holtwinters import ExponentialSmoothing
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        r = ExponentialSmoothing(y, initialization_method="estimated", **opts).fit(optimized=True)
    if not np.all(np.isfinite(r.forecast(2))):
        raise PrevisionImpossible("ajustement instable")
    return r


def _methode(opts: dict, p: str) -> str:
    tendance = "tendance amortie" if opts.get("damped_trend") else "tendance" if opts.get("trend") else "sans tendance"
    if opts.get("seasonal"):
        return (f"Holt-Winters ({tendance}, saisonnalité {'multiplicative' if opts['seasonal'] == 'mul' else 'additive'} "
                f"sur {SAISON[p]} {NOMS[p][1]})")
    if opts.get("trend"):
        return f"Lissage exponentiel de Holt ({tendance}, sans saisonnalité)"
    return "Lissage exponentiel simple (niveau seul)"


def _mape(prevu: np.ndarray, reel: np.ndarray) -> float | None:
    m = np.abs(reel) > 1e-9
    if not m.any():
        return None
    return float(np.mean(np.abs(prevu[m] - reel[m]) / np.abs(reel[m])))


def _test_honnetete(y: np.ndarray, p: str) -> dict:
    """Test sur le passé : on se place à plusieurs dates passées (jusqu'à 3), on prévoit les k périodes suivantes
    sans les connaître et on mesure l'erreur. Chaque variante du modèle est testée ; la meilleure est retenue
    et comparée à une référence naïve (« même mois l'an dernier » ou « dernière valeur connue »)."""
    n = len(y)
    k = {"mois": 12 if n >= 48 else 6, "trimestre": 4, "annee": 3, "semaine": 8, "jour": 20}[p]
    k = max(2, min(k, n // 4))
    pas = max(1, k // 2)
    origines = [o for o in (n - k - 2 * pas, n - k - pas, n - k) if o >= MIN_POINTS[p] - 2]
    if not origines:
        origines = [n - k]
    saison = SAISON.get(p)
    meilleure, erreur = None, None
    for opts in _candidats(y, p):
        errs = []
        for o in origines:
            try:
                prevu = np.asarray(_ajuster(y[:o], opts).forecast(k), dtype=float)
            except Exception:
                errs = []
                break
            e = _mape(prevu, y[o:o + k])
            if e is not None:
                errs.append(e)
        if errs and (erreur is None or np.mean(errs) < erreur):
            meilleure, erreur = opts, float(np.mean(errs))
    if meilleure is None:
        raise PrevisionImpossible("Le modèle n'a pas pu être ajusté sur cette série.")
    refs = []
    for o in origines:
        if saison and o >= saison:
            ref = np.array([y[o + i - saison * (1 + i // saison)] for i in range(k)], dtype=float)
        else:
            ref = np.full(k, y[o - 1], dtype=float)
        e = _mape(ref, y[o:o + k])
        if e is not None:
            refs.append(e)
    nom_ref = ({"mois": "même mois l'an dernier", "trimestre": "même trimestre l'an dernier"}[p]
               if saison and origines[0] >= saison else "dernière valeur connue")
    return {"opts": meilleure, "periodes_test": k, "essais": len(origines), "erreur": erreur,
            "erreur_reference": float(np.mean(refs)) if refs else None, "reference": nom_ref}


def _niveau(e: float | None) -> str:
    if e is None:
        return "inconnue"
    return "bonne" if e < 0.10 else "correcte" if e < 0.20 else "faible"


def _pct(x: float, dec: int = 1) -> str:
    return f"{nombre_fr(abs(x) * 100, dec)} %"


def _pct_signe(x: float, dec: int = 1) -> str:
    return ("+" if x > 0 else "−" if x < 0 else "") + _pct(x, dec)


def formateur(format_: str) -> Callable[[float], str]:
    def f(v) -> str:
        if v is None or (isinstance(v, float) and math.isnan(v)):
            return "—"
        if format_ in ("texte", "date"):
            return abrege(v) if abs(v) >= 10_000 else nombre_fr(v, 2)
        return formater(v, format_)
    return f


def format_devine(nom: str, valeurs) -> str:
    v = pd.to_numeric(pd.Series(list(valeurs)), errors="coerce").dropna()
    bas = (nom or "").lower()
    if len(v) and v.abs().max() <= 1.5 and any(m in bas for m in ("taux", "marge", "part", "%", "pourcentage", "ratio")):
        return "pourcentage"
    if any(m in bas for m in ("vente", "sales", "ca ", "chiffre", "montant", "profit", "revenu", "prix", "valeur", "$", "€", "close_value")):
        return "monnaie_abrege"
    return "abrege" if len(v) and v.abs().max() >= 10_000 else "nombre"


# ---------------------------------------------------------------- prévision
def prevoir(etiquettes, valeurs, horizon: int | None = None, format_: str = "nombre",
            periodicite: str | None = None, maintenant: pd.Timestamp | None = None) -> dict:
    """Prévision d'une série. Renvoie {"ok": False, "raison"} si impossible."""
    try:
        return copy.deepcopy(_prevoir(tuple(str(e) if not isinstance(e, (int, float)) else e for e in etiquettes),
                        tuple(None if v is None or (isinstance(v, float) and math.isnan(v)) else float(v) for v in valeurs),
                        horizon, format_, periodicite, (maintenant or pd.Timestamp.now()).normalize()))
    except PrevisionImpossible as e:
        return {"ok": False, "raison": str(e)}


@lru_cache(maxsize=256)
def _prevoir(etiquettes: tuple, valeurs: tuple, horizon: int | None, format_: str, periodicite: str | None,
             maintenant: pd.Timestamp) -> dict:
    dates, p = _dates(etiquettes)
    p = periodicite if periodicite in HORIZON_DEFAUT else p
    df = pd.DataFrame({"d": dates, "v": pd.to_numeric(pd.Series(valeurs, dtype="float64"), errors="coerce")}).dropna()
    df = df.groupby("d", as_index=False)["v"].sum().sort_values("d")
    if df.empty:
        raise PrevisionImpossible("Aucune valeur numérique à prolonger.")
    # période en cours (pas encore terminée) : incomplète, exclue
    exclu = None
    if p != "jour" and df.d.iloc[-1] + _decalage(p, 1) > maintenant:
        exclu = etiquette(df.d.iloc[-1], p)
        df = df.iloc[:-1]
    n = len(df)
    sing, plur, fem = NOMS[p]
    if n < MIN_POINTS[p]:
        raise PrevisionImpossible(f"Historique trop court : {n} {plur if n > 1 else sing} complets, "
                                  f"il en faut au moins {MIN_POINTS[p]} pour une prévision.")
    # la série doit être régulière (pas de trous) : on complète les périodes manquantes par interpolation
    y = df.v.to_numpy(dtype=float)
    h = max(1, min(int(horizon or HORIZON_DEFAUT[p]), HORIZON_MAX[p]))
    f = formateur(format_)

    test = _test_honnetete(y, p)
    fiable = (test["erreur"] is not None and test["erreur"] < 0.5
              and (test["erreur_reference"] is None or test["erreur"] < test["erreur_reference"]))
    opts = test.pop("opts")
    r = _ajuster(y, opts)
    central = np.asarray(r.forecast(h), dtype=float)
    sims = None
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            sims = np.asarray(r.simulate(h, repetitions=1000, anchor="end", random_state=0,
                                         error="mul" if opts.get("seasonal") == "mul" else "add"), dtype=float).reshape(h, -1)
        if not np.isfinite(sims).all():
            sims = None
    except Exception:
        sims = None
    if sims is not None:
        b80, h80 = np.percentile(sims, 10, axis=1), np.percentile(sims, 90, axis=1)
        b95, h95 = np.percentile(sims, 2.5, axis=1), np.percentile(sims, 97.5, axis=1)
    else:                                                  # repli : écart-type des résidus, élargi avec l'horizon
        sigma = float(np.std(np.asarray(r.resid, dtype=float)[-36:]))
        e = sigma * np.sqrt(np.arange(1, h + 1))
        b80, h80, b95, h95 = central - 1.2816 * e, central + 1.2816 * e, central - 1.96 * e, central + 1.96 * e
    # fourchette au moins aussi large que l'erreur réellement mesurée au test sur le passé
    # (erreur absolue moyenne ≈ 0,8 écart-type ; elle correspond à peu près au milieu de l'horizon testé)
    if test["erreur"] is not None:
        etapes = np.arange(1, h + 1)
        sigma = test["erreur"] / 0.8 * np.abs(central) * np.sqrt(etapes / ((test["periodes_test"] + 1) / 2))
        b80, h80 = np.minimum(b80, central - 1.2816 * sigma), np.maximum(h80, central + 1.2816 * sigma)
        b95, h95 = np.minimum(b95, central - 1.96 * sigma), np.maximum(h95, central + 1.96 * sigma)
    else:
        sigma = np.zeros(h)
    b80, h80 = np.minimum(b80, central), np.maximum(h80, central)
    b95, h95 = np.minimum(b95, b80), np.maximum(h95, h80)
    if (y >= 0).all():
        central, b80, b95 = np.maximum(central, 0), np.maximum(b80, 0), np.maximum(b95, 0)

    futures = _futures(df.d.iloc[-1], p, h, ouvres=not (df.d.dt.day_of_week >= 5).any())
    etq = [etiquette(d, p) for d in futures]
    additif = format_ != "pourcentage"
    total = None
    if additif and h > 1:
        tot = sims.sum(axis=0) if sims is not None else None
        demi = 1.2816 * float(np.sqrt(np.sum(sigma ** 2)))
        bas_t = min(float(np.percentile(tot, 10)) if tot is not None else float(b80.sum()), float(central.sum()) - demi)
        haut_t = max(float(np.percentile(tot, 90)) if tot is not None else float(h80.sum()), float(central.sum()) + demi)
        total = {"central": float(central.sum()), "bas": max(bas_t, 0.0) if (y >= 0).all() else bas_t, "haut": haut_t}

    # ------------------------------------------------ lectures (texte calculé)
    lectures = []
    erreur_txt = _pct(test["erreur"]) if test["erreur"] is not None else "—"
    ref_txt = _pct(test["erreur_reference"]) if test["erreur_reference"] is not None else "—"
    rejeu = (f"testée sur le passé ({test['essais']} essai{'s' if test['essais'] > 1 else ''} de {test['periodes_test']} {plur} "
             f"prévu{'e' if fem else ''}s sans connaître la suite)")
    if not fiable:
        if test["erreur"] is not None and test["erreur_reference"] is not None and test["erreur"] < test["erreur_reference"]:
            pourquoi = (f"la méthode se trompe de {erreur_txt} en moyenne (référence « {test['reference']} » : {ref_txt}) : "
                        "la série est trop irrégulière pour être prolongée")
        else:
            pourquoi = (f"la méthode se trompe de {erreur_txt} en moyenne, sans faire mieux que la référence "
                        f"« {test['reference']} » ({ref_txt})")
        lectures.append(f"Pas de prévision fiable pour cette série : {rejeu}, {pourquoi}.")
    else:
        prochain = {"mois": "Prochain mois", "trimestre": "Prochain trimestre", "annee": "Prochaine année",
                    "semaine": "Prochaine semaine", "jour": "Prochain jour"}[p]
        lectures.append(f"{prochain} ({etq[0]}) : {f(central[0])} le plus probable, entre {f(b80[0])} et {f(h80[0])} (8 chances sur 10).")
        if total:
            lectures.append(f"Sur les {h} {'prochaines' if fem else 'prochains'} {plur} ({etq[0]} à {etq[-1]}) : {f(total['central'])} au total, "
                            f"entre {f(total['bas'])} et {f(total['haut'])}.")
        elif h > 1:
            lectures.append(f"En {etq[-1]} : {f(central[-1])}, entre {f(b80[-1])} et {f(h80[-1])}.")
        saison = SAISON.get(p)
        if additif and saison and n >= saison and h <= saison:
            avant = y[n - saison:n - saison + h].sum()
            if avant:
                lectures.append(f"Soit {_pct_signe(central.sum() / avant - 1)} par rapport aux mêmes {plur} un an plus tôt.")
        elif additif and n >= h:
            avant = y[-h:].sum()
            if avant:
                lectures.append(f"Soit {_pct_signe(central.sum() / avant - 1)} par rapport aux {h} {'dernières' if fem else 'derniers'} {plur} connu{'e' if fem else ''}s.")
        lectures.append(f"Fiabilité {_niveau(test['erreur'])} : {rejeu}, la méthode s'est trompée de {erreur_txt} en moyenne, "
                        f"contre {ref_txt} pour la référence « {test['reference']} ».")
    if exclu:
        lectures.append(f"La période en cours ({exclu}) n'est pas terminée : elle n'est pas utilisée.")

    return {
        "ok": True, "fiable": fiable, "periodicite": p, "horizon": h, "methode": _methode(opts, p), "format": format_,
        "historique": {"etiquettes": [etiquette(d, p) for d in df.d], "valeurs": [float(v) for v in y]},
        "exclu": exclu,
        "prevision": {"etiquettes": etq, "central": central.tolist(), "bas": b80.tolist(), "haut": h80.tolist(),
                      "bas95": b95.tolist(), "haut95": h95.tolist(),
                      "affichees": [f(v) for v in central], "bas_txt": [f(v) for v in b80], "haut_txt": [f(v) for v in h80]},
        "total": total,
        "fiabilite": {**test, "niveau": _niveau(test["erreur"]), "erreur_txt": erreur_txt, "erreur_reference_txt": ref_txt},
        "lectures": lectures,
    }


def resume_catalogue(pr: dict) -> dict | None:
    """Version compacte pour le Catalogue (et les alertes)."""
    if not pr.get("ok") or not pr.get("fiable"):
        return None
    v = pr["prevision"]
    return {"etiquettes": v["etiquettes"], "central": v["central"], "bas": v["bas"], "haut": v["haut"],
            "affichees": v["affichees"], "bas_txt": v["bas_txt"], "haut_txt": v["haut_txt"],
            "niveau": pr["fiabilite"]["niveau"], "erreur_txt": pr["fiabilite"]["erreur_txt"],
            "lecture": pr["lectures"][0], "exclu": pr["exclu"]}


def tableau_prevision(pr: dict) -> dict:
    """Carte « prévision » (affichée sous la réponse et dans les documents)."""
    v = pr["prevision"]
    lignes = [[e, b, c, hh] for e, b, c, hh in zip(v["etiquettes"], v["bas_txt"], v["affichees"], v["haut_txt"])]
    if pr.get("total"):
        f = formateur(pr["format"])
        t = pr["total"]
        lignes.append([f"Total {len(v['etiquettes'])} {NOMS[pr['periodicite']][1]}", f(t["bas"]), f(t["central"]), f(t["haut"])])
    fi = pr["fiabilite"]
    return {"colonnes": ["Période", "Bas", "Le plus probable", "Haut"], "lignes": lignes,
            "notes": [f"Fiabilité {fi['niveau']} : erreur moyenne {fi['erreur_txt']} quand la méthode est testée sur le passé "
                      f"(référence « {fi['reference']} » : {fi['erreur_reference_txt']}).",
                      f"Méthode : {pr['methode']}. Fourchette Bas–Haut : 8 chances sur 10."]
                     + ([f"Période en cours ({pr['exclu']}) non utilisée car incomplète."] if pr.get("exclu") else [])}


def figure_prevision(pr: dict, titre: str = "", nom: str = "Historique") -> str:
    """Figure Plotly : historique (trait plein), prévision (pointillés), fourchette 80 % (bande)."""
    import plotly.graph_objects as go
    hx, hy = pr["historique"]["etiquettes"], pr["historique"]["valeurs"]
    v = pr["prevision"]
    garde = 36 if pr["periodicite"] in ("mois", "semaine") else 120 if pr["periodicite"] == "jour" else len(hx)
    hx, hy = hx[-garde:], hy[-garde:]
    f = formateur(pr["format"])
    fig = go.Figure()
    fig.add_trace(go.Scatter(x=hx, y=hy, mode="lines", name=nom, line=dict(color="#636efa", width=2),
                             customdata=[f(x) for x in hy], hovertemplate="%{x}<br><b>%{customdata}</b><extra></extra>"))
    fig.add_trace(go.Scatter(x=[hx[-1], *v["etiquettes"]], y=[hy[-1], *v["central"]], mode="lines+markers", name="Prévision",
                             line=dict(color="#636efa", width=2, dash="dash"), marker=dict(size=6),
                             customdata=[f(hy[-1]), *[f"{c} (entre {b} et {h})" for c, b, h in zip(v["affichees"], v["bas_txt"], v["haut_txt"])]],
                             hovertemplate="%{x}<br><b>%{customdata}</b><extra></extra>"))
    fig.add_trace(go.Scatter(x=[hx[-1], *v["etiquettes"]], y=[hy[-1], *v["haut"]], mode="lines", name="Haut (80 %)",
                             line=dict(width=0, color="rgba(99,110,250,0)"), hoverinfo="skip", showlegend=False))
    fig.add_trace(go.Scatter(x=[hx[-1], *v["etiquettes"]], y=[hy[-1], *v["bas"]], mode="lines", name="Fourchette (8 chances sur 10)",
                             line=dict(width=0, color="rgba(99,110,250,0)"), fill="tonexty", fillcolor="rgba(99,110,250,0.18)",
                             hoverinfo="skip"))
    fig.update_layout(title=titre or None, template="plotly_white", separators=", ", hovermode="x unified",
                      legend=dict(orientation="h", y=-0.15), margin=dict(l=10, r=10, t=50 if titre else 20, b=10))
    fig.update_xaxes(type="category", nticks=10)
    return fig.to_json()


# ---------------------------------------------------------------- risque (cours de bourse, cryptos)
def risque(etiquettes, prix, nom: str = "", format_: str = "monnaie") -> dict:
    try:
        return _risque(etiquettes, prix, nom, format_)
    except PrevisionImpossible as e:
        return {"ok": False, "raison": str(e)}


def _risque(etiquettes, prix, nom: str, format_: str) -> dict:
    dates, _ = _dates(etiquettes)
    df = pd.DataFrame({"d": dates, "p": pd.to_numeric(pd.Series(list(prix)), errors="coerce")}).dropna()
    df = df[df.p > 0].groupby("d", as_index=False)["p"].last().sort_values("d")
    if len(df) < 30:
        raise PrevisionImpossible(f"Historique trop court : {len(df)} cours, il en faut au moins 30 (cours quotidiens).")
    ecart_moy = float(np.median(_jours_entre(df.d)))
    if ecart_moy > 4:
        raise PrevisionImpossible("La mesure du risque demande des cours quotidiens (une ligne par jour).")
    p = df.p.to_numpy(dtype=float)
    d = df.d.reset_index(drop=True)
    r = p[1:] / p[:-1] - 1
    tous_les_jours = bool((d.dt.day_of_week >= 5).any())         # cryptos : cotation 7 j / 7
    jours_an, fenetre = (365, 30) if tous_les_jours else (252, 21)
    vol_j = float(np.std(r, ddof=1))
    vol_an = vol_j * math.sqrt(jours_an)
    if len(p) > fenetre + 30:
        R = p[fenetre:] / p[:-fenetre] - 1
        b, m, h = (float(x) for x in np.percentile(R, [10, 50, 90]))
        source = f"observé sur {len(R)} périodes glissantes d'un mois"
    else:
        e = 1.2816 * vol_j * math.sqrt(fenetre)
        b, m, h = -e, 0.0, e
        source = "estimé d'après la volatilité (historique court)"
    var95 = -float(np.percentile(r, 5))
    sommet = np.maximum.accumulate(p)
    baisse = p / sommet - 1
    i_creux = int(np.argmin(baisse))
    i_pic = int(np.argmax(p[:i_creux + 1])) if i_creux > 0 else 0
    i_max = int(np.argmax(p))
    i_pire, i_meilleur = int(np.argmin(r)), int(np.argmax(r))
    niveau = "faible" if vol_an < 0.20 else "modéré" if vol_an < 0.35 else "élevé" if vol_an < 0.60 else "très élevé"
    f = formateur(format_)
    jj = lambda i: d.iloc[i].strftime("%d/%m/%Y")
    dernier = p[-1]
    lignes = [
        ["Niveau de risque", niveau.capitalize(), "D'après la volatilité annualisée (faible < 20 %, modéré < 35 %, élevé < 60 %)"],
        ["Volatilité annualisée", _pct(vol_an), "Amplitude habituelle des variations sur un an"],
        ["Variation habituelle sur 1 mois", f"{_pct_signe(b)} à {_pct_signe(h)}", f"8 cas sur 10 ({source})"],
        ["Fourchette indicative dans 1 mois", f"{f(dernier * (1 + b))} – {f(dernier * (1 + h))}",
         f"Dernier cours {f(dernier)} ({jj(-1)}) ; si le passé se répète : ce n'est pas une prévision"],
        ["Perte d'un jour à 95 %", f"−{_pct(var95, 2)}", "Un jour sur 20, la baisse a été plus forte que cela"],
        ["Plus forte baisse depuis un sommet", _pct_signe(float(baisse[i_creux])), f"Du {jj(i_pic)} au {jj(i_creux)}"],
        ["Écart au plus haut", _pct_signe(float(baisse[-1])), f"Plus haut : {f(p[i_max])} le {jj(i_max)}"],
        ["Pire / meilleure séance", f"{_pct_signe(float(r[i_pire]))} / {_pct_signe(float(r[i_meilleur]))}",
         f"Le {jj(i_pire + 1)} / le {jj(i_meilleur + 1)}"],
    ]
    sujet = f"« {nom} »" if nom else "Ce cours"
    lectures = [
        f"{sujet} : risque {niveau} (volatilité annualisée {_pct(vol_an)}), sur {len(p)} cours du {jj(0)} au {jj(-1)}.",
        f"Sur un mois, la variation a été comprise entre {_pct_signe(b)} et {_pct_signe(h)} dans 8 cas sur 10 : "
        f"au cours actuel ({f(dernier)}), cela correspond à {f(dernier * (1 + b))} – {f(dernier * (1 + h))}.",
        f"Plus forte baisse depuis un sommet : {_pct_signe(float(baisse[i_creux]))} (du {jj(i_pic)} au {jj(i_creux)}) ; "
        f"le cours est aujourd'hui à {_pct_signe(float(baisse[-1]))} de son plus haut.",
        "Il s'agit d'une mesure du risque passé, pas d'une prévision du prix futur.",
    ]
    return {"ok": True, "nom": nom, "niveau": niveau, "volatilite": vol_an, "variation_mois": [b, m, h], "var95": var95,
            "baisse_max": float(baisse[i_creux]), "ecart_plus_haut": float(baisse[-1]), "dernier": float(dernier),
            "fourchette": [float(dernier * (1 + b)), float(dernier * (1 + h))],
            "periode": f"du {jj(0)} au {jj(-1)}", "points": len(p),
            "colonnes": ["Mesure", "Valeur", "Ce que ça veut dire"], "lignes": lignes, "lectures": lectures}


def ligne_risque_compacte(rq: dict) -> list[str]:
    """Une ligne par actif (comparaison de plusieurs actifs)."""
    b, _, h = rq["variation_mois"]
    return [rq["nom"], rq["niveau"].capitalize(), _pct(rq["volatilite"]), f"{_pct_signe(b)} à {_pct_signe(h)}",
            _pct_signe(rq["baisse_max"]), _pct_signe(rq["ecart_plus_haut"])]


COLONNES_RISQUE_COMPACT = ["Actif", "Risque", "Volatilité annuelle", "Variation sur 1 mois (8 cas sur 10)",
                           "Plus forte baisse", "Écart au plus haut"]


# ---------------------------------------------------------------- évolutions configurées (Catalogue, rapports, alertes)
HORIZON_CATALOGUE = {"mois": 3, "trimestre": 2, "annee": 2, "semaine": 4, "jour": 10}


def prevoyable(tag: str, analyse) -> bool:
    return not est_marche(tag) and analyse.genre == "serie" and analyse.periodicite in HORIZON_CATALOGUE


def risque_possible(tag: str, analyse) -> bool:
    return est_marche(tag) and analyse.genre == "serie" and analyse.periodicite == "jour"


def pour_serie(tag: str, analyse, points: list[tuple], horizon: int | None = None) -> dict:
    """Prévision compacte (tableaux de gestion) ou risque (cours quotidiens des marchés) d'une évolution configurée."""
    if not points:
        return {}
    etq, vals = [p for p, _ in points], [v for _, v in points]
    if prevoyable(tag, analyse):
        pr = prevoir(etq, vals, horizon or HORIZON_CATALOGUE[analyse.periodicite], analyse.format, analyse.periodicite,
                     maintenant=date_reference([tag]))
        if not pr.get("ok"):
            return {"prevision_note": pr["raison"]}
        return {"prevision": resume_catalogue(pr), "prevision_note": None if pr["fiable"] else pr["lectures"][0]}
    if risque_possible(tag, analyse):
        rq = risque(etq, vals, analyse.libelle, analyse.format if analyse.format.startswith("monnaie") else "nombre")
        if rq.get("ok"):
            return {"risque": {"niveau": rq["niveau"], "lectures": rq["lectures"][:2]}}
    return {}
