"""Le diagnostic de prévoyance prérempli depuis la fiche, personne par personne.

Le diagnostic porte sur UNE personne (celle dont on regarde l'arrêt, l'invalidité ou le décès), et
un couple en a deux. Chacune devient un OBJET du calculateur (`ObjetCalcul`).

CE QUI NE SE DEVINE PAS SE TAIT AVEC SON MOTIF : la caisse d'une profession libérale qu'on ne
reconnaît pas à son libellé, le statut d'un chef d'entreprise dont la forme sociale ne tranche
pas, la quotité d'une assurance emprunteur que la fiche ne porte pas, le montant d'une garantie
qu'aucune attestation ne chiffre.
"""

from __future__ import annotations

from datetime import date

from calculateurs_charlie.boite_a_outils import preremplissage as R
from calculateurs_charlie.boite_a_outils.preremplissage import ObjetCalcul, Preremplissage
from calculateurs_charlie.prevoyance.obligatoire import caisse_de_la_profession_libre
from calculateurs_charlie.prevoyance.quotite_emprunteur import rangs_du_nom
from calculateurs_charlie.schemas.fiche_client import FicheClient
from calculateurs_charlie.texte.normalisation import sans_diacritiques

# Le statut de la fiche vers le statut du diagnostic.
_STATUT_DE_LA_FICHE = {
    "Salarié(e)": "salarie",
    "Fonctionnaire": "fonctionnaire",
    "Travailleur non salarié (TNS)": "independant",
    "Profession libérale": "profession_liberale",
    "Retraité(e)": "sans_activite",
    "Étudiant(e)": "sans_activite",
    "Sans activité professionnelle": "sans_activite",
}

# La caisse d'une profession libérale se lit dans `texte`.
_caisse = caisse_de_la_profession_libre

# La fonction publique d'un fonctionnaire, reconnue au libellé de son employeur : l'hospitalière
# et la territoriale relèvent de la CNRACL, l'État du code des pensions civiles. Un employeur
# absent de ces listes se tait : elle se choisit.
_FONCTION_PUBLIQUE_DE_L_EMPLOYEUR = (
    (("centre hospitalier", "hopital", "hopitaux", "chu ", "chu de", "chru", "ehpad",
      "assistance publique", "ap-hp", "aphp", "hospices civils"), "hospitaliere"),
    (("mairie", "commune", "ville de", "conseil departemental", "conseil regional",
      "departement de", "region ", "collectivite", "communaute d'agglomeration",
      "communaute de communes", "metropole", "sdis", "centre communal d'action sociale",
      "ccas", "centre de gestion", "syndicat intercommunal", "intercommunal"), "territoriale"),
    (("ministere", "education nationale", "academie", "rectorat", "prefecture",
      "direction generale des finances", "dgfip", "gendarmerie", "police nationale",
      "universite", "tribunal", "cour d'appel", "douane"), "etat"),
)

_LIENS_DE_COUPLE =("conjoint", "partenaire", "concubin", "epoux", "epouse", "compagn")
_SITUATIONS_DE_COUPLE = ("marie", "pacse", "concubinage", "union libre", "vie maritale")


def _activites_de_l_exercice(fiche, sp, rang: int | None = None) -> list[str]:
    """Ce que disent l'entreprise individuelle ou la société d'exercice de la personne :
    l'activité et l'objet social de la société que sa situation décrit (SIREN, sinon
    dénomination), sinon de celle qu'elle dirige ; le secteur d'activité de la fiche."""
    from calculateurs_charlie.patrimoine_professionnel import societe_de_la_situation

    societes = []
    s = societe_de_la_situation(fiche, sp) if fiche is not None else None
    if s is not None:
        societes.append(s)
    elif fiche is not None and rang is not None:
        personne = _personne(fiche, rang)
        nom = sans_diacritiques(str(
            getattr(getattr(personne, "nom_usage", None), "valeur", None)
            or getattr(getattr(personne, "nom_naissance", None), "valeur", None) or ""
        )).lower().lower().strip()
        if len(nom) >= 2:
            societes.extend(
                x for x in (getattr(fiche, "societes", None) or [])
                if nom in sans_diacritiques(" ".join(
                    [str(x.gerant or "")] + [str(getattr(d, "nom", d) or "") for d in (getattr(x, "dirigeants", None) or [])]
                )).lower().lower()
            )
    textes = [t for x in societes for t in (x.activite, x.objet_social) if t]
    secteur = getattr(getattr(sp, "secteur_activite", None), "valeur", None) if sp is not None else None
    if secteur:
        textes.append(str(secteur))
    return textes


def caisse_de_la_situation(fiche, sp, rang: int | None = None) -> tuple[str | None, str | None]:
    """(caisse de la CNAVPL, ce qui la désigne) d'une personne, ou (None, None)."""
    from calculateurs_charlie.texte.fausses_contradictions import profession_la_plus_precise

    if sp is None:
        return None, None
    # LA CAISSE DE LA FICHE D'ABORD (`SituationProfessionnelle.caisse_liberale`).
    from calculateurs_charlie.prevoyance.obligatoire import LIBELLES_CAISSE

    lue = getattr(getattr(sp, "caisse_liberale", None), "valeur", None)
    code = next((c for c, libelle in LIBELLES_CAISSE.items() if libelle == lue), None)
    if code is not None and code != "autre_section":
        return code, f"caisse de la fiche ({lue})"
    profession = getattr(getattr(sp, "profession", None), "valeur", None)
    caisse = _caisse(profession)
    if caisse:
        return caisse, f"profession ({profession})"
    for activite in _activites_de_l_exercice(fiche, sp, rang):
        precise = profession_la_plus_precise(profession, activite) if profession else activite
        caisse = _caisse(precise) if precise else None
        if caisse:
            return caisse, f"activité de l'entreprise ({activite})"
    return None, None


def _liberal_reglemente(sp, fiche=None, rang: int | None = None) -> bool:
    """La profession désigne-t-elle une profession libérale réglementée (CNAVPL) : une
    caisse reconnue à son libellé, ou une profession libérale du secteur de la santé ?"""
    if sp is None:
        return False
    if caisse_de_la_situation(fiche, sp, rang)[0]:
        return True
    texte = sans_diacritiques(" ".join(
        str(getattr(getattr(sp, cle, None), "valeur", None) or "") for cle in ("profession", "csp", "secteur_activite")
    )).lower().lower()
    return "liberal" in texte and any(m in texte for m in ("medical", "sante", "soin"))


def _fonction_publique(employeur: str | None) -> str | None:
    texte = " " + sans_diacritiques(employeur or "").lower().lower() + " "
    if not texte.strip():
        return None
    for mots, fonction in _FONCTION_PUBLIQUE_DE_L_EMPLOYEUR:
        if any(m in texte for m in mots):
            return fonction
    return None


