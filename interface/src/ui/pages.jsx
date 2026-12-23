import { useEffect, useState } from "react";
import { REGION, SEUIL_CARTE, base100, TOUTE, annees, classement, lisser, nomTerritoire, portee, rival, TOUS, territoire, variationTerritoire, variations, zone } from "../calculs.js";
import { changer, panneauOuvert, useEtat } from "../etat.js";
import { court, decimal, entier, euros, eurosM2, pourcentage, surface, versCommune } from "../formats.js";
import { etalonner } from "../scene/composition.js";
import { COULEURS, PRIX_BAS, PRIX_HAUT, couleurPrix, degradeCss } from "../palette.js";
import { Barres, Choix, Courbes, Curseur, Nombre, Recherche, Telecharger, Volumes } from "./elements.jsx";

const teinte = (prix) => `#${couleurPrix(prix).getHexString()}`;
const reperesAnnuels = (axe) => axe.map((m, i) => [i, m.slice(0, 4)]).filter(([i]) => i === 0 || axe[i].slice(0, 4) !== axe[i - 1].slice(0, 4));
const choisir = (i) => changer({ choisie: i });
const lieu = (D, code) => (code === REGION ? "en Île-de-France" : { 75: "à Paris", 77: "en Seine-et-Marne", 78: "dans les Yvelines", 91: "en Essonne", 92: "dans les Hauts-de-Seine", 93: "en Seine-Saint-Denis", 94: "dans le Val-de-Marne", 95: "dans le Val-d'Oise" }[code]);

/** Le nom de la page en très grand, puis sa conclusion en une phrase, puis le panneau de chiffres. */
function Gabarit({ nom, conclusion, aide, children, fiche }) {
  const ouvert = useEtat(panneauOuvert);
  return (
    <>
      <section className="titre">
        <h1 aria-label={nom}>{nom.split(" ").map((mot, m) => <span key={m} className="mot" aria-hidden>{[...mot].map((l, i) => <span key={i} style={{ "--i": i + m * 3 }}>{l}</span>)}</span>)}</h1>
        <p className="conclusion" aria-live="polite">{conclusion}</p>
        {aide && <p className="aide">{aide}</p>}
      </section>
      <aside className={`panneau ${ouvert ? "" : "replie"}`} inert={!ouvert} key={fiche ? "fiche" : "page"}>
        {!fiche && <button className="replier" onClick={() => changer({ reduit: true })}>Réduire</button>}
        {fiche ?? children}
      </aside>
      {!ouvert && <button className="bouton deplier" onClick={() => changer({ reduit: false })}>Afficher le panneau</button>}
    </>
  );
}
const Legende = ({ titre = "Prix médian au m²", bas = eurosM2(PRIX_BAS), haut = eurosM2(PRIX_HAUT) }) => <div className="legende"><i style={{ background: degradeCss }} /><span>{bas}</span><span>{titre}</span><span>{haut}</span></div>;
const INDICATEURS = { m2: ["Prix au m²", eurosM2], prix: ["Prix d'un bien", euros], n: ["Ventes", entier] };
const Vide = () => <p className="note">Aucune vente pour cette sélection. Élargissez le territoire, le type de bien ou la période.</p>;

