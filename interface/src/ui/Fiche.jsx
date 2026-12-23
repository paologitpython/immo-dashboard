import { TOUTE, annees, rival, variations, zone } from "../calculs.js";
import { aller, changer, useEtat } from "../etat.js";
import { court, entier, euros, eurosM2, pourcentage, surface } from "../formats.js";
import { COULEURS } from "../palette.js";
import { Courbes, Nombre } from "./elements.jsx";

/** Le détail d'une commune, ouvert par un clic sur le relief ou par la recherche. */
export default function Fiche({ D, i }) {
  const { type, periode, territoire, budget } = useEtat(), t = zone(D, i, type, periode), liste = annees(D);
  const variation = variations(D, { territoire, type }, liste[0], liste.at(-1)).get(i);
  return (
    <div className="fiche">
      <button className="fermer" onClick={() => changer({ choisie: null })}>Retour à la région</button>
      <h2 className="nom">{D.zones.nom[i]}</h2>
      <p className="note">{D.territoires.nom[D.territoires.code.indexOf(D.zones.dep[i])]} ({D.zones.dep[i]}), {entier(D.zones.population[i])} habitants</p>
      {!t ? <p className="note">Aucune vente pour cette sélection dans cette commune.</p> : <>
        <div className="vedette"><span>Prix médian au m², {periode === TOUTE ? `${liste[0]} à ${liste.at(-1)}` : periode}</span><strong><Nombre valeur={t.m2} format={eurosM2} /></strong><small>La moitié des ventes entre {eurosM2(t.q1)} et {eurosM2(t.q3)}</small></div>
        <dl className="mesures">
          <div><dt>Ventes</dt><dd>{entier(t.n)}</dd></div><div><dt>Bien médian</dt><dd>{euros(t.prix)}</dd></div>
          <div><dt>Surface médiane</dt><dd>{surface(t.surface)}</dd></div>{liste.length > 1 && <div><dt>{liste[0]} à {liste.at(-1)}</dt><dd>{pourcentage(variation)}</dd></div>}
        </dl>
        <p className="phrase">Avec {euros(budget)}, vous y achetez environ <b>{surface(budget / t.m2)}</b>.</p>
        {t.n < 10 && <p className="note">Moins de 10 ventes : ce prix médian est fragile.</p>}
        <h2>Trimestre par trimestre</h2>
        <Courbes axe={D.trimestres} reperes={D.trimestres.map((q, k) => [k, q.slice(0, 4)]).filter(([k]) => k % 4 === 0)} format={eurosM2} series={[{ nom: court(D.zones.nom[i]), couleur: COULEURS.hausse, valeurs: D.evolutionZone[type].m2[i] }]} />
      </>}
      <button className="bouton bouton-plein" onClick={() => { aller("comparer"); changer({ a: i, b: rival(D, i) }); }}>Lancer une collision</button>
    </div>
  );
}
