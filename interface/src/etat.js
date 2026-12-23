import { create } from "zustand";
import { REGION, TOUS, TOUTE } from "./calculs.js";

/** Les titres des pages restent ceux du projet ; chaque page porte en plus le nom de sa métamorphose. */
export const PAGES = [
  { id: "ensemble", titre: "Vue d'ensemble", nom: "Le Relief" },
  { id: "carte", titre: "Carte", nom: "La Marée" },
  { id: "classements", titre: "Classements", nom: "Les Sommets" },
  { id: "evolution", titre: "Évolution", nom: "Les Secousses" },
  { id: "statistiques", titre: "Statistiques", nom: "La Constellation" },
  { id: "comparer", titre: "Comparer", nom: "Collision" },
];
const depuisAdresse = () => PAGES.find((p) => p.id === location.hash.slice(1))?.id ?? "ensemble";

/** Commune sous la souris, à part : elle change sans cesse, et ne doit pas faire recalculer les pages. */
export const useSurvol = create(() => ({ zone: null }));
export const survoler = (zone) => useSurvol.getState().zone !== zone && useSurvol.setState({ zone });

export const useEtat = create((set) => ({
  page: depuisAdresse(), territoire: REGION, type: TOUS, periode: TOUTE,
  budget: 320000, surface: 70, seuil: 30, sens: "haut", annee: null, lecture: false,
  choisie: null, a: null, b: null, methode: false, reduit: false, tour: false, recentrages: 0, indicateur: "m2",
  changer: (morceau) => set(morceau),
  aller: (page) => { history.replaceState(null, "", `#${page}`); survoler(null); set({ page, choisie: null, lecture: false }); },
}));
/** Le panneau replié se rouvre le temps de lire une fiche, puis se replie. */
export const panneauOuvert = (e) => !e.reduit || e.choisie != null;
export const changer = (morceau) => useEtat.getState().changer(morceau);
export const aller = (page) => useEtat.getState().aller(page);
addEventListener("hashchange", () => useEtat.getState().page !== depuisAdresse() && aller(depuisAdresse()));
