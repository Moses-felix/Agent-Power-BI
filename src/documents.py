"""Documents téléchargeables : un modèle de contenu commun, six formats au choix.

Un document = titre, sous-titre, informations de couverture et une liste de blocs :
    {"t": "titre", "niveau": 1|2|3, "texte": ...}
    {"t": "paragraphe", "texte": ...}               (markdown en ligne : **gras**, *italique*, `code`)
    {"t": "liste", "items": [...], "ordonnee": bool}
    {"t": "tableau", "colonnes": [...], "lignes": [[...]], "titre": ...}
    {"t": "image", "png": bytes, "legende": ..., "donnees": {"colonnes", "lignes"} | None}
    {"t": "kpis", "tuiles": [{"libelle", "valeur", "delta", "sens", "detail"}]}
    {"t": "encadre", "titre": ..., "items": [...]}  (« Lecture », « Principales conclusions »)
    {"t": "code", "texte": ...}
    {"t": "saut"}                                    (saut de page / nouvelle diapositive)

Formats : pdf (reportlab), docx (python-docx), pptx (python-pptx), html (autonome), md, xlsx (données).
"""
from __future__ import annotations

import base64
import html as html_mod
import io
import math
import re
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path

from markdown_it import MarkdownIt

MARQUE = "Agent Power BI"
SLOGAN = "Vos tableaux de bord, en conversation"
BLEU_NUIT, BLEU, BLEU_CLAIR, GRIS, GRIS_FOND = "#16213f", "#2563eb", "#e8f0fe", "#64748b", "#f4f7fb"
VERT, ROUGE = "#0a8a3c", "#c62828"

FORMATS = {
    "pdf": ("application/pdf", "pdf"),
    "docx": ("application/vnd.openxmlformats-officedocument.wordprocessingml.document", "docx"),
    "pptx": ("application/vnd.openxmlformats-officedocument.presentationml.presentation", "pptx"),
    "html": ("text/html; charset=utf-8", "html"),
    "md": ("text/markdown; charset=utf-8", "md"),
    "xlsx": ("application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", "xlsx"),
}


@dataclass
class Document:
    titre: str
    sous_titre: str = ""
    infos: list[tuple[str, str]] = field(default_factory=list)      # couverture : (libellé, valeur)
    blocs: list[dict] = field(default_factory=list)

    def ajouter(self, t: str, **kw) -> None:
        self.blocs.append({"t": t, **kw})


def generer(doc: Document, format_: str) -> bytes:
    rendus = {"pdf": en_pdf, "docx": en_docx, "pptx": en_pptx, "html": en_html, "md": en_md, "xlsx": en_xlsx}
    if format_ not in rendus:
        raise ValueError(f"Format inconnu : {format_}")
    r = rendus[format_](doc)
    return r.encode("utf-8") if isinstance(r, str) else r


# ============================================================================ markdown -> blocs
_md = MarkdownIt("commonmark").enable("table")


def sans_latex(t: str) -> str:
    """Formules LaTeX que l'IA écrit parfois (« \\[ \\text{Marge} = ... \\] ») -> texte lisible."""
    t = re.sub(r"\\\[\s*(.*?)\s*\\\]|\\\(\s*(.*?)\s*\\\)|\$\$\s*(.*?)\s*\$\$",
               lambda m: next(g for g in m.groups() if g is not None), t, flags=re.S)
    t = re.sub(r"\\(?:text|mathrm|textbf|mathbf)\{([^{}]*)\}", r"\1", t)
    t = re.sub(r"\\frac\{([^{}]*)\}\{([^{}]*)\}", r"\1 / \2", t)
    for a, b in ((r"\times", "×"), (r"\div", "÷"), (r"\cdot", "·"), (r"\approx", "≈"), (r"\leq", "≤"),
                 (r"\geq", "≥"), (r"\le", "≤"), (r"\ge", "≥"), (r"\%", "%"), (r"\,", " "), (r"\;", " "), (r"\!", "")):
        t = t.replace(a, b)
    return t


def depuis_markdown(texte: str) -> list[dict]:
    """Blocs d'un texte markdown (réponses de l'agent) : titres, paragraphes, listes, tableaux, code."""
    blocs, jetons, i = [], _md.parse(sans_latex(texte or "")), 0
    while i < len(jetons):
        j = jetons[i]
        if j.type == "heading_open":
            niveau = int(j.tag[1])
            blocs.append({"t": "titre", "niveau": min(3, max(2, niveau + 1)), "texte": jetons[i + 1].content})
            i += 3
        elif j.type == "paragraph_open":
            contenu = jetons[i + 1].content
            # « **Interprétation** » seul sur sa ligne -> intertitre
            m = re.fullmatch(r"\*\*(Interprétation|À retenir|Chiffres clés)\s*:?\*\*\s*:?\s*", contenu.strip(), re.I)
            blocs.append({"t": "titre", "niveau": 3, "texte": m.group(1)} if m else {"t": "paragraphe", "texte": contenu})
            i += 3
        elif j.type in ("bullet_list_open", "ordered_list_open"):
            ferme = j.type.replace("_open", "_close")
            items, profondeur, i = [], 0, i + 1
            while i < len(jetons) and not (jetons[i].type == ferme and profondeur == 0):
                if jetons[i].type in ("bullet_list_open", "ordered_list_open"):
                    profondeur += 1
                elif jetons[i].type in ("bullet_list_close", "ordered_list_close"):
                    profondeur -= 1
                elif jetons[i].type == "inline":
                    items.append(("    " * profondeur) + jetons[i].content)
                i += 1
            blocs.append({"t": "liste", "items": items, "ordonnee": j.type.startswith("ordered")})
            i += 1
        elif j.type == "table_open":
            colonnes, lignes, ligne, entete = [], [], [], True
            i += 1
            while jetons[i].type != "table_close":
                t = jetons[i]
                if t.type == "tbody_open":
                    entete = False
                elif t.type == "tr_open":
                    ligne = []
                elif t.type == "inline":
                    ligne.append(t.content)
                elif t.type == "tr_close":
                    (colonnes.extend(ligne) if entete else lignes.append(ligne))
                i += 1
            blocs.append({"t": "tableau", "colonnes": [sans_md(c) for c in colonnes],
                          "lignes": [[sans_md(c) for c in l] for l in lignes]})
            i += 1
        elif j.type in ("fence", "code_block"):
            blocs.append({"t": "code", "texte": j.content.rstrip()})
            i += 1
        elif j.type == "hr":
            i += 1
        else:
            i += 1
    return blocs


_INLINE = re.compile(r"(\*\*[^*]+\*\*|__[^_]+__|\*[^*\s][^*]*\*|`[^`]+`|\[[^\]]+\]\([^)]+\))")


