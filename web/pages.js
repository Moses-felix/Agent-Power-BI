/* Agent Power BI — pages (catalogue, favoris, rapports, alertes, comment ça marche), fenêtres de dialogue,
   thème clair/sombre, dictée vocale. Utilise les fonctions et l'état définis dans app.js. */
"use strict";

// ================================================================ navigation entre pages (#/catalogue, #/rapport...)
const PAGES = {
  catalogue: { titre: "Catalogue des tableaux de bord", intro: "Les KPI du jour et l'historique de chaque tableau, en un coup d'œil.", rendre: rendreCatalogue },
  favoris: { titre: "Mes réponses favorites", intro: "Les réponses de l'agent que vous avez épinglées avec l'étoile.", rendre: rendrePageFavoris },
  rapport: { titre: "Créer un rapport", intro: "Choisissez les tableaux, les KPI et les sections : l'agent assemble un rapport de présentation au format voulu.", rendre: rendreRapport },
  alertes: { titre: "Alertes sur les KPI", intro: "Soyez prévenu quand un indicateur franchit un seuil (vérifié à chaque visite et toutes les 5 minutes).", rendre: rendreAlertes },
  apropos: { titre: "Comment ça marche", intro: "Le trajet d'une question, de la saisie au rapport téléchargé.", rendre: rendreAPropos },
};
const pageCourante = () => (location.hash.match(/^#\/([\w-]+)/) || [])[1] || "";
const etatPages = { rapportTags: null, alerteTag: null };

function montrerVue(page) {
  $("#vue-chat").hidden = !!page;
  $("#vue-page").hidden = !page;
  for (const b of document.querySelectorAll("[data-page]")) b.classList.toggle("actif", b.dataset.page === page);
  $("#lateral").classList.remove("ouvert");
  // les graphiques Plotly dessinés dans une vue masquée doivent reprendre leur largeur
  if (!page) requestAnimationFrame(() => window.dispatchEvent(new Event("resize")));
}

function retourConversation() {
  if (pageCourante()) history.pushState(null, "", "#/");
  montrerVue("");
}

function allerA(page) {
  const h = page ? `#/${page}` : "#/";
  if (location.hash !== h) location.hash = h;   // -> hashchange -> afficherPage
  else afficherPage();
}

function afficherPage() {
  const p = pageCourante();
  const def = PAGES[p];
  if (!def) return montrerVue("");
  montrerVue(p);
  $("#page-titre").textContent = def.titre;
  $("#page-intro").textContent = def.intro;
  // nouveau conteneur à chaque affichage : une page encore en chargement ne peut pas écrire dans la suivante
  const corps = el("div", "contenu-page");
  $("#page-corps").replaceChildren(corps);
  $("#page-corps").scrollTop = 0;
  if (!etat.infos) { corps.append(chargement("Connexion au serveur…")); return; }
  def.rendre(corps);
}

const chargement = (texte) => el("div", "attente-page", `<span class="points"><i></i><i></i><i></i></span>${echapper(texte)}`);
const couleurTheme = (tag) => {
  const i = Math.max(0, etat.infos?.tableaux.findIndex((t) => t.tag === tag));
  return themeGraphique().palette[i % 8];
};
function bouton(icon, texte, action, cls = "btn-page") {
  const b = el("button", cls, `${icon ? icone(icon) : ""}<span>${echapper(texte)}</span>`);
  b.type = "button";
  b.addEventListener("click", (e) => { e.preventDefault(); action(b, e); });
  return b;
}
function etatVide(icon, titre, texte) {
  return el("div", "etat-vide", `<span class="ico-vide">${icone(icon)}</span><strong>${echapper(titre)}</strong><p>${texte}</p>`);
}

// ================================================================ thème clair / sombre
function appliquerTheme(theme, sauver = true) {
  const clair = theme === "clair";
  document.documentElement.dataset.theme = clair ? "clair" : "sombre";
  const ico = $("#btn-theme span");
  if (ico) { ico.dataset.icone = clair ? "lune" : "soleil"; ico.innerHTML = icone(ico.dataset.icone); }
  $("#btn-theme")?.setAttribute("title", clair ? "Passer au thème sombre" : "Passer au thème clair");
  if (!sauver) return;
  localStorage.setItem("agentpbi_theme", clair ? "clair" : "sombre");
  // les couleurs des graphiques dépendent du thème : on redessine
  if (pageCourante()) afficherPage();
  else if (etat.infos) rendreFil();
}

// ================================================================ fenêtre de dialogue
function ouvrirModale(titre, contenu, large = false) {
  $("#modale-titre").textContent = titre;
  const c = $("#modale-corps");
  c.innerHTML = "";
  if (typeof contenu === "string") c.innerHTML = contenu; else if (contenu) c.append(contenu);
  $(".modale-boite").classList.toggle("large", large);
  $("#modale").hidden = false;
  requestAnimationFrame(() => c.querySelector("input, select, textarea, button")?.focus());
  return c;
}
function fermerModale() {
  if ($("#modale").hidden) return;
  $("#modale").hidden = true;
  $("#modale-corps").innerHTML = "";
}

// ---------------------------------------------------------------- formats de document
const FORMATS_DOC = [
  { id: "pdf", nom: "PDF", desc: "Mise en page soignée, prête à envoyer ou imprimer" },
  { id: "docx", nom: "Word", desc: "Document modifiable (.docx)" },
  { id: "pptx", nom: "PowerPoint", desc: "Diapositives 16:9 pour présenter" },
  { id: "html", nom: "Page web", desc: "Fichier autonome à ouvrir dans un navigateur" },
  { id: "md", nom: "Markdown", desc: "Texte structuré (Notion, GitHub, Obsidian…)" },
  { id: "xlsx", nom: "Excel", desc: "Chiffres et données, une feuille par tableau" },
];
function grilleFormats(descriptions = {}, choix = null, surChoix = () => {}) {
  const g = el("div", "grille-formats");
  g.setAttribute("role", choix ? "radiogroup" : "group");
  for (const f of FORMATS_DOC) {
    const b = el("button", `carte-format f-${f.id}` + (choix === f.id ? " choisi" : ""),
      `<span class="badge-format">${f.id === "docx" ? "DOC" : f.id === "pptx" ? "PPT" : f.id.toUpperCase()}</span>
       <span class="txt"><strong>${echapper(f.nom)}</strong><small>${echapper(descriptions[f.id] || f.desc)}</small></span>`);
    b.type = "button";
    b.dataset.format = f.id;
    if (choix) b.setAttribute("aria-checked", String(choix === f.id));
    b.addEventListener("click", () => {
      if (choix) for (const x of g.children) { x.classList.toggle("choisi", x === b); x.setAttribute("aria-checked", String(x === b)); }
      surChoix(f.id, b, g);
    });
    g.append(b);
  }
  return g;
}

async function telechargerDepuis(chemin, nom, options) {
  const r = await api(chemin, options);
  telecharger(nom, await r.blob());
}

// choix du format puis téléchargement (conversation entière, résumé d'une réponse)
function choisirFormat({ titre, intro, chemin, nom, descriptions = {} }) {
  const corps = el("div");
  corps.append(el("p", "intro-modale", echapper(intro || "Choisissez le format du fichier :")));
  corps.append(grilleFormats(descriptions, null, async (f, b, g) => {
    if (g.classList.contains("occupe")) return;
    g.classList.add("occupe");
    b.classList.add("en-cours");
    b.querySelector("small").textContent = "Préparation du fichier…";
    try {
      await telechargerDepuis(chemin(f), nom(f));
      fermerModale();
      toast("Fichier téléchargé.", "info");
    } catch (e) {
      toast(e.message);
      g.classList.remove("occupe");
      b.classList.remove("en-cours");
      b.querySelector("small").textContent = descriptions[f] || FORMATS_DOC.find((x) => x.id === f).desc;
    }
  }));
  ouvrirModale(titre, corps);
}

// ================================================================ actions d'une réponse (favori, avis, résumé)
function boutonIcone(icon, titre, action, cls = "") {
  const b = el("button", `btn-action ${cls}`, icone(icon));
  b.type = "button";
  b.title = titre;
  b.setAttribute("aria-label", titre);
  b.addEventListener("click", (e) => { e.preventDefault(); e.stopPropagation(); action(b); });
  return b;
}

function rendreActionsReponse(m) {
  const d = el("div", "actions-reponse");
  const maj = () => {
    fav.classList.toggle("actif", !!m.favori);
    fav.setAttribute("aria-pressed", String(!!m.favori));
    fav.title = m.favori ? "Retirer des favoris" : "Ajouter aux favoris";
    haut.classList.toggle("actif", m.avis === 1);
    bas.classList.toggle("actif", m.avis === -1);
    haut.setAttribute("aria-pressed", String(m.avis === 1));
    bas.setAttribute("aria-pressed", String(m.avis === -1));
  };
  const fav = boutonIcone("etoile", "Ajouter aux favoris", async () => {
    const avant = m.favori;
    m.favori = avant ? null : new Date().toISOString();
    maj();
    try {
      await api(`/api/messages/${m.id}/favori`, { method: "PUT", body: JSON.stringify({ favori: !avant }) });
      toast(avant ? "Retirée des favoris." : "Ajoutée aux favoris (menu Favoris).", "info");
    } catch (e) { m.favori = avant; maj(); toast(e.message); }
  }, "favori");
  const avis = async (valeur, commentaire = null) => {
    const avant = m.avis;
    m.avis = valeur;
    maj();
    try { await api(`/api/messages/${m.id}/avis`, { method: "PUT", body: JSON.stringify({ avis: valeur, commentaire }) }); }
    catch (e) { m.avis = avant; maj(); toast(e.message); throw e; }
  };
  const haut = boutonIcone("pouce_haut", "Réponse utile", async () => {
    try { await avis(m.avis === 1 ? null : 1); if (m.avis === 1) toast("Merci pour votre retour !", "info"); } catch (_) { /* déjà signalé */ }
  });
  const bas = boutonIcone("pouce_bas", "Réponse à améliorer", async () => {
    if (m.avis === -1) { try { await avis(null); } catch (_) { /* */ } return; }
    try { await avis(-1); } catch (_) { return; }
    demanderCommentaire(m, avis);
  });
  const res = el("button", "btn-action texte", `${icone("telecharger")}<span>Résumé</span>`);
  res.type = "button";
  res.title = "Télécharger cette réponse (PDF, Word, PowerPoint, HTML, Markdown, Excel)";
  res.addEventListener("click", () => {
    const q = questionDe(m);
    choisirFormat({
      titre: "Résumé de cette réponse",
      intro: "La question, la réponse, ses graphiques et le détail du calcul. Choisissez le format :",
      chemin: (f) => `/api/messages/${m.id}/resume?format=${f}`,
      nom: (f) => `resume-${nomFichier(q?.contenu || "reponse")}-${horodatageFichier(m.cree)}.${f}`,
      descriptions: { xlsx: "Les données utilisées par l'agent" },
    });
  });
  d.append(fav, haut, bas, res);
  maj();
  return d;
}

function demanderCommentaire(m, avis) {
  const corps = el("div", "form-modale");
  corps.append(el("p", "intro-modale", "Merci ! Qu'est-ce qui n'allait pas ? (facultatif, aide à améliorer l'agent)"));
  const raisons = ["Chiffre faux", "Réponse incomplète", "Question mal comprise", "Trop long", "Graphique inutile"];
  const puces = el("div", "puces-choix");
  for (const r of raisons) {
    const p = el("button", "puce-choix", echapper(r));
    p.type = "button";
    p.addEventListener("click", () => p.classList.toggle("choisie"));
    puces.append(p);
  }
  const zone = el("textarea", "champ");
  zone.rows = 3;
  zone.maxLength = 1000;
  zone.placeholder = "Précisez si vous le souhaitez…";
  const pied = el("div", "pied-modale");
  pied.append(bouton("", "Passer", fermerModale, "btn-page"), bouton("envoyer", "Envoyer", async () => {
    const txt = [...puces.querySelectorAll(".choisie")].map((x) => x.textContent).concat(zone.value.trim() ? [zone.value.trim()] : []).join(" · ");
    try { if (txt) await avis(-1, txt); fermerModale(); toast("Merci, c'est noté.", "info"); } catch (_) { /* */ }
  }, "btn-page primaire"));
  corps.append(puces, zone, pied);
  ouvrirModale("Réponse à améliorer", corps);
}

// ================================================================ tableau de comparaison (outil « comparer »)
function rendreComparaison(c, m) {
  const simulation = c.genre === "simulation";
  const carte = el("div", "carte-comparaison");
  const entete = el("div", "entete-comparaison", `${icone(simulation ? "baguette" : "comparer")}<strong>${echapper(c.titre)}</strong>`
    + (simulation ? `<span class="badge-analyse">Simulation</span>` : ""));
  // CSV avec les valeurs brutes (nombres, taux en %) pour Excel
  const bouton = petitBouton("telecharger", "CSV", () => {
    const pct = (v, taux) => (v == null ? null : taux ? Math.round(v * 1e4) / 100 : v);
    const lignes = (c.lignes || []).map((l) => [l.indicateur, pct(l.a, l.taux), pct(l.b, l.taux),
      l.ecart == null ? null : l.taux ? Math.round(l.ecart * 1e4) / 100 : l.ecart,
      l.ecart_pct == null || l.taux ? null : Math.round(l.ecart_pct * 1e4) / 100]);
    telecharger(`${nomFichier(c.titre || "comparaison")}-${horodatageFichier(m?.cree)}.csv`,
      enCsv(["Indicateur", c.libelle_a, c.libelle_b, "Écart (taux : pts)", "Écart %"], lignes), "text/csv;charset=utf-8");
  }, "Télécharger ce tableau au format CSV (Excel)");
  bouton.classList.add("droite");
  entete.append(bouton);
  carte.append(entete);
  const t = el("table");
  const signe = (v) => (v > 0 ? "positif" : v < 0 ? "negatif" : "");
  t.innerHTML = `<thead><tr><th>Indicateur</th><th class="num">${echapper(c.libelle_a)}</th><th class="num">${echapper(c.libelle_b)}</th>
    <th class="num">Écart</th><th class="num">Écart %</th></tr></thead>`;
  const tb = el("tbody");
  for (const l of c.lignes || []) {
    tb.append(el("tr", "", `<td>${echapper(l.indicateur)}</td><td class="num">${echapper(l.a_txt)}</td><td class="num">${echapper(l.b_txt)}</td>
      <td class="num ${signe(l.ecart)}">${l.ecart ? icone(l.ecart > 0 ? "hausse" : "baisse") : ""}${echapper(l.ecart_txt)}</td>
      <td class="num ${signe(l.ecart_pct)}">${echapper(l.ecart_pct_txt)}</td>`));
  }
  t.append(tb);
  const defile = el("div", "defile-tableau-md");
  defile.append(t);
  carte.append(defile, el("div", "note-comparaison", simulation
    ? `Hypothèse : ${echapper(c.hypothese || c.titre)} · Écart = Scénario − Actuel · calcul sur les données réelles, pas une prévision`
    : `Écart = ${echapper(c.libelle_b)} − ${echapper(c.libelle_a)} · écart entre deux taux exprimé en points`));
  return carte;
}

// ================================================================ cartes « prévision » et « risque » (outils prevoir, mesurer_risque)
function rendreCarteAnalyse(c) {
  const prev = c.genre === "prevision";
  const carte = el("div", "carte-comparaison carte-analyse");
  carte.append(el("div", "entete-comparaison", `${icone(prev ? "prevision" : "risque")}<strong>${echapper(c.titre)}</strong>
    <span class="badge-analyse">${prev ? "Prévision" : "Risque"}</span>`));
  const t = el("table");
  const nombre = (v) => /^[−+\-]?\d/.test(String(v)) || /^(Faible|Modéré|Élevé|Très élevé)$/.test(String(v));
  const num = c.colonnes.map((_, i) => i > 0 && (c.lignes || []).every((l) => nombre(l[i])));
  t.innerHTML = `<thead><tr>${c.colonnes.map((x, i) => `<th class="${num[i] ? "num" : ""}">${echapper(x)}</th>`).join("")}</tr></thead>`;
  const tb = el("tbody");
  for (const l of c.lignes || []) {
    const total = prev && /^Total/.test(l[0]);
    tb.append(el("tr", total ? "ligne-total" : "", l.map((v, i) => {
      const niv = /^(Faible|Modéré|Élevé|Très élevé)$/.test(String(v)) ? ` niveau-risque niveau-${String(v).toLowerCase().replace(/\s+/g, "-").normalize("NFD").replace(/[\u0300-\u036f]/g, "")}` : "";
      return `<td class="${num[i] ? "num" : ""}${prev && i === 2 ? " central" : ""}${niv}">${echapper(v)}</td>`;
    }).join("")));
  }
  t.append(tb);
  const defile = el("div", "defile-tableau-md");
  defile.append(t);
  carte.append(defile);
  for (const n of c.notes || []) carte.append(el("div", "note-comparaison", echapper(n)));
  return carte;
}

// ================================================================ menu « Analyses » de la zone de saisie
const ANALYSES = [
  { id: "comparer", icone: "comparer", titre: "Comparer", texte: "Deux périodes ou deux éléments côte à côte, avec les écarts", ouvrir: () => ouvrirComparaison() },
  { id: "prevoir", icone: "prevision", titre: "Prévoir", texte: "Les prochains mois ou années, avec fourchette et fiabilité testée", ouvrir: () => ouvrirPrevision() },
  { id: "simuler", icone: "baguette", titre: "Simuler « et si… »", texte: "L'effet d'une hypothèse (remises, prix, volumes) sur vos indicateurs", ouvrir: () => ouvrirSimulation() },
  { id: "risque", icone: "risque", titre: "Mesurer le risque", texte: "Actions et cryptos : volatilité, variation habituelle, plus forte baisse", ouvrir: () => ouvrirRisque() },
];
function basculerMenuAnalyses(ouvrir) {
  const liste = $("#liste-analyses");
  const b = $("#btn-analyses");
  const afficher = ouvrir ?? liste.hidden;
  if (afficher && !liste.children.length) {
    for (const a of ANALYSES) {
      const item = el("button", "item-analyse", `${icone(a.icone)}<span><strong>${a.titre}</strong><small>${a.texte}</small></span>`);
      item.type = "button";
      item.setAttribute("role", "menuitem");
      item.addEventListener("click", () => { basculerMenuAnalyses(false); a.ouvrir(); });
      liste.append(item);
    }
  }
  liste.hidden = !afficher;
  b.setAttribute("aria-expanded", String(afficher));
  b.classList.toggle("actif", afficher);
}

// envoie une demande guidée dans la conversation (ajoute le tag du tableau s'il n'est pas déjà actif)
function envoyerDemande(tag, question) {
  const actifs = etat.courante?.tags || [];
  fermerModale();
  retourConversation();
  envoyer(actifs.includes(tag) ? question : `/${tag} ${question}`);
}

function selectTableaux(opts, filtre, nom = "tag") {
  const actifs = etat.courante?.tags || [];
  const liste = opts.tableaux.filter(filtre);
  const defaut = liste.find((t) => actifs.includes(t.tag))?.tag || liste.find((t) => !t.marche)?.tag || liste[0]?.tag;
  return `<label class="champ-libelle">Tableau de bord<select class="champ" name="${nom}">${liste.map((t) =>
    `<option value="${t.tag}" ${t.tag === defaut ? "selected" : ""}>${echapper(t.nom)} (/${t.tag})</option>`).join("")}</select></label>`;
}

const UNITE_PERIODE = { mois: ["mois", "mois"], annee: ["an", "ans"], trimestre: ["trimestre", "trimestres"], semaine: ["semaine", "semaines"], jour: ["jour", "jours"] };
const HORIZONS = { mois: [3, 6, 12], annee: [1, 2, 3, 5], trimestre: [2, 4, 8], semaine: [4, 8, 12], jour: [7, 14, 30] };

// ================================================================ mode prévision
async function ouvrirPrevision() {
  const corps = ouvrirModale("Prévoir les prochaines périodes", chargement("Chargement des évolutions…"));
  let opts;
  try { opts = await chargerOptions(); } catch (e) { corps.innerHTML = `<p class="intro-modale">${echapper(e.message)}</p>`; return; }
  const f = el("form", "form-modale");
  f.innerHTML = `
    <p class="intro-modale">L'agent prolonge l'historique (tendance et saisons) et donne une <strong>fourchette</strong>.
      La méthode est d'abord <strong>testée sur le passé</strong> : si elle ne fait pas mieux qu'une référence simple, il le dit et ne prévoit rien.</p>
    ${selectTableaux(opts, (t) => !t.marche)}
    <div class="champ-libelle">Quoi prévoir ?<div class="puces-choix" id="prev-series"></div></div>
    <label class="champ-libelle">Ou un autre indicateur <small>(facultatif)</small><input class="champ" name="autre" maxlength="120" placeholder="ex. nombre de commandes par mois"></label>
    <div class="deux-col">
      <label class="champ-libelle">Horizon<select class="champ" name="horizon"></select></label>
      <label class="champ-libelle">Précision <small>(facultatif)</small><input class="champ" name="precision" maxlength="200" placeholder="ex. uniquement la région West"></label>
    </div>
    <p class="note-page">Les cours de bourse et de cryptos ne se prévoient pas : utilisez « Mesurer le risque ».</p>
    <div class="pied-modale"><button type="submit" class="btn-page primaire">${icone("prevision")}<span>Lancer la prévision</span></button></div>`;
  let choisie = null;
  const majHorizon = () => {
    const p = choisie?.periodicite || "mois";
    const [u1, u2] = UNITE_PERIODE[p] || UNITE_PERIODE.mois;
    f.horizon.innerHTML = (HORIZONS[p] || HORIZONS.mois).map((h, i) => `<option value="${h}" ${i === 1 ? "selected" : ""}>${h} ${h > 1 ? u2 : u1}</option>`).join("");
  };
  const majSeries = () => {
    const t = opts.tableaux.find((x) => x.tag === f.tag.value);
    const zone = f.querySelector("#prev-series");
    zone.innerHTML = "";
    const series = (t?.series || []).filter((s) => s.prevision);
    choisie = series[0] || null;
    for (const s of series) {
      const p = el("button", "puce-choix" + (s === choisie ? " choisie" : ""), echapper(s.libelle));
      p.type = "button";
      p.addEventListener("click", () => {
        zone.querySelectorAll(".puce-choix").forEach((x) => x.classList.remove("choisie"));
        p.classList.add("choisie");
        choisie = s;
        f.autre.value = "";
        majHorizon();
      });
      zone.append(p);
    }
    if (!series.length) zone.append(el("small", "note-page", "Aucune évolution configurée : décrivez l'indicateur ci-dessous."));
    majHorizon();
  };
  f.tag.addEventListener("change", majSeries);
  f.autre.addEventListener("input", () => { if (f.autre.value.trim()) f.querySelectorAll("#prev-series .puce-choix").forEach((x) => x.classList.remove("choisie")); });
  majSeries();
  f.addEventListener("submit", (e) => {
    e.preventDefault();
    const autre = f.autre.value.trim();
    const quoi = autre || choisie?.libelle;
    if (!quoi) { toast("Choisissez ce qu'il faut prévoir."); return; }
    const h = Number(f.horizon.value);
    const [u1, u2] = UNITE_PERIODE[autre ? "mois" : (choisie?.periodicite || "mois")] || UNITE_PERIODE.mois;
    let q = `[Mode prévision] Prévois « ${quoi} » sur ${h > 1 ? `les ${h} prochains ${u2}` : `le prochain ${u1}`}, avec la fourchette et la fiabilité.`;
    if (f.precision.value.trim()) q += ` ${f.precision.value.trim()}`;
    envoyerDemande(f.tag.value, q);
  });
  corps.innerHTML = "";
  corps.append(f);
}

// ================================================================ mode simulation « et si… »
const EXEMPLES_SIMULATION = {
  superstore: ["les remises baissaient de 5 points (volumes inchangés)", "les ventes de la catégorie Furniture augmentaient de 10 %",
    "on arrêtait de vendre les produits vendus à perte", "les frais de livraison faisaient baisser le profit de 2 % sur chaque commande"],
  electronics: ["le prix des produits augmentait de 5 % (affaires gagnées inchangées)", "les affaires en cours (Engaging) étaient gagnées à 50 %",
    "le taux de conversion progressait de 5 points"],
  cancers: ["l'incidence des cancers du poumon baissait de 10 %", "le nombre de cas chez les plus de 65 ans augmentait de 5 %"],
};
async function ouvrirSimulation() {
  const corps = ouvrirModale("Simuler un scénario « et si… »", chargement("Chargement…"));
  let opts;
  try { opts = await chargerOptions(); } catch (e) { corps.innerHTML = `<p class="intro-modale">${echapper(e.message)}</p>`; return; }
  const f = el("form", "form-modale");
  f.innerHTML = `
    <p class="intro-modale">L'agent applique votre hypothèse aux <strong>données réelles</strong> et compare la situation actuelle au scénario
      (tableau Actuel / Scénario / écart). Tout le reste est supposé inchangé : c'est un calcul, pas une prévision.</p>
    ${selectTableaux(opts, () => true)}
    <label class="champ-libelle">Et si…<textarea class="champ" name="hypothese" rows="2" maxlength="300" required placeholder="ex. les remises baissaient de 5 points"></textarea></label>
    <div class="champ-libelle">Exemples<div class="puces-choix" id="sim-exemples"></div></div>
    <div class="pied-modale"><button type="submit" class="btn-page primaire">${icone("baguette")}<span>Lancer la simulation</span></button></div>`;
  const majExemples = () => {
    const zone = f.querySelector("#sim-exemples");
    zone.innerHTML = "";
    const ex = EXEMPLES_SIMULATION[f.tag.value] || ["le chiffre d'affaires augmentait de 10 %", "les volumes baissaient de 5 %"];
    f.hypothese.placeholder = "ex. " + ex[0];
    for (const x of ex) {
      const p = el("button", "puce-choix", echapper(x));
      p.type = "button";
      p.addEventListener("click", () => { f.hypothese.value = x; f.hypothese.focus(); });
      zone.append(p);
    }
  };
  f.tag.addEventListener("change", majExemples);
  majExemples();
  f.addEventListener("submit", (e) => {
    e.preventDefault();
    const h = f.hypothese.value.trim().replace(/^(et\s+)?si\s+/i, "").replace(/[ ?.]+$/, "");
    if (!h) return;
    envoyerDemande(f.tag.value, `[Mode simulation] Et si ${h} ? Calcule l'effet sur les indicateurs clés et précise les hypothèses.`);
  });
  corps.innerHTML = "";
  corps.append(f);
  f.hypothese.focus();
}

// ================================================================ mesure du risque (actions, cryptos)
const EXEMPLES_ACTIFS = { nasdaq: "NVDA, MSFT, AAPL", crypto: "Bitcoin, Ethereum", bourse: "ex. Apple", listes: "ex. Tesla", marches: "Apple" };
async function ouvrirRisque() {
  const corps = ouvrirModale("Mesurer le risque d'une action ou d'une crypto", chargement("Chargement…"));
  let opts;
  try { opts = await chargerOptions(); } catch (e) { corps.innerHTML = `<p class="intro-modale">${echapper(e.message)}</p>`; return; }
  const f = el("form", "form-modale");
  f.innerHTML = `
    <p class="intro-modale">Un cours de bourse ne se prévoit pas de façon fiable : l'agent ne donne <strong>aucun prix futur</strong>.
      Il mesure le risque sur l'historique : volatilité, variation habituelle sur un mois, perte possible d'un jour, plus forte baisse depuis un sommet.</p>
    ${selectTableaux(opts, (t) => t.marche)}
    <label class="champ-libelle">Action(s) ou crypto(s) <small>(plusieurs : séparées par des virgules, pour les comparer)</small>
      <input class="champ" name="actifs" maxlength="200" required></label>
    <div class="pied-modale"><button type="submit" class="btn-page primaire">${icone("risque")}<span>Mesurer le risque</span></button></div>`;
  const majExemple = () => { f.actifs.placeholder = "ex. " + (EXEMPLES_ACTIFS[f.tag.value] || "Apple").replace(/^ex\. /, ""); };
  f.tag.addEventListener("change", majExemple);
  majExemple();
  f.addEventListener("submit", (e) => {
    e.preventDefault();
    const a = f.actifs.value.trim();
    if (!a) return;
    const plusieurs = a.includes(",");
    envoyerDemande(f.tag.value, `[Mode risque] Mesure le risque ${plusieurs ? "et compare" : "de"} ${a} : volatilité, variation habituelle sur un mois, plus forte baisse (cours quotidiens, sans prix futur).`);
  });
  corps.innerHTML = "";
  corps.append(f);
  f.actifs.focus();
}

// ================================================================ partage en lecture seule
async function ouvrirPartage() {
  if (!etat.courante) return;
  const corps = ouvrirModale("Partager la conversation", chargement("Création du lien…"));
  try {
    const r = await apiJson(`/api/conversations/${etat.courante.id}/partage`, { method: "POST" });
    corps.innerHTML = "";
    corps.append(el("p", "intro-modale", "Toute personne qui a ce lien voit la conversation en <strong>lecture seule</strong> "
      + "(questions, réponses, graphiques), sans pouvoir poser de question. Les nouveaux échanges y apparaissent aussi."));
    const ligne = el("div", "ligne-lien");
    const champ = el("input", "champ");
    champ.readOnly = true;
    champ.value = r.url;
    champ.addEventListener("focus", () => champ.select());
    ligne.append(champ, bouton("copier", "Copier", async (b) => {
      try { await navigator.clipboard.writeText(r.url); } catch (_) { champ.select(); document.execCommand("copy"); }
      b.querySelector("span").textContent = "Copié !";
      setTimeout(() => { b.querySelector("span").textContent = "Copier"; }, 1800);
    }, "btn-page primaire"));
    const pied = el("div", "pied-modale");
    const ouvrirLien = el("a", "btn-page", `${icone("lien")}<span>Ouvrir</span>`);
    ouvrirLien.href = r.url;
    ouvrirLien.target = "_blank";
    ouvrirLien.rel = "noopener";
    pied.append(bouton("croix", "Désactiver le lien", async () => {
      try {
        await api(`/api/conversations/${etat.courante.id}/partage`, { method: "DELETE" });
        fermerModale();
        toast("Lien désactivé : il ne fonctionne plus.", "info");
      } catch (e) { toast(e.message); }
    }, "btn-page danger"), ouvrirLien);
    corps.append(ligne, pied);
  } catch (e) { corps.innerHTML = `<p class="intro-modale">${echapper(e.message)}</p>`; }
}

// ================================================================ options des tableaux (KPI, séries...) mises en cache
let optionsRapport = null;
async function chargerOptions() {
  optionsRapport = optionsRapport || await apiJson("/api/rapports/options");
  return optionsRapport;
}

// ================================================================ mode comparaison
async function ouvrirComparaison() {
  const corps = ouvrirModale("Comparer deux périodes ou deux éléments", chargement("Chargement des indicateurs…"));
  let opts;
  try { opts = await chargerOptions(); } catch (e) { corps.innerHTML = `<p class="intro-modale">${echapper(e.message)}</p>`; return; }
  const actifs = etat.courante?.tags || [];
  const f = el("form", "form-modale");
  f.innerHTML = `
    <p class="intro-modale">L'agent calcule les mêmes indicateurs pour A et B, puis affiche un tableau avec les écarts.</p>
    <label class="champ-libelle">Tableau de bord<select class="champ" name="tag">${opts.tableaux.map((t) =>
      `<option value="${t.tag}" ${t.tag === (actifs[0] || "") ? "selected" : ""}>${echapper(t.nom)} (/${t.tag})</option>`).join("")}</select></label>
    <div class="segmente" role="radiogroup">
      <label><input type="radio" name="genre" value="periode" checked><span>Deux périodes</span></label>
      <label><input type="radio" name="genre" value="element"><span>Deux éléments (région, produit, action…)</span></label>
    </div>
    <div class="deux-col">
      <label class="champ-libelle">A<input class="champ" name="a" required maxlength="80"></label>
      <label class="champ-libelle">B<input class="champ" name="b" required maxlength="80"></label>
    </div>
    <div class="champ-libelle">Indicateurs à comparer <small>(facultatif : sinon l'agent choisit les plus pertinents)</small>
      <div class="puces-choix" id="cmp-kpi"></div></div>
    <label class="champ-libelle">Précision <small>(facultatif)</small><input class="champ" name="precision" maxlength="200"
      placeholder="ex. uniquement la catégorie Technology"></label>
    <div class="pied-modale"><button type="submit" class="btn-page primaire">${icone("comparer")}<span>Lancer la comparaison</span></button></div>`;
  const majChamps = () => {
    const periode = f.genre.value === "periode";
    f.a.placeholder = periode ? "ex. 2023, ou janvier 2024" : "ex. West";
    f.b.placeholder = periode ? "ex. 2024, ou février 2024" : "ex. East";
    const t = opts.tableaux.find((x) => x.tag === f.tag.value);
    const zone = f.querySelector("#cmp-kpi");
    zone.innerHTML = "";
    const noms = [...new Set([...(t?.kpi || []).filter((k) => !["texte", "date"].includes(k.format)).map((k) => k.libelle),
      ...(t?.series || []).map((s) => s.libelle)])];
    for (const n of noms.slice(0, 14)) {
      const p = el("button", "puce-choix", echapper(n));
      p.type = "button";
      p.addEventListener("click", () => p.classList.toggle("choisie"));
      zone.append(p);
    }
  };
  f.tag.addEventListener("change", majChamps);
  for (const r of f.querySelectorAll("[name=genre]")) r.addEventListener("change", majChamps);
  majChamps();
  f.addEventListener("submit", (e) => {
    e.preventDefault();
    const tag = f.tag.value, a = f.a.value.trim(), b = f.b.value.trim();
    if (!a || !b) return;
    const indics = [...f.querySelectorAll(".puce-choix.choisie")].map((x) => x.textContent);
    const quoi = f.genre.value === "periode" ? `la période « ${a} » et la période « ${b} »` : `« ${a} » et « ${b} »`;
    let q = `[Mode comparaison] Compare ${quoi}`;
    q += indics.length ? ` sur ces indicateurs : ${indics.join(", ")}.` : " sur les indicateurs les plus pertinents.";
    if (f.precision.value.trim()) q += ` ${f.precision.value.trim()}`;
    fermerModale();
    retourConversation();
    envoyer(actifs.includes(tag) ? q : `/${tag} ${q}`);
  });
  corps.innerHTML = "";
  corps.append(f);
  f.a.focus();
}

// ================================================================ dictée vocale
let dictee = null;
function basculerDictee() {
  if (dictee) { dictee.stop(); return; }
  const SR = window.SpeechRecognition || window.webkitSpeechRecognition;
  if (!SR) { toast("La dictée n'est pas prise en charge par ce navigateur (essayez Chrome ou Edge)."); return; }
  const r = new SR();
  r.lang = "fr-FR";
  r.interimResults = true;
  r.continuous = false;
  const champ = $("#saisie");
  const base = champ.value.trim() ? champ.value.replace(/\s*$/, " ") : "";
  const btn = $("#btn-micro");
  r.onresult = (e) => {
    let t = "";
    for (const res of e.results) t += res[0].transcript;
    champ.value = base + t;
    ajusterSaisie();
  };
  r.onerror = (e) => {
    if (e.error === "not-allowed" || e.error === "service-not-allowed") toast("Micro refusé : autorisez-le dans les réglages du navigateur.");
    else if (!["no-speech", "aborted"].includes(e.error)) toast("Dictée interrompue. Réessayez.");
  };
  r.onend = () => {
    dictee = null;
    btn.classList.remove("ecoute");
    btn.title = "Dicter la question (micro)";
    champ.focus();
  };
  dictee = r;
  btn.classList.add("ecoute");
  btn.title = "J'écoute… cliquez pour arrêter";
  try { r.start(); } catch (_) { r.onend(); }
}

// ================================================================ alertes
async function verifierAlertes(notifier = false) {
  let liste;
  try { liste = await apiJson("/api/alertes"); } catch (_) { return null; }
  const declenchees = liste.filter((a) => a.declenchee);
  const badge = $("#nb-alertes");
  badge.hidden = !declenchees.length;
  badge.textContent = declenchees.length;
  const vues = new Set(JSON.parse(localStorage.getItem("agentpbi_alertes_vues") || "[]"));
  if (notifier) {
    for (const a of declenchees.filter((x) => !vues.has(x.id))) {
      toast(`Alerte · ${a.nom} : « ${a.libelle} » ${a.condition_txt} ${a.seuil_txt} (valeur : ${a.valeur_txt}).`, "alerte");
    }
  }
  // on retient les alertes actuellement déclenchées : une alerte revenue à la normale pourra notifier à nouveau
  localStorage.setItem("agentpbi_alertes_vues", JSON.stringify(declenchees.map((a) => a.id)));
  return liste;
}

// saisie d'un seuil en français : « 1 234,5 », « 2,5 M », « 3 Md », « -5 % »
function lireSeuil(texte, enPourcentage) {
  let t = String(texte).trim().replace(/[\s  ]/g, "").replace("−", "-").replace(",", ".").replace(/[$€%]/g, "");
  const m = t.match(/^([-+]?\d*\.?\d+)(k|m|md|g|bn|t)?$/i);
  if (!m) return null;
  const mult = { k: 1e3, m: 1e6, md: 1e9, g: 1e9, bn: 1e12, t: 1e12 }[(m[2] || "").toLowerCase()] || 1;
  const v = parseFloat(m[1]) * mult;
  return enPourcentage ? v / 100 : v;
}

// ================================================================ page Catalogue
const cacheCatalogue = {};
function rendreCatalogue(corps) {
  const grille = el("div", "grille-catalogue");
  corps.append(grille);
  for (const tb of etat.infos.tableaux) {
    const carte = el("article", "carte-catalogue");
    carte.style.setProperty("--couleur-tableau", couleurTheme(tb.tag));
    carte.innerHTML = `<header><span class="pastille" style="background:${couleur(tb.tag)}">${sigle(tb.tag)}</span>
      <div><h2>${echapper(tb.nom)}</h2><small>/${echapper(tb.tag)}${tb.date ? ` · données du ${new Date(tb.date).toLocaleDateString("fr-FR")}` : ""}</small></div></header>`;
    const contenu = el("div", "contenu-catalogue");
    contenu.append(chargement("Calcul des KPI…"));
    carte.append(contenu);
    const actions = el("div", "actions-catalogue");
    actions.append(
      bouton("bulles", "Interroger", async () => { try { await creer([tb.tag]); $("#saisie").focus(); } catch (e) { toast(e.message); } }, "btn-page primaire"),
      bouton("boussole", "Que demander ?", () => ouvrirGuide(tb.tag)),
      bouton("rapport", "Rapport", () => { etatPages.rapportTags = [tb.tag]; allerA("rapport"); }),
      bouton("cloche", "Alerte", () => { etatPages.alerteTag = tb.tag; allerA("alertes"); }));
    carte.append(actions);
    grille.append(carte);
    (cacheCatalogue[tb.tag] ? Promise.resolve(cacheCatalogue[tb.tag]) : apiJson(`/api/catalogue/${tb.tag}`))
      .then((d) => { cacheCatalogue[tb.tag] = d; remplirCarteCatalogue(contenu, d, tb.tag); })
      .catch((e) => { contenu.innerHTML = `<p class="note-page">Indisponible : ${echapper(e.message)}</p>`; });
  }
}

function remplirCarteCatalogue(contenu, d, tag) {
  contenu.innerHTML = "";
  if (d.a_savoir) contenu.append(el("p", "a-savoir", echapper(d.a_savoir)));
  const tuiles = el("div", "tuiles-catalogue");
  for (const v of (d.valeurs || []).filter((x) => !x.erreur).slice(0, 4)) {
    const sens = v.delta_brut > 0 ? "hausse" : v.delta_brut < 0 ? "baisse" : "";
    tuiles.append(el("div", "tuile-mini", `<span class="lib" title="${echapper(v.explication || v.libelle)}">${echapper(v.libelle)}</span>
      <strong title="${echapper(v.valeur)}">${echapper(v.valeur)}</strong>
      ${v.delta ? `<span class="delta ${sens}">${sens ? icone(sens) : ""}${echapper(v.delta)}</span>` : v.detail ? `<span class="det">${echapper(v.detail)}</span>` : ""}`));
  }
  contenu.append(tuiles);

  const series = (d.series || []).filter((s) => !s.erreur && s.valeurs.filter((x) => x != null).length > 1);
  if (series.length) {
    const bloc = el("div", "serie-catalogue");
    const onglets = el("div", "onglets-mini");
    const titre = el("div", "titre-serie");
    const zone = el("div", "graphique-mini");
    const lecture = el("p", "lecture-mini");
    const avenir = el("div", "avenir-mini");
    const montrer = (i) => {
      const s = series[i];
      [...onglets.children].forEach((b, j) => b.classList.toggle("actif", i === j));
      const n = s.valeurs.length - 1;
      const enCours = s.prevision?.exclu && s.prevision.exclu === s.etiquettes[n];
      titre.innerHTML = `<span>${echapper(s.libelle)}${s.prevision && s.valeurs.length > 37 ? ` <em class="zoom-mini">3 dernières années + prévision</em>` : ""}</span><strong>${echapper(s.affichees[n])}</strong><small>${echapper(s.etiquettes[n])}${enCours ? " (en cours)" : ""}</small>`;
      lecture.textContent = s.lectures?.[0] || "";
      avenir.innerHTML = "";
      avenir.hidden = true;
      if (s.prevision) {
        avenir.hidden = false;
        avenir.innerHTML = `<span class="badge-analyse">${icone("prevision")}Prévision · fiabilité ${echapper(s.prevision.niveau)}</span>
          <span>${echapper(s.prevision.lecture)}</span>`;
        avenir.title = `Testée sur le passé : erreur moyenne ${s.prevision.erreur_txt}. Pointillés = prévision, bande = fourchette (8 chances sur 10).`;
      } else if (s.risque) {
        avenir.hidden = false;
        avenir.innerHTML = `<span class="badge-analyse risque-${echapper(s.risque.niveau.replace(/\s+/g, "-"))}">${icone("risque")}Risque ${echapper(s.risque.niveau)}</span>
          <span>${echapper(s.risque.lectures[1] || s.risque.lectures[0])}</span>`;
        avenir.title = "Mesure du risque passé, pas une prévision du prix futur.";
      } else if (s.prevision_note) {
        avenir.hidden = false;
        avenir.innerHTML = `<span class="badge-analyse neutre">${icone("prevision")}Pas de prévision fiable</span>`;
        avenir.title = s.prevision_note;
      }
      dessinerSerieMini(zone, s, tag);
    };
    if (series.length > 1) series.forEach((s, i) => onglets.append(bouton("", s.libelle, () => montrer(i), "onglet-mini")));
    bloc.append(onglets, titre, zone, lecture, avenir);
    contenu.append(bloc);
    requestAnimationFrame(() => montrer(0));
  }

  const rep = (d.repartitions || []).find((r) => !r.erreur && r.valeurs.length);
  if (rep) {
    const bloc = el("div", "repartition-catalogue");
    bloc.append(el("div", "titre-serie", `<span>${echapper(rep.libelle)}</span><small>${rep.valeurs.length > 5 ? "5 premiers" : ""}</small>`));
    const max = Math.max(...rep.valeurs.slice(0, 5).map((v) => Math.abs(v || 0))) || 1;
    for (let i = 0; i < Math.min(5, rep.valeurs.length); i++) {
      const v = rep.valeurs[i] || 0;
      bloc.append(el("div", "barre-mini" + (v < 0 ? " negatif" : ""), `<span class="cat" title="${echapper(rep.etiquettes[i])}">${echapper(rep.etiquettes[i])}</span>
        <span class="piste"><i style="width:${Math.max(2, (Math.abs(v) / max) * 100).toFixed(1)}%"></i></span>
        <span class="val">${echapper(rep.affichees[i])}</span>`));
    }
    contenu.append(bloc);
  }
}

function dessinerSerieMini(zone, s, tag) {
  if (!window.Plotly) { zone.textContent = "Graphique indisponible."; return; }
  const T = themeGraphique();
  const c = couleurTheme(tag);
  const p = s.prevision;
  let x = s.etiquettes, y = s.valeurs, aff = s.affichees;
  // la période en cours (incomplète) n'est pas tracée quand une prévision prend le relais
  if (p?.exclu && x[x.length - 1] === p.exclu) { x = x.slice(0, -1); y = y.slice(0, -1); aff = aff.slice(0, -1); }
  // avec une prévision : zoom sur les 36 dernières périodes pour qu'elle reste lisible
  if (p && x.length > 36) { x = x.slice(-36); y = y.slice(-36); aff = aff.slice(-36); }
  const traces = [{
    type: "scatter", mode: "lines", x, y, customdata: aff,
    hovertemplate: "%{x}<br><b>%{customdata}</b><extra></extra>", line: { color: c, width: 2, shape: "spline", smoothing: 0.4 },
    fill: "tozeroy", fillcolor: c + "1f",
  }];
  if (p) {
    const px = [x[x.length - 1], ...p.etiquettes];
    const y0 = y[y.length - 1];
    traces.push(
      { type: "scatter", mode: "lines", x: px, y: [y0, ...p.haut], line: { width: 0, color: c }, hoverinfo: "skip" },
      { type: "scatter", mode: "lines", x: px, y: [y0, ...p.bas], line: { width: 0, color: c }, fill: "tonexty", fillcolor: c + "33", hoverinfo: "skip" },
      { type: "scatter", mode: "lines+markers", x: px, y: [y0, ...p.central], line: { color: c, width: 2, dash: "dot" }, marker: { size: 4, color: c },
        customdata: [aff[aff.length - 1], ...p.affichees.map((v, i) => `${v} prévu (entre ${p.bas_txt[i]} et ${p.haut_txt[i]})`)],
        hovertemplate: "%{x}<br><b>%{customdata}</b><extra></extra>" });
  }
  Plotly.newPlot(zone, traces, {
    height: 150, margin: { l: 4, r: 4, t: 6, b: 4 }, paper_bgcolor: "rgba(0,0,0,0)", plot_bgcolor: "rgba(0,0,0,0)",
    font: { family: "Inter, system-ui, sans-serif", color: T.texte2, size: 11 }, showlegend: false,
    xaxis: { showgrid: false, nticks: 5, automargin: true, linecolor: T.zero, tickfont: { color: T.texte2 }, type: "category" },
    yaxis: { gridcolor: T.grille, zeroline: false, showticklabels: false, nticks: 4 },
    hoverlabel: { bgcolor: T.bulle, bordercolor: c, font: { color: T.texte } },
  }, { displayModeBar: false, responsive: true });
}

// ================================================================ page Favoris
async function rendrePageFavoris(corps) {
  corps.append(chargement("Chargement des favoris…"));
  let liste;
  try { liste = await apiJson("/api/favoris"); } catch (e) { corps.innerHTML = `<p class="note-page">${echapper(e.message)}</p>`; return; }
  corps.innerHTML = "";
  if (!liste.length) {
    corps.append(etatVide("etoile", "Aucune réponse épinglée",
      `Cliquez sur l'étoile ${icone("etoile")} en haut d'une réponse de l'agent pour la retrouver ici.`));
    return;
  }
  const zone = el("div", "liste-favoris");
  for (const f of liste) {
    const c = el("article", "carte-favori");
    c.append(el("header", "", `<div><h2>${echapper(f.question || "Réponse de l'agent")}</h2>
      <small>${echapper(f.conversation || "")} · ${echapper(dateHeure(f.cree))}${f.tags?.length ? " · " + f.tags.map((t) => "/" + echapper(t)).join(" ") : ""}</small></div>`));
    const texte = (f.contenu || "").replace(/^\s*\*\*(Interprétation|À retenir)\s*:?\*\*\s*:?\s*$/gim, "\n#### $1\n");
    const md_ = el("div", "md replie", md(texte));
    habillerTableaux(md_, f);
    c.append(md_);
    const pied = el("div", "actions-catalogue");
    const plus = bouton("chevron", "Voir tout", (b) => {
      const replie = md_.classList.toggle("replie");
      b.querySelector("span").textContent = replie ? "Voir tout" : "Réduire";
    });
    pied.append(plus,
      bouton("bulles", "Ouvrir la conversation", () => ouvrir(f.conversation_id), "btn-page primaire"),
      bouton("telecharger", "Résumé", () => choisirFormat({
        titre: "Résumé de cette réponse", intro: "La question, la réponse, ses graphiques et le détail du calcul. Choisissez le format :",
        chemin: (x) => `/api/messages/${f.id}/resume?format=${x}`,
        nom: (x) => `resume-${nomFichier(f.question || "reponse")}-${horodatageFichier(f.cree)}.${x}`,
      })),
      bouton("croix", "Retirer", async () => {
        try {
          await api(`/api/messages/${f.id}/favori`, { method: "PUT", body: JSON.stringify({ favori: false }) });
          const m = etat.messages.find((x) => x.id === f.id);
          if (m) m.favori = null;
          c.remove();
          if (!zone.children.length) { corps.innerHTML = ""; rendrePageFavoris(corps); }
        } catch (e) { toast(e.message); }
      }, "btn-page discret"));
    c.append(pied);
    zone.append(c);
    requestAnimationFrame(() => { if (md_.scrollHeight <= md_.clientHeight + 4) plus.hidden = true; });
  }
  corps.append(zone);
}

// ================================================================ page Rapports (constructeur)
const choixRapport = { tags: new Set(), detail: {}, sections: null, format: "pdf", titre: "", pour: "" };

async function rendreRapport(corps) {
  corps.append(chargement("Chargement des indicateurs disponibles…"));
  let opts;
  try { opts = await chargerOptions(); } catch (e) { corps.innerHTML = `<p class="note-page">${echapper(e.message)}</p>`; return; }
  corps.innerHTML = "";
  const R = choixRapport;
  if (!R.sections) R.sections = new Set(opts.sections.filter((s) => s.defaut).map((s) => s.id));
  if (etatPages.rapportTags) { R.tags = new Set(etatPages.rapportTags); etatPages.rapportTags = null; }
  else if (!R.tags.size && etat.courante?.tags?.length) R.tags = new Set(etat.courante.tags);
  const detailDe = (t) => {
    if (!R.detail[t.tag]) R.detail[t.tag] = {
      kpi: new Set(t.kpi.map((k) => k.libelle)), series: new Set(t.series.map((s) => s.id)), repartitions: new Set(t.repartitions.map((r) => r.id)),
    };
    return R.detail[t.tag];
  };

  const mise = el("div", "constructeur");
  const etapes = el("div", "etapes-rapport");
  const recap = el("aside", "recap-rapport");
  mise.append(etapes, recap);
  corps.append(mise);

  // 1. tableaux
  const e1 = etapeRapport(1, "Tableaux de bord", "Un ou plusieurs : le rapport les présente l'un après l'autre.");
  const choixTb = el("div", "choix-tableaux");
  for (const t of opts.tableaux) {
    const b = el("button", "choix-tableau" + (R.tags.has(t.tag) ? " choisi" : ""),
      `<span class="pastille" style="background:${couleur(t.tag)}">${sigle(t.tag)}</span><span class="txt"><strong>${echapper(t.nom)}</strong>
       <small>${t.kpi.length} KPI · ${t.series.length} évolution(s) · ${t.repartitions.length} répartition(s)</small></span><span class="coche">${icone("valide")}</span>`);
    b.type = "button";
    b.setAttribute("aria-pressed", String(R.tags.has(t.tag)));
    b.addEventListener("click", () => {
      R.tags.has(t.tag) ? R.tags.delete(t.tag) : R.tags.add(t.tag);
      b.classList.toggle("choisi", R.tags.has(t.tag));
      b.setAttribute("aria-pressed", String(R.tags.has(t.tag)));
      rendreDetail();
      majRecap();
    });
    choixTb.append(b);
  }
  e1.append(choixTb);

  // 2. contenu de chaque tableau
  const e2 = etapeRapport(2, "Ce que vous voulez afficher", "Tout est coché par défaut : décochez ce qui ne doit pas apparaître.");
  const zoneDetail = el("div", "detail-rapport");
  e2.append(zoneDetail);
  const groupe = (titre, items, ensemble, cle) => {
    const g = el("fieldset", "groupe-coches");
    const leg = el("legend", "", `<span>${echapper(titre)}</span>`);
    const tout = el("button", "lien-mini", "tout");
    const rien = el("button", "lien-mini", "aucun");
    tout.type = rien.type = "button";
    leg.append(tout, rien);
    g.append(leg);
    const cases = [];
    for (const it of items) {
      const l = el("label", "coche-ligne", `<input type="checkbox" ${ensemble.has(it[cle]) ? "checked" : ""}><span>${echapper(it.libelle)}</span>`);
      if (it.explication) l.title = it.explication;
      const c = l.querySelector("input");
      c.addEventListener("change", () => { c.checked ? ensemble.add(it[cle]) : ensemble.delete(it[cle]); majRecap(); });
      cases.push([c, it[cle]]);
      g.append(l);
    }
    const tous = (oui) => { for (const [c, v] of cases) { c.checked = oui; oui ? ensemble.add(v) : ensemble.delete(v); } majRecap(); };
    tout.addEventListener("click", () => tous(true));
    rien.addEventListener("click", () => tous(false));
    if (!items.length) g.append(el("small", "note-page", "Aucune pour ce tableau."));
    return g;
  };
  function rendreDetail() {
    zoneDetail.innerHTML = "";
    const choisis = opts.tableaux.filter((t) => R.tags.has(t.tag));
    if (!choisis.length) { zoneDetail.append(el("p", "note-page", "Choisissez au moins un tableau de bord ci-dessus.")); return; }
    for (const t of choisis) {
      const d = detailDe(t);
      const bloc = el("details", "bloc-detail-rapport");
      bloc.open = choisis.length <= 2;
      bloc.append(el("summary", "", `<span class="pastille" style="background:${couleur(t.tag)}">${sigle(t.tag)}</span><strong>${echapper(t.nom)}</strong><small class="compte"></small>`));
      const grille = el("div", "grille-coches");
      grille.append(
        groupe("Indicateurs clés (KPI)", t.kpi, d.kpi, "libelle"),
        groupe("Évolutions (courbes)", t.series.map((x) => ({ ...x, libelle: x.libelle + (R.sections.has("perspectives") && (x.prevision || x.risque) ? (x.prevision ? " · + prévision" : " · + risque") : "") })), d.series, "id"),
        groupe("Répartitions (classements)", t.repartitions, d.repartitions, "id"));
      bloc.append(grille);
      zoneDetail.append(bloc);
    }
  }

  // 3. sections
  const e3 = etapeRapport(3, "Sections du rapport", "La structure du document, dans cet ordre.");
  const zs = el("div", "grille-sections");
  for (const s of opts.sections) {
    const l = el("label", "carte-section", `<input type="checkbox" ${R.sections.has(s.id) ? "checked" : ""}>
      <span><strong>${echapper(s.libelle)}</strong><small>${echapper(s.description)}</small></span>`);
    l.querySelector("input").addEventListener("change", (e) => {
      e.target.checked ? R.sections.add(s.id) : R.sections.delete(s.id);
      if (s.id === "perspectives") rendreDetail();
      majRecap();
    });
    zs.append(l);
  }
  e3.append(zs);

  // 4. présentation et format
  const e4 = etapeRapport(4, "Présentation et format", "Le titre et le destinataire figurent sur la page de garde.");
  const champs = el("div", "deux-col");
  champs.innerHTML = `<label class="champ-libelle">Titre<input class="champ" id="rap-titre" maxlength="120" placeholder="Rapport de performance — ${new Date().toLocaleDateString("fr-FR", { month: "long", year: "numeric" })}"></label>
    <label class="champ-libelle">Préparé pour <small>(facultatif)</small><input class="champ" id="rap-pour" maxlength="120" placeholder="ex. Direction commerciale"></label>`;
  champs.querySelector("#rap-titre").value = R.titre;
  champs.querySelector("#rap-pour").value = R.pour;
  champs.querySelector("#rap-titre").addEventListener("input", (e) => { R.titre = e.target.value; majRecap(); });
  champs.querySelector("#rap-pour").addEventListener("input", (e) => { R.pour = e.target.value; });
  e4.append(champs, grilleFormats({ html: "Page autonome, imprimable", xlsx: "KPI et données en feuilles de calcul" }, R.format, (f) => { R.format = f; majRecap(); }));
  etapes.append(e1, e2, e3, e4);

  // récapitulatif + génération
  function majRecap() {
    const choisis = opts.tableaux.filter((t) => R.tags.has(t.tag));
    let nk = 0, ns = 0, nr = 0;
    for (const t of choisis) {
      const d = detailDe(t);
      nk += d.kpi.size; ns += d.series.size; nr += d.repartitions.size;
      const s = zoneDetail.querySelector(`details:nth-of-type(${choisis.indexOf(t) + 1}) .compte`);
      if (s) s.textContent = `${d.kpi.size} KPI · ${d.series.size} évolution(s) · ${d.repartitions.size} répartition(s)`;
    }
    const fmt = FORMATS_DOC.find((x) => x.id === R.format);
    recap.innerHTML = `<h3>${icone("rapport")} Votre rapport</h3>
      <p class="titre-recap">${echapper(R.titre.trim() || "Rapport de performance")}</p>
      <ul>
        <li><span>Tableaux</span><strong>${choisis.length}</strong></li>
        <li><span>Indicateurs clés</span><strong>${nk}</strong></li>
        <li><span>Graphiques d'évolution</span><strong>${ns}</strong></li>
        <li><span>Répartitions</span><strong>${nr}</strong></li>
        <li><span>Sections</span><strong>${R.sections.size}</strong></li>
        <li><span>Format</span><strong>${echapper(fmt?.nom || R.format)}</strong></li>
      </ul>`;
    const pret = choisis.length && (nk + ns + nr) && R.sections.size;
    const b = bouton("telecharger", "Générer le rapport", generer, "btn-page primaire large");
    b.disabled = !pret;
    recap.append(b);
    recap.append(el("p", "note-page", !choisis.length ? "Choisissez au moins un tableau de bord."
      : !(nk + ns + nr) ? "Cochez au moins un indicateur, une évolution ou une répartition."
      : !R.sections.size ? "Choisissez au moins une section."
      : R.sections.has("synthese_ia") ? "Génération : 10 à 40 s (la synthèse est rédigée par l'IA, à partir des chiffres calculés)." : "Génération : quelques secondes."));
  }
  async function generer(b) {
    b.disabled = true;
    b.classList.add("en-cours");
    b.querySelector("span").textContent = "Génération en cours…";
    const tableauxDemandes = {};
    for (const t of opts.tableaux.filter((x) => R.tags.has(x.tag))) {
      const d = detailDe(t);
      tableauxDemandes[t.tag] = { kpi: [...d.kpi], series: [...d.series], repartitions: [...d.repartitions] };
    }
    const demande = { titre: R.titre.trim(), pour: R.pour.trim(), format: R.format, sections: opts.sections.map((s) => s.id).filter((id) => R.sections.has(id)), tableaux: tableauxDemandes };
    try {
      await telechargerDepuis("/api/rapports", `rapport-${nomFichier(R.titre || "tableaux-de-bord")}-${horodatageFichier()}.${R.format}`,
        { method: "POST", body: JSON.stringify(demande) });
      toast("Rapport téléchargé.", "info");
    } catch (e) { toast(e.message); }
    majRecap();
  }
  rendreDetail();
  majRecap();
}

function etapeRapport(n, titre, aide) {
  const s = el("section", "etape-rapport");
  s.append(el("header", "", `<span class="numero">${n}</span><div><h2>${echapper(titre)}</h2><p>${echapper(aide)}</p></div>`));
  return s;
}

// ================================================================ page Alertes
const CONDITIONS_ALERTE = [
  { id: "superieur", libelle: "dépasse" },
  { id: "inferieur", libelle: "passe sous" },
  { id: "variation_superieure", libelle: "a une évolution supérieure à", variation: true },
  { id: "variation_inferieure", libelle: "a une évolution inférieure à", variation: true },
  { id: "prevision_superieure", libelle: "a une prévision supérieure à", prevision: true },
  { id: "prevision_inferieure", libelle: "a une prévision inférieure à", prevision: true },
];
const UNITES = { pourcentage: "%", monnaie: "$", monnaie_abrege: "$" };

async function rendreAlertes(corps) {
  const form = el("form", "carte-page form-alerte");
  form.innerHTML = `<h2>${icone("plus")} Nouvelle alerte</h2>
    <div class="segmente" role="radiogroup" aria-label="Surveiller">
      <label><input type="radio" name="mode" value="kpi" checked><span>Valeur actuelle d'un KPI</span></label>
      <label><input type="radio" name="mode" value="prevision"><span>Prévision de la prochaine période</span></label>
    </div>
    <div class="ligne-alerte">
      <label class="champ-libelle">Tableau<select class="champ" name="tag">${etat.infos.tableaux.map((t) =>
        `<option value="${t.tag}">${echapper(t.nom)}</option>`).join("")}</select></label>
      <label class="champ-libelle">Indicateur<select class="champ" name="libelle" disabled><option>Chargement…</option></select></label>
      <label class="champ-libelle">Condition<select class="champ" name="condition">${CONDITIONS_ALERTE.map((c) =>
        `<option value="${c.id}">${echapper(c.libelle)}</option>`).join("")}</select></label>
      <label class="champ-libelle">Seuil<span class="champ-unite"><input class="champ" name="seuil" required inputmode="decimal" placeholder="ex. 1 000"><i></i></span></label>
      <button type="submit" class="btn-page primaire">${icone("cloche")}<span>Créer</span></button>
    </div>
    <p class="note-page" id="alerte-actuelle"></p>`;
  const liste = el("div", "liste-alertes");
  corps.append(form, el("h2", "titre-section-page", "Mes alertes"), liste);
  if (etatPages.alerteTag) { form.tag.value = etatPages.alerteTag; etatPages.alerteTag = null; }
  let valeurs = [];
  const modePrevision = () => form.mode.value === "prevision";

  const enPct = () => {
    const v = valeurs.find((x) => x.libelle === form.libelle.value);
    return form.condition.value.startsWith("variation") || v?.format === "pourcentage";
  };
  const majIndication = () => {
    const v = valeurs.find((x) => x.libelle === form.libelle.value);
    const prev = modePrevision();
    const variation = form.condition.value.startsWith("variation");
    for (const o of form.condition.options) {
      const c = CONDITIONS_ALERTE.find((x) => x.id === o.value);
      o.hidden = o.disabled = prev ? !c.prevision : (c.prevision || (c.variation && v?.delta_brut == null));
    }
    if (form.condition.selectedOptions[0]?.disabled) form.condition.value = prev ? "prevision_inferieure" : "superieur";
    form.querySelector(".champ-unite i").textContent = enPct() ? "%" : (UNITES[v?.format] || "");
    form.seuil.placeholder = enPct() ? "ex. -5" : "ex. 2,5 M";
    const info = form.querySelector("#alerte-actuelle");
    if (prev) {
      info.innerHTML = v?.prevision ? `Prévision actuelle : <strong>${echapper(v.prevision.affichees[0])}</strong> pour ${echapper(v.prevision.etiquettes[0])}
        (entre ${echapper(v.prevision.bas_txt[0])} et ${echapper(v.prevision.haut_txt[0])}, fiabilité ${echapper(v.prevision.niveau)}) · suffixes acceptés : k, M, Md`
        : v ? "Pas de prévision fiable pour cette évolution actuellement : l'alerte restera « Indisponible » tant que ce sera le cas." : "";
      return;
    }
    info.innerHTML = v ? `Valeur actuelle : <strong>${echapper(v.valeur)}</strong>`
      + (v.delta ? ` · évolution : <strong>${echapper(v.delta)}</strong>` : "")
      + (variation ? "" : " · suffixes acceptés : k, M, Md") : "";
  };
  const chargerKpi = async () => {
    form.libelle.disabled = true;
    if (modePrevision()) {
      try {
        const d = cacheCatalogue[form.tag.value] || await apiJson(`/api/catalogue/${form.tag.value}`);
        cacheCatalogue[form.tag.value] = d;
        valeurs = (d.series || []).filter((s) => s.prevision || s.prevision_note).map((s) => ({ libelle: s.libelle, format: s.format, prevision: s.prevision }));
        form.libelle.innerHTML = valeurs.length ? valeurs.map((v) => `<option>${echapper(v.libelle)}</option>`).join("")
          : "<option value=''>Aucune évolution prévisible (tableau de marchés ?)</option>";
        form.libelle.disabled = !valeurs.length;
      } catch (e) { form.libelle.innerHTML = "<option value=''>Indisponible</option>"; }
      majIndication();
      return;
    }
    try {
      const d = await apiJson(`/api/kpi/${form.tag.value}`);
      valeurs = d.valeurs.filter((v) => v.brut != null);
      form.libelle.innerHTML = valeurs.length ? valeurs.map((v) => `<option>${echapper(v.libelle)}</option>`).join("")
        : "<option value=''>Aucun KPI numérique</option>";
      form.libelle.disabled = !valeurs.length;
    } catch (e) { form.libelle.innerHTML = "<option value=''>Indisponible</option>"; }
    majIndication();
  };
  form.tag.addEventListener("change", chargerKpi);
  for (const r of form.querySelectorAll("[name=mode]")) r.addEventListener("change", () => {
    form.querySelector(".ligne-alerte .champ-libelle:nth-child(2)").firstChild.textContent = modePrevision() ? "Évolution" : "Indicateur";
    chargerKpi();
  });
  form.libelle.addEventListener("change", majIndication);
  form.condition.addEventListener("change", majIndication);
  form.addEventListener("submit", async (e) => {
    e.preventDefault();
    const seuil = lireSeuil(form.seuil.value, enPct());
    if (seuil == null || !form.libelle.value) { toast("Seuil invalide : saisissez un nombre (ex. 1 500, 2,5 M, -5)."); return; }
    try {
      await api("/api/alertes", { method: "POST", body: JSON.stringify({ tag: form.tag.value, libelle: form.libelle.value, condition: form.condition.value, seuil }) });
      form.seuil.value = "";
      toast("Alerte créée.", "info");
      await majListe();
    } catch (err) { toast(err.message); }
  });

  async function majListe() {
    if (!liste.children.length) liste.append(chargement("Vérification des alertes…"));
    const res = await verifierAlertes(false);
    liste.innerHTML = "";
    if (!res) { liste.append(el("p", "note-page", "Alertes indisponibles.")); return; }
    if (!res.length) {
      liste.append(etatVide("cloche", "Aucune alerte", "Créez une règle ci-dessus : le compteur du menu Alertes et une notification vous préviendront quand elle se déclenche."));
      return;
    }
    for (const a of res) {
      const statut = !a.disponible ? ["indispo", "aide", "Indisponible"] : a.declenchee ? ["declenchee", "cloche", "Déclenchée"] : ["ok", "valide", "Normale"];
      const l = el("div", `alerte-ligne ${statut[0]}`, `<span class="statut-alerte">${icone(statut[1])}${statut[2]}</span>
        <div class="txt"><strong>${echapper(a.libelle)}</strong> <span>${echapper(a.condition_txt)} ${echapper(a.seuil_txt)}</span>
        <small>${echapper(a.nom)} · ${a.condition.startsWith("prevision") ? "prévision" : "valeur actuelle"} : ${echapper(a.valeur_txt)}${a.declenchee && a.declenchee_le ? ` · depuis le ${echapper(dateHeure(a.declenchee_le))}` : ""}</small></div>`);
      l.append(boutonIcone("corbeille", "Supprimer cette alerte", async () => {
        try { await api(`/api/alertes/${a.id}`, { method: "DELETE" }); await majListe(); } catch (e) { toast(e.message); }
      }));
      liste.append(l);
    }
  }
  chargerKpi();
  majListe();
}

// ================================================================ page « Comment ça marche »
function rendreAPropos(corps) {
  const ia = etat.infos.ia || [];
  const nb = etat.infos.tableaux.length;
  corps.append(el("div", "chiffres-cles", [
    [nb, "tableaux de bord Power BI"], [13, "outils à disposition de l'agent"], [Math.max(ia.length, 1), "IA en relais"], [6, "formats d'export"],
  ].map(([n, t]) => `<div><strong>${n}</strong><span>${t}</span></div>`).join("")));

  corps.append(el("h2", "titre-section-page", "Le trajet d'une question"));
  const etapes = [
    ["bulles", "Vous posez la question", "En français, avec /tag pour choisir le tableau, à la voix, ou via le menu Analyses (comparer, prévoir, simuler, risque)."],
    ["base", "L'agent lit le contexte", "KPI du jour, tables et colonnes des fichiers, mesures DAX et requêtes Power Query du rapport."],
    ["outil", "Il calcule avec ses outils", "Requêtes SQL sur DuckDB, analyse de série, comparaison, prévision testée sur le passé, simulation, graphique : aucun chiffre « de tête »."],
    ["etincelle", "Il rédige la réponse", "Réponse directe, chiffres clés, interprétation, points à retenir, questions pour aller plus loin."],
    ["telecharger", "Vous l'exploitez", "Favoris, résumé ou rapport en PDF, Word, PowerPoint, Excel, lien de partage, alertes."],
  ];
  corps.append(el("ol", "parcours", etapes.map(([i, t, d], n) =>
    `<li><span class="num">${n + 1}</span><span class="ico-etape">${icone(i)}</span><strong>${t}</strong><p>${d}</p></li>`).join("")));

  corps.append(el("h2", "titre-section-page", "Architecture"));
  const iaListe = ia.length ? ia.map((m) => `<li>${echapper(m.nom)}${m.disponible ? "" : " <em>(en pause)</em>"}</li>`).join("") : "<li>IA configurée dans .env</li>";
  corps.append(el("div", "architecture", `
    <section><h3>${icone("base")} Sources</h3><ul>
      <li>Fichiers de données des rapports Power BI (CSV / Excel), mis à jour chaque jour</li>
      <li>Modèle sémantique : mesures DAX, tables, requêtes Power Query</li>
      <li>Fiches de KPI et analyses (YAML)</li></ul></section>
    <span class="fleche-archi" aria-hidden="true">${icone("fleche")}</span>
    <section class="coeur"><h3>${icone("robot")} Moteur</h3><ul>
      <li>Serveur FastAPI, réponses en flux</li>
      <li>Agent LangGraph et ses outils (SQL, DAX, séries, graphiques, comparaison, prévision, simulation, risque)</li>
      <li>DuckDB en lecture seule</li>
      <li>Relais d'IA, dans l'ordre :<ol>${iaListe}</ol></li></ul></section>
    <span class="fleche-archi" aria-hidden="true">${icone("fleche")}</span>
    <section><h3>${icone("graphe")} Interface</h3><ul>
      <li>Conversation, catalogue, favoris, alertes</li>
      <li>Rapports PDF, Word, PowerPoint, HTML, Markdown, Excel</li>
      <li>Lien de partage en lecture seule</li></ul></section>`));

  corps.append(el("h2", "titre-section-page", "Garde-fous"));
  const garde = [
    ["valide", "Chiffres vérifiables", "Chaque valeur vient d'un outil ; le détail du calcul (SQL) reste consultable dans le résumé."],
    ["base", "Données protégées", "DuckDB en lecture seule, sans accès réseau ni fichiers extérieurs : l'agent ne peut rien modifier."],
    ["horloge", "Usage maîtrisé", etat.infos.public ? `Démo publique : ${etat.infos.limite} questions par heure, conversations isolées par navigateur.` : "Version locale : conversations stockées sur cette machine (SQLite)."],
    ["prevision", "Prévisions honnêtes", "Chaque prévision est testée sur le passé contre une référence simple : si elle ne fait pas mieux, l'agent n'en donne pas. Jamais de prix futur pour la bourse."],
    ["etincelle", "IA de secours", "Quand le quota d'une IA est atteint, la suivante prend le relais sans interrompre la conversation."],
  ];
  corps.append(el("div", "grille-garde", garde.map(([i, t, d]) => `<div>${icone(i)}<strong>${t}</strong><p>${d}</p></div>`).join("")));

  corps.append(el("h2", "titre-section-page", "Technologies"));
  const techno = ["Python", "FastAPI", "LangGraph", "LangChain", "DuckDB", "SQLite", "pandas", "statsmodels", "Plotly", "matplotlib", "ReportLab",
    "python-docx", "python-pptx", "XlsxWriter", "JavaScript sans framework", "Web Speech API"];
  corps.append(el("div", "puces-techno", techno.map((t) => `<span>${t}</span>`).join("")));
}

// bouton « menu » des pages (mobile)
document.addEventListener("click", (e) => {
  if (e.target.closest("[data-menu]")) { e.stopPropagation(); $("#lateral").classList.toggle("ouvert"); }
}, true);
