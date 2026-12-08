/* Agent Power BI — interface (JavaScript sans framework). */
"use strict";

// ---------------------------------------------------------------- icônes (tracés type « lucide »)
const ICONES = {
  plus: '<path d="M12 5v14M5 12h14"/>',
  activite: '<path d="M3 12h4l3-8 4 16 3-8h4"/>',
  recherche: '<circle cx="11" cy="11" r="7"/><path d="m20 20-3.5-3.5"/>',
  bulles: '<path d="M21 15a2 2 0 0 1-2 2H7l-4 4V5a2 2 0 0 1 2-2h14a2 2 0 0 1 2 2z"/><path d="M8 9h8M8 13h5"/>',
  corbeille: '<path d="M3 6h18M8 6V4h8v2M19 6l-1 14H6L5 6M10 11v6M14 11v6"/>',
  base: '<ellipse cx="12" cy="5" rx="8" ry="3"/><path d="M4 5v14c0 1.7 3.6 3 8 3s8-1.3 8-3V5M4 12c0 1.7 3.6 3 8 3s8-1.3 8-3"/>',
  chevron: '<path d="m6 9 6 6 6-6"/>',
  fleche: '<path d="m9 18 6-6-6-6"/>',
  menu: '<path d="M4 6h16M4 12h16M4 18h16"/>',
  envoyer: '<path d="M22 2 11 13M22 2l-7 20-4-9-9-4z"/>',
  robot: '<rect x="4" y="8" width="16" height="12" rx="3"/><path d="M12 4v4M9 13v1M15 13v1M2 13v3M22 13v3"/>',
  graphe: '<path d="M7 17V11M12 17V7M17 17v-4"/>',
  crayon: '<path d="M12 20h9M16.5 3.5a2.1 2.1 0 0 1 3 3L7 19l-4 1 1-4z"/>',
  croix: '<path d="M18 6 6 18M6 6l12 12"/>',
  outil: '<path d="M14.7 6.3a1 1 0 0 0 0 1.4l1.6 1.6a1 1 0 0 0 1.4 0l3.8-3.8a6 6 0 0 1-7.9 7.9l-6.9 6.9a2.1 2.1 0 0 1-3-3l6.9-6.9a6 6 0 0 1 7.9-7.9z"/>',
  hausse: '<path d="M12 19V5M5 12l7-7 7 7"/>',
  baisse: '<path d="M12 5v14M19 12l-7 7-7-7"/>',
  boussole: '<circle cx="12" cy="12" r="9"/><path d="m15.5 8.5-2 5-5 2 2-5z"/>',
  etincelle: '<path d="M12 3v4M12 17v4M3 12h4M17 12h4M6 6l2.5 2.5M15.5 15.5 18 18M6 18l2.5-2.5M15.5 8.5 18 6"/>',
  puce: '<rect x="6" y="6" width="12" height="12" rx="2"/><path d="M9 2v4M15 2v4M9 18v4M15 18v4M2 9h4M2 15h4M18 9h4M18 15h4"/>',
  telecharger: '<path d="M12 3v12M7 10l5 5 5-5M5 21h14"/>',
  copier: '<rect x="9" y="9" width="12" height="12" rx="2"/><path d="M5 15V5a2 2 0 0 1 2-2h8"/>',
  horloge: '<circle cx="12" cy="12" r="9"/><path d="M12 7v5l3 2"/>',
  grille: '<rect x="3" y="4" width="18" height="16" rx="2"/><path d="M3 10h18M3 15h18M9 4v16"/>',
  image: '<rect x="3" y="4" width="18" height="16" rx="2"/><circle cx="9" cy="10" r="2"/><path d="m21 16-5-5-9 9"/>',
  liste: '<path d="M10 6h11M10 12h11M10 18h11M4 6h1M4 12h1M4 18h1"/>',
  valide: '<path d="M20 6 9 17l-5-5"/>',
  etoile: '<path d="m12 3 2.8 5.7 6.2.9-4.5 4.4 1.1 6.2L12 17.3 6.4 20.2l1.1-6.2L3 9.6l6.2-.9z"/>',
  pouce_haut: '<path d="M7 11v9H4v-9zM7 11l4-8a2.5 2.5 0 0 1 2.5 2.5V9h5.2a2 2 0 0 1 2 2.3l-1.2 7A2 2 0 0 1 17.5 20H7"/>',
  pouce_bas: '<path d="M7 13V4H4v9zM7 13l4 8a2.5 2.5 0 0 0 2.5-2.5V15h5.2a2 2 0 0 0 2-2.3l-1.2-7A2 2 0 0 0 17.5 4H7"/>',
  partager: '<circle cx="18" cy="5" r="3"/><circle cx="6" cy="12" r="3"/><circle cx="18" cy="19" r="3"/><path d="m8.6 13.5 6.8 4M15.4 6.5l-6.8 4"/>',
  micro: '<rect x="9" y="3" width="6" height="11" rx="3"/><path d="M5 11a7 7 0 0 0 14 0M12 18v3"/>',
  comparer: '<path d="M7 4v16M17 4v16M3 8l4-4 4 4M13 16l4 4 4-4"/>',
  soleil: '<circle cx="12" cy="12" r="4"/><path d="M12 2v2M12 20v2M4.9 4.9l1.4 1.4M17.7 17.7l1.4 1.4M2 12h2M20 12h2M4.9 19.1l1.4-1.4M17.7 6.3l1.4-1.4"/>',
  lune: '<path d="M21 12.8A9 9 0 1 1 11.2 3a7 7 0 0 0 9.8 9.8z"/>',
  catalogue: '<rect x="3" y="3" width="7" height="7" rx="1.5"/><rect x="14" y="3" width="7" height="7" rx="1.5"/><rect x="3" y="14" width="7" height="7" rx="1.5"/><rect x="14" y="14" width="7" height="7" rx="1.5"/>',
  rapport: '<path d="M14 3H6a2 2 0 0 0-2 2v14a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V9z"/><path d="M14 3v6h6M8 17v-3M12 17v-6M16 17v-2"/>',
  cloche: '<path d="M6 8a6 6 0 0 1 12 0c0 7 3 9 3 9H3s3-2 3-9M10.3 21a1.9 1.9 0 0 0 3.4 0"/>',
  aide: '<circle cx="12" cy="12" r="9"/><path d="M9.1 9a3 3 0 0 1 5.8 1c0 2-3 3-3 3M12 17h.01"/>',
  prevision: '<path d="M3 17l5-5 4 3 4-6"/><path d="M16 9l5-4" stroke-dasharray="2.5 2.5"/><path d="M3 21h18"/>',
  baguette: '<path d="m15 4 5 5L9 20H4v-5z"/><path d="M13 6l5 5"/>',
  risque: '<path d="M12 3 2 20h20z"/><path d="M12 10v4M12 17h.01"/>',
  lien: '<path d="M10 13a5 5 0 0 0 7.5.5l3-3a5 5 0 0 0-7-7l-1.7 1.7M14 11a5 5 0 0 0-7.5-.5l-3 3a5 5 0 0 0 7 7l1.7-1.7"/>',
};
const icone = (nom) => `<svg class="ico" viewBox="0 0 24 24" aria-hidden="true">${ICONES[nom] || ""}</svg>`;

// Palette catégorielle (ordre fixe) : une couleur par tableau, et pour les séries des graphiques.
// Mêmes huit teintes, avec un pas adapté à chaque fond (validées en clair et en sombre).
const PALETTE = ["#338ced", "#e76624", "#00a888", "#d28e05", "#e24d8b", "#0aac23", "#9887ef", "#eb6263"];
const PALETTE_CLAIR = ["#257de0", "#f47230", "#00b894", "#f2a600", "#ee7fac", "#008a17", "#6a4ce2", "#ec4647"];
function themeGraphique() {
  const clair = document.documentElement.dataset.theme === "clair";
  return clair
    ? { palette: PALETTE_CLAIR, texte: "#2b2620", texte2: "#5a5246", grille: "rgba(70,55,30,0.09)", zero: "rgba(70,55,30,0.25)", bulle: "#faf6ec", fond: "#faf6ec" }
    : { palette: PALETTE, texte: "#eeebe4", texte2: "#bfb9ad", grille: "rgba(232,222,204,0.10)", zero: "rgba(232,222,204,0.28)", bulle: "#2a2926", fond: "#1b1a18" };
}

