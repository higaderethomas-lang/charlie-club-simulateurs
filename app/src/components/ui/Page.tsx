/** Le cadre commun des pages : mêmes marges, contenu centré. `large` laisse la place aux tableaux. */
export function Page({ large = false, children }: { large?: boolean; children: React.ReactNode }) {
  return (
    <div className={`mx-auto px-4 py-8 sm:px-8 sm:py-10 ${large ? "max-w-[1244px]" : "max-w-[1104px]"}`}>
      {children}
    </div>
  );
}
