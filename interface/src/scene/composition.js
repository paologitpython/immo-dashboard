// Une page = une composition : pour chaque commune, une position, une taille, une hauteur et une couleur.
// Le moteur fait le reste : il métamorphose la composition affichée en la suivante.
import { Color } from "three";
import { SEUIL_CARTE, classement, dansTerritoire, variations } from "../calculs.js";
import { court, eurosM2, pourcentage } from "../formats.js";
import { COULEURS, couleurPrix, rampe } from "../palette.js";

export const HAUTEUR = 1 / 560; // unités de scène par euro au m²
const PLAT = 0.12, ANGLE_OR = Math.PI * (3 - Math.sqrt(5));
const [ETEINT, STABLE, HAUSSE, BAISSE] = [COULEURS.eteint, COULEURS.stable, COULEURS.hausse, COULEURS.baisse].map((c) => new Color(c));
const REPERES = ["75104", "78646", "77284", "77288", "95127", "91223", "77186", "78517", "77379", "78361"];
/** Autres lectures du relief : la hauteur et la couleur suivent l'indicateur, de sa plus petite à sa plus grande valeur. */
export function etalonner(valeurs) {
  const [min, max] = [Math.min(...valeurs), Math.max(...valeurs)];
  return { min, max, hauteur: (v) => 1 + (v / max) * 23, couleur: (v) => rampe(max > min ? Math.log(v / min) / Math.log(max / min) : 0.5) };
}
/** Le nuage de points : surface en abscisse, prix au m² en hauteur, nombre de pièces en profondeur. */
export const NUAGE = { x: (s) => (Math.min(s, 160) / 160) * 108 - 54, y: (p) => (Math.min(p, 16000) / 16000) * 46 + 1, z: (n) => 12 - Math.min(n, 7) * 4 };

export function composer(etat, D, formes) {
  const N = D.zones.code.length, pos = new Float32Array(4 * N), col = new Float32Array(4 * N);
  const { page, territoire, type, periode } = etat, { n, m2 } = D.prixZone[type][periode];
  /** `alpha` vaut 1 pour une commune active, 0 pour une commune éteinte. */
  const poser = (i, x, z, echelle, hauteur, couleur, alpha) => {
    pos.set([x, z, echelle, Math.max(PLAT, hauteur)], 4 * i);
    col.set([couleur.r, couleur.g, couleur.b, alpha], 4 * i);
  };
  const auSol = (i, echelle = 1) => poser(i, formes[i].x, formes[i].z, echelle, PLAT, ETEINT, 0);
  const etiquettes = [];
  D.zones.code.forEach((_, i) => auSol(i));

  if (page === "ensemble" || page === "carte") {
    const zones = classement(D, etat, SEUIL_CARTE), valeurs = D.prixZone[type][periode][etat.indicateur];
    const autre = page === "ensemble" && etat.indicateur !== "m2" && zones.length ? etalonner(zones.map((i) => valeurs[i])) : null;
    for (const i of zones) poser(i, formes[i].x, formes[i].z, 1, autre ? autre.hauteur(valeurs[i]) : m2[i] * HAUTEUR, autre ? autre.couleur(valeurs[i]) : couleurPrix(m2[i]), 1);
    for (const code of REPERES) {
      const i = D.zones.code.indexOf(code);
      if (i >= 0 && dansTerritoire(D, i, territoire)) etiquettes.push({ i, texte: code === "75104" ? "Paris" : D.zones.nom[i] });
    }
  }

  if (page === "classements") {
    const rangs = classement(D, etat, etat.seuil);
    if (etat.sens === "bas") rangs.reverse();
    // Spirale de tournesol : le premier du classement au centre, les suivants autour, sans trou ni chevauchement.
    const pas = Math.min(3.4, 62 / Math.sqrt(rangs.length || 1));
    D.zones.code.forEach((_, i) => auSol(i, 0));
    rangs.forEach((i, r) => {
      const rayon = pas * Math.sqrt(r + 0.4), angle = r * ANGLE_OR;
      poser(i, rayon * Math.cos(angle), rayon * Math.sin(angle), formes[i].rayon && (pas * 0.8) / formes[i].rayon, m2[i] * HAUTEUR * 1.35, couleurPrix(m2[i]), 1);
      if (r < 5) etiquettes.push({ i, texte: `${r + 1}. ${court(D.zones.nom[i])}`, sous: eurosM2(m2[i]) });
    });
  }

  if (page === "evolution") {
    const [debut, fin] = [D.meta.perimetre.annees[0], etat.annee ?? D.meta.perimetre.annees.at(-1)].map(String);
    const ecarts = [...variations(D, etat, debut, fin)];
    for (const [i, v] of ecarts) {
      const force = Math.min(1, Math.abs(v) / 0.14);
      poser(i, formes[i].x, formes[i].z, 1, 7 + v * 48, STABLE.clone().lerp(v > 0 ? HAUSSE : BAISSE, Math.sqrt(force)), 1);
    }
    if (fin !== debut) {
      ecarts.sort((x, y) => y[1] - x[1]);
      for (const [i, v] of new Map([...ecarts.slice(0, 3), ...ecarts.slice(-3)])) etiquettes.push({ i, texte: court(D.zones.nom[i]), sous: pourcentage(v) });
    }
  }

  if (page === "statistiques") {
    for (const s of [40, 80, 120, 160]) etiquettes.push({ xyz: [NUAGE.x(s), -1.5, 14], texte: s === 160 ? "160 m² et plus" : `${s} m²` });
    for (const p of [4000, 8000, 12000, 16000]) etiquettes.push({ xyz: [-58, NUAGE.y(p), 0], texte: p === 16000 ? `${eurosM2(p)} et plus` : eurosM2(p) });
  }

  if (page === "comparer") {
    [["a", -1], ["b", 1]].forEach(([cote, signe]) => {
      const i = etat[cote];
      if (i == null || !formes[i].rayon || n[i] == null) return;
      const { bornes, rayon } = formes[i], echelle = 10 / rayon;
      // Les deux blocs se touchent exactement en x = 0, là où l'onde de choc part.
      const x = signe < 0 ? -bornes[1] * echelle - 0.25 : -bornes[0] * echelle + 0.25;
      poser(i, x, 0, echelle, m2[i] * HAUTEUR * 0.8, new Color(COULEURS[cote]), 1);
      etiquettes.push({ i, texte: court(D.zones.nom[i]), sous: eurosM2(m2[i]) });
    });
  }
  return { pos, col, etiquettes };
}

