/** Un écran sans contenu : une phrase utile, et de quoi en sortir. */
export function EmptyState({ titre, action, children }: {
  titre: string;
  action?: React.ReactNode;
  children?: React.ReactNode;
}) {
  return (
    <div className="flex flex-col items-center gap-2 px-6 py-14 text-center">
      <p className="text-body-lg font-medium text-ink">{titre}</p>
      {children && <p className="max-w-[52ch] text-body text-muted">{children}</p>}
      {action && <div className="mt-3">{action}</div>}
    </div>
  );
}
