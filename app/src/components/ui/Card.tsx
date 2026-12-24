/** La surface de base : fond clair, contour fin. Les marges se passent par `className`. */
export function Card({ className = "", ...props }: React.HTMLAttributes<HTMLDivElement>) {
  return <div className={`rounded-xl border border-line-soft bg-paper ${className}`} {...props} />;
}
