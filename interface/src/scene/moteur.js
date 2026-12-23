// État partagé entre React, les shaders et la caméra : une texture d'une colonne par commune.
import { DataTexture, FloatType, NearestFilter, RGBAFormat, ShapeUtils, Vector2, BufferGeometry, Float32BufferAttribute } from "three";

const DUREE = 1.7, RETARD = 0.9;
const lisse = (k) => k * k * k * (k * (k * 6 - 15) + 10);
const rebond = (k) => 1 + 2.4 * (k - 1) ** 3 + 1.4 * (k - 1) ** 2; // dépasse un peu, puis se pose
const borner = (k) => Math.max(0, Math.min(1, k));
export const mouvementReduit = matchMedia("(prefers-reduced-motion: reduce)").matches;

/** Centre, rayon et bornes de chaque commune, pour la déplacer et la redimensionner. */
export function mesurerFormes(D) {
  return D.zones.contour.map((polygones) => {
    if (!polygones) return { x: 0, z: 0, rayon: 0, bornes: [0, 0] };
    const xs = polygones.flatMap((p) => p[0].map((q) => q[0])), zs = polygones.flatMap((p) => p[0].map((q) => q[1]));
    const [x0, x1, z0, z1] = [Math.min(...xs), Math.max(...xs), Math.min(...zs), Math.max(...zs)];
    const [x, z] = [(x0 + x1) / 2, (z0 + z1) / 2];
    return { x, z, rayon: Math.hypot(x1 - x0, z1 - z0) / 2, bornes: [x0 - x, x1 - x] };
  });
}

/** Un seul maillage pour les 1 285 communes (dessus et murs), et un second pour leurs arêtes lumineuses. */
export function construireRelief(D, formes) {
  const [p, no, zo, ha, idx] = [[], [], [], [], []], [lp, lz] = [[], []];
  D.zones.contour.forEach((polygones, i) => {
    const { x, z } = formes[i];
    for (const polygone of polygones ?? []) {
      const anneaux = polygone.map((a) => a.slice(0, -1).map(([u, v]) => new Vector2(u - x, v - z)));
      if (ShapeUtils.isClockWise(anneaux[0])) anneaux[0].reverse();
      for (const trou of anneaux.slice(1)) if (!ShapeUtils.isClockWise(trou)) trou.reverse();
      const base = zo.length;
      for (const q of anneaux.flat()) { p.push(q.x, 0, q.y); no.push(0, 1, 0); zo.push(i); ha.push(1); }
      for (const [a, b, c] of ShapeUtils.triangulateShape(anneaux[0], anneaux.slice(1))) idx.push(base + a, base + c, base + b);
      for (const anneau of anneaux) anneau.forEach((a, k) => {
        const b = anneau[(k + 1) % anneau.length], l = Math.hypot(b.x - a.x, b.y - a.y) || 1, d = zo.length;
        for (const [q, h] of [[a, 0], [b, 0], [a, 1], [b, 1]]) { p.push(q.x, 0, q.y); no.push((b.y - a.y) / l, 0, -(b.x - a.x) / l); zo.push(i); ha.push(h); }
        idx.push(d, d + 2, d + 1, d + 1, d + 2, d + 3);
        lp.push(a.x, 0, a.y, b.x, 0, b.y); lz.push(i, i);
      });
    }
  });
  const relief = new BufferGeometry(), aretes = new BufferGeometry();
  relief.setAttribute("position", new Float32BufferAttribute(p, 3));
  relief.setAttribute("normal", new Float32BufferAttribute(no, 3));
  relief.setAttribute("zone", new Float32BufferAttribute(zo, 1));
  relief.setAttribute("haut", new Float32BufferAttribute(ha, 1));
  relief.setIndex(idx);
  aretes.setAttribute("position", new Float32BufferAttribute(lp, 3));
  aretes.setAttribute("zone", new Float32BufferAttribute(lz, 1));
  aretes.setAttribute("haut", new Float32BufferAttribute(new Float32Array(lz.length).fill(1), 1));
  return { relief, aretes };
}

export class Moteur {
  constructor(n, formes) {
    Object.assign(this, { n, formes, donnees: new Float32Array(n * 5 * 4), etiquettes: [], fin: 0, enMarche: false });
    this.texture = new DataTexture(this.donnees, n, 5, RGBAFormat, FloatType);
    this.texture.magFilter = this.texture.minFilter = NearestFilter;
    const v = (value) => ({ value });
    this.u = {
      uEtat: v(this.texture), uMix: v(99), uDuree: v(DUREE), uTemps: v(0), uSurvol: v(-1), uChoisie: v(-1), uApparition: v(0),
      uMaree: v(0), uMareeActive: v(0), uChoc: v(99), uPluie: v(99), uNuage: v(0), uPixel: v(1),
    };
    formes.forEach((f, i) => { this.donnees.set([f.x, f.z, 1, 0.12], 8 * n + 4 * i); this.donnees.set([0.004, 0.005, 0.02, 0], 12 * n + 4 * i); });
  }

  /** Avancement (position, hauteur) de la commune i : même formule que dans le shader. */
  avancement(i) {
    const k = borner((this.u.uMix.value - this.donnees[16 * this.n + 4 * i]) / DUREE);
    return [lisse(k), rebond(k)];
  }

  /** [x, z, échelle, hauteur] à cet instant, même en pleine métamorphose. */
  lire(i) {
    const [s, r] = this.avancement(i), d = this.donnees, [a, b] = [4 * i, 8 * this.n + 4 * i];
    return [0, 1, 2, 3].map((k) => d[a + k] + (d[b + k] - d[a + k]) * (k === 3 ? r : s));
  }

  /** Repart de ce qui est affiché vers la nouvelle composition, en vague depuis Paris. */
  viser({ pos, col, etiquettes }, attente = 0, sansVague = false) {
    const { n, donnees: d, formes } = this;
    for (let i = 0; i < n; i++) {
      const [s] = this.avancement(i), [c0, c1] = [4 * n + 4 * i, 12 * n + 4 * i];
      d.set(this.lire(i), 4 * i);
      for (let k = 0; k < 4; k++) d[c0 + k] += (d[c1 + k] - d[c0 + k]) * s;
      d[16 * n + 4 * i] = attente + (sansVague ? 0 : borner(Math.hypot(formes[i].x + 7, formes[i].z + 19) / 105) * RETARD);
    }
    d.set(pos, 8 * n); d.set(col, 12 * n);
    this.texture.needsUpdate = true;
    this.u.uMix.value = mouvementReduit ? 99 : 0;
    this.fin = attente + RETARD + DUREE + 0.1; // instant où plus rien ne bouge
    this.etiquettes = etiquettes;
  }
}
