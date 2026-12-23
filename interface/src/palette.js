import { Color } from "three";

// Une rampe unique pour les prix, de plus en plus claire : nuit, indigo, corail, or, ivoire.
export const RAMPE = [[0, "#23286f"], [0.26, "#5440cf"], [0.48, "#bd439f"], [0.66, "#ff5d55"], [0.85, "#ffac38"], [1, "#fff1bd"]];
export const COULEURS = {
  Appartement: "#ffb347", Maison: "#58e0d0", Tous: "#c9b8ff",
  hausse: "#ffa033", baisse: "#37b6ff", stable: "#343a6b", eteint: "#10132f", a: "#ff6a5c", b: "#45dccb",
};

const stops = RAMPE.map(([t, hex]) => [t, new Color(hex)]);
/** Couleur linéaire (r, g, b) pour t entre 0 et 1. */
export function rampe(t) {
  const v = Math.max(0, Math.min(1, t));
  const i = Math.max(1, stops.findIndex(([s]) => s >= v));
  const [[ta, a], [tb, b]] = [stops[i - 1], stops[i]];
  return a.clone().lerp(b, (v - ta) / (tb - ta));
}
export const PRIX_BAS = 1500, PRIX_HAUT = 13500;
/** Position d'un prix sur la rampe, en échelle logarithmique : la grande couronne garde des nuances. */
export const niveau = (prix) => Math.log(prix / PRIX_BAS) / Math.log(PRIX_HAUT / PRIX_BAS);
export const couleurPrix = (prix) => rampe(niveau(prix));
export const degradeCss = `linear-gradient(90deg, ${RAMPE.map(([t, c]) => `${c} ${t * 100}%`).join(", ")})`;
