"use client";

import { useEffect, useId, useRef, useState } from "react";
import type { Graphique as Donnees } from "@/lib/api";
import { nomDuPoint, planBarres, planCourbes, poserReperes, resumer, texteDuRepere, valeurExacte, type PlanBarres, type PlanCourbes, type PointDeRepere, type Repere, type Texte } from "@/lib/graphique";

// Une série se reconnaît à sa couleur ET à un second signe : hachures pour les barres, pointillés
// pour les courbes. Le moteur n'envoie jamais plus de cinq séries.
const TEINTES = ["text-serie-1", "text-serie-2", "text-serie-3", "text-serie-4", "text-serie-5"];
const HACHURES: Record<number, number> = { 2: 45, 3: -45 };
const POINTILLES = [undefined, "7 4", "2 4", "10 4 2 4", "14 4"];
const rang = (serie: number) => Math.min(serie, TEINTES.length - 1);

/** Un graphique du résultat. Le survol, le doigt ou les flèches du clavier donnent la valeur exacte. */
export function Graphique({ largeurFixe, reperes = [], ...donnees }: Donnees & {
  /** Des dates à signaler sous une courbe, numérotées pour renvoyer à une liste. */
  reperes?: Repere[];
  /** Sur une feuille, rien ne mesure la place : le dessin garde cette largeur et se met à l'échelle. */
  largeurFixe?: number;
}) {
  const { titre, lecture, abscisses, series, nature, unite } = donnees;
  const id = useId();
  const cadre = useRef<HTMLDivElement>(null);
  const mesuree = useLargeur(cadre);
  const largeur = largeurFixe ?? mesuree;
  const [actif, setActif] = useState<number | null>(null);
  if (abscisses.length === 0 || series.length === 0) return null;

  const enCourbes = nature === "courbe" || nature === "aire";
  const plan = enCourbes ? planCourbes(donnees, largeur) : planBarres(donnees, largeur);
  const dates = "lignes" in plan ? poserReperes(plan, reperes) : null;
  const hauteurTotale = plan.hauteur + (dates?.hauteur ?? 0);
  const couche = "couche" in plan && plan.couche;
  const point = actif === null ? null : Math.min(actif, abscisses.length - 1);
  const courant = point ?? 0;

  function auClavier(e: React.KeyboardEvent) {
    const dernier = abscisses.length - 1;
    const cibles: Record<string, number | null> = {
      ArrowRight: Math.min(dernier, courant + 1),
      ArrowLeft: Math.max(0, courant - 1),
      ...(couche && { ArrowDown: Math.min(dernier, courant + 1), ArrowUp: Math.max(0, courant - 1) }),
      Home: 0,
      End: dernier,
      Escape: null,
    };
    if (!(e.key in cibles)) return;
    e.preventDefault();
    setActif(cibles[e.key]);
  }

  return (
    <figure aria-labelledby={`${id}-titre`} aria-describedby={`${id}-resume`}>
      <h3 id={`${id}-titre`} className="text-body-lg font-medium text-ink">{titre}</h3>
      {lecture && <p className="mt-1 text-meta text-muted">{lecture}</p>}
      <p id={`${id}-resume`} className="sr-only">{resumer(donnees)}</p>
      <Legende donnees={donnees} enCourbes={enCourbes} />
      <div
        ref={cadre}
        role="slider"
        tabIndex={0}
        aria-label={`Valeurs du graphique : ${titre}`}
        aria-valuemin={1}
        aria-valuemax={abscisses.length}
        aria-valuenow={courant + 1}
        aria-valuetext={`${nomDuPoint(donnees, courant)}. ${series.map((s) => `${s.libelle} : ${valeurExacte(s.valeurs[courant] ?? null, unite)}`).join(", ")}`}
        className="relative mt-3 rounded-sm"
        onFocus={() => setActif((a) => a ?? 0)}
        onBlur={() => setActif(null)}
        onKeyDown={auClavier}
        onPointerLeave={(e) => e.pointerType !== "touch" && setActif(null)}
      >
        <svg
          {...(largeurFixe ? { width: "100%" } : { width: largeur, height: hauteurTotale })}
          viewBox={`0 0 ${largeur} ${hauteurTotale}`} aria-hidden="true" className="block max-w-full text-label"
        >
          {point !== null && !enCourbes && (
            <rect x={plan.zones[point].gauche} y={plan.zones[point].haut} width={plan.zones[point].largeur} height={couche ? plan.zones[point].hauteur : plan.cadre.bas} rx={4} className="fill-paper-2" />
          )}
          <Axe plan={plan} couche={couche} />
          {dates && <Dates points={dates.points} haut={plan.cadre.haut} />}
          {"segments" in plan ? <Barres plan={plan} id={id} /> : <Courbes plan={plan} aire={nature === "aire"} />}
          {plan.repere !== null && <Trait couche={couche} position={plan.repere} plan={plan} strokeWidth={1.5} strokeDasharray="6 4" className="stroke-ink-2" />}
          {plan.etiquettes.map((t, i) => <Etiquette key={i} {...t} className="fill-ink-2" />)}
          {point !== null && "lignes" in plan && <Viseur plan={plan} x={plan.zones[point].x} />}
          {plan.zones.map((z, i) => (
            <rect
              key={i} data-zone="" x={z.gauche} y={z.haut} width={z.largeur} height={z.hauteur} fill="transparent"
              onPointerEnter={() => setActif(i)} onPointerDown={() => setActif(i)}
            />
          ))}
        </svg>
        {point !== null && <Infobulle donnees={donnees} point={point} x={plan.zones[point].x} hauteur={hauteurInfobulle(plan, couche, point, largeur)} largeur={largeur} enCourbes={enCourbes} />}
      </div>
      {"sansZero" in plan && plan.sansZero && <p className="mt-1 text-meta text-muted">L&apos;axe des valeurs ne part pas de zéro.</p>}
    </figure>
  );
}