def _personne(fiche: FicheClient, rang: int):
    return fiche.personne_1 if rang == 1 else fiche.personne_2


def _nom(fiche: FicheClient, rang: int) -> str:
    p = _personne(fiche, rang)
    if p is None:
        return ""
    prenom = (p.prenoms.valeur or "").split(" ")[0] if p.prenoms.valeur else ""
    nom = (p.nom_usage.valeur or p.nom_naissance.valeur or "").upper()
    return " ".join(x for x in (prenom, nom) if x)


def _en_couple(fiche: FicheClient) -> bool:
    """Un conjoint à la fiche : une seconde personne au lien de couple, ou une situation matrimoniale
    de couple.
    """
    p2 = fiche.personne_2
    if p2 is not None:
        lien = sans_diacritiques(p2.lien_avec_titulaire.valeur or "").lower().lower()
        if any(m in lien for m in _LIENS_DE_COUPLE):
            return True
        if lien:
            return False
    try:
        situation = sans_diacritiques(str(R._lire(fiche.situation_familiale.situation_matrimoniale) or "")).lower().lower()
    except R._EnConflit:
        return p2 is not None
    return any(m in situation for m in _SITUATIONS_DE_COUPLE)


def _situation_couple(fiche: FicheClient) -> str | None:
    try:
        texte = sans_diacritiques(str(R._lire(fiche.situation_familiale.situation_matrimoniale) or "")).lower().lower()
    except R._EnConflit:
        return None
    if "pacs" in texte:
        return "pacse"
    if "mari" in texte:
        return "marie"
    if any(m in texte for m in ("concubin", "union libre", "vie maritale")):
        return "concubin"
    return None


def _situation_dite(fiche: FicheClient) -> bool:
    try:
        return bool(R._lire(fiche.situation_familiale.situation_matrimoniale))
    except R._EnConflit:
        return False


def _retraite_acquise(fiche: FicheClient, rang: int, statut: str | None, objet: Preremplissage, jour: date) -> None:
    sp = R._situation_pro(fiche, rang)
    if sp is None:
        return
    if sp.trimestres_acquis is not None:
        objet.poser("trimestres_acquis", int(sp.trimestres_acquis), "relevé de carrière")
    points = sp.points_rci if statut == "independant" else sp.points_agirc_arrco
    if points:
        objet.poser("points_retraite_complementaire", float(points), "relevé de carrière")
    else:
        _retraite_declaree(fiche, rang, sp, statut, objet, jour)


def _retraite_declaree(fiche: FicheClient, rang: int, sp, statut: str | None, objet: Preremplissage, jour: date) -> None:
    """SANS RELEVÉ, LA CARRIÈRE DÉCLARÉE : la réversion due au conjoint se calcule sur les trimestres
    et les points ACQUIS au décès. Sans relevé de carrière, ils se reconstituent de la carrière
    que la fiche déclare(`retraite.projection_carriere`) : mêmes années, mêmes règles
    d'acquisition, même valeur du point. C'est une estimation.
    """
    from calculateurs_charlie.boite_a_outils.retraite_au_bilan import _periodes_declarees, releve_present
    from calculateurs_charlie.retraite import parametres as RP
    from calculateurs_charlie.retraite.diagnostic import annee_de_bareme
    from calculateurs_charlie.retraite.projection_carriere import points_acquis_a_date, reconstituer

    regime = {"salarie": "salarie", "dirigeant_assimile": "salarie", "independant": "independant",
              "profession_liberale": "profession_liberale"}.get(statut or "")
    if regime is None or releve_present(sp) or not sp.date_debut_activite:
        return
    caisse = objet.valeurs.get("caisse_liberale")
    section = caisse.valeur if caisse is not None and caisse.valeur in RP.SECTIONS_LIBERALES else None
    try:
        periodes = _periodes_declarees(fiche, rang, sp, regime, section)
    except Exception:  # noqa: BLE001- une carrière mal saisie ne bloque pas le diagnostic
        return
    if not periodes:
        return
    bareme = annee_de_bareme(jour)
    evolution = float(sp.evolution_revenu_pct or 0.0)
    detail = "carrière déclarée sur la fiche, reconstituée comme au chapitre Retraite (estimation)"
    points = points_acquis_a_date(periodes, jour=jour, bareme=bareme, evolution_pct=evolution)
    cle = "rci" if regime == "independant" else "agirc_arrco"
    if points.get(cle):
        objet.poser("points_retraite_complementaire", round(points[cle]), detail)
    if sp.trimestres_acquis is None:
        par_an: dict[int, int] = {}
        for a in reconstituer(periodes, depart=jour, jour=jour, bareme=bareme, evolution_pct=evolution):
            par_an[a.annee] = par_an.get(a.annee, 0) + a.trimestres
        acquis = sum(min(4, t) for t in par_an.values())
        if acquis:
            objet.poser("trimestres_acquis", acquis, detail)


def _enfants(fiche: FicheClient, jour: date) -> tuple[int, int | None, int | None, str, int | None]:
    """(enfants à charge, dont de moins de 14 ans, âge du plus jeune, attestation, âge de l'aîné).

    L'âge dit se lit par la règle(`texte.formats_fr.age_dit_vieilli`), à son minimum certain : un
    maintien de revenu compté sur l'âge le plus jeune possible ne s'arrête pas trop tôt.
    """
    from calculateurs_charlie.texte.formats_fr import age_dit_vieilli

    fam = fiche.situation_familiale
    retenus, ages = 0, []
    for e in fam.enfants or []:
        if not isinstance(e, dict) or e.get("a_charge") is False:
            continue
        naissance = R._date(e.get("date_naissance"))
        age = None
        if naissance is not None:
            age = jour.year - naissance.year - ((jour.month, jour.day) < (naissance.month, naissance.day))
        else:
            dit = age_dit_vieilli(e.get("age_declare"), e.get("age_declare_le"), jour)
            age = dit.au_moins if dit is not None else None
        if age is not None and e.get("a_charge") is None and age >= 25:
            continue
        retenus += 1
        if age is not None:
            ages.append(age)
    if retenus:
        complets = len(ages) == retenus
        return (
            retenus,
            sum(1 for a in ages if a < 14) if complets else None,
            min(ages) if complets else None,
            "enfants à charge de la fiche",
            max(ages) if complets else None,
        )
    try:
        declare = R._entier(R._lire(fam.personnes_a_charge))
    except R._EnConflit:
        declare = None
    if declare:
        return declare, None, None, "personnes à charge déclarées", None
    return 0, None, None, "", None


