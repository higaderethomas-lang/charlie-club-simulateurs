import type { Graphique } from "@/lib/api";
import { ecrireNombre } from "@/lib/format";

// Tout ce qui se calcule avant de dessiner : l'échelle, les positions, les textes.
// Aucun montant nouveau n'est créé ici, on place seulement ceux du moteur.

/** Taille moyenne d'un caractère de l'axe (11 px), pour savoir si un texte tient. */
const CARACTERE = 6.1;
const LIGNE = 14;
const EPAISSEUR = 24;
const HAUTEUR = 190;

const nombre = (v: number, decimales: number) =>
  // `+ 0` transforme -0 en 0, pour ne jamais lire « -0 € ».
  ecrireNombre(Number(v.toFixed(decimales)) + 0);
const suffixe = (unite: string) => (unite === "eur" ? "\u00a0€" : unite === "pct" ? "\u00a0%" : "");

/** « 84 901 € », « 3,25 % » : la valeur complète. */
export function valeurExacte(v: number | null, unite: string): string {
  return v === null ? "pas de valeur" : nombre(v, unite === "eur" ? 0 : 2) + suffixe(unite);
}

/** « 120 k€ », « 1,2 M€ ». `plafond` est la plus grande valeur de l'axe : elle choisit l'abréviation. */
export function valeurCourte(v: number, unite: string, plafond: number): string {
  if (unite !== "eur" || v === 0 || plafond < 10_000) return valeurExacte(v, unite);
  return plafond < 1_000_000 ? `${nombre(v / 1000, 1)}\u00a0k€` : `${nombre(v / 1_000_000, 2)}\u00a0M€`;
}

/** Le texte d'une graduation. Ses décimales suivent le pas, sinon deux graduations voisines se liraient pareil. */
function texteAxe(v: number, unite: string, e: Echelle): string {
  const [a, b] = e.graduations;
  const haut = plafond(e);
  const [diviseur, fin] =
    unite !== "eur" || haut < 10_000 || v === 0 ? [1, suffixe(unite)] : haut < 1_000_000 ? [1000, "\u00a0k€"] : [1_000_000, "\u00a0M€"];
  const pas = (b - a) / diviseur;
  const decimales = [0, 1, 2, 3, 4, 5, 6].find((d) => Math.abs(pas - Number(pas.toFixed(d))) < pas * 1e-6) ?? 6;
  return nombre(v / diviseur, decimales) + fin;
}

export interface Echelle {
  min: number;
  max: number;
  graduations: number[];
}

/** Des graduations rondes autour des valeurs. Les barres partent toujours de zéro. */
export function echelle(valeurs: number[], avecZero = true, combien = 4): Echelle {
  let bas = Math.min(...valeurs, ...(avecZero || valeurs.length === 0 ? [0] : []));
  let haut = Math.max(...valeurs, ...(avecZero || valeurs.length === 0 ? [0] : []));
  if (bas === haut) {
    const marge = Math.abs(bas) * 0.1 || 1;
    if (!avecZero) bas -= marge;
    haut += marge;
  }
  const brut = (haut - bas) / combien;
  const puissance = 10 ** Math.floor(Math.log10(brut));
  const pas = [1, 2, 2.5, 5, 10].map((m) => m * puissance).find((p) => p >= brut * 0.999)!;
  const premier = Math.floor(bas / pas);
  const dernier = Math.ceil(haut / pas);
  // On multiplie au lieu d'additionner : 0,1 + 0,2 ne tombe pas juste.
  const graduations = Array.from({ length: dernier - premier + 1 }, (_, i) => Number(((premier + i) * pas).toPrecision(12)));
  // Sous zéro, l'axe s'arrête près de la plus basse valeur : sinon -50 k€ prendrait la place de -1 M€.
  const min = bas < 0 ? Math.max(graduations[0], bas - (haut - bas) * 0.06) : graduations[0];
  return { min, max: graduations.at(-1)!, graduations: graduations.filter((g) => g >= min) };
}

/** Coupe un libellé entre les mots, en lignes d'au plus `max` caractères quand c'est possible. */
export function couper(texte: string, max: number): string[] {
  const lignes: string[] = [];
  // « 11 % » et « époux : » ne se séparent pas.
  for (const mot of texte.split(/ (?![%€:;?!»])/)) {
    const derniere = lignes.at(-1);
    if (derniere !== undefined && derniere.length + 1 + mot.length <= max) lignes[lignes.length - 1] = `${derniere} ${mot}`;
    else lignes.push(mot);
  }
  return lignes;
}

