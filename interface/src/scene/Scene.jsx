import { Canvas, invalidate, useFrame, useThree } from "@react-three/fiber";
import { Bloom, EffectComposer, Vignette } from "@react-three/postprocessing";
import { useEffect, useMemo, useRef, useState } from "react";
import { AdditiveBlending, BackSide, BufferGeometry, Color, DoubleSide, Float32BufferAttribute, MathUtils, NoToneMapping, ShaderMaterial, Vector3, WebGLRenderTarget } from "three";
import { TOUTE, TOUS, dansTerritoire } from "../calculs.js";
import { useShallow } from "zustand/react/shallow";
import { changer, panneauOuvert, survoler, useEtat, useSurvol } from "../etat.js";
import { COULEURS } from "../palette.js";
import { HAUTEUR, NUAGE, cadrer, composer } from "./composition.js";
import { Moteur, construireRelief, mesurerFormes, mouvementReduit } from "./moteur.js";
import * as shaders from "./shaders.js";

const RAD = Math.PI / 180;
// Du plus soigné au plus léger : définition de l'image, lissage des bords, lueurs.
const NIVEAUX = [{ dpr: 1.5, lissage: 4, lueurs: true }, { dpr: 1, lissage: 2, lueurs: true }, { dpr: 1, lueurs: false }, { dpr: 0.75, lueurs: false }];
const FORCE = new URLSearchParams(location.search).get("qualite") === "haute";
const matiere = (nom, uniforms, options) => new ShaderMaterial({ ...shaders[nom], uniforms, ...options });
/** Rapproche une valeur de sa cible, à la même vitesse quel que soit le nombre d'images par seconde. */
const suivre = (u, cible, vitesse, dt) => { u.value = MathUtils.damp(u.value, cible, vitesse, dt); };

function Relief({ moteur, D, pointeur }) {
  const { relief, aretes } = useMemo(() => construireRelief(D, moteur.formes), [D, moteur]);
  const [m, ma, mr] = useMemo(() => [
    matiere("RELIEF", moteur.u, { side: DoubleSide }), matiere("ARETES", moteur.u, { transparent: true, depthWrite: false }), matiere("REPERAGE", moteur.u, { side: DoubleSide }),
  ], [moteur]);
  const maille = useRef();
  const lireScene = useThree((s) => s.get);
  const reperage = useMemo(() => ({ cible: new WebGLRenderTarget(1, 1), minuteur: 0, occupe: false }), []);

  // Commune en un point de l'écran : on dessine ce seul pixel, où la couleur donne son numéro.
  moteur.sonder = async (x, y) => {
    const { gl, camera, scene, size } = lireScene(), pixel = new Uint8Array(4);
    if (!maille.current) return null;
    const { offsetX, offsetY } = camera.view ?? { offsetX: 0, offsetY: 0 };
    const caches = scene.children.filter((o) => o !== maille.current && o.visible);
    caches.forEach((o) => { o.visible = false; });
    maille.current.material = mr;
    camera.setViewOffset(size.width, size.height, offsetX + x, offsetY + y, 1, 1);
    gl.setRenderTarget(reperage.cible); gl.setClearColor(0, 1); gl.clear(); gl.render(scene, camera); gl.setRenderTarget(null);
    camera.setViewOffset(size.width, size.height, offsetX, offsetY, size.width, size.height);
    maille.current.material = m;
    caches.forEach((o) => { o.visible = true; });
    await gl.readRenderTargetPixelsAsync(reperage.cible, 0, 0, 1, 1, pixel);
    const i = pixel[0] + pixel[1] * 256 - 1;
    return i >= 0 ? i : null;
  };
  // Survol : au plus un repérage toutes les 60 ms, et seulement si la souris ou la carte a bougé.
  const reperer = () => {
    const p = pointeur.current, r = reperage;
    r.minuteur = 0;
    if (!p.present || p.glisse) return;
    if (r.occupe) { moteur.demanderReperage(); return; }
    r.occupe = true;
    moteur.sonder(p.x, p.y).then((i) => survoler(p.present && !p.glisse ? i : null)).catch(() => {}).finally(() => { r.occupe = false; });
  };
  moteur.demanderReperage = () => { reperage.minuteur ||= setTimeout(reperer, 60); };
  useEffect(() => () => { clearTimeout(reperage.minuteur); reperage.minuteur = 0; }, [reperage]);
  return (
    <>
      <mesh ref={maille} geometry={relief} material={m} frustumCulled={false} />
      <lineSegments geometry={aretes} material={ma} frustumCulled={false} renderOrder={1} />
    </>
  );
}

