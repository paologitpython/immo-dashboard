import { useEffect, useRef } from "react";
import { changer } from "../etat.js";
import { entier, euros, eurosM2, surface } from "../formats.js";

const ETAPES = [["lignes_brutes", "Lignes publiées"], ["apres_nature_vente", "Ventes seulement"], ["locaux_distincts", "Locaux distincts"], ["apres_vente_un_seul_logement", "Un seul logement par vente"], ["apres_bornes_surface_prix", "Surface et prix plausibles"], ["ventes_finales", "Ventes analysées"]];

export default function Methode({ D }) {
  const ref = useRef(), { bilan_nettoyage: bilan, seuils: s, perimetre, volumes, source, licence, genere_le: date } = D.meta;
  const jour = (d) => new Date(d).toLocaleDateString("fr-FR");
  useEffect(() => { ref.current.showModal(); }, []);
  return (
    <dialog ref={ref} className="methode" aria-label="Données et méthode" onClose={() => changer({ methode: false })} onClick={(e) => e.target === ref.current && ref.current.close()}>
      <div>
        <button className="fermer" onClick={() => ref.current.close()}>Fermer</button>
        <h2 className="nom">Données et méthode</h2>
        <p>{source}. {licence}. Ventes du {jour(perimetre.premiere_vente)} au {jour(perimetre.derniere_vente)}, calculées le {jour(date)}{D.origine === "secours" ? " (instantané versionné du dépôt)" : ""}.</p>
        <h3>De {entier(bilan.lignes_brutes)} lignes à {entier(bilan.ventes_finales)} ventes</h3>
        <div className="entonnoir">{ETAPES.map(([k, t], r) => <div key={k} style={{ "--rang": r }}><span>{t}</span><b className="chiffres">{entier(bilan[k])}</b><i style={{ width: `${(bilan[k] / bilan.lignes_brutes) * 100}%` }} /></div>)}</div>
        <h3>Ce qui est écarté</h3>
        <p>Surfaces hors de {surface(s.surface_min_m2)} à {surface(s.surface_max_m2)}, prix hors de {euros(s.prix_min_euros)} à {euros(s.prix_max_euros)}, prix au m² hors de {eurosM2(s.prix_m2_min_euros)} à {eurosM2(s.prix_m2_max_euros)}.</p>
        <h3>Lire la scène</h3>
        <ul>
          <li>La hauteur d'une commune est proportionnelle à son prix médian au m². Sa couleur suit une échelle logarithmique, pour distinguer aussi les communes abordables.</li>
          <li>Une commune sombre et plate a trop peu de ventes pour donner un prix fiable, ou se trouve hors du territoire choisi.</li>
          <li>Dans « Les Secousses », la hauteur montre une variation, pas un prix.</li>
          <li>Les points lumineux sont {entier(D.ventes.zone.length)} ventes réelles tirées au hasard. Leur place exacte dans la commune est illustrative.</li>
          {volumes.zones_sans_contour > 0 && <li>{volumes.zones_sans_contour} communes fusionnées n'ont pas de contour : elles figurent dans les listes, pas sur le relief.</li>}
        </ul>
      </div>
    </dialog>
  );
}
