"""Le préremplissage d'un calculateur par la fiche client.

Ce module est la table de correspondance entre un champ de la fiche et un champ du catalogue. Il
rend, par calculateur, les valeurs qu'il sait poser et ce qui les atteste.

Principes :
- une valeur absente, en conflit ou posée par défaut (statut `defaut`) ne se pose pas ; une
  situation ambiguë est rendue dans `non_repris` avec son motif ;
- tout est règle écrite : correspondance de champ, âge, ancienneté d'un contrat, somme de deux
  salaires, tranche marginale par `impot_revenu` ;
- un calcul qui porte sur un seul bien pose celui de la fiche s'il est unique, et les propose tous
  sinon (`objets`) ;
- le montant de l'opération (rachat, cession, versement) reste à saisir.
"""

from __future__ import annotations

import re
from types import SimpleNamespace
from datetime import date

from calculateurs_charlie.boite_a_outils.capital_restant import capital_du_credit
from calculateurs_charlie.fiscalite.frais_professionnels import deduire_frais_professionnels
from calculateurs_charlie.fiscalite.ifi import millesimes_ifi
from calculateurs_charlie.patrimoine_professionnel import (
    associes_du_foyer,
    identites_du_foyer,
    montant_retenu_du_bien,
    nomme_un_membre_du_foyer,
    quote_part_du_foyer,
    quote_part_exploitable,
    societe_de_la_situation,
    valeur_retenue_du_bien,
)
from calculateurs_charlie.schemas.fiche_client import (
    AvoirFinancier,
    FicheClient,
    Societe,
    ValeurDeclaree,
    premier_prenom,
)
from calculateurs_charlie.texte.formats_fr import annees_revolues, euro
from calculateurs_charlie.texte.vocabulaires import famille
from calculateurs_charlie.texte.formats_fr import date_courte as _date_fr
from calculateurs_charlie.texte.normalisation import sans_diacritiques
# D'autres modules et des tests reprennent ces noms d'ici, à l'intérieur de fonctions : ils servent tous.
from .preremplissage_retraite import (
    ObjetCalcul,
    Preremplissage,
    ValeurPreremplie,
    _A_PARTS,
    _DE_LA_FICHE,
    _D_EXERCICE_LIBERAL,
    _EnConflit,
    _PAR_ACTIONS,
    _STATUTS_PROFESSIONNELS,
    _Activite,
    _Situation,
    _activite,
    _attestation,
    _court,
    _date,
    _diagnostic_ir,
    _diagnostic_retraite,
    _domicile,
    _entier,
    _eur,
    _forme_de,
    _foyer,
    _identites_du_foyer_fiscal,
    _imposition_commune,
    _lire,
    _lire_ou_motif,
    _loyers_fonciers,
    _nombre,
    _objet_dirigeant,
    _pourcent,
    _revenu_du_dirigeant,
    _situation,
    _situation_pro,
    _statut_canonique,
    _statut_par_la_societe,
)
from .preremplissage_budget import _ECHEANCES_PAR_AN, _budget, _ressources, _versement_mensuel
from .preremplissage_projection import _projection, capital_du_jour
from .preremplissage_per import _proposer, _souscripteurs_per
from .preremplissage_epargne import _TYPES_CONTRAT, _age_au_depart, _epargne_et_retraite
from .preremplissage_immobilier import _immobilier, _revenus_mensuels


#: Les calculateurs de l'impôt du foyer, qui reçoivent le revenu net imposable calculé.
_IMPOT_DU_FOYER = ("impot_revenu", "per_deduction", "flat_tax_vs_bareme")


# Les revenus du foyer : une source par personne.
#
# Le même revenu peut figurer sur le bulletin et sur l'avis, ou sur le bilan d'une société et sur
# l'avis : additionner deux pièces le compterait deux fois. Pour chaque personne, un seul revenu
# d'activité est retenu : le bulletin, sinon l'avis, sinon le bilan de l'entreprise. Les montants
# du foyer (pensions, BIC-BNC de l'avis, loyers) se comptent une fois.
#
# Un revenu inconnu n'est pas un zéro : le statut dit s'il devrait exister.


#: Le bénéficiaire d'une réversion que la situation de la fiche désigne.
_REVERSATAIRE_DE_LA_SITUATION = {"mariage": "conjoint", "pacs": "partenaire_pacs"}


def _lien_du_reversataire(fiche: FicheClient, p: Preremplissage) -> None:
    """Le bénéficiaire d'une réversion : le conjoint d'une personne mariée, le partenaire d'une
    personne pacsée.
    """
    try:
        lue = _lire(fiche.situation_familiale.situation_matrimoniale)
    except _EnConflit:
        return
    lien = _REVERSATAIRE_DE_LA_SITUATION.get(famille("situation_matrimoniale", lue) or "") if isinstance(lue, str) else None
    if lien:
        p.poser("lien_reversataire", lien, f"situation de la fiche : {lue}")


def _charges_de_credit(fiche: FicheClient, p: Preremplissage, jour: date) -> None:
    """La charge des prêts en cours, ramenée au mois.

    Tout ou rien : un prêt dont l'échéance n'est pas connue ferait une charge sous-estimée. Sans
    prêt connu, rien ne se pose non plus.
    """
    total = 0.0
    sans_echeance = 0
    from calculateurs_charlie.boite_a_outils.preremplissage_succession import dette_dans_le_couple

    for c in fiche.passif:
        fin = _date(c.date_fin)
        # Une dette entre époux ne sort pas du foyer.
        if (fin is not None and fin < jour) or dette_dans_le_couple(fiche, c):
            continue
        par_an = _ECHEANCES_PAR_AN.get(c.periodicite_echeance or "mensuelle")
        if c.statut == "a_confirmer" or c.mensualite is None or c.mensualite <= 0 or par_an is None:
            sans_echeance += 1
            continue
        total += float(c.mensualite) * par_an / 12.0
    if sans_echeance:
        p.taire(
            "charges_credit_existantes",
            "un prêt en cours n'a pas de mensualité confirmée au dossier : "
            "la charge serait sous-estimée",
        )
        return
    if total > 0:
        p.poser(
            "charges_credit_existantes",
            round(total, 2),
            "mensualités des prêts en cours, ramenées au mois",
        )


def _contrat(c: AvoirFinancier, jour: date) -> ObjetCalcul:
    """Ce qu'un contrat pose dans le rachat : valeur, primes, ancienneté, date des primes."""
    nom = " ".join(
        x for x in (c.intitule or c.etablissement or "", c.reference_contrat or "") if x
    ).strip()
    detail = f"contrat {nom}" if nom else "le contrat du dossier"
    o = Preremplissage()
    if c.valeur is not None and c.valeur > 0:
        o.poser("valeur_contrat", round(float(c.valeur), 2), detail)
    if c.total_versements is not None and c.total_versements > 0:
        o.poser("primes_versees", round(float(c.total_versements), 2), detail)
    # L'antériorité fiscale passe devant l'ouverture quand elle est plus ancienne.
    ouverture = _date(c.date_fiscale())
    if ouverture is not None and ouverture <= jour:
        anciennete = annees_revolues(ouverture, jour)
        if anciennete >= 8:
            duree = "plus_de_8_ans"
        elif anciennete >= 4:
            duree = "entre_4_et_8_ans"
        else:
            duree = "moins_de_4_ans"
        o.poser(
            "duree_contrat",
            duree,
            (f"calculée depuis l'antériorité fiscale ({_date_fr(ouverture)})"
             if c.date_fiscale() != c.date_ouverture
             else f"calculée depuis la date d'ouverture ({_date_fr(ouverture)})"),
        )
        # Un contrat ouvert le 27/09/2017 ou après n'a que des primes du nouveau régime (« à
        # compter du 27 septembre 2017 », art. 125-0 A du CGI) : c'est un fait. Un dernier
        # versement daté d'avant cette date en est un autre : aucune prime d'après. Sinon les
        # versements ont pu tomber des deux côtés : rien ne se pose, et le calcul dit
        # l'hypothèse retenue.
        dernier = _date(c.date_dernier_versement) if c.date_dernier_versement else None
        if ouverture >= date(2017, 9, 27):
            o.poser(
                "primes_apres_septembre_2017",
                "oui",
                f"contrat ouvert le {_date_fr(ouverture)}",
            )
        elif dernier is not None and dernier < date(2017, 9, 27) and not c.versement_programme_montant:
            o.poser(
                "primes_apres_septembre_2017",
                "non",
                f"dernier versement le {_date_fr(dernier)}",
            )
    morceaux = [_TYPES_CONTRAT.get(c.type, "Contrat")]
    if nom:
        morceaux.append(_court(nom))
    if c.valeur is not None and c.valeur > 0:
        morceaux.append(euro(c.valeur))
    return ObjetCalcul(libelle=", ".join(morceaux), valeurs=o.valeurs, non_repris=o.non_repris)