function dansAnneau(x, z, anneau) {
  let dedans = false;
  for (let i = 0, j = anneau.length - 1; i < anneau.length; j = i++) {
    const [[xi, zi], [xj, zj]] = [anneau[i], anneau[j]];
    if (zi > z !== zj > z && x < ((xj - xi) * (z - zi)) / (zj - zi) + xi) dedans = !dedans;
  }
  return dedans;
}

function Ventes({ moteur, D }) {
  const { territoire, type, periode } = useEtat(useShallow((s) => ({ territoire: s.territoire, type: s.type, periode: s.periode })));
  const geometrie = useMemo(() => {
    const v = D.ventes, [p, nuage, teinte, graine] = [[], [], [], []];
    const couleurs = [new Color(COULEURS.Appartement), new Color(COULEURS.Maison)], { m2 } = D.prixZone[TOUS][TOUTE];
    v.zone.forEach((i, k) => {
      const f = moteur.formes[i], anneau = D.zones.contour[i]?.[0];
      // La vente est placée au hasard dans sa commune : l'adresse exacte n'est pas dans l'échantillon.
      let [x, z] = [f.x, f.z];
      for (let essai = 0; anneau && essai < 12; essai++) {
        const [u, w] = [f.x + (Math.random() - 0.5) * 2 * f.rayon, f.z + (Math.random() - 0.5) * 2 * f.rayon];
        if (dansAnneau(u, w, anneau)) { [x, z] = [u, w]; break; }
      }
      p.push(x, (m2[i] ?? 0) * HAUTEUR * 0.1, z);
      nuage.push(NUAGE.x(v.surface[k]) + (Math.random() - 0.5) * 0.5, NUAGE.y(v.m2[k]), NUAGE.z(v.pieces[k]) + (Math.random() - 0.5) * 3);
      const c = couleurs[v.maison[k]]; teinte.push(c.r, c.g, c.b); graine.push(Math.random());
    });
    const g = new BufferGeometry();
    for (const [nom, valeurs, t] of [["position", p, 3], ["nuage", nuage, 3], ["teinte", teinte, 3], ["graine", graine, 1], ["visible", new Float32Array(graine.length).fill(1), 1]])
      g.setAttribute(nom, new Float32BufferAttribute(valeurs, t));
    return g;
  }, [D, moteur]);
  useEffect(() => {
    const a = geometrie.attributes.visible, v = D.ventes;
    v.zone.forEach((i, k) => {
      const garde = dansTerritoire(D, i, territoire) && (type === TOUS || (type === "Maison") === !!v.maison[k]) && (periode === TOUTE || String(v.annee[k]) === periode);
      a.array[k] = garde ? 1 : 0;
    });
    a.needsUpdate = true;
    invalidate();
  }, [D, geometrie, territoire, type, periode]);
  const m = useMemo(() => matiere("VENTES", moteur.u, { transparent: true, depthWrite: false, blending: AdditiveBlending }), [moteur]);
  return <points geometry={geometrie} material={m} frustumCulled={false} renderOrder={3} />;
}

function Decor({ moteur }) {
  const mer = useRef();
  const [ciel, sol, maree] = useMemo(() => [
    matiere("CIEL", moteur.u, { side: BackSide, depthWrite: false, depthTest: false }), matiere("SOL", moteur.u, { transparent: true }),
    matiere("MAREE", moteur.u, { transparent: true, depthWrite: false, side: DoubleSide }),
  ], [moteur]);
  useFrame(() => { mer.current.position.y = moteur.u.uMaree.value; mer.current.visible = moteur.u.uMareeActive.value > 0.01; });
  return (
    <>
      <mesh material={ciel} renderOrder={-2} frustumCulled={false}><sphereGeometry args={[500, 32, 24]} /></mesh>
      <mesh material={sol} rotation-x={-Math.PI / 2} position-y={-0.05} renderOrder={-1}><circleGeometry args={[270, 64]} /></mesh>
      <mesh ref={mer} material={maree} rotation-x={-Math.PI / 2} renderOrder={2}><circleGeometry args={[105, 96]} /></mesh>
    </>
  );
}

