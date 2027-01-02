import { ChevronRight } from "lucide-react";

/** Le titre cliquable d'une partie repliée (`<details>`) : la même flèche partout, qui tourne à l'ouverture. */
export function Pli({ large = false, className = "", children }: { large?: boolean; className?: string; children: React.ReactNode }) {
  const forme = large ? "gap-3 rounded-xl px-5 py-3.5 -outline-offset-2 hover:bg-paper-2" : "tap-32 w-fit gap-1.5 rounded-sm hover:text-ink";
  return (
    <summary className={`flex cursor-pointer list-none items-center [&::-webkit-details-marker]:hidden ${forme} ${className}`}>
      <ChevronRight aria-hidden size={large ? 16 : 14} className="shrink-0 text-muted transition-transform duration-200 ease-vif [details[open]>summary>&]:rotate-90" />
      <span className="min-w-0">{children}</span>
    </summary>
  );
}