def _contrats_rachat(fiche: FicheClient, p: Preremplissage, jour: date, *, contrat_vise: str | None = None) -> None:
    """Le rachat porte sur un contrat de l'assuré ; ceux du conjoint ne comptent pas.

    `contrat_vise` : le numéro du contrat visé ; quand une ligne le porte, elle seule se pose.
    """
    lignes = [
        a
        for a in fiche.patrimoine_financier
        if a.type in _TYPES_CONTRAT
        and a.titulaire != "personne_2"
        and a.statut != "a_confirmer"
    ]
    vises = lignes
    if contrat_vise:
        cle = re.sub(r"[^0-9a-z]", "", contrat_vise.lower())
        vises = [a for a in lignes if cle and re.sub(r"[^0-9a-z]", "", (a.reference_contrat or "").lower()) == cle] or lignes
    _proposer(
        p, [_contrat(a, jour) for a in vises], libelle="Contrat racheté",
        motif="contrats au dossier : choisissez le contrat racheté",
    )
    # LE SEUIL DE 150 000 EUR (art. 125-0 A et 200 A) se mesure sur les primes de TOUS les
    # contrats de l'assuré, quel que soit celui qu'on rachète. Leur somme se pose dès qu'il y en a
    # plusieurs, et seulement si chacun dit ses primes : une somme à laquelle manque un contrat
    # passerait sous le seuil à tort.
    if len(lignes) >= 2:
        primes = [a.total_versements for a in lignes]
        if all(x is not None and x > 0 for x in primes):
            p.poser(
                "primes_tous_contrats",
                round(float(sum(primes)), 2),
                f"somme des primes des {len(lignes)} contrats de l'assuré",
            )
        else:
            p.taire(
                "primes_tous_contrats",
                "un contrat au moins ne dit pas ses primes : la somme serait fausse",
            )


# Les biens dont la cession relève du calculateur (art. 150 U). La résidence principale est
# exonérée (150 U II 1°) ; les parts de SCPI et de SCI ont d'autres forfaits et une autre
# assiette.
_NATURES_CESSIBLES = {
    "residence_secondaire": "Résidence secondaire",
    "locatif": "Bien locatif",
    "autre": "Bien immobilier",
}


def _bien(b, jour: date) -> ObjetCalcul:
    """Ce qu'un bien pose dans la plus-value : prix payé, durée de détention, et sa valeur estimée
    comme prix de cession (une hypothèse).
    """
    o = Preremplissage()
    if b.montant_acquisition is not None and b.montant_acquisition > 0:
        o.poser("prix_achat", round(float(b.montant_acquisition), 2), "prix d'acquisition sur la fiche")
    acquisition = _date(b.date_acquisition)
    if acquisition is not None and acquisition <= jour:
        o.poser(
            "duree_detention_ans",
            annees_revolues(acquisition, jour),
            f"à ce jour, depuis l'acquisition ({_date_fr(acquisition)})",
        )
    if b.valeur_estimee is not None and b.valeur_estimee > 0:
        o.poser(
            "prix_vente",
            round(float(b.valeur_estimee), 2),
            "valeur estimée du bien sur la fiche, hypothèse de cession",
        )
    morceaux = [_NATURES_CESSIBLES.get(b.nature, "Bien immobilier")]
    if b.adresse:
        morceaux.append(_court(b.adresse))
    if acquisition is not None:
        morceaux.append(f"acquis en {acquisition.year}")
    return ObjetCalcul(libelle=", ".join(morceaux), valeurs=o.valeurs, non_repris=o.non_repris)


def _biens_cession(fiche: FicheClient, p: Preremplissage, jour: date) -> None:
    biens = [
        _bien(b, jour)
        for b in fiche.patrimoine_immobilier
        if b.nature in _NATURES_CESSIBLES and b.statut != "a_confirmer"
    ]
    _proposer(
        p, biens, libelle="Bien cédé",
        motif="biens au dossier : choisissez le bien cédé",
    )


def _mois_entre(debut: date, fin: date) -> int:
    return (fin.year - debut.year) * 12 + (fin.month - debut.month)


_TYPES_PRET = {
    "immobilier": "Prêt immobilier",
    "consommation": "Crédit à la consommation",
    "in_fine": "Prêt in fine",
    "autre": "Prêt",
}


def _pret(c, jour: date) -> ObjetCalcul:
    """Ce qu'un prêt en cours pose dans son tableau : capital, taux et durée. La durée ne se pose que
    si elle tombe sur un nombre d'années entier.
    """
    o = Preremplissage()
    if c.capital_initial is not None and c.capital_initial > 0:
        o.poser("capital", round(float(c.capital_initial), 2), "capital emprunté, offre de prêt")
    if c.taux_nominal is not None and 0 <= c.taux_nominal < 25:
        o.poser("taux_annuel_pct", round(float(c.taux_nominal), 4), "taux nominal du prêt")
    debut, fin = _date(c.date_debut), _date(c.date_fin)
    mensuel = c.periodicite_echeance in (None, "mensuelle")
    if mensuel and debut is not None and fin is not None and fin > debut:
        echeances = _mois_entre(debut, fin) + 1
        if echeances % 12 == 0:
            o.poser(
                "duree_ans",
                echeances // 12,
                f"de la première à la dernière mensualité ({_date_fr(debut)}, {_date_fr(fin)})",
            )
        else:
            o.taire(
                "duree_ans",
                f"{echeances} mensualités : le calculateur compte en années "
                "entières, arrondir en ferait un autre prêt",
            )
    elif debut is None and fin is not None and (c.type_pret == "in_fine" or c.type == "in_fine"):
        # Le capital d'un in fine ne s'amortit pas : le restant dû à sa date est le capital
        # emprunté. En années entières seulement.
        depuis = _date(c.date_capital_restant_du)
        if depuis is not None and depuis < fin:
            mois = _mois_entre(depuis, fin)
            if mois % 12 == 0:
                o.poser(
                    "duree_ans",
                    mois // 12,
                    f"du capital restant dû au {_date_fr(depuis)} à la dernière échéance ({_date_fr(fin)})",
                )
            else:
                o.taire(
                    "duree_ans",
                    f"{mois} mois du capital restant dû à la dernière échéance : le calculateur "
                    "compte en années entières, arrondir en ferait un autre prêt",
                )
        if "capital" not in o.valeurs and c.capital_restant_du is not None and c.capital_restant_du > 0:
            o.poser("capital", round(float(c.capital_restant_du), 2), "capital restant dû d'un prêt in fine")
    # Le taux d'assurance se déduit du coût mensuel en euros : sur un an, rapporté au capital
    # emprunté.
    assurance = c.cout_assurance_mensuel
    if assurance is not None and assurance > 0:
        if c.capital_initial is not None and c.capital_initial > 0:
            taux = assurance * 12.0 / float(c.capital_initial) * 100.0
            if taux < 25:
                o.poser(
                    "taux_assurance_pct",
                    round(taux, 4),
                    f"coût de l'assurance ({euro(assurance)} par mois) sur un an, "
                    "rapporté au capital emprunté",
                )
        else:
            o.taire(
                "taux_assurance_pct",
                "le capital emprunté n'est pas connu : le coût de l'assurance ne se "
                "ramène pas à un taux",
            )
    _forme_du_pret(c, o)
    # Le mois du prêt où l'on est, proposé pour un remboursement anticipé.
    if mensuel and debut is not None and debut <= jour and (fin is None or jour <= fin):
        o.poser(
            "mois_anticipe", _mois_entre(debut, jour) + 1,
            f"mois du prêt au {_date_fr(jour)}, depuis la première échéance ({_date_fr(debut)})",
            note="remboursement ce mois-ci : à changer pour une autre date",
        )
    morceaux = [_TYPES_PRET.get(c.type, "Prêt")]
    if c.preteur:
        morceaux.append(_court(c.preteur, 32))
    if c.capital_initial is not None and c.capital_initial > 0:
        morceaux.append(euro(c.capital_initial))
    if debut is not None:
        morceaux.append(f"depuis {debut.year}")
    return ObjetCalcul(libelle=", ".join(morceaux), valeurs=o.valeurs, non_repris=o.non_repris)


#: Les modes de remboursement de la fiche (`Credit.type_pret`) que le tableau sait rejouer.
_AMORTISSABLES = frozenset({"echeances_constantes", "constantes_hors_assurance"})


def _forme_du_pret(c, o: Preremplissage) -> None:
    """La forme du prêt : assiette de l'assurance, amortissable ou in fine, différé, frais. Paliers
    et taux révisable ne se rejouent pas.
    """
    if c.assiette_assurance in ("capital_initial", "capital_restant"):
        o.poser("mode_assurance", c.assiette_assurance, "assiette de l'assurance, offre de prêt")
    if c.type_pret == "in_fine" or c.type == "in_fine":
        o.poser("type_pret", "in_fine", "prêt in fine, offre de prêt")
    elif c.type_pret in _AMORTISSABLES:
        o.poser("type_pret", "amortissable", "échéances constantes, offre de prêt")
    elif c.type_pret is not None:
        o.taire("type_pret", "prêt à paliers, à taux révisable ou renouvelable : le tableau ne "
                "rejoue que l'amortissable et l'in fine")
    if c.differe_type in ("partiel", "total") and c.differe_mois:
        o.poser("type_differe", c.differe_type, "différé de l'offre de prêt")
        o.poser("differe_mois", int(c.differe_mois), "différé de l'offre de prêt")
    elif c.differe_type == "aucun":
        o.poser("differe_mois", 0, "sans différé, offre de prêt")
    if c.frais_dossier is not None and c.frais_dossier >= 0:
        o.poser("frais_dossier", round(float(c.frais_dossier), 2), "frais de dossier, offre de prêt")
    if c.frais_garantie is not None and c.frais_garantie >= 0:
        o.poser("frais_garantie", round(float(c.frais_garantie), 2), "frais de garantie, offre de prêt")


def _prets(fiche: FicheClient, p: Preremplissage, jour: date) -> None:
    """Les prêts en cours. Un prêt soldé n'a plus de tableau."""
    prets = []
    for c in fiche.passif:
        fin = _date(c.date_fin)
        if fin is not None and fin < jour:
            continue
        if c.statut == "a_confirmer":
            continue
        prets.append(_pret(c, jour))
    _proposer(
        p, prets, libelle="Prêt concerné",
        motif="prêts au dossier : choisissez le prêt concerné",
    )