def morceaux(texte: str) -> list[tuple[str, str]]:
    """Découpe le markdown en ligne : [(style, texte)] avec style dans "", "b", "i", "c"."""
    out = []
    for part in _INLINE.split(texte or ""):
        if not part:
            continue
        if part.startswith("**") or part.startswith("__"):
            out.append(("b", part[2:-2]))
        elif part.startswith("`"):
            out.append(("c", part[1:-1]))
        elif part.startswith("[") and "](" in part:
            out.append(("", part[1:part.index("](")]))
        elif part.startswith("*") and part.endswith("*") and len(part) > 2:
            out.append(("i", part[1:-1]))
        else:
            out.append(("", part))
    return out


def sans_md(texte: str) -> str:
    return "".join(t for _, t in morceaux(str(texte)))


_RE_NOMBRE = re.compile(r"^[−\-+]?\s?[\d\s  .,]+\s?(%|pts?|\$|€|k|M|Md|Bn)?(\s?\$|\s?€)?$", re.I)


def colonnes_numeriques(lignes: list[list], n: int) -> list[bool]:
    res = []
    for c in range(n):
        vals = [str(l[c]).strip() for l in lignes if c < len(l) and str(l[c]).strip() not in ("", "—")]
        res.append(bool(vals) and sum(bool(_RE_NOMBRE.match(v)) for v in vals) >= 0.8 * len(vals))
    return res


def _cellule(v) -> str:
    if v is None:
        return ""
    if isinstance(v, float):
        if math.isnan(v):
            return ""
        from src.kpi import nombre_fr
        return nombre_fr(v, 2 if abs(v) < 1000 and not v.is_integer() else 0)
    return str(v)


# ============================================================================ PDF (reportlab)
def _polices() -> tuple[str, str, str, str]:
    """DejaVu (fournie avec matplotlib) : tous les caractères français et les symboles (−, →, ≥, espaces fines)."""
    from reportlab.lib.fonts import addMapping
    from reportlab.pdfbase import pdfmetrics
    from reportlab.pdfbase.ttfonts import TTFont
    import matplotlib
    if "DV" not in pdfmetrics.getRegisteredFontNames():
        d = Path(matplotlib.get_data_path()) / "fonts" / "ttf"
        for nom, fichier in (("DV", "DejaVuSans.ttf"), ("DV-B", "DejaVuSans-Bold.ttf"),
                             ("DV-I", "DejaVuSans-Oblique.ttf"), ("DV-BI", "DejaVuSans-BoldOblique.ttf"),
                             ("DVM", "DejaVuSansMono.ttf")):
            pdfmetrics.registerFont(TTFont(nom, str(d / fichier)))
        addMapping("DV", 0, 0, "DV"); addMapping("DV", 1, 0, "DV-B")
        addMapping("DV", 0, 1, "DV-I"); addMapping("DV", 1, 1, "DV-BI")
    return "DV", "DV-B", "DV-I", "DVM"


def _rl(texte: str) -> str:
    """Markdown en ligne -> balisage reportlab (échappé)."""
    out = []
    for style, t in morceaux(str(texte)):
        t = html_mod.escape(t, quote=False)
        out.append({"b": f"<b>{t}</b>", "i": f"<i>{t}</i>", "c": f"<font face='DVM' size='8.5'>{t}</font>"}.get(style, t))
    return "".join(out)