def _statut(fiche: FicheClient, rang: int, objet: Preremplissage) -> str | None:
    sp = R._situation_pro(fiche, rang)
    canonique = R._statut_canonique(sp)
    if canonique in _STATUT_DE_LA_FICHE:
        statut = _STATUT_DE_LA_FICHE[canonique]
        if statut == "independant" and _liberal_reglemente(sp, fiche, rang):
            objet.poser("statut", "profession_liberale", "profession libérale réglementée (CNAVPL)")
            return "profession_liberale"
        objet.poser("statut", statut, R._attestation(sp.statut) or canonique)
        return statut
    if canonique == "Chef d'entreprise":
        tranche = R._statut_par_la_societe(fiche, sp)
        code = tranche[0] if tranche is not None else None
        if code == "salarie":
            objet.poser("statut", "dirigeant_assimile", tranche[1])
            return "dirigeant_assimile"
        if code == "tns":
            objet.poser("statut", "independant", tranche[1])
            return "independant"
    # LE MOT DU STATUT TRANCHE QUAND LA SOCIÉTÉ NE LE FAIT PAS : « gérant majoritaire »,
    # « président de SAS », « artisan » disent leur régime social (CSS art. L311-3 11°, 12° et
    # 23° ; art. L611-1). Un « chef d'entreprise » sans plus reste à trancher.
    lu = _regime_du_mot(sp.statut.valeur if sp is not None else None)
    if lu is not None:
        objet.poser("statut", lu[0], lu[1])
        return lu[0]
    if canonique == "Chef d'entreprise":
        objet.taire(
            "statut",
            "chef d'entreprise : assimilé salarié ou indépendant selon la forme sociale et "
            "le mandat",
        )
        return None
    if sp is not None and canonique is None and sp.statut.valeur:
        objet.taire("statut", f"statut « {sp.statut.valeur} » non reconnu : à choisir")
    return None


# Le régime social qu'un MOT de statut établit à lui seul (code de la sécurité sociale) : (mots
# qui doivent tous figurer, statut du diagnostic, motif). L'ordre compte : « non majoritaire »,
# « minoritaire » et « égalitaire » passent avant « majoritaire », que « gérant non
# majoritaire » contient (assimilé salarié par l'art. L311-3, 11° du code de la sécurité
# sociale).
_REGIMES_DU_MOT = (
    (("gerant", "non majoritaire"), "dirigeant_assimile",
     "gérant non majoritaire : assimilé salarié (CSS art. L311-3, 11°)"),
    (("gerant", "non-majoritaire"), "dirigeant_assimile",
     "gérant non majoritaire : assimilé salarié (CSS art. L311-3, 11°)"),
    (("gerant", "minoritaire"), "dirigeant_assimile", "gérant minoritaire : assimilé salarié (CSS art. L311-3, 11°)"),
    (("gerant", "egalitaire"), "dirigeant_assimile", "gérant égalitaire : assimilé salarié (CSS art. L311-3, 11°)"),
    (("gerant", "majoritaire"), "independant", "gérant majoritaire : travailleur non salarié (CSS art. L611-1)"),
    (("president", "sas"), "dirigeant_assimile", "président de SAS : assimilé salarié (CSS art. L311-3, 23°)"),
    (("president", "directeur general"), "dirigeant_assimile", "PDG de SA : assimilé salarié (CSS art. L311-3, 12°)"),
    (("pdg",), "dirigeant_assimile", "PDG de SA : assimilé salarié (CSS art. L311-3, 12°)"),
    (("artisan",), "independant", "artisan : travailleur non salarié (CSS art. L611-1)"),
    (("commercant",), "independant", "commerçant : travailleur non salarié (CSS art. L611-1)"),
    (("micro-entrepreneur",), "independant", "micro-entrepreneur : travailleur non salarié"),
    (("auto-entrepreneur",), "independant", "auto-entrepreneur : travailleur non salarié"),
)


def _regime_du_mot(statut) -> tuple[str, str] | None:
    """(statut du diagnostic, motif) que le libellé du statut établit seul, ou None."""
    if not isinstance(statut, str) or not statut.strip():
        return None
    texte = " " + " ".join(sans_diacritiques(statut).lower().lower().replace("'", " ").split()) + " "
    for mots, code, motif in _REGIMES_DU_MOT:
        if all(mot in texte for mot in mots):
            return code, motif
    return None


def _revenus(fiche: FicheClient, rang: int, statut: str | None, objet: Preremplissage, jour: date) -> None:
    sp = R._situation_pro(fiche, rang)
    if sp is None:
        return
    activite = R._activite(fiche, rang, benefices_a_l_avis=False)
    if activite.poste is not None and not activite.inconnu and activite.annuel > 0:
        if activite.apres_impot:
            objet.taire(
                "revenu_net_annuel",
                f"le bulletin donne {R._eur(activite.annuel)} par an après l'impôt prélevé "
                "à la source, sans dire combien : le net avant impôt se saisit",
            )
        else:
            objet.poser("revenu_net_annuel", round(activite.annuel, 2), activite.detail)
    elif statut in ("independant", "profession_liberale") and _benefice_de_l_avis(fiche, rang):
        objet.poser("revenu_net_annuel", *_benefice_de_l_avis(fiche, rang))
    elif activite.motif and statut not in (None, "sans_activite"):
        objet.taire("revenu_net_annuel", activite.motif if _sur_l_avis(fiche, rang) else _motif_hors_avis(fiche))

    if statut in ("salarie", "dirigeant_assimile", "fonctionnaire"):
        if sp.salaire_brut_mensuel is not None and sp.salaire_brut_mensuel > 0:
            objet.poser(
                "revenu_brut_annuel", round(float(sp.salaire_brut_mensuel) * 12, 2),
                "salaire brut du bulletin sur douze mois",
            )
    elif statut in ("independant", "profession_liberale"):
        for valeur, detail in (
            (sp.revenu_tns_annuel, "revenu professionnel du bilan"),
            (sp.benefice_imposable_annuel, "bénéfice imposable du bilan"),
        ):
            if valeur is not None and valeur > 0:
                objet.poser("revenu_brut_annuel", round(float(valeur), 2), detail)
                break
        else:
            if "revenu_net_annuel" in objet.valeurs:
                v = objet.valeurs["revenu_net_annuel"]
                objet.poser(
                    "revenu_brut_annuel", v.valeur,
                    "revenu professionnel retenu pour le revenu cotisé (à corriger par "
                    "l'attestation de la caisse)",
                )
    if statut == "salarie":
        debut = R._date(sp.date_anciennete)
        if debut is not None:
            objet.poser(
                "anciennete_ans",
                max(jour.year - debut.year - ((jour.month, jour.day) < (debut.month, debut.day)), 0),
                f"ancienneté du bulletin (depuis le {R._date_fr(debut)})",
            )


