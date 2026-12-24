"""Le préremplissage du diagnostic succession par la fiche client.

Ce que la fiche ne dit pas :
- l'union dont vient chaque enfant : sans indication, les enfants d'un couple sont posés communs ;
- la qualité propre ou commune d'un bien : un compte au nom d'un époux commun en biens est commun,
  sauf preuve contraire (art. 1402 du Code civil). Sous un régime communautaire tout est posé
  commun ; sous un régime séparatiste, le titulaire range le bien.

Les donations de moins de quinze ans aux enfants sont posées pour leur valeur fiscale. Le
formulaire n'en porte que deux niveaux, qui servent au rapport et au rappel.
"""

from __future__ import annotations

from dataclasses import replace
from datetime import date

from calculateurs_charlie.fiscalite.assurance_vie_deces import (
    ART_757B,
    ART_990I,
    primes_par_periode,
    regime_au_deces,
    ventiler_capitaux,
)
from calculateurs_charlie.fiscalite.donations_consenties import donations_aux_enfants, ecarts_du_formulaire
from calculateurs_charlie.schemas.fiche_client import (
    FicheClient,
    nombre_enfants_retenu,
    parts_dans_le_couple,
    premier_prenom,
)
from calculateurs_charlie.texte.formats_fr import annees_revolues
from calculateurs_charlie.texte.normalisation import sans_diacritiques
from calculateurs_charlie.texte.regimes_matrimoniaux import (
    COMMUNAUTE_ACQUETS,
    COMMUNAUTE_MEUBLES_ACQUETS,
    COMMUNAUTE_UNIVERSELLE,
    COMMUNAUTE_UNIVERSELLE_ATTRIBUTION,
    PARTICIPATION_ACQUETS,
    PARTICIPATION_FRANCO_ALLEMANDE,
    REGIME_ETRANGER,
    SEPARATION_BIENS,
    SEPARATION_SOCIETE_ACQUETS,
    normaliser,
)
from calculateurs_charlie.texte.vocabulaires import famille

_STATUT = {
    "mariage": "marie",
    "pacs": "pacs",
    "union_libre": "concubin",
    "celibataire": "seul",
    "veuvage": "seul",
    "separation": "seul",
}
_REGIME = {
    COMMUNAUTE_ACQUETS: "communaute_legale",
    SEPARATION_BIENS: "separation_biens",
    PARTICIPATION_ACQUETS: "participation_acquets",
    COMMUNAUTE_UNIVERSELLE: "communaute_universelle",
    COMMUNAUTE_MEUBLES_ACQUETS: "communaute_legale",
    SEPARATION_SOCIETE_ACQUETS: "separation_biens_societe_acquets",
    PARTICIPATION_FRANCO_ALLEMANDE: "participation_acquets_franco_allemande",
    COMMUNAUTE_UNIVERSELLE_ATTRIBUTION: "communaute_universelle_attribution_integrale",
    REGIME_ETRANGER: "regime_etranger",
}
# Les régimes où la communauté porte tout ou partie des biens du couple ; le régime étranger
# s'y range parce que le calcul suppose alors le régime légal français.
_COMMUNAUTAIRES = (
    None, "communaute_legale", "communaute_universelle", "communaute_universelle_attribution_integrale",
    "regime_etranger",
)
_LIEU = {"971": "guadeloupe", "972": "martinique", "973": "guyane", "974": "reunion", "976": "mayotte"}
# Ce qui n'entre pas dans une succession : l'assurance-vie (hors succession, art. L132-12
# du code des assurances) et le PER assurantiel (régime propre au décès).
_HORS_SUCCESSION = ("assurance_vie", "per")


def _hors_succession(avoir) -> bool:
    """L'avoir est-il hors succession ? Un PER bancaire y entre : c'est un compte-titres sans clause
    bénéficiaire (`connaissances.nature_du_per`).
    """
    from calculateurs_charlie.connaissances.nature_du_per import avoir_per_bancaire

    return avoir.type in _HORS_SUCCESSION and not avoir_per_bancaire(avoir)


def _valeur(champ):
    if champ is None or getattr(champ, "statut", None) in ("conflit", "defaut"):
        return None
    return getattr(champ, "valeur", None)


def _naissance(personne) -> date | None:
    v = _valeur(getattr(personne, "date_naissance", None)) if personne is not None else None
    try:
        return date.fromisoformat(str(v)[:10]) if v else None
    except ValueError:
        return None


def _clause(texte: str | None) -> str | None:
    t = sans_diacritiques(texte or "").lower().lower()
    if not t:
        return None
    if "usufruit" in t and "nue" in t:
        return "demembree"
    if "concubin" in t:
        return "concubin_puis_enfants"
    conjoint = any(m in t for m in ("conjoint", "epoux", "epouse", "partenaire", "pacs"))
    enfants = "enfant" in t
    if conjoint:
        return "conjoint_puis_enfants"
    if enfants:
        return "enfants"
    # « MES HÉRITIERS » SE LIT : les héritiers ainsi désignés reçoivent en proportion de leurs
    # parts héréditaires, et gardent ce droit s'ils renoncent (art. L132-8 du code des
    # assurances).
    if "heritier" in t:
        return "heritiers"
    return None


def _assure(avoir, fiche: FicheClient) -> str | None:
    """« client », « conjoint », « commun » (souscrit à deux) ou None : l'assuré du contrat."""
    from calculateurs_charlie.personne_morale import titulaire_deduit

    return {"personne_1": "client", "personne_2": "conjoint", "commun": "commun"}.get(titulaire_deduit(avoir, fiche))


_PERSONNE = {"client": "le client", "conjoint": "le conjoint"}


def note_assure_deduit(deduits: list[tuple[str, str]], qui: str = "client") -> str | None:
    """La phrase qui dit l'assuré déduit des contrats de `qui`, ou None."""
    noms = ", ".join(dict.fromkeys(libelle for chez, libelle in deduits if chez == qui))
    if not noms:
        return None
    return f"Assuré pris égal au souscripteur, {_PERSONNE[qui]} ({noms}) : à modifier si l'assuré est un autre."