# LES PLACEMENTS QU'ON PROJETTE. Le compte courant n'en est pas un : il ne capitalise
# rien, le projeter serait une fausse promesse.
_TYPES_PLACEMENT = {
    "livret": "Livret",
    "assurance_vie": "Assurance-vie",
    "capitalisation": "Contrat de capitalisation",
    "pea": "PEA",
    "compte_titres": "Compte-titres",
    "per": "PER",
    "epargne_salariale": "Épargne salariale",
}


def _placement(a: AvoirFinancier) -> ObjetCalcul:
    """Ce qu'un placement pose dans sa projection : sa valeur, son versement programmé ramené au
    mois, et le taux d'un livret réglementé. Le rendement passé d'un contrat n'est pas une
    hypothèse d'avenir.
    """
    nom = _court((a.intitule or a.etablissement or "").strip())
    type_lib = _TYPES_PLACEMENT.get(a.type, "Placement")
    detail = f"{type_lib} {nom}".strip()
    o = Preremplissage()
    if a.valeur is not None and a.valeur > 0:
        o.poser("capital_initial", round(float(a.valeur), 2), f"valeur du placement ({detail})")
    mensuel = _versement_mensuel(a.versement_programme_montant, a.versement_programme_periodicite)
    if mensuel is not None:
        o.poser("versement_mensuel", mensuel, "versement programmé du placement, ramené au mois")
    if a.type == "livret" and a.taux_remuneration is not None and 0 <= a.taux_remuneration < 20:
        o.poser("taux_annuel_pct", round(float(a.taux_remuneration), 4), "taux de rémunération du livret")
    # Les frais que le contrat porte.
    if a.frais_versement_pct is not None and 0 <= a.frais_versement_pct < 100:
        o.poser("frais_entree_pct", float(a.frais_versement_pct), "frais sur versement du contrat")
    if a.frais_gestion_annuels_pct is not None and 0 <= a.frais_gestion_annuels_pct < 100:
        o.poser("frais_gestion_pct", float(a.frais_gestion_annuels_pct), "frais de gestion annuels du contrat")
    morceaux = [type_lib] + ([nom] if nom else [])
    if a.valeur is not None and a.valeur > 0:
        morceaux.append(euro(a.valeur))
    return ObjetCalcul(libelle=", ".join(morceaux), valeurs=o.valeurs, non_repris=o.non_repris)


def _placements(fiche: FicheClient, p: Preremplissage) -> None:
    placements = [
        _placement(a)
        for a in fiche.patrimoine_financier
        if a.type in _TYPES_PLACEMENT
        and a.statut != "a_confirmer"
        and a.valeur is not None
        and a.valeur > 0
    ]
    _proposer(
        p, placements, libelle="Placement projeté",
        motif="placements au dossier : choisissez le placement projeté",
    )


_CHAMPS_DU_RACHAT = (
    "annee_naissance", "mois_naissance", "enfants_eleves", "mere", "age_depart_envisage",
    "annee_debut_activite", "mois_debut_activite", "revenu_debut_activite", "revenu_brut_annuel",
    "revenu_net_annuel", "evolution_revenu_pct", "revenu_fiscal_reference",
)


def _rachat_trimestres(p: Preremplissage, diag: Preremplissage, s: _Situation) -> None:
    """Le rachat de trimestres reprend la carrière du diagnostic retraite et le foyer fiscal."""
    for cle in _CHAMPS_DU_RACHAT:
        if cle in diag.valeurs:
            p.valeurs[cle] = diag.valeurs[cle]
        elif cle in diag.non_repris:
            p.non_repris[cle] = diag.non_repris[cle]
    statut = diag.valeurs.get("statut")
    if statut is not None and statut.valeur in ("salarie", "independant"):
        p.valeurs["statut"] = statut
    elif statut is not None:
        p.taire("statut", "le rachat chiffré ici est celui du régime général et des indépendants")
    brut = diag.valeurs.get("revenu_brut_annuel")
    if brut is not None:
        p.poser(
            "revenu_moyen", brut.valeur, "revenu brut d'aujourd'hui",
            note="le barème retient la moyenne des trois dernières années",
        )
    _foyer(p, s, avec_revenu=True, avec_annee=False)


# Les capitaux qui peuvent servir une rente : l'épargne de long terme.
_TYPES_RENTE = {
    "per": "PER",
    "assurance_vie": "Assurance-vie",
    "capitalisation": "Contrat de capitalisation",
    "pea": "PEA",
    "compte_titres": "Compte-titres",
    "epargne_salariale": "Épargne salariale",
}
# Un capital constitué hors de toute épargne retraite : sa rente est à titre onéreux. Le PER se
# tait, ses versements ont pu être déduits ou non ; l'épargne salariale aussi, un PER collectif
# s'y range. LE PEA AUSSI : la rente viagère qu'il sert après cinq ans est exonérée d'impôt sur le
# revenu (art. 157, 5° ter du CGI), ce qu'aucune des origines du calculateur ne décrit.
_CAPITAL_PRIVE = ("assurance_vie", "capitalisation", "compte_titres")
_MOTIF_RENTE_PEA = (
    "PEA : sa rente viagère après cinq ans est exonérée d'impôt sur le revenu (art. 157, "
    "5° ter du CGI), aucune origine proposée ne la décrit"
)


def _capitaux_rente(
    fiche: FicheClient,
    p: Preremplissage,
    *,
    types: tuple[str, ...] = tuple(_TYPES_RENTE),
    avec_origine: bool = True,
    libelle: str = "Capital de la rente",
) -> None:
    """La rente porte sur un capital de la personne, à sa valeur d'aujourd'hui. `types` restreint les
    contrats proposés ; `avec_origine` pose l'origine du capital pour la rente retraite ; la rente
    viagère est à titre onéreux.
    """
    objets = []
    for a in fiche.patrimoine_financier:
        if (
            a.type not in types
            or a.statut == "a_confirmer"
            or a.titulaire == "personne_2"
            or a.valeur is None
            or a.valeur <= 0
        ):
            continue
        type_lib = _TYPES_RENTE[a.type]
        nom = _court((a.intitule or a.etablissement or "").strip())
        valorise = _date(a.date_valorisation)
        quand = f" au {_date_fr(valorise)}" if valorise is not None else ""
        o = Preremplissage()
        o.poser(
            "capital",
            round(float(a.valeur), 2),
            f"valeur du contrat{quand} ({type_lib}{' ' + nom if nom else ''}), "
            "sans revalorisation jusqu'au départ",
        )
        if avec_origine and a.type in _CAPITAL_PRIVE:
            o.poser("origine_capital", "capital_prive", f"{type_lib} : capital constitué hors PER")
        elif avec_origine and a.type == "pea":
            o.taire("origine_capital", _MOTIF_RENTE_PEA)
        morceaux = [type_lib] + ([nom] if nom else []) + [euro(a.valeur)]
        objets.append(
            ObjetCalcul(libelle=", ".join(morceaux), valeurs=o.valeurs, non_repris=o.non_repris)
        )
    _proposer(
        p, objets, libelle=libelle,
        motif="contrats au dossier : choisissez le capital de la rente",
    )


# Un horizon écrit en années pleines (« 12 ans »), et lui seul : une tranche (« De 3 à 8
# ans », « Plus de 8 ans ») ne fait pas une durée.
_HORIZON_EN_ANNEES = re.compile(r"^\s*(\d{1,3})\s*ans?\s*$", re.IGNORECASE)


def _duree_epargne(fiche: FicheClient, p: Preremplissage) -> None:
    """La durée d'une projection d'épargne, quand l'horizon de placement est dit en années."""
    recueil = fiche.recueil_declaratif
    horizon = (recueil.horizon_placement or "").strip()
    if horizon:
        lu = _HORIZON_EN_ANNEES.match(horizon)
        if lu is not None and 0 < int(lu.group(1)) <= 100:
            p.poser("duree_ans", int(lu.group(1)), f"horizon de placement du recueil ({horizon})")
        else:
            p.taire(
                "duree_ans",
                f"horizon de placement en tranche (« {horizon} ») : la durée se choisit",
            )
        return
    tranches = list(dict.fromkeys(
        o.horizon.strip() for o in recueil.objectifs_detail if (o.horizon or "").strip()
    ))
    if len(tranches) == 1:
        p.taire(
            "duree_ans",
            f"horizon de l'objectif en tranche (« {tranches[0]} ») : la durée se choisit",
        )
    elif tranches:
        p.taire(
            "duree_ans", f"{len(tranches)} horizons d'objectifs au dossier : la durée se choisit"
        )


_NATURES_DEMEMBREES = {
    "residence_principale": "Résidence principale",
    "residence_secondaire": "Résidence secondaire",
    "locatif": "Bien locatif",
    "scpi": "Parts de SCPI",
    "parts_sci": "Parts de société civile",
    "autre": "Bien immobilier",
}


def _biens_demembrement(fiche: FicheClient, p: Preremplissage) -> None:
    """Le démembrement porte sur un bien, à sa valeur estimée en pleine propriété ; l'usufruitier est
    la personne 1.
    """
    objets = []
    for b in fiche.patrimoine_immobilier:
        if b.statut == "a_confirmer" or b.valeur_estimee is None or b.valeur_estimee <= 0:
            continue
        o = Preremplissage()
        o.poser(
            "valeur_pleine_propriete",
            round(float(b.valeur_estimee), 2),
            "valeur estimée du bien sur la fiche",
        )
        morceaux = [_NATURES_DEMEMBREES.get(b.nature, "Bien immobilier")]
        if b.adresse:
            morceaux.append(_court(b.adresse))
        morceaux.append(euro(b.valeur_estimee))
        objets.append(ObjetCalcul(libelle=", ".join(morceaux), valeurs=o.valeurs))
    _proposer(
        p, objets, libelle="Bien démembré",
        motif="biens au dossier : choisissez le bien démembré",
    )


