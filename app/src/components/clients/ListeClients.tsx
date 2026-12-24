"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useCallback, useEffect, useState } from "react";
import { Panne } from "@/components/Panne";
import { Btn } from "@/components/ui/Btn";
import { Card } from "@/components/ui/Card";
import { EmptyState } from "@/components/ui/EmptyState";
import { CHAMP, contour } from "@/components/ui/champs";
import { type Exemple, type FicheV1, type ListeDesClients, ajouterExemple, clients, enregistrerClient, exemples, supprimerClient } from "@/lib/api";
import { oublierClient } from "@/lib/client-choisi";
import { age, compter, confirmee } from "@/lib/fiche";
import { compte, motifDe } from "@/lib/texte";
import { Confirmation } from "./Confirmation";

export function ListeClients() {
  const [liste, setListe] = useState<ListeDesClients | null>(null);
  const [erreur, setErreur] = useState<unknown>(null);
  const [ajout, setAjout] = useState<"client" | "exemple" | null>(null);

  const recharger = useCallback(() => {
    setErreur(null);
    clients().then(setListe, setErreur);
  }, []);
  useEffect(recharger, [recharger]);

  const vide = liste !== null && liste.clients.length === 0;
  const fermer = () => setAjout(null);
  const boutons = (
    <div className="flex flex-wrap justify-center gap-2">
      <Btn onClick={() => setAjout("exemple")}>Ajouter un exemple</Btn>
      <Btn variante="primary" onClick={() => setAjout("client")}>Ajouter un client</Btn>
    </div>
  );
  return (
    <>
      <div className="mb-6 flex min-h-9 flex-wrap items-center justify-between gap-3">
        <h1 className="text-display text-ink">Clients</h1>
        {!ajout && !erreur && liste && !vide && boutons}
      </div>
      {ajout === "client" && <Ajout onAnnuler={fermer} />}
      {ajout === "exemple" && <AjoutExemple onAnnuler={fermer} />}
      {erreur ? (
        <Panne erreur={erreur} onReessayer={recharger} />
      ) : !liste ? (
        <div role="status" className="space-y-2">
          <span className="sr-only">Chargement des clients</span>
          {[0, 1, 2].map((i) => <div key={i} className="h-16 animate-pulse rounded-xl bg-paper-3" />)}
        </div>
      ) : (
        <>
          {!vide && (
            <Card>
              <ul className="divide-y divide-line-soft">
                {liste.clients.map((c) => <Ligne key={c.id} fiche={c} />)}
              </ul>
            </Card>
          )}
          {vide && !ajout && (
            <Card>
              <EmptyState titre="Aucun client pour l'instant." action={boutons}>
                Une fiche client garde les informations de votre client et remplit les calculateurs sans ressaisie.
                Pour essayer d&apos;abord, ajoutez un client fictif.
              </EmptyState>
            </Card>
          )}
          {liste.illisibles.length > 0 && <Illisibles fichiers={liste.illisibles} onSupprime={recharger} />}
        </>
      )}
    </>
  );
}

function Ligne({ fiche }: { fiche: FicheV1 }) {
  const { confirmees, aValider } = compter(fiche);
  const naissance = fiche.champs.date_naissance;
  return (
    <li>
      <Link href={`/clients/${fiche.id}`} className="flex flex-wrap items-center gap-x-6 gap-y-1 px-5 py-4 hover:bg-paper-2">
        <span className="min-w-0 flex-1 basis-60">
          <span className="block break-words text-body-lg font-medium text-ink">{fiche.prenom} {fiche.nom}</span>
          {confirmee(naissance) && <span className="mt-0.5 block text-meta text-muted">{age(String(naissance.valeur))} ans</span>}
        </span>
        <span className="text-body text-muted">
          {confirmees === 0 ? "Aucune valeur confirmée" : `${compte(confirmees, "valeur")} ${confirmees > 1 ? "confirmées" : "confirmée"}`}
        </span>
        {aValider > 0 && <span className="rounded-md bg-warn-soft px-2 py-1 text-meta font-medium text-ink">{aValider} à valider</span>}
      </Link>
    </li>
  );
}

