import { Card } from "@/components/ui/Card";

interface Ligne { id: string; titre: string; detail?: string; groupe: string; garde: boolean }

/** Des cases à cocher, groupe par groupe, dans l'ordre où elles seront montrées ou imprimées. */
export function Choix({ lignes, onChange }: { lignes: Ligne[]; onChange: (id: string, garde: boolean) => void }) {
  const groupes = [...new Set(lignes.map((l) => l.groupe))];
  return (
    <div className="space-y-4">
      {groupes.map((groupe) => (
        <Card key={groupe}>
          <fieldset>
            <legend className="float-left w-full px-5 pb-2 pt-4 text-title font-medium text-ink">{groupe}</legend>
            <ul className="clear-both divide-y divide-line-soft">
              {lignes.filter((l) => l.groupe === groupe).map((l) => (
                <li key={l.id}>
                  <label className="flex cursor-pointer items-start gap-3 px-5 py-3 hover:bg-paper-2">
                    <input type="checkbox" checked={l.garde} onChange={(e) => onChange(l.id, e.target.checked)} className="mt-1 size-4 shrink-0 accent-accent" />
                    <span className="min-w-0">
                      <span className="block text-body-lg text-ink">{l.titre}</span>
                      {l.detail && <span className="block text-body text-muted">{l.detail}</span>}
                    </span>
                  </label>
                </li>
              ))}
            </ul>
          </fieldset>
        </Card>
      ))}
    </div>
  );
}