def en_pdf(doc: Document) -> bytes:
    from reportlab.lib import colors
    from reportlab.lib.enums import TA_RIGHT
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import ParagraphStyle
    from reportlab.lib.units import cm
    from reportlab.platypus import (Image, KeepTogether, PageBreak, Paragraph, SimpleDocTemplate, Spacer, Table,
                                    TableStyle, XPreformatted)

    police, gras, ital, mono = _polices()
    C = colors.HexColor
    corps = ParagraphStyle("corps", fontName=police, fontSize=9.6, leading=14, textColor=C("#1e293b"), spaceAfter=5)
    # keepWithNext : un titre n'est jamais laissé seul en bas de page
    st = {
        1: ParagraphStyle("h1", parent=corps, fontName=gras, fontSize=19, leading=24, textColor=C(BLEU_NUIT), spaceBefore=6, spaceAfter=10, keepWithNext=1),
        2: ParagraphStyle("h2", parent=corps, fontName=gras, fontSize=13.5, leading=18, textColor=C(BLEU_NUIT), spaceBefore=10, spaceAfter=6, keepWithNext=1),
        3: ParagraphStyle("h3", parent=corps, fontName=gras, fontSize=10.5, leading=14, textColor=C(BLEU), spaceBefore=6, spaceAfter=4, keepWithNext=1),
    }
    petit = ParagraphStyle("petit", parent=corps, fontSize=8, leading=10.5, textColor=C(GRIS), spaceAfter=0)
    cell = ParagraphStyle("cell", parent=corps, fontSize=8.4, leading=11, spaceAfter=0)
    cell_d = ParagraphStyle("celld", parent=cell, alignment=TA_RIGHT)
    cell_h = ParagraphStyle("cellh", parent=cell, fontName=gras, textColor=colors.white)
    cell_hd = ParagraphStyle("cellhd", parent=cell_h, alignment=TA_RIGHT)
    largeur = A4[0] - 4 * cm

    def tableau(colonnes, lignes):
        n = len(colonnes)
        num = colonnes_numeriques(lignes, n)
        tailles = [max([len(str(colonnes[c]))] + [len(_cellule(l[c])) for l in lignes[:50] if c < len(l)]) for c in range(n)]
        tailles = [min(max(t, 12 if num[c] else 6), 45) for c, t in enumerate(tailles)]
        larg = [largeur * t / sum(tailles) for t in tailles]
        data = [[Paragraph(_rl(c), cell_hd if num[i] else cell_h) for i, c in enumerate(colonnes)]]
        for l in lignes:
            data.append([Paragraph(_rl(_cellule(l[i]) if i < len(l) else ""), cell_d if num[i] else cell) for i in range(n)])
        t = Table(data, colWidths=larg, repeatRows=1)
        style = [("BACKGROUND", (0, 0), (-1, 0), C(BLEU_NUIT)), ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                 ("LINEBELOW", (0, 1), (-1, -1), 0.4, C("#e2e8f0")), ("TOPPADDING", (0, 0), (-1, -1), 4),
                 ("BOTTOMPADDING", (0, 0), (-1, -1), 4)]
        style += [("BACKGROUND", (0, r), (-1, r), C(GRIS_FOND)) for r in range(2, len(data), 2)]
        t.setStyle(TableStyle(style))
        return t

    histoire = []
    for b in doc.blocs:
        t = b["t"]
        if t == "titre":
            histoire.append(Paragraph(_rl(b["texte"]), st[b.get("niveau", 2)]))
        elif t == "paragraphe":
            histoire.append(Paragraph(_rl(b["texte"]), corps))
        elif t == "liste":
            for k, it in enumerate(b["items"], 1):
                retrait = (len(it) - len(it.lstrip(" "))) // 4
                puce = f"{k}." if b.get("ordonnee") and not retrait else "•"
                histoire.append(Paragraph(_rl(it.strip()), ParagraphStyle("li", parent=corps, leftIndent=14 + 12 * retrait,
                                                                           bulletIndent=2 + 12 * retrait, spaceAfter=2),
                                          bulletText=puce))
            histoire.append(Spacer(1, 4))
        elif t == "tableau":
            if b.get("titre"):
                histoire.append(Paragraph(_rl(b["titre"]), st[3]))
            histoire.append(tableau(b["colonnes"], b["lignes"]))
            if b.get("note"):
                histoire.append(Paragraph(_rl(b["note"]), petit))
            histoire.append(Spacer(1, 8))
        elif t == "image":
            img = Image(io.BytesIO(b["png"]))
            ratio = img.imageHeight / img.imageWidth
            l = min(largeur, 16.5 * cm)
            img.drawWidth, img.drawHeight = l, l * ratio
            bloc = [img]
            if b.get("legende"):
                bloc.append(Paragraph(_rl(b["legende"]), petit))
            histoire.append(KeepTogether(bloc + [Spacer(1, 6)]))
        elif t == "kpis":
            tuiles = b["tuiles"]
            par_ligne = 4 if len(tuiles) != 3 else 3
            cases = []
            for k in tuiles:
                couleur = VERT if k.get("sens") == "hausse" else ROUGE if k.get("sens") == "baisse" else GRIS
                txt = (f"<font size='7.5' color='{GRIS}'>{_rl(k['libelle'])}</font><br/>"
                       f"<font name='{gras}' size='13.5'>{_rl(k['valeur'])}</font>")
                if k.get("delta"):
                    txt += f"<br/><font size='8' color='{couleur}'>{_rl(k['delta'])}</font>"
                if k.get("detail"):
                    txt += f" <font size='7.5' color='{GRIS}'>{_rl(k['detail'])}</font>"
                cases.append(Paragraph(txt, ParagraphStyle("kpi", parent=corps, leading=15, spaceAfter=0)))
            lignes = [cases[i:i + par_ligne] for i in range(0, len(cases), par_ligne)]
            lignes[-1] += [""] * (par_ligne - len(lignes[-1]))
            tk = Table(lignes, colWidths=[largeur / par_ligne] * par_ligne)
            tk.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, -1), C(GRIS_FOND)), ("GRID", (0, 0), (-1, -1), 3, colors.white),
                                    ("VALIGN", (0, 0), (-1, -1), "TOP"), ("TOPPADDING", (0, 0), (-1, -1), 7),
                                    ("BOTTOMPADDING", (0, 0), (-1, -1), 8), ("LEFTPADDING", (0, 0), (-1, -1), 8)]))
            histoire += [tk, Spacer(1, 8)]
        elif t == "encadre":
            contenu = [Paragraph(f"<font name='{gras}' color='{BLEU}'><i>{_rl(b.get('titre', 'Lecture'))}</i></font>",
                                 ParagraphStyle("et", parent=corps, fontSize=10.5, spaceAfter=4))]
            contenu += [Paragraph(_rl(x), ParagraphStyle("ei", parent=corps, leftIndent=10, bulletIndent=0, spaceAfter=3),
                                  bulletText="•") for x in b["items"]]
            te = Table([[contenu]], colWidths=[largeur])
            te.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, -1), C(BLEU_CLAIR)), ("LINEBEFORE", (0, 0), (0, -1), 3, C(BLEU)),
                                    ("LEFTPADDING", (0, 0), (-1, -1), 12), ("TOPPADDING", (0, 0), (-1, -1), 8),
                                    ("BOTTOMPADDING", (0, 0), (-1, -1), 8)]))
            histoire += [te, Spacer(1, 10)]
        elif t == "code":
            histoire.append(XPreformatted(html_mod.escape(b["texte"]), ParagraphStyle(
                "code", parent=corps, fontName=mono, fontSize=7.6, leading=9.6, backColor=C(GRIS_FOND),
                borderPadding=6, leftIndent=6, rightIndent=6, spaceBefore=4, spaceAfter=10)))
        elif t == "saut":
            histoire.append(PageBreak())

    def couverture(c, _d):
        l, h = A4
        c.saveState()
        c.setFillColor(C(BLEU_NUIT)); c.rect(0, h * 0.58, l, h * 0.42, stroke=0, fill=1)
        c.setFillColor(C(BLEU)); c.roundRect(2 * cm, h - 4.4 * cm, 1.8 * cm, 1.8 * cm, 8, stroke=0, fill=1)
        c.setStrokeColor(colors.white); c.setLineWidth(3.2); c.setLineCap(1)
        for i, hh in enumerate((0.6, 1.0, 0.45)):
            x = 2.45 * cm + i * 0.45 * cm
            c.line(x, h - 3.95 * cm, x, h - 3.95 * cm + hh * cm)
        c.setFillColor(colors.white); c.setFont(gras, 19); c.drawString(4.3 * cm, h - 3.3 * cm, MARQUE)
        c.setFillColor(C("#7dd3fc")); c.setFont(ital, 10); c.drawString(4.3 * cm, h - 3.95 * cm, SLOGAN)
        c.setFillColor(colors.white); c.setFont(gras, 25)
        y = h - 8.6 * cm
        for ligne_t in _couper(doc.titre, gras, 25, l - 4.2 * cm):
            c.drawString(2.1 * cm, y, ligne_t); y -= 1.05 * cm
        c.setFillColor(C("#93c5fd")); c.setFont(police, 13)
        for ligne_t in _couper(doc.sous_titre, police, 13, l - 4.2 * cm)[:3]:
            c.drawString(2.1 * cm, y - 0.2 * cm, ligne_t); y -= 0.65 * cm
        y = h * 0.58 - 2.2 * cm
        for k, v in doc.infos:
            c.setFillColor(C(GRIS)); c.setFont(police, 9.5); c.drawString(2.1 * cm, y, k)
            c.setFillColor(C("#1e293b")); c.setFont(gras, 9.5); c.drawString(7.4 * cm, y, _couper(v, gras, 9.5, l - 9.6 * cm)[0])
            c.setStrokeColor(C("#e2e8f0")); c.setLineWidth(0.6); c.line(2 * cm, y - 0.32 * cm, l - 2 * cm, y - 0.32 * cm)
            y -= 0.95 * cm
        c.setFillColor(C(BLEU)); c.rect(0, 0, l, 1.1 * cm, stroke=0, fill=1)
        c.restoreState()

    def page(c, d):
        l, h = A4
        c.saveState()
        c.setFont(police, 7.5); c.setFillColor(C(GRIS))
        c.drawString(2 * cm, h - 1.25 * cm, f"{MARQUE} · {doc.titre[:90]}")
        c.setStrokeColor(C(BLEU)); c.setLineWidth(1.4); c.line(2 * cm, h - 1.45 * cm, l - 2 * cm, h - 1.45 * cm)
        c.drawString(2 * cm, 1.2 * cm, f"{MARQUE} — {SLOGAN}")
        c.drawRightString(l - 2 * cm, 1.2 * cm, f"Page {d.page}")
        c.restoreState()

    sortie = io.BytesIO()
    pdf = SimpleDocTemplate(sortie, pagesize=A4, leftMargin=2 * cm, rightMargin=2 * cm, topMargin=2.1 * cm,
                            bottomMargin=2 * cm, title=doc.titre, author=MARQUE)
    pdf.build([PageBreak()] + histoire, onFirstPage=couverture, onLaterPages=page)
    return sortie.getvalue()