const largeurTexte = (texte: string) => texte.length * CARACTERE;
/** La marge de gauche : les chiffres de l'axe, tous de même largeur, sont un peu plus larges que le texte. */
const margeAxe = (g: Graphique, e: Echelle) => Math.max(0, ...e.graduations.map((v) => texteAxe(v, g.unite, e).length)) * 6.8 + 8;
const plusLong = (textes: string[]) => Math.max(0, ...textes.map(largeurTexte));
const presentes = (g: Graphique) => g.series.flatMap((s) => s.valeurs.filter((v) => v !== null));
const plafond = (e: Echelle) => Math.max(Math.abs(e.min), Math.abs(e.max));

export interface Texte {
  x: number;
  y: number;
  lignes: string[];
  ancre: "start" | "middle" | "end";
}

/** La zone sensible d'un point de l'axe. `x` est le milieu à côté duquel se place l'infobulle. */
interface Zone {
  gauche: number;
  haut: number;
  largeur: number;
  hauteur: number;
  x: number;
}

interface Plan {
  hauteur: number;
  zones: Zone[];
  etiquettes: Texte[];
  graduations: { position: number; texte: string; zero: boolean }[];
  /** Le rectangle où se dessinent les valeurs. */
  cadre: { gauche: number; droite: number; haut: number; bas: number };
  repere: number | null;
}

interface Segment {
  serie: number;
  de: number;
  a: number;
  trace: string;
}

export interface PlanBarres extends Plan {
  /** Vrai si les barres sont horizontales. */
  couche: boolean;
  segments: Segment[];
  valeurs: Texte[];
}

export interface PlanCourbes extends Plan {
  lignes: { serie: number; troncons: { x: number; y: number }[][] }[];
  /** Vrai si l'axe ne part pas de zéro : un petit écart y paraît grand, il faut le dire. */
  sansZero: boolean;
  /** L'ordonnée d'où partent les surfaces. */
  base: number;
}

/** Une barre arrondie du seul côté de sa valeur. `c` est sa position sur l'axe des libellés. */
function trace(couche: boolean, c: number, epaisseur: number, de: number, a: number, arrondi: boolean): string {
  const p = (cat: number, val: number) => (couche ? `${r(val)} ${r(cat)}` : `${r(cat)} ${r(val)}`);
  const rayon = arrondi ? Math.min(4, Math.abs(a - de), epaisseur / 2) : 0;
  const v = a - Math.sign(a - de) * rayon;
  const fin = c + epaisseur;
  return `M${p(c, de)}L${p(c, v)}Q${p(c, a)} ${p(c + rayon, a)}L${p(fin - rayon, a)}Q${p(fin, a)} ${p(fin, v)}L${p(fin, de)}Z`;
}
const r = (v: number) => Math.round(v * 100) / 100;

/** Les extrémités de chaque barre, avant toute mise à l'échelle : empilées, ou toutes depuis zéro. */
function bornes(g: Graphique): { point: number; serie: number; de: number; a: number; bout: boolean }[] {
  const empile = g.nature === "colonnes_empilees";
  return g.abscisses.flatMap((_, point) => {
    let haut = 0;
    let bas = 0;
    const barres = g.series.flatMap((s, serie) => {
      const v = s.valeurs[point] ?? null;
      if (v === null || (empile && v === 0)) return [];
      if (!empile) return [{ point, serie, de: 0, a: v, bout: true }];
      const de = v > 0 ? haut : bas;
      if (v > 0) haut += v;
      else bas += v;
      return [{ point, serie, de, a: de + v, bout: false }];
    });
    // Seule la dernière barre de chaque pile est arrondie.
    return barres.map((b) => ({ ...b, bout: b.bout || b.a === (b.a > 0 ? haut : bas) }));
  });
}

/** Des libellés courts comme des années : on peut n'en montrer qu'un sur deux ou sur cinq. */
const sontCourts = (abscisses: string[]) => abscisses.length > 4 && abscisses.every((a) => a.length <= 8);