/**
 * Caméra, temps et étiquettes : tout ce qui change à chaque image, sans repasser par React.
 * Une image n'est dessinée que si quelque chose bouge : au repos, la carte ne coûte rien.
 */
function Regie({ moteur, D, orbite, calque }) {
  const camera = useThree((s) => s.camera), toile = useThree((s) => s.gl.domElement);
  // Après une mise en veille, le navigateur peut réinitialiser la carte graphique : il faut alors redessiner.
  useEffect(() => {
    const redessiner = () => invalidate();
    toile.addEventListener("webglcontextrestored", redessiner);
    document.addEventListener("visibilitychange", redessiner);
    return () => { toile.removeEventListener("webglcontextrestored", redessiner); document.removeEventListener("visibilitychange", redessiner); };
  }, [toile]);
  const vue = useRef({ cible: new Vector3(0, 0, 0), distance: 260, azimut: -100, elevation: 62, dx: 0, dy: 0 });
  const point = useMemo(() => new Vector3(), []), memo = useRef({ etat: null, cadre: null, aide: null, relire: 0, traces: [] });
  useEffect(() => {
    const arrets = [useEtat, useSurvol].map((s) => s.subscribe(() => invalidate()));
    return () => arrets.forEach((arreter) => arreter());
  }, []);
  useFrame(({ size, viewport }, brut) => {
    // Au réveil, le temps écoulé pendant le repos ne compte pas : sinon l'animation sauterait.
    const dt = moteur.enMarche ? Math.min(brut, 0.4) : 1 / 60, { u } = moteur, e = useEtat.getState(), v = vue.current, o = orbite.current;
    u.uTemps.value += dt; u.uPixel.value = viewport.dpr;
    moteur.suite = moteur.enMarche;
    u.uMix.value += dt; u.uChoc.value += dt; u.uPluie.value += dt;
    suivre(u.uApparition, 1, 1.6, dt);
    suivre(u.uMareeActive, e.page === "carte" ? 1 : 0, 3, dt);
    suivre(u.uMaree, e.page === "carte" ? (e.budget / e.surface) * HAUTEUR : 0, 3.6, dt);
    u.uNuage.value = MathUtils.clamp(u.uNuage.value + (e.page === "statistiques" ? dt / 2.4 : -dt / 1.3), 0, 1);
    u.uSurvol.value = useSurvol.getState().zone ?? -1; u.uChoisie.value = e.choisie ?? -1;

    const m = memo.current, ouvert = panneauOuvert(e);
    if (m.etat !== e || u.uTemps.value > m.relire) {
      if (m.etat !== e) m.cadre = cadrer(e, D, moteur.formes);
      m.aide = document.querySelector(".titre .aide")?.getBoundingClientRect();
      Object.assign(m, { etat: e, relire: u.uTemps.value + 0.3 });
    }
    const c = m.cadre, etroit = size.width < 900, vitesse = mouvementReduit ? 60 : o.actif ? 9 : 2.1;
    v.cible.x = MathUtils.damp(v.cible.x, c.cible[0], vitesse, dt); v.cible.y = MathUtils.damp(v.cible.y, c.cible[1], vitesse, dt); v.cible.z = MathUtils.damp(v.cible.z, c.cible[2], vitesse, dt);
    // Rotation libre : lâchée en plein geste, la carte continue sur son élan ; le tour automatique fait 360° en 45 s.
    o.tour = MathUtils.damp(o.tour, e.tour ? 8 : 0, 3, dt);
    if (!o.actif) { o.azimut += (o.elan + o.tour) * dt; o.elan = MathUtils.damp(o.elan, 0, 2.4, dt); }
    o.elevation = MathUtils.clamp(o.elevation, 3 - c.elevation, 89 - c.elevation);
    if (o.recentrer) {
      // Après plusieurs tours, on revient par le chemin le plus court au lieu de tout dérouler.
      const ecart = v.azimut - c.azimut;
      v.azimut = c.azimut + ((((ecart + 180) % 360) + 360) % 360) - 180;
      Object.assign(o, { azimut: 0, elevation: 0, zoom: 1, elan: 0, tour: e.tour ? o.tour : 0, recentrer: false });
    }
    const recul = etroit && !ouvert ? Math.max(1, 1.3 / (size.width / (size.height * 0.75))) : etroit ? Math.max(1, 1.75 / (size.width / (size.height * 0.6))) : Math.max(1, 1.5 / (size.width / size.height));
    v.distance = MathUtils.damp(v.distance, c.distance * o.zoom * recul, vitesse, dt);
    v.azimut = MathUtils.damp(v.azimut, c.azimut + o.azimut, vitesse, dt);
    v.elevation = MathUtils.damp(v.elevation, c.elevation + o.elevation, vitesse, dt);
    const [a, h] = [v.azimut * RAD, v.elevation * RAD];
    camera.position.set(v.cible.x + v.distance * Math.sin(a) * Math.cos(h), v.cible.y + v.distance * Math.sin(h), v.cible.z + v.distance * Math.cos(a) * Math.cos(h));
    camera.lookAt(v.cible);
    // La scène se décale pour ne jamais passer sous le panneau, et se recentre quand il est replié.
    v.dx = MathUtils.damp(v.dx, etroit || !ouvert ? 0 : 150, 3, dt); v.dy = MathUtils.damp(v.dy, !ouvert ? -size.height * 0.03 : etroit ? size.height * 0.07 : -size.height * 0.045, 3, dt);
    camera.setViewOffset(size.width, size.height, v.dx, v.dy, size.width, size.height);
    camera.updateMatrixWorld();

    // Une étiquette qui en recouvrirait une autre s'efface : la première de la liste a priorité.
    const titre = m.aide, prises = [];
    [...(calque.current?.children ?? [])].forEach((el, k) => {
      const cible = moteur.etiquettes[k];
      if (!cible) return;
      if (cible.xyz) point.set(...cible.xyz); else { const [x, z, , haut] = moteur.lire(cible.i); point.set(x, haut + (e.page === "comparer" ? 4 : 1.2), z); }
      point.project(camera);
      const [px, py, demi] = [((point.x + 1) / 2) * size.width, ((1 - point.y) / 2) * size.height, cible.texte.length * 3.8 + 6], haut = cible.sous ? 36 : 20;
      const libre = !prises.some(([x, y, l, t]) => Math.abs(x - px) < l + demi && py - haut < y && y - t < py);
      const visible = libre && point.z < 1 && u.uMix.value > 1.5 && px > demi && py > haut + 70 && !(titre && px - demi < titre.right && py - haut < titre.bottom) && (etroit || !ouvert || px < size.width - 380 - demi);
      if (visible) prises.push([px, py, demi, haut]);
      if (el.style.opacity !== (visible ? "1" : "0")) el.style.opacity = visible ? "1" : "0";
      el.style.transform = `translate(${px}px, ${py}px) translate(-50%, -100%)`;
    });

    // Reste-t-il quelque chose en mouvement ? Sinon, plus aucune image jusqu'au prochain geste.
    const camera_ = [v.cible.x, v.cible.y, v.cible.z, v.distance, v.azimut, v.elevation, v.dx, v.dy];
    const traces = [...camera_, u.uMaree.value, u.uMareeActive.value, u.uApparition.value, u.uNuage.value];
    const change = (k) => Math.abs(traces[k] - (m.traces[k] ?? Infinity)) > dt * (k < 8 ? 0.04 : 0.01);
    if (camera_.some((_, k) => change(k))) moteur.demanderReperage?.();
    moteur.enMarche = traces.some((_, k) => change(k)) || u.uMix.value < moteur.fin || u.uChoc.value < 4.5 || u.uPluie.value < 4.8;
    m.traces = traces;
    if (moteur.enMarche) invalidate();
  });
  return null;
}