def _sur_l_avis(fiche: FicheClient, rang: int) -> bool:
    """L'avis du dossier est celui du client : il décrit la seconde personne si elle est mariée ou
    pacsée avec lui, jamais un concubin."""
    return rang == 1 or R._imposition_commune(fiche)


def _motif_hors_avis(fiche: FicheClient) -> str:
    """Pourquoi le revenu du partenaire du client n'est pas repris."""
    if _situation_dite(fiche):
        return ("sans mariage ni Pacs, chacun a son avis d'imposition : le revenu du partenaire "
                "n'est pas repris, il se saisit")
    return "la fiche ne dit pas si le couple est marié ou pacsé : le revenu du partenaire n'est pas repris, il se saisit"


def _benefice_de_l_avis(fiche: FicheClient, rang: int) -> tuple[float, str] | None:
    """Les bénéfices professionnels de l'avis, quand cette personne est la seule indépendante ou
    libérale de cet avis : ils sont les siens."""
    pros = [
        r for r in (1, 2)
        if _sur_l_avis(fiche, r) and R._statut_canonique(R._situation_pro(fiche, r))
        in ("Travailleur non salarié (TNS)", "Profession libérale")
    ]
    montant = R._nombre(R._lire_ou_motif(fiche.revenus.bic_bnc_ba)[0])
    if pros != [rang] or montant is None or montant <= 0:
        return None
    attestation = R._attestation(fiche.revenus.bic_bnc_ba) or "avis d'imposition"
    return round(montant, 2), f"bénéfices professionnels de l'avis ({attestation})"


def _revenu_du_conjoint(fiche: FicheClient, autre: int, objet: Preremplissage) -> None:
    """Ce que gagne l'autre personne du couple : son activité et sa pension. Une part inconnue se dit :
    sans elle, le besoin de la famille serait surestimé."""
    champ = "revenu_net_conjoint"
    a = R._activite(fiche, autre, benefices_a_l_avis=False)
    parts = []
    if a.poste is not None and not a.inconnu and a.annuel > 0:
        if a.apres_impot:
            objet.taire(champ, "le bulletin du conjoint donne un net après impôt, sans dire combien : le net avant impôt se saisit")
            return
        parts.append((round(a.annuel, 2), a.detail))
    elif a.inconnu and (benefice := _benefice_de_l_avis(fiche, autre)):
        parts.append(benefice)
        a = R._Activite()
    if not _sur_l_avis(fiche, autre):
        # L'avis du client ne dit rien du concubin.
        if parts:
            objet.poser(champ, *parts[0])
        else:
            objet.taire(champ, _motif_hors_avis(fiche))
        return
    rev = fiche.revenus
    source = rev.pensions_personne_1 if autre == 1 else rev.pensions_personne_2
    lue, motif = R._lire_ou_motif(source)
    pension = R._nombre(lue)
    if a.inconnu or motif:
        objet.taire(champ, a.motif or motif)
        return
    if pension is not None and pension > 0:
        attestation = R._attestation(source)
        parts.append((round(pension, 2), "pensions de l'avis" + (f" ({attestation})" if attestation else "")))
    elif a.retraite:
        objet.taire(champ, "la pension du conjoint retraité n'est pas sur la fiche : elle se saisit")
        return
    if parts:
        objet.poser(champ, round(sum(m for m, _ in parts), 2), " ; ".join(d for _, d in parts if d))


def _assure(fiche: FicheClient, rang: int, couverture) -> bool | None:
    """La couverture est-elle sur la tête de cette personne ? None : on ne sait pas. Même
    lecture du nom que la quotité d'un crédit (`quotite_emprunteur.rangs_du_nom`)."""
    if not (couverture.assure_nom or "").strip():
        return None
    return rang in rangs_du_nom(fiche, couverture.assure_nom)


#: Un capital décès qu'une condition de plus déclenche : il ne s'ajoute pas au capital
#: toutes causes.
_DECES_CONDITIONNEL = ("accident", "supplement", "simultan", "ulterieur", "double effet", "triple effet")


def _contrats_de_la_personne(fiche: FicheClient, rang: int) -> list:
    """Les contrats de prévoyance retenus pour la personne : sur sa tête, ou sans assuré nommé quand
    elle est seule à la fiche ; jamais une ligne « à confirmer ».
    """
    seul = fiche.personne_2 is None
    retenus = []
    for c in fiche.couvertures:
        if (c.type or "") != "prevoyance" or c.statut == "a_confirmer":
            continue
        sur_lui = _assure(fiche, rang, c)
        if sur_lui is False or (sur_lui is None and not seul):
            continue
        retenus.append(c)
    return retenus


def _entier_ou_rien(v) -> int | None:
    n = R._nombre(v)
    return None if n is None else int(n)