def _plafonnement_ifi(fiche: FicheClient, p: Preremplissage, annee_ifi: int) -> None:
    """Les revenus et les impôts de l'année précédant l'IFI, depuis l'avis.

    L'IFI d'une année se plafonne sur les revenus de la précédente (art. 979) : un avis d'une
    autre année ne se reprend pas. Le revenu fiscal de référence est la notion la plus proche,
    mais les revenus exonérés s'y ajoutent. Les impôts sont l'impôt sur le revenu net et les
    prélèvements sociaux de l'avis.
    """
    rev = fiche.revenus
    try:
        annee = _entier(_lire(rev.annee_reference))
        rfr = _nombre(_lire(rev.revenu_fiscal_reference))
        impot = _nombre(_lire(rev.impot_net))
        sociaux = _nombre(_lire(rev.prelevements_sociaux))
    except _EnConflit:
        motif = "valeurs en conflit sur l'avis, à départager d'abord"
        p.taire("revenus_annee_precedente", motif)
        p.taire("impots_annee_precedente", motif)
        return
    if annee is None:
        return
    attendue = annee_ifi - 1
    if annee != attendue:
        motif = (
            f"l'avis au dossier porte sur les revenus {annee} : le plafonnement de l'IFI "
            f"{annee_ifi} se calcule sur ceux de {attendue}"
        )
        p.taire("revenus_annee_precedente", motif)
        p.taire("impots_annee_precedente", motif)
        return
    if rfr is None or rfr <= 0 or impot is None or impot < 0:
        motif = (
            "le revenu fiscal de référence ou l'impôt de l'avis manque : l'un sans l'autre "
            "fausserait le plafonnement"
        )
        p.taire("revenus_annee_precedente", motif)
        p.taire("impots_annee_precedente", motif)
        return
    p.poser(
        "revenus_annee_precedente",
        round(rfr, 2),
        f"revenu fiscal de référence {annee} (avis) : ajoutez les revenus exonérés qu'il "
        "ne compte pas",
    )
    if sociaux is not None and sociaux > 0:
        p.poser(
            "impots_annee_precedente",
            round(impot + sociaux, 2),
            f"impôt sur le revenu et prélèvements sociaux {annee} (avis)",
        )
    else:
        p.poser("impots_annee_precedente", round(impot, 2), f"impôt sur le revenu {annee} (avis)")


# Le mode de détention d'un bien, lu pour l'IFI dans un texte libre (« Détenu à 50 % », «
# nue_propriete », « usufruit », « sci »).


def _detention_ifi(mode: str | None) -> tuple[str, float | None]:
    """(nature de la détention, quote-part en %) : « nue », « usufruit », « societe » ou
    « directe » ; la quote-part quand le texte la chiffre."""
    from calculateurs_charlie.patrimoine_professionnel import quote_part_ecrite

    texte = sans_diacritiques(mode or "").lower().lower().replace("_", " ").replace("-", " ")
    part = quote_part_ecrite(mode)
    if "nue propriete" in texte or texte.strip() in ("nue", "np"):
        return "nue", part
    if "usufruit" in texte or texte.strip() == "usf":
        return "usufruit", part
    if re.search(r"\bsci\b|societe civile", texte):
        return "societe", part
    return "directe", part


def _pret_in_fine(c, premier_janvier: date) -> tuple[float, int, int] | None:
    """(capital emprunté, durée totale, années écoulées au 1er janvier) d'un prêt in
    fine, ou None si la fiche ne porte pas les trois : on ne devine pas une durée."""
    debut, fin = _date(c.date_debut), _date(c.date_fin)
    capital = c.capital_initial or c.capital_restant_du
    if debut is None or fin is None or not capital or capital <= 0 or fin <= debut:
        return None
    duree = annees_revolues(debut, fin)
    if duree <= 0:
        return None
    ecoule = max(0, min(duree, annees_revolues(debut, premier_janvier)))
    return float(capital), duree, ecoule


def _ifi_sous_la_declaration(fiche: FicheClient, sommes: dict, sans_valeur: int) -> str | None:
    """L'écart entre les biens de la fiche et la fourchette immobilière déclarée, ou des biens sans
    valeur : le patrimoine taxable n'est alors qu'une borne basse.
    """
    total = sum(sommes.values())
    decl = (fiche.recueil_declaratif.valeurs_declarees or {}).get("patrimoine_immobilier")
    if decl is not None and decl.minimum is not None and total < decl.minimum:
        return (
            f"le client déclare un patrimoine immobilier {_minuscule(decl.libelle or '')} : "
            "les biens du dossier n'en sont qu'une partie"
        )
    if sans_valeur:
        return "des biens du dossier n'ont pas de valeur estimée : le total en est minoré"
    return None


def _minuscule(texte: str) -> str:
    texte = " ".join(str(texte).split())
    return texte[:1].lower() + texte[1:] if texte else texte


