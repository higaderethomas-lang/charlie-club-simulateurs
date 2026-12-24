type Variante = "primary" | "outline" | "ghost";

const VARIANTES: Record<Variante, string> = {
  // L'action principale : une seule par écran.
  primary: "border-transparent bg-ink text-paper hover:bg-ink-strong",
  outline: "border-line bg-paper text-ink hover:bg-paper-2",
  ghost: "border-transparent bg-transparent text-ink-2 hover:bg-paper-2",
};

interface Props extends React.ButtonHTMLAttributes<HTMLButtonElement> {
  variante?: Variante;
  /** Montre un cercle qui tourne. Le bouton reste actif. */
  attente?: boolean;
}

export function Btn({ variante = "outline", attente = false, type = "button", className = "", children, ...props }: Props) {
  return (
    <button
      type={type}
      className={`inline-flex min-h-9 cursor-pointer select-none items-center justify-center gap-2 rounded-lg border px-4 py-2 text-body font-medium transition-colors duration-100 active:translate-y-px ${VARIANTES[variante]} ${className}`}
      {...props}
    >
      {attente && (
        <span aria-hidden className="size-3.5 animate-spin rounded-full border-2 border-current border-t-transparent" />
      )}
      {children}
    </button>
  );
}