def _contrats(fiche: FicheClient, rang: int, objet: Preremplissage) -> None:
    """Les garanties chiffrées des contrats de prévoyance sur la tête de la personne.

    PAR CONTRAT, PUIS PAR NIVEAU : un contrat individuel verse ses montants (capital, rentes,
    indemnités par jour, rentes d'invalidité par taux) ; un contrat COLLECTIF peut les exprimer
    en pourcentage du salaire brut (`taux_salaire_pct`, sur l'`assiette` de ses tranches) : le
    moteur les chiffre. Les rentes d'invalidité d'un contrat se lisent niveau par niveau (la
    garantie du niveau le plus élevé atteint), puis s'additionnent d'un contrat à l'autre."""
    from calculateurs_charlie.prevoyance import collectif as C

    capital = capital_coll = rente_conj = rente_educ = ij = ij_coll = rente_inv_coll = capital_inv = 0.0
    ij_coll_pct = capital_coll_pct = educ_coll_pct = conj_coll_pct = 0.0
    inv_coll_pct: dict[int, float] = {}
    inv_ind: dict[str, float] = {}
    franchise = franchise_accident = franchise_hosp = fin = None
    franchise_coll = fin_coll = None
    assiette = None
    sans_montant = 0
    vus = []
    for c in _contrats_de_la_personne(fiche, rang):
        collectif = (c.souscription or "") == "collective"
        chiffre = False
        # UN CAPITAL DÉCÈS PAR CONTRAT : « décès toutes causes », « décès par accident » et
        # « capital supplémentaire au décès du conjoint » ne s'additionnent pas ; le capital
        # versé quelle que soit la cause est le plus grand des capitaux décès qui ne dépendent
        # ni d'un accident ni d'un second décès.
        capitaux_deces: list[float] = []
        pct_deces: list[float] = []
        tiers: dict[str, float] = {}
        for g in c.garanties or []:
            if not isinstance(g, dict):
                continue
            if C.est_une_garantie_dependance(g):
                continue
            libelle = sans_diacritiques(str(g.get("libelle") or "")).lower().lower()
            cap = R._nombre(g.get("capital"))
            rente = R._nombre(g.get("rente_annuelle"))
            par_jour = R._nombre(g.get("indemnite_journaliere"))
            pct = R._nombre(g.get("taux_salaire_pct"))
            if pct is not None and pct <= 0:
                pct = None
            if pct and not assiette:
                assiette = C.normaliser_assiette(g.get("assiette"))
            invalidite = "invalidit" in libelle or "categorie" in libelle or "autonomie" in libelle or (
                "ptia" in libelle and not cap
            )
            if "education" in libelle and (rente or (pct and collectif)):
                rente_educ += rente or 0.0
                if pct and collectif:
                    educ_coll_pct += pct
                    assiette = assiette or C.normaliser_assiette(g.get("assiette"))
            elif "conjoint" in libelle and (rente or (pct and collectif)):
                rente_conj += rente or 0.0
                if pct and collectif:
                    conj_coll_pct += pct
                    assiette = assiette or C.normaliser_assiette(g.get("assiette"))
            elif invalidite and (rente or pct or cap):
                seuil = C.seuil_du_libelle(g.get("libelle"), g.get("seuil_invalidite")) or "100"
                if rente:
                    if collectif:
                        rente_inv_coll += rente
                    else:
                        tiers[seuil] = tiers.get(seuil, 0.0) + rente
                if pct and collectif:
                    categorie = {"33": 1, "66": 1, "100": 2, "ptia": 3}[seuil]
                    inv_coll_pct[categorie] = inv_coll_pct.get(categorie, 0.0) + pct
                if cap and not rente and not pct:
                    capital_inv += cap
            elif ("deces" in libelle or "ptia" in libelle) and (cap or pct):
                if not any(m in libelle for m in _DECES_CONDITIONNEL):
                    if cap:
                        capitaux_deces.append(cap)
                    if pct and collectif:
                        pct_deces.append(pct)
            elif any(m in libelle for m in ("incapacit", "arret", "indemnit")) and (rente or par_jour or pct):
                montant_jour = par_jour if par_jour else (rente / 365 if rente else 0.0)
                f = _entier_ou_rien(g.get("franchise_jours"))
                fin_g = _entier_ou_rien(g.get("fin_jour"))
                if collectif:
                    ij_coll += montant_jour
                    if pct:
                        ij_coll_pct += pct
                    franchise_coll = f if franchise_coll is None else franchise_coll
                    fin_coll = fin_g if fin_coll is None else fin_coll
                else:
                    ij += montant_jour
                    franchise = f if franchise is None else franchise
                    fin = fin_g if fin is None else fin
                    franchise_accident = franchise_accident if franchise_accident is not None else _entier_ou_rien(g.get("franchise_accident_jours"))
                    franchise_hosp = franchise_hosp if franchise_hosp is not None else _entier_ou_rien(g.get("franchise_hospitalisation_jours"))
            else:
                continue
            chiffre = True
        if capitaux_deces:
            if collectif:
                capital_coll += max(capitaux_deces)
            else:
                capital += max(capitaux_deces)
        if pct_deces:
            capital_coll_pct += max(pct_deces)
        for s, v in C.par_seuil(tiers).items():
            inv_ind[s] = inv_ind.get(s, 0.0) + v
        if chiffre:
            vus.append(c.assureur or "contrat de prévoyance")
        else:
            sans_montant += 1
    detail = "garanties des attestations de prévoyance" + (f" ({', '.join(vus)})" if vus else "")
    for champ, valeur in (
        ("capital_deces_contrats", capital),
        ("rente_conjoint_contrats", rente_conj),
        ("rente_education_contrats", rente_educ),
        ("rente_invalidite_33_contrats", inv_ind.get("33", 0.0)),
        ("rente_invalidite_66_contrats", inv_ind.get("66", 0.0)),
        ("rente_invalidite_contrats", inv_ind.get("100", 0.0)),
        ("rente_invalidite_ptia_contrats", inv_ind.get("ptia", 0.0) if inv_ind.get("ptia") != inv_ind.get("100") else 0.0),
        ("capital_invalidite_contrats", capital_inv),
        ("ij_contrats_jour", round(ij, 2)),
        ("capital_deces_collectifs", capital_coll),
        ("collectif_capital_deces_pct", capital_coll_pct),
        ("collectif_ij_pct", ij_coll_pct),
        ("ij_collectifs_jour", round(ij_coll, 2)),
        ("collectif_invalidite_cat1_pct", inv_coll_pct.get(1, 0.0)),
        ("collectif_invalidite_cat2_pct", inv_coll_pct.get(2, 0.0)),
        ("collectif_invalidite_cat3_pct", inv_coll_pct.get(3, 0.0)),
        ("rente_invalidite_collectifs", rente_inv_coll),
        ("collectif_rente_education_pct", educ_coll_pct),
        ("collectif_rente_conjoint_pct", conj_coll_pct),
    ):
        if valeur:
            objet.poser(champ, round(valeur, 2), detail)
    if ij:
        for champ, valeur in (
            ("franchise_contrats_jours", franchise), ("ij_contrats_fin_jour", fin),
            ("franchise_accident_contrats_jours", franchise_accident),
            ("franchise_hospitalisation_contrats_jours", franchise_hosp),
        ):
            if valeur is not None:
                objet.poser(champ, valeur, detail)
    if ij_coll or ij_coll_pct:
        for champ, valeur in (("collectif_ij_franchise_jours", franchise_coll), ("collectif_ij_fin_jour", fin_coll)):
            if valeur is not None:
                objet.poser(champ, valeur, detail)
    if assiette and (capital_coll_pct or ij_coll_pct or inv_coll_pct or educ_coll_pct or conj_coll_pct):
        objet.poser("collectif_assiette", assiette, detail)
    sp = R._situation_pro(fiche, rang)
    if sp is not None and (sp.prevoyance_mutuelle_mensuelle or 0) > 0 and not any(
        (c.souscription or "") == "collective" for c in fiche.couvertures
    ):
        sans_montant += 1
        objet.poser(
            "contrats_sans_montant", sans_montant,
            "dont la prévoyance d'entreprise que le bulletin révèle, sans ses garanties",
        )
    elif sans_montant:
        objet.poser("contrats_sans_montant", sans_montant, "attestations sans montant de garantie")


def _besoins_et_maintien(fiche: FicheClient, rang: int, objet: Preremplissage) -> None:
    """Le maintien de salaire conventionnel et les besoins saisis sur la fiche : ils prennent la
    place de ceux du calcul.
    """
    sp = R._situation_pro(fiche, rang)
    if sp is None:
        return
    for champ, cle in (
        ("maintien_salaire_jours", "maintien_salaire_jours"),
        ("besoin_arret_mensuel", "besoin_prevoyance_arret_mensuel"),
        ("besoin_invalidite_annuel", "besoin_prevoyance_invalidite_annuel"),
        ("besoin_deces_capital", "besoin_prevoyance_deces_capital"),
        ("besoin_deces_revenu_annuel", "besoin_prevoyance_deces_revenu_annuel"),
    ):
        v = R._nombre(getattr(sp, cle, None))
        if v is not None and v > 0:
            objet.poser(champ, int(v) if champ == "maintien_salaire_jours" else round(v, 2), "fixé sur la fiche")


