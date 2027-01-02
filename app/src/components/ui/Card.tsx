const TONS = {
  neutre: "border-transparent bg-paper",
  // Un encart qui aide, sans être un résultat.
  aide: "border-transparent bg-accent-tint",
  // Ce que le conseiller a choisi. Un mot le dit aussi : la couleur ne suffit pas.
  choisi: "border-accent bg-paper",
};

/** La surface de base : fond clair, relief discret. Les marges se passent par `className`, la couleur par `ton`. */
export function Card({ ton = "neutre", className = "", ...props }: React.HTMLAttributes<HTMLDivElement> & { ton?: keyof typeof TONS }) {
  // Le contour transparent redevient visible quand le système impose ses couleurs et retire les ombres.
  return <div className={`rounded-xl border shadow-carte ${TONS[ton]} ${className}`} {...props} />;
}