def contrats_av_de_la_fiche(
    fiche: FicheClient, jour: date, variantes: dict | None = None, *, souscrits_a_deux: bool = False,
    deduits: list[tuple[str, str]] | None = None,
) -> tuple[dict[str, list], list[str]]:
    """({"client": [ContratAv], "conjoint": [ContratAv]}, contrats à trancher) : chaque contrat
    d'assurance-vie de la fiche, avec sa clause et son régime au décès
    (`fiscalite.assurance_vie_deces`). Un contrat dont le régime ne se date pas est à trancher, et
    compté avant 70 ans.

    `variantes` : rempli, pour chaque contrat dont les primes ont pu être versées après 70 ans, de
    sa lecture à l'article 757 B (clé : (assuré, rang du contrat)). L'appelant retient la plus
    taxée (`lecture_prudente`).

    `souscrits_a_deux` : les contrats souscrits à deux par des époux communs en biens, sous la clé
    « commun ».

    L'assuré est supposé être le souscripteur ; chaque assuré ainsi déduit va dans `deduits`
    (personne, libellé).
    """
    from calculateurs_charlie.fiscalite.diagnostic_succession import ContratAv

    sf = fiche.situation_familiale
    couple = _STATUT.get(famille("situation_matrimoniale", _valeur(sf.situation_matrimoniale))) in (
        "marie", "pacs", "concubin",
    )
    naissances = {"client": _naissance(fiche.personne_1), "conjoint": _naissance(fiche.personne_2) if couple else None}
    contrats: dict[str, list] = {"client": [], "conjoint": []}
    regime_lu = _valeur(sf.regime_matrimonial)
    regime = _REGIME.get(normaliser(regime_lu)) if regime_lu else None
    marie = _STATUT.get(famille("situation_matrimoniale", _valeur(sf.situation_matrimoniale))) == "marie"
    if souscrits_a_deux and marie and regime in _COMMUNAUTAIRES:
        contrats["commun"] = []
        deux = [n for n in naissances.values() if n]
        # Le plus âgé des deux : ses 70 ans arrivent les premiers (art. 757 B).
        naissances["commun"] = min(deux) if len(deux) == 2 else None
    a_trancher: list[str] = []
    for a in fiche.patrimoine_financier:
        if a.type != "assurance_vie" or a.statut == "a_confirmer" or not a.valeur or a.valeur <= 0:
            continue
        if a.titulaire == "societe":
            continue  # souscrit par la société : hors de la succession d'une personne
        libelle = a.intitule or a.etablissement or "contrat"
        qui = _assure(a, fiche) or "client"
        if qui not in contrats or (qui == "conjoint" and not couple):
            a_trancher.append(libelle)
            continue
        if deduits is not None and qui in _PERSONNE:
            deduits.append((qui, libelle))
        naissance = naissances[qui]
        # LES PRIMES PAR PÉRIODE, quand la fiche les porte : le capital se répartit entre hors
        # taxation, 990 I et 757 B ; les produits des primes d'après 70 ans, exonérés, vont avec
        # les capitaux hors taxation.
        from calculateurs_charlie.valeurs_datees import valeur_a_la_date

        au_jour = valeur_a_la_date(a, jour)  # la valeur au jour du décès
        valeur_av = float(au_jour.valeur) if au_jour is not None and au_jour.datee and au_jour.valeur > 0 else float(a.valeur)
        # Les primes posées, sinon celles des versements datés.
        p98, p70, p_apres = primes_par_periode(a, naissance.isoformat() if naissance else None)
        ventilation = ventiler_capitaux(
            valeur=valeur_av,
            date_ouverture=a.date_fiscale(),
            primes_avant_1998=p98,
            primes_avant_70=p70,
            primes_apres_70=p_apres,
            naissance_assure=naissance.isoformat() if naissance else None,
        )
        clause = _clause(a.clause_beneficiaire or a.beneficiaires)
        if ventilation is not None:
            contrats[qui].append(
                ContratAv(
                    clause,
                    ventilation.capitaux_990i,
                    ventilation.primes_757b,
                    libelle,
                    capitaux_exoneres=ventilation.capitaux_exoneres
                    + (ventilation.capitaux_757b - ventilation.primes_757b),
                )
            )
            continue
        regime_av = regime_au_deces(
            date_ouverture=a.date_ouverture,
            naissance_assure=naissance.isoformat() if naissance else None,
            date_dernier_versement=a.date_dernier_versement,
            versements_programmes=bool(a.versement_programme_montant),
            jour=jour,
        )
        # LA BASE DU 757 B : les primes versées après 70 ans, limitée aux capitaux versés
        # quand ils sont moindres (BOI-ENR-DMTG-10-10-20-20, § 190) ; les produits sont
        # exonérés. Une seule lecture pour le régime établi et la variante prudente.
        primes = min(valeur_av, float(a.total_versements)) if a.total_versements else valeur_av
        if regime_av.articles == (ART_757B,):
            contrats[qui].append(
                ContratAv(clause, 0.0, primes, libelle, capitaux_exoneres=max(0.0, valeur_av - primes))
            )
        else:
            contrats[qui].append(ContratAv(clause, valeur_av, 0.0, libelle))
            if regime_av.articles != (ART_990I,):
                a_trancher.append(libelle)
            if regime_av.primes_apres_70_possibles and variantes is not None:
                # Toutes les primes après 70 ans : elles seules (le total versé, ou le
                # capital à défaut) entrent au 757 B ; les produits sont exonérés.
                variantes[(qui, len(contrats[qui]) - 1)] = ContratAv(
                    clause, 0.0, primes, libelle, capitaux_exoneres=max(0.0, valeur_av - primes)
                )
    return contrats, a_trancher