def _ifi(fiche: FicheClient, p: Preremplissage, jour: date) -> None:
    """La déclaration d'IFI quand elle est connue : son net taxable fait foi. Sinon les biens
    chiffrés, par catégorie.

    Une quote-part réduit la valeur ; une nue-propriété ne se déclare pas (sauf les exceptions de
    l'art. 968) ; un usufruit compte en pleine propriété ; un bien détenu par une société civile
    va avec les parts de société. Le coefficient immobilier des parts, s'il est inconnu, est pris
    entier : borne haute. Le prêt in fine se reprend avec sa durée et ses années écoulées.
    """
    declare = fiche.ifi_declare
    if declare is not None and declare.patrimoine_net_taxable is not None:
        if declare.patrimoine_net_taxable < 0:
            return
        annee = f" {declare.annee}" if declare.annee else ""
        p.poser(
            "patrimoine_net_taxable",
            round(float(declare.patrimoine_net_taxable), 2),
            f"déclaration d'IFI{annee}",
        )
        if declare.annee in millesimes_ifi():
            p.poser("annee", declare.annee, "année de la déclaration d'IFI")
        _plafonnement_ifi(fiche, p, declare.annee or jour.year)
        return

    sommes = {"residence_principale": 0.0, "autres_biens": 0.0, "scpi_opci": 0.0,
              "parts_societes": 0.0}
    nombres = dict.fromkeys(sommes, 0)
    quote_parts = dict.fromkeys(sommes, 0)
    usufruits = dict.fromkeys(sommes, 0)
    nues = 0
    taxes_foncieres = 0.0
    dates_1er_janvier = 0
    sans_valeur = 0
    # L'IFI SE DÉCLARE SUR LES BIENS DÉTENUS AU 1ER JANVIER (art. 965 du CGI, « valeur nette au
    # 1er janvier ») : un bien acquis après cette date n'entre pas dans l'IFI de l'année.
    premier_janvier = date(jour.year, 1, 1)
    acquis_apres = 0
    for b in fiche.patrimoine_immobilier:
        if b.statut == "a_confirmer":
            continue
        acquisition = _date(b.date_acquisition)
        if acquisition is not None and acquisition > premier_janvier:
            acquis_apres += 1
            continue
        if b.valeur_estimee is None or b.valeur_estimee <= 0:
            sans_valeur += b.valeur_estimee is None
            continue
        detention, _part = _detention_ifi(b.mode_detention)
        if detention == "nue":
            nues += 1
            continue
        if b.nature == "scpi":
            cle = "scpi_opci"
        elif b.nature == "parts_sci" or detention == "societe":
            cle = "parts_societes"
        elif b.nature == "residence_principale":
            cle = "residence_principale"
        else:
            cle = "autres_biens"
        # Un bien de SCI se déclare par ses parts, à la quote-part du foyer
        # (`valeur_retenue_du_bien`).
        valeur = float(valeur_retenue_du_bien(fiche, b))
        if valeur != float(b.valeur_estimee):
            quote_parts[cle] += 1
        # La valeur au 1er janvier, quand le bien porte des valeurs datées
        # (`valeurs_datees.valeur_a_la_date`). Une estimation sans date reste la valeur retenue.
        if b.date_estimation or getattr(b, "valeurs_datees", None):
            from calculateurs_charlie.valeurs_datees import valeur_a_la_date

            au_1er = valeur_a_la_date(b, premier_janvier)
            if au_1er is not None and au_1er.datee and b.valeur_estimee:
                valeur = valeur * au_1er.valeur / float(b.valeur_estimee)
                dates_1er_janvier += 1
        usufruits[cle] += detention == "usufruit"
        sommes[cle] += valeur
        nombres[cle] += 1
        # LA TAXE FONCIÈRE DE L'ANNÉE EST UNE DETTE DU 1ER JANVIER : « les dettes afférentes aux
        # impositions [...] dues à raison desdites propriétés », taxe foncière comprise, se
        # déduisent (art. 974 I du CGI ; BOI-PAT-IFI-20-40-10- 20240605 § 210), et celle dont le
        # fait générateur est au 1er janvier se déduit même avant l'avis. Celle d'un bien détenu
        # en direct, à la part du foyer, au montant de son dernier avis ; un bien de société
        # porte la sienne dans ses parts.
        if cle in ("residence_principale", "autres_biens") and b.taxe_fonciere_annuelle:
            taxes_foncieres += float(montant_retenu_du_bien(fiche, b, b.taxe_fonciere_annuelle) or 0.0)

    libelles = {
        "residence_principale": "résidence principale du dossier, avant abattement",
        "autres_biens": "bien(s) du dossier détenu(s) en direct",
        "scpi_opci": "parts de SCPI du dossier, à leur valeur",
        "parts_societes": "bien(s) ou parts détenus par une société civile, à leur valeur",
    }
    ecart_ifi = _ifi_sous_la_declaration(fiche, sommes, sans_valeur)
    if acquis_apres:
        hors = f"{acquis_apres} bien(s) acquis après le 01/01/{jour.year} : hors de l'IFI {jour.year}"
        ecart_ifi = f"{ecart_ifi} ; {hors}" if ecart_ifi else hors
    for cle, total in sommes.items():
        if nombres[cle] == 0:
            continue
        detail = libelles[cle]
        if cle != "residence_principale":
            detail = f"{nombres[cle]} {detail}"
        if quote_parts[cle]:
            detail += f", quote-part du foyer appliquée à {quote_parts[cle]}"
        if usufruits[cle]:
            detail += f", dont {usufruits[cle]} en usufruit compté en pleine propriété"
        if dates_1er_janvier:
            detail += f", valeurs datées ramenées au 01/01/{jour.year}"
        # L'écart se dit une fois, sous le premier champ posé.
        p.poser(cle, round(total, 2), detail, alerte=ecart_ifi)
        ecart_ifi = None
    if sans_valeur:
        p.taire(
            "biens_sans_valeur",
            f"{sans_valeur} bien(s) du dossier sans valeur estimée : ils ne sont pas comptés, "
            "leur valeur se saisit",
        )
    if nues:
        p.taire(
            "demembrement_968_pleine_propriete",
            f"{nues} bien(s) en nue-propriété au dossier : ils ne se déclarent pas, sauf "
            "usufruit légal ou réserve d'usufruit sur vente (art. 968), à poser à la main",
        )
    for cle in ("scpi_opci", "parts_societes"):
        if nombres[cle]:
            p.taire(
                f"{cle}_coefficient_pct",
                "coefficient publié par la société : vide, la valeur entière est retenue "
                "(borne haute)",
            )
    if not any(nombres.values()):
        return
    if jour.year in millesimes_ifi():
        p.poser("annee", jour.year, f"patrimoine au 1er janvier {jour.year}")
    else:
        p.taire("annee", f"le barème de l'IFI {jour.year} n'est pas encore chargé")

    dettes = 0.0
    in_fine: list = []
    # Les dates des chiffres LUS ailleurs qu'au 1er janvier (None : lu sans date).
    autres_dates: list[date | None] = []
    for c in fiche.passif:
        if c.statut == "a_confirmer" or c.type not in ("immobilier", "in_fine"):
            continue
        fin = _date(c.date_fin)
        if fin is not None and fin < premier_janvier:
            continue
        if c.type == "in_fine":
            in_fine.append(c)
            continue
        du_jour = capital_du_credit(c, premier_janvier)
        capital = du_jour.valeur
        if capital:
            dettes += capital
            # Un chiffre lu à une autre date que le 1er janvier est signalé.
            if not du_jour.recalcule and du_jour.date_lue != premier_janvier:
                if du_jour.date_lue not in autres_dates:
                    autres_dates.append(du_jour.date_lue)
    if dettes > 0 or taxes_foncieres > 0:
        taxes = (
            f", et {_eur(taxes_foncieres)} de taxes foncières de l'année (montant du dernier avis)"
            if taxes_foncieres > 0 else ""
        )
        if dettes <= 0:
            p.poser(
                "dettes", round(taxes_foncieres, 2),
                "taxes foncières de l'année des biens détenus en direct (montant du dernier avis)",
            )
    if dettes > 0:
        p.poser(
            "dettes", round(dettes + taxes_foncieres, 2),
            (
                "capital restant dû des prêts immobiliers amortissables, "
                + " et ".join(
                    f"lu au {_date_fr(d)}" if d is not None else "lu sans date"
                    for d in autres_dates
                )
                + f", pas au 01/01/{jour.year}"
                if autres_dates
                else "capital restant dû des prêts immobiliers amortissables au "
                f"01/01/{jour.year}"
            ) + taxes,
        )
    if len(in_fine) > 1:
        p.taire(
            "pret_in_fine_montant",
            f"{len(in_fine)} prêts in fine au dossier : le calculateur en prend un, "
            "additionnez leurs parts non amorties dans les dettes",
        )
    elif in_fine:
        lu = _pret_in_fine(in_fine[0], premier_janvier)
        if lu is None:
            p.taire(
                "pret_in_fine_montant",
                "prêt in fine au dossier sans capital, date de début ou date de fin : sa "
                "part fictivement non amortie ne se calcule pas",
            )
        else:
            capital, duree, ecoule = lu
            p.poser("pret_in_fine_montant", round(capital, 2), "capital emprunté du prêt in fine")
            p.poser("pret_in_fine_duree_ans", duree, "durée du prêt in fine, de son début à sa fin")
            p.poser(
                "pret_in_fine_ecoule_ans", ecoule,
                f"années révolues de son début au 01/01/{jour.year}",
            )
    _plafonnement_ifi(fiche, p, jour.year)


# La forme sociale tranche le statut : le président d'une SAS est assimilé salarié (art. L311-3,
# 23° du code de la sécurité sociale) ; le gérant d'une SARL est non salarié s'il est majoritaire,
# parts de son conjoint comprises (art. 62 du CGI).


def _est_sci(mots: set[str]) -> bool:
    return "sci" in mots or {"civile", "immobiliere"} <= mots


def _nature_titres(mots: set[str], forme: str | None) -> tuple[str, str] | None:
    """La nature des titres pour les droits d'enregistrement (art. 726 du CGI), lue sur la forme
    sociale. Une société civile immobilière est à prépondérance immobilière par son objet.
    """
    lue = f" ({forme})" if forme else ""
    if _est_sci(mots):
        return (
            "preponderance_immobiliere",
            f"société civile immobilière{lue} : son actif est immobilier",
        )
    if mots & _PAR_ACTIONS or "actions" in mots or "anonyme" in mots:
        return "actions", f"société par actions{lue}"
    if (
        mots & _A_PARTS
        or {"responsabilite", "limitee"} <= mots
        or "collectif" in mots
        or "civile" in mots
    ):
        return "parts_sociales", f"société à parts sociales{lue}"
    return None


def _situations(fiche: FicheClient) -> list:
    return [
        sp
        for sp in (fiche.situation_professionnelle_1, fiche.situation_professionnelle_2)
        if sp is not None
    ]


def _societes_dirigees(fiche: FicheClient, p: Preremplissage) -> None:
    """Le calcul du dirigeant porte sur une société : celles de la fiche se proposent.

    Le résultat ne se reprend pas : celui du bilan est après la rémunération du dirigeant et
    l'impôt sur les sociétés, le calculateur demande celui d'avant.
    """
    identites = _identites_du_foyer_fiscal(fiche)
    situations = _situations(fiche)
    objets = []
    for societe in fiche.societes:
        if societe.statut == "a_confirmer":
            continue
        situation = next(
            (sp for sp in situations if societe_de_la_situation(fiche, sp) is societe), None
        )
        o = _objet_dirigeant(societe, situation, identites)
        if o is not None:
            objets.append(o)
    for sp in situations:
        # L'entreprise qu'une liasse décrit sans Kbis. Il lui faut un nom pour se distinguer d'une
        # société déjà connue.
        if societe_de_la_situation(fiche, sp) is not None:
            continue
        if not (sp.denomination_entreprise or "").strip():
            continue
        o = _objet_dirigeant(None, sp, identites)
        if o is not None:
            objets.append(o)
    _proposer(
        p, objets, libelle="Société du dirigeant",
        motif="sociétés au dossier : choisissez celle du dirigeant",
    )
    if objets and any(sp.resultat_net_annuel is not None for sp in situations):
        p.taire(
            "resultat_avant_remuneration",
            "le résultat du bilan est celui d'après la rémunération du dirigeant et "
            "l'impôt sur les sociétés : celui d'avant se reconstitue à la main",
        )


# Ce que la comparaison des statuts prend de la société : la base des dividendes et l'ancienneté
# d'outre-mer.
_CHAMPS_SOCIETE_DES_STATUTS = ("base_dividendes", "anciennete_activite", "statut_actuel")


def _societes_des_statuts(fiche: FicheClient, p: Preremplissage) -> None:
    """Les sociétés de la fiche, réduites à ce que la comparaison des statuts lit."""
    tampon = Preremplissage()
    _societes_dirigees(fiche, tampon)
    # Le statut lu est ici la situation actuelle du dirigeant.
    for cible in (tampon, *tampon.objets):
        if "statut" in cible.valeurs:
            cible.valeurs["statut_actuel"] = cible.valeurs["statut"]
        if "statut" in cible.non_repris:
            cible.non_repris["statut_actuel"] = cible.non_repris["statut"]
    for champ in _CHAMPS_SOCIETE_DES_STATUTS:
        if champ in tampon.valeurs:
            p.valeurs[champ] = tampon.valeurs[champ]
        elif champ in tampon.non_repris:
            p.taire(champ, tampon.non_repris[champ])
    if "resultat_avant_remuneration" in tampon.non_repris:
        p.taire("resultat_avant_remuneration", tampon.non_repris["resultat_avant_remuneration"])
    objets = []
    for o in tampon.objets:
        valeurs = {c: v for c, v in o.valeurs.items() if c in _CHAMPS_SOCIETE_DES_STATUTS}
        if valeurs:
            objets.append(ObjetCalcul(libelle=o.libelle, valeurs=valeurs, non_repris={}))
    if objets:
        p.objets = objets
        p.objet_libelle = tampon.objet_libelle


