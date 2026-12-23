// Vérifie les calculs de l'interface sur les vraies données exportées (npm test, après l'export).
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import test from "node:test";
import { REGION, TOUS, TOUTE, base100, classement, csv, lisser, portee, territoire, variationTerritoire, variations } from "../src/calculs.js";
import { versCommune } from "../src/formats.js";
import { composer } from "../src/scene/composition.js";

const D = JSON.parse(readFileSync(new URL("../public/donnees.json", import.meta.url)));
const filtres = { territoire: REGION, type: TOUS, periode: TOUTE };
const { n, m2 } = D.prixZone[TOUS][TOUTE];

test("le classement respecte le seuil et l'ordre des prix", () => {
  const rangs = classement(D, filtres, 30);
  assert.ok(rangs.length > 100);
  rangs.forEach((i, r) => { assert.ok(n[i] >= 30); if (r) assert.ok(m2[rangs[r - 1]] >= m2[i]); });
});

test("la marée recouvre exactement les communes sous budget / surface", () => {
  const p = portee(D, filtres, 320000, 70);
  assert.ok(p.zones.length > 0 && p.zones.length < p.total);
  assert.ok(p.zones.every((i) => m2[i] <= 320000 / 70));
  assert.ok(portee(D, filtres, 200000, 70).zones.length < p.zones.length);
});

test("la variation d'un département pour un seul type est celle de sa médiane", () => {
  const [a, b] = ["2021", "2025"].map((an) => territoire(D, "75", "Appartement", an).m2);
  assert.ok(Math.abs(variationTerritoire(D, "75", "Appartement", "2021", "2025") - (b / a - 1)) < 1e-12);
});

/** Paris et la Seine-et-Marne perdent 10 %, mais Paris pèse plus dans les ventes de 2025. */
const fabrique = () => {
  const serie = (n, m2) => ({ n, m2 }), vide = serie([null, null, null], [null, null, null]);
  return {
    territoires: { code: ["75", "77", "IDF"] },
    prixTerritoire: {
      Appartement: { 2021: serie([100, 300, 400], [10000, 3000, 3000]), 2025: serie([300, 100, 400], [9000, 2700, 9000]), [TOUTE]: serie([400, 400, 800], [9250, 2950, 5000]) },
      Maison: { 2021: vide, 2025: vide, [TOUTE]: vide },
    },
  };
};

test("la répartition des ventes ne change pas la variation", () => {
  for (const terr of ["IDF", "75"]) for (const type of [TOUS, "Appartement"])
    assert.ok(Math.abs(variationTerritoire(fabrique(), terr, type, "2021", "2025") + 0.1) < 1e-9);
});

test("pas de variation sans année de référence", () => {
  assert.equal(variationTerritoire(fabrique(), "IDF", TOUS, "2020", "2021"), null);
  assert.equal(variationTerritoire(fabrique(), "IDF", "Maison", "2021", "2025"), null);
});

test("aucun arrondissement parisien n'est en hausse entre 2021 et 2025", () => {
  const ecarts = [...variations(D, { territoire: "75", type: "Appartement" }, "2021", "2025").values()];
  assert.ok(ecarts.length > 10 && ecarts.every((v) => v < 0));
});

test("la base 100 part de 100 et garde les mois absents", () => {
  assert.deepEqual(base100([null, 50, null, 75]), [null, 100, null, 150]);
});

test("chaque combinaison de filtres a de quoi remplir les pages", () => {
  const annees = D.meta.perimetre.annees.map(String);
  for (const terr of D.territoires.code) for (const type of [TOUS, "Appartement", "Maison"]) for (const periode of [TOUTE, ...annees]) {
    const cle = `${terr}|${type}|${periode}`;
    assert.ok(D.distribution[cle] && D.typologie[cle], cle);
    assert.ok(classement(D, { territoire: terr, type, periode }, 10).length, cle);
  }
  assert.deepEqual(["Le Vésinet", "Les Lilas", "Meaux"].map(versCommune), ["au Vésinet", "aux Lilas", "à Meaux"]);
});

test("un budget trop faible ne recouvre aucune commune", () => {
  assert.equal(portee(D, filtres, 50000, 200).zones.length, 0);
});

test("une variation n'existe que si les deux années ont assez de ventes", () => {
  for (const i of variations(D, filtres, "2021", "2025").keys())
    assert.ok(D.prixZone[TOUS]["2021"].n[i] >= 30 && D.prixZone[TOUS]["2025"].n[i] >= 30);
});

test("la moyenne glissante ignore les mois absents, et le CSV suit le format français", () => {
  assert.deepEqual(lisser([3, null, 6, 9]), [3, 3, 4.5, 7.5]);
  assert.equal(csv(["Zone"], [["L'\"Île\"", 1.5]]), '\ufeff"Zone"\r\n"L\'""Île""";1,5');
});

test("chaque page compose une scène valide", () => {
  const formes = D.zones.contour.map((c) => ({ x: 0, z: 0, rayon: c ? 1 : 0, bornes: [-1, 1] }));
  for (const page of ["ensemble", "carte", "classements", "evolution", "statistiques", "comparer"]) {
    const { pos, col } = composer({ ...filtres, page, seuil: 30, sens: "haut", annee: null, a: 0, b: 1, indicateur: "m2" }, D, formes);
    assert.ok(pos.every(Number.isFinite) && col.every(Number.isFinite), page);
  }
  for (const indicateur of ["prix", "n"]) {
    const { pos } = composer({ ...filtres, page: "ensemble", indicateur }, D, formes);
    assert.ok(pos.every(Number.isFinite), indicateur);
  }
});
