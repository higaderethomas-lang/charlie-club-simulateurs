/** Un chiffre clé. Se place dans une liste `<dl>`. */
export function Kpi({ libelle, valeur }: { libelle: string; valeur: string }) {
  // Un nom de régime ou une date est bien plus long qu'un montant : il s'écrit plus petit.
  const taille = valeur.length > 16 ? "text-subhead font-medium" : "text-title-lg";
  return (
    <div className="flex min-w-0 flex-col justify-between gap-2 rounded-xl border border-transparent bg-paper shadow-carte px-4 py-3.5">
      <dt className="text-meta text-muted">{libelle}</dt>
      <dd className={`tabular-nums text-ink ${taille}`}>{valeur}</dd>
    </div>
  );
}
