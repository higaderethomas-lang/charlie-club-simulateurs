/** Un complément replié, à l'intérieur d'une carte. `titre` suit le verbe : « les valeurs écartées ». */
export function Detail({ titre, className = "", children }: { titre: string; className?: string; children: React.ReactNode }) {
  return (
    <details className={`group/detail ${className}`}>
      <summary className="tap-32 w-fit cursor-pointer rounded-sm text-accent hover:text-accent-ink">
        <span className="group-open/detail:hidden">Afficher {titre}</span>
        <span className="hidden group-open/detail:inline">Masquer {titre}</span>
      </summary>
      {children}
    </details>
  );
}
