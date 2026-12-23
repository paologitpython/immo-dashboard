// Mise en forme française des nombres.
const ABSENT = "n. d.";
const nombre = (decimales) =>
  new Intl.NumberFormat("fr-FR", { minimumFractionDigits: decimales, maximumFractionDigits: decimales });
const [ENTIER, DIXIEME] = [nombre(0), nombre(1)];
const si = (rendu) => (v) => (v == null || Number.isNaN(v) ? ABSENT : rendu(v).replaceAll("\u202f", "\u00a0").replace("-", "−"));

export const entier = si((v) => ENTIER.format(v));
export const decimal = si((v) => DIXIEME.format(v));
export const euros = si((v) => `${ENTIER.format(v)}\u00a0€`);
export const eurosM2 = si((v) => `${ENTIER.format(v)}\u00a0€/m²`);
export const surface = si((v) => `${ENTIER.format(v)}\u00a0m²`);
export const pourcentage = si((v) => `${v > 0 ? "+" : ""}${DIXIEME.format(v * 100)}\u00a0%`);
/** Contraction devant un nom de commune : « au Vésinet », « aux Lilas », « à Meaux ». */
export const versCommune = (nom) => (/^Le /.test(nom) ? `au ${nom.slice(3)}` : /^Les /.test(nom) ? `aux ${nom.slice(4)}` : `à ${nom}`);
/** « Paris 6e Arrondissement » -> « Paris 6e ». */
export const court = (nom) => nom.replace(" Arrondissement", "");