def _av_prudente(p, contrats: dict[str, list], variantes: dict, apres_capitaux: dict[str, float]) -> None:
    """Les montants d'assurance-vie de chaque assuré, primes avant ou après 70 ans, selon la lecture
    la plus taxée (`lecture_prudente`).
    """
    if not variantes:
        return
    from calculateurs_charlie.fiscalite.diagnostic_succession import diagnostiquer_depuis_formulaire

    def valeurs_de(liste: dict[str, list]) -> dict:
        v = {k: x.valeur for k, x in p.valeurs.items()}
        for qui, cs in liste.items():
            v[f"av_{qui}_avant_70"] = round(sum(c.capitaux_990i for c in cs), 2)
            v[f"av_{qui}_apres_70"] = round(sum(c.primes_757b for c in cs) + apres_capitaux.get(qui, 0.0), 2)
        return v

    _, note, retenue = lecture_prudente(
        lambda liste: diagnostiquer_depuis_formulaire(valeurs_de(liste)), contrats, variantes,
    )
    if note is None:
        return
    for cle, montant in valeurs_de(retenue).items():
        if cle.startswith("av_") and (montant or cle in p.valeurs):
            p.poser(cle, montant, "contrats d'assurance-vie de la fiche", note=note)


def lecture_prudente(diagnostiquer_avec, contrats: dict[str, list], variantes: dict):
    """(résultat, note, contrats retenus) : le diagnostic où les contrats non datés sont lus avant 70
    ans, et celui où ils relèvent du 757 B ; le plus taxé est retenu.
    `diagnostiquer_avec(contrats)` rend un `ResultatDiagnostic` ou None.
    """
    from calculateurs_charlie.texte.formats_fr import euro

    favorable = diagnostiquer_avec(contrats)
    if not variantes or favorable is None:
        return favorable, None, contrats
    autres = {qui: list(liste) for qui, liste in contrats.items()}
    for (qui, i), v in variantes.items():
        autres[qui][i] = v
    prudente = diagnostiquer_avec(autres)
    if prudente is None:
        return favorable, None, contrats
    noms = ", ".join(dict.fromkeys(v.libelle for v in variantes.values()))
    a, b = favorable.principal.droits_total, prudente.principal.droits_total
    if b == a:
        # Les deux lectures coûtent pareil.
        return favorable, None, contrats
    if b > a:
        return prudente, (
            f"Primes d'assurance-vie ({noms}) non datées avant ou après les 70 ans de l'assuré : versées après "
            f"70 ans (article 757 B), l'hypothèse la plus taxée, {euro(b)} de droits, contre "
            f"{euro(a)} si elles l'ont toutes été avant (article 990 I)."
        ), autres
    return favorable, (
        f"Primes d'assurance-vie ({noms}) non datées avant ou après les 70 ans de l'assuré : versées avant "
        f"70 ans (article 990 I), l'hypothèse la plus taxée, {euro(a)} de droits, contre "
        f"{euro(b)} si elles l'ont toutes été après (article 757 B)."
    ), contrats


def _mode_demembre(bien) -> str | None:
    """« nue », « usufruit », ou None (pleine propriété, quote-part, société)."""
    from calculateurs_charlie.boite_a_outils.preremplissage import _detention_ifi

    mode = _detention_ifi(bien.mode_detention)[0]
    return mode if mode in ("nue", "usufruit") else None


def valeur_successorale_du_bien(fiche: FicheClient, bien, jour: date) -> float | None:
    """Ce qu'un bien apporte À LA SUCCESSION DE SON DÉTENTEUR : la valeur retenue du bien en pleine
    propriété ; rien pour un usufruit, qui s'éteint au décès de l'usufruitier et rejoint la
    nue-propriété sans droits (art. 617 du Code civil, art. 1133 du CGI) ; la nue-propriété au
    barème de l'art. 669 du CGI, selon l'âge de l'usufruitier au jour du calcul. None quand la
    valeur manque, ou l'âge de l'usufruitier d'une nue-propriété.
    """
    from calculateurs_charlie.fiscalite.bareme_usufruit import part_nue_propriete_pct
    from calculateurs_charlie.patrimoine_professionnel import valeur_retenue_du_bien

    if not bien.valeur_estimee or bien.valeur_estimee <= 0:
        return None
    mode = _mode_demembre(bien)
    if mode == "usufruit":
        return 0.0
    valeur = float(valeur_retenue_du_bien(fiche, bien))
    # LA VALEUR AU JOUR DU DÉCÈS : l'historique du bien revalorisé au taux saisi jusqu'au jour
    # du calcul ; la quote-part retenue s'applique ensuite. Rien de connu à cette date : la
    # valeur saisie.
    from calculateurs_charlie.valeurs_datees import valeur_a_la_date

    au_jour = valeur_a_la_date(bien, jour)
    # Une estimation est toujours postérieure à l'achat : quand le dernier point connu est
    # l'acquisition, la valeur estimée du bien reste celle du calcul.
    if au_jour is not None and au_jour.datee and au_jour.valeur > 0 and au_jour.source != "acquisition":
        valeur *= au_jour.valeur / float(bien.valeur_estimee)
    if mode == "nue":
        try:
            naissance = date.fromisoformat(str(bien.date_naissance_usufruitier or "")[:10])
        except ValueError:
            return None
        np_pct = part_nue_propriete_pct(annees_revolues(naissance, jour)) if naissance <= jour else None
        return None if np_pct is None else valeur * np_pct / 100.0
    return valeur


def _rang_du_bien_propre(fiche: FicheClient, bien) -> int | None:
    """1 ou 2 : la personne du foyer à qui le bien est PROPRE, quand sa qualification dans le
    couple le dit (« Bien propre ») et que le propriétaire écrit n'en nomme qu'une ; None
    sinon (le bien reste commun ou indivis)."""
    from calculateurs_charlie.prevoyance.quotite_emprunteur import rangs_du_nom
    from calculateurs_charlie.schemas.fiche_client import BIEN_PROPRE, detention_couple_retenue

    if (detention_couple_retenue(bien) or "").strip() != BIEN_PROPRE:
        return None
    rangs = rangs_du_nom(fiche, getattr(bien, "proprietaire", None)) if getattr(bien, "proprietaire", None) else []
    return rangs[0] if len(rangs) == 1 else None