def _couper(texte: str, police: str, taille: float, largeur: float) -> list[str]:
    from reportlab.pdfbase.pdfmetrics import stringWidth
    lignes, courante = [], ""
    for mot in str(texte or "").split():
        essai = f"{courante} {mot}".strip()
        if stringWidth(essai, police, taille) <= largeur or not courante:
            courante = essai
        else:
            lignes.append(courante); courante = mot
    if courante:
        lignes.append(courante)
    return lignes or [""]


# ============================================================================ Word (python-docx)
def en_docx(doc: Document) -> bytes:
    from docx import Document as Docx
    from docx.enum.table import WD_TABLE_ALIGNMENT
    from docx.enum.text import WD_ALIGN_PARAGRAPH, WD_BREAK
    from docx.oxml import OxmlElement
    from docx.oxml.ns import qn
    from docx.shared import Cm, Pt, RGBColor

    rgb = lambda h: RGBColor.from_string(h.lstrip("#").upper())
    d = Docx()
    sec = d.sections[0]
    sec.left_margin = sec.right_margin = Cm(2)
    normal = d.styles["Normal"]
    normal.font.name = "Calibri"; normal.font.size = Pt(10.5)
    for niveau, taille, couleur in ((1, 20, BLEU_NUIT), (2, 14, BLEU_NUIT), (3, 11.5, BLEU)):
        s = d.styles[f"Heading {niveau}"]
        s.font.name = "Calibri"; s.font.size = Pt(taille); s.font.color.rgb = rgb(couleur); s.font.bold = True

    def ombrer(cellule, couleur):
        tc = cellule._tc.get_or_add_tcPr()
        shd = OxmlElement("w:shd"); shd.set(qn("w:val"), "clear"); shd.set(qn("w:color"), "auto"); shd.set(qn("w:fill"), couleur.lstrip("#"))
        tc.append(shd)

    def runs(par, texte, taille=None, couleur=None, gras=False):
        for style, t in morceaux(str(texte)):
            r = par.add_run(t)
            r.bold = gras or style == "b"
            r.italic = style == "i"
            if style == "c":
                r.font.name = "Consolas"
            if taille:
                r.font.size = Pt(taille)
            if couleur:
                r.font.color.rgb = rgb(couleur)

    def sans_bordures(table):
        tbl = table._tbl.tblPr
        b = OxmlElement("w:tblBorders")
        for cote in ("top", "left", "bottom", "right", "insideH", "insideV"):
            e = OxmlElement(f"w:{cote}"); e.set(qn("w:val"), "single"); e.set(qn("w:sz"), "12"); e.set(qn("w:color"), "FFFFFF")
            b.append(e)
        tbl.append(b)

    # couverture
    p = d.add_paragraph(); runs(p, MARQUE, 12, BLEU, True)
    p = d.add_paragraph(); runs(p, SLOGAN, 9.5, GRIS)
    for _ in range(5):
        d.add_paragraph()
    p = d.add_paragraph(); runs(p, doc.titre, 26, BLEU_NUIT, True)
    if doc.sous_titre:
        p = d.add_paragraph(); runs(p, doc.sous_titre, 13, BLEU)
    d.add_paragraph()
    if doc.infos:
        t = d.add_table(rows=0, cols=2)
        for k, v in doc.infos:
            c = t.add_row().cells
            c[0].text = ""; runs(c[0].paragraphs[0], k, 9.5, GRIS)
            c[1].text = ""; runs(c[1].paragraphs[0], v, 9.5, "#1e293b", True)
    d.add_paragraph().add_run().add_break(WD_BREAK.PAGE)

    # en-tête et pied de page (numéro de page)
    sec.header.paragraphs[0].text = ""
    runs(sec.header.paragraphs[0], f"{MARQUE} · {doc.titre[:90]}", 8, GRIS)
    pied = sec.footer.paragraphs[0]
    runs(pied, f"{MARQUE} — page ", 8, GRIS)
    r = pied.add_run()
    for nom, txt in (("begin", None), (None, "PAGE"), ("end", None)):
        if nom:
            e = OxmlElement("w:fldChar"); e.set(qn("w:fldCharType"), nom); r._r.append(e)
        else:
            e = OxmlElement("w:instrText"); e.set(qn("xml:space"), "preserve"); e.text = txt; r._r.append(e)
    r.font.size = Pt(8)

    for b in doc.blocs:
        t = b["t"]
        if t == "titre":
            h = d.add_heading(level=b.get("niveau", 2)); runs(h, b["texte"])
        elif t == "paragraphe":
            runs(d.add_paragraph(), b["texte"])
        elif t == "liste":
            for it in b["items"]:
                retrait = (len(it) - len(it.lstrip(" "))) // 4
                style = ("List Number" if b.get("ordonnee") else "List Bullet") + (" 2" if retrait else "")
                runs(d.add_paragraph(style=style), it.strip())
        elif t == "tableau":
            if b.get("titre"):
                h = d.add_heading(level=3); runs(h, b["titre"])
            cols, lignes = b["colonnes"], b["lignes"]
            num = colonnes_numeriques(lignes, len(cols))
            tab = d.add_table(rows=1, cols=len(cols))
            tab.alignment = WD_TABLE_ALIGNMENT.CENTER
            for i, c in enumerate(cols):
                cel = tab.rows[0].cells[i]; ombrer(cel, BLEU_NUIT); cel.text = ""
                runs(cel.paragraphs[0], c, 9, "#FFFFFF", True)
                if num[i]:
                    cel.paragraphs[0].alignment = WD_ALIGN_PARAGRAPH.RIGHT
            for k, l in enumerate(lignes):
                cells = tab.add_row().cells
                for i in range(len(cols)):
                    cells[i].text = ""
                    runs(cells[i].paragraphs[0], _cellule(l[i]) if i < len(l) else "", 9)
                    if num[i]:
                        cells[i].paragraphs[0].alignment = WD_ALIGN_PARAGRAPH.RIGHT
                    if k % 2:
                        ombrer(cells[i], GRIS_FOND)
            if b.get("note"):
                p = d.add_paragraph(); runs(p, b["note"], 8, GRIS)
            d.add_paragraph()
        elif t == "image":
            d.add_picture(io.BytesIO(b["png"]), width=Cm(16))
            if b.get("legende"):
                p = d.add_paragraph(); runs(p, b["legende"], 8.5, GRIS)
        elif t == "kpis":
            tuiles = b["tuiles"]
            par_ligne = 4 if len(tuiles) != 3 else 3
            tab = d.add_table(rows=0, cols=par_ligne)
            sans_bordures(tab)
            for i in range(0, len(tuiles), par_ligne):
                cells = tab.add_row().cells
                for j, k in enumerate(tuiles[i:i + par_ligne]):
                    c = cells[j]; ombrer(c, GRIS_FOND); c.text = ""
                    runs(c.paragraphs[0], k["libelle"], 8, GRIS)
                    runs(c.add_paragraph(), k["valeur"], 14, BLEU_NUIT, True)
                    if k.get("delta") or k.get("detail"):
                        p = c.add_paragraph()
                        if k.get("delta"):
                            runs(p, k["delta"] + " ", 8.5, VERT if k.get("sens") == "hausse" else ROUGE if k.get("sens") == "baisse" else GRIS)
                        if k.get("detail"):
                            runs(p, k["detail"], 8, GRIS)
            d.add_paragraph()
        elif t == "encadre":
            tab = d.add_table(rows=1, cols=1)
            c = tab.rows[0].cells[0]; ombrer(c, BLEU_CLAIR); c.text = ""
            runs(c.paragraphs[0], b.get("titre", "Lecture"), 10.5, BLEU, True)
            for x in b["items"]:
                runs(c.add_paragraph(), "• " + x, 9.5)
            d.add_paragraph()
        elif t == "code":
            p = d.add_paragraph()
            r = p.add_run(b["texte"]); r.font.name = "Consolas"; r.font.size = Pt(8)
        elif t == "saut":
            d.add_paragraph().add_run().add_break(WD_BREAK.PAGE)
    sortie = io.BytesIO()
    d.core_properties.title = doc.titre
    d.core_properties.author = MARQUE
    d.save(sortie)
    return sortie.getvalue()


