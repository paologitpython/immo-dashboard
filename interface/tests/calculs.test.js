// Vérifie les calculs de l'interface sur les vraies données exportées (npm test, après l'export).
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import test from "node:test";
import { REGION, TOUS, TOUTE, classement, csv, lisser, portee, territoire, variationTerritoire, variations } from "../src/calculs.js";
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
    const { pos, col } = composer({ ...filtres, page, seuil: 30, sens: "haut", annee: null, a: 0, b: 1 }, D, formes);
    assert.ok(pos.every(Number.isFinite) && col.every(Number.isFinite), page);
  }
});
