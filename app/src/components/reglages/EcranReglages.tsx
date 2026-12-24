"use client";

import { useCallback, useEffect, useState } from "react";
import { Panne } from "@/components/Panne";
import { Confirmation } from "@/components/clients/Confirmation";
import { Btn } from "@/components/ui/Btn";
import { Card } from "@/components/ui/Card";
import { CHAMP, contour } from "@/components/ui/champs";
import { type Fournisseur, type Reglages, enregistrerReglages, nommerCabinet, reglages, supprimerCle } from "@/lib/api";
import { CONSOLES, NOMS_DES_IA } from "@/lib/fournisseurs";
import { motifDe } from "@/lib/texte";

const IAS: Fournisseur[] = ["mistral", "anthropic"];

export function EcranReglages() {
  const [etat, setEtat] = useState<Reglages | null>(null);
  const [erreur, setErreur] = useState<unknown>(null);
  const [echecChoix, setEchecChoix] = useState<string | null>(null);

  const charger = useCallback(() => {
    setErreur(null);
    reglages().then(setEtat, setErreur);
  }, []);
  useEffect(charger, [charger]);

  if (erreur) return <Panne erreur={erreur} onReessayer={charger} />;
  if (!etat) {
    return <div role="status" className="h-72 animate-pulse rounded-xl bg-paper-3"><span className="sr-only">Chargement des réglages</span></div>;
  }

  const choisir = (fournisseur: Fournisseur) => {
    setEchecChoix(null);
    enregistrerReglages({ fournisseur }).then(setEtat, (e) => setEchecChoix(motifDe(e)));
  };
  return (
    <div className="space-y-4">
      <Cabinet nom={etat.cabinet} onChange={setEtat} />
      <Card className="p-5 sm:p-6">
        <fieldset>
          <legend className="text-body-lg font-semibold text-ink">IA qui lit vos documents</legend>
          <div className="mt-4 grid gap-3 sm:grid-cols-2">
            {IAS.map((ia) => (
              <label
                key={ia}
                className={`flex cursor-pointer items-center gap-3 rounded-lg border px-4 py-3 ${etat.fournisseur === ia ? "border-accent bg-accent-tint" : "border-line hover:bg-paper-2"}`}
              >
                <input type="radio" name="ia" checked={etat.fournisseur === ia} onChange={() => choisir(ia)} className="size-4 accent-accent" />
                <span>
                  <span className="block text-body-lg font-medium text-ink">{NOMS_DES_IA[ia]}</span>
                  <span className="block text-meta text-muted">{etat.cles_posees[ia] ? "Clé enregistrée" : "Aucune clé"}</span>
                </span>
              </label>
            ))}
          </div>
          {echecChoix && <p role="alert" className="mt-3 text-body text-danger">Choix non enregistré : {echecChoix}</p>}
        </fieldset>
        {/* Une clé en cours de frappe ne passe pas d'une IA à l'autre. */}
        <Cle key={etat.fournisseur} ia={etat.fournisseur} posee={etat.cles_posees[etat.fournisseur]} onChange={setEtat} />
      </Card>
    </div>
  );
}

function Cabinet({ nom, onChange }: { nom: string; onChange: (etat: Reglages) => void }) {
  const [saisi, setSaisi] = useState(nom);
  const [message, setMessage] = useState<{ echec: boolean; texte: string } | null>(null);

  const enregistrer = () =>
    nommerCabinet(saisi).then(
      (etat) => { onChange(etat); setSaisi(etat.cabinet); setMessage({ echec: false, texte: "Nom enregistré." }); },
      (e) => setMessage({ echec: true, texte: motifDe(e) }),
    );

  return (
    <Card className="p-5 sm:p-6">
      <h2 className="text-body-lg font-semibold text-ink">Votre cabinet</h2>
      <form noValidate className="mt-4" onSubmit={(e) => { e.preventDefault(); void enregistrer(); }}>
        <label htmlFor="nom-cabinet" className="mb-1.5 block text-body text-ink-2">Nom du cabinet</label>
        <div className="flex flex-col gap-2 sm:flex-row">
          <input
            id="nom-cabinet"
            maxLength={80}
            autoComplete="organization"
            value={saisi}
            onChange={(e) => { setSaisi(e.target.value); setMessage(null); }}
            aria-describedby="cabinet-note"
            className={`${CHAMP} ${contour(message?.echec ?? false)} sm:max-w-md`}
          />
          <Btn type="submit">Enregistrer le nom</Btn>
        </div>
      </form>
      <p id="cabinet-note" className="mt-3 text-meta text-muted">Il s&apos;écrit en tête des synthèses PDF.</p>
      <p role={message?.echec ? "alert" : "status"} className={`text-body ${message ? "mt-2" : ""} ${message?.echec ? "text-danger" : "text-ink-2"}`}>{message?.texte}</p>
    </Card>
  );
}

