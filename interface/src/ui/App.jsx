import { Component, useEffect, useLayoutEffect, useRef, useState } from "react";
import { REGION, TOUS, TOUTE, annees } from "../calculs.js";
import { PAGES, aller, changer, useEtat, useSurvol } from "../etat.js";
import { court, entier, eurosM2 } from "../formats.js";
import Scene from "../scene/Scene.jsx";
import { Choix, Liste, Recherche } from "./elements.jsx";
import Fiche from "./Fiche.jsx";
import Methode from "./Methode.jsx";
import * as pages from "./pages.jsx";

const VUES = { ensemble: pages.Ensemble, carte: pages.Carte, classements: pages.Classements, evolution: pages.Evolution, statistiques: pages.Statistiques, comparer: pages.Comparer };

/** Sans WebGL, la scène disparaît mais tous les chiffres restent consultables. */
class SansRelief extends Component {
  state = { erreur: false };
  static getDerivedStateFromError() { return { erreur: true }; }
  render() { return this.state.erreur ? <p className="scene sans-relief">Le relief 3D n'est pas disponible sur ce navigateur. Les chiffres restent consultables.</p> : this.props.children; }
}

function Filtres({ D }) {
  const { page, territoire, type, periode } = useEtat();
  const surToutePeriode = page === "evolution";
  return (
    <div className="filtres">
      <Liste titre="Territoire" valeur={territoire} onChange={(v) => changer({ territoire: v, choisie: null })} options={D.territoires.code.map((c, i) => [c, c === REGION ? D.territoires.nom[i] : `${c} · ${D.territoires.nom[i]}`])} />
      <Choix titre="Type de bien" valeur={type} onChange={(v) => changer({ type: v })} options={[[TOUS, "Tous"], ["Appartement", "Appartements"], ["Maison", "Maisons"]]} />
      {!surToutePeriode && <Liste titre="Période" valeur={periode} onChange={(v) => changer({ periode: v })} options={[TOUTE, ...annees(D).reverse()].map((p) => [p, p])} />}
    </div>
  );
}

const souris = [0, 0];
function Survol({ D }) {
  const { type, periode, choisie } = useEtat(), survol = useSurvol((s) => s.zone), bulle = useRef();
  // La bulle suit la souris sans repasser par React.
  const placer = () => { if (bulle.current) bulle.current.style.transform = `translate(${Math.min(souris[0] + 16, innerWidth - 240)}px, ${Math.max(8, souris[1] - 70)}px)`; };
  useEffect(() => {
    const suivre = (e) => { souris[0] = e.clientX; souris[1] = e.clientY; placer(); };
    addEventListener("pointermove", suivre);
    return () => removeEventListener("pointermove", suivre);
  }, []);
  useLayoutEffect(placer);
  if (survol == null || survol === choisie) return null;
  const t = D.prixZone[type][periode];
  return (
    <div className="bulle" ref={bulle}>
      <b>{court(D.zones.nom[survol])}</b><span className="chiffres">{eurosM2(t.m2[survol])}</span><small>{entier(t.n[survol])} ventes</small>
    </div>
  );
}

/** Commandes de la caméra : la souris suffit, mais le tour complet reste possible au clavier. */
function Camera() {
  const { tour, recentrages } = useEtat();
  return (
    <div className="camera" role="group" aria-label="Caméra">
      <button className="bouton" aria-pressed={tour} title="Faire tourner la carte toute seule" onClick={() => changer({ tour: !tour })}>{tour ? "Arrêter" : "Tour à 360°"}</button>
      <button className="bouton" title="Revenir à la vue de départ" onClick={() => changer({ tour: false, choisie: null, recentrages: recentrages + 1 })}>Recentrer</button>
    </div>
  );
}

function Navigation() {
  const page = useEtat((s) => s.page), rang = PAGES.findIndex((p) => p.id === page);
  useEffect(() => {
    const touche = (e) => {
      if (/INPUT|SELECT/.test(e.target.tagName) || e.altKey || e.ctrlKey || e.metaKey) return;
      const pas = { ArrowRight: 1, ArrowLeft: -1 }[e.key];
      if (pas) aller(PAGES[(rang + pas + PAGES.length) % PAGES.length].id);
      if (e.key === "Escape") changer({ choisie: null, methode: false });
    };
    addEventListener("keydown", touche);
    return () => removeEventListener("keydown", touche);
  }, [rang]);
  return (
    <nav className="navigation" aria-label="Pages">
      {PAGES.map((p, i) => (
        <button key={p.id} aria-current={p.id === page ? "page" : undefined} onClick={() => aller(p.id)} style={{ "--ecart": Math.abs(i - rang) }}>
          <i aria-hidden /><span>{p.titre}</span>
        </button>
      ))}
    </nav>
  );
}

export default function App() {
  const [D, setD] = useState(null), [erreur, setErreur] = useState(false);
  const { page, choisie, methode, reduit } = useEtat();
  useEffect(() => {
    fetch("./donnees.json").then((r) => { if (!r.ok) throw new Error(r.status); return r.json(); }).then(setD).catch(() => setErreur(true));
  }, []);
  const infos = PAGES.find((p) => p.id === page);
  useEffect(() => { document.title = `${infos.titre} | Immobilier Île-de-France`; }, [infos]);
  if (erreur) return <p className="attente">Les données sont introuvables. Lancez <code>./deploy.sh</code>, qui les prépare.</p>;
  if (!D) return <p className="attente" aria-live="polite">Chargement des ventes…</p>;
  const Vue = VUES[page];
  return (
    <>
      <SansRelief><Scene D={D} /></SansRelief>
      <header className="entete">
        <button className="marque" onClick={() => aller("ensemble")}><img src="./icone.svg" alt="" width="30" height="30" />Immobilier Île-de-France</button>
        <Filtres D={D} />
        <Recherche D={D} titre="Trouver une commune" invite="Trouver une commune" onChoix={(i) => { if (["comparer", "statistiques", "classements"].includes(page)) aller("ensemble"); changer({ choisie: i, territoire: REGION }); }} />
        <button className="bouton" onClick={() => changer({ methode: true })}>Données et méthode</button>
      </header>
      <main key={page} className={`page page-${page} ${reduit && choisie == null ? "plan-large" : ""}`}>
        <Vue D={D} nom={infos.nom} fiche={choisie != null ? <Fiche D={D} i={choisie} /> : null} />
      </main>
      <Camera />
      <Navigation />
      <Survol D={D} />
      {methode && <Methode D={D} />}
    </>
  );
}