def noms_des_contrats(fiche: FicheClient, rang: int) -> dict[str, list[str]]:
    """Les contrats de la personne, par souscription."""
    noms: dict[str, list[str]] = {"collectifs": [], "individuels": []}
    for c in _contrats_de_la_personne(fiche, rang):
        cle = "collectifs" if (c.souscription or "") == "collective" else "individuels"
        nom = (c.assureur or "").strip()
        if nom and nom not in noms[cle]:
            noms[cle].append(nom)
    return noms


def _credits(fiche: FicheClient, rang: int, objet: Preremplissage, jour: date) -> None:
    total, couvert, inconnus = 0.0, 0.0, 0
    for c in fiche.passif:
        if c.statut == "a_confirmer":
            continue
        valeur, _ = R.capital_du_jour(c, jour)
        if valeur is None or valeur <= 0:
            continue
        total += valeur
        quotite = c.quotite_assuree_pct_1 if rang == 1 else c.quotite_assuree_pct_2
        if quotite is None:
            inconnus += 1
        else:
            couvert += valeur * min(max(float(quotite), 0.0), 100.0) / 100
    if total <= 0:
        return
    objet.poser("capital_restant_du", round(total, 2), f"crédits de la fiche, capital restant dû au {R._date_fr(jour)}")
    if inconnus:
        objet.taire(
            "capital_assure_deces",
            f"quotité de l'assurance emprunteur non connue sur {inconnus} crédit"
            f"{'s' if inconnus > 1 else ''} : le diagnostic donne une fourchette",
        )
    else:
        objet.poser("capital_assure_deces", round(couvert, 2), "quotités assurées des crédits de la fiche")


def _assurance_vie(fiche: FicheClient, rang: int, objet: Preremplissage) -> None:
    cle = "personne_1" if rang == 1 else "personne_2"
    total = sum(
        float(a.valeur)
        for a in fiche.patrimoine_financier
        if (a.type or "") == "assurance_vie" and a.titulaire == cle and a.valeur
    )
    if total > 0:
        objet.poser("assurance_vie", round(total, 2), "contrats d'assurance-vie de la personne")


def valeurs_de_la_personne(fiche: FicheClient, rang: int, jour: date) -> Preremplissage:
    """Tout ce que la fiche dit d'UNE personne pour son diagnostic."""
    objet = Preremplissage()
    p = _personne(fiche, rang)
    try:
        naissance = R._date(R._lire(p.date_naissance)) if p is not None else None
    except R._EnConflit:
        naissance = None
    if naissance is not None:
        objet.poser("annee_naissance", naissance.year, f"date de naissance ({R._date_fr(naissance)})")
    statut = _statut(fiche, rang, objet)
    if statut == "profession_liberale":
        sp = R._situation_pro(fiche, rang)
        caisse, origine = caisse_de_la_situation(fiche, sp, rang)
        if caisse:
            objet.poser("caisse_liberale", caisse, origine)
        else:
            objet.taire("caisse_liberale", "la caisse de la profession ne se lit pas à son libellé : à choisir")
    if statut == "fonctionnaire":
        sp = R._situation_pro(fiche, rang)
        employeur = sp.employeur.valeur if sp is not None else None
        fonction = _fonction_publique(employeur)
        if fonction:
            objet.poser("fonction_publique", fonction, f"employeur ({employeur})")
        else:
            objet.taire(
                "fonction_publique",
                "la fonction publique (État, territoriale, hospitalière) ne se lit pas au "
                "libellé de l'employeur : à choisir",
            )
    _revenus(fiche, rang, statut, objet, jour)
    _retraite_acquise(fiche, rang, statut, objet, jour)

    couple = _en_couple(fiche)
    situation = _situation_couple(fiche)
    if not couple and situation is None and _situation_dite(fiche):
        situation = "seul"
    if situation is not None:
        objet.poser("situation_couple", situation, "situation familiale de la fiche")
    elif couple:
        objet.taire("situation_couple", "en couple, sans que la fiche dise s'il s'agit d'un mariage, d'un Pacs ou d'une union libre")
    if couple and fiche.personne_2 is not None:
        autre = 2 if rang == 1 else 1
        q = _personne(fiche, autre)
        try:
            n2 = R._date(R._lire(q.date_naissance)) if q is not None else None
        except R._EnConflit:
            n2 = None
        if n2 is not None:
            objet.poser("annee_naissance_conjoint", n2.year, f"date de naissance du conjoint ({R._date_fr(n2)})")
        if R._situation_pro(fiche, autre) is not None:
            _revenu_du_conjoint(fiche, autre, objet)

    enfants, moins_14, plus_jeune, attest, aine = _enfants(fiche, jour)
    if enfants:
        objet.poser("enfants_a_charge", enfants, attest)
        if moins_14 is not None:
            objet.poser("enfants_moins_de_14_ans", moins_14, "âges des enfants")
        if plus_jeune is not None:
            objet.poser("age_plus_jeune_enfant", plus_jeune, "âge du plus jeune enfant")
        else:
            objet.taire("age_plus_jeune_enfant", "âge d'un enfant non connu")
        if aine is not None and enfants > 1:
            objet.poser("age_aine_enfant", aine, "âge de l'aîné des enfants")

    _credits(fiche, rang, objet, jour)
    _contrats(fiche, rang, objet)
    _besoins_et_maintien(fiche, rang, objet)
    _assurance_vie(fiche, rang, objet)

    try:
        rfr = R._nombre(R._lire(fiche.revenus.revenu_fiscal_reference))
        parts = R._nombre(R._lire(fiche.revenus.nombre_parts))
        if not _sur_l_avis(fiche, rang):
            for champ, lu in (("revenu_fiscal_reference", rfr), ("nombre_parts", parts)):
                if lu is not None:
                    objet.taire(champ, "l'avis du dossier n'est pas celui de cette personne")
            rfr = parts = None
    except R._EnConflit:
        rfr = parts = None
    if rfr is not None and rfr >= 0:
        objet.poser("revenu_fiscal_reference", rfr, R._attestation(fiche.revenus.revenu_fiscal_reference) or "avis d'imposition")
    if parts:
        objet.poser("nombre_parts", parts, R._attestation(fiche.revenus.nombre_parts) or "avis d'imposition")
    domicile, _motif = R._domicile(fiche)
    if domicile is not None:
        objet.poser("domicile", domicile[0], domicile[1])
    return objet