// ---------------------------------------------------------------- état
const etat = {
  infos: null,               // {tableaux, commandes, public, limite}
  conversations: [],
  courante: null,            // conversation ouverte (ou null = écran d'accueil)
  messages: [],
  enCours: false,
  suggestions: [], choix: 0,
};
const $ = (s) => document.querySelector(s);
const el = (tag, cls, html) => { const e = document.createElement(tag); if (cls) e.className = cls; if (html != null) e.innerHTML = html; return e; };
const echapper = (t) => String(t ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
const tableau = (tag) => etat.infos?.tableaux.find((t) => t.tag === tag);
const couleur = (tag) => PALETTE[Math.max(0, etat.infos?.tableaux.findIndex((t) => t.tag === tag)) % PALETTE.length];
const sigle = (tag) => tag.slice(0, 3).toUpperCase();

// identifiant anonyme du navigateur (le site public isole les conversations de chaque visiteur)
function visiteur() {
  let v = localStorage.getItem("agentpbi_visiteur");
  if (!v) {
    v = (crypto.randomUUID ? crypto.randomUUID() : Math.random().toString(36).slice(2) + Date.now().toString(36));
    localStorage.setItem("agentpbi_visiteur", v);
  }
  return v;
}

async function api(chemin, options = {}) {
  const r = await fetch(chemin, {
    ...options,
    headers: { "Content-Type": "application/json", "X-Visiteur": visiteur(), ...(options.headers || {}) },
  });
  if (!r.ok) {
    let msg = `Erreur ${r.status}`;
    try {
      const corps = await r.json();
      // 404 « Not Found » de FastAPI (sans champ erreur) : le serveur tourne avec une ancienne version du code
      msg = corps.erreur || (r.status === 404 && corps.detail === "Not Found"
        ? "Le serveur utilise une ancienne version : fermez sa fenêtre et relancez lancer.bat." : msg);
    } catch (_) { /* réponse non JSON */ }
    throw new Error(msg);
  }
  return r;
}
const apiJson = async (chemin, options) => (await api(chemin, options)).json();

function toast(texte, genre = "erreur") {
  const t = el("div", `toast toast-${genre}`, echapper(texte));
  $("#toasts").append(t);
  setTimeout(() => t.remove(), 6000);
}

// ---------------------------------------------------------------- dates
function jourRelatif(iso) {
  const d = new Date(iso), auj = new Date();
  const debut = (x) => new Date(x.getFullYear(), x.getMonth(), x.getDate());
  const ecart = Math.round((debut(auj) - debut(d)) / 86400000);
  if (ecart <= 0) return "Aujourd'hui";
  if (ecart === 1) return "Hier";
  if (ecart < 7) return "7 derniers jours";
  if (ecart < 30) return "30 derniers jours";
  return "Plus ancien";
}
function dateCourte(iso) {
  const d = new Date(iso);
  return jourRelatif(iso) === "Aujourd'hui"
    ? d.toLocaleTimeString("fr-FR", { hour: "2-digit", minute: "2-digit" })
    : d.toLocaleDateString("fr-FR", { day: "numeric", month: "short", year: "numeric" });
}
// « 05/12/2026 à 14:32 »
function dateHeure(iso) {
  if (!iso) return "";
  const d = new Date(iso);
  return `${d.toLocaleDateString("fr-FR")} à ${d.toLocaleTimeString("fr-FR", { hour: "2-digit", minute: "2-digit" })}`;
}
const heure = (iso) => (iso ? new Date(iso).toLocaleTimeString("fr-FR", { hour: "2-digit", minute: "2-digit" }) : "");
// séparateur du fil : « Aujourd'hui », « Hier », « jeudi 3 décembre 2026 »
function libelleJour(iso) {
  const d = new Date(iso), auj = new Date();
  const debut = (x) => new Date(x.getFullYear(), x.getMonth(), x.getDate());
  const ecart = Math.round((debut(auj) - debut(d)) / 86400000);
  if (ecart === 0) return "Aujourd'hui";
  if (ecart === 1) return "Hier";
  const t = d.toLocaleDateString("fr-FR", { weekday: "long", day: "numeric", month: "long", year: "numeric" });
  return t.charAt(0).toUpperCase() + t.slice(1);
}
const memeJour = (a, b) => a && b && new Date(a).toDateString() === new Date(b).toDateString();
// question à laquelle répond un message de l'assistant
function questionDe(m) {
  const i = etat.messages.indexOf(m);
  for (let j = i - 1; j >= 0; j--) if (etat.messages[j].role === "user") return etat.messages[j];
  return null;
}

// ---------------------------------------------------------------- téléchargements
function telecharger(nom, contenu, type = "text/plain;charset=utf-8") {
  const blob = contenu instanceof Blob ? contenu : new Blob([contenu], { type });
  const a = el("a");
  a.href = URL.createObjectURL(blob);
  a.download = nom;
  document.body.append(a);
  a.click();
  a.remove();
  setTimeout(() => URL.revokeObjectURL(a.href), 2000);
}
const nomFichier = (t) => sansAccents(t || "").replace(/[^a-z0-9]+/g, "-").replace(/^-+|-+$/g, "").slice(0, 50) || "export";
const horodatageFichier = (iso) => { const d = iso ? new Date(iso) : new Date(); return d.toISOString().slice(0, 16).replace(/[-:]/g, "").replace("T", "-"); };

// CSV pour Excel en français : séparateur « ; », virgule décimale, BOM UTF-8
function enCsv(colonnes, lignes) {
  const cel = (v) => {
    if (v == null) return "";
    if (typeof v === "number") return String(v).replace(".", ",");
    const s = String(v);
    return /[";\r\n]/.test(s) ? `"${s.replace(/"/g, '""')}"` : s;
  };
  return "﻿" + [colonnes, ...lignes].map((l) => l.map(cel).join(";")).join("\r\n");
}
function tableEnLignes(table) {
  return [...table.rows].map((r) => [...r.cells].map((c) => c.textContent.trim()));
}
function petitBouton(icon, texte, action, titre = "") {
  const b = el("button", "btn-mini", `${icone(icon)}<span>${echapper(texte)}</span>`);
  b.type = "button";
  if (titre) b.title = titre;
  // preventDefault : un bouton placé dans un <summary> ne doit pas ouvrir/fermer le bloc
  b.addEventListener("click", (e) => { e.preventDefault(); e.stopPropagation(); action(b); });
  return b;
}

// ================================================================ barre latérale
function rendreListe() {
  const nav = $("#liste-conversations");
  const filtre = $("#recherche").value.trim().toLowerCase();
  const convs = etat.conversations.filter((c) => !filtre
    || c.titre.toLowerCase().includes(filtre) || c.tags.some((t) => t.includes(filtre.replace("/", ""))));
  nav.innerHTML = "";
  if (!convs.length) {
    nav.append(el("div", "vide-liste", filtre ? "Aucune conversation trouvée." : "Aucune conversation pour l'instant."));
    return;
  }
  let groupe = "";
  for (const c of convs) {
    const g = jourRelatif(c.maj);
    if (g !== groupe) { nav.append(el("div", "groupe-date", g)); groupe = g; }
    const item = el("div", "conv" + (etat.courante?.id === c.id ? " active" : ""));
    item.tabIndex = 0;
    item.setAttribute("role", "button");
    item.innerHTML = `
      <span class="conv-titre" title="${echapper(c.titre)}">${echapper(c.titre)}</span>
      <span class="conv-meta">${c.tags.map((t) => `<span class="puce">/${echapper(t)}</span>`).join("")}<span>${dateCourte(c.maj)}</span></span>
      <span class="conv-actions">
        <span role="button" tabindex="0" data-action="renommer" title="Renommer">${icone("crayon")}</span>
        <span role="button" tabindex="0" data-action="supprimer" title="Supprimer">${icone("corbeille")}</span>
      </span>`;
    item.addEventListener("click", (e) => {
      const action = e.target.closest("[data-action]")?.dataset.action;
      if (action === "renommer") return renommer(c, item);
      if (action === "supprimer") return supprimer(c);
      if (!item.querySelector("input")) ouvrir(c.id);
    });
    item.addEventListener("keydown", (e) => { if (e.key === "Enter" && e.target === item) ouvrir(c.id); });
    nav.append(item);
  }
}

async function chargerConversations() {
  etat.conversations = await apiJson("/api/conversations");
  rendreListe();
}

function majConversation(c) {
  const i = etat.conversations.findIndex((x) => x.id === c.id);
  if (i >= 0) etat.conversations[i] = { ...etat.conversations[i], ...c };
  else etat.conversations.unshift(c);
  etat.conversations.sort((a, b) => b.maj.localeCompare(a.maj));
  if (etat.courante?.id === c.id) etat.courante = { ...etat.courante, ...c };
  rendreListe();
  rendreBarreHaut();
}

function renommer(c, item) {
  const titre = item.querySelector(".conv-titre");
  const champ = el("input");
  champ.value = c.titre;
  titre.replaceWith(champ);
  champ.focus(); champ.select();
  let fini = false;
  const valider = async (garder) => {
    if (fini) return; fini = true;
    if (garder && champ.value.trim() && champ.value.trim() !== c.titre) {
      try {
        const r = await apiJson(`/api/conversations/${c.id}`, { method: "PATCH", body: JSON.stringify({ titre: champ.value }) });
        majConversation(r.conversation);
        return;
      } catch (e) { toast(e.message); }
    }
    rendreListe();
  };
  champ.addEventListener("keydown", (e) => { if (e.key === "Enter") valider(true); if (e.key === "Escape") valider(false); });
  champ.addEventListener("blur", () => valider(true));
  champ.addEventListener("click", (e) => e.stopPropagation());
}

async function supprimer(c) {
  if (!confirm(`Supprimer la conversation « ${c.titre} » ?`)) return;
  try {
    await api(`/api/conversations/${c.id}`, { method: "DELETE" });
    etat.conversations = etat.conversations.filter((x) => x.id !== c.id);
    if (etat.courante?.id === c.id) fermer();
    rendreListe();
  } catch (e) { toast(e.message); }
}

async function vider() {
  if (!etat.conversations.length) return;
  if (!confirm("Supprimer toutes les conversations de l'historique ?")) return;
  try {
    await api("/api/conversations", { method: "DELETE" });
    etat.conversations = [];
    fermer();
    rendreListe();
  } catch (e) { toast(e.message); }
}

// ================================================================ conversation
async function ouvrir(cid) {
  try {
    const r = await apiJson(`/api/conversations/${cid}`);
    etat.courante = r.conversation;
    etat.messages = r.messages;
    localStorage.setItem("agentpbi_courante", cid);
    retourConversation();
    rendreTout();
    $("#lateral").classList.remove("ouvert");
    $("#saisie").focus();
  } catch (e) {
    localStorage.removeItem("agentpbi_courante");
    fermer();
  }
}

function fermer() {
  etat.courante = null;
  etat.messages = [];
  localStorage.removeItem("agentpbi_courante");
  retourConversation();
  rendreTout();
}

async function creer(tags = []) {
  const r = await apiJson("/api/conversations", { method: "POST", body: JSON.stringify({ tags }) });
  etat.courante = r.conversation;
  etat.messages = r.messages;
  localStorage.setItem("agentpbi_courante", r.conversation.id);
  majConversation(r.conversation);
  retourConversation();
  rendreTout();
}

async function definirTags(tags) {
  if (etat.enCours) return;
  try {
    if (!etat.courante) return creer(tags);
    const r = await apiJson(`/api/conversations/${etat.courante.id}`, { method: "PATCH", body: JSON.stringify({ tags }) });
    etat.messages.push(...r.messages);
    majConversation(r.conversation);
    rendreFil();
  } catch (e) { toast(e.message); }
}

function rendreTout() {
  rendreListe();
  rendreBarreHaut();
  rendreFil();
}

// ================================================================ barre du haut
function rendreBarreHaut() {
  const tags = etat.courante?.tags || [];
  const puces = $("#puces-actives");
  puces.innerHTML = tags.length ? "" : `<span class="aucune-selection">aucun — tapez / ou choisissez un tableau</span>`;
  for (const t of tags) {
    const tb = tableau(t);
    const p = el("span", "puce-active", `${echapper(tb?.nom || t)} <small>/${echapper(t)}</small>`);
    const b = el("button", "", icone("croix"));
    b.title = "Retirer ce tableau";
    b.addEventListener("click", () => definirTags(tags.filter((x) => x !== t)));
    p.append(b);
    puces.append(p);
  }
  const actif = !!(etat.courante && etat.messages.length);
  $("#btn-export").hidden = !actif;
  $("#btn-partager").hidden = !actif;
  const infos = etat.infos;
  if (infos) {
    const dates = infos.tableaux.map((t) => t.date).filter(Boolean).sort();
    const derniere = dates.length ? new Date(dates[dates.length - 1]).toLocaleDateString("fr-FR") : "";
    $("#infos-haut").textContent = `${infos.tableaux.length} tableaux de bord` + (derniere ? ` · données du ${derniere}` : "");
  }
}

function rendreMenuAjout() {
  const liste = $("#liste-ajout");
  const actifs = etat.courante?.tags || [];
  liste.innerHTML = `<div class="titre-section-liste">Ajouter un tableau à la conversation</div>`;
  for (const tb of etat.infos.tableaux) {
    const o = el("button", "option" + (actifs.includes(tb.tag) ? " deja" : ""));
    o.setAttribute("role", "menuitem");
    o.innerHTML = `<span class="pastille" style="background:${couleur(tb.tag)}">${sigle(tb.tag)}</span>
      <span class="txt"><strong>${echapper(tb.nom)}</strong><small>/${echapper(tb.tag)} · ${echapper(tb.description)}</small></span>`;
    o.addEventListener("click", () => {
      basculerMenu(false);
      if (!actifs.includes(tb.tag)) definirTags([...actifs, tb.tag]);
    });
    liste.append(o);
  }
}

function basculerMenu(ouvrir) {
  const liste = $("#liste-ajout");
  const ouvert = ouvrir ?? liste.hidden;
  if (ouvert) rendreMenuAjout();
  liste.hidden = !ouvert;
  $("#btn-ajout").setAttribute("aria-expanded", String(ouvert));
}

// ================================================================ fil de messages
// formules LaTeX que l'IA écrit parfois (« \[ \text{Marge} = ... \] ») -> texte lisible
function sansLatex(t) {
  return (t || "")
    .replace(/\\\[\s*([\s\S]*?)\s*\\\]|\\\(\s*([\s\S]*?)\s*\\\)|\$\$\s*([\s\S]*?)\s*\$\$/g, (_, a, b, c) => a ?? b ?? c)
    .replace(/\\(?:text|mathrm|textbf|mathbf)\{([^{}]*)\}/g, "$1")
    .replace(/\\frac\{([^{}]*)\}\{([^{}]*)\}/g, "$1 / $2")
    .replace(/\\times/g, "×").replace(/\\div/g, "÷").replace(/\\cdot/g, "·").replace(/\\approx/g, "≈")
    .replace(/\\leq?/g, "≤").replace(/\\geq?/g, "≥").replace(/\\%/g, "%").replace(/\\[,;!]/g, " ");
}

function md(texte) {
  texte = sansLatex(texte);
  const html = window.marked ? marked.parse(texte || "", { breaks: false, gfm: true }) : echapper(texte);
  return window.DOMPurify ? DOMPurify.sanitize(html) : html;
}

function rendreFil() {
  const fil = $("#fil");
  fil.innerHTML = "";
  const visibles = etat.messages;
  if (!visibles.length) { fil.append(rendreAccueil()); return; }
  const contenu = el("div", "contenu-fil");
  contenu.id = "contenu-fil";
  let precedent = null;
  for (const m of visibles) {
    const sep = separateur(m, precedent);
    if (sep) contenu.append(sep);
    contenu.append(rendreMessage(m));
    precedent = m;
  }
  fil.append(contenu);
  defiler();
}

// séparateur de date quand le jour change (ou en tête du fil)
function separateur(m, precedent) {
  if (!m.cree || (precedent && memeJour(precedent.cree, m.cree))) return null;
  return el("div", "separateur-jour", `<span>${echapper(libelleJour(m.cree))}</span>`);
}

function rendreAccueil() {
  const a = el("div", "accueil");
  const tags = etat.courante?.tags || [];
  a.innerHTML = `
    <div class="robot">${icone("robot")}</div>
    <h1>Bonjour ! Je suis votre assistant Power BI.</h1>
    <p>Choisissez un tableau de bord : j'affiche ses KPI du jour, puis je réponds à vos questions
       en interrogeant ses données et son modèle (mesures DAX), avec graphiques à l'appui.</p>`;
  const grille = el("div", "grille-tableaux");
  for (const tb of etat.infos?.tableaux || []) {
    const c = el("div", "carte-tableau");
    c.tabIndex = 0;
    c.setAttribute("role", "button");
    c.innerHTML = `<span class="haut"><span class="pastille" style="background:${couleur(tb.tag)}">${sigle(tb.tag)}</span>
        <code>/${echapper(tb.tag)}</code></span><strong>${echapper(tb.nom)}</strong><small>${echapper(tb.description)}</small>
        <span class="decouvrir" role="button" tabindex="0">Que demander à ce tableau ?</span>`;
    const ouvrirTableau = () => definirTags([...new Set([...tags, tb.tag])]);
    c.addEventListener("click", (e) => (e.target.closest(".decouvrir") ? ouvrirGuide(tb.tag) : ouvrirTableau()));
    c.addEventListener("keydown", (e) => { if (e.key === "Enter") (e.target.closest(".decouvrir") ? ouvrirGuide(tb.tag) : ouvrirTableau()); });
    grille.append(c);
  }
  a.append(grille);
  a.append(el("div", "question-accueil", "Ou posez directement une question :"));
  const ex = el("div", "exemples");
  for (const tb of (etat.infos?.tableaux || []).slice(0, 6)) {
    const q = tb.questions?.[0];
    if (!q) continue;
    const b = el("button", "exemple", `<span class="puce">/${echapper(tb.tag)}</span> ${echapper(q)}`);
    b.addEventListener("click", () => envoyer(`/${tb.tag} ${q}`));
    ex.append(b);
  }
  a.append(ex);
  a.append(rendreActivite());
  return a;
}

// ================================================================ activité récente (écran d'accueil)
const ICONES_ACTIVITE = { conversation: "bulles", renommage: "crayon", suppression: "corbeille", telechargement: "telecharger",
  rapport: "rapport", alerte: "cloche", favori: "etoile", avis: "valide", partage: "partager" };
const ACTIVITE_VISIBLE = 4;

function tempsRelatif(iso) {
  const d = new Date(iso), s = (Date.now() - d) / 1000;
  if (s < 60) return "à l'instant";
  if (s < 3600) return `il y a ${Math.floor(s / 60)} min`;
  if (s < 86400) return `il y a ${Math.floor(s / 3600)} h`;
  if (s < 7 * 86400) return `il y a ${Math.floor(s / 86400)} j`;
  return d.toLocaleDateString("fr-FR", { day: "numeric", month: "short", year: "numeric" });
}

function rendreActivite() {
  const bloc = el("section", "activite");
  bloc.hidden = true;                                    // affiché seulement s'il y a des événements
  const reduite = () => localStorage.getItem("agentpbi_activite_reduite") === "1";
  let tout = false;
  apiJson("/api/activite?limite=30").then((evts) => {
    if (!evts.length) return;
    bloc.hidden = false;
    const dessiner = () => {
      const r = reduite();
      bloc.classList.toggle("reduite", r);
      bloc.innerHTML = `<header><span class="pastille-activite">${icone("activite")}</span><h2>Activité récente</h2>
        <button type="button" class="btn-mini basculer" aria-expanded="${!r}">${r ? "Afficher" : "Réduire"}${icone("chevron")}</button></header>`;
      bloc.querySelector(".basculer").addEventListener("click", () => {
        localStorage.setItem("agentpbi_activite_reduite", r ? "0" : "1"); dessiner();
      });
      if (r) return;
      const liste = el("ul", "liste-activite");
      for (const e of tout ? evts : evts.slice(0, ACTIVITE_VISIBLE)) {
        const li = el("li", "item-activite" + (e.conversation_id ? " lien" : ""),
          `<span class="ico-activite">${icone(ICONES_ACTIVITE[e.genre] || "activite")}</span>
           <span class="texte-activite"><strong>${echapper(e.titre)}</strong>${e.detail ? `<small>${echapper(e.detail)}</small>` : ""}
           <time datetime="${echapper(e.cree)}" title="${echapper(new Date(e.cree).toLocaleString("fr-FR"))}">${tempsRelatif(e.cree)}</time></span>`);
        if (e.conversation_id) {
          li.tabIndex = 0; li.setAttribute("role", "button"); li.title = "Ouvrir la conversation";
          li.addEventListener("click", () => ouvrir(e.conversation_id));
          li.addEventListener("keydown", (k) => { if (k.key === "Enter") ouvrir(e.conversation_id); });
        }
        liste.append(li);
      }
      bloc.append(liste);
      if (evts.length > ACTIVITE_VISIBLE) {
        const b = el("button", "btn-plus-activite", tout ? "Voir moins" : `Afficher davantage (${evts.length - ACTIVITE_VISIBLE})`);
        b.type = "button";
        b.addEventListener("click", () => { tout = !tout; dessiner(); });
        bloc.append(b);
      }
    };
    dessiner();
  }).catch(() => {});                                     // panneau facultatif : pas d'erreur affichée
  return bloc;
}

function rendreMessage(m) {
  if (m.role === "kpi") return rendreKpi(m);
  if (m.role === "user") {
    const l = el("div", "ligne utilisateur");
    const col = el("div", "colonne-utilisateur");
    const b = el("div", "bulle-utilisateur");
    if (m.tags?.length) b.append(el("div", "puces-msg", m.tags.map((t) => `<span class="puce">/${echapper(t)}</span>`).join("")));
    b.append(document.createTextNode(m.contenu));
    col.append(b);
    if (m.cree) {
      const h = el("time", "horodatage", `${icone("horloge")} Posée à ${heure(m.cree)}`);
      h.dateTime = m.cree;
      h.title = `Question posée le ${dateHeure(m.cree)}`;
      col.append(h);
    }
    l.append(col);
    return l;
  }
  const l = el("div", "ligne");
  l.append(el("div", "avatar", icone("robot")));
  const r = el("div", "reponse");
  // « **Interprétation** » / « **À retenir** » seuls sur leur ligne -> intertitres
  const texte = (m.contenu || "").replace(/^\s*\*\*(Interprétation|À retenir|Chiffres clés|Limites?)\s*:?\*\*\s*:?\s*$/gim, "\n#### $1\n");
  const corps = el("div", "md", md(texte));
  // actions en haut à droite de la réponse (le texte s'écoule autour) : favori, avis, résumé au format choisi
  if (m.id && (m.modele || m.etapes?.length)) r.append(rendreActionsReponse(m));
  r.append(corps);
  retirerDoublonsComparaison(corps, m.extras?.comparaisons);
  habillerTableaux(corps, m);
  placerTableaux(corps, [...(m.extras?.comparaisons || []).map((c) => rendreComparaison(c, m)),
    ...(m.extras?.cartes || []).map((c) => rendreCarteAnalyse(c))]);
  for (const g of m.graphiques || []) r.append(rendreGraphique(g, m));
  if (m.suggestions?.length) r.append(rendreRelances(m.suggestions));
  if (m.id) l.dataset.mid = m.id;
  l.append(r);
  return l;
}


// tableaux des outils (comparaison, simulation, prévision, risque) : toujours en haut, juste avant « Interprétation »
// (à la place de « Chiffres clés » vide) ; à défaut avant « À retenir », sinon après la première phrase
function placerTableaux(corps, cartes) {
  const titres = [...corps.querySelectorAll("h1,h2,h3,h4,h5,h6")];
  const nomTitre = (h) => sansAccents(h.textContent).trim();
  // « Chiffres clés » suivi directement d'un autre titre (ou de rien) : intertitre vide, retiré
  for (const h of titres) {
    if (/^chiffres cles/.test(nomTitre(h)) && (!h.nextElementSibling || /^H\d$/.test(h.nextElementSibling.tagName))) h.remove();
  }
  if (!cartes.length) return;
  const ancre = titres.find((h) => h.isConnected && /^interpretation/.test(nomTitre(h)))
    || titres.find((h) => h.isConnected && /^a retenir/.test(nomTitre(h)));
  const conteneur = el("div", "tableaux-outils");
  conteneur.append(...cartes);
  if (ancre) ancre.before(conteneur);
  else if (corps.firstElementChild) corps.firstElementChild.after(conteneur);
  else corps.append(conteneur);
}

// le modèle recopie parfois le tableau de comparaison dans son texte : la carte colorée (avec CSV) suffit
function retirerDoublonsComparaison(corps, comparaisons) {
  if (!comparaisons?.length) return;
  const norm = (x) => sansAccents(x || "").replace(/[^a-z0-9%$]+/g, " ").trim();
  const noms = new Set(comparaisons.flatMap((c) => (c.lignes || []).map((l) => norm(l.indicateur))));
  corps.querySelectorAll("table").forEach((t) => {
    const premiers = [...t.querySelectorAll("tbody tr")].map((r) => norm(r.cells[0]?.textContent));
    if (premiers.length && premiers.filter((x) => noms.has(x)).length >= premiers.length * 0.6) t.remove();
  });
}

// tableaux de la réponse : carte avec en-tête (titre + CSV), chiffres alignés à droite, valeurs négatives/positives colorées
const RE_NOMBRE = /^[−\-+]?\s?[\d\s  .,]+\s?(%|pts?|\$|€|k\s?\$?|M\s?\$?|Md\s?\$?|k€|M€|Md€)?$/i;
function habillerTableaux(corps, m) {
  corps.querySelectorAll("table").forEach((t, i) => {
    const rangs = [...t.querySelectorAll("tbody tr")];
    const nbCols = t.querySelector("tr")?.cells.length || 0;
    for (let c = 0; c < nbCols; c++) {
      const cellules = rangs.map((r) => r.cells[c]).filter(Boolean);
      const remplies = cellules.filter((x) => x.textContent.trim());
      const numerique = remplies.length && remplies.filter((x) => RE_NOMBRE.test(x.textContent.trim())).length >= remplies.length * 0.8;
      if (!numerique) continue;
      t.querySelectorAll("tr").forEach((r) => r.cells[c]?.classList.add("num"));
      for (const x of cellules) {
        const v = x.textContent.trim();
        if (/^[−-]\s?\d/.test(v)) x.classList.add("negatif");
        else if (/^\+\s?\d/.test(v)) x.classList.add("positif");
      }
    }
    const carte = el("div", "carte-tableau-md");
    const entete = el("div", "entete-tableau-md",
      `<span>${icone("grille")} ${rangs.length} ligne${rangs.length > 1 ? "s" : ""} · ${nbCols} colonne${nbCols > 1 ? "s" : ""}</span>`);
    entete.append(petitBouton("telecharger", "CSV", () => {
      const [ent, ...lignes] = tableEnLignes(t);
      telecharger(`tableau-${i + 1}-${horodatageFichier(m.cree)}.csv`, enCsv(ent, lignes), "text/csv;charset=utf-8");
    }, "Télécharger ce tableau au format CSV (Excel)"));
    const defile = el("div", "defile-tableau-md");
    t.replaceWith(carte);
    defile.append(t);
    carte.append(entete, defile);
  });
}

function rendreRelances(questions) {
  const d = el("div", "relances", `<span>${icone("etincelle")} Pour aller plus loin</span>`);
  const ex = el("div", "exemples");
  for (const q of questions) {
    const b = el("button", "exemple", echapper(q));
    b.addEventListener("click", () => envoyer(q));
    ex.append(b);
  }
  d.append(ex);
  return d;
}

function rendreKpi(m) {
  const k = m.kpi;
  const l = el("div", "ligne");
  l.append(el("div", "avatar kpi", icone("graphe")));
  const b = el("div", "bloc-kpi");
  b.append(el("div", "entete-kpi",
    `<strong>${echapper(k.nom || tableau(k.tag)?.nom || k.tag)}</strong><span class="puce">/${echapper(k.tag)}</span><small>${echapper(k.date || "")}</small>`));
  const g = el("div", "grille-kpi");
  for (const v of k.valeurs || []) {
    const t = el("div", "tuile" + (v.erreur ? " erreur" : ""));
    let delta = "";
    if (v.delta) {
      const sens = v.delta_brut > 0 ? "hausse" : v.delta_brut < 0 ? "baisse" : "";
      delta = `<div class="delta ${sens}">${sens ? icone(sens) : ""}${echapper(v.delta)}</div>`;
    }
    const info = v.explication
      ? `<span class="info" tabindex="0" aria-label="${echapper(v.explication)}">i<span class="bulle">${echapper(v.explication)}</span></span>` : "";
    t.innerHTML = `<div class="lib"><span>${echapper(v.libelle)}</span>${info}</div><div class="val" title="${echapper(v.valeur)}">${echapper(v.valeur)}</div>
      ${delta}${v.detail || v.erreur ? `<div class="det" title="${echapper(v.erreur || v.detail)}">${echapper(v.erreur ? "indisponible" : v.detail)}</div>` : ""}`;
    g.append(t);
  }
  b.append(g);
  const questions = tableau(k.tag)?.questions || [];
  if (questions.length) {
    const ex = el("div", "exemples-kpi");
    for (const q of questions.slice(0, 4)) {
      const bq = el("button", "exemple", echapper(q));
      bq.addEventListener("click", () => envoyer(q));
      ex.append(bq);
    }
    b.append(ex);
  }
  const lien = el("button", "lien-guide", `${icone("boussole")} Voir tout ce qu'on peut demander à ce tableau`);
  lien.addEventListener("click", () => ouvrirGuide(k.tag));
  b.append(lien);
  l.append(b);
  return l;
}

// ================================================================ panneau « Que demander ? »
const cacheGuides = {};

async function ouvrirGuide(tag) {
  const tags = etat.courante?.tags?.length ? etat.courante.tags : [];
  const choisi = tag || tags[0] || etat.infos?.tableaux[0]?.tag;
  if (!choisi) return;
  $("#guide").hidden = false;
  $("#voile").hidden = false;
  // onglets : tableaux de la conversation (+ celui demandé), sinon tous
  const onglets = [...new Set([...(tags.length ? tags : etat.infos.tableaux.map((t) => t.tag)), choisi])];
  const nav = $("#guide-onglets");
  nav.innerHTML = "";
  for (const t of onglets) {
    const b = el("button", t === choisi ? "actif" : "", `/${echapper(t)}`);
    b.title = tableau(t)?.nom || t;
    b.addEventListener("click", () => ouvrirGuide(t));
    nav.append(b);
  }
  $("#guide-titre").textContent = tableau(choisi)?.nom || choisi;
  const corps = $("#guide-corps");
  corps.innerHTML = `<div class="attente"><div class="statut"><span class="points"><i></i><i></i><i></i></span>Chargement du guide…</div></div>`;
  try {
    cacheGuides[choisi] = cacheGuides[choisi] || await apiJson(`/api/guide/${choisi}`);
    rendreGuide(cacheGuides[choisi]);
  } catch (e) { corps.innerHTML = `<p class="intro">Guide indisponible : ${echapper(e.message)}</p>`; }
}

function fermerGuide() {
  $("#guide").hidden = true;
  $("#voile").hidden = true;
}

function poserDepuisGuide(tag, question) {
  fermerGuide();
  const actifs = etat.courante?.tags || [];
  envoyer(actifs.includes(tag) ? question : `/${tag} ${question}`);
}

function rendreGuide(g) {
  const corps = $("#guide-corps");
  corps.innerHTML = "";
  corps.append(el("h3", "", "En bref"), el("p", "intro", echapper(g.a_savoir)));

  if (g.kpi.length) {
    corps.append(el("h3", "", "Les KPI affichés"));
    const k = el("div", "guide-kpi");
    for (const x of g.kpi) k.append(el("div", "", `<strong>${echapper(x.libelle)}</strong>${echapper(x.explication || "")}`));
    corps.append(k);
  }

  corps.append(el("h3", "", "Questions à poser (cliquez pour envoyer)"));
  for (const th of g.themes) {
    corps.append(el("div", "theme-titre", echapper(th.titre)));
    const ex = el("div", "exemples");
    for (const q of th.questions) {
      const b = el("button", "exemple", echapper(q));
      b.addEventListener("click", () => poserDepuisGuide(g.tag, q));
      ex.append(b);
    }
    corps.append(ex);
  }

  if (g.mesures.length) {
    corps.append(el("h3", "", "Indicateurs du rapport Power BI"));
    corps.append(el("p", "note-guide", "Cliquez sur un indicateur pour demander ce qu'il mesure et sa valeur actuelle."));
    for (const grp of g.mesures) {
      const d = el("details", "", `<summary>${echapper(grp.dossier)} <small>${grp.mesures.length} indicateur(s)</small></summary>`);
      if (g.mesures.length <= 2) d.open = true;
      const zone = el("div", "mesures");
      for (const m of grp.mesures) {
        const b = el("button", "mesure", echapper(m.nom.trim()));
        if (m.description) b.title = m.description;
        b.addEventListener("click", () => poserDepuisGuide(g.tag,
          `Que mesure l'indicateur « ${m.nom.trim()} » du rapport, et quelle est sa valeur actuelle ?`));
        zone.append(b);
      }
      d.append(zone);
      corps.append(d);
    }
  }

  corps.append(el("h3", "", "Données disponibles"));
  corps.append(el("p", "note-guide", "Vous pouvez interroger n'importe quelle colonne de ces tables, en langage courant."));
  for (const t of g.tables) {
    const d = el("details", "", `<summary>${echapper(t.nom)} <small>${Number(t.lignes || 0).toLocaleString("fr-FR")} lignes · ${t.colonnes.length} colonnes</small></summary>`);
    d.append(el("div", "cols", t.colonnes.map((c) => `<code>${echapper(c)}</code>`).join("")));
    corps.append(d);
  }
  corps.scrollTop = 0;
}

// une étape de l'agent, en phrase compréhensible par un non-analyste
function descriptionEtape(e) {
  const a = e.args || {};
  const n = e.donnees ? ` → ${e.donnees.total.toLocaleString("fr-FR")} ligne(s) obtenue(s)` : "";
  switch (e.outil) {
    case "requete_sql": return `Calcul sur les données du tableau (requête SQL)${n}`;
    case "lister_tables": return "Inventaire des tables de données disponibles";
    case "decrire_table": return `Lecture de la structure de la table « ${a.table || a.nom || "?"} » (colonnes, exemples)`;
    case "chercher_mesures": return `Recherche des indicateurs du rapport liés à « ${a.mot_cle || a.recherche || "?"} »`;
    case "voir_mesure": return `Lecture de la formule DAX de l'indicateur « ${a.nom || "?"} »`;
    case "voir_table_pbi": return `Lecture du modèle Power BI (table « ${a.nom || a.table || "?"} » et sa source)`;
    case "apercu_kpi": return "Lecture des KPI actuels du tableau de bord";
    case "creer_graphique": return `Création du graphique${a.titre ? ` « ${a.titre} »` : ""} (${a.type || "?"}, ${a.x || "?"} × ${a.y || "?"})`;
    case "analyser_serie": return `Analyse statistique de la série${a.colonne_valeur ? ` « ${a.colonne_valeur} »` : ""} (tendance, variations, valeurs inhabituelles)`;
    case "comparer": return `Comparaison « ${a.libelle_a || "A"} » / « ${a.libelle_b || "B"} »`;
    case "simuler": return `Simulation « ${a.hypothese || "?"} » (calcul sur les données réelles)`;
    case "prevoir": return `Prévision de « ${a.colonne_valeur || "?"} » (méthode testée d'abord sur le passé)`;
    case "mesurer_risque": return `Mesure du risque de « ${a.colonne_prix || "?"} » (volatilité, baisses passées)`;
    default: return e.outil;
  }
}

function rendreGraphique(json, m = {}) {
  const bloc = el("div", "bloc-graphique");
  const zone = el("div", "graphique");
  const barre = el("div", "barre-graphique");
  barre.append(petitBouton("image", "Image PNG", async (b) => {
    if (!window.Plotly) return;
    b.disabled = true;
    try {
      // fond opaque (couleur du thème) le temps de l'export : le graphique est transparent dans l'appli
      const fond = themeGraphique().fond;
      await Plotly.relayout(zone, { paper_bgcolor: fond, plot_bgcolor: fond });
      const titre = zone.layout?.title?.text || "graphique";
      await Plotly.downloadImage(zone, { format: "png", width: 1200, height: 640, scale: 2,
        filename: `${nomFichier(titre)}-${horodatageFichier(m.cree)}` });
    } finally {
      await Plotly.relayout(zone, { paper_bgcolor: "rgba(0,0,0,0)", plot_bgcolor: "rgba(0,0,0,0)" });
      b.disabled = false;
    }
  }, "Télécharger le graphique en image PNG"));
  bloc.append(barre, zone);
  dessinerGraphique(zone, json);
  return bloc;
}

function dessinerGraphique(zone, json) {
  requestAnimationFrame(() => {
    try {
      const fig = typeof json === "string" ? JSON.parse(json) : json;
      const layout = fig.layout || {};
      const T = themeGraphique();
      const PALETTE = T.palette;
      // le thème clair de Plotly reste la base (marges automatiques...) ; couleurs et fonds suivent le thème de l'appli
      const axe = (a) => ({ ...(a || {}), automargin: true, gridcolor: T.grille, zerolinecolor: T.zero,
        linecolor: T.zero, tickfont: { color: T.texte2 }, title: { ...((a || {}).title || {}), font: { color: T.texte2 } } });
      Object.assign(layout, {
        paper_bgcolor: "rgba(0,0,0,0)", plot_bgcolor: "rgba(0,0,0,0)", colorway: PALETTE, barcornerradius: 4, bargap: 0.25, barmode: "group",
        font: { family: "Inter, system-ui, sans-serif", color: T.texte2, size: 13 },
        title: { ...(layout.title || {}), font: { size: 15, color: T.texte }, x: 0.01, xanchor: "left" },
        hoverlabel: { bgcolor: T.bulle, bordercolor: PALETTE[0], font: { color: T.texte } },
        legend: { ...(layout.legend || {}), font: { color: T.texte2 } },
        xaxis: axe(layout.xaxis), yaxis: axe(layout.yaxis), autosize: true, height: 360,
        margin: { l: 10, r: 16, t: layout.title?.text ? 48 : 16, b: 10 },
      });
      // couleurs par défaut de Plotly Express -> palette de l'application (même ordre)
      const PX = ["#636efa", "#ef553b", "#00cc96", "#ab63fa", "#ffa15a", "#19d3f3", "#ff6692", "#b6e880"];
      const conv = (c) => { const i = typeof c === "string" ? PX.indexOf(c.toLowerCase()) : -1; return i >= 0 ? PALETTE[i] : c; };
      for (const tr of fig.data || []) {
        if (tr.marker?.color) tr.marker.color = Array.isArray(tr.marker.color) ? tr.marker.color.map(conv) : conv(tr.marker.color);
        if (tr.line?.color) tr.line.color = conv(tr.line.color);
        if (tr.type === "scatter" && (tr.mode || "lines").includes("lines") && tr.line?.width !== 0) tr.line = { ...(tr.line || {}), width: 2 };
        if (tr.type === "bar") tr.marker = { ...(tr.marker || {}), line: { width: 0 } };
        if (tr.type === "pie") tr.marker = { ...(tr.marker || {}), colors: PALETTE, line: { color: T.fond, width: 2 } };
      }
      if (window.Plotly) Plotly.newPlot(zone, fig.data, layout, { responsive: true, displaylogo: false, locale: "fr",
        modeBarButtonsToRemove: ["lasso2d", "select2d", "autoScale2d"] });
      else zone.textContent = "Graphique indisponible (Plotly non chargé).";
    } catch (e) { zone.textContent = "Graphique illisible."; }
  });
  return zone;
}

function defiler() {
  const fil = $("#fil");
  requestAnimationFrame(() => { fil.scrollTop = fil.scrollHeight; });
}

// ================================================================ envoi d'un message (réponse en flux)
async function envoyer(texte) {
  texte = (texte ?? $("#saisie").value).trim();
  if (!texte || etat.enCours) return;
  fermerSuggestions();
  // « /guide » (éventuellement suivi d'un tag) ouvre le panneau « Que demander ? » sans interroger l'agent
  if (/^\/guide(\s|$)/i.test(texte)) {
    const mot = (texte.match(/\/([\w-]+)/g) || []).map((x) => x.slice(1).toLowerCase()).find((x) => x !== "guide");
    const tb = mot && etat.infos.tableaux.find((t) => t.tag === mot || t.alias.includes(mot));
    $("#saisie").value = "";
    ajusterSaisie();
    return ouvrirGuide(tb?.tag);
  }
  $("#saisie").value = "";
  ajusterSaisie();
  const envoi = (etat.numeroEnvoi = (etat.numeroEnvoi || 0) + 1);
  etat.enCours = true;
  $("#btn-envoyer").disabled = true;

  try {
    if (!etat.courante) await creer([]);
    if (!etat.messages.length) rendreFil();          // remplace l'écran d'accueil par le fil
    let contenu = $("#contenu-fil");
    if (!contenu) { $("#fil").innerHTML = ""; contenu = el("div", "contenu-fil"); contenu.id = "contenu-fil"; $("#fil").append(contenu); }

    // indicateur « analyse en cours » (étapes de l'agent en direct)
    const attente = el("div", "ligne");
    attente.innerHTML = `<div class="avatar">${icone("robot")}</div>
      <div class="reponse attente"><div class="statut"><span class="points"><i></i><i></i><i></i></span><span>Je regarde ça…</span></div><ul></ul></div>`;
    contenu.append(attente);
    defiler();

    const r = await api(`/api/conversations/${etat.courante.id}/messages`, { method: "POST", body: JSON.stringify({ texte }) });
    const lecteur = r.body.getReader();
    const dec = new TextDecoder();
    let tampon = "";
    for (;;) {
      const { value, done } = await lecteur.read();
      if (done) break;
      tampon += dec.decode(value, { stream: true });
      let i;
      while ((i = tampon.indexOf("\n")) >= 0) {
        const ligne = tampon.slice(0, i).trim();
        tampon = tampon.slice(i + 1);
        if (ligne) traiter(JSON.parse(ligne), contenu, attente);
      }
    }
    attente.remove();
  } catch (e) {
    toast(e.message);
    document.querySelector(".attente")?.closest(".ligne")?.remove();
    if (!etat.messages.length) rendreFil();
  } finally {
    if (etat.numeroEnvoi === envoi) {            // un nouvel envoi a pu commencer pendant les relances
      etat.enCours = false;
      $("#btn-envoyer").disabled = false;
    }
  }
}

function inserer(contenu, noeud, attente) {
  if (attente.isConnected) contenu.insertBefore(noeud, attente);
  else contenu.append(noeud);
}

function traiter(ev, contenu, attente) {
  if (ev.type === "message") {
    const sep = separateur(ev.message, etat.messages[etat.messages.length - 1]);
    if (sep) inserer(contenu, sep, attente);
    etat.messages.push(ev.message);
    inserer(contenu, rendreMessage(ev.message), attente);
    rendreBarreHaut();
    if (ev.message.role === "user") attente.querySelector(".statut span:last-child").textContent = "Analyse en cours…";
    if (ev.message.role === "assistant") {      // la réponse est là : on peut déjà poser la question suivante
      attente.remove();
      etat.enCours = false;
      $("#btn-envoyer").disabled = false;
      $("#saisie").focus();
    }
  } else if (ev.type === "etape") {
    const li = el("li", "", `${echapper(ev.libelle)}${ev.detail && ev.outil !== "requete_sql" ? ` — <code>${echapper(ev.detail.slice(0, 80))}</code>` : ""}`);
    attente.querySelector("ul").append(li);
    attente.querySelector(".statut span:last-child").textContent = ev.libelle + "…";
  } else if (ev.type === "conversation") {
    majConversation(ev.conversation);
  } else if (ev.type === "erreur") {
    inserer(contenu, el("div", "alerte", echapper(ev.message)), attente);
  } else if (ev.type === "suggestions") {
    const m = etat.messages.find((x) => x.id === ev.id);
    if (m) m.suggestions = ev.suggestions;
    const rep = document.querySelector(`[data-mid="${ev.id}"] .reponse`);
    if (rep && !rep.querySelector(".relances")) rep.append(rendreRelances(ev.suggestions));
  }
  defiler();
}

// ================================================================ suggestions « / »
function sansAccents(t) { return t.normalize("NFD").replace(/[̀-ͯ]/g, "").toLowerCase(); }

function calculerSuggestions() {
  const champ = $("#saisie");
  const avant = champ.value.slice(0, champ.selectionStart);
  // seuls les tags placés en tête du message sont interprétés : « /nasdaq /cry| »
  const m = avant.match(/^(\s*(?:\/[\w-]+\s+)*)(\/[\w-]*)$/);
  if (!m || !etat.infos) return fermerSuggestions();
  const q = sansAccents(m[2].slice(1));
  const premier = !m[1].trim();
  const dejaTapes = new Set((m[1].match(/\/[\w-]+/g) || []).map((x) => x.slice(1).toLowerCase()));
  const items = [];
  for (const tb of etat.infos.tableaux) {
    const alias = tb.alias.find((a) => a.startsWith(q));
    if (dejaTapes.has(tb.tag)) continue;
    if (!q || tb.tag.startsWith(q) || alias || sansAccents(tb.nom).includes(q))
      items.push({ genre: "tableau", valeur: `/${tb.tag}`, tb, alias: alias && !tb.tag.startsWith(q) ? alias : null });
  }
  if (premier) for (const c of etat.infos.commandes) if (c.commande.slice(1).startsWith(q)) items.push({ genre: "commande", valeur: c.commande, c });
  etat.suggestions = items;
  etat.choix = 0;
  etat.debutJeton = m[1].length;
  if (!items.length) return fermerSuggestions();
  rendreSuggestions();
}

function rendreSuggestions() {
  const boite = $("#suggestions");
  boite.innerHTML = "";
  let section = "";
  etat.suggestions.forEach((s, i) => {
    const titre = s.genre === "tableau" ? "Tableaux de bord" : "Commandes";
    if (titre !== section) { boite.append(el("div", "titre-section-liste", titre)); section = titre; }
    const o = el("div", "option" + (i === etat.choix ? " choisie" : ""));
    o.setAttribute("role", "option");
    o.setAttribute("aria-selected", String(i === etat.choix));
    if (s.genre === "tableau") {
      o.innerHTML = `<span class="pastille" style="background:${couleur(s.tb.tag)}">${sigle(s.tb.tag)}</span>
        <span class="txt"><strong><span class="commande">/${echapper(s.tb.tag)}</span> ${echapper(s.tb.nom)}</strong>
        <small>${s.alias ? `alias /${echapper(s.alias)} · ` : ""}${echapper(s.tb.description)}</small></span>`;
    } else {
      o.innerHTML = `<span class="pastille" style="background:#2a3770">${icone("outil")}</span>
        <span class="txt"><strong class="commande">${echapper(s.c.commande)}</strong><small>${echapper(s.c.description)}</small></span>`;
    }
    o.addEventListener("mousedown", (e) => { e.preventDefault(); choisirSuggestion(i); });
    o.addEventListener("mousemove", () => { if (etat.choix !== i) { etat.choix = i; rendreSuggestions(); } });
    boite.append(o);
  });
  boite.append(el("div", "aide-clavier", "↑ ↓ pour naviguer · Entrée ou Tab pour choisir · Échap pour fermer"));
  boite.hidden = false;
  boite.querySelector(".choisie")?.scrollIntoView({ block: "nearest" });
}

function choisirSuggestion(i) {
  const s = etat.suggestions[i];
  if (!s) return;
  const champ = $("#saisie");
  const pos = champ.selectionStart;
  const avant = champ.value.slice(0, etat.debutJeton);
  const apres = champ.value.slice(pos).replace(/^[\w-]*/, "").replace(/^\s*/, "");
  champ.value = `${avant}${s.valeur} ${apres}`;
  const curseur = avant.length + s.valeur.length + 1;
  champ.setSelectionRange(curseur, curseur);
  fermerSuggestions();
  champ.focus();
  ajusterSaisie();
  // une commande seule (/aide, /kpi) part tout de suite
  if (s.genre === "commande" && !apres) envoyer();
}

function fermerSuggestions() {
  etat.suggestions = [];
  $("#suggestions").hidden = true;
}

function ajusterSaisie() {
  const c = $("#saisie");
  c.style.height = "auto";
  c.style.height = Math.min(c.scrollHeight, 180) + "px";
}

// ================================================================ démarrage
function brancherEvenements() {
  const champ = $("#saisie");
  champ.addEventListener("input", () => { ajusterSaisie(); calculerSuggestions(); });
  champ.addEventListener("click", calculerSuggestions);
  champ.addEventListener("blur", () => setTimeout(fermerSuggestions, 120));
  champ.addEventListener("keydown", (e) => {
    const ouvertes = !$("#suggestions").hidden && etat.suggestions.length;
    if (ouvertes && (e.key === "ArrowDown" || e.key === "ArrowUp")) {
      e.preventDefault();
      const n = etat.suggestions.length;
      etat.choix = (etat.choix + (e.key === "ArrowDown" ? 1 : n - 1)) % n;
      return rendreSuggestions();
    }
    if (ouvertes && (e.key === "Enter" || e.key === "Tab") && !e.shiftKey) { e.preventDefault(); return choisirSuggestion(etat.choix); }
    if (ouvertes && e.key === "Escape") { e.preventDefault(); return fermerSuggestions(); }
    if (e.key === "Enter" && !e.shiftKey && !e.isComposing) { e.preventDefault(); envoyer(); }
  });
  champ.addEventListener("keyup", (e) => { if (["ArrowLeft", "ArrowRight", "Home", "End"].includes(e.key)) calculerSuggestions(); });
  $("#formulaire").addEventListener("submit", (e) => { e.preventDefault(); envoyer(); });
  $("#btn-nouvelle").addEventListener("click", () => { fermer(); $("#lateral").classList.remove("ouvert"); $("#saisie").focus(); });
  $("#btn-vider").addEventListener("click", vider);
  $("#btn-guide").addEventListener("click", () => ouvrirGuide());
  $("#guide-fermer").addEventListener("click", fermerGuide);
  $("#voile").addEventListener("click", fermerGuide);
  $("#recherche").addEventListener("input", rendreListe);
  $("#btn-ajout").addEventListener("click", (e) => { e.stopPropagation(); basculerMenu(); });
  $("#btn-export").addEventListener("click", () => choisirFormat({
    titre: "Télécharger toute la conversation",
    intro: "Une synthèse prête à présenter : points clés, puis chaque question avec sa réponse, ses graphiques et ses tableaux. Choisissez le format :",
    chemin: (f) => `/api/conversations/${etat.courante.id}/export?format=${f}`,
    nom: (f) => `conversation-${nomFichier(etat.courante.titre)}-${horodatageFichier()}.${f}`,
    descriptions: { html: "Page web avec graphiques interactifs", xlsx: "Les données de chaque calcul, une feuille par tableau" },
  }));
  $("#btn-partager").addEventListener("click", ouvrirPartage);
  $("#btn-analyses").addEventListener("click", (e) => { e.stopPropagation(); basculerMenuAnalyses(); });
  $("#btn-micro").addEventListener("click", basculerDictee);
  $("#btn-theme").addEventListener("click", () => appliquerTheme(document.documentElement.dataset.theme === "clair" ? "sombre" : "clair"));
  $("#modale-fermer").addEventListener("click", fermerModale);
  $("#modale").addEventListener("click", (e) => { if (e.target.id === "modale") fermerModale(); });
  for (const b of document.querySelectorAll("[data-page]")) b.addEventListener("click", () => allerA(b.dataset.page));
  window.addEventListener("hashchange", afficherPage);
  $("#btn-menu").addEventListener("click", (e) => { e.stopPropagation(); $("#lateral").classList.toggle("ouvert"); });
  document.addEventListener("click", (e) => {
    if (!e.target.closest(".menu-ajout")) basculerMenu(false);
    if (!e.target.closest(".menu-analyses")) basculerMenuAnalyses(false);
    if (!e.target.closest("#lateral") && !e.target.closest("#btn-menu")) $("#lateral").classList.remove("ouvert");
  });
  document.addEventListener("keydown", (e) => {
    if (e.key === "Escape") { basculerMenu(false); basculerMenuAnalyses(false); fermerGuide(); fermerModale(); }
    // « / » n'importe où (hors champ de saisie) : place le curseur dans la saisie et ouvre les suggestions
    if (e.key === "/" && !["INPUT", "TEXTAREA"].includes(document.activeElement?.tagName)) {
      e.preventDefault();
      champ.focus();
      champ.value = "/" + champ.value;
      champ.setSelectionRange(1, 1);
      calculerSuggestions();
    }
  });
}

async function demarrer() {
  appliquerTheme(localStorage.getItem("agentpbi_theme") || "sombre", false);
  for (const n of document.querySelectorAll("[data-icone]")) n.innerHTML = icone(n.dataset.icone);
  brancherEvenements();
  const pageDemandee = location.hash;
  try {
    etat.infos = await apiJson("/api/infos");
  } catch (e) {
    toast("Serveur injoignable : " + e.message);
    return;
  }
  const note = $("#note-saisie");
  note.textContent = etat.infos.public ? `Démo publique : ${etat.infos.limite} questions par heure, données figées` : "";
  note.hidden = !note.textContent;
  await chargerConversations();
  const derniere = localStorage.getItem("agentpbi_courante");
  if (derniere && etat.conversations.some((c) => c.id === derniere)) await ouvrir(derniere);
  else rendreTout();
  // page demandée dans l'adresse (#/catalogue, #/rapport...) : ouvrir() a pu revenir à la conversation
  if (pageDemandee && pageDemandee !== "#/" && location.hash !== pageDemandee) location.hash = pageDemandee;
  else afficherPage();
  verifierAlertes(true);
  setInterval(() => verifierAlertes(true), 5 * 60 * 1000);
  if (!("webkitSpeechRecognition" in window || "SpeechRecognition" in window)) $("#btn-micro").hidden = true;
}

document.addEventListener("DOMContentLoaded", demarrer);