/** La largeur disponible : le dessin s'y adapte, ses textes gardent leur taille. */
function useLargeur(ref: React.RefObject<HTMLDivElement | null>): number {
  const [largeur, setLargeur] = useState(640);
  useEffect(() => {
    if (!ref.current || typeof ResizeObserver === "undefined") return;
    const observateur = new ResizeObserver(([e]) => e.contentRect.width > 0 && setLargeur(Math.floor(e.contentRect.width)));
    observateur.observe(ref.current);
    return () => observateur.disconnect();
  }, [ref]);
  return largeur;
}

type UnPlan = PlanBarres | PlanCourbes;

function Trait({ couche, position, plan: { cadre }, ...props }: { couche: boolean; position: number; plan: UnPlan } & React.SVGProps<SVGLineElement>) {
  return couche
    ? <line x1={position} x2={position} y1={cadre.haut} y2={cadre.bas} {...props} />
    : <line x1={cadre.gauche} x2={cadre.droite} y1={position} y2={position} {...props} />;
}

function Axe({ plan, couche }: { plan: UnPlan; couche: boolean }) {
  return plan.graduations.map((g) => (
    <g key={g.position}>
      <Trait couche={couche} position={g.position} plan={plan} className={g.zero ? "stroke-line-field" : "stroke-line-soft"} />
      <text x={couche ? g.position : plan.cadre.gauche - 8} y={couche ? plan.cadre.bas + 16 : g.position + 4} textAnchor={!couche ? "end" : g.position < 12 ? "start" : "middle"} className="fill-muted tabular-nums">
        {g.texte}
      </text>
    </g>
  ));
}