function Ajout({ onAnnuler }: { onAnnuler: () => void }) {
  const router = useRouter();
  const [nom, setNom] = useState("");
  const [prenom, setPrenom] = useState("");
  const [enCours, setEnCours] = useState(false);
  const [echec, setEchec] = useState<string | null>(null);

  async function creer() {
    if (enCours) return;
    if (!nom.trim() || !prenom.trim()) {
      document.getElementById(nom.trim() ? "ajout-prenom" : "ajout-nom")?.focus();
      return setEchec("Entrez le nom et le prénom.");
    }
    setEnCours(true);
    setEchec(null);
    try {
      const fiche = await enregistrerClient({ nom: nom.trim(), prenom: prenom.trim(), champs: {} });
      router.push(`/clients/${fiche.id}`);
    } catch (e) {
      setEchec(motifDe(e));
      setEnCours(false);
    }
  }

  return (
    <Card className="mb-4 p-5">
      <form noValidate aria-label="Ajouter un client" onSubmit={(e) => { e.preventDefault(); void creer(); }}>
        <div className="grid gap-4 sm:grid-cols-2">
          {([["nom", "Nom", nom, setNom], ["prenom", "Prénom", prenom, setPrenom]] as const).map(([cle, libelle, valeur, changer]) => (
            <div key={cle}>
              <label htmlFor={`ajout-${cle}`} className="mb-1.5 block text-body text-ink-2">{libelle}</label>
              <input
                id={`ajout-${cle}`}
                autoFocus={cle === "nom"}
                autoComplete="off"
                maxLength={100}
                value={valeur}
                onChange={(e) => changer(e.target.value)}
                aria-invalid={(echec !== null && !valeur.trim()) || undefined}
                aria-describedby={echec ? "ajout-erreur" : undefined}
                className={`${CHAMP} ${contour(echec !== null && !valeur.trim())}`}
              />
            </div>
          ))}
        </div>
        {echec && <p id="ajout-erreur" role="alert" className="mt-3 text-body text-danger">{echec}</p>}
        <div className="mt-4 flex gap-2">
          <Btn type="submit" variante="primary" attente={enCours}>Ajouter</Btn>
          <Btn variante="ghost" onClick={onAnnuler}>Annuler</Btn>
        </div>
      </form>
    </Card>
  );
}

/** Une personne fictive au choix, pour essayer sans clé ni document. */
function AjoutExemple({ onAnnuler }: { onAnnuler: () => void }) {
  const router = useRouter();
  const [liste, setListe] = useState<Exemple[] | null>(null);
  const [enCours, setEnCours] = useState<string | null>(null);
  const [echec, setEchec] = useState<string | null>(null);
  useEffect(() => { exemples().then(setListe, (e) => setEchec(motifDe(e))); }, []);

  async function ajouter(cle: string) {
    if (enCours) return;
    setEnCours(cle);
    setEchec(null);
    try {
      router.push(`/clients/${(await ajouterExemple(cle)).id}`);
    } catch (e) {
      setEchec(motifDe(e));
      setEnCours(null);
    }
  }

  return (
    <Card className="mb-4 p-5">
      <section aria-labelledby="ajout-exemple">
        <h2 id="ajout-exemple" className="text-body-lg font-semibold text-ink">Ajouter un exemple</h2>
        <p className="mt-1 text-body text-muted">
          Personnes fictives, pour essayer sans clé ni document. Chaque ajout crée une nouvelle fiche, à supprimer quand vous voulez.
        </p>
        {liste?.length === 0 && <p className="mt-3 text-body text-ink-2">Aucun exemple dans le dossier exemples/clients.</p>}
        {echec && <p role="alert" className="mt-3 text-body text-danger">{echec}</p>}
        <div className="mt-4 flex flex-wrap gap-2">
          {liste?.map((e) => (
            <Btn key={e.cle} attente={enCours === e.cle} onClick={() => void ajouter(e.cle)}>{e.prenom} {e.nom}</Btn>
          ))}
          <Btn variante="ghost" onClick={onAnnuler}>Annuler</Btn>
        </div>
      </section>
    </Card>
  );
}

function Illisibles({ fichiers, onSupprime }: { fichiers: string[]; onSupprime: () => void }) {
  return (
    <section className="mt-8">
      <h2 className="text-body-lg font-semibold text-ink">Fiches abîmées</h2>
      <p className="mb-3 mt-1 text-body text-muted">
        Ces fichiers du dossier donnees/clients ne peuvent plus être lus. Remettez une copie saine, ou supprimez-les.
      </p>
      <Card>
        <ul className="divide-y divide-line-soft">
          {fichiers.map((fichier) => {
            const id = /^([0-9a-f]{32})\.json$/.exec(fichier)?.[1];
            return (
              <li key={fichier} className="flex flex-wrap items-center justify-between gap-3 px-5 py-3.5">
                <span className="min-w-0 break-all text-body text-ink-2">{fichier}</span>
                {id ? (
                  <Confirmation
                    libelle="Supprimer"
                    nom={`Supprimer le fichier ${fichier}`}
                    question="Supprimer cette fiche abîmée ? Cette action est définitive."
                    confirmer="Supprimer la fiche"
                    onConfirmer={async () => { await supprimerClient(id); oublierClient(id); onSupprime(); }}
                  />
                ) : (
                  <span className="text-meta text-muted">À retirer du dossier à la main</span>
                )}
              </li>
            );
          })}
        </ul>
      </Card>
    </section>
  );
}