def biens_sans_valeur(fiche: FicheClient) -> list[str]:
    """Les biens immobiliers et les sociétés du foyer sans valeur : chacun rend le diagnostic non
    chiffrable."""
    from calculateurs_charlie.patrimoine_professionnel import societes_non_valuees

    sortie = []
    for b in fiche.patrimoine_immobilier:
        if b.statut == "a_confirmer":
            continue
        nature = (b.nature or "bien immobilier").replace("_", " ")
        if b.valeur_estimee is not None and b.valeur_estimee > 0:
            # Une nue-propriété sans l'âge de l'usufruitier n'a pas de valeur fiscale.
            if _mode_demembre(b) == "nue" and not b.date_naissance_usufruitier:
                sortie.append(f"{nature} en nue-propriété" + (f" ({b.adresse})" if b.adresse else ""))
            continue
        sortie.append(f"{nature} ({b.adresse})" if b.adresse else nature)
    for societe in societes_non_valuees(fiche):
        sortie.append(f"société {societe.denomination}" if societe.denomination else "une société")
    return sortie


def donations_de_la_fiche(fiche: FicheClient, jour: date):
    """Les donations consenties de la fiche, chiffrées (`fiscalite.donations_consenties`)."""
    from calculateurs_charlie.fiscalite.donations_consenties import chiffrer_donations

    sf = fiche.situation_familiale
    if not sf.donations:
        return []
    return chiffrer_donations(
        sf.donations,
        naissances={"personne_1": _naissance(fiche.personne_1), "personne_2": _naissance(fiche.personne_2)},
        jour=jour,
        valeur_du_bien=lambda don, le_jour: _valeur_du_bien_donne(fiche, don, le_jour),
    )


def donations_recues_de_la_fiche(fiche: FicheClient, jour: date, couple: bool):
    """({"client": (DonationRecue...), "conjoint": (...)}, phrases) : ce que chaque enfant a reçu de
    chacun, rapport civil et rappel fiscal distincts, et une phrase par donation de moins de
    quinze ans sans valeur fiscale. Un enfant de l'autre membre n'hérite pas du donateur : il n'y
    est pas.
    """
    from calculateurs_charlie.fiscalite.diagnostic_succession import DonationRecue
    from calculateurs_charlie.fiscalite.donations_consenties import recu_par_enfant

    chiffrees = donations_de_la_fiche(fiche, jour)
    sortie: dict[str, tuple] = {"client": (), "conjoint": ()}
    phrases: list[str] = []
    if not chiffrees:
        return sortie, phrases
    enfants = [e for e in fiche.situation_familiale.enfants or [] if isinstance(e, dict) and e.get("prenom")]
    prenoms = [str(e.get("prenom")) for e in enfants]
    for rang, qui in ((1, "client"), (2, "conjoint")):
        if rang == 2 and not couple:
            break
        donateur, autre = f"personne_{rang}", f"personne_{3 - rang}"
        union = {str(e.get("prenom")): e.get("enfant_de") for e in enfants}
        liste = []
        for nom, r in recu_par_enfant(chiffrees, donateur, prenoms).items():
            de = union.get(nom) if couple else None
            if de == autre:
                continue
            liste.append(
                DonationRecue(
                    prenom=premier_prenom(nom) or nom,
                    commun=de != donateur,
                    recue=r.recue,
                    rapportee=r.rapportee,
                    abattement_consomme=r.abattement_consomme,
                    base_taxee=r.base_taxee,
                    tranches_occupees=r.tranches_occupees,
                    droits_payes=r.droits_payes,
                )
            )
            for acte, motif in r.hors_rappel:
                phrases.append(
                    f"{acte[:1].upper()}{acte[1:]} n'entre pas dans le rappel fiscal de ce calcul : "
                    f"{motif} ; les droits calculés pour {premier_prenom(nom) or nom} sont un minimum."
                )
        sortie[qui] = tuple(liste)
    return sortie, list(dict.fromkeys(phrases))


def _valeur_du_bien_donne(fiche: FicheClient, don, le_jour: date):
    """La valeur du bien entier que la donation désigne, au jour de l'acte : le bien immobilier
    dont l'adresse se lit dans la désignation (« appartement, Paris 7e »), ou l'avoir dont
    l'intitulé s'y lit."""
    from calculateurs_charlie.valeurs_datees import valeur_a_la_date

    texte = sans_diacritiques(str(don.bien or "")).lower().lower()
    if not texte:
        return False
    candidats = [
        b for b in fiche.patrimoine_immobilier
        if b.adresse and len(b.adresse.strip()) >= 4 and sans_diacritiques(b.adresse).lower().lower().strip() in texte
    ] + [
        a for a in fiche.patrimoine_financier
        if a.intitule and len(a.intitule.strip()) >= 4 and sans_diacritiques(a.intitule).lower().lower().strip() in texte
    ]
    if len(candidats) != 1:
        return False
    v = valeur_a_la_date(candidats[0], le_jour)
    # Une valeur courante sans date ne se place pas dans le temps : elle ne dit rien du jour
    # de l'acte.
    return v.valeur if v is not None and v.datee else None


def couple_de_la_fiche(fiche: FicheClient) -> bool:
    """Marié, pacsé ou en concubinage, d'après la situation de la fiche (`_STATUT`)."""
    fam = famille("situation_matrimoniale", _valeur(fiche.situation_familiale.situation_matrimoniale))
    return _STATUT.get(fam) in ("marie", "pacs", "concubin")


#: La nature de crédit qui affiche la case « Prêteur dans le couple » (grille de la fiche).
TYPE_DE_LA_DETTE_ENTRE_EPOUX = "dette_familiale"


def dette_dans_le_couple(fiche: FicheClient, credit) -> bool:
    """Une dette qui ne sort pas du foyer : un prêt familial dont le prêteur est l'autre membre du
    couple, les deux personnes étant à la fiche.
    """
    preteur = getattr(credit, "preteur_du_couple", None)
    if preteur not in ("personne_1", "personne_2") or getattr(credit, "type", None) != TYPE_DE_LA_DETTE_ENTRE_EPOUX:
        return False
    if fiche.personne_2 is None or not couple_de_la_fiche(fiche):
        return False
    from calculateurs_charlie.prevoyance.quotite_emprunteur import rangs_du_nom

    emprunteurs = rangs_du_nom(fiche, credit.emprunteurs) if credit.emprunteurs else []
    return emprunteurs != [1 if preteur == "personne_1" else 2]


