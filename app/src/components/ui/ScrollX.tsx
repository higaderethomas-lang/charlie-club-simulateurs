"use client";

import { useEffect, useRef, useState } from "react";

/**
 * Une zone plus large que l'écran, qui défile sur le côté. Un voile à droite dit qu'il reste des
 * colonnes : sans lui, on croit que le tableau s'arrête au bord.
 */
export function ScrollX({ nom, children }: { nom: string; children: React.ReactNode }) {
  const zone = useRef<HTMLDivElement>(null);
  const [etat, setEtat] = useState({ deborde: false, suite: false });

  function mesurer() {
    const el = zone.current;
    if (!el) return;
    const cache = el.scrollWidth - el.clientWidth;
    const deborde = cache > 2;
    const suite = cache - el.scrollLeft > 2;
    setEtat((e) => (e.deborde === deborde && e.suite === suite ? e : { deborde, suite }));
  }

  useEffect(() => {
    mesurer();
    // Absent des navigateurs simulés des tests.
    if (typeof ResizeObserver === "undefined") return;
    const observateur = new ResizeObserver(mesurer);
    observateur.observe(zone.current!);
    return () => observateur.disconnect();
  }, []);

  // Au clavier, la zone doit pouvoir être atteinte pour défiler.
  const clavier = etat.deborde ? { tabIndex: 0, role: "region", "aria-label": nom } : {};
  return (
    <div className="relative">
      <div ref={zone} onScroll={mesurer} className="relative overflow-x-auto" {...clavier}>
        {children}
      </div>
      {etat.suite && (
        <div aria-hidden className="pointer-events-none absolute inset-y-0 right-0 w-10 bg-linear-to-l from-paper to-transparent" />
      )}
    </div>
  );
}