def personnes_du_foyer(fiche: FicheClient) -> list[int]:
    """Les rangs des personnes dont la prévoyance se diagnostique : le titulaire, et la
    seconde personne quand elle est son conjoint."""
    rangs = [1]
    if fiche.personne_2 is not None and _en_couple(fiche):
        rangs.append(2)
    return rangs


def preremplir_prevoyance(fiche: FicheClient, p: Preremplissage, jour: date) -> None:
    """Pose le diagnostic de la personne seule, ou propose chaque personne du couple."""
    rangs = personnes_du_foyer(fiche)
    objets = [(rang, valeurs_de_la_personne(fiche, rang, jour)) for rang in rangs]
    if len(objets) == 1:
        seul = objets[0][1]
        p.valeurs.update(seul.valeurs)
        p.non_repris.update(seul.non_repris)
        return
    p.objet_libelle = "Personne assurée"
    for rang, o in objets:
        qui = _nom(fiche, rang) or ("Titulaire" if rang == 1 else "Conjoint")
        p.objets.append(
            ObjetCalcul(
                libelle=f"{qui} ({'titulaire' if rang == 1 else 'conjoint'})",
                valeurs=o.valeurs,
                non_repris=o.non_repris,
            )
        )


def valeurs_brutes(objet: Preremplissage) -> dict:
    """Les valeurs nues, telles que le formulaire les enverrait."""
    return {k: v.valeur for k, v in objet.valeurs.items()}


def _mois_jusqu_a(jour: date, fin: date) -> int:
    """Les mois du `jour` à `fin`, un mois entamé compté : au 15/01/2027, 3."""
    mois = (fin.year - jour.year) * 12 + fin.month - jour.month
    return max(mois + (1 if fin.day > jour.day else 0), 0)


def _invalidite_jusqu_a_l_age_legal(donnees: dict, personne, jour: date) -> None:
    """L'INVALIDITÉ S'ARRÊTE À L'ÂGE LÉGAL, AU MOIS PRÈS. Règle vérifiée le 2026-10-21 sur
    service-public.gouv.fr, fiche F672 « Pension d'invalidité » : la pension cesse à l'âge légal
    de départ à la retraite, la retraite pour inaptitude la remplace ; elle ne s'ouvre qu'avant
    cet âge (le cumul jusqu'à 67 ans ne vaut que pour une pension déjà servie). Passé l'âge
    légal, aucune rente d'invalidité n'est chiffrée (`invalidite_apres_age_legal`) ; avant, la
    durée se compte en mois jusqu'au jour de l'âge légal de la génération
    (`obligatoire.date_de_l_age_legal`)."""
    from calculateurs_charlie.prevoyance.obligatoire import date_de_l_age_legal

    if not donnees.get("invalidite") or personne is None:
        return
    try:
        naissance = R._date(R._lire(personne.date_naissance))
    except R._EnConflit:
        return
    if naissance is None:
        return
    fin = date_de_l_age_legal(naissance)
    if jour >= fin:
        donnees["invalidite"] = None
        donnees["invalidite_apres_age_legal"] = True
        return
    donnees["invalidite"]["mois"] = _mois_jusqu_a(jour, fin)


def prevoyance_du_foyer(fiche: FicheClient, jour: date) -> list[dict]:
    """Le diagnostic de chaque personne du foyer, en données nues : mêmes valeurs préremplies, même
    moteur.

    Une personne dont le statut ne se lit pas sur la fiche n'est pas diagnostiquée. Ce qui manque
    à chacune est rendu sous `manques`.
    """
    from calculateurs_charlie.boite_a_outils.presentation_prevoyance import (
        diagnostiquer_depuis_le_formulaire,
        en_donnees,
    )

    sortie = []
    for rang in personnes_du_foyer(fiche):
        objet = valeurs_de_la_personne(fiche, rang, jour)
        if "statut" not in objet.valeurs:
            # Aucun droit ne se chiffre sur un régime inconnu : le constat est rendu sans chiffre.
            sp = R._situation_pro(fiche, rang)
            if R._statut_canonique(sp) == "Chef d'entreprise":
                p = _personne(fiche, rang)
                sortie.append({
                    "rang": rang,
                    "nom": _nom(fiche, rang),
                    "prenom": ((p.prenoms.valeur or "").split(" ")[0] if p is not None and p.prenoms.valeur else None),
                    "civilite": p.civilite.valeur if p is not None else None,
                    "regime_a_etablir": True,
                    "manques": ["le régime social du dirigeant (assimilé salarié ou non salarié)"],
                })
            continue
        r = diagnostiquer_depuis_le_formulaire(valeurs_brutes(objet), jour)
        if r is None:
            continue
        p = _personne(fiche, rang)
        donnees = en_donnees(r)
        donnees["deces"]["capitaux_par_beneficiaire"] = capitaux_par_beneficiaire(
            fiche, rang, jour, donnees["deces"]["capitaux"], valeurs_brutes(objet),
        )
        _invalidite_jusqu_a_l_age_legal(donnees, p, jour)
        sortie.append(
            {
                "rang": rang,
                "nom": _nom(fiche, rang),
                "prenom": ((p.prenoms.valeur or "").split(" ")[0] if p is not None and p.prenoms.valeur else None),
                "civilite": p.civilite.valeur if p is not None else None,
                "contrats_noms": noms_des_contrats(fiche, rang),
                **donnees,
            }
        )
    return sortie


# --- LES CAPITAUX DÉCÈS PAR BÉNÉFICIAIRE ---
#
# Chaque capital versé au décès d'une personne se range par bénéficiaire, avec son régime fiscal,
# lu à son texte :
# - capital décès de la sécurité sociale : versé en priorité aux personnes à la charge effective,
#   totale et permanente de l'assuré, à défaut au conjoint ou au partenaire de Pacs, puis aux
#   descendants (art. L361-4 du code de la sécurité sociale) ; une prestation, hors succession et
#   non imposable (service-public F3005) : retenu au conjoint ou partenaire, sinon aux enfants ;
# - capital décès d'une caisse libérale : prestation statutaire, versée au conjoint (majorée pour
#   lui, « au conjoint » dans son libellé), à défaut aux enfants ; hors succession, hors du champ
#   de l'art. 990 I (un régime obligatoire n'est pas un contrat d'assurance) ;
# - capital décès de la fonction publique : un tiers au conjoint ou partenaire, deux tiers aux
#   enfants ; tout à l'un faute de l'autre (art. D712-20 du code de la sécurité sociale ;
#   service-public F1544) ; hors succession, non imposable ;
# - contrats de prévoyance, individuels ou collectifs : hors succession (art. L132-12 du code des
#   assurances), au bénéficiaire de la clause (« conjoint, à défaut les enfants » quand elle ne se
#   lit pas, la clause type des contrats) ; prélèvement de l'art. 990 I assis, pour un contrat
#   temporaire décès non rachetable, sur la seule prime de la dernière année (CGI art. 990 I, I ;
#   BOFiP BOI-TCAS-AUT-60) ; conjoint et partenaire exonérés (CGI art. 796-0 bis et 796-0 ter,
#   auxquels l'art. 990 I renvoie) ;
# - PER assurantiel : hors succession, au bénéficiaire de la clause ; art. 990 I si l'assuré meurt
#   avant 70 ans, art. 757 B après (CGI art. 990 I, I, PER de l'art. L224-1 du code monétaire et
#   financier, loi n° 2019-486) ; conjoint et partenaire exonérés. Un PER bancaire (compte-titres)
#   entre, lui, à la succession : la fiche ne les distingue pas, le PER est retenu assurantiel (la
#   quasi-totalité des plans), et c'est dit. Les montants sont BRUTS : le prélèvement de l'art.
#   990 I se calcule par bénéficiaire, tous contrats confondus (abattement de 152 500 €), avec
#   l'assurance-vie, par la transmission.


