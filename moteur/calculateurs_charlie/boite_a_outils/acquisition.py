"""Capacité d'acquisition : jusqu'à quel prix acheter ?

`credit` donne le capital empruntable. Pour un bien, il faut ajouter l'apport, retrancher les
échéances déjà payées et retirer les frais d'acquisition, qui dépendent du prix cherché. Le prix
maximal est celui dont le coût, frais compris, égale ce que le foyer peut financer.

Les frais d'acquisition viennent de `fiscalite.frais_notaire`, la mensualité de `credit`, le
repère de 35 % du Haut Conseil de stabilité financière de `amortissement`. Le taux d'effort retenu
est une entrée : le repère n'est que sa valeur par défaut.

Le reste à vivre borne la mensualité quand un minimum est saisi ; le prêt à taux zéro (`ptz`)
entre dans le budget quand la zone, l'opération, le foyer et son revenu fiscal de référence sont
connus.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date

from calculateurs_charlie.boite_a_outils.amortissement import (
    DUREE_MAX_HCSF_ANS,
    TAUX_EFFORT_MAX_HCSF_PCT,
    _taeg,
    mensualite_annuite,
)
from calculateurs_charlie.boite_a_outils.credit import calculer_credit, capacite_emprunt
from calculateurs_charlie.boite_a_outils.montants import ans_fr, eur, pct_fr
from calculateurs_charlie.boite_a_outils.ptz import LIBELLE_ZONE, ResultatPtz, calculer_ptz, echeances_ptz
from calculateurs_charlie.boite_a_outils.taux_usure import (
    ControleUsure,
    categorie_immobilier,
    controler_taeg,
)
from calculateurs_charlie.fiscalite.frais_notaire import (
    calculer_frais_notaire,
    normaliser_departement,
    taux_departemental,
)


@dataclass(frozen=True)
class ResultatCapaciteAcquisition:
    revenus_mensuels: float
    charges_credit_existantes: float
    taux_effort_pct: float
    mensualite_maximale: float
    taux_annuel_pct: float
    duree_ans: int
    taux_assurance_pct: float
    capital_empruntable: float
    apport: float
    budget_total: float
    type_bien: str
    prix_maximal: float
    frais_acquisition: float
    depasse_duree_repere: bool
    # Le reste à vivre, le prêt à taux zéro et ce qui borne le prix.
    reste_a_vivre: float = 0.0
    reste_a_vivre_minimal: float | None = None
    mensualite_bornee_par: str = "effort"  # "effort" | "reste_a_vivre"
    ptz: ResultatPtz | None = None
    pret_principal: float = 0.0
    mensualite_principal: float = 0.0  # au départ (pendant le différé du prêt à taux zéro)
    echeance_totale: float = 0.0  # la plus lourde, tous prêts confondus (lissée)
    departement: str | None = None
    taux_dmto_retenu_pct: float | None = None
    # Le TAEG indicatif du prêt principal (taux et assurance, hors frais de dossier et de
    # garantie) contre le seuil de l'usure de sa catégorie.
    taeg_indicatif_pct: float | None = None
    usure: ControleUsure | None = None


def _frais(
    prix: float,
    type_bien: str,
    taux_dmto_pct: float | None,
    departement: str | None = None,
    premiere_propriete: bool = False,
    avec_formalites: bool = False,
) -> float | None:
    r = calculer_frais_notaire(
        prix=prix,
        type_bien=type_bien,
        taux_departemental_pct=taux_dmto_pct,
        departement=departement,
        premiere_propriete=premiere_propriete,
        avec_formalites=avec_formalites,
    )
    return None if r is None else r.total


def calculer_capacite_acquisition(
    *,
    revenus_mensuels: float | None,
    taux_annuel_pct: float | None,
    duree_ans: int | None,
    apport: float | None = None,
    charges_credit_existantes: float | None = None,
    taux_assurance_pct: float | None = None,
    taux_effort_pct: float | None = None,
    type_bien: str | None = None,
    taux_dmto_pct: float | None = None,
    departement: str | None = None,
    premiere_propriete: bool = False,
    enfant_moins_3_ans: bool = False,
    moins_de_35_ans: bool = False,
    avec_formalites: bool = False,
    reste_a_vivre_minimal: float | None = None,
    zone_ptz: str | None = None,
    operation_ptz: str | None = None,
    personnes: int | None = None,
    revenu_fiscal_reference: float | None = None,
    annee_offre: int | None = None,
    date_offre: date | None = None,
) -> ResultatCapaciteAcquisition | None:
    """Le prix maximal du bien, frais d'acquisition compris, ou None.

    Un foyer dont les échéances en cours consomment déjà tout le taux d'effort n'a pas de capacité
    d'emprunt : le résultat le dit (capital empruntable nul), l'apport seul finance alors l'achat.

    LE RESTE À VIVRE : aucune règle ne le fixe ; quand un minimum est saisi, la mensualité est
    bornée aussi par lui, et le résultat dit laquelle des deux bornes a joué. LE PRÊT À TAUX ZÉRO
    : quand la zone, l'opération, le foyer et le revenu fiscal de référence sont donnés et que le
    foyer est primo-accédant, son montant dépend du prix cherché ; son échéance APRÈS différé
    s'ajoute à celle du prêt principal dans le taux d'effort, comme le HCSF compte les charges
    maximales.
    """
    if revenus_mensuels is None or revenus_mensuels <= 0:
        return None
    if taux_annuel_pct is None or taux_annuel_pct < 0 or duree_ans is None or duree_ans <= 0:
        return None
    apport = 0.0 if apport is None else float(apport)
    existantes = 0.0 if charges_credit_existantes is None else float(charges_credit_existantes)
    assurance = 0.0 if taux_assurance_pct is None else float(taux_assurance_pct)
    effort = TAUX_EFFORT_MAX_HCSF_PCT if taux_effort_pct is None else float(taux_effort_pct)
    type_bien = type_bien or "ancien"
    if apport < 0 or existantes < 0 or assurance < 0 or not (0 < effort <= 100):
        return None
    if type_bien not in ("ancien", "neuf"):
        return None

    if reste_a_vivre_minimal is not None and reste_a_vivre_minimal < 0:
        return None
    mensualite = max(0.0, revenus_mensuels * effort / 100.0 - existantes)
    bornee_par = "effort"
    if reste_a_vivre_minimal is not None:
        par_reste = max(0.0, revenus_mensuels - existantes - reste_a_vivre_minimal)
        if par_reste < mensualite:
            mensualite, bornee_par = par_reste, "reste_a_vivre"

    def frais_de(prix: float) -> float | None:
        if prix <= 0:
            return 0.0
        return _frais(prix, type_bien, taux_dmto_pct, departement, premiere_propriete, avec_formalites)

    avec_ptz = (
        zone_ptz is not None
        and operation_ptz is not None
        and personnes is not None
        and revenu_fiscal_reference is not None
        and annee_offre is not None
        and (premiere_propriete or enfant_moins_3_ans)
    )

    # L'ASSIETTE DU PRÊT À TAUX ZÉRO EST LE PRIX, SANS LES FRAIS (art. R31-10-8 du CCH : le
    # coût de l'opération exclut les frais d'acte notarié et les droits d'enregistrement). Le
    # besoin de financement, lui, garde les frais.
    def ptz_de(cout: float) -> ResultatPtz | None:
        if not avec_ptz or cout <= 0:
            return None
        return calculer_ptz(
            zone=zone_ptz,
            operation=operation_ptz,
            personnes=personnes,
            revenu_fiscal_reference=revenu_fiscal_reference,
            cout_operation=cout,
            annee_offre=annee_offre,
            primo_accedant=premiere_propriete,
            enfant_moins_3_ans=enfant_moins_3_ans,
            outre_mer=(departement or "").startswith("97"),
            moins_de_35_ans=moins_de_35_ans,
            date_offre=date_offre,
        )

    def capital_pour(mensualite_dispo: float) -> float:
        if mensualite_dispo <= 0:
            return 0.0
        return (
            capacite_emprunt(
                mensualite_totale=mensualite_dispo,
                taux_annuel_pct=taux_annuel_pct,
                duree_mois=duree_ans * 12,
                taux_assurance_pct=assurance,
            )
            or 0.0
        )

    # Le prêt à taux zéro se lisse : le principal se module pour que l'échéance totale reste
    # constante. Le principal possible est alors celui dont les échéances (le total moins le prêt
    # à taux zéro du mois, moins l'assurance du principal) remboursent le capital à son taux : L =
    # (P x somme des v^m - somme des S(m) v^m) / (1 + a x somme des v^m), a l'assurance mensuelle
    # par euro emprunté.
    n_mois = duree_ans * 12
    t_mois = taux_annuel_pct / 100.0 / 12.0
    v = [(1.0 + t_mois) ** -(m + 1) for m in range(n_mois)]
    somme_v = sum(v)
    a_mois = assurance / 100.0 / 12.0

    def lisse(ptz_r: ResultatPtz) -> tuple[list[float], float]:
        echeances = echeances_ptz(ptz_r)
        actualise = sum(e * v[m] for m, e in enumerate(echeances[:n_mois]))
        return echeances, actualise

    def principal_lisse(total: float, ptz_r: ResultatPtz) -> float:
        _, actualise = lisse(ptz_r)
        return max(0.0, (total * somme_v - actualise) / (1.0 + a_mois * somme_v))

    def total_lisse(principal: float, ptz_r: ResultatPtz) -> float:
        _, actualise = lisse(ptz_r)
        return (principal * (1.0 + a_mois * somme_v) + actualise) / somme_v

    capital_sans_ptz = capital_pour(mensualite)
    if apport + capital_sans_ptz <= 0:
        return None

    def finance(prix: float) -> bool | None:
        """Le prix tient-il dans le budget ? None : les frais ne se calculent pas."""
        frais = frais_de(prix)
        if frais is None:
            return None
        cout = prix + frais
        p = ptz_de(prix)
        if p is None or not p.eligible or p.montant <= 0:
            return cout - apport <= capital_sans_ptz + 0.005
        return cout - apport - p.montant <= principal_lisse(mensualite, p) + 0.005

    # Le prix dont le coût, frais compris, tient dans le budget. Le besoin croît avec le
    # prix et la capacité ne croît pas : une dichotomie suffit.
    bas, haut = 0.0, (apport + capital_sans_ptz) * 3.0
    for _ in range(100):
        milieu = (bas + haut) / 2.0
        ok = finance(milieu)
        if ok is None:
            return None
        if ok:
            bas = milieu
        else:
            haut = milieu
    prix = float(int(bas))
    frais = frais_de(prix)
    if frais is None:
        return None
    ptz = ptz_de(prix) if prix > 0 else None
    avec_lissage = ptz is not None and ptz.eligible and ptz.montant > 0
    montant_ptz = ptz.montant if avec_lissage else 0.0
    principal = max(0.0, prix + frais - apport - montant_ptz)
    capital = principal + montant_ptz
    budget = apport + capital
    mensualite_principal = 0.0
    if avec_lissage:
        # L'échéance totale lissée ; au-delà du principal, le prêt à taux zéro seul.
        echeances, _ = lisse(ptz)
        total = total_lisse(principal, ptz)
        charge_max = max([total, *echeances[n_mois:]])
        mensualite_principal = total - (echeances[0] if echeances else 0.0)
    elif principal > 0:
        credit = calculer_credit(
            capital=principal,
            taux_annuel_pct=taux_annuel_pct,
            duree_mois=duree_ans * 12,
            taux_assurance_pct=assurance,
        )
        mensualite_principal = credit.mensualite_totale if credit is not None else 0.0
        charge_max = mensualite_principal
    else:
        charge_max = 0.0
    reste = revenus_mensuels - existantes - charge_max
    code = normaliser_departement(departement)
    taux_retenu = (
        taux_dmto_pct
        if taux_dmto_pct is not None
        else (taux_departemental(code, premiere_propriete=premiere_propriete) if code else None)
    )

    # Le TAEG d'une annuité à assurance sur capital initial, sans frais, ne dépend pas du
    # capital : il se calcule sur un prêt unitaire, aux taux et durée du prêt principal.
    unitaire = 100_000.0
    echeance_unitaire = mensualite_annuite(unitaire, taux_annuel_pct, n_mois) + unitaire * a_mois
    taeg = _taeg(capital=unitaire, frais_annexes=0.0, flux=[echeance_unitaire] * n_mois)
    usure = controler_taeg(taeg, categorie_immobilier(n_mois), date_offre)

    return ResultatCapaciteAcquisition(
        revenus_mensuels=round(revenus_mensuels, 2),
        charges_credit_existantes=round(existantes, 2),
        taux_effort_pct=effort,
        mensualite_maximale=round(mensualite, 2),
        taux_annuel_pct=taux_annuel_pct,
        duree_ans=duree_ans,
        taux_assurance_pct=assurance,
        capital_empruntable=round(capital, 2),
        apport=round(apport, 2),
        budget_total=round(budget, 2),
        type_bien=type_bien,
        prix_maximal=prix,
        frais_acquisition=round(frais, 2),
        depasse_duree_repere=duree_ans > DUREE_MAX_HCSF_ANS,
        reste_a_vivre=round(reste, 2),
        reste_a_vivre_minimal=reste_a_vivre_minimal,
        mensualite_bornee_par=bornee_par,
        ptz=ptz,
        pret_principal=round(principal, 2),
        mensualite_principal=round(mensualite_principal, 2),
        echeance_totale=round(charge_max, 2),
        departement=code,
        taux_dmto_retenu_pct=taux_retenu,
        taeg_indicatif_pct=taeg,
        usure=usure,
    )


def lecture_capacite_acquisition(r: ResultatCapaciteAcquisition) -> tuple[str, ...]:
    lecture = [
        (
            f"Avec {eur(r.revenus_mensuels)} de revenus mensuels et un taux d'effort de "
            f"{pct_fr(r.taux_effort_pct)}, le foyer peut consacrer "
            f"{eur(r.mensualite_maximale)} par mois à un nouveau prêt"
            + (
                f", une fois ses {eur(r.charges_credit_existantes)} de mensualités en cours "
                "retranchées."
                if r.charges_credit_existantes > 0
                else "."
            )
        ),
    ]
    if r.mensualite_bornee_par == "reste_a_vivre" and r.reste_a_vivre_minimal is not None:
        lecture.append(
            f"C'est le reste à vivre minimal de {eur(r.reste_a_vivre_minimal)} qui borne "
            "la mensualité, avant le taux d'effort."
        )
    ptz = r.ptz
    if ptz is not None and ptz.eligible and ptz.montant > 0:
        lecture.append(
            f"Le prêt à taux zéro apporte {eur(ptz.montant)} (zone {LIBELLE_ZONE[ptz.zone]}, "
            f"tranche {ptz.tranche}, {pct_fr(ptz.quotite_pct)} d'un coût retenu de "
            f"{eur(ptz.cout_retenu)}) : rien à payer pendant {ans_fr(float(ptz.differe_ans))}, "
            f"puis {eur(ptz.mensualite_apres)} par mois pendant "
            f"{ans_fr(float(ptz.remboursement_ans))}."
            if ptz.differe_ans > 0
            else f"Le prêt à taux zéro apporte {eur(ptz.montant)}, remboursé "
            f"{eur(ptz.mensualite_apres)} par mois pendant {ans_fr(float(ptz.remboursement_ans))}."
        )
        lecture.append(
            f"Le prêt principal de {eur(r.pret_principal)} est lissé avec lui : "
            f"{eur(r.echeance_totale)} par mois tous prêts confondus, dont "
            f"{eur(r.mensualite_principal)} de prêt principal tant que le prêt à taux zéro "
            "est différé."
        )
    elif ptz is not None and not ptz.eligible:
        lecture.append(f"Pas de prêt à taux zéro : {ptz.motif}.")
    avec_ptz = ptz is not None and ptz.eligible and ptz.montant > 0
    if r.capital_empruntable > 0 and not avec_ptz:
        lecture.append(
            f"Sur {ans_fr(float(r.duree_ans))} à {pct_fr(r.taux_annuel_pct)}, cette "
            f"mensualité finance {eur(r.capital_empruntable)}."
        )
    elif r.capital_empruntable <= 0:
        lecture.append(
            "Les mensualités en cours consomment tout le taux d'effort : aucun nouvel "
            "emprunt n'entre dans le repère, l'apport finance seul l'achat."
        )
    lecture.append(
        f"Avec {eur(r.apport)} d'apport, le budget est de {eur(r.budget_total)} : il "
        f"finance un bien de {eur(r.prix_maximal)} et {eur(r.frais_acquisition)} de frais "
        "d'acquisition."
    )
    lecture.append(
        f"Une fois les mensualités payées, il reste {eur(r.reste_a_vivre)} par mois au foyer."
    )
    if r.usure is not None and r.usure.depasse is False and r.capital_empruntable > 0:
        lecture.append(r.usure.message)
    return tuple(lecture)