def _rangs_du_dirigeant(fiche: FicheClient) -> list[int]:
    """Les personnes du foyer que la fiche dit dirigeantes ou indépendantes. Une société au dossier
    tranche ; sinon le statut. Sans aucune, le client.
    """
    rangs = [1, 2] if fiche.personne_2 is not None and _imposition_commune(fiche) else [1]
    identites = _identites_du_foyer_fiscal(fiche)
    return (
        [r for r in rangs if _dirige_une_societe(fiche, r, identites)]
        or [r for r in rangs if _statut_canonique(_situation_pro(fiche, r)) in _STATUTS_PROFESSIONNELS]
        or [1]
    )


def _naissance_du_dirigeant(fiche: FicheClient, p: Preremplissage) -> None:
    """L'année de naissance du dirigeant, qui date la carrière de la pension projetée."""
    rangs = _rangs_du_dirigeant(fiche)
    if len(rangs) > 1:
        p.taire("annee_naissance", "deux personnes du foyer sont à leur compte : celle du dirigeant se choisit")
        return
    personne = fiche.personne_1 if rangs[0] == 1 else fiche.personne_2
    try:
        naissance = _lire(personne.date_naissance)
    except _EnConflit:
        p.taire("annee_naissance", "deux dates de naissance au dossier : à départager")
        return
    trouve = re.match(r"\s*(\d{4})", str(naissance or ""))
    if trouve:
        p.poser(
            "annee_naissance", int(trouve.group(1)), "date de naissance de la fiche",
            note="le dirigeant est supposé être le conjoint" if rangs[0] == 2 else None,
        )


def _profession_du_dirigeant(fiche: FicheClient, p: Preremplissage) -> None:
    """L'activité ou la caisse de la profession, lue au libellé de la profession, ou au statut
    d'artisan et de commerçant. Deux professions différentes au foyer : rien ne se pose.
    """
    from calculateurs_charlie.boite_a_outils.preremplissage_prevoyance import _caisse
    from calculateurs_charlie.boite_a_outils.statuts_dirigeant import PROFESSIONS

    rangs = _rangs_du_dirigeant(fiche)
    trouvees: dict[str, str] = {}
    for rang in rangs:
        sp = _situation_pro(fiche, rang)
        if sp is None:
            continue
        try:
            profession = _lire(sp.profession)
            statut = _lire(sp.statut)
        except _EnConflit:
            continue
        # La catégorie « artisans, commerçants » ne tranche pas entre les deux.
        metier = sans_diacritiques(str(profession or "")).lower().lower()
        code = _caisse(metier) if metier else None
        if code not in PROFESSIONS:
            texte = f"{metier} {sans_diacritiques(str(statut or '')).lower().lower()}"
            code = "artisanale" if "artisan" in texte else ("commerciale" if "commercant" in texte else None)
        if code is not None:
            trouvees.setdefault(code, f"profession : {profession}" if profession else f"statut : {statut}")
    if len(trouvees) == 1:
        code, detail = next(iter(trouvees.items()))
        p.poser("profession", code, detail)
    elif len(trouvees) > 1:
        p.taire("profession", "les deux membres du foyer n'exercent pas la même activité : choisissez celle du dirigeant")
    elif any(_est_une_sel(soc) for soc in fiche.societes if soc.statut != "a_confirmer"):
        p.taire("profession", "société d'exercice libéral au dossier : la caisse de la profession se choisit")


def _est_une_sel(societe: Societe) -> bool:
    mots, _ = _forme_de(societe, None)
    return bool(mots & _D_EXERCICE_LIBERAL) or {"exercice", "liberal"} <= mots


def _dirige_une_societe(fiche: FicheClient, rang: int, identites: list[str]) -> bool:
    """Cette personne du foyer dirige-t-elle une société que le calcul du dirigeant porte ? Nommée
    parmi les dirigeants d'une société de la fiche (SAS ou SARL à l'IS), ou dont la situation
    professionnelle décrit une telle société et y tranche un statut.
    """
    identite = fiche.personne_1 if rang == 1 else fiche.personne_2
    nom = identites_du_foyer(SimpleNamespace(personne_1=identite, personne_2=None))
    if not nom:
        return False
    # Deux époux portent souvent le même nom : un prénom écrit des deux côtés les départage.
    prenom = sans_diacritiques(str(getattr(identite.prenoms, "valeur", None) or "")).lower().replace(",", " ").split(" ")[0]
    for societe in fiche.societes:
        if societe.statut == "a_confirmer":
            continue
        if any(
            nomme_un_membre_du_foyer(d.nom, nom)
            and not (prenom and d.prenom and sans_diacritiques(d.prenom).lower().split(" ")[0] != prenom)
            for d in societe.dirigeants
        ) and (
            _objet_dirigeant(societe, None, identites) is not None
        ):
            return True
    sp = _situation_pro(fiche, rang)
    if sp is None:
        return False
    o = _objet_dirigeant(societe_de_la_situation(fiche, sp), sp, identites)
    return o is not None and "statut" in o.valeurs


def _autres_revenus_du_dirigeant(fiche: FicheClient, p: Preremplissage, s: _Situation) -> None:
    """« Autres revenus nets imposables du foyer » : le revenu net imposable de l'avis, moins
    la rémunération que le dirigeant y déclare, après sa déduction forfaitaire de 10 %
    (art. 83, 3° du CGI ; art. 62 pour un gérant majoritaire).

    RIEN DE DEVINÉ : sans dirigeant reconnu au foyer, rien ; deux dirigeants au foyer, une
    rémunération que l'avis ne détaille pas, des dividendes au barème (ils entrent au revenu
    de l'avis et ce sont peut-être les siens), une année sans barème de la déduction : le
    champ se tait et dit pourquoi."""
    identites = _identites_du_foyer_fiscal(fiche)
    rangs = [1, 2] if _imposition_commune(fiche) else [1]
    dirigeants = [r for r in rangs if _dirige_une_societe(fiche, r, identites)]
    if not dirigeants:
        return
    champ = "autres_revenus_imposables"
    if s.revenu is not None:
        revenu, attest = s.revenu
    elif s.revenu_calcule is not None:
        revenu, attest, _ = s.revenu_calcule
    else:
        return
    if len(dirigeants) > 1:
        p.taire(
            champ,
            "les deux membres du foyer dirigent une société : la rémunération de l'un est un "
            "autre revenu pour l'autre, à saisir",
        )
        return
    rang = dirigeants[0]
    if _lire_ou_motif(fiche.revenus.option_bareme_rcm)[0] is True:
        p.taire(
            champ,
            "option pour le barème à l'avis : les dividendes de la société entrent au revenu "
            "imposable, les autres revenus se saisissent",
        )
        return
    lu = fiche.revenus.salaires_personne_1 if rang == 1 else fiche.revenus.salaires_personne_2
    salaires, motif = _lire_ou_motif(lu)
    if motif:
        p.taire(champ, f"rémunération du dirigeant à l'avis : {motif}")
        return
    if _nombre(salaires) is None or _nombre(salaires) < 0:
        p.taire(
            champ,
            "la rémunération du dirigeant n'est pas lue sur l'avis : elle ne se retire pas "
            "du revenu du foyer",
        )
        return
    if s.annee is None:
        p.taire(
            champ,
            "l'année des revenus de l'avis n'est pas connue : la déduction de 10 % de la "
            "rémunération ne se calcule pas",
        )
        return
    deduction = deduire_frais_professionnels(revenu=_nombre(salaires), annee_revenus=s.annee[0])
    if deduction is None:
        p.taire(
            champ,
            f"la déduction de 10 % des revenus {s.annee[0]} n'est pas au barème : la "
            "rémunération ne se retire pas",
        )
        return
    autres = round(max(0.0, float(revenu) - deduction.revenu_net), 2)
    source = f" ({attest})" if attest else ""
    p.poser(
        champ,
        autres,
        f"revenu net imposable de l'avis{source}, {_eur(revenu)}, moins la rémunération du "
        f"dirigeant après déduction de 10 %, {_eur(deduction.revenu_net)}",
    )


def _remuneration_actuelle_du_dirigeant(fiche: FicheClient, p: Preremplissage) -> None:
    """L'avis porte la rémunération nette de cotisations ; le champ demande son coût pour la société
    : rien ne se pose, le motif dit la rémunération connue.
    """
    if "statut_actuel" not in p.valeurs or "cout_remuneration_actuel" in p.valeurs:
        return
    identites = _identites_du_foyer_fiscal(fiche)
    rangs = [1, 2] if _imposition_commune(fiche) else [1]
    dirigeants = [r for r in rangs if _dirige_une_societe(fiche, r, identites)]
    if len(dirigeants) != 1:
        return
    lu = fiche.revenus.salaires_personne_1 if dirigeants[0] == 1 else fiche.revenus.salaires_personne_2
    remuneration, motif = _lire_ou_motif(lu)
    if motif or _nombre(remuneration) is None or _nombre(remuneration) <= 0:
        return
    p.taire(
        "cout_remuneration_actuel",
        f"rémunération déclarée à l'avis : {_eur(_nombre(remuneration))}, nette de cotisations ; "
        "son coût pour la société les ajoute, à saisir",
    )


