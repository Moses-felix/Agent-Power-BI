"""Graphiques en image (PNG) pour les documents : PDF, Word, PowerPoint, HTML exporté.

Thème clair (impression), palette catégorielle de l'application en ordre fixe, marques fines,
étiquettes directes sélectives. Convertit aussi les graphiques Plotly de l'agent (barres, lignes, camemberts).
"""
from __future__ import annotations

import io
import json

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt                     # noqa: E402
from matplotlib.ticker import FuncFormatter          # noqa: E402

from src.kpi import abrege, nombre_fr               # noqa: E402

PALETTE = ["#1f6fd1", "#d4581a", "#00896f", "#b07600", "#c63d78", "#0a8a1f", "#7a6ad8", "#d14a4a"]
ENCRE, ENCRE_2, GRILLE = "#1e293b", "#64748b", "#e2e8f0"


def _style(ax) -> None:
    ax.spines[["top", "right"]].set_visible(False)
    ax.spines[["left", "bottom"]].set_color("#cbd5e1")
    ax.tick_params(colors=ENCRE_2, labelsize=9, length=0)
    ax.grid(axis="both", color=GRILLE, linewidth=0.8)
    ax.set_axisbelow(True)


def _format_axe(format_: str):
    def f(x, _pos=None):
        if format_ == "pourcentage":
            return f"{nombre_fr(x * 100, 0)} %"
        if abs(x) >= 1000:
            s = abrege(x)
        else:
            s = nombre_fr(x, 0 if float(x).is_integer() else 1)
        return s + (" $" if format_.startswith("monnaie") else "")
    return FuncFormatter(f)


def _png(fig) -> bytes:
    tampon = io.BytesIO()
    fig.savefig(tampon, format="png", dpi=170, bbox_inches="tight", facecolor="white")
    plt.close(fig)
    return tampon.getvalue()


