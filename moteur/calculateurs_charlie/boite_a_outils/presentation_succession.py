"""La présentation d'un diagnostic succession.

Ordre de lecture : ce que la liquidation du régime fait entrer dans la succession, qui reçoit quoi
au premier décès, ce que cela coûte, puis le second décès, puis les comparaisons (options du
conjoint, ordre des décès, donation aujourd'hui).
"""

from __future__ import annotations

from calculateurs_charlie.boite_a_outils.montants import eur, pct_fr
from calculateurs_charlie.boite_a_outils.presentation import (
    BAS,
    HAUT,
    Graphique,
    Kpi,
    Presentation,
    Serie,
    Tableau,
)
from calculateurs_charlie.fiscalite.devolution import LIBELLE_OPTION
from calculateurs_charlie.fiscalite.diagnostic_succession import (
    DESCENDANTS,
    Deces,
    ResultatDiagnostic,
    Scenario,
)

_QUI = {"client": "du client", "conjoint": "du conjoint"}


def _fraction(f) -> str:
    return "aucune" if not f else ("la totalité" if f == 1 else f"{f.numerator}/{f.denominator}")


def _libelle_ligne(ligne) -> str:
    if ligne.nombre > 1:
        return f"{ligne.libelle} ({ligne.nombre}, chacun)"
    return ligne.libelle


def _tableau_heritiers(d: Deces, titre: str) -> Tableau:
    lignes = []
    for ligne in d.lignes:
        lignes.append(
            (
                _libelle_ligne(ligne),
                ligne.droit,
                eur(ligne.recu),
                eur(ligne.assurance_vie) if ligne.assurance_vie else "-",
                "Exonéré" if ligne.exonere else eur(ligne.total_droits),
                eur(ligne.net),
            )
        )
    lignes.append(("Total des droits et prélèvements", "", "", "", eur(d.droits), ""))
    return Tableau(
        titre=titre,
        colonnes=("Héritier ou bénéficiaire", "Droits reçus", "Valeur reçue", "Assurance-vie", "Droits", "Net reçu"),
        lignes=tuple(lignes),
    )


def _tableau_masse(d: Deces) -> Tableau:
    lignes = [("Actif net entrant dans la succession", eur(d.liquidation.actif_successoral))]
    if d.liquidation.creance_participation:
        lignes.append(("dont créance de participation", eur(-d.liquidation.creance_participation)))
    if d.meubles_forfait:
        lignes.append(("Meubles au forfait de 5 % (art. 764 du CGI)", eur(d.meubles_forfait)))
    if d.frais_funeraires:
        lignes.append(("Frais funéraires déduits (art. 775 du CGI)", eur(-d.frais_funeraires)))
    lignes.append(("Actif successoral partagé", eur(d.actif_successoral)))
    if d.legs_tiers:
        lignes.append(("dont legs à un tiers, sur la quotité disponible", eur(d.legs_tiers)))
    if d.abattement_residence:
        lignes.append(("Abattement de 20 % sur la résidence principale (art. 764 bis)", eur(-d.abattement_residence)))
    lignes.append(("Actif taxable", eur(d.actif_taxable)))
    if d.reserve:
        lignes.append(("Réserve héréditaire", _fraction(d.reserve)))
        lignes.append(("Quotité disponible", _fraction(d.quotite_disponible)))
    if d.retranchement:
        lignes.append(("Avantage matrimonial, mesuré contre le régime légal", eur(d.avantage_matrimonial)))
        lignes.append(("Repris par l'action en retranchement (art. 1527 du Code civil)", eur(d.retranchement)))
    if d.rang == 1 and d.liquidation.part_du_survivant:
        lignes.append(("Ce que le survivant garde de son chef (hors succession)", eur(d.liquidation.part_du_survivant)))
    if d.frais is not None:
        lignes.append(("Frais de notaire indicatifs, TVA comprise", eur(d.frais.total)))
    return Tableau(titre=f"{_rang(d)} : la masse successorale", colonnes=("Étape", "Montant"), lignes=tuple(lignes))


def _rang(d: Deces) -> str:
    return f"Premier décès ({_QUI[d.defunt]})" if d.rang == 1 else f"Second décès ({_QUI[d.defunt]})"


def _sans_descendant(s: Scenario) -> bool:
    """Ni enfant ni descendant à aucun décès : le transmis se dit aux héritiers."""
    return not any(l.qualite in DESCENDANTS for d in (s.premier, s.second) if d is not None for l in d.lignes)


def _transmis(s: Scenario, sans_descendant: bool) -> float:
    return s.transmis_heritiers if sans_descendant else s.transmis_descendants


def _ligne_scenario(s: Scenario, sans_descendant: bool = False) -> tuple[str, ...]:
    return (
        s.libelle,
        eur(s.premier.droits),
        eur(s.second.droits) if s.second else "-",
        eur(s.droits_donation) if s.droits_donation else "-",
        eur(s.frais_total),
        eur(s.cout_total),
        eur(_transmis(s, sans_descendant)),
    )


