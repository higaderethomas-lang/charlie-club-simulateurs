"use client";

import { useCallback, useEffect, useState } from "react";

export type Marquer = (cle: string, active: boolean) => void;

/** Les champs dont la saisie n'est pas terminée. Chacun se signale lui-même avec `useMarque`. */
export function useMarques(): [string[], Marquer] {
  const [marques, setMarques] = useState<string[]>([]);
  const marquer = useCallback<Marquer>(
    (cle, active) => setMarques((m) => (m.includes(cle) === active ? m : active ? [...m, cle] : m.filter((c) => c !== cle))),
    [],
  );
  return [marques, marquer];
}

export function useMarque(marquer: Marquer, cle: string, active: boolean) {
  useEffect(() => {
    if (!active) return;
    marquer(cle, true);
    return () => marquer(cle, false);
  }, [marquer, cle, active]);
}