# ============================================================================ PowerPoint (python-pptx)
def en_pptx(doc: Document) -> bytes:
    from pptx import Presentation
    from pptx.dml.color import RGBColor
    from pptx.enum.shapes import MSO_SHAPE
    from pptx.enum.text import PP_ALIGN
    from pptx.util import Emu, Inches, Pt

    rgb = lambda h: RGBColor.from_string(h.lstrip("#").upper())
    prs = Presentation()
    prs.slide_width, prs.slide_height = Inches(13.333), Inches(7.5)
    vide = prs.slide_layouts[6]
    G, H_HAUT, L_UTILE, BAS = Inches(0.6), Inches(1.35), Inches(12.1), Inches(6.85)
    etat = {"slide": None, "y": 0, "titre": "", "n": 0}

    def texte(slide, x, y, l, h, contenu, taille=14, couleur="#1e293b", gras=False, align=None):
        tb = slide.shapes.add_textbox(x, y, l, h)
        tf = tb.text_frame; tf.word_wrap = True
        p = tf.paragraphs[0]
        if align:
            p.alignment = align
        for style, t in morceaux(str(contenu)):
            r = p.add_run(); r.text = t
            r.font.size = Pt(taille); r.font.bold = gras or style == "b"; r.font.italic = style == "i"
            r.font.color.rgb = rgb(couleur)
        return tb

    def rect(slide, x, y, l, h, couleur, forme=MSO_SHAPE.RECTANGLE):
        s = slide.shapes.add_shape(forme, x, y, l, h)
        s.fill.solid(); s.fill.fore_color.rgb = rgb(couleur); s.line.fill.background()
        s.shadow.inherit = False
        return s

    def nouvelle(titre: str):
        s = prs.slides.add_slide(vide)
        etat["n"] += 1
        rect(s, 0, 0, prs.slide_width, Inches(0.12), BLEU)
        texte(s, G, Inches(0.38), L_UTILE, Inches(0.8), titre, 26, BLEU_NUIT, True)
        texte(s, G, Inches(7.0), Inches(8), Inches(0.35), f"{MARQUE} · {doc.titre[:80]}", 9, GRIS)
        texte(s, Inches(11.2), Inches(7.0), Inches(1.5), Inches(0.35), str(etat["n"] + 1), 9, GRIS, align=PP_ALIGN.RIGHT)
        etat.update(slide=s, y=H_HAUT, titre=titre)
        return s

    def place(hauteur) -> object:
        if etat["slide"] is None or etat["y"] + hauteur > BAS:
            nouvelle(etat["titre"] + (" (suite)" if etat["slide"] is not None and "(suite)" not in etat["titre"] else "")
                     if etat["slide"] is not None else doc.titre)
        return etat["slide"]

    # diapositive de titre
    s = prs.slides.add_slide(vide)
    rect(s, 0, 0, prs.slide_width, prs.slide_height, BLEU_NUIT)
    rect(s, Inches(0.8), Inches(0.8), Inches(0.75), Inches(0.75), BLEU, MSO_SHAPE.ROUNDED_RECTANGLE)
    texte(s, Inches(1.75), Inches(0.78), Inches(8), Inches(0.5), MARQUE, 20, "#FFFFFF", True)
    texte(s, Inches(1.75), Inches(1.22), Inches(8), Inches(0.4), SLOGAN, 12, "#7dd3fc")
    texte(s, Inches(0.8), Inches(2.6), Inches(11.5), Inches(1.6), doc.titre, 40, "#FFFFFF", True)
    if doc.sous_titre:
        texte(s, Inches(0.8), Inches(4.15), Inches(11.5), Inches(0.9), doc.sous_titre, 18, "#93c5fd")
    y = Inches(5.3)
    for k, v in doc.infos[:4]:
        texte(s, Inches(0.8), y, Inches(3), Inches(0.35), k, 12, "#94a3b8")
        texte(s, Inches(3.8), y, Inches(8), Inches(0.35), v, 12, "#FFFFFF", True)
        y += Inches(0.4)

    blocs = list(doc.blocs)
    i = 0
    while i < len(blocs):
        b = blocs[i]; t = b["t"]
        if t == "titre":
            if b.get("niveau", 2) <= 2:
                nouvelle(sans_md(b["texte"]))
            else:
                sl = place(Inches(0.55))
                texte(sl, G, etat["y"], L_UTILE, Inches(0.45), b["texte"], 17, BLEU, True)
                etat["y"] += Inches(0.5)
        elif t == "saut":
            etat["y"] = BAS
        elif t == "paragraphe":
            n_lignes = max(1, math.ceil(len(sans_md(b["texte"])) / 125))
            h = Inches(0.3 * n_lignes + 0.15)
            sl = place(h)
            texte(sl, G, etat["y"], L_UTILE, h, b["texte"], 14)
            etat["y"] += h
        elif t in ("liste", "encadre"):
            items = b["items"]
            h = Inches(0.36 * sum(max(1, math.ceil(len(sans_md(x)) / 115)) for x in items) + (0.6 if t == "encadre" else 0.15))
            sl = place(min(h, BAS - H_HAUT))
            if t == "encadre":
                fond = rect(sl, G, etat["y"], L_UTILE, min(h, BAS - etat["y"]), BLEU_CLAIR, MSO_SHAPE.ROUNDED_RECTANGLE)
                fond.adjustments[0] = 0.06
                rect(sl, G, etat["y"], Inches(0.07), min(h, BAS - etat["y"]), BLEU)
                texte(sl, G + Inches(0.25), etat["y"] + Inches(0.08), L_UTILE, Inches(0.4), b.get("titre", "Lecture"), 15, BLEU, True)
                y0 = etat["y"] + Inches(0.5)
            else:
                y0 = etat["y"]
            tb = sl.shapes.add_textbox(G + Inches(0.25), y0, L_UTILE - Inches(0.5), h)
            tf = tb.text_frame; tf.word_wrap = True
            for k, it in enumerate(items):
                p = tf.paragraphs[0] if k == 0 else tf.add_paragraph()
                puce = f"{k + 1}. " if b.get("ordonnee") else "• "
                for style, tx in [("", puce)] + morceaux(it.strip()):
                    r = p.add_run(); r.text = tx; r.font.size = Pt(14 if t == "liste" else 13)
                    r.font.bold = style == "b"; r.font.color.rgb = rgb("#1e293b")
                p.space_after = Pt(5)
            etat["y"] += h + Inches(0.1)
        elif t == "kpis":
            tuiles = b["tuiles"]
            par_ligne = min(4, len(tuiles)) or 1
            for k0 in range(0, len(tuiles), par_ligne):
                sl = place(Inches(1.45))
                l_case = (L_UTILE - Inches(0.2) * (par_ligne - 1)) / par_ligne
                for j, k in enumerate(tuiles[k0:k0 + par_ligne]):
                    x = G + (l_case + Inches(0.2)) * j
                    fond = rect(sl, x, etat["y"], l_case, Inches(1.3), GRIS_FOND, MSO_SHAPE.ROUNDED_RECTANGLE)
                    fond.adjustments[0] = 0.08
                    texte(sl, x + Inches(0.15), etat["y"] + Inches(0.08), l_case - Inches(0.3), Inches(0.35), k["libelle"], 11, GRIS)
                    texte(sl, x + Inches(0.15), etat["y"] + Inches(0.38), l_case - Inches(0.3), Inches(0.5), k["valeur"], 22, BLEU_NUIT, True)
                    bas = " ".join(x_ for x_ in (k.get("delta"), k.get("detail")) if x_)
                    if bas:
                        couleur = VERT if k.get("sens") == "hausse" else ROUGE if k.get("sens") == "baisse" else GRIS
                        texte(sl, x + Inches(0.15), etat["y"] + Inches(0.88), l_case - Inches(0.3), Inches(0.35), bas, 10, couleur)
                etat["y"] += Inches(1.45)
        elif t == "image":
            # image + encadré « Lecture » qui suit : côte à côte sur la même diapositive
            lecture = blocs[i + 1] if i + 1 < len(blocs) and blocs[i + 1]["t"] == "encadre" else None
            from PIL import Image as PILImage
            w, h_px = PILImage.open(io.BytesIO(b["png"])).size
            sl = place(Inches(2.5))
            dispo = BAS - etat["y"]
            larg = Inches(7.6) if lecture else L_UTILE
            haut = min(dispo, int(larg * h_px / w))
            larg = int(haut * w / h_px)
            sl.shapes.add_picture(io.BytesIO(b["png"]), G, etat["y"], larg, haut)
            if lecture:
                x = G + Inches(7.85)
                lx = L_UTILE - Inches(7.85)
                fond = rect(sl, x, etat["y"], lx, haut, BLEU_CLAIR, MSO_SHAPE.ROUNDED_RECTANGLE)
                fond.adjustments[0] = 0.05
                texte(sl, x + Inches(0.2), etat["y"] + Inches(0.1), lx - Inches(0.4), Inches(0.4), lecture.get("titre", "Lecture"), 14, BLEU, True)
                tb = sl.shapes.add_textbox(x + Inches(0.2), etat["y"] + Inches(0.55), lx - Inches(0.4), haut - Inches(0.6))
                tf = tb.text_frame; tf.word_wrap = True
                for k, it in enumerate(lecture["items"]):
                    p = tf.paragraphs[0] if k == 0 else tf.add_paragraph()
                    for style, tx in [("", "• ")] + morceaux(it):
                        r = p.add_run(); r.text = tx; r.font.size = Pt(11.5); r.font.bold = style == "b"
                        r.font.color.rgb = rgb("#1e293b")
                    p.space_after = Pt(6)
                i += 1
            etat["y"] += haut + Inches(0.15)
        elif t == "tableau":
            cols, lignes = b["colonnes"], b["lignes"]
            num = colonnes_numeriques(lignes, len(cols))
            for k0 in range(0, max(1, len(lignes)), 12):
                morceau = lignes[k0:k0 + 12]
                h = Inches(0.36 * (len(morceau) + 1))
                sl = place(h + Inches(0.2))
                forme = sl.shapes.add_table(len(morceau) + 1, len(cols), G, etat["y"], L_UTILE, h)
                tab = forme.table
                for c, nom in enumerate(cols):
                    cel = tab.cell(0, c); cel.text = sans_md(nom)
                    cel.fill.solid(); cel.fill.fore_color.rgb = rgb(BLEU_NUIT)
                    p = cel.text_frame.paragraphs[0]; p.runs[0].font.size = Pt(11); p.runs[0].font.bold = True
                    p.runs[0].font.color.rgb = rgb("#FFFFFF")
                    if num[c]:
                        p.alignment = PP_ALIGN.RIGHT
                for r_i, l in enumerate(morceau, 1):
                    for c in range(len(cols)):
                        cel = tab.cell(r_i, c); cel.text = _cellule(l[c]) if c < len(l) else ""
                        cel.fill.solid(); cel.fill.fore_color.rgb = rgb(GRIS_FOND if r_i % 2 == 0 else "#FFFFFF")
                        p = cel.text_frame.paragraphs[0]
                        if p.runs:
                            p.runs[0].font.size = Pt(10.5); p.runs[0].font.color.rgb = rgb("#1e293b")
                        if num[c]:
                            p.alignment = PP_ALIGN.RIGHT
                etat["y"] += h + Inches(0.2)
        elif t == "code":
            h = Inches(min(4.5, 0.22 * (b["texte"].count("\n") + 1) + 0.3))
            sl = place(h)
            fond = rect(sl, G, etat["y"], L_UTILE, h, GRIS_FOND)
            tb = texte(sl, G + Inches(0.15), etat["y"] + Inches(0.08), L_UTILE - Inches(0.3), h, "", 9)
            r = tb.text_frame.paragraphs[0].add_run(); r.text = b["texte"][:1500]; r.font.size = Pt(9); r.font.name = "Consolas"
            etat["y"] += h + Inches(0.15)
        i += 1
    sortie = io.BytesIO()
    prs.core_properties.title = doc.titre
    prs.save(sortie)
    return sortie.getvalue()


