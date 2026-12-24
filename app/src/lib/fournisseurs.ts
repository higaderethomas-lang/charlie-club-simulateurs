import type { Fournisseur } from "@/lib/api";

export const NOMS_DES_IA: Record<Fournisseur, string> = { mistral: "Mistral", anthropic: "Anthropic" };

/** Le site où le conseiller crée sa clé. */
export const CONSOLES: Record<Fournisseur, string> = { mistral: "console.mistral.ai", anthropic: "console.anthropic.com" };
