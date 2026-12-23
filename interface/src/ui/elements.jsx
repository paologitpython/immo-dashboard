import { useEffect, useId, useMemo, useRef, useState } from "react";
import { csv } from "../calculs.js";
import { entier } from "../formats.js";

const reduit = matchMedia("(prefers-reduced-motion: reduce)").matches;

/** Nombre qui défile vers sa nouvelle valeur. Le lecteur d'écran ne reçoit que la valeur finale. */
export function Nombre({ valeur, format, duree = 900 }) {
  const ref = useRef(), affiche = useRef(valeur == null ? null : 0);
  useEffect(() => {
    if (valeur == null || reduit) { affiche.current = valeur; ref.current.textContent = format(valeur); return; }
    const [depart, t0] = [affiche.current ?? 0, performance.now()];
    let image = requestAnimationFrame(function avancer(t) {
      const k = Math.min(1, Math.max(0, (t - t0) / duree));
      affiche.current = depart + (valeur - depart) * (1 - (1 - k) ** 4);
      ref.current.textContent = format(affiche.current);
      if (k < 1) image = requestAnimationFrame(avancer);
    });
    return () => cancelAnimationFrame(image);
  }, [valeur, format, duree]);
  return <><span ref={ref} aria-hidden className="chiffres" /><span className="invisible">{format(valeur)}</span></>;
}

export function Choix({ titre, valeur, options, onChange }) {
  return (
    <div className="choix" role="group" aria-label={titre}>
      {options.map(([v, texte]) => <button key={v} aria-pressed={v === valeur} onClick={() => onChange(v)}>{texte}</button>)}
    </div>
  );
}

export function Liste({ titre, valeur, options, onChange }) {
  return (
    <label className="liste"><span className="invisible">{titre}</span>
      <select value={valeur} onChange={(e) => onChange(e.target.value)}>{options.map(([v, texte]) => <option key={v} value={v}>{texte}</option>)}</select>
    </label>
  );
}

export function Curseur({ titre, valeur, min, max, pas, format, onChange, log = false }) {
  const id = useId();
  // En échelle logarithmique, 200 000 € et 400 000 € sont aussi éloignés que 1 et 2 M€.
  const vers = (v) => (log ? Math.log(v / min) / Math.log(max / min) : (v - min) / (max - min));
  const depuis = (t) => Math.round((log ? min * (max / min) ** t : min + t * (max - min)) / pas) * pas;
  const borner = (v) => onChange(Math.max(min, Math.min(max, v)));
  // Au clavier, un cran vaut un pas : en échelle logarithmique, l'arrondi annulerait le cran du navigateur.
  const touche = (e) => {
    const sens = { ArrowRight: 1, ArrowUp: 1, ArrowLeft: -1, ArrowDown: -1, PageUp: 10, PageDown: -10 }[e.key];
    if (sens) { e.preventDefault(); borner(valeur + sens * pas); }
  };
  return (
    <div className="curseur">
      <label htmlFor={id}>{titre}</label><output htmlFor={id} className="chiffres">{format(valeur)}</output>
      <input id={id} type="range" min={0} max={1} step={log ? 0.001 : pas / (max - min)} value={vers(valeur)} aria-valuetext={format(valeur)}
        style={{ "--part": `${vers(valeur) * 100}%` }} onKeyDown={touche} onChange={(e) => borner(depuis(+e.target.value))} />
    </div>
  );
}