/** Cadrage de chaque page : point visé, distance, azimut et élévation en degrés. */
export function cadrer(etat, D, formes) {
  const { page, choisie } = etat;
  if (choisie != null && formes[choisie].rayon && page !== "comparer" && page !== "classements" && page !== "statistiques") {
    const m2 = D.prixZone[etat.type][etat.periode].m2[choisie] ?? 2000;
    return { cible: [formes[choisie].x, m2 * HAUTEUR * 0.75, formes[choisie].z], distance: 26 + formes[choisie].rayon * 5, azimut: 28, elevation: 36 };
  }
  if (page === "classements") return { cible: [0, 6, 0], distance: 164, azimut: 24, elevation: etat.sens === "bas" ? 48 : 27 };
  if (page === "statistiques") return { cible: [-1, 25, 0], distance: 164, azimut: 12, elevation: 8 };
  if (page === "comparer") return { cible: [0, 10, 0], distance: 84, azimut: -14, elevation: 21 };
  let [x, z, distance] = [-2, 2, 204];
  if (etat.territoire !== "IDF") {
    const f = formes.filter((g, i) => g.rayon && D.zones.dep[i] === etat.territoire);
    const [xs, zs] = [f.map((g) => g.x), f.map((g) => g.z)];
    const etendue = Math.max(Math.max(...xs) - Math.min(...xs), Math.max(...zs) - Math.min(...zs));
    [x, z, distance] = [(Math.max(...xs) + Math.min(...xs)) / 2, (Math.max(...zs) + Math.min(...zs)) / 2, 44 + etendue * 1.55];
  }
  const reglages = { ensemble: [-24, 33], carte: [16, 40], evolution: [-38, 30] }[page];
  return { cible: [x, 3, z], distance, azimut: reglages[0], elevation: reglages[1] };
}