def ligne(etiquettes: list[str], valeurs: list[float | None], titre: str = "", format_: str = "nombre") -> bytes:
    """Évolution : une série, ligne de 2 px, points visibles si peu de périodes, dernier point étiqueté."""
    fig, ax = plt.subplots(figsize=(8, 3.4))
    xs = list(range(len(valeurs)))
    pts = [(x, v) for x, v in zip(xs, valeurs) if v is not None]
    ax.plot([p[0] for p in pts], [p[1] for p in pts], color=PALETTE[0], linewidth=2,
            marker="o" if len(pts) <= 24 else None, markersize=4)
    if len(pts) <= 60:
        ax.fill_between([p[0] for p in pts], [p[1] for p in pts], color=PALETTE[0], alpha=0.07)
    _style(ax)
    ax.grid(axis="x", visible=False)
    ax.yaxis.set_major_formatter(_format_axe(format_))
    pas = max(1, len(etiquettes) // 10)
    ax.set_xticks(xs[::pas])
    ax.set_xticklabels(etiquettes[::pas], rotation=35 if len(etiquettes) > 8 else 0, ha="right" if len(etiquettes) > 8 else "center")
    if pts:
        x, v = pts[-1]
        ax.annotate(_format_axe(format_)(v), (x, v), textcoords="offset points", xytext=(4, 6), fontsize=9, color=ENCRE)
    if titre:
        ax.set_title(titre, loc="left", fontsize=11, color=ENCRE, fontweight="bold")
    return _png(fig)


def barres(categories: list[str], valeurs: list[float | None], titre: str = "", format_: str = "nombre") -> bytes:
    """Classement : barres horizontales triées (le plus grand en haut), valeur au bout de chaque barre."""
    paires = [(str(c), v or 0.0) for c, v in zip(categories, valeurs)][:15]
    hauteur = max(2.2, 0.38 * len(paires) + 0.8)
    fig, ax = plt.subplots(figsize=(8, hauteur))
    noms = [c if len(c) <= 34 else c[:32] + "…" for c, _ in paires][::-1]
    vals = [v for _, v in paires][::-1]
    couleurs = [PALETTE[0] if v >= 0 else PALETTE[7] for v in vals]
    ax.barh(noms, vals, color=couleurs, height=0.62)
    _style(ax)
    ax.grid(axis="y", visible=False)
    ax.xaxis.set_major_formatter(_format_axe(format_))
    etendue = (max(vals + [0]) - min(vals + [0])) or 1
    for i, v in enumerate(vals):
        ax.text(v + (0.01 * etendue if v >= 0 else -0.01 * etendue), i, _format_axe(format_)(v),
                va="center", ha="left" if v >= 0 else "right", fontsize=8.5, color=ENCRE)
    ax.set_xlim(min(vals + [0]) - (0.18 * etendue if min(vals) < 0 else 0), max(vals + [0]) + 0.18 * etendue)
    ax.tick_params(axis="y", labelsize=9, labelcolor=ENCRE)
    if titre:
        ax.set_title(titre, loc="left", fontsize=11, color=ENCRE, fontweight="bold")
    return _png(fig)


def depuis_plotly(fig_json) -> bytes | None:
    """Image d'un graphique Plotly de l'agent (barres, lignes/aires, nuages, camemberts). None si non convertible."""
    try:
        fig = json.loads(fig_json) if isinstance(fig_json, str) else fig_json
        traces = fig.get("data") or []
        layout = fig.get("layout") or {}
        titre = layout.get("title", {}).get("text") if isinstance(layout.get("title"), dict) else layout.get("title")
        if not traces:
            return None
        if traces[0].get("type") == "pie":
            t = traces[0]
            f, ax = plt.subplots(figsize=(6.5, 4))
            ax.pie(_valeurs(t.get("values")), labels=_liste(t.get("labels")), colors=PALETTE, startangle=90,
                   wedgeprops={"width": 0.45, "edgecolor": "white", "linewidth": 2}, autopct="%1.0f %%",
                   pctdistance=0.78, textprops={"fontsize": 8.5, "color": ENCRE})
            ax.axis("equal")
            if titre:
                ax.set_title(titre, loc="left", fontsize=11, color=ENCRE, fontweight="bold")
            return _png(f)
        f, ax = plt.subplots(figsize=(8, 3.8))
        horizontal = any(t.get("orientation") == "h" for t in traces)
        n = len(traces)
        barres_t = [t for t in traces if t.get("type") == "bar"]
        empile = layout.get("barmode") == "stack"            # « relative » (défaut Plotly) : côte à côte, comme dans l'appli
        groupe = len(barres_t) > 1 and not empile               # barres côte à côte (ex. 2025 / 2026)
        cats = list(dict.fromkeys(str(v) for t in barres_t for v in _liste(t.get("y" if horizontal else "x"))))
        pos = {c: k for k, c in enumerate(cats)}
        larg = 0.8 / max(1, len(barres_t)) if groupe else 0.62
        cumul: dict[str, float] = {}
        for i, t in enumerate(traces):
            x, y = _liste(t.get("x")), _liste(t.get("y"))
            couleur = PALETTE[i % len(PALETTE)]
            nom = t.get("name") or None
            if t.get("type") == "bar":
                k = barres_t.index(t)
                cs, vs = ([str(v) for v in y], _valeurs(x)) if horizontal else ([str(v) for v in x], _valeurs(y))
                decal = (k - (len(barres_t) - 1) / 2) * larg if groupe else 0
                xs_b = [(len(cats) - 1 - pos[c] if horizontal else pos[c]) + decal for c in cs]
                bas = [cumul.get(c, 0.0) for c in cs] if empile else None
                if horizontal:
                    ax.barh(xs_b, vs, color=couleur, label=nom, height=larg, left=bas)
                else:
                    ax.bar(xs_b, vs, color=couleur, label=nom, width=larg, bottom=bas)
                if empile:
                    for c, v in zip(cs, vs):
                        cumul[c] = cumul.get(c, 0.0) + v
            else:
                mode = t.get("mode") or "lines"
                xs = [str(v)[:10] for v in x]
                ligne_t = t.get("line") or {}
                if t.get("fill") == "tonexty" and i > 0:            # bande (fourchette de prévision)
                    prec = traces[i - 1]
                    ax.fill_between(xs, _valeurs(prec.get("y")), _valeurs(y), color=PALETTE[0], alpha=0.16, linewidth=0, label=nom)
                elif ligne_t.get("width") == 0:
                    continue
                elif "lines" in mode:
                    ax.plot(xs, _valeurs(y), color=PALETTE[0] if ligne_t.get("dash") else couleur, linewidth=2, label=nom,
                            linestyle=(0, (4, 3)) if ligne_t.get("dash") else "-")
                else:
                    ax.scatter(xs, _valeurs(y), color=couleur, s=14, label=nom)
        _style(ax)
        if barres_t:
            (ax.set_yticks if horizontal else ax.set_xticks)(range(len(cats)))
            (ax.set_yticklabels if horizontal else ax.set_xticklabels)(cats[::-1] if horizontal else cats)
        if horizontal:
            ax.grid(axis="y", visible=False)
        else:
            ax.grid(axis="x", visible=False)
            etiquettes = ax.get_xticklabels()
            if len(etiquettes) > 8:
                pas = max(1, len(etiquettes) // 10)
                for j, e in enumerate(etiquettes):
                    e.set_visible(j % pas == 0)
                plt.setp(ax.get_xticklabels(), rotation=35, ha="right")
        (ax.xaxis if horizontal else ax.yaxis).set_major_formatter(_format_axe("nombre"))
        if n > 1 and any(t.get("name") for t in traces):
            ax.legend(frameon=False, fontsize=8.5, loc="upper left", bbox_to_anchor=(1, 1))
        if titre:
            ax.set_title(titre, loc="left", fontsize=11, color=ENCRE, fontweight="bold")
        return _png(f)
    except Exception as e:                                     # un graphique non convertible ne bloque pas l'export
        print(f"[export] graphique non converti : {e}", flush=True)
        plt.close("all")
        return None


def _liste(v) -> list:
    """Plotly sérialise parfois les tableaux en {"dtype", "bdata"} (binaire base64)."""
    if v is None:
        return []
    if isinstance(v, dict) and "bdata" in v:
        import base64

        import numpy as np
        return np.frombuffer(base64.b64decode(v["bdata"]), dtype=np.dtype(v.get("dtype", "f8"))).tolist()
    return list(v)


def _valeurs(v) -> list[float]:
    out = []
    for x in _liste(v):
        try:
            out.append(float(x))
        except (TypeError, ValueError):
            out.append(0.0)
    return out


def prevision(hist_etiquettes: list[str], hist_valeurs: list[float], etiquettes: list[str], central: list[float],
              bas: list[float], haut: list[float], titre: str = "", format_: str = "nombre") -> bytes:
    """Prévision : historique (trait plein), prévision (pointillés), fourchette 8 chances sur 10 (bande)."""
    fig, ax = plt.subplots(figsize=(8, 3.4))
    n = len(hist_valeurs)
    xs_h = list(range(n))
    xs_p = list(range(n - 1, n + len(central)))
    ax.plot(xs_h, hist_valeurs, color=PALETTE[0], linewidth=2, label="Historique")
    ax.fill_between(xs_p, [hist_valeurs[-1], *bas], [hist_valeurs[-1], *haut], color=PALETTE[0], alpha=0.16,
                    linewidth=0, label="Fourchette (8 chances sur 10)")
    ax.plot(xs_p, [hist_valeurs[-1], *central], color=PALETTE[0], linewidth=2, linestyle=(0, (4, 3)),
            marker="o", markersize=3.5, label="Prévision")
    ax.axvline(n - 1, color=GRILLE, linewidth=1.2)
    _style(ax)
    ax.grid(axis="x", visible=False)
    ax.yaxis.set_major_formatter(_format_axe(format_))
    etiq = list(hist_etiquettes) + list(etiquettes)
    xs = list(range(len(etiq)))
    pas = max(1, len(etiq) // 10)
    ax.set_xticks(xs[::pas])
    ax.set_xticklabels(etiq[::pas], rotation=35 if len(etiq) > 8 else 0, ha="right" if len(etiq) > 8 else "center")
    ax.annotate(_format_axe(format_)(central[-1]), (xs_p[-1], central[-1]), textcoords="offset points", xytext=(4, 6),
                fontsize=9, color=ENCRE)
    ax.legend(frameon=False, fontsize=8.5, loc="lower left", bbox_to_anchor=(0, 1.0), ncol=3)
    if titre:
        ax.set_title(titre, loc="left", fontsize=11, color=ENCRE, fontweight="bold")
    return _png(fig)