def presenter_diagnostic_succession(r: ResultatDiagnostic) -> Presentation:
    p = r.principal
    d1, d2 = p.premier, p.second
    couple = d2 is not None
    # Sans enfant, le montant transmis se dit pour les frères et sœurs, parents ou légataires.
    sans_desc = _sans_descendant(p)
    beneficiaires = "aux héritiers" if sans_desc else "aux enfants"

    kpis = [Kpi("Droits au premier décès" if couple else "Droits de succession", eur(d1.droits), sens=BAS)]
    if couple:
        kpis.append(Kpi("Droits au second décès", eur(d2.droits), sens=BAS))
    kpis += [
        Kpi("Coût total, droits et frais", eur(p.cout_total), sens=BAS),
        Kpi(f"Transmis net {beneficiaires}", eur(_transmis(p, sans_desc)), sens=HAUT),
    ]

    lecture: list[str] = [d1.liquidation.explication]
    lecture.extend(d1.regles)
    heritiers = ", ".join(
        f"{_libelle_ligne(l).lower()} : {l.droit}" for l in d1.lignes if l.droit and l.droit != "rien dans la succession"
    )
    if heritiers:
        lecture.append(f"{_rang(d1)}, sur {eur(d1.actif_successoral)} : {heritiers}.")
    lecture.append(
        f"Droits et prélèvements au {('premier décès' if couple else 'décès')} : {eur(d1.droits)}"
        + (
            f", frais de notaire indicatifs de {eur(d1.frais.total)}."
            if d1.frais is not None
            else "."
        )
    )
    if couple:
        tenait_usufruit = d1.creance_restitution > 0 or any(
            "usufruit" in (l.droit or "") for l in d1.lignes if l.qualite in ("conjoint", "partenaire", "concubin")
        )
        lecture.append(
            f"Au second décès, le survivant transmet {eur(d2.actif_successoral)} : "
            f"{eur(d2.droits)} de droits"
            + (" ; l'usufruit qu'il tenait s'éteint sans droits (art. 1133 du CGI)." if tenait_usufruit else ".")
        )
    lecture.append(
        f"Au total, {eur(p.droits_total)} de droits et {eur(p.frais_total)} de frais : "
        f"{'les héritiers' if sans_desc else 'les enfants'} reçoivent {eur(_transmis(p, sans_desc))} nets de droits."
    )
    if r.ordre_inverse is not None:
        ecart = r.ordre_inverse.cout_total - p.cout_total
        if abs(ecart) >= 1:
            lecture.append(
                f"Dans l'ordre inverse des décès, le coût total serait de "
                f"{eur(r.ordre_inverse.cout_total)}, soit {eur(abs(ecart))} de "
                f"{'plus' if ecart > 0 else 'moins'}."
            )
    if r.options:
        meilleure = min(r.options, key=lambda s: (s.cout_total, -_transmis(s, sans_desc)))
        lecture.append(
            f"Parmi les options du conjoint, la moins coûteuse sur les deux décès est « "
            f"{meilleure.libelle.lower()} » ({eur(meilleure.cout_total)})."
        )
    if r.avec_donation is not None:
        gain = p.cout_total - r.avec_donation.cout_total
        lecture.append(
            f"Avec la donation envisagée aujourd'hui ({eur(r.avec_donation.droits_donation)} de "
            f"droits de donation), le coût total passe à {eur(r.avec_donation.cout_total)}, "
            f"soit {eur(abs(gain))} {'économisés' if gain >= 0 else 'de plus'}."
        )

    tableaux = [_tableau_masse(d1), _tableau_heritiers(d1, f"{_rang(d1)} : qui reçoit quoi")]
    if d2 is not None:
        tableaux += [_tableau_masse(d2), _tableau_heritiers(d2, f"{_rang(d2)} : qui reçoit quoi")]
    comparees = [p]
    if r.ordre_inverse is not None:
        comparees.append(r.ordre_inverse)
    comparees += [s for s in r.options]
    if r.avec_donation is not None:
        comparees.append(r.avec_donation)
    graphiques = []
    if len(comparees) > 1:
        tableaux.append(
            Tableau(
                titre="Les scénarios comparés",
                colonnes=(
                    "Scénario",
                    "Premier décès",
                    "Second décès",
                    "Donation",
                    "Frais",
                    "Coût total",
                    f"Transmis net {beneficiaires}",
                ),
                lignes=tuple(_ligne_scenario(s, sans_desc) for s in comparees),
            )
        )
        graphiques.append(
            Graphique(
                titre="Le coût de la transmission par scénario",
                nature="colonnes_empilees",
                abscisses=tuple(s.libelle for s in comparees),
                series=(
                    Serie("Droits au premier décès", tuple(s.premier.droits for s in comparees)),
                    Serie("Droits au second décès", tuple((s.second.droits if s.second else 0.0) for s in comparees)),
                    Serie("Droits de donation", tuple(s.droits_donation for s in comparees)),
                    Serie("Frais de notaire", tuple(s.frais_total for s in comparees)),
                ),
            )
        )
    if r.donations:
        tableaux.append(
            Tableau(
                titre="La donation envisagée aujourd'hui",
                colonnes=("Donateur", "Donataires", "Montant par donataire", "Abattement", "Base taxable", "Droits par donataire"),
                lignes=tuple(
                    (
                        "Client" if d.donateur == "client" else "Conjoint",
                        str(d.donataires),
                        eur(d.montant_par_donataire)
                        + (f" (nue-propriété à {pct_fr(d.nue_propriete_pct)})" if d.nue_propriete_pct else ""),
                        eur(d.abattement_par_donataire),
                        eur(d.base_taxable_par_donataire),
                        eur(d.droits_par_donataire),
                    )
                    for d in r.donations
                ),
            )
        )

    avertissements = list(r.avertissements)
    for d in (d1, d2):
        if d is not None:
            avertissements.extend(a for a in d.avertissements if a not in avertissements)
    if d1.option_conjoint and d1.options_ouvertes and len(d1.options_ouvertes) > 1:
        lecture.insert(
            2,
            f"Option du conjoint retenue : {LIBELLE_OPTION[d1.option_conjoint]}.",
        )
    return Presentation(
        kpis=tuple(kpis),
        lecture=tuple(lecture),
        hypotheses=r.hypotheses,
        tableau=tableaux[1],
        tableaux=tuple(t for i, t in enumerate(tableaux) if i != 1),
        avertissements=tuple(avertissements),
        graphiques=tuple(graphiques),
    )
