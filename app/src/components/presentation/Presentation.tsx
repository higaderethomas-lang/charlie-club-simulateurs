"use client";

import { ChevronLeft, ChevronRight, X } from "lucide-react";
import { useEffect, useRef, useState } from "react";
import { createPortal } from "react-dom";

export interface EcranMontre { id: string; titre: string; contenu: React.ReactNode }

const BOUTON = "inline-flex size-11 cursor-pointer items-center justify-center rounded-full text-ink-2 transition-colors hover:bg-paper-2 disabled:cursor-default disabled:opacity-30";

/** Un déroulé en plein écran, à montrer au client. Flèches pour avancer, Échap pour quitter. */
export function Presentation({ ecrans, onFermer }: { ecrans: EcranMontre[]; onFermer: () => void }) {
  const [rang, setRang] = useState(0);
  const cadre = useRef<HTMLDivElement>(null);
  const fermer = useRef(onFermer);
  fermer.current = onFermer;
  const dernier = ecrans.length - 1;
  const aller = (n: number) => setRang(Math.max(0, Math.min(dernier, n)));

  useEffect(() => {
    const avant = document.activeElement as HTMLElement | null;
    // Le reste de la page ne se voit plus : ni le clavier ni un lecteur d'écran ne doivent y aller.
    const autres = [...document.body.children].filter((e) => e !== cadre.current && !e.hasAttribute("inert"));
    autres.forEach((e) => e.setAttribute("inert", ""));
    document.body.style.overflow = "hidden";
    cadre.current?.focus();
    let enPlein = false;
    // Un navigateur peut refuser le plein écran : la présentation couvre alors la fenêtre.
    document.documentElement.requestFullscreen?.().then(() => { enPlein = true; }, () => {});
    const surChangement = () => { if (enPlein && !document.fullscreenElement) fermer.current(); };
    document.addEventListener("fullscreenchange", surChangement);
    return () => {
      document.removeEventListener("fullscreenchange", surChangement);
      autres.forEach((e) => e.removeAttribute("inert"));
      document.body.style.overflow = "";
      if (document.fullscreenElement) void document.exitFullscreen().catch(() => {});
      avant?.focus?.();
    };
  }, []);

  function auClavier(e: React.KeyboardEvent) {
    const cible = { ArrowRight: rang + 1, PageDown: rang + 1, ArrowLeft: rang - 1, PageUp: rang - 1, Home: 0, End: dernier }[e.key];
    if (e.key === "Escape") return onFermer();
    if (cible === undefined || e.defaultPrevented) return;
    e.preventDefault();
    aller(cible);
  }

  const { id, titre, contenu } = ecrans[rang];
  return createPortal(
    <div
      ref={cadre} role="dialog" aria-modal="true" aria-label="Mode rendez-vous" tabIndex={-1} onKeyDown={auClavier}
      className="fixed inset-0 z-50 flex flex-col bg-paper outline-none"
    >
      <div key={id} className="min-h-0 flex-1 overflow-y-auto">
        <section className="mx-auto flex min-h-full max-w-[1240px] flex-col justify-center px-5 py-10 sm:px-12">
          <h1 className="max-w-[40ch] text-[2.25rem] font-medium leading-tight text-balance text-ink max-sm:text-[1.625rem]">{titre}</h1>
          <div className="mt-8">{contenu}</div>
        </section>
      </div>
      <footer className="flex items-center justify-between gap-4 border-t border-line-soft px-4 py-2 pb-[max(0.5rem,env(safe-area-inset-bottom))] sm:px-6">
        <button type="button" aria-label="Quitter le mode rendez-vous" onClick={onFermer} className={BOUTON}><X aria-hidden size={20} /></button>
        <div className="flex items-center gap-2">
          <button type="button" aria-label="Écran précédent" disabled={rang === 0} onClick={() => aller(rang - 1)} className={BOUTON}><ChevronLeft aria-hidden size={22} /></button>
          <span role="status" className="min-w-14 text-center text-body tabular-nums text-muted"><span className="sr-only">Écran </span>{rang + 1} / {ecrans.length}</span>
          <button type="button" aria-label="Écran suivant" disabled={rang === dernier} onClick={() => aller(rang + 1)} className={BOUTON}><ChevronRight aria-hidden size={22} /></button>
        </div>
      </footer>
    </div>,
    document.body,
  );
}