export function Ensemble({ D, nom, fiche }) {
  const e = useEtat(), t = territoire(D, e.territoire, e.type, e.periode), rangs = classement(D, e), { m2 } = D.prixZone[e.type][e.periode];
  if (!t) return <Gabarit nom={nom} conclusion="Aucune vente pour cette sélection."><Vide /></Gabarit>;
  const [cher, abordable] = [rangs[0], rangs.at(-1)], [debut, fin] = e.periode === TOUTE ? [annees(D)[0], annees(D).at(-1)] : [String(e.periode - 1), e.periode];
  const variation = debut === fin ? null : variationTerritoire(D, e.territoire, e.type, debut, fin);
  const [titre, format] = INDICATEURS[e.indicateur], t0 = D.prixZone[e.type][e.periode], actives = classement(D, e, SEUIL_CARTE);
  const autre = e.indicateur !== "m2" && actives.length ? etalonner(actives.map((i) => t0[e.indicateur][i])) : null;
  const departements = D.territoires.code.filter((c) => c !== REGION).map((c) => ({ cle: c, nom: nomTerritoire(D, c), valeur: territoire(D, c, e.type, e.periode)?.m2 })).filter((l) => l.valeur).sort((x, y) => y.valeur - x.valeur);
  return (
    <Gabarit nom={nom} fiche={fiche} aide="Glissez pour tourner à 360°, molette pour zoomer, cliquez sur une commune pour y plonger."
      conclusion={rangs.length > 1 ? <>Le mètre carré vaut <b>{decimal(m2[cher] / m2[abordable])} fois plus</b> {versCommune(court(D.zones.nom[cher]))} qu'{versCommune(court(D.zones.nom[abordable]))}.</> : <>Le mètre carré médian vaut <b>{eurosM2(t.m2)}</b>.</>}>
      <div className="vedette"><span>Prix médian au m²</span><strong><Nombre valeur={t.m2} format={eurosM2} /></strong>
        {variation != null && <small>{pourcentage(variation)} {e.periode === TOUTE ? `entre ${debut} et ${fin}` : `par rapport à ${debut}`}, à répartition des ventes constante</small>}</div>
      <dl className="mesures mesures-3">
        <div><dt>Ventes</dt><dd><Nombre valeur={t.n} format={entier} /></dd></div>
        <div><dt>Bien médian</dt><dd><Nombre valeur={t.prix} format={euros} /></dd></div>
        <div><dt>Surface médiane</dt><dd><Nombre valeur={t.surface} format={surface} /></dd></div>
      </dl>
      <h2>Relief selon</h2>
      <Choix titre="Relief selon" valeur={e.indicateur} onChange={(indicateur) => changer({ indicateur })} options={Object.entries(INDICATEURS).map(([k, [nomCourt]]) => [k, nomCourt])} />
      <h2>Prix au m² par département</h2>
      <Barres lignes={departements} format={eurosM2} couleur={teinte} onChoix={(c) => changer({ territoire: c === e.territoire ? REGION : c })} />
      {autre ? <Legende titre={titre} bas={format(autre.min)} haut={format(autre.max)} /> : <Legende />}
      <Telecharger nom="carte_prix_zones.csv" entetes={["Zone", "Département", "Prix médian au m²", "Prix médian d'un bien", "Surface médiane", "Ventes"]}
        lignes={() => actives.map((i) => [D.zones.nom[i], D.zones.dep[i], t0.m2[i], t0.prix[i], t0.surface[i], t0.n[i]])} />
    </Gabarit>
  );
}

export function Carte({ D, nom, fiche }) {
  const e = useEtat(), p = portee(D, e, e.budget, e.surface), { m2 } = D.prixZone[e.type][e.periode];
  const part = p.total ? p.zones.length / p.total : 0;
  return (
    <Gabarit nom={nom} fiche={fiche} aide="L'eau monte avec votre budget. Tout ce qu'elle recouvre est à votre portée ; les îlots sombres restent hors d'atteinte."
      conclusion={<><b><Nombre valeur={p.zones.length} format={entier} duree={500} /> commune{p.zones.length > 1 ? "s" : ""} sur {entier(p.total)}</b> {p.zones.length > 1 ? "sont" : "est"} à votre portée.</>}>
      <h2>Votre recherche</h2>
      <Curseur titre="Mon budget" valeur={e.budget} min={50000} max={2000000} pas={5000} log format={euros} onChange={(budget) => changer({ budget })} />
      <Curseur titre="Surface souhaitée" valeur={e.surface} min={9} max={200} pas={1} format={surface} onChange={(s) => changer({ surface: s })} />
      <div className="vedette maree"><span>Niveau de l'eau</span><strong><Nombre valeur={p.plafond} format={eurosM2} duree={350} /></strong><small>soit {surface(e.surface)} pour {euros(e.budget)}, hors frais de notaire</small></div>
      <div className="jauge" role="img" aria-label={`${Math.round(part * 100)} % des communes à portée`}><i style={{ transform: `scaleX(${part})` }} /></div>
      {p.zones.length > 0 ? <><h2>À la limite de votre budget</h2><Barres lignes={p.zones.slice(0, 5).map((i) => ({ cle: i, nom: court(D.zones.nom[i]), valeur: m2[i] }))} format={eurosM2} couleur={() => COULEURS.Maison} onChoix={choisir} /></>
        : <p className="note">Aucune commune à votre portée. Augmentez le budget ou réduisez la surface.</p>}
      <p className="note">Communes d'au moins {SEUIL_CARTE} ventes. En dessous, le prix médian n'est pas fiable.</p>
    </Gabarit>
  );
}

export function Classements({ D, nom, fiche }) {
  const e = useEtat(), t = D.prixZone[e.type][e.periode], rangs = classement(D, e, e.seuil), ordre = e.sens === "haut" ? rangs : rangs.toReversed();
  return (
    <Gabarit nom={nom} fiche={fiche} aide={e.sens === "haut" ? "Chaque commune quitte la carte et prend son rang : la plus chère au centre, les suivantes en spirale." : "La spirale est inversée : les communes les plus abordables sont au fond du cratère."}
      conclusion={ordre.length ? <><b>{court(D.zones.nom[ordre[0]])}</b> {e.sens === "haut" ? "culmine à" : "est au plus bas, à"} {eurosM2(t.m2[ordre[0]])}.</> : "Aucune commune n'atteint ce nombre de ventes."}>
      <Choix titre="Ordre du classement" valeur={e.sens} onChange={(sens) => changer({ sens })} options={[["haut", "Les plus chères"], ["bas", "Les moins chères"]]} />
      <Curseur titre="Nombre minimal de ventes" valeur={e.seuil} min={10} max={200} pas={10} format={entier} onChange={(seuil) => changer({ seuil })} />
      <h2>{entier(rangs.length)} communes classées</h2>
      <div className="defile"><Barres lignes={ordre.slice(0, 60).map((i, r) => ({ cle: i, nom: `${r + 1}. ${court(D.zones.nom[i])}`, valeur: t.m2[i] }))} format={eurosM2} couleur={teinte} onChoix={choisir} /></div>
      <Telecharger nom="classement_zones.csv" entetes={["Rang", "Zone", "Département", "Prix médian au m²", "1er quartile", "3e quartile", "Prix médian", "Surface médiane", "Ventes"]}
        lignes={() => rangs.map((i, r) => [r + 1, D.zones.nom[i], D.zones.dep[i], t.m2[i], t.q1[i], t.q3[i], t.prix[i], t.surface[i], t.n[i]])} />
    </Gabarit>
  );
}

export function Evolution({ D, nom, fiche }) {
  const e = useEtat(), [relatif, setRelatif] = useState(false), liste = annees(D), debut = liste[0], annee = String(e.annee ?? liste.at(-1)), rang = liste.indexOf(annee);
  const globale = variationTerritoire(D, e.territoire, e.type, debut, annee), ecarts = [...variations(D, e, debut, annee)].sort((x, y) => y[1] - x[1]);
  // Lecture : une année toutes les deux secondes, depuis la première.
  useEffect(() => {
    if (!e.lecture) return;
    const t = setTimeout(() => changer(rang < liste.length - 1 ? { annee: +liste[rang + 1] } : { lecture: false }), 2200);
    return () => clearTimeout(t);
  });
  const serie = (code) => { const k = D.territoires.code.indexOf(code); return { nom: nomTerritoire(D, code), valeurs: (relatif ? base100 : (v) => v)(lisser(D.evolutionTerritoire[e.type].m2[k])), couleur: code === REGION ? "#a9a6d8" : COULEURS.hausse }; };
  const lignes = (l) => l.map(([i, v]) => ({ cle: i, nom: court(D.zones.nom[i]), valeur: v })), signe = (v) => (v > 0 ? COULEURS.hausse : COULEURS.baisse);
  const [hausses, baisses] = [ecarts.filter(([, v]) => v > 0).slice(0, 4), ecarts.filter(([, v]) => v < 0).slice(-4).reverse()];
  return (
    <Gabarit nom={nom} fiche={fiche} aide="Au départ, toutes les communes sont à la même hauteur. Celles qui montent s'élèvent en orange, celles qui baissent s'enfoncent en bleu."
      conclusion={liste.length < 2 ? "Il faut au moins deux années de données pour mesurer une évolution." : rang === 0 ? <>Tout part de <b>{debut}</b>. Lancez le temps.</> : globale == null ? "Pas assez de ventes pour mesurer une évolution." : <>En {annee}, le mètre carré a {globale < 0 ? "perdu" : "gagné"} <b>{decimal(Math.abs(globale) * 100)}{"\u00a0"}%</b> depuis {debut} {lieu(D, e.territoire)}.</>}>
      {liste.length > 1 && <div className="temps">
        <button className="bouton bouton-plein" onClick={() => changer(e.lecture ? { lecture: false } : { lecture: true, annee: rang === liste.length - 1 ? +debut : +annee })}>{e.lecture ? "Pause" : "Lancer le temps"}</button>
        <Choix titre="Année" valeur={annee} onChange={(a) => changer({ annee: +a, lecture: false })} options={liste.map((a) => [a, a])} />
      </div>}
      {rang > 0 && <>
        <h2>Les plus fortes hausses</h2>{hausses.length ? <Barres lignes={lignes(hausses)} format={pourcentage} couleur={signe} onChoix={choisir} /> : <p className="note">Aucune commune en hausse.</p>}
        <h2>Les plus fortes baisses</h2>{baisses.length ? <Barres lignes={lignes(baisses)} format={pourcentage} couleur={signe} onChoix={choisir} /> : <p className="note">Aucune commune en baisse.</p>}
      </>}
      <h2>Prix médian au m², mois par mois</h2>
      <Choix titre="Unité de la courbe" valeur={relatif} onChange={setRelatif} options={[[false, "En euros"], [true, "Base 100"]]} />
      <Courbes axe={D.mois} reperes={reperesAnnuels(D.mois)} format={relatif ? decimal : eurosM2} series={[REGION, ...(e.territoire === REGION ? [] : [e.territoire])].map(serie)} />
      <p className="note">{entier(ecarts.length)} communes ont au moins 30 ventes chacune des deux années. Courbe : moyenne sur 3 mois. Les derniers mois peuvent encore être complétés.</p>
      <h2>Nombre de ventes par mois, {nomTerritoire(D, e.territoire)}</h2>
      <Volumes axe={D.mois} reperes={reperesAnnuels(D.mois)} series={(e.type === TOUS ? ["Appartement", "Maison"] : [e.type]).map((t) => ({ nom: t, couleur: COULEURS[t], valeurs: D.evolutionTerritoire[t].n[D.territoires.code.indexOf(e.territoire)] }))} />
      {rang > 0 && <Telecharger nom="variation_zones.csv" entetes={["Zone", "Département", `Prix au m² ${debut}`, `Prix au m² ${annee}`, "Variation (%)", `Ventes ${debut}`, `Ventes ${annee}`]}
        lignes={() => ecarts.map(([i, v]) => { const [x, y] = [debut, annee].map((p) => D.prixZone[e.type][p]); return [D.zones.nom[i], D.zones.dep[i], x.m2[i], y.m2[i], Math.round(v * 1000) / 10, x.n[i], y.n[i]]; })} />}
    </Gabarit>
  );
}

export function Statistiques({ D, nom }) {
  const e = useEtat(), t = territoire(D, e.territoire, e.type, e.periode), cle = `${e.territoire}|${e.type}|${e.periode}`;
  if (!t) return <Gabarit nom={nom} conclusion="Aucune vente pour cette sélection."><Vide /></Gabarit>;
  const [tranches, ventes] = D.distribution[cle], max = Math.max(...ventes), pas = D.meta.largeur_tranche_prix_m2;
  const typologie = D.typologie[cle] ?? {};
  return (
    <Gabarit nom={nom} aide={`Chaque étoile est une vente réelle, tirée au hasard parmi ${entier(D.meta.volumes.ventes)}. À droite les grandes surfaces, en haut les prix élevés, au fond les biens de plusieurs pièces.`}
      conclusion={<>Une vente sur deux se conclut entre <b>{eurosM2(t.q1)}</b> et <b>{eurosM2(t.q3)}</b> {lieu(D, e.territoire)}.</>}>
      <div className="cles"><span><i style={{ background: COULEURS.Appartement }} />Appartement</span><span><i style={{ background: COULEURS.Maison }} />Maison</span></div>
      <h2>Répartition des prix au m²</h2>
      <div className="histogramme" role="img" aria-label={`Le prix médian est de ${eurosM2(t.m2)}`}>
        {Array.from({ length: 40 }, (_, k) => k * pas).map((p) => { const n = ventes[tranches.indexOf(p)] ?? 0; return <i key={p} title={`${entier(p)} à ${eurosM2(p + pas)} : ${entier(n)} ventes`} style={{ height: `${(n / max) * 100}%`, background: teinte(Math.max(PRIX_BAS, p)) }} />; })}
        <b style={{ left: `${(t.m2 / (40 * pas)) * 100}%` }}>{eurosM2(t.m2)}</b>
      </div>
      <div className="bornes"><span>0 €</span><span>{eurosM2(40 * pas)}</span></div>
      {["Surface", "Nombre de pièces"].map((d) => typologie[d] && <section key={d}><h2>{d === "Surface" ? "Prix au m² selon la surface" : "Prix au m² selon le nombre de pièces"}</h2>
        <Barres lignes={typologie[d][0].map((m, i) => ({ cle: m, nom: m, valeur: typologie[d][1][i] }))} format={eurosM2} couleur={teinte} /></section>)}
    </Gabarit>
  );
}

export function Comparer({ D, nom }) {
  const e = useEtat();
  // Face-à-face d'ouverture : la commune la plus chère contre une ville abordable.
  useEffect(() => {
    if (e.a != null || e.b != null) return;
    const [premiere] = classement(D, { territoire: REGION, type: TOUS, periode: TOUTE });
    changer({ a: premiere, b: rival(D, premiere) });
  }, []);
  const cotes = [["a", e.a], ["b", e.b]].map(([c, i]) => ({ c, i, t: i == null ? null : zone(D, i, e.type, e.periode), couleur: COULEURS[c] }));
  const [a, b] = cotes, prets = a.t && b.t, m2 = (t) => e.budget / t.m2;
  const [grand, petit] = prets && m2(a.t) > m2(b.t) ? [a, b] : [b, a];
  return (
    <Gabarit nom={nom} aide="Choisissez deux communes : elles s'arrachent à la carte et se percutent à la même échelle."
      conclusion={prets ? <>Avec {euros(e.budget)}, vous achetez <b>{surface(m2(grand.t))}</b> {versCommune(court(D.zones.nom[grand.i]))}, et <b>{surface(m2(petit.t))}</b> {versCommune(court(D.zones.nom[petit.i]))}.</> : "Pas assez de données pour comparer ces deux communes."}>
      {cotes.map(({ c, i, couleur }) => <div key={c} className="rival" style={{ "--cote": couleur }}><strong>{i == null ? "" : D.zones.nom[i]}</strong><Recherche D={D} titre={`Changer la commune ${c.toUpperCase()}`} invite="Changer de commune" onChoix={(v) => changer({ [c]: v })} /></div>)}
      <Curseur titre="Même budget pour les deux" valeur={e.budget} min={50000} max={2000000} pas={5000} log format={euros} onChange={(budget) => changer({ budget })} />
      {prets && <>
        <div className="plans" role="img" aria-label={`${surface(m2(a.t))} contre ${surface(m2(b.t))}`}>
          {cotes.map(({ c, t, couleur }) => <div key={c}><i style={{ "--cote": couleur, width: `${Math.sqrt(m2(t) / m2(grand.t)) * 100}%` }} /><b className="chiffres">{surface(m2(t))}</b></div>)}
        </div>
        <table><thead className="invisible"><tr><th>Indicateur</th>{cotes.map((x) => <th key={x.c}>{D.zones.nom[x.i]}</th>)}</tr></thead><tbody>
          {[["Prix au m²", "m2", eurosM2], ["Bien médian", "prix", euros], ["Surface médiane", "surface", surface], ["Ventes", "n", entier]].map(([titre, k, f]) => <tr key={k}><th scope="row">{titre}</th>{cotes.map((x) => <td key={x.c} style={{ color: x.couleur }}><Nombre valeur={x.t[k]} format={f} /></td>)}</tr>)}
        </tbody></table>
        <h2>Trimestre par trimestre</h2>
        <Courbes axe={D.trimestres} reperes={reperesAnnuels(D.trimestres)} format={eurosM2} series={cotes.map(({ i, couleur }) => ({ nom: court(D.zones.nom[i]), couleur, valeurs: D.evolutionZone[e.type].m2[i] }))} />
      </>}
    </Gabarit>
  );
}
