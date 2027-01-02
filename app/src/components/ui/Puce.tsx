/** Un choix parmi quelques-uns, en pastille. */
export function Puce({ active, className = "", ...props }: React.ButtonHTMLAttributes<HTMLButtonElement> & { active: boolean }) {
  return (
    <button
      type="button"
      aria-pressed={active}
      className={`min-h-8 cursor-pointer rounded-full border px-3 text-meta font-medium transition-[background-color,border-color,color,scale] duration-150 ease-out active:scale-[0.97] ${active ? "border-accent bg-accent-soft text-accent-ink" : "border-line bg-paper text-ink-2 hover:bg-paper-2"} ${className}`}
      {...props}
    />
  );
}