def dette_entre_epoux_du_formulaire(fiche: FicheClient, jour: date, couple: bool) -> tuple[float, str | None]:
    """(montant, prêteur) : les dettes entre époux de la fiche, compensées entre les deux sens. (0,
    None) sans dette.
    """
    nette = 0.0  # > 0 : le client doit au conjoint
    for d in dettes_entre_epoux(fiche, jour, couple):
        nette += d.montant if d.debiteur == "client" else -d.montant
    if abs(nette) < 0.005:
        return 0.0, None
    return round(abs(nette), 2), ("co_titulaire" if nette > 0 else "titulaire")


def dettes_entre_epoux(fiche: FicheClient, jour: date, couple: bool) -> tuple:
    """Les dettes entre époux ou partenaires (`Credit.preteur_du_couple`), au capital restant dû du
    jour.
    """
    from calculateurs_charlie.boite_a_outils.preremplissage import capital_du_jour
    from calculateurs_charlie.fiscalite.diagnostic_succession import DetteEntreEpoux

    if not couple:
        return ()
    dettes = []
    for c in fiche.passif:
        if c.statut == "a_confirmer" or not dette_dans_le_couple(fiche, c):
            continue
        capital, _ = capital_du_jour(c, jour)
        if capital and capital > 0:
            debiteur = "conjoint" if c.preteur_du_couple == "personne_1" else "client"
            dettes.append(DetteEntreEpoux(debiteur, float(capital)))
    return tuple(dettes)


# BOI-TCAS-AUT-60-20230330 § 380 : un contrat non rachetable dont la prime annuelle
# n'excède pas 305 EUR n'est pas soumis au prélèvement de l'art. 990 I.
SEUIL_PRIME_EXONEREE = 305.0


def capitaux_deces_de_la_fiche(fiche: FicheClient, jour: date, couple: bool) -> dict[str, list]:
    """LES CAPITAUX DÉCÈS HORS ASSURANCE-VIE : régimes obligatoires, contrats de prévoyance
    collectifs et individuels, PER, tels que le diagnostic de prévoyance les verse au décès de
    chaque personne et par bénéficiaire (`preremplissage_prevoyance.capitaux_par_beneficiaire`).
    Chacun devient un `ContratAv` du défunt, à la clause de son bénéficiaire : le conjoint (à
    défaut les enfants), ou les enfants. Leur fiscalité :
    - régimes obligatoires : exonérés ;
    - PER : art. 990 I sur le capital, ou 757 B, selon l'âge de l'assuré ;
    - contrat de prévoyance temporaire décès, non rachetable : l'assiette du prélèvement de l'art.
      990 I est la PRIME ANNUELLE, pas le capital (BOI-TCAS-AUT-60-20230330 § 180), et aucune
      prime annuelle de 305 EUR au plus n'est taxée (§ 380) ; le capital au-delà est reçu sans
      prélèvement. La prime se lit sur le contrat de la fiche (`Couverture.cotisation_annuelle`) ;
      inconnue (contrat collectif, prime de l'employeur), elle n'est pas comptée, et l'hypothèse
      le dit. Ils partagent l'abattement de 152 500 EUR avec l'assurance-vie.
    """
    import logging

    from calculateurs_charlie.boite_a_outils.preremplissage_prevoyance import prevoyance_du_foyer
    from calculateurs_charlie.erreurs import type_et_lieu
    from calculateurs_charlie.fiscalite.diagnostic_succession import PREFIXE_CAPITAL_DECES, ContratAv

    sortie: dict[str, list] = {"client": [], "conjoint": []}
    try:
        personnes = prevoyance_du_foyer(fiche, jour)
    except Exception as exc:  # noqa: BLE001
        logging.getLogger("calculateurs_charlie").warning("succession : capitaux décès non lus (%s)", type_et_lieu(exc))
        return sortie
    from calculateurs_charlie.boite_a_outils.preremplissage_prevoyance import _contrats_de_la_personne

    for p in personnes or []:
        rang = p.get("rang") if isinstance(p, dict) else None
        qui = {1: "client", 2: "conjoint"}.get(rang)
        if qui is None or (qui == "conjoint" and not couple):
            continue
        primes = {}
        for contrat in _contrats_de_la_personne(fiche, rang):
            primes.setdefault(contrat.assureur or "Contrat de prévoyance", contrat.cotisation_annuelle)
        for c in ((p.get("deces") or {}).get("capitaux_par_beneficiaire") or []):
            montant = float(c.get("montant") or 0.0)
            if montant <= 0:
                continue
            clause = "conjoint_puis_enfants" if c.get("beneficiaire") == "conjoint" else "enfants"
            fiscalite = c.get("fiscalite")
            libelle = PREFIXE_CAPITAL_DECES + str(c.get("libelle") or c.get("source") or "")
            if fiscalite == "exonere":
                sortie[qui].append(ContratAv(clause, 0.0, 0.0, libelle, capitaux_exoneres=montant))
            elif fiscalite == "990I_prime_derniere_annee":
                prime = primes.get(c.get("libelle") or "")
                base = min(float(prime), montant) if prime and float(prime) > SEUIL_PRIME_EXONEREE else 0.0
                sortie[qui].append(
                    ContratAv(clause, base, 0.0, libelle, capitaux_exoneres=montant - base)
                )
            elif fiscalite == "757B":
                sortie[qui].append(ContratAv(clause, 0.0, montant, libelle))
            else:
                sortie[qui].append(ContratAv(clause, montant, 0.0, libelle))
    return sortie