def _societes_cedees(fiche: FicheClient, p: Preremplissage) -> None:
    """La cession porte sur les titres d'une société du foyer.

    Le nombre de parts cédées est une hypothèse : toutes celles du foyer. Le prix d'acquisition
    n'est l'apport que pour des parts souscrites. Des parts démembrées ne posent rien.
    """
    identites = _identites_du_foyer_fiscal(fiche)
    objets = []
    for societe in fiche.societes:
        if societe.statut == "a_confirmer":
            continue
        du_foyer = associes_du_foyer(societe, identites)
        if not du_foyer:
            continue
        mots, forme = _forme_de(societe)
        o = Preremplissage()
        nature = _nature_titres(mots, forme)
        if nature is not None:
            o.poser("nature_titres", *nature)
        if any(a.droit not in (None, "pleine_propriete") for a in du_foyer):
            o.taire(
                "parts_cedees",
                "parts démembrées au dossier : la cession porte sur un droit, à décrire",
            )
        elif all(isinstance(a.parts, int) and a.parts > 0 for a in du_foyer):
            o.poser(
                "parts_cedees",
                sum(a.parts for a in du_foyer),
                "toutes les parts du foyer (statuts), hypothèse d'une cession totale",
            )
            if all(a.apport is not None and a.apport > 0 for a in du_foyer):
                o.poser(
                    "prix_acquisition",
                    round(float(sum(a.apport for a in du_foyer)), 2),
                    "apports aux statuts : le prix de souscription des parts",
                )
        if societe.associes and all(
            isinstance(a.parts, int) and a.parts > 0 for a in societe.associes
        ):
            o.poser(
                "parts_totales",
                sum(a.parts for a in societe.associes),
                "parts de tous les associés (statuts)",
            )
        morceaux = [_court(societe.denomination) if societe.denomination else "Société"]
        if forme:
            morceaux.append(_court(forme, 40))
        part = quote_part_du_foyer(societe, identites)
        if quote_part_exploitable(part):
            morceaux.append(f"{_pourcent(part)} % au foyer")
        objets.append(
            ObjetCalcul(libelle=", ".join(morceaux), valeurs=o.valeurs, non_repris=o.non_repris)
        )
    _proposer(
        p, objets, libelle="Société cédée",
        motif="sociétés au dossier : choisissez la société cédée",
    )


# Épargne et retraite : le contrat projeté, le PER et le disponible fiscal. Les rendements restent
# à saisir.


def _donataires(fiche: FicheClient, p: Preremplissage, jour: date, *, calculateur: str) -> None:
    """Les enfants, donataires ou héritiers, et ce que chacun a déjà reçu (rappel fiscal des quinze
    ans).

    Un enfant déjà gratifié ou en situation de handicap est un objet à lui seul ; les autres se
    regroupent. Un enfant d'une autre union du conjoint n'y est pas. Le montant donné reste à
    saisir.
    """
    from calculateurs_charlie.boite_a_outils.preremplissage_succession import (
        donations_recues_de_la_fiche,
    )
    from calculateurs_charlie.schemas.fiche_client import enfants_de_la_personne

    enfants = [e for e in enfants_de_la_personne(fiche, 1) if isinstance(e, dict) and e.get("prenom")]
    if not enfants:
        return
    recues, hors_rappel = donations_recues_de_la_fiche(fiche, jour, couple=True)
    par_prenom = {r.prenom: r for r in recues["client"]}
    champ_meme_part = "donataires_meme_part" if calculateur == "donation" else "heritiers_meme_part"
    sans_rien: list[str] = []
    objets: list[ObjetCalcul] = []
    for e in enfants:
        prenom = premier_prenom(str(e["prenom"])) or str(e["prenom"])
        recu = par_prenom.get(prenom)
        consomme = round(float(recu.abattement_consomme), 2) if recu else 0.0
        base = round(float(recu.base_taxee), 2) if recu else 0.0
        handicap = bool(e.get("handicap"))
        if consomme <= 0 and base <= 0 and not handicap:
            sans_rien.append(prenom)
            continue
        o = Preremplissage()
        o.poser("lien", "enfant", "enfant du client à la fiche")
        morceaux = [f"{prenom} (enfant"]
        if consomme > 0:
            o.poser(
                "abattement_consomme", consomme,
                "donations du client de moins de quinze ans, à la fiche (rappel fiscal)",
            )
            morceaux.append(f", {_eur(consomme)} d'abattement consommé")
        if base > 0:
            o.poser(
                "base_taxable_anterieure", base,
                "part taxée des donations de moins de quinze ans, à la fiche",
            )
        if handicap:
            o.poser("handicap", True, "enfant en situation de handicap, à la fiche")
            morceaux.append(", handicap")
        objets.append(ObjetCalcul(libelle="".join(morceaux) + ")", valeurs=o.valeurs))
    if sans_rien:
        o = Preremplissage()
        o.poser("lien", "enfant", "enfants du client à la fiche")
        if len(sans_rien) >= 2:
            o.poser(champ_meme_part, len(sans_rien), f"enfants sans donation rappelée ({', '.join(sans_rien)})")
        libelle = ", ".join(sans_rien[:-1]) + (" et " if len(sans_rien) > 1 else "") + sans_rien[-1]
        objets.append(ObjetCalcul(
            libelle=f"{libelle} ({'enfants' if len(sans_rien) > 1 else 'enfant'}, sans donation depuis quinze ans)",
            valeurs=o.valeurs,
        ))
    qui = "donataire" if calculateur == "donation" else "héritier"
    _proposer(
        p, objets, libelle=f"Enfant {qui}",
        motif=f"situations d'enfants au dossier : choisissez l'enfant {qui}",
    )
    # Une donation restée hors du rappel faute de valeur fiscale : les droits sont un minimum,
    # et la phrase exacte se lit sous le champ.
    if hors_rappel and "abattement_consomme" not in p.valeurs:
        deja = p.non_repris.get("abattement_consomme")
        p.taire("abattement_consomme", " ".join(([deja + "."] if deja else []) + hors_rappel))


# --- Le prêt relais : le bien vendu et son prêt ---


def _mensuel_du_pret(c) -> float | None:
    par_an = _ECHEANCES_PAR_AN.get(c.periodicite_echeance or "mensuelle")
    if c.mensualite is None or c.mensualite <= 0 or par_an is None or c.statut == "a_confirmer":
        return None
    return float(c.mensualite) * par_an / 12.0


def _biens_relais(fiche: FicheClient, p: Preremplissage, jour: date) -> None:
    """Le bien vendu pour acheter : sa valeur estimée, le capital restant dû du prêt qui le finance
    et les autres mensualités du foyer.

    Tout ou rien : un prêt sans capital connu ou sans mensualité confirmée fait taire le champ.
    """
    from calculateurs_charlie.boite_a_outils.preremplissage_succession import dette_dans_le_couple

    # Une dette entre époux ne sort pas du foyer.
    en_cours = [
        c for c in fiche.passif
        if not ((fin := _date(c.date_fin)) is not None and fin < jour) and not dette_dans_le_couple(fiche, c)
    ]
    objets = []
    for b in fiche.patrimoine_immobilier:
        if b.statut == "a_confirmer" or b.valeur_estimee is None or b.valeur_estimee <= 0:
            continue
        o = Preremplissage()
        o.poser("valeur_bien_vendu", round(float(b.valeur_estimee), 2), "valeur estimée du bien sur la fiche")
        adresse = " ".join((b.adresse or "").split()).casefold()
        siens = [c for c in en_cours if adresse and " ".join((c.bien_finance or "").split()).casefold() == adresse]
        if not siens:
            o.taire("capital_restant_du", "aucun prêt rattaché à ce bien au dossier : à saisir s'il en reste un")
        else:
            capitaux = [capital_du_jour(c, jour) for c in siens]
            if any(v is None for v, _ in capitaux):
                o.taire("capital_restant_du", "le capital restant dû du prêt de ce bien n'est pas connu")
            else:
                o.poser("capital_restant_du", round(sum(v for v, _ in capitaux), 2), capitaux[0][1] if len(capitaux) == 1
                        else f"{len(capitaux)} prêts de ce bien, {capitaux[0][1]}")
        autres = [c for c in en_cours if c not in siens]
        mensuels = [_mensuel_du_pret(c) for c in autres]
        if any(m is None for m in mensuels):
            o.taire("charges_credit_existantes", "un autre prêt en cours n'a pas de mensualité confirmée au dossier")
        elif mensuels:
            o.poser("charges_credit_existantes", round(sum(mensuels), 2),
                    "mensualités des autres prêts en cours, ramenées au mois (le prêt du bien vendu est soldé)")
        morceaux = [_NATURES_CESSIBLES.get(b.nature, "Résidence principale" if b.nature == "residence_principale"
                                           else "Bien immobilier")]
        if b.adresse:
            morceaux.append(_court(b.adresse))
        morceaux.append(euro(b.valeur_estimee))
        objets.append(ObjetCalcul(libelle=", ".join(morceaux), valeurs=o.valeurs, non_repris=o.non_repris))
    _proposer(p, objets, libelle="Bien vendu", motif="biens au dossier : choisissez le bien vendu")


