"""Générateur de rapports : l'utilisateur choisit les tableaux, les KPI, les évolutions et répartitions
et les sections ; le rapport est produit dans le format de son choix (PDF, Word, PowerPoint, HTML, Markdown, Excel).

Tous les chiffres viennent des requêtes (KPI du registre, config/analyses.yaml) ; les commentaires sont calculés
par des règles explicites. La synthèse rédigée par l'IA (facultative) ne fait que reformuler ces chiffres.
"""
from __future__ import annotations

from datetime import datetime
from zoneinfo import ZoneInfo

from src import analyses, donnees, graphiques_statiques as gs, guides, kpi, prevision
from src.documents import Document, depuis_markdown
from src.registre import tableaux

SECTIONS = [
    {"id": "resume", "libelle": "Résumé exécutif", "description": "KPI choisis en tuiles et principales conclusions", "defaut": True},
    {"id": "synthese_ia", "libelle": "Synthèse rédigée par l'IA", "description": "Quelques phrases qui expliquent les chiffres (sans en inventer)", "defaut": True},
    {"id": "detail", "libelle": "Détail par tableau de bord", "description": "Indicateurs, évolutions et répartitions cochés, avec graphiques et lecture", "defaut": True},
    {"id": "perspectives", "libelle": "Perspectives (prévisions)", "description": "Prévision des évolutions cochées avec fourchette et fiabilité testée ; risque pour les cours de bourse", "defaut": True},
    {"id": "vigilance", "libelle": "Points de vigilance et opportunités", "description": "Baisses, concentrations, points forts, prochaines étapes", "defaut": True},
    {"id": "qualite", "libelle": "Qualité des données", "description": "Lignes, colonnes, valeurs manquantes et doublons de chaque table", "defaut": False},
    {"id": "favoris", "libelle": "Mes réponses favorites", "description": "Les réponses de l'agent que vous avez épinglées", "defaut": False},
    {"id": "methodo", "libelle": "Annexe méthodologique", "description": "Définition des KPI, méthode de calcul, limites", "defaut": True},
]


def options() -> list[dict]:
    """Ce que l'utilisateur peut cocher, tableau par tableau."""
    res = []
    for tag, tb in tableaux().items():
        dt = donnees.date_donnees(tag)
        res.append({
            "tag": tag, "nom": tb.nom, "description": tb.description, "marche": prevision.est_marche(tag), "date": dt.isoformat() if dt else None,
            "kpi": [{"libelle": k.libelle, "format": k.format, "explication": guides.explication_kpi(tag, k.libelle)} for k in tb.kpi],
            "series": [{"id": a.id, "libelle": a.libelle, "periodicite": a.periodicite, "format": a.format,
                        "prevision": prevision.prevoyable(tag, a), "risque": prevision.risque_possible(tag, a)}
                       for a in analyses.analyses(tag) if a.genre == "serie"],
            "repartitions": [{"id": a.id, "libelle": a.libelle} for a in analyses.analyses(tag) if a.genre == "repartition"],
        })
    return res


def _maintenant() -> datetime:
    return datetime.now(ZoneInfo("Europe/Paris"))


def _tuile(v: kpi.ValeurKpi, prefixe: str = "") -> dict:
    sens = None if v.delta_brut is None else "hausse" if v.delta_brut > 0 else "baisse" if v.delta_brut < 0 else None
    return {"libelle": f"{prefixe}{v.libelle}", "valeur": v.valeur, "delta": v.delta, "sens": sens,
            "detail": None if v.erreur else v.detail}


def synthese_ia(faits: list[str]) -> str | None:
    """Synthèse en quelques phrases, par la chaîne « rapide » des IA. None si aucune IA n'est disponible."""
    from langchain_core.messages import HumanMessage
    from src import llm
    consigne = (
        "Tu es analyste de données. Rédige une synthèse exécutive en français pour un lecteur non spécialiste : "
        "un paragraphe de 4 à 6 phrases, puis une ligne vide, puis 3 puces « - » avec les décisions ou vérifications "
        "à envisager. Utilise UNIQUEMENT les chiffres fournis ci-dessous, recopiés tels quels ; ne calcule rien, "
        "n'invente aucune valeur ni cause certaine (formule les explications avec prudence). Pas de titre.\n\n"
        "Faits calculés :\n" + "\n".join(f"- {f}" for f in faits[:60]))
    try:
        r, _ = llm.invoquer([HumanMessage(content=consigne)], usage="rapide", rapide=True, essais_max=4)
        texte = str(r.content).strip()
        return texte or None
    except Exception as e:
        print(f"[rapport] synthèse IA indisponible : {str(e)[:200]}", flush=True)
        return None