function Etiquette({ x, y, lignes, ancre, className }: Texte & { className: string }) {
  // Un liseré clair garde le texte lisible quand un axe passe dessous.
  return (
    <text x={x} y={y} textAnchor={ancre} strokeWidth={3} paintOrder="stroke" className={`stroke-paper ${className}`}>
      {lignes.map((ligne, i) => <tspan key={i} x={x} dy={i === 0 ? 0 : 14}>{ligne}</tspan>)}
    </text>
  );
}

function Hachures({ id, serie }: { id: string; serie: number }) {
  return (
    <pattern id={`${id}-${serie}`} width={6} height={6} patternUnits="userSpaceOnUse" patternTransform={`rotate(${HACHURES[serie]})`} className={TEINTES[serie]}>
      <rect width={6} height={6} fill="currentColor" />
      <line x1={0} x2={0} y1={0} y2={6} strokeWidth={2.5} className="stroke-paper" />
    </pattern>
  );
}
const remplissage = (id: string, serie: number) => (serie in HACHURES ? `url(#${id}-${serie})` : "currentColor");

function Barres({ plan, id }: { plan: PlanBarres; id: string }) {
  return (
    <>
      <defs>{Object.keys(HACHURES).map((s) => <Hachures key={s} id={id} serie={Number(s)} />)}</defs>
      {plan.segments.map((s, i) => (
        <path key={i} data-marque="" d={s.trace} fill={remplissage(id, rang(s.serie))} className={TEINTES[rang(s.serie)]} />
      ))}
      {plan.valeurs.map((t, i) => <Etiquette key={i} {...t} className="fill-ink font-medium tabular-nums" />)}
    </>
  );
}

function Courbes({ plan, aire }: { plan: PlanCourbes; aire: boolean }) {
  // La série principale se dessine en dernier, au-dessus des autres.
  return [...plan.lignes].reverse().map(({ serie, troncons }) => (
    <g key={serie} className={TEINTES[rang(serie)]}>
      {troncons.map((points, i) => {
        const ligne = points.map((p) => `${p.x} ${p.y}`).join("L");
        if (points.length === 1) return <circle key={i} data-marque="" cx={points[0].x} cy={points[0].y} r={4} fill="currentColor" />;
        return (
          <g key={i}>
            {aire && <path d={`M${points[0].x} ${plan.base}L${ligne}L${points.at(-1)!.x} ${plan.base}Z`} fill="currentColor" opacity={0.1} />}
            <path data-marque="" d={`M${ligne}`} fill="none" stroke="currentColor" strokeWidth={2} strokeLinejoin="round" strokeDasharray={POINTILLES[rang(serie)]} />
          </g>
        );
      })}
    </g>
  ));
}

/** Les dates signalées : un trait fin à travers la courbe, un numéro sous l'axe. */
function Dates({ points, haut }: { points: PointDeRepere[]; haut: number }) {
  return points.map((p) => (
    <g key={p.numero} data-repere="">
      <line x1={p.x} x2={p.x} y1={haut} y2={p.y - 9} strokeDasharray="2 3" className="stroke-line-field" />
      <circle cx={p.x} cy={p.y} r={9} className="fill-accent-soft" />
      <text x={p.x} y={p.y + 4} textAnchor="middle" className="fill-accent-ink font-medium tabular-nums">{p.numero}</text>
    </g>
  ));
}

/** Le trait vertical et les points de la date survolée. */
function Viseur({ plan, x }: { plan: PlanCourbes; x: number }) {
  return (
    <>
      <line x1={x} x2={x} y1={plan.cadre.haut} y2={plan.cadre.bas} className="stroke-line-field" />
      {plan.lignes.flatMap(({ serie, troncons }) =>
        troncons.flat().filter((p) => Math.abs(p.x - x) < 0.02).map((p) => (
          <circle key={serie} cx={p.x} cy={p.y} r={5} fill="currentColor" strokeWidth={2} className={`stroke-paper ${TEINTES[rang(serie)]}`} />
        )),
      )}
    </>
  );
}