def preremplir(
    fiche: FicheClient, *, jour: date, revenus_declares: ValeurDeclaree | None | object = _DE_LA_FICHE,
    operation: dict | None = None,
) -> dict[str, Preremplissage]:
    """Par clé de calculateur, ce que la fiche sait poser et ce qu'elle tait.

    `jour` est passé, jamais lu à l'horloge. Un calculateur sans valeur ni motif n'apparaît pas
    dans le résultat.
    """
    s = _situation(fiche, jour, revenus_declares)
    sortie: dict[str, Preremplissage] = {}

    def calc(cle: str) -> Preremplissage:
        return sortie.setdefault(cle, Preremplissage())

    for cle in _IMPOT_DU_FOYER:
        _foyer(calc(cle), s, avec_revenu=True, avec_annee=True)
        if s.revenu is None and s.revenu_calcule is not None:
            montant, attestation, alerte = s.revenu_calcule
            calc(cle).poser("revenu_imposable", montant, attestation, alerte=alerte)
            calc(cle).non_repris.pop("revenu_imposable", None)
    # Les réductions et crédits de l'avis sont lus en un seul total, qui ne se range pas seul
    # entre réductions (bornées à l'impôt) et crédits (restitués).
    reductions_avis, _ = _lire_ou_motif(fiche.revenus.reductions_credits_impot)
    if _nombre(reductions_avis) is not None and _nombre(reductions_avis) > 0:
        calc("impot_revenu").taire(
            "credits",
            f"l'avis porte {_eur(_nombre(reductions_avis))} de réductions et crédits : à "
            "ventiler entre réductions et crédits pour retrouver son impôt net",
        )
    _diagnostic_ir(fiche, calc("diagnostic_ir"), s)
    # Le versement envisagé se fait cette année : avec l'avis de l'an dernier, son plafond suit
    # l'année en cours, et les salaires de l'avis sont ceux que le texte vise.
    if s.annee is not None and s.annee[0] == jour.year - 1:
        calc("per_deduction").poser("annee_revenus", jour.year, "année en cours")
        _souscripteurs_per(fiche, calc("per_deduction"), s, jour=jour, annee_plafond=jour.year)
    else:
        _souscripteurs_per(fiche, calc("per_deduction"), s, jour=jour)
    _budget(fiche, calc("budget"), jour)
    # Le foyer fiscal est posé avant la projection, qui recalcule l'impôt sur le revenu et ne
    # reprend du budget que les autres impôts.
    _foyer(calc("projection_patrimoine"), s, avec_revenu=True, avec_annee=False)
    _projection(fiche, calc("projection_patrimoine"), jour, s.revenu_fourchette, calc("budget"))
    # Le foyer et son revenu, pas l'année (celle de la cession).
    _foyer(calc("cession_titres"), s, avec_revenu=True, avec_annee=False)
    _societes_cedees(fiche, calc("cession_titres"))
    # Le foyer fiscal, sans revenu ni année : le revenu est ce que le calcul cherche.
    _foyer(calc("remuneration_dirigeant"), s, avec_revenu=False, avec_annee=False)
    _societes_dirigees(fiche, calc("remuneration_dirigeant"))
    _autres_revenus_du_dirigeant(fiche, calc("remuneration_dirigeant"), s)
    statuts = calc("comparaison_statuts_dirigeant")
    _foyer(statuts, s, avec_revenu=False, avec_annee=False)
    _societes_des_statuts(fiche, statuts)
    _profession_du_dirigeant(fiche, statuts)
    _naissance_du_dirigeant(fiche, statuts)
    _autres_revenus_du_dirigeant(fiche, statuts, s)
    _remuneration_actuelle_du_dirigeant(fiche, statuts)

    rachat = calc("rachat_assurance_vie")
    if s.commune is not None:
        rachat.poser("couple", s.commune[0], s.commune[1])
    operation = operation or {}
    _contrats_rachat(fiche, rachat, jour, contrat_vise=operation.get("contrat"))
    montant = operation.get("montant_rachat")
    if isinstance(montant, (int, float)) and not isinstance(montant, bool) and montant > 0:
        ecrit = f" le {operation['ecrit_le']}" if operation.get("ecrit_le") else ""
        rachat.poser(
            "montant_rachat", round(float(montant), 2), f"montant écrit par le client{ecrit}",
            note="un montant déclaré par le client, à confirmer avec lui",
        )

    _biens_cession(fiche, calc("plus_value_immobiliere"), jour)

    ressources = _ressources(fiche)
    _revenus_mensuels(fiche, calc("credit"), ressources, s.revenu_fourchette)
    _revenus_mensuels(fiche, calc("tableau_amortissement"), ressources, s.revenu_fourchette, partiel_signale=True)
    _prets(fiche, calc("tableau_amortissement"), jour)

    _revenus_mensuels(fiche, calc("capacite_acquisition"), ressources, s.revenu_fourchette)
    _charges_de_credit(fiche, calc("capacite_acquisition"), jour)
    _immobilier(fiche, calc, s, ressources)
    _biens_relais(fiche, calc("pret_relais"), jour)

    # La tranche marginale et la réfaction outre-mer partout où un calculateur les demande.
    for cle in ("rente_retraite", "revenus_fonciers", "lmnp", "investissement_locatif", "societe_civile"):
        if s.tmi is not None:
            calc(cle).poser("tmi_pct", s.tmi[0], s.tmi[1], alerte=s.tmi_alerte)
        elif s.tmi_alerte:
            calc(cle).taire("tmi_pct", s.tmi_alerte)
        if s.refaction is not None:
            valeur, source, sens = s.refaction
            calc(cle).poser("refaction_outre_mer", valeur, source, note=sens)
        elif s.refaction_motif is not None:
            calc(cle).taire("refaction_outre_mer", s.refaction_motif)
    for cle in ("revenus_fonciers", "lmnp", "investissement_locatif"):
        if s.annee is not None:
            calc(cle).poser("annee_revenus", s.annee[0], s.annee[1])
    _age_au_depart(fiche, calc("rente_retraite"), jour)
    _capitaux_rente(fiche, calc("rente_retraite"))
    # Le foyer fiscal complet, puisque l'impôt s'y refait avec et sans la rente. L'âge au premier
    # versement reste à saisir.
    viagere = calc("rente_viagere")
    _foyer(viagere, s, avec_revenu=True, avec_annee=True)
    if s.age is not None:
        viagere.taire(
            "age_entree_jouissance",
            f"l'âge au premier versement est celui de l'opération (le client a {s.age[0]} ans "
            "aujourd'hui)",
        )
    _capitaux_rente(
        fiche, viagere, types=_CAPITAL_PRIVE, avec_origine=False,
        libelle="Capital converti en rente",
    )
    _lien_du_reversataire(fiche, viagere)
    _diagnostic_retraite(fiche, calc("diagnostic_retraite"), s, jour)
    _rachat_trimestres(calc("rachat_trimestres"), calc("diagnostic_retraite"), s)
    from calculateurs_charlie.boite_a_outils.preremplissage_prevoyance import preremplir_prevoyance

    preremplir_prevoyance(fiche, calc("diagnostic_prevoyance"), jour)
    _loyers_fonciers(fiche, calc("revenus_fonciers"))

    _placements(fiche, calc("epargne"))
    _duree_epargne(fiche, calc("epargne"))

    _ifi(fiche, calc("ifi"), jour)

    _epargne_et_retraite(fiche, calc, s, jour)

    if s.age is not None:
        calc("demembrement").poser("age_usufruitier", s.age[0], s.age[1])
        calc("donation").poser("age_donateur", s.age[0], s.age[1])
    _donataires(fiche, calc("donation"), jour, calculateur="donation")
    _donataires(fiche, calc("succession"), jour, calculateur="succession")
    _biens_demembrement(fiche, calc("demembrement"))
    from calculateurs_charlie.boite_a_outils.preremplissage_succession import preremplir_diagnostic

    preremplir_diagnostic(fiche, calc("diagnostic_succession"), jour)
    _donation_annoncee(fiche, calc)

    return {
        cle: p for cle, p in sortie.items() if p.valeurs or p.non_repris or p.objets
    }


def _donation_annoncee(fiche: FicheClient, calc) -> None:
    """Une donation annoncée dans la note du conseiller, lue par `comprehension`. Une valeur déjà posée
    reste.
    """
    from calculateurs_charlie.boite_a_outils.comprehension import comprendre_phrase
    from calculateurs_charlie.texte.normalisation import sans_diacritiques

    note = (fiche.recueil_declaratif.connaissance_client or "") if fiche.recueil_declaratif else ""
    for ligne in note.splitlines():
        plat = sans_diacritiques(ligne).lower()
        if "donation" not in plat and "donner" not in plat:
            continue
        lu = comprendre_phrase(ligne.strip(" -"))
        montant = lu.parametres.get("montant") if lu.calculateur == "donation" else None
        if not montant:
            continue
        source = "lu dans la note du conseiller"
        donation = calc("donation")
        if "montant" not in donation.valeurs:
            donation.poser("montant", montant, source)
            if lu.parametres.get("lien") and "lien" not in donation.valeurs:
                donation.poser("lien", lu.parametres["lien"], source)
        if "chacun" in plat and lu.parametres.get("lien") == "enfant":
            succession = calc("diagnostic_succession")
            if "donation_envisagee_par_enfant" not in succession.valeurs:
                succession.poser("donation_envisagee_par_enfant", montant, source)
        return


def en_dict(preremplissages: dict[str, Preremplissage]) -> dict[str, dict]:
    """La forme sérialisée : par calculateur, `valeurs` (champ -> valeur et détail) et `non_repris`
    (champ -> motif).
    """
    def valeurs(vs: dict[str, ValeurPreremplie]) -> dict[str, dict]:
        # `alerte` et `note` ne sortent que posées.
        return {
            champ: {
                "valeur": v.valeur,
                "detail": v.detail,
                **({"alerte": v.alerte} if v.alerte else {}),
                **({"note": v.note} if v.note else {}),
            }
            for champ, v in vs.items()
        }

    return {
        cle: {
            "valeurs": valeurs(p.valeurs),
            "non_repris": dict(p.non_repris),
            "objets": [
                {"libelle": o.libelle, "valeurs": valeurs(o.valeurs), "non_repris": dict(o.non_repris)}
                for o in p.objets
            ],
            "objet_libelle": p.objet_libelle,
        }
        for cle, p in preremplissages.items()
    }
