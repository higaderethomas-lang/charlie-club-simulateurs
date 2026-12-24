import Link from "next/link";
import { useMemo } from "react";
import { Card } from "@/components/ui/Card";
import { Kpi } from "@/components/ui/Kpi";
import { Repliable } from "@/components/ui/Repliable";
import { espacesVisibles } from "@/lib/format";
import type { Comparaison, Resultat as Donnees, Sortie } from "@/lib/api";
import { Graphique } from "./Graphique";
import { TableauDuResultat } from "./TableauDuResultat";

/** Le résultat d'un calcul, ou la raison pour laquelle il n'a pas eu lieu. */
export function Resultat(props: { sortie: Sortie }) {
  const sortie = useMemo(() => espacesVisibles(props.sortie), [props.sortie]);
  if ("refus" in sortie) {
    return <Card className="px-6 py-8 text-subhead text-ink">{sortie.refus}</Card>;
  }
  const { kpis, lecture, tableau, comparaison, graphiques, tableaux, hypotheses, avertissements } = sortie;
  return (
    <div className="space-y-4">
      {kpis.length > 0 && <Kpis kpis={kpis} />}
      {lecture.length > 0 && (
        <Card className="space-y-2.5 px-5 py-4 text-body-lg text-ink-2">
          {lecture.map((phrase) => <p key={phrase} className="max-w-[90ch]">{phrase}</p>)}
        </Card>
      )}
      {graphiques.map((g, i) => (
        <Card key={i} className="px-5 py-4">
          <Graphique {...g} />
        </Card>
      ))}
      {tableau && (
        <Section titre={tableau.titre}>
          <TableauDuResultat {...tableau} />
        </Section>
      )}
      {comparaison && <Scenarios comparaison={comparaison} />}
      {tableaux.map((t, i) => (
        <Repliable key={i} titre={t.titre}>
          <TableauDuResultat {...t} />
        </Repliable>
      ))}
      {hypotheses.length > 0 && (
        <Repliable titre="Hypothèses">
          <Liste phrases={hypotheses} />
        </Repliable>
      )}
      {avertissements.length > 0 && (
        <Section titre="À vérifier">
          <Liste phrases={avertissements} />
        </Section>
      )}
      <p className="px-1 pt-2 text-meta text-muted">
        Ces résultats sont indicatifs, calculés à partir des règles publiques. Ils ne remplacent pas une étude personnalisée.{" "}
        <Link href="/verifications" className="tap-32 font-medium text-accent hover:text-accent-ink">Voir les exemples officiels vérifiés</Link>
      </p>
    </div>
  );
}

export function Kpis({ kpis }: { kpis: Donnees["kpis"] }) {
  const colonnes = kpis.length % 4 === 0 ? "xl:grid-cols-4" : kpis.length === 2 ? "" : "sm:grid-cols-3";
  return (
    <dl className={`grid grid-cols-2 gap-3 ${colonnes}`}>
      {kpis.map((k) => <Kpi key={k.libelle} libelle={k.libelle} valeur={k.valeur} />)}
    </dl>
  );
}

function Section({ titre, children }: { titre: string; children: React.ReactNode }) {
  return (
    <Card className="px-5 py-4">
      <h3 className="mb-3 text-body-lg font-medium text-ink">{titre}</h3>
      {children}
    </Card>
  );
}

export function Liste({ phrases }: { phrases: string[] }) {
  return (
    <ul className="list-disc space-y-1.5 pl-4 text-body text-ink-2 marker:text-muted">
      {phrases.map((phrase) => <li key={phrase}>{phrase}</li>)}
    </ul>
  );
}

/** Une colonne par scénario, une ligne par chiffre clé. */
export function Scenarios(props: { comparaison: Comparaison }) {
  const { titre, scenarios, lignes, synthese } = useMemo(() => espacesVisibles(props.comparaison), [props.comparaison]);
  const nom = titre || "Les scénarios côte à côte";
  const avecEcart = lignes.some((l) => l.ecart);
  const distincts = scenarios.filter((s) => s.distinctions.length > 0);
  return (
    <Section titre={nom}>
      {distincts.length > 0 && (
        <dl className="mb-3 space-y-1 text-body text-ink-2">
          {distincts.map((s) => (
            <div key={s.nom} className="flex flex-wrap gap-x-2">
              <dt className="font-medium">{s.nom}</dt>
              {s.distinctions.map((d) => <dd key={d}>{d}</dd>)}
            </div>
          ))}
        </dl>
      )}
      <TableauDuResultat
        titre={nom}
        colonnes={["Indicateur", ...scenarios.map((s) => s.nom), ...(avecEcart ? ["Écart"] : [])]}
        lignes={lignes.map((l) => [l.indicateur, ...l.valeurs, ...(avecEcart ? [l.ecart] : [])])}
        meilleurs={lignes.map((l) => (l.meilleur === null ? null : l.meilleur + 1))}
      />
      {synthese.map((phrase) => <p key={phrase} className="mt-3 text-body text-ink-2">{phrase}</p>)}
    </Section>
  );
}