# ============================================================================ HTML autonome (thème clair, imprimable)
def _html_inline(texte: str) -> str:
    out = []
    for style, t in morceaux(str(texte)):
        t = html_mod.escape(t)
        out.append({"b": f"<strong>{t}</strong>", "i": f"<em>{t}</em>", "c": f"<code>{t}</code>"}.get(style, t))
    return "".join(out)


def en_html(doc: Document) -> str:
    h = []
    for b in doc.blocs:
        t = b["t"]
        if t == "titre":
            n = b.get("niveau", 2)
            h.append(f"<h{n}>{_html_inline(b['texte'])}</h{n}>")
        elif t == "paragraphe":
            h.append(f"<p>{_html_inline(b['texte'])}</p>")
        elif t == "liste":
            tag = "ol" if b.get("ordonnee") else "ul"
            h.append(f"<{tag}>" + "".join(f"<li>{_html_inline(x.strip())}</li>" for x in b["items"]) + f"</{tag}>")
        elif t == "tableau":
            num = colonnes_numeriques(b["lignes"], len(b["colonnes"]))
            cls = lambda i: ' class="num"' if num[i] else ""
            h.append((f"<h3>{_html_inline(b['titre'])}</h3>" if b.get("titre") else "")
                     + "<div class='tab'><table><thead><tr>" + "".join(f"<th{cls(i)}>{_html_inline(c)}</th>" for i, c in enumerate(b["colonnes"]))
                     + "</tr></thead><tbody>" + "".join("<tr>" + "".join(f"<td{cls(i)}>{_html_inline(_cellule(v))}</td>" for i, v in enumerate(l)) + "</tr>"
                                                        for l in b["lignes"]) + "</tbody></table></div>"
                     + (f"<p class='note'>{_html_inline(b['note'])}</p>" if b.get("note") else ""))
        elif t == "image":
            src = "data:image/png;base64," + base64.b64encode(b["png"]).decode()
            h.append(f"<figure><img src='{src}' alt='{html_mod.escape(b.get('legende') or 'graphique')}'>"
                     + (f"<figcaption>{_html_inline(b['legende'])}</figcaption>" if b.get("legende") else "") + "</figure>")
        elif t == "kpis":
            tu = []
            for k in b["tuiles"]:
                sens = k.get("sens") or ""
                tu.append(f"<div class='kpi'><small>{_html_inline(k['libelle'])}</small><strong>{_html_inline(k['valeur'])}</strong>"
                          + (f"<span class='{sens}'>{_html_inline(k['delta'])}</span>" if k.get("delta") else "")
                          + (f"<em>{_html_inline(k['detail'])}</em>" if k.get("detail") else "") + "</div>")
            h.append("<div class='kpis'>" + "".join(tu) + "</div>")
        elif t == "encadre":
            h.append(f"<aside><h4>{_html_inline(b.get('titre', 'Lecture'))}</h4><ul>"
                     + "".join(f"<li>{_html_inline(x)}</li>" for x in b["items"]) + "</ul></aside>")
        elif t == "code":
            h.append(f"<pre>{html_mod.escape(b['texte'])}</pre>")
        elif t == "saut":
            h.append("<div class='saut'></div>")
    infos = "".join(f"<tr><th>{html_mod.escape(k)}</th><td>{html_mod.escape(v)}</td></tr>" for k, v in doc.infos)
    return f"""<!DOCTYPE html>
<html lang="fr"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>{html_mod.escape(doc.titre)}</title>
<style>
 body{{margin:0;background:#eef2f7;color:#1e293b;font:15px/1.6 "Segoe UI",system-ui,sans-serif}}
 .page{{max-width:900px;margin:0 auto;background:#fff;box-shadow:0 10px 40px rgba(15,23,42,.12)}}
 header.couv{{background:{BLEU_NUIT};color:#fff;padding:44px 56px 40px}} header .marque{{font-weight:700;font-size:17px}}
 header .slogan{{color:#7dd3fc;font-style:italic;font-size:13px;margin-bottom:46px}} header h1{{font-size:34px;line-height:1.2;margin:0 0 8px;color:#fff}}
 header .st{{color:#93c5fd;font-size:17px}} .infos{{padding:18px 56px}} .infos table{{width:100%;border-collapse:collapse}}
 .infos th{{text-align:left;color:{GRIS};font-weight:400;width:35%}} .infos th,.infos td{{padding:8px 0;border-bottom:1px solid #e2e8f0;font-size:14px}}
 main{{padding:10px 56px 50px}} h1{{color:{BLEU_NUIT};font-size:26px}} h2{{color:{BLEU_NUIT};font-size:21px;margin-top:34px;border-bottom:2px solid {BLEU};padding-bottom:4px}}
 h3{{color:{BLEU};font-size:16px;margin:22px 0 8px}} .tab{{overflow-x:auto}} table{{border-collapse:collapse;width:100%;font-size:13.5px;margin:6px 0 4px}}
 main th{{background:{BLEU_NUIT};color:#fff;text-align:left;padding:7px 10px;font-weight:600}} main td{{padding:7px 10px;border-bottom:1px solid #e2e8f0}}
 main tbody tr:nth-child(even) td{{background:{GRIS_FOND}}} .num{{text-align:right;font-variant-numeric:tabular-nums}}
 figure{{margin:12px 0}} figure img{{max-width:100%}} figcaption,.note{{color:{GRIS};font-size:12.5px}}
 .kpis{{display:grid;grid-template-columns:repeat(auto-fill,minmax(180px,1fr));gap:8px;margin:10px 0 16px}}
 .kpi{{background:{GRIS_FOND};padding:10px 12px;border-radius:8px;display:flex;flex-direction:column}} .kpi small{{color:{GRIS};font-size:12px}}
 .kpi strong{{font-size:21px;color:{BLEU_NUIT}}} .kpi span{{font-size:12.5px;color:{GRIS}}} .kpi .hausse{{color:{VERT}}} .kpi .baisse{{color:{ROUGE}}} .kpi em{{color:{GRIS};font-size:12px}}
 aside{{background:{BLEU_CLAIR};border-left:4px solid {BLEU};padding:10px 18px;margin:10px 0 18px;border-radius:0 8px 8px 0}}
 aside h4{{margin:2px 0 4px;color:{BLEU};font-style:italic}} aside ul{{margin:0;padding-left:18px}}
 pre{{background:{GRIS_FOND};padding:10px;border-radius:8px;overflow-x:auto;font-size:12px}} code{{background:{GRIS_FOND};padding:1px 5px;border-radius:4px}}
 .imprimer{{position:fixed;right:18px;top:18px;padding:9px 14px;border:0;border-radius:10px;background:{BLEU};color:#fff;font-weight:600;cursor:pointer}}
 footer{{color:{GRIS};font-size:12px;text-align:center;padding:16px}}
 @media print{{body{{background:#fff}} .page{{box-shadow:none}} .imprimer{{display:none}} .saut{{page-break-after:always}} h2,h3{{break-after:avoid}} figure,aside,.kpis{{break-inside:avoid}}}}
</style></head><body>
<button class="imprimer" onclick="window.print()">Imprimer / PDF</button>
<div class="page">
<header class="couv"><div class="marque">{MARQUE}</div><div class="slogan">{SLOGAN}</div>
<h1>{html_mod.escape(doc.titre)}</h1><div class="st">{html_mod.escape(doc.sous_titre)}</div></header>
<div class="infos"><table>{infos}</table></div>
<main>{''.join(h)}</main>
<footer>{MARQUE} — {SLOGAN} · généré le {datetime.now():%d/%m/%Y à %H:%M}</footer>
</div></body></html>"""