def construire(demande: dict, favoris: list[dict] | None = None) -> Document:
    """demande = {"titre", "pour", "sections": [...], "tableaux": {tag: {"kpi": [...], "series": [...], "repartitions": [...]}}}"""
    choix = {t: c for t, c in (demande.get("tableaux") or {}).items() if t in tableaux()}
    if not choix:
        raise ValueError("Choisissez au moins un tableau de bord.")
    sections = set(demande.get("sections") or [s["id"] for s in SECTIONS if s["defaut"]])
    noms = [tableaux()[t].nom for t in choix]
    plusieurs = len(choix) > 1

    # ------------------------------------------------ calculs
    kpis: dict[str, list[kpi.ValeurKpi]] = {}
    resultats: dict[str, list[analyses.Resultat]] = {}
    for tag, c in choix.items():
        voulus = set(c.get("kpi") or [])
        kpis[tag] = [v for v in kpi.calculer(tag) if v.libelle in voulus] if voulus else []
        resultats[tag] = []
        for genre in ("series", "repartitions"):
            for id_ in c.get(genre) or []:
                a = analyses.trouver(tag, id_)
                if a:
                    resultats[tag].append(analyses.executer(tag, a))
    dates = [d for d in (donnees.date_donnees(t) for t in choix) if d]

    titre = (demande.get("titre") or "").strip() or ("Rapport d'analyse — " + (noms[0] if not plusieurs else f"{len(noms)} tableaux de bord"))
    infos = [("Tableaux analysés", ", ".join(noms))]
    if dates:
        infos.append(("Données à jour du", max(dates).strftime("%d/%m/%Y à %H:%M")))
    infos.append(("Généré le", _maintenant().strftime("%d/%m/%Y à %H:%M")))
    if (demande.get("pour") or "").strip():
        infos.append(("Préparé pour", demande["pour"].strip()[:80]))
    infos.append(("Préparé par", "Agent Power BI (calculs automatiques)"))
    doc = Document(titre=titre, sous_titre=" · ".join(noms), infos=infos)

    # faits (pour les conclusions et la synthèse IA)
    faits, attention, forts = [], [], []
    for tag, vals in kpis.items():
        nom = tableaux()[tag].nom
        for v in vals:
            if v.erreur:
                continue
            faits.append(f"{nom} — {v.libelle} : {v.valeur}" + (f" ({v.delta} {v.detail or ''})".rstrip() if v.delta else (f" ({v.detail})" if v.detail else "")))
            if v.delta_brut is not None and v.delta_brut <= -0.02:
                attention.append(f"{nom} : « {v.libelle} » recule de {v.delta.lstrip('−')} ({v.valeur}" + (f", {v.detail}" if v.detail else "") + ").")
            elif v.delta_brut is not None and v.delta_brut >= 0.02:
                forts.append(f"{nom} : « {v.libelle} » progresse de {v.delta} ({v.valeur}" + (f", {v.detail}" if v.detail else "") + ").")
    for tag, rs in resultats.items():
        nom = tableaux()[tag].nom
        for r in rs:
            for l in r.lectures:
                faits.append(f"{nom} — {r.analyse.libelle} : {l}")
                bas = l.lower()
                if any(m in bas for m in ("vigilance", "dépendance", "négatif", "incomplet", "(baisse)")):
                    attention.append(f"{nom} — {r.analyse.libelle} : {l}")
                elif "(hausse)" in bas:
                    forts.append(f"{nom} — {r.analyse.libelle} : {l}")

    # prévisions (tableaux de gestion) et risque (cours quotidiens des marchés) des évolutions cochées
    avenir: dict[str, list[tuple]] = {}
    if "perspectives" in sections:
        for tag, rs in resultats.items():
            nom = tableaux()[tag].nom
            for r in rs:
                a = r.analyse
                if r.erreur or not r.points:
                    continue
                if prevision.prevoyable(tag, a):
                    pr = prevision.prevoir([p for p, _ in r.points], [v for _, v in r.points], None, a.format, a.periodicite,
                                           maintenant=prevision.date_reference([tag]))
                    avenir.setdefault(tag, []).append(("prevision", a, pr))
                    if pr.get("ok"):
                        faits += [f"{nom} — {a.libelle} (prévision) : {l}" for l in pr["lectures"]]
                elif prevision.risque_possible(tag, a):
                    rq = prevision.risque([p for p, _ in r.points], [v for _, v in r.points], a.libelle,
                                          a.format if a.format.startswith("monnaie") else "nombre")
                    avenir.setdefault(tag, []).append(("risque", a, rq))
                    if rq.get("ok"):
                        faits += [f"{nom} — {a.libelle} (risque) : {l}" for l in rq["lectures"][:3]]
                        if rq["niveau"] in ("élevé", "très élevé"):
                            attention.append(f"{nom} — {a.libelle} : {rq['lectures'][0]}")

    n = 0
    # ------------------------------------------------ 1. résumé exécutif
    if "resume" in sections or "synthese_ia" in sections:
        n += 1
        doc.ajouter("titre", niveau=1, texte=f"{n}. Résumé exécutif")
        nb_ana = sum(len(r) for r in resultats.values())
        nb_kpi = sum(len(v) for v in kpis.values())
        doc.ajouter("paragraphe", texte=f"Ce rapport porte sur **{', '.join(noms)}** : {nb_kpi} indicateur(s) clé(s) et "
                                         f"{nb_ana} analyse(s) choisis" + (f", données à jour du **{max(dates):%d/%m/%Y}**." if dates else "."))
        if "resume" in sections:
            tuiles = [_tuile(v, f"{tableaux()[t].nom} · " if plusieurs else "") for t, vs in kpis.items() for v in vs if not v.erreur]
            if tuiles:
                doc.ajouter("kpis", tuiles=tuiles[:12])
            conclusions = []
            for tag, rs in resultats.items():
                for r in rs:
                    if r.lectures:
                        conclusions.append((f"{tableaux()[tag].nom} — " if plusieurs else "") + f"{r.analyse.libelle} : {r.lectures[0]}")
            conclusions = (attention[:2] + conclusions)[:7] if attention else conclusions[:7]
            if conclusions:
                doc.ajouter("encadre", titre="Principales conclusions", items=list(dict.fromkeys(conclusions)))
        if "synthese_ia" in sections:
            doc.ajouter("titre", niveau=2, texte="Synthèse rédigée par l'IA")
            texte = synthese_ia(faits) if faits else None
            if texte:
                doc.blocs += depuis_markdown(texte)
                doc.ajouter("paragraphe", texte="*Rédigée par l'IA à partir des seuls chiffres de ce rapport : vérifiez les points importants.*")
            else:
                doc.ajouter("paragraphe", texte="*Synthèse IA indisponible pour le moment (quotas des IA atteints ou aucun chiffre choisi). "
                                                 "Les commentaires de ce rapport sont calculés par des règles explicites.*")
        doc.ajouter("saut")

    # ------------------------------------------------ détail par tableau
    if "detail" in sections:
        for tag in choix:
            tb = tableaux()[tag]
            if not kpis[tag] and not resultats[tag]:
                continue
            n += 1
            doc.ajouter("titre", niveau=1, texte=f"{n}. {tb.nom}")
            dt = donnees.date_donnees(tag)
            doc.ajouter("paragraphe", texte=guides.a_savoir(tag) + (f" *Données du {dt:%d/%m/%Y à %H:%M}.*" if dt else ""))
            if kpis[tag]:
                doc.ajouter("titre", niveau=2, texte="Indicateurs clés")
                doc.ajouter("kpis", tuiles=[_tuile(v) for v in kpis[tag] if not v.erreur])
                doc.ajouter("tableau", colonnes=["Indicateur", "Valeur", "Évolution", "Ce que ça mesure"],
                            lignes=[[v.libelle, v.valeur, (v.delta or "") + (f" {v.detail}" if v.detail and v.delta else ""),
                                     guides.explication_kpi(tag, v.libelle) or (v.detail or "")] for v in kpis[tag]])
            series = [r for r in resultats[tag] if r.analyse.genre == "serie"]
            reps = [r for r in resultats[tag] if r.analyse.genre == "repartition"]
            for groupe, titre_g, rs in (("serie", "Évolution dans le temps", series), ("repartition", "Répartitions", reps)):
                if not rs:
                    continue
                doc.ajouter("titre", niveau=2, texte=titre_g)
                for r in rs:
                    a = r.analyse
                    doc.ajouter("titre", niveau=3, texte=a.libelle)
                    if r.erreur:
                        doc.ajouter("paragraphe", texte=f"*Analyse indisponible : {r.erreur}*")
                        continue
                    j = r.json()
                    png = (gs.ligne(j["etiquettes"], j["valeurs"], "", a.format) if groupe == "serie"
                           else gs.barres(j["etiquettes"], j["valeurs"], "", a.format))
                    doc.ajouter("image", png=png, legende=f"{a.libelle} — {tb.nom}",
                                donnees={"colonnes": ["Période" if groupe == "serie" else "Élément", a.libelle],
                                         "lignes": [[e, v] for e, v in zip(j["etiquettes"], j["valeurs"])]})
                    doc.ajouter("encadre", titre="Lecture", items=r.lectures)
            doc.ajouter("saut")

    # ------------------------------------------------ perspectives
    if "perspectives" in sections:
        n += 1
        doc.ajouter("titre", niveau=1, texte=f"{n}. Perspectives")
        doc.ajouter("paragraphe", texte="Les prévisions prolongent les tendances et les saisons passées (lissage exponentiel, "
                                         "Holt-Winters). Chaque méthode est d'abord **testée sur le passé** : on prévoit des périodes "
                                         "déjà connues sans les regarder, puis on compare à la réalité et à une référence naïve. "
                                         "Si elle ne fait pas mieux, aucune prévision n'est donnée. Pour les cours de bourse et de "
                                         "cryptos, aucun prix futur n'est calculé : le rapport mesure leur **risque**.")
        if not avenir:
            doc.ajouter("paragraphe", texte="*Aucune évolution cochée ne permet de prévision ni de mesure du risque "
                                             "(cochez des évolutions à l'étape 2).*")
        for tag, items in avenir.items():
            tb = tableaux()[tag]
            doc.ajouter("titre", niveau=2, texte=tb.nom)
            for genre, a, res in items:
                doc.ajouter("titre", niveau=3, texte=a.libelle + (" — prévision" if genre == "prevision" else " — risque"))
                if not res.get("ok"):
                    doc.ajouter("paragraphe", texte=f"*{res['raison']}*")
                    continue
                if genre == "risque":
                    doc.ajouter("tableau", colonnes=res["colonnes"], lignes=res["lignes"])
                    doc.ajouter("encadre", titre="Lecture", items=res["lectures"])
                    continue
                if not res["fiable"]:
                    doc.ajouter("encadre", titre="Pas de prévision fiable", items=res["lectures"])
                    continue
                v, hist = res["prevision"], res["historique"]
                garde = 36 if res["periodicite"] in ("mois", "semaine") else len(hist["valeurs"])
                png = gs.prevision(hist["etiquettes"][-garde:], hist["valeurs"][-garde:], v["etiquettes"], v["central"],
                                   v["bas"], v["haut"], "", a.format)
                t = prevision.tableau_prevision(res)
                doc.ajouter("image", png=png, legende=f"{a.libelle} — prévision ({tb.nom})",
                            donnees={"colonnes": ["Période", "Bas", "Le plus probable", "Haut"],
                                     "lignes": [[e, b, c, h] for e, b, c, h in zip(v["etiquettes"], v["bas"], v["central"], v["haut"])]})
                doc.ajouter("tableau", colonnes=t["colonnes"], lignes=t["lignes"])
                doc.ajouter("encadre", titre="Lecture", items=res["lectures"] + [t["notes"][1]])
        doc.ajouter("saut")

    # ------------------------------------------------ vigilance
    if "vigilance" in sections:
        n += 1
        doc.ajouter("titre", niveau=1, texte=f"{n}. Points de vigilance et opportunités")
        doc.ajouter("encadre", titre="Points d'attention",
                    items=list(dict.fromkeys(attention))[:10] or ["Aucune baisse ni concentration marquée dans les éléments choisis."])
        doc.ajouter("encadre", titre="Points forts et opportunités",
                    items=list(dict.fromkeys(forts))[:10] or ["Aucune hausse marquée dans les éléments choisis."])
        doc.ajouter("titre", niveau=2, texte="Prochaines étapes proposées")
        doc.ajouter("liste", ordonnee=True, items=[
            "Vérifier avec les équipes métier les baisses et les concentrations signalées.",
            "Approfondir chaque point d'attention dans l'Agent Power BI (question en langage courant, réponse chiffrée).",
            "Suivre ces indicateurs dans le temps : régénérer ce rapport après la prochaine mise à jour des données.",
            "Définir des alertes sur les KPI sensibles (page Alertes) pour être prévenu d'un franchissement de seuil.",
        ])

    # ------------------------------------------------ qualité des données
    if "qualite" in sections:
        n += 1
        doc.ajouter("titre", niveau=1, texte=f"{n}. Qualité des données")
        for tag in choix:
            q = analyses.qualite(tag)
            if not q:
                continue
            doc.ajouter("titre", niveau=2, texte=tableaux()[tag].nom)
            doc.ajouter("tableau", colonnes=["Table", "Lignes", "Colonnes", "Cellules manquantes", "Lignes en double"],
                        lignes=[[x["table"], kpi.nombre_fr(x["lignes"]), str(x["colonnes"]),
                                 f"{kpi.nombre_fr(x['manquantes_pct'] * 100, 1)} %", kpi.nombre_fr(x["doublons"])] for x in q])
            total = sum(x["lignes"] * x["colonnes"] for x in q) or 1
            manq = sum(x["manquantes_pct"] * x["lignes"] * x["colonnes"] for x in q) / total
            lectures = [f"Complétude globale : {kpi.nombre_fr((1 - manq) * 100, 1)} % des cellules renseignées."]
            dbl = [x for x in q if x["doublons"]]
            if dbl:
                lectures.append("Lignes en double à vérifier dans : " + ", ".join(f"« {x['table']} » ({kpi.nombre_fr(x['doublons'])})" for x in dbl[:5])
                                + ". Il peut s'agir de vrais doublons ou de lignes identiques légitimes (même produit, même jour).")
            trous = [x for x in q if x["manquantes_pct"] > 0.05]
            if trous:
                lectures.append("Tables avec plus de 5 % de cellules vides : " + ", ".join(f"« {x['table']} »" for x in trous[:5]) + ".")
            doc.ajouter("encadre", titre="Lecture", items=lectures)

    # ------------------------------------------------ favoris
    if "favoris" in sections and favoris:
        n += 1
        doc.ajouter("titre", niveau=1, texte=f"{n}. Mes réponses favorites")
        for f in favoris[:15]:
            quand = f.get("cree", "")[:16].replace("T", " à ")
            doc.ajouter("titre", niveau=2, texte=f.get("question") or "Réponse épinglée")
            doc.ajouter("paragraphe", texte=f"*Réponse du {quand}*" if quand else "")
            doc.blocs += depuis_markdown(f.get("contenu", ""))

    # ------------------------------------------------ annexe
    if "methodo" in sections:
        n += 1
        doc.ajouter("titre", niveau=1, texte=f"{n}. Annexe méthodologique")
        doc.ajouter("titre", niveau=2, texte="Méthode de calcul")
        doc.ajouter("liste", items=[
            "Les chiffres sont calculés par des requêtes SQL (DuckDB) sur les fichiers sources des rapports Power BI, mis à jour chaque jour.",
            "Les indicateurs clés reprennent les définitions du tableau de bord (mesures DAX traduites en SQL).",
            "Les commentaires « Lecture » sont produits par des règles explicites : meilleure et plus faible période, évolution entre "
            "la première et la dernière période complète, part du premier élément, concentration des trois premiers.",
            "Une dernière période mensuelle nettement plus basse que les précédentes est considérée comme incomplète et exclue de l'évolution.",
            "La synthèse rédigée par l'IA, si elle est présente, reformule uniquement ces chiffres.",
        ] + ([
            "Prévisions : lissage exponentiel (Holt-Winters, statsmodels) ; plusieurs variantes (tendance amortie ou non, "
            "saisonnalité additive ou multiplicative) sont testées sur le passé et la meilleure est retenue.",
            "Test sur le passé : jusqu'à 3 essais où l'on prévoit des périodes déjà connues sans les regarder ; l'erreur moyenne "
            "est comparée à une référence naïve (même mois l'an dernier, ou dernière valeur connue). Pas de prévision si la "
            "méthode ne fait pas mieux ou se trompe de plus de 50 %.",
            "Fourchette « 8 chances sur 10 » : obtenue par simulation et au moins aussi large que l'erreur mesurée au test.",
            "Risque des cours : volatilité annualisée, variations observées sur un mois glissant, plus forte baisse depuis un sommet.",
        ] if "perspectives" in sections else []))
        defs = [[f"{tableaux()[t].nom} · {v.libelle}" if plusieurs else v.libelle, guides.explication_kpi(t, v.libelle) or "—"]
                for t, vs in kpis.items() for v in vs]
        if defs:
            doc.ajouter("titre", niveau=2, texte="Définition des indicateurs")
            doc.ajouter("tableau", colonnes=["Indicateur", "Définition"], lignes=defs)
        doc.ajouter("titre", niveau=2, texte="Limites de l'analyse")
        doc.ajouter("liste", items=[
            "Les résultats dépendent de la qualité et de l'actualité des fichiers sources.",
            "Une évolution ou une concentration décrit un fait statistique, pas sa cause.",
            "Les répartitions affichent au plus 15 éléments : les parts sont calculées sur le total affiché.",
            "Une prévision prolonge le passé : un événement nouveau (prix, concurrence, crise) peut la contredire.",
        ])
    return doc