/** Le petit signe qui relie un nom à son tracé. */
function Cle({ serie, enCourbes }: { serie: number; enCourbes: boolean }) {
  const id = useId();
  const s = rang(serie);
  return (
    <svg width={enCourbes ? 24 : 12} height={12} aria-hidden="true" className={`shrink-0 ${TEINTES[s]}`}>
      {enCourbes ? (
        <line x1={0} x2={24} y1={6} y2={6} stroke="currentColor" strokeWidth={2} strokeDasharray={POINTILLES[s]} />
      ) : (
        <>
          {s in HACHURES && <defs><Hachures id={id} serie={s} /></defs>}
          <rect width={12} height={12} rx={2} fill={remplissage(id, s)} />
        </>
      )}
    </svg>
  );
}

function Legende({ donnees, enCourbes }: { donnees: Donnees; enCourbes: boolean }) {
  const repere = texteDuRepere(donnees);
  // Une série toujours à zéro n'a rien à l'écran : l'infobulle la donne, la légende s'en passe.
  const visibles = donnees.series.map((s, i) => ({ ...s, i })).filter((s) => s.valeurs.some((v) => v));
  const noms = donnees.series.length > 1 ? visibles : [];
  if (noms.length === 0 && !repere) return null;
  return (
    <ul data-legende="" aria-hidden="true" className="mt-3 flex flex-wrap gap-x-4 gap-y-1.5 text-meta text-ink-2">
      {noms.map((s) => (
        <li key={s.i} className="flex items-center gap-1.5"><Cle serie={s.i} enCourbes={enCourbes} />{s.libelle}</li>
      ))}
      {repere && (
        <li className="flex items-center gap-1.5">
          <svg width={24} height={12} aria-hidden="true" className="shrink-0"><line x1={0} x2={24} y1={6} y2={6} strokeWidth={1.5} strokeDasharray="6 4" className="stroke-ink-2" /></svg>
          {repere}
        </li>
      )}
    </ul>
  );
}

/** Où poser l'infobulle pour ne pas cacher la valeur qu'elle détaille. */
function hauteurInfobulle(plan: UnPlan, couche: boolean, point: number, largeur: number): React.CSSProperties {
  const { haut, hauteur } = plan.zones[point];
  if (couche) return haut + hauteur / 2 < plan.hauteur / 2 ? { top: haut + hauteur } : { bottom: plan.hauteur - haut };
  // Sur un téléphone, elle couvrirait la moitié du dessin : elle passe au-dessus.
  return largeur < 480 ? { bottom: plan.hauteur - plan.cadre.haut + 4 } : { top: plan.cadre.haut };
}

function Infobulle({ donnees, point, x, hauteur, largeur, enCourbes }: { donnees: Donnees; point: number; x: number; hauteur: React.CSSProperties; largeur: number; enCourbes: boolean }) {
  const place = Math.min(largeur, 260);
  // À droite du point dans la première moitié, à gauche dans la seconde, sans jamais sortir du cadre.
  const cote = x < largeur / 2 ? { left: Math.min(x + 14, largeur - place) } : { right: Math.min(largeur - x + 14, largeur - place) };
  return (
    <div data-infobulle="" aria-hidden="true" style={{ ...hauteur, maxWidth: place, ...cote }} className="pointer-events-none absolute z-10 rounded-lg border border-line bg-paper px-3 py-2 text-meta shadow-md">
      <p className="font-medium text-ink">{nomDuPoint(donnees, point)}</p>
      <dl className="mt-1 space-y-0.5">
        {donnees.series.map((s, i) => (
          <div key={i} className="flex items-center gap-2">
            {donnees.series.length > 1 && <Cle serie={i} enCourbes={enCourbes} />}
            <dt className="text-ink-2">{s.libelle}</dt>
            <dd className="ml-auto pl-3 font-medium whitespace-nowrap text-ink tabular-nums">{valeurExacte(s.valeurs[point] ?? null, donnees.unite)}</dd>
          </div>
        ))}
      </dl>
    </div>
  );
}
