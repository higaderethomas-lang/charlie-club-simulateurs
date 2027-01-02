"use client";

import { X } from "lucide-react";

export interface Message { texte: string; action?: { nom: string; faire: () => void } }

/** Ce qui vient d'être fait, avec de quoi revenir en arrière. Reste affiché : on a le temps de lire et d'annuler. */
export function Avis({ message, onFermer }: { message: Message | null; onFermer: () => void }) {
  return (
    <div role="status" className="pointer-events-none fixed inset-x-4 bottom-[calc(4.5rem+env(safe-area-inset-bottom))] z-30 flex justify-center md:bottom-6 md:left-[88px]">
      {message && (
        <div key={message.texte} className="pointer-events-auto flex max-w-full animate-apparait items-center gap-1 rounded-xl bg-ink py-1.5 pl-4 pr-1.5 text-body text-paper shadow-flottant">
          <span className="min-w-0 py-1">{message.texte}</span>
          {message.action && (
            <button type="button" onClick={message.action.faire} className="ml-2 min-h-8 shrink-0 cursor-pointer rounded-lg px-3 font-medium underline underline-offset-4 outline-offset-0 focus-visible:outline-paper hover:bg-paper/15">
              {message.action.nom}
            </button>
          )}
          <button type="button" aria-label="Fermer le message" onClick={onFermer} className="grid size-8 shrink-0 cursor-pointer place-items-center rounded-lg focus-visible:outline-paper hover:bg-paper/15">
            <X aria-hidden size={15} />
          </button>
        </div>
      )}
    </div>
  );
}
