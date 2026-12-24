// Un fil d'exécution qui évalue sa part des demandes. `grappe.ts` en est le seul client.
import { parentPort } from "node:worker_threads";
import { type Demande, evaluer } from "./moteur";

parentPort?.on("message", ({ numero, demandes }: { numero: number; demandes: Demande[] }) => {
  try {
    parentPort?.postMessage({ numero, reponses: evaluer(demandes) });
  } catch {
    // Les demandes sont vérifiées avant d'arriver ici : `grappe` refait le calcul sur place et lève l'erreur.
    parentPort?.postMessage({ numero, reponses: null });
  }
});