# ============================================================================ Markdown
def en_md(doc: Document) -> str:
    out = [f"# {doc.titre}", ""]
    if doc.sous_titre:
        out += [f"*{doc.sous_titre}*", ""]
    if doc.infos:
        out += ["| | |", "|---|---|"] + [f"| {k} | **{v}** |" for k, v in doc.infos] + [""]
    for b in doc.blocs:
        t = b["t"]
        if t == "titre":
            out += ["#" * b.get("niveau", 2) + " " + b["texte"], ""]
        elif t == "paragraphe":
            out += [b["texte"], ""]
        elif t == "liste":
            out += [(f"{k}. " if b.get("ordonnee") else "- ") + x for k, x in enumerate(b["items"], 1)] + [""]
        elif t == "tableau":
            if b.get("titre"):
                out += [f"**{b['titre']}**", ""]
            esc = lambda v: _cellule(v).replace("|", "\\|")
            out += ["| " + " | ".join(esc(c) for c in b["colonnes"]) + " |", "|" + "---|" * len(b["colonnes"])]
            out += ["| " + " | ".join(esc(v) for v in l) + " |" for l in b["lignes"]] + [""]
            if b.get("note"):
                out += [f"*{b['note']}*", ""]
        elif t == "image":
            out += [f"*[Graphique : {b.get('legende') or 'voir les versions PDF, Word ou HTML'}]*", ""]
            if b.get("donnees"):
                d = b["donnees"]
                out += ["| " + " | ".join(d["colonnes"]) + " |", "|" + "---|" * len(d["colonnes"])]
                out += ["| " + " | ".join(_cellule(v) for v in l) + " |" for l in d["lignes"][:30]] + [""]
        elif t == "kpis":
            out += ["| Indicateur | Valeur | Évolution | Détail |", "|---|---|---|---|"]
            out += [f"| {k['libelle']} | **{k['valeur']}** | {k.get('delta') or ''} | {k.get('detail') or ''} |" for k in b["tuiles"]] + [""]
        elif t == "encadre":
            out += [f"> **{b.get('titre', 'Lecture')}**", ">"] + [f"> - {x}" for x in b["items"]] + [""]
        elif t == "code":
            out += ["```sql", b["texte"], "```", ""]
        elif t == "saut":
            out += ["---", ""]
    out += ["---", f"*{MARQUE} — généré le {datetime.now():%d/%m/%Y à %H:%M}*"]
    return "\n".join(out)