export function planBarres(g: Graphique, largeur: number): PlanBarres {
  const toutes = bornes(g);
  const valeurs = [...toutes.flatMap((b) => [b.de, b.a]), ...(g.repere === null ? [] : [g.repere])];
  const e = echelle(valeurs, true, largeur < 480 ? 3 : 4);
  const marge = margeAxe(g, e);
  const pas = (largeur - marge - 4) / g.abscisses.length;
  const coupes = g.abscisses.map((a) => couper(a, Math.floor((pas - 6) / CARACTERE)));
  const tiennent = coupes.every((lignes) => lignes.length <= 3 && plusLong(lignes) <= pas - 4);
  const couche = g.nature === "barres" || !(tiennent || sontCourts(g.abscisses));
  return couche ? barresCouchees(g, largeur, toutes, e) : barresDebout(g, largeur, toutes, e, marge, tiennent ? coupes : null);
}

type Bornes = ReturnType<typeof bornes>;

const cote = (g: Graphique) => (g.nature === "colonnes_empilees" ? 1 : g.series.length);

function barresDebout(g: Graphique, largeur: number, toutes: Bornes, e: Echelle, marge: number, coupes: string[][] | null): PlanBarres {
  const n = g.abscisses.length;
  const cadre = { gauche: marge, droite: largeur - 4, haut: 20, bas: 20 + HAUTEUR };
  const pas = (cadre.droite - cadre.gauche) / n;
  const parPoint = cote(g);
  const epaisseur = Math.max(1, Math.min(EPAISSEUR, (pas * 0.7 - 2 * (parPoint - 1)) / parPoint));
  const groupe = epaisseur * parPoint + 2 * (parPoint - 1);
  const y = (v: number) => cadre.bas - ((v - e.min) / (e.max - e.min)) * HAUTEUR;
  const centre = (i: number) => cadre.gauche + pas * (i + 0.5);

  // Une seule série et de la place : la valeur s'écrit au bout de la barre.
  const ecrire = [valeurExacte, (v: number, u: string) => valeurCourte(v, u, plafond(e))].find(
    (f) => g.series.length === 1 && n <= 12 && toutes.every((b) => largeurTexte(f(b.a, g.unite)) <= pas - 4),
  );
  const sousZero = ecrire !== undefined && toutes.some((b) => b.a < 0) ? LIGNE : 0;
  const hautTexte = cadre.bas + sousZero + 16;
  const etiquettes = coupes
    ? coupes.map((lignes, i): Texte => ({ x: centre(i), y: hautTexte, lignes, ancre: "middle" }))
    : espacer(g.abscisses, centre, pas, hautTexte, largeur);
  const hauteur = hautTexte + (Math.max(...etiquettes.map((t) => t.lignes.length)) - 1) * LIGNE + 6;

  return {
    couche: false, hauteur, cadre, etiquettes,
    segments: toutes.map((b) => {
      const c = centre(b.point) - groupe / 2 + (parPoint > 1 ? b.serie * (epaisseur + 2) : 0);
      return { serie: b.serie, de: b.de, a: b.a, trace: trace(false, c, epaisseur, ...joint(y(b.de), y(b.a), b.de), b.bout) };
    }),
    valeurs: ecrire
      ? toutes.map((b) => ({ x: centre(b.point), y: b.a < 0 ? y(b.a) + 14 : y(b.a) - 6, lignes: [ecrire(b.a, g.unite)], ancre: "middle" }))
      : [],
    zones: g.abscisses.map((_, i) => ({ gauche: cadre.gauche + pas * i, haut: 0, largeur: pas, hauteur, x: centre(i) })),
    graduations: e.graduations.map((v) => ({ position: y(v), texte: texteAxe(v, g.unite, e), zero: v === 0 })),
    repere: g.repere === null ? null : y(g.repere),
  };
}

/** Laisse 2 px de fond entre deux barres empilées, sans faire disparaître les plus fines. */
function joint(de: number, a: number, valeurDeDepart: number): [number, number] {
  if (valeurDeDepart === 0) return [de, a];
  const ecart = Math.min(2, Math.abs(a - de) / 2);
  return [de + Math.sign(a - de) * ecart, a];
}