def _enfants_predecedes(sf, couple: bool) -> tuple[dict[str, int], dict[str, list[int]]]:
    """(enfants prédécédés sans descendant, nombre de descendants de chaque prédécédé qui en a),
    par union (« commun », « personne_1 », « personne_2 » ; hors couple, tous communs). Les
    descendants sont les petits-enfants de la fiche rattachés à l'enfant."""
    from calculateurs_charlie.schemas.fiche_client import descendants_de_l_enfant, enfant_de

    sans: dict[str, int] = {"commun": 0, "personne_1": 0, "personne_2": 0}
    souches: dict[str, list[int]] = {"commun": [], "personne_1": [], "personne_2": []}
    for e in sf.enfants or []:
        if not (isinstance(e, dict) and e.get("decede") is True):
            continue
        union = enfant_de(e) if couple else "commun"
        n = len(descendants_de_l_enfant(sf, e))
        if n:
            souches[union].append(n)
        else:
            sans[union] += 1
    return sans, souches


def preremplir_diagnostic(fiche: FicheClient, p, jour: date) -> None:
    """Pose dans `p` (un `Preremplissage`) ce que la fiche sait du foyer."""
    sf = fiche.situation_familiale
    fam = famille("situation_matrimoniale", _valeur(sf.situation_matrimoniale))
    statut = _STATUT.get(fam)
    if statut:
        p.poser("statut", statut, f"situation matrimoniale de la fiche ({_valeur(sf.situation_matrimoniale)})")
    else:
        p.taire("statut", "situation matrimoniale absente de la fiche")
    couple = statut in ("marie", "pacs", "concubin")

    regime_lu = _valeur(sf.regime_matrimonial)
    regime = _REGIME.get(normaliser(regime_lu)) if regime_lu and statut == "marie" else None
    if regime:
        note = None
        if normaliser(regime_lu) == COMMUNAUTE_MEUBLES_ACQUETS:
            note = "communauté de meubles et acquêts : traitée en communauté légale, les meubles propres y entrent"
        elif regime == "communaute_universelle":
            note = "une clause d'attribution intégrale se choisit à la main"
        elif regime == "regime_etranger":
            note = "mariage soumis à une loi étrangère : calcul fait sous le régime légal français"
        elif regime == "separation_biens_societe_acquets":
            note = "les biens au nom des deux se partagent par moitié, comme la société d'acquêts"
        p.poser("regime_matrimonial", regime, f"régime de la fiche ({regime_lu})", note=note)

    naissance_1 = _naissance(fiche.personne_1)
    if naissance_1 and naissance_1 <= jour:
        p.poser("age_client", annees_revolues(naissance_1, jour), "calculé depuis la date de naissance")
    naissance_2 = _naissance(fiche.personne_2) if couple else None
    if naissance_2 and naissance_2 <= jour:
        p.poser("age_conjoint", annees_revolues(naissance_2, jour), "calculé depuis la date de naissance du conjoint")

    enfants = nombre_enfants_retenu(sf)
    # Un enfant d'une seule des deux personnes est un enfant d'une autre union.
    autres = {"personne_1": 0, "personne_2": 0}
    if couple:
        for e in sf.enfants or []:
            if isinstance(e, dict) and e.get("enfant_de") in autres:
                autres[e["enfant_de"]] += 1
    # Un enfant prédécédé sans descendant n'hérite de rien (C. civ. art. 725) ; avec, ses enfants
    # le représentent par souche (art. 751 à 755).
    sans_descendant, souches = _enfants_predecedes(sf, couple)
    if enfants is not None:
        enfants = max(0, enfants - sum(sans_descendant.values()))
    for qui in autres:
        autres[qui] = max(0, autres[qui] - sans_descendant[qui])
    if enfants is not None and couple and any(autres.values()):
        communs_lus = max(0, enfants - autres["personne_1"] - autres["personne_2"])
        p.poser("enfants_communs", communs_lus, "enfants de la fiche, enfants du couple")
        for rang, qui in ((1, "client"), (2, "conjoint")):
            if autres[f"personne_{rang}"]:
                p.poser(f"enfants_{qui}_autre_union", autres[f"personne_{rang}"], "enfants de la fiche, d'une autre union")
        enfants = None
    if enfants is not None:
        if couple:
            p.poser(
                "enfants_communs",
                enfants,
                "enfants de la fiche",
                note="la fiche ne dit pas de quelle union : supposés communs, à déplacer s'ils sont d'une autre union",
            )
        else:
            p.poser("enfants_communs", enfants, "enfants de la fiche")

    if souches["commun"]:
        tailles = set(souches["commun"])
        if len(tailles) == 1:
            p.poser("enfants_predecedes", len(souches["commun"]), "enfants prédécédés de la fiche")
            p.poser("petits_enfants_par_souche", tailles.pop(), "petits-enfants de la fiche, par enfant prédécédé")
        else:
            p.taire(
                "enfants_predecedes",
                "enfants prédécédés de la fiche aux nombres de descendants différents : chaque souche "
                "est comptée comme un enfant",
            )
    if souches["personne_1"] or souches["personne_2"]:
        p.taire(
            "enfants_predecedes",
            "enfant prédécédé d'une autre union : sa souche est comptée comme un enfant",
        )

    # La donation au dernier vivant, époux par époux.
    from calculateurs_charlie.schemas.fiche_client import donation_entre_epoux_de

    ddv_1, ddv_2 = donation_entre_epoux_de(sf, 1), donation_entre_epoux_de(sf, 2)
    if statut == "marie" and (isinstance(ddv_1, bool) or isinstance(ddv_2, bool)):
        p.poser("donation_entre_epoux", bool(ddv_1 or ddv_2), "donation entre époux de la fiche")
        if bool(ddv_1) != bool(ddv_2):
            p.poser(
                "donation_entre_epoux_par", "titulaire" if ddv_1 else "co_titulaire",
                "donation entre époux de la fiche, consentie par un seul époux",
            )

    # Les parents et frères et sœurs, lus aux autres proches (le cas sans descendant).
    parents = freres = 0
    for proche in sf.autres_proches or []:
        lien = sans_diacritiques(str((proche or {}).get("lien") or "")).lower().lower() if isinstance(proche, dict) else ""
        if any(m in lien for m in ("pere", "mere", "parent")) and "grand" not in lien and "beau" not in lien and "belle" not in lien:
            parents += 1
        elif any(m in lien for m in ("frere", "soeur")) and "beau" not in lien and "belle" not in lien:
            freres += 1
    if parents:
        p.poser("parents_vivants_client", min(2, parents), "autres proches de la fiche")
    if freres:
        p.poser("freres_soeurs_client", freres, "autres proches de la fiche")

    # Le patrimoine chiffré, net des prêts en cours.
    communautaire = statut == "marie" and regime in _COMMUNAUTAIRES
    communs = propres_1 = propres_2 = 0.0
    for a in fiche.patrimoine_financier:
        if a.statut == "a_confirmer" or _hors_succession(a) or not a.valeur or a.valeur <= 0:
            continue
        # L'avoir d'une société lui appartient : la succession reçoit ses parts.
        if a.titulaire == "societe":
            continue
        v = float(a.valeur)
        # La valeur au jour du décès, comme pour un bien.
        from calculateurs_charlie.valeurs_datees import valeur_a_la_date

        au_jour = valeur_a_la_date(a, jour)
        if au_jour is not None and au_jour.datee and au_jour.valeur > 0:
            v = float(au_jour.valeur)
        if not couple:
            propres_1 += v
        elif communautaire or a.titulaire in ("commun", "inconnu"):
            communs += v
        elif a.titulaire == "personne_1":
            propres_1 += v
        else:
            propres_2 += v
    residence = 0.0
    detention_residence = "commune" if couple else "propre_client"
    for b in fiche.patrimoine_immobilier:
        if b.statut == "a_confirmer" or not b.valeur_estimee or b.valeur_estimee <= 0:
            continue
        # Ce que le foyer détient du bien : la part écrite et, pour un bien de SCI, la quote-part
        # des parts. Démembré : rien pour un usufruit, la nue-propriété à l'art. 669.
        valeur_succ = valeur_successorale_du_bien(fiche, b, jour)
        if not valeur_succ:
            continue
        valeur = float(valeur_succ)
        # Le bien propre va chez celui que l'acte nomme (`detention_couple_retenue`) ; il est
        # commun sinon.
        proprietaire = _rang_du_bien_propre(fiche, b) if couple else None
        # L'INDIVISION À QUOTE-PART DU COUPLE : chacun détient sa part comme un bien propre (C.
        # civ. art. 815 et suivants) ; elle entre pour cette part dans sa seule succession,
        # jamais par moitié dans la communauté.
        parts = parts_dans_le_couple(b) if couple else None
        if parts is not None:
            propres_1 += valeur * parts[0]
            propres_2 += valeur * parts[1]
        elif proprietaire == 1:
            propres_1 += valeur
        elif proprietaire == 2:
            propres_2 += valeur
        elif couple:
            communs += valeur
        else:
            propres_1 += valeur
        if b.nature == "residence_principale" and not residence:
            residence = valeur
            if proprietaire in (1, 2):
                detention_residence = "propre_client" if proprietaire == 1 else "propre_conjoint"
    # La succession reçoit les titres, à la quote-part du foyer ; une société comptée par ses
    # biens immobiliers ne se compte pas une seconde fois.
    from calculateurs_charlie.patrimoine_professionnel import participations

    for ligne in participations(fiche):
        valeur = ligne.get("valeur")
        if not valeur or valeur <= 0:
            continue
        if couple:
            communs += float(valeur)
        else:
            propres_1 += float(valeur)
    sans_valeur = biens_sans_valeur(fiche)
    alerte_sans_valeur = (
        # Le calcul chiffre les biens estimés : ses droits sont un minimum.
        f"{len(sans_valeur)} bien(s) sans valeur ({', '.join(sans_valeur[:3])}) : les droits "
        "calculés ici, sur les seuls biens estimés, sont un minimum ; leur valeur se saisit"
        if sans_valeur else None
    )
    from calculateurs_charlie.boite_a_outils.preremplissage import capital_du_jour

    dettes = 0.0
    for c in fiche.passif:
        if c.statut == "a_confirmer":
            continue
        # Une dette entre époux ne diminue pas le patrimoine du couple.
        if couple and dette_dans_le_couple(fiche, c):
            continue
        capital, _ = capital_du_jour(c, jour)
        if capital and capital > 0:
            dettes += capital
    if couple:
        communs -= dettes
    else:
        propres_1 -= dettes
    note_communs = (
        "tout est supposé commun (art. 1402 du Code civil) : un bien reçu par donation ou "
        "succession, ou détenu avant le mariage, se déplace en bien propre"
        if communautaire
        # Hors communauté, le champ « biens communs » porte des biens indivis.
        else (
            "régime séparatiste : ce sont des biens indivis entre les époux, chacun pour "
            "moitié (art. 1538 du Code civil), aucune communauté"
            if couple and statut == "marie" else
            ("biens immobiliers supposés indivis par moitié" if couple else None)
        )
    )
    detail = "patrimoine chiffré de la fiche, net des prêts en cours"
    if couple and communs:
        p.poser("biens_communs", round(communs, 2), detail, note=note_communs, alerte=alerte_sans_valeur)
        alerte_sans_valeur = None
    if propres_1:
        p.poser("biens_propres_client", round(propres_1, 2), detail, alerte=alerte_sans_valeur)
        alerte_sans_valeur = None
    if propres_2:
        p.poser("biens_propres_conjoint", round(propres_2, 2), detail)
    if alerte_sans_valeur:
        p.taire("biens_propres_client" if not couple else "biens_communs", alerte_sans_valeur)
    # La dette entre époux ; deux sens se compensent.
    montant_entre, preteur_entre = dette_entre_epoux_du_formulaire(fiche, jour, couple)
    if montant_entre:
        p.poser("dette_entre_epoux", montant_entre, "prêt familial de la fiche, prêté par l'autre membre du couple")
        p.poser("preteur_dette_entre_epoux", preteur_entre, "fiche")
    if residence:
        p.poser("residence_principale", round(residence, 2), "valeur estimée de la résidence principale")
        p.poser(
            "detention_residence", detention_residence, "fiche",
            note=(
                "régime séparatiste : « commune » vaut ici indivise par moitié"
                if detention_residence == "commune" and statut == "marie" and not communautaire else None
            ),
        )

    # L'assurance-vie, contrat par contrat, selon l'âge de l'assuré aux versements.
    variantes: dict = {}
    deduits: list[tuple[str, str]] = []
    contrats, a_trancher = contrats_av_de_la_fiche(fiche, jour, variantes, deduits=deduits)
    sommes = {
        qui: [sum(c.capitaux_990i for c in liste), sum(c.primes_757b for c in liste)]
        for qui, liste in contrats.items()
    }
    clauses = {c.clause for liste in contrats.values() for c in liste if c.clause}
    for qui, (avant, apres) in sommes.items():
        if avant:
            p.poser(f"av_{qui}_avant_70", round(avant, 2), "contrats d'assurance-vie de la fiche")
        if apres:
            p.poser(f"av_{qui}_apres_70", round(apres, 2), "primes des contrats ouverts après 70 ans")
    # Restent écartés : le contrat souscrit à deux (sans ligne commune au formulaire) et celui
    # d'un assuré hors du foyer.
    comptes = {c.libelle for liste in contrats.values() for c in liste}
    ecartes = [c for c in a_trancher if c not in comptes]
    if ecartes:
        p.taire(
            "av_client_apres_70",
            "contrats souscrits à deux ou d'un assuré hors du foyer (" + ", ".join(ecartes[:3])
            + ") : non comptés ici, ajoutez leur montant chez l'assuré",
        )
    # Les capitaux décès hors assurance-vie (`capitaux_deces_de_la_fiche`).
    apres_capitaux: dict[str, float] = {}
    for qui, liste in capitaux_deces_de_la_fiche(fiche, jour, couple).items():
        soumis = sum(c.capitaux_990i for c in liste)
        exoneres = sum(c.capitaux_exoneres for c in liste)
        apres = sum(c.primes_757b for c in liste)
        apres_capitaux[qui] = apres
        noms = ", ".join(c.libelle.removeprefix("Capital décès : ") for c in liste if c.capitaux_990i)
        if soumis:
            p.poser(f"capitaux_deces_990i_{qui}", round(soumis, 2), f"capitaux décès de la fiche ({noms})")
        if exoneres:
            p.poser(f"capitaux_deces_{qui}", round(exoneres, 2), "capitaux décès des régimes et des contrats de la fiche")
        if apres:
            p.poser(f"av_{qui}_apres_70", round(sommes[qui][1] + apres, 2),
                    "primes après 70 ans des contrats et du PER de la fiche")
    if len(clauses) == 1:
        p.poser("clause_beneficiaire", clauses.pop(), "clause bénéficiaire lue au contrat")
    elif len(clauses) > 1:
        p.taire("clause_beneficiaire", "les contrats ont des clauses différentes : choisissez la principale")

    # Les donations de moins de quinze ans aux enfants, pour leur valeur fiscale (rappel de l'art.
    # 784). Le formulaire n'en porte que deux niveaux ; l'alerte nomme les enfants dont le détail
    # n'y tient pas.
    chiffrees = donations_de_la_fiche(fiche, jour)
    prenoms = [str(e.get("prenom") or "") for e in sf.enfants or [] if isinstance(e, dict)]
    for rang, qui in ((1, "client"), (2, "conjoint")):
        if rang == 2 and not couple:
            break
        par_enfant, en_plus, gratifies = donations_aux_enfants(chiffrees, f"personne_{rang}", prenoms)
        ecarts = ecarts_du_formulaire(chiffrees, f"personne_{rang}", prenoms)
        alerte = (
            "Le formulaire ne porte qu'un montant commun et un montant en plus, rapportés et "
            "rappelés à la fois : les donations de " + ", ".join(premier_prenom(e) or e for e in ecarts)
            + " n'y entrent pas exactement (niveau intermédiaire, donation hors part, "
            "donation-partage, donation de plus de quinze ans ou d'avant 2012). Le bilan les "
            "calcule enfant par enfant."
            if ecarts else None
        )
        if par_enfant:
            p.poser(
                f"donations_{qui}_par_enfant", round(par_enfant, 2),
                "donations consenties de la fiche, de moins de quinze ans", alerte=alerte,
            )
            alerte = None
        if en_plus and gratifies:
            p.poser(f"donation_en_plus_{qui}", round(en_plus, 2), "donations consenties de la fiche", alerte=alerte)
            p.poser(f"enfants_gratifies_{qui}", gratifies, "donations consenties de la fiche")
            alerte = None
        if alerte:
            p.taire(f"donations_{qui}_par_enfant", alerte)
    if not any(k.startswith("donations_") for k in list(p.valeurs) + list(p.non_repris)):
        p.taire("donations_client_par_enfant", "aucune donation consentie à un enfant dans la fiche")
    cp = str(_valeur(fiche.personne_1.code_postal) or "").strip().replace(" ", "")
    if len(cp) == 5 and cp.isdigit() and (not cp.startswith("97") or cp[:3] in _LIEU):
        p.poser("lieu_notaire", _LIEU.get(cp[:3], "metropole"), f"code postal du domicile ({cp})")
    _av_prudente(p, contrats, variantes, apres_capitaux)
    # L'assuré déduit se dit sous le montant concerné.
    for qui in _PERSONNE:
        note_deduits = note_assure_deduit(deduits, qui)
        for cle in (f"av_{qui}_avant_70", f"av_{qui}_apres_70") if note_deduits else ():
            v = p.valeurs.get(cle)
            if v is not None:
                p.valeurs[cle] = replace(v, note=f"{v.note} {note_deduits}" if v.note else note_deduits)
                break
    # Une fiche muette sur le foyer ne rend rien.
    if not any(k != "lieu_notaire" for k in p.valeurs):
        p.valeurs.clear()
        p.non_repris.clear()