/** Mesure la fluidité pendant les mouvements, et allège le rendu d'un cran tant que l'ordinateur peine. */
function Fluidite({ moteur, alleger }) {
  const mesure = useRef({ images: 0, temps: 0, rodage: 1.5 });
  useFrame((_, dt) => {
    const m = mesure.current;
    if (!moteur.suite) return;
    if (m.rodage > 0) { m.rodage -= dt; return; } // chargement et premiers calculs : non représentatifs
    m.temps += Math.min(dt, 0.5); m.images += 1;
    if (m.temps < 0.8) return;
    if (m.images / m.temps < 42) { alleger(); m.rodage = 0.4; }
    Object.assign(m, { images: 0, temps: 0 });
  });
  return null;
}

// Certains navigateurs interdisent ce stockage : la qualité est alors simplement remesurée.
const memoire = {
  lire: () => { try { return Number(sessionStorage.getItem("qualite")) || 0; } catch { return 0; } },
  noter: (n) => { try { sessionStorage.setItem("qualite", n); } catch { /* sans importance */ } },
};

/** La qualité retenue est gardée pour la session : un ordinateur modeste n'est pas remesuré à chaque visite. */
function useQualite() {
  const [niveau, setNiveau] = useState(() => (FORCE ? 0 : Math.max(innerWidth < 900 ? 2 : 0, memoire.lire())));
  const alleger = () => !FORCE && setNiveau((n) => { const suivant = Math.min(n + 1, NIVEAUX.length - 1); memoire.noter(suivant); return suivant; });
  return [NIVEAUX[niveau], alleger];
}

