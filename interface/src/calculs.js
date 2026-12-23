// Lectures et calculs sur les données exportées par pipeline/export_web.py.
// Les médianes ne s'additionnent pas : on lit celles du pipeline, on n'en recalcule aucune.
export const REGION = "IDF", TOUS = "Tous", TOUTE = "Toute la période";
export const SEUIL_CARTE = 10, SEUIL_CLASSEMENT = 30;

export const annees = (D) => D.meta.perimetre.annees.map(String).sort();
export const dansTerritoire = (D, i, territoire) => territoire === REGION || D.zones.dep[i] === territoire;
export const nomTerritoire = (D, code) => D.territoires.nom[D.territoires.code.indexOf(code)];

/** Indicateurs d'un territoire, ou null s'il n'y a aucune vente. */
export function territoire(D, code, type, periode) {
  const t = D.prixTerritoire[type][periode], i = D.territoires.code.indexOf(code);
  return t.n[i] == null ? null : Object.fromEntries(Object.entries(t).map(([k, v]) => [k, v[i]]));
}

export function zone(D, i, type, periode) {
  const t = D.prixZone[type][periode];
  return t.n[i] == null ? null : Object.fromEntries(Object.entries(t).map(([k, v]) => [k, v[i]]));
}

/** Zones ayant assez de ventes, de la plus chère à la moins chère. */
export function classement(D, { territoire: terr, type, periode }, seuil = SEUIL_CLASSEMENT) {
  const { n, m2 } = D.prixZone[type][periode];
  return D.zones.code.map((_, i) => i)
    .filter((i) => dansTerritoire(D, i, terr) && n[i] >= seuil)
    .sort((a, b) => m2[b] - m2[a]);
}

/** Variation de chaque zone entre deux années. Le seuil vaut pour les deux : on ne compare pas une médiane fragile. */
export function variations(D, { territoire: terr, type }, debut, fin, seuil = SEUIL_CLASSEMENT) {
  const [a, b] = [D.prixZone[type][debut], D.prixZone[type][fin]];
  const resultat = new Map();
  D.zones.code.forEach((_, i) => {
    if (dansTerritoire(D, i, terr) && a.n[i] >= seuil && b.n[i] >= seuil) resultat.set(i, b.m2[i] / a.m2[i] - 1);
  });
  return resultat;
}

/**
 * Variation à répartition des ventes fixe : sinon la médiane régionale
 * bouge dès que Paris pèse plus ou moins dans les ventes, même à prix constants.
 */
export function variationTerritoire(D, terr, type, debut, fin) {
  const codes = D.territoires.code.map((c, i) => [c, i]).filter(([c]) => (terr === REGION ? c !== REGION : c === terr));
  const types = type === TOUS ? ["Appartement", "Maison"] : [type];
  let [avant, apres] = [0, 0];
  for (const t of types) for (const [, i] of codes) {
    const [a, b, poids] = [D.prixTerritoire[t][debut]?.m2[i], D.prixTerritoire[t][fin]?.m2[i], D.prixTerritoire[t][TOUTE].n[i]];
    if (a == null || b == null) continue;
    avant += a * poids; apres += b * poids;
  }
  return avant ? apres / avant - 1 : null;
}

/** Un adversaire parlant pour une commune : la plus chère de la région, ou l'une des plus vendues de grande couronne. */
export function rival(D, i) {
  const rangs = classement(D, { territoire: REGION, type: TOUS, periode: TOUTE }), prefere = D.zones.code.indexOf("77284");
  const abordable = prefere >= 0 ? prefere : rangs.at(-1);
  return i === abordable ? rangs[0] : abordable;
}

/** Zones à portée : le prix médian au m² ne dépasse pas budget / surface. */
export function portee(D, filtres, budget, surface) {
  const zones = classement(D, filtres, SEUIL_CARTE), { m2 } = D.prixZone[filtres.type][filtres.periode];
  const plafond = budget / surface;
  return { plafond, total: zones.length, zones: zones.filter((i) => m2[i] <= plafond) };
}

/** Ramène une série à 100 à sa première valeur : on compare les rythmes, pas les niveaux. */
export const base100 = (serie) => { const depart = serie.find((v) => v != null); return serie.map((v) => (v == null ? null : (v / depart) * 100)); };

/** Moyenne glissante sur 3 mois : les médianes mensuelles sont en dents de scie. */
export const lisser = (serie, largeur = 3) => serie.map((_, i) => {
  const v = serie.slice(Math.max(0, i - largeur + 1), i + 1).filter((x) => x != null);
  return v.length ? v.reduce((s, x) => s + x, 0) / v.length : null;
});

export function csv(entetes, lignes) {
  const champ = (v) => (typeof v === "number" ? String(v).replace(".", ",") : `"${String(v ?? "").replaceAll('"', '""')}"`);
  return "\ufeff" + [entetes, ...lignes].map((l) => l.map(champ).join(";")).join("\r\n");
}
