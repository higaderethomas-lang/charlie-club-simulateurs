import { ChevronRight } from "lucide-react";
import { Card } from "./Card";

/** Une section repliée au départ : l'écran reste court, le détail est à un clic. */
export function Repliable({ titre, children }: { titre: string; children: React.ReactNode }) {
  return (
    <Card>
      <details className="group">
        <summary className="flex cursor-pointer list-none items-center gap-3 rounded-xl px-5 py-3.5 hover:bg-paper-2 [&::-webkit-details-marker]:hidden">
          <ChevronRight aria-hidden size={16} className="shrink-0 text-muted transition-transform duration-200 ease-vif group-open:rotate-90" />
          <span className="flex-1 text-body-lg font-medium text-ink">{titre}</span>
          <span aria-hidden className="text-meta text-muted group-open:hidden">Afficher</span>
          <span aria-hidden className="hidden text-meta text-muted group-open:inline">Masquer</span>
        </summary>
        <div className="px-5 pb-5 pt-1">{children}</div>
      </details>
    </Card>
  );
}