function barresCouchees(g: Graphique, largeur: number, toutes: Bornes, e: Echelle): PlanBarres {
  // Sur un écran étroit, le libellé passe au-dessus de sa barre.
  const aCote = largeur >= 560;
  const colonne = aCote ? Math.min(plusLong(g.abscisses) + 12, largeur * 0.38) : 0;
  const textes = g.abscisses.map((a) => couper(a, Math.floor(((aCote ? colonne - 12 : largeur) - 2) / CARACTERE)));
  const seule = g.series.length === 1;
  const placeValeur = seule ? plusLong(toutes.map((b) => valeurExacte(b.a, g.unite))) + 10 : 22;
  const cadre = {
    gauche: colonne + (e.min < 0 ? placeValeur : aCote ? 0 : 1),
    droite: largeur - placeValeur,
    haut: 4,
    bas: 0,
  };
  const x = (v: number) => cadre.gauche + ((v - e.min) / (e.max - e.min)) * (cadre.droite - cadre.gauche);
  const parPoint = cote(g);
  const epaisseur = parPoint > 1 ? 12 : 16;
  const groupe = epaisseur * parPoint + 2 * (parPoint - 1);

  let haut = cadre.haut;
  const rangs = textes.map((lignes) => {
    const texte = lignes.length * LIGNE;
    const hauteur = (aCote ? Math.max(texte, groupe) : texte + 4 + groupe) + 12;
    const barre = aCote ? haut + (hauteur - groupe) / 2 : haut + 6 + texte + 4;
    const premiere = aCote ? haut + (hauteur - texte) / 2 + 11 : haut + 6 + 11;
    const rang = { haut, hauteur, barre, premiere, lignes };
    haut += hauteur;
    return rang;
  });
  cadre.bas = haut;

  return {
    // Quand chaque barre porte sa valeur, l'axe n'apprend rien de plus.
    couche: true, cadre, hauteur: haut + (seule ? 4 : 22),
    etiquettes: rangs.map((l) => ({ x: aCote ? colonne - 12 : 0, y: l.premiere, lignes: l.lignes, ancre: aCote ? "end" : "start" })),
    segments: toutes.map((b) => {
      const c = rangs[b.point].barre + (parPoint > 1 ? b.serie * (epaisseur + 2) : 0);
      return { serie: b.serie, de: b.de, a: b.a, trace: trace(true, c, epaisseur, ...joint(x(b.de), x(b.a), b.de), b.bout) };
    }),
    valeurs: seule
      ? toutes.map((b) => ({
          x: x(b.a) + (b.a < 0 ? -6 : 6), y: rangs[b.point].barre + epaisseur / 2 + 4,
          lignes: [valeurExacte(b.a, g.unite)], ancre: b.a < 0 ? "end" : "start",
        }))
      : [],
    zones: rangs.map((l) => ({ gauche: 0, haut: l.haut, largeur, hauteur: l.hauteur, x: (cadre.gauche + cadre.droite) / 2 })),
    graduations: e.graduations
      .filter((v) => !seule || v === 0)
      .map((v) => ({ position: x(v), texte: seule ? "" : texteAxe(v, g.unite, e), zero: v === 0 })),
    repere: g.repere === null ? null : x(g.repere),
  };
}

/** Garde un libellé sur 1, 2, 5, 10… pour qu'ils ne se touchent pas. */
function espacer(abscisses: string[], centre: (i: number) => number, pas: number, y: number, largeur: number): Texte[] {
  const place = plusLong(abscisses) + 14;
  const saut = [1, 2, 5, 10, 20, 50, 100].find((s) => s * pas >= place) ?? abscisses.length;
  return abscisses.flatMap((a, i): Texte[] => {
    if (i % saut !== 0) return [];
    const demi = largeurTexte(a) / 2;
    return [{ x: Math.max(demi, Math.min(largeur - demi, centre(i))), y, lignes: [a], ancre: "middle" }];
  });
}

