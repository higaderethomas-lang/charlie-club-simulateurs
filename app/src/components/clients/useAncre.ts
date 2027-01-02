"use client";

import { useEffect } from "react";

/** Descend jusqu'à la partie que nomme le lien. Elle arrive après la page : le navigateur n'y va pas seul. */
export function useAncre(prete: boolean) {
  useEffect(() => {
    const vise = prete && window.location.hash ? document.getElementById(window.location.hash.slice(1)) : null;
    vise?.scrollIntoView?.({ block: "center" });
    vise?.focus({ preventScroll: true });
  }, [prete]);
}