export default function Scene({ D }) {
  const moteur = useMemo(() => new Moteur(D.zones.code.length, mesurerFormes(D)), [D]);
  const { page, territoire, type, periode, seuil, sens, annee, a, b, indicateur, recentrages, choisie } = useEtat(useShallow(({ page, territoire, type, periode, seuil, sens, annee, a, b, indicateur, recentrages, choisie }) => ({ page, territoire, type, periode, seuil, sens, annee, a, b, indicateur, recentrages, choisie })));
  const [qualite, alleger] = useQualite(), cadre = useRef();
  const [etiquettes, setEtiquettes] = useState([]);
  const orbite = useRef({ azimut: 0, elevation: 0, zoom: 1, elan: 0, tour: 0, actif: false }), pointeur = useRef({ x: 0, y: 0, present: false, glisse: false });
  const doigts = useRef(new Map()), calque = useRef(), avant = useRef({});

  useEffect(() => {
    const premiere = !avant.current.page, change = avant.current.page !== page, pluie = premiere && page === "ensemble" && !mouvementReduit;
    const composition = composer(useEtat.getState(), D, moteur.formes);
    if (pluie) { moteur.u.uPluie.value = -0.5; moteur.u.uChoc.value = -2.1; }
    moteur.viser(composition, pluie ? 1.9 : 0, page === "comparer");
    if (page === "comparer" && a != null && b != null) moteur.u.uChoc.value = -1.15;
    if (change) orbite.current.recentrer = true;
    avant.current = { page };
    setEtiquettes(composition.etiquettes);
    invalidate();
  }, [D, moteur, page, territoire, type, periode, seuil, sens, annee, a, b, indicateur]);
  useEffect(() => { orbite.current.zoom = 1; }, [choisie, territoire]);
  useEffect(() => { invalidate(); }, [etiquettes, qualite]);
  useEffect(() => useSurvol.subscribe(({ zone }) => cadre.current.classList.toggle("scene-survol", zone != null)), []);

  useEffect(() => { if (recentrages) orbite.current.recentrer = true; invalidate(); }, [recentrages]);

  const situer = (e) => { const r = e.currentTarget.getBoundingClientRect(); return [e.clientX - r.left, e.clientY - r.top]; };
  const gestes = {
    onPointerDown: (e) => {
      const [x, y] = situer(e);
      e.currentTarget.setPointerCapture(e.pointerId);
      doigts.current.set(e.pointerId, [x, y]);
      Object.assign(pointeur.current, { x, y, present: true, depart: [x, y], glisse: false, pince: doigts.current.size > 1, instant: performance.now() });
      orbite.current.elan = 0;
    },
    onPointerMove: (e) => {
      const [x, y] = situer(e), p = pointeur.current, o = orbite.current;
      // Bouton relâché hors de la fenêtre : la carte ne doit pas rester accrochée à la souris.
      if (e.pointerType === "mouse" && !e.buttons && doigts.current.delete(e.pointerId)) p.glisse = o.actif = false;
      const ancien = doigts.current.get(e.pointerId);
      if (ancien) {
        if (doigts.current.size === 2) {
          const autre = [...doigts.current].find(([id]) => id !== e.pointerId)[1], l = (q) => Math.hypot(q[0] - autre[0], q[1] - autre[1]) || 1;
          o.zoom = MathUtils.clamp((o.zoom * l(ancien)) / l([x, y]), 0.3, 1.6); p.glisse = true;
        } else if (p.glisse || Math.hypot(x - p.depart[0], y - p.depart[1]) > 5) {
          p.glisse = o.actif = true;
          survoler(null); // pas d'étiquette pendant le geste
          const maintenant = performance.now(), pas = -(x - ancien[0]) * 0.4;
          o.azimut += pas; o.elevation += (y - ancien[1]) * 0.25;
          o.elan = MathUtils.clamp(o.elan * 0.6 + (pas / Math.max(8, maintenant - p.instant)) * 400, -260, 260);
          p.instant = maintenant;
        }
        doigts.current.set(e.pointerId, [x, y]);
      }
      Object.assign(p, { x, y, present: true });
      if (p.glisse) invalidate(); else moteur.demanderReperage?.();
    },
    onPointerUp: (e) => {
      const p = pointeur.current, clic = !p.glisse && !p.pince;
      doigts.current.delete(e.pointerId);
      p.glisse = orbite.current.actif = false;
      invalidate();
      if (performance.now() - p.instant > 90 || mouvementReduit) orbite.current.elan = 0; // immobile avant de lâcher : pas d'élan
      // On repère la commune au point cliqué : au doigt, il n'y a pas de survol avant l'appui.
      if (clic && page !== "comparer" && page !== "statistiques") moteur.sonder(...situer(e)).then((choisie) => changer({ choisie })).catch(() => {});
    },
    onPointerCancel: (e) => { doigts.current.delete(e.pointerId); pointeur.current.glisse = orbite.current.actif = false; invalidate(); },
    onPointerLeave: () => { pointeur.current.present = false; survoler(null); },
    onWheel: (e) => { orbite.current.zoom = MathUtils.clamp(orbite.current.zoom * Math.exp(e.deltaY * 0.0011), 0.3, 1.6); invalidate(); },
  };
  return (
    <div className="scene" ref={cadre} {...gestes} role="img" aria-label="Carte en relief des prix de l'immobilier en Île-de-France. Les mêmes chiffres sont dans le panneau.">
      <Canvas frameloop="demand" dpr={Math.min(devicePixelRatio, qualite.dpr)} camera={{ fov: 33, near: 1, far: 1200, position: [0, 200, 200] }} gl={{ toneMapping: NoToneMapping, powerPreference: "high-performance", antialias: true }}>
        <Regie moteur={moteur} D={D} orbite={orbite} calque={calque} />
        <Decor moteur={moteur} />
        <Relief moteur={moteur} D={D} pointeur={pointeur} />
        <Ventes moteur={moteur} D={D} />
        <Fluidite moteur={moteur} alleger={alleger} />
        {qualite.lueurs && (
          <EffectComposer multisampling={qualite.lissage}>
            <Bloom mipmapBlur levels={6} intensity={0.85} luminanceThreshold={0.42} luminanceSmoothing={0.35} radius={0.72} />
            <Vignette offset={0.22} darkness={0.62} />
          </EffectComposer>
        )}
      </Canvas>
      <div className="etiquettes" ref={calque} aria-hidden>
        {etiquettes.map((e) => <span key={e.i ?? e.texte} className={e.xyz ? "axe" : ""}>{e.texte}{e.sous && <b>{e.sous}</b>}</span>)}
      </div>
    </div>
  );
}