def _lie(fiche: FicheClient) -> bool:
    return _situation_couple(fiche) in ("marie", "pacse")


def _a_des_enfants(fiche: FicheClient, jour: date) -> bool:
    return bool(fiche.situation_familiale.enfants) or bool(_enfants(fiche, jour)[0])


def _qui_selon_la_clause(texte: str | None, lie: bool, enfants: bool) -> tuple[str, str]:
    """(bénéficiaire, ce qui le désigne) d'une clause : « conjoint » ou « enfants »."""
    t = sans_diacritiques(texte or "").lower().lower()
    conjoint = any(m in t for m in ("conjoint", "epoux", "epouse", "partenaire", "pacs"))
    if t and not conjoint and "enfant" in t:
        return "enfants", "clause"
    if t and conjoint:
        return ("conjoint", "clause") if lie else ("enfants", "clause, à défaut de conjoint")
    if lie:
        return "conjoint", "clause type (conjoint, à défaut les enfants)"
    return "enfants", "clause type (conjoint, à défaut les enfants)"


def capitaux_par_beneficiaire(fiche: FicheClient, rang: int, jour: date, capitaux: list[dict], valeurs: dict) -> list[dict]:
    """Les capitaux décès versés au décès de la personne `rang`, par bénéficiaire :
    [{source, libelle, montant, beneficiaire (« conjoint » | « enfants »), designation,
    hors_succession, fiscalite, texte}]. Les montants des régimes et des contrats sont
    ceux du diagnostic (`capitaux`), rangés ; ceux des PER, la valeur du plan."""
    from calculateurs_charlie.prevoyance import collectif as C

    lie, enfants = _lie(fiche), _a_des_enfants(fiche, jour)
    sortie: list[dict] = []

    def poser(source, libelle, montant, beneficiaire, designation, fiscalite, texte, hors=True):
        if montant and montant > 0:
            sortie.append({
                "source": source, "libelle": libelle, "montant": round(float(montant), 2),
                "beneficiaire": beneficiaire, "designation": designation,
                "hors_succession": hors, "fiscalite": fiscalite, "texte": texte,
            })

    contrats = _contrats_de_la_personne(fiche, rang)
    brut = valeurs.get("revenu_brut_annuel")
    annee = jour.year
    for c in capitaux:
        libelle, montant = c.get("libelle") or "", float(c.get("montant") or 0)
        if "collectif" in libelle or "contrats" in libelle:
            continue  # contrat par contrat, plus bas
        if "fonction publique" in libelle:
            if lie and enfants:
                poser("regime", libelle, montant / 3, "conjoint", "un tiers au conjoint", "exonere", "art. D712-20 CSS")
                poser("regime", libelle, montant * 2 / 3, "enfants", "deux tiers aux enfants", "exonere", "art. D712-20 CSS")
            else:
                poser("regime", libelle, montant, "conjoint" if lie else "enfants", "faute d'autre bénéficiaire",
                      "exonere", "art. D712-20 CSS")
        elif "sécurité sociale" in libelle:
            poser("regime", libelle, montant, "conjoint" if lie else "enfants",
                  "conjoint ou partenaire" if lie else "descendants", "exonere", "art. L361-4 CSS")
        else:
            poser("regime", libelle, montant, "conjoint" if lie else "enfants",
                  "prestation de la caisse au conjoint" if lie else "prestation de la caisse aux enfants",
                  "exonere", "statuts de la caisse ; hors du champ de l'art. 990 I CGI")
    # Contrat par contrat : le plus grand capital toutes causes de chacun (la règle de
    # `_contrats`), et le pourcentage du salaire d'un contrat collectif.
    for c in contrats:
        collectif = (c.souscription or "") == "collective"
        caps, pcts = [], []
        for g in c.garanties or []:
            if not isinstance(g, dict):
                continue
            lib = sans_diacritiques(str(g.get("libelle") or "")).lower().lower()
            if ("deces" in lib or "ptia" in lib) and not any(m in lib for m in _DECES_CONDITIONNEL) and not (
                "invalidit" in lib or "categorie" in lib or "education" in lib or "conjoint" in lib
            ):
                if R._nombre(g.get("capital")):
                    caps.append(R._nombre(g.get("capital")))
                if collectif and R._nombre(g.get("taux_salaire_pct")):
                    base = C.assiette(brut, C.normaliser_assiette(g.get("assiette")), annee)
                    if base is not None:
                        pcts.append(base * R._nombre(g.get("taux_salaire_pct")) / 100)
        montant = (max(caps) if caps else 0.0) + (max(pcts) if pcts else 0.0)
        qui, designation = _qui_selon_la_clause(c.beneficiaires, lie, enfants)
        poser("collectif" if collectif else "individuel", c.assureur or "Contrat de prévoyance", montant, qui,
              designation, "990I_prime_derniere_annee", "art. L132-12 C. assur. ; art. 990 I CGI")
    # Les PER de la personne.
    cle = "personne_1" if rang == 1 else "personne_2"
    naissance = valeurs.get("annee_naissance")
    for a in fiche.patrimoine_financier:
        if (a.type or "") != "per" or a.titulaire != cle or a.statut == "a_confirmer" or not a.valeur:
            continue
        qui, designation = _qui_selon_la_clause(a.clause_beneficiaire or a.beneficiaires, lie, enfants)
        regime = "990I" if naissance is None or jour.year - int(naissance) < 70 else "757B"
        poser("per", a.intitule or a.etablissement or "PER", a.valeur, qui, designation, regime,
              "art. 990 I et 757 B CGI (PER assurantiel retenu)")
    return sortie