export function planCourbes(g: Graphique, largeur: number): PlanCourbes {
  // Une surface se lit depuis zéro. Une simple ligne se lit par sa forme : l'axe suit les valeurs.
  const e = echelle([...presentes(g), ...(g.repere === null ? [] : [g.repere])], g.nature === "aire", largeur < 480 ? 3 : 4);
  const marge = margeAxe(g, e);
  const cadre = { gauche: marge, droite: largeur - 8, haut: 10, bas: 10 + HAUTEUR };
  const n = g.abscisses.length;
  const pas = n > 1 ? (cadre.droite - cadre.gauche - 12) / (n - 1) : cadre.droite - cadre.gauche;
  const x = (i: number) => (n > 1 ? cadre.gauche + 6 + pas * i : (cadre.gauche + cadre.droite) / 2);
  const y = (v: number) => cadre.bas - ((v - e.min) / (e.max - e.min)) * HAUTEUR;
  const hauteur = cadre.bas + 24;
  return {
    hauteur, cadre,
    sansZero: e.min > 0 || e.max < 0,
    base: y(Math.min(Math.max(0, e.min), e.max)),
    lignes: g.series.map((s, serie) => {
      const troncons: { x: number; y: number }[][] = [[]];
      s.valeurs.forEach((v, i) => (v === null ? troncons.push([]) : troncons.at(-1)!.push({ x: r(x(i)), y: r(y(v)) })));
      return { serie, troncons: troncons.filter((t) => t.length > 0) };
    }),
    etiquettes: espacer(g.abscisses.map((a) => a.replace(/ \(.*\)$/, "")), x, pas, cadre.bas + 18, largeur),
    zones: g.abscisses.map((_, i) => ({ gauche: x(i) - pas / 2, haut: 0, largeur: pas, hauteur, x: x(i) })),
    graduations: e.graduations.map((v) => ({ position: y(v), texte: texteAxe(v, g.unite, e), zero: v === 0 })),
    repere: g.repere === null ? null : y(g.repere),
  };
}

/** Une date à signaler sous une courbe. */
export interface Repere { rang: number; numero: number }
export interface PointDeRepere { numero: number; x: number; y: number }

const ETAGE = 21;

/** Place les numéros sous l'axe. Deux dates trop proches passent sur deux étages. */
export function poserReperes(plan: PlanCourbes, reperes: Repere[]): { hauteur: number; points: PointDeRepere[] } {
  const derniers: number[] = [];
  const points = [...reperes].filter((d) => plan.zones[d.rang]).sort((a, b) => a.rang - b.rang || a.numero - b.numero).map((d) => {
    const x = r(plan.zones[d.rang].x);
    const libre = derniers.findIndex((fin) => x - fin >= ETAGE);
    const etage = libre === -1 ? derniers.length : libre;
    derniers[etage] = x;
    return { numero: d.numero, x, y: plan.hauteur + 11 + etage * ETAGE };
  });
  return { hauteur: derniers.length * ETAGE + (derniers.length > 0 ? 2 : 0), points };
}

/** « Revenu à maintenir : 3 600 € », sans répéter un montant déjà écrit dans le libellé. */
export function texteDuRepere(g: Graphique): string | null {
  if (g.repere === null) return null;
  const valeur = valeurExacte(g.repere, g.unite);
  const libelle = g.repere_libelle || "Repère";
  const sansEspace = (t: string) => t.replace(/\s/g, "");
  return sansEspace(libelle).includes(sansEspace(valeur)) ? libelle : `${libelle} : ${valeur}`;
}

/** « Année 5 » quand le moteur numérote les années à partir de 1. Une date ou un âge reste tel quel. */
export function nomDuPoint({ abscisses }: Graphique, point: number): string {
  return abscisses.every((a, i) => a === String(i + 1)) ? `Année ${abscisses[point]}` : abscisses[point];
}

/** Le graphique en quelques phrases, pour qui ne le voit pas. */
export function resumer(g: Graphique): string {
  const phrases = g.series.map((s) => {
    const points = g.abscisses.flatMap((_, i) => (s.valeurs[i] == null ? [] : [{ a: nomDuPoint(g, i), v: s.valeurs[i] }]));
    if (points.length === 0) return `${s.libelle}. Pas de valeur.`;
    if (points.length <= 6) return `${s.libelle}. ${points.map((p) => `${p.a} : ${valeurExacte(p.v, g.unite)}`).join(", ")}.`;
    const dire = (p: { a: string; v: number }) => `${valeurExacte(p.v, g.unite)} (${p.a})`;
    const bas = points.reduce((m, p) => (p.v < m.v ? p : m));
    const haut = points.reduce((m, p) => (p.v > m.v ? p : m));
    return `${s.libelle}. De ${dire(points[0])} à ${dire(points.at(-1)!)}, au plus bas ${dire(bas)}, au plus haut ${dire(haut)}.`;
  });
  const repere = texteDuRepere(g);
  return [...phrases, ...(repere ? [`${repere}.`] : [])].join(" ");
}