# ============================================================================ Excel (données)
def en_xlsx(doc: Document) -> bytes:
    import xlsxwriter
    sortie = io.BytesIO()
    wb = xlsxwriter.Workbook(sortie, {"in_memory": True})
    f_titre = wb.add_format({"bold": True, "font_size": 16, "font_color": BLEU_NUIT})
    f_entete = wb.add_format({"bold": True, "font_color": "white", "bg_color": BLEU_NUIT, "border": 1, "border_color": "#cbd5e1"})
    f_cel = wb.add_format({"border": 1, "border_color": "#e2e8f0"})
    f_num = wb.add_format({"border": 1, "border_color": "#e2e8f0", "num_format": "# ##0.##"})
    f_gris = wb.add_format({"font_color": GRIS})
    noms: set[str] = set()

    def feuille(nom: str):
        base = re.sub(r"[\[\]:*?/\\]", " ", sans_md(nom)).strip()[:28] or "Feuille"
        n, k = base, 2
        while n.lower() in noms:
            n = f"{base[:25]} {k}"; k += 1
        noms.add(n.lower())
        return wb.add_worksheet(n)

    def ecrire(ws, ligne0, colonnes, lignes):
        for c, nom in enumerate(colonnes):
            ws.write(ligne0, c, sans_md(nom), f_entete)
        largeurs = [len(str(c)) for c in colonnes]
        for r, l in enumerate(lignes, ligne0 + 1):
            for c, v in enumerate(l):
                if isinstance(v, (int, float)) and not (isinstance(v, float) and math.isnan(v)):
                    ws.write_number(r, c, v, f_num)
                else:
                    ws.write(r, c, sans_md(_cellule(v)), f_cel)
                if c < len(largeurs):
                    largeurs[c] = max(largeurs[c], min(60, len(_cellule(v))))
        for c, l in enumerate(largeurs):
            ws.set_column(c, c, l + 3)
        if lignes:
            ws.autofilter(ligne0, 0, ligne0 + len(lignes), len(colonnes) - 1)

    ws = feuille("Synthèse")
    ws.write(0, 0, doc.titre, f_titre)
    ws.write(1, 0, doc.sous_titre, f_gris)
    r = 3
    for k, v in doc.infos:
        ws.write(r, 0, k, f_gris); ws.write(r, 1, v); r += 1
    kpis = [k for b in doc.blocs if b["t"] == "kpis" for k in b["tuiles"]]
    if kpis:
        r += 1
        ecrire(ws, r, ["Indicateur", "Valeur", "Évolution", "Détail"],
               [[k["libelle"], k["valeur"], k.get("delta") or "", k.get("detail") or ""] for k in kpis])
    ws.set_column(0, 0, 38); ws.set_column(1, 3, 22)
    titre_courant = "Tableau"
    for b in doc.blocs:
        if b["t"] == "titre":
            titre_courant = b["texte"]
        elif b["t"] == "tableau" and b["colonnes"]:
            ecrire(feuille(b.get("titre") or titre_courant), 0, b["colonnes"], b["lignes"])
        elif b["t"] == "image" and b.get("donnees"):
            d = b["donnees"]
            ecrire(feuille(b.get("legende") or titre_courant), 0, d["colonnes"], d["lignes"])
    wb.close()
    return sortie.getvalue()