/** Champ de recherche d'une commune, utilisable au clavier. */
export function Recherche({ D, titre, invite, onChoix }) {
  const [texte, setTexte] = useState(""), [rang, setRang] = useState(0), id = useId();
  const cle = (s) => s.normalize("NFD").replace(/[\u0300-\u036f]/g, "").toLowerCase().replace(/[-'’]/g, " ");
  const cles = useMemo(() => D.zones.nom.map((n, i) => cle(`${n} ${D.zones.dep[i]}`)), [D]);
  const q = cle(texte.trim());
  const resultats = q ? cles.map((c, i) => [c.startsWith(q) ? 0 : c.includes(` ${q}`) ? 1 : c.includes(q) ? 2 : 9, i])
    .filter(([s]) => s < 9).sort((x, y) => x[0] - y[0] || (D.zones.population[y[1]] ?? 0) - (D.zones.population[x[1]] ?? 0)).slice(0, 7).map(([, i]) => i) : [];
  const choisir = (i) => { onChoix(i); setTexte(""); };
  const touche = (e) => {
    const pas = { ArrowDown: 1, ArrowUp: -1 }[e.key];
    if (pas && resultats.length) { e.preventDefault(); setRang((r) => (r + pas + resultats.length) % resultats.length); }
    if (e.key === "Enter" && resultats[rang] != null) choisir(resultats[rang]);
    if (e.key === "Escape") setTexte("");
  };
  return (
    <div className="recherche">
      <input role="combobox" aria-label={titre} aria-expanded={!!q} aria-controls={id} aria-activedescendant={resultats.length ? `${id}-${rang}` : undefined} autoComplete="off"
        placeholder={invite} value={texte} onChange={(e) => { setTexte(e.target.value); setRang(0); }} onKeyDown={touche} onBlur={() => setTimeout(() => setTexte(""), 150)} />
      {q && (
        <ul id={id} role="listbox" aria-label={titre}>
          {resultats.map((i, r) => <li key={i} id={`${id}-${r}`} role="option" aria-selected={r === rang} onPointerDown={(e) => { e.preventDefault(); choisir(i); }}>{D.zones.nom[i]}<span>{D.zones.dep[i]}</span></li>)}
          {!resultats.length && <li className="vide">Aucune commune à ce nom.</li>}
        </ul>
      )}
    </div>
  );
}

/** Courbes sur un même axe, lues au survol. Un trimestre sans donnée laisse un trou. */
export function Courbes({ series, axe, format, reperes, hauteur = 150 }) {
  const [vu, setVu] = useState(null), [l, h, bas] = [340, hauteur, 20];
  const valeurs = series.flatMap((s) => s.valeurs).filter((v) => v != null);
  if (!valeurs.length) return <p className="note">Pas assez de ventes pour tracer une courbe.</p>;
  const [min, max] = [Math.min(...valeurs), Math.max(...valeurs)], marge = (max - min) * 0.12 || max * 0.1;
  const x = (i) => (i / (axe.length - 1)) * l, y = (v) => 14 + (1 - (v - min + marge) / (max - min + 2 * marge)) * (h - bas - 14);
  const trace = (v) => v.map((p, i) => (p == null ? "" : `${i && v[i - 1] != null ? "L" : "M"}${x(i).toFixed(1)},${y(p).toFixed(1)}`)).join("");
  const survoler = (e) => { const r = e.currentTarget.getBoundingClientRect(); setVu(Math.max(0, Math.min(axe.length - 1, Math.round(((e.clientX - r.left) / r.width) * (axe.length - 1))))); };
  return (
    <figure className="graphique">
      <figcaption>
        {series.map((s) => <span key={s.nom}><i style={{ background: s.couleur }} />{s.nom} <b className="chiffres">{format(s.valeurs[vu ?? s.valeurs.findLastIndex((v) => v != null)])}</b></span>)}
        <span className="quand">{axe[vu ?? axe.length - 1]}</span>
      </figcaption>
      <svg viewBox={`0 0 ${l} ${h}`} onPointerMove={survoler} onPointerLeave={() => setVu(null)} role="img" aria-label={`Évolution : ${series.map((s) => s.nom).join(", ")}`}>
        {reperes.map(([i, t]) => <g key={i}><line x1={x(i)} x2={x(i)} y1={8} y2={h - bas} className="grille" /><text x={x(i) + 3} y={h - 5}>{t}</text></g>)}
        {series.map((s) => <path key={`${s.nom}${trace(s.valeurs)}`} d={trace(s.valeurs)} pathLength={1} className={s.valeurs.includes(null) ? "" : "trace"} fill="none" stroke={s.couleur} strokeWidth={2.2} strokeLinejoin="round" strokeLinecap="round" />)}
        {vu != null && <line x1={x(vu)} x2={x(vu)} y1={8} y2={h - bas} className="viseur" />}
        {vu != null && series.map((s) => s.valeurs[vu] != null && <circle key={s.nom} cx={x(vu)} cy={y(s.valeurs[vu])} r={4} fill={s.couleur} />)}
      </svg>
    </figure>
  );
}

/** Barres mensuelles empilées par type de bien. */
export function Volumes({ series, axe, reperes, hauteur = 110 }) {
  const [vu, setVu] = useState(null), [l, h] = [340, hauteur], total = axe.map((_, i) => series.reduce((s, x) => s + (x.valeurs[i] ?? 0), 0)), max = Math.max(...total);
  const pas = l / axe.length, i0 = vu ?? axe.length - 1;
  return (
    <figure className="graphique">
      <figcaption>{series.map((s) => <span key={s.nom}><i style={{ background: s.couleur }} />{s.nom} <b className="chiffres">{entier(s.valeurs[i0] ?? 0)}</b></span>)}<span className="quand">{axe[i0]}</span></figcaption>
      <svg viewBox={`0 0 ${l} ${h}`} role="img" aria-label="Nombre de ventes par mois" onPointerLeave={() => setVu(null)}
        onPointerMove={(e) => { const r = e.currentTarget.getBoundingClientRect(); setVu(Math.max(0, Math.min(axe.length - 1, Math.floor(((e.clientX - r.left) / r.width) * axe.length)))); }}>
        {reperes.map(([i, t]) => <text key={i} x={i * pas} y={h - 4}>{t}</text>)}
        {axe.map((m, i) => { let base = h - 20; return series.map((s) => { const g = ((s.valeurs[i] ?? 0) / max) * (h - 28); base -= g; return <rect key={s.nom + m} x={i * pas} y={base} width={pas - 1} height={g} fill={s.couleur} opacity={vu == null || vu === i ? 1 : 0.45} />; }); })}
      </svg>
    </figure>
  );
}

/** Barres horizontales ; `onChoix` les rend cliquables. */
export function Barres({ lignes, format, couleur, onChoix }) {
  const max = Math.max(...lignes.map((l) => Math.abs(l.valeur)));
  const Ligne = onChoix ? "button" : "div";
  return (
    <div className="barres">
      {lignes.map((l, r) => (
        <Ligne key={l.cle} onClick={onChoix && (() => onChoix(l.cle))} style={{ "--rang": r }}>
          <span>{l.nom}</span><b className="chiffres">{format(l.valeur)}</b>
          <i style={{ width: `${(Math.abs(l.valeur) / max) * 100}%`, background: couleur(l.valeur) }} />
        </Ligne>
      ))}
    </div>
  );
}

export function Telecharger({ nom, entetes, lignes }) {
  const lancer = () => {
    const url = URL.createObjectURL(new Blob([csv(entetes, lignes())], { type: "text/csv;charset=utf-8" }));
    Object.assign(document.createElement("a"), { href: url, download: nom }).click();
    setTimeout(() => URL.revokeObjectURL(url), 1000);
  };
  return <button className="bouton" onClick={lancer}>Télécharger en CSV</button>;
}