function Cle({ ia, posee, onChange }: { ia: Fournisseur; posee: boolean; onChange: (etat: Reglages) => void }) {
  const [cle, setCle] = useState("");
  const [enCours, setEnCours] = useState(false);
  const [echec, setEchec] = useState<string | null>(null);
  const [fait, setFait] = useState(false);
  const nom = NOMS_DES_IA[ia];

  async function enregistrer() {
    if (enCours) return;
    setFait(false);
    if (!cle.trim()) return setEchec("Collez d'abord votre clé.");
    setEnCours(true);
    setEchec(null);
    try {
      onChange(await enregistrerReglages({ fournisseur: ia, cle: cle.trim() }));
      setCle("");
      setFait(true);
    } catch (e) {
      setEchec(motifDe(e));
    }
    setEnCours(false);
  }

  return (
    <section aria-labelledby="titre-cle" className="mt-8 border-t border-line-soft pt-6">
      <h2 id="titre-cle" className="text-body-lg font-semibold text-ink">Clé {nom}</h2>
      <p className="mt-1.5 text-body text-ink-2">
        Vous obtenez une clé sur{" "}
        <a href={`https://${CONSOLES[ia]}`} target="_blank" rel="noreferrer" className="font-medium text-accent underline underline-offset-2 hover:text-accent-ink">{CONSOLES[ia]}</a>
        . {nom} vous facture directement les lectures.
      </p>
      <form noValidate className="mt-5" onSubmit={(e) => { e.preventDefault(); void enregistrer(); }}>
        <label htmlFor="cle-ia" className="mb-1.5 block text-body text-ink-2">{posee ? "Remplacer la clé" : "Votre clé"}</label>
        <div className="flex flex-col gap-2 sm:flex-row">
          <input
            id="cle-ia"
            type="password"
            autoComplete="off"
            spellCheck={false}
            value={cle}
            onChange={(e) => { setCle(e.target.value); setEchec(null); }}
            aria-invalid={echec !== null || undefined}
            aria-describedby={echec ? "cle-erreur cle-note" : "cle-note"}
            className={`${CHAMP} ${contour(echec !== null)} sm:max-w-md`}
          />
          <Btn type="submit" variante="primary" attente={enCours}>Enregistrer la clé</Btn>
        </div>
        {echec && <p id="cle-erreur" role="alert" className="mt-2 text-body text-danger">{echec}</p>}
      </form>
      <p id="cle-note" className="mt-3 max-w-[80ch] text-meta text-muted">
        La clé reste sur cet ordinateur, écrite en clair dans le fichier donnees/reglages.json. Quelqu&apos;un qui utilise votre
        session peut la lire. L&apos;outil ne l&apos;envoie qu&apos;à {nom}.
      </p>
      {/* L'état se lit déjà sous le nom de l'IA : cette phrase est pour un lecteur d'écran. */}
      <p role="status" className="sr-only">{fait && posee ? "Clé enregistrée." : ""}</p>
      {posee && (
        <div className="mt-5 flex">
          <Confirmation
            libelle="Supprimer la clé"
            question={`Supprimer la clé ${nom} de cet ordinateur ? Il faudra la coller de nouveau pour lire un document.`}
            confirmer="Supprimer"
            onConfirmer={async () => onChange(await supprimerCle(ia))}
          />
        </div>
      )}
    </section>
  );
}
