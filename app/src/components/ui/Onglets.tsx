"use client";

import { useLayoutEffect, useRef, useState } from "react";

/** Un choix entre quelques vues. Le fond blanc glisse jusqu'à la vue choisie. Sur téléphone, deux par ligne : aucune ne se cache. */
export function Onglets<T extends string>({ nom, vues, choisie, onChoisir }: {
  nom: string; vues: { cle: T; nom: string; nombre?: number }[]; choisie: T; onChoisir: (cle: T) => void;
}) {
  const barre = useRef<HTMLDivElement>(null);
  const [place, setPlace] = useState<React.CSSProperties | null>(null);
  // Une mesure par changement de largeur ou de libellé, pas seulement au clic.
  const libelles = vues.map((v) => `${v.nom}${v.nombre ?? ""}`).join();
  useLayoutEffect(() => {
    const mesurer = () => {
      const b = barre.current?.querySelector<HTMLElement>("[aria-pressed=true]");
      if (b) setPlace({ width: b.offsetWidth, height: b.offsetHeight, translate: `${b.offsetLeft}px ${b.offsetTop}px` });
    };
    mesurer();
    if (typeof ResizeObserver === "undefined") return;
    const observateur = new ResizeObserver(mesurer);
    observateur.observe(barre.current!);
    return () => observateur.disconnect();
  }, [choisie, libelles]);
  return (
    <div ref={barre} role="group" aria-label={nom} className="relative mb-6 grid grid-cols-2 gap-1 rounded-xl bg-paper-3 p-1 sm:flex sm:w-fit">
      {place && <span aria-hidden style={place} className="absolute left-0 top-0 rounded-lg bg-paper shadow-carte transition-[translate,width,height] duration-250 ease-vif" />}
      {vues.map((v) => (
        <button
          key={v.cle} type="button" aria-pressed={v.cle === choisie} onClick={() => onChoisir(v.cle)}
          className={`relative min-h-9 cursor-pointer rounded-lg px-3.5 text-body font-medium transition-colors duration-150 ${v.cle === choisie ? "text-ink" : "text-ink-2 hover:text-ink"}`}
        >
          {v.nom}{v.nombre ? " " : ""}{v.nombre ? <span className="ml-0.5 tabular-nums text-muted">{v.nombre}</span> : null}
        </button>
      ))}
    </div>
  );
}
