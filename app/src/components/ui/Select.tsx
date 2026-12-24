import { ChevronDown } from "lucide-react";
import { CHAMP, contour } from "./champs";

/** Une liste déroulante, avec une flèche dessinée comme le reste de l'application. */
export function Select({ children, ...props }: React.SelectHTMLAttributes<HTMLSelectElement>) {
  return (
    <span className="relative block">
      <select {...props} className={`${CHAMP} ${contour(false)} cursor-pointer appearance-none truncate pr-9`}>
        {children}
      </select>
      <ChevronDown aria-hidden size={16} className="pointer-events-none absolute right-3 top-1/2 -translate-y-1/2 text-muted" />
    </span>
  );
}
