"""La hiérarchie des sources : une pièce prime un écrit, qui prime une parole."""

from calculateurs_charlie.schemas.commun import Source, vient_du_crm

GARDER = "garder"
REMPLACER = "remplacer"


RANG_DEDUIT = 0
RANG_ORAL = 1
RANG_ECRIT = 2
RANG_PIECE = 3
_RANGS = {"oral": RANG_ORAL, "ecrit": RANG_ECRIT, "piece": RANG_PIECE}

RANG_DEFAUT = -1
RANG_TENU = 9

PRIORITE_A_DATE_EGALE = {
    "saisie": 0, "releve": 1, "estimation": 1, "valeur_courante": 2, "crm": 3, "flux": 4, "acquisition": 5,
}
PRIORITE_INCONNUE = 9


def priorite_a_date_egale(source: str | None) -> int:
    """Le rang d'un point daté face à un autre de la même date."""
    return PRIORITE_A_DATE_EGALE.get(source or "", PRIORITE_INCONNUE)

ORIGINES_TENUES = frozenset({"client", "conseiller", "questionnaire", "reprise"})

_AMORCES_DE_PREUVE = (
    ("D'après les pièces", RANG_PIECE),
    ("D'après le rendez-vous", RANG_ORAL),
    ("D'après la relation avec le cabinet", RANG_ECRIT),
    ("D'après le CRM", RANG_ECRIT),
    ("D'après le dossier", RANG_ECRIT),
    ("D'après la fiche", RANG_DEDUIT),
    ("Déduit", RANG_DEDUIT),
)


def rang_de_la_preuve(preuve: str | None, valeur=None) -> int:
    """Le rang d'une réponse du questionnaire d'après sa preuve."""
    if not preuve:
        vide = valeur is None or valeur == "" or valeur == [] or valeur == {}
        return RANG_DEFAUT if vide else RANG_TENU
    for amorce, rang in _AMORCES_DE_PREUVE:
        if preuve.startswith(amorce):
            return rang
    return RANG_ECRIT


def rang_de(valeur) -> int:
    """Le rang d'une valeur de la fiche."""
    if valeur is None:
        return RANG_DEFAUT
    if isinstance(valeur, Source):
        return rang_de_la_source(valeur)
    if isinstance(valeur, str):
        return rang_de_la_preuve(valeur, valeur)
    if hasattr(valeur, "saisi") and hasattr(valeur, "valeurs_en_conflit"):
        return RANG_TENU if valeur.saisi else RANG_PIECE
    if hasattr(valeur, "niveau_preuve") and hasattr(valeur, "origine"):
        origine = (valeur.origine or "").strip().lower()
        if origine in ORIGINES_TENUES:
            return RANG_TENU
        if origine.startswith("rendez"):
            return RANG_ORAL
        return RANG_ECRIT if origine else RANG_TENU
    statut = getattr(valeur, "statut", None)
    if statut in ("corrige", "valide"):
        return RANG_TENU
    if statut == "defaut":
        return RANG_DEFAUT
    if statut == "manquant" and getattr(valeur, "valeur", None) is None:
        return RANG_DEFAUT
    return rang_de_la_source(getattr(valeur, "source", None))


def tenue(valeur) -> bool:
    """La valeur a-t-elle été donnée ou saisie par une personne ?"""
    return rang_de(valeur) == RANG_TENU

TYPES_PIECE_OBLIGATOIRES = frozenset({
    "piece_identite", "justificatif_domicile", "avis_imposition", "rib",
})

TYPES_PIECE_ECRITS = frozenset({"recueil_kyc_rempli"})

ECART_NET_JOURS = 31

SIGNALER = "signaler"
REMPLACER_ET_SIGNALER = "remplacer_et_signaler"


def rang_de_la_source(source: Source | None) -> int:
    """Le rang d'une source : pièce, écrit ou oral."""
    if source is None:
        return RANG_PIECE
    if source.rang:
        return _RANGS[source.rang]
    if source.document_id == "conversation":
        return RANG_ORAL
    if source.document_id == "derivation":
        return RANG_DEDUIT
    from calculateurs_charlie.schemas.commun import SOURCES_SANS_PIECE

    if source.document_id in SOURCES_SANS_PIECE:
        return RANG_ECRIT
    if (source.type_piece or "") in TYPES_PIECE_ECRITS:
        return RANG_ECRIT
    return RANG_PIECE


def date_de_la_source(source: Source | None) -> str | None:
    """Ce que la source dit de son actualité (AAAA-MM-JJ), quel que soit son rang."""
    if source is None:
        return None
    return source.date_piece or source.date_ecrit or source.date_rendez_vous


def nettement_plus_recente(recente: str | None, ancienne: str | None) -> bool:
    """`recente` est-elle postérieure à `ancienne` de plus d'un mois ?"""
    from datetime import date

    try:
        a = date.fromisoformat((recente or "")[:10])
        b = date.fromisoformat((ancienne or "")[:10])
    except ValueError:
        return False
    return (a - b).days > ECART_NET_JOURS


def _presumee_ancienne(source: Source | None) -> bool:
    """Une source sans date est présumée ancienne."""
    return vient_du_crm(source) and not source.date_ecrit


def piece_obligatoire(source: Source | None) -> bool:
    """La source est-elle une pièce obligatoire (`TYPES_PIECE_OBLIGATOIRES`) ?"""
    return source is not None and (source.type_piece or "") in TYPES_PIECE_OBLIGATOIRES


def meme_source(a: Source | None, b: Source | None) -> bool:
    """Deux valeurs viennent-elles de la même source ?"""
    if a is None or b is None or a.document_id != b.document_id:
        return False
    if a.document_id == "conversation":
        return a.rendez_vous_id == b.rendez_vous_id
    return True


def _plus_forte_arrive(vivant: bool, date_en_place: str | None, date_nouvelle: str | None) -> str:
    """Une source plus forte remplace, sauf champ variable et valeur en place nettement plus récente.
    """
    if vivant and nettement_plus_recente(date_en_place, date_nouvelle):
        return REMPLACER_ET_SIGNALER
    return REMPLACER


def _plus_faible_arrive(vivant: bool, date_en_place: str | None, date_nouvelle: str | None) -> str:
    """Une source plus faible se range, sauf champ variable et valeur nouvelle nettement plus
    récente.
    """
    if vivant and nettement_plus_recente(date_nouvelle, date_en_place):
        return SIGNALER
    return GARDER


def _piece_identifiee(source: Source | None) -> bool:
    """La valeur en place vient-elle d'une pièce identifiée ?"""
    return source is not None and bool(source.document_id or source.type_piece) and not vient_du_crm(source)


def decider(
    en_place: Source | None,
    nouvelle: Source,
    *,
    vivant: bool = True,
    conseiller: bool = False,
    arbitre=None,
    coordonnee: bool = False,
) -> str:
    """Ce qu'une valeur qui arrive fait à celle qui est retenue."""
    if conseiller:
        return SIGNALER if rang_de_la_source(nouvelle) == RANG_PIECE else GARDER
    if meme_source(en_place, nouvelle):
        return REMPLACER
    rang_en_place, rang_nouveau = rang_de_la_source(en_place), rang_de_la_source(nouvelle)
    date_en_place, date_nouvelle = date_de_la_source(en_place), date_de_la_source(nouvelle)
    if (coordonnee and rang_en_place == RANG_PIECE and rang_nouveau == RANG_ECRIT and vient_du_crm(nouvelle)
            and _piece_identifiee(en_place)):
        return REMPLACER_ET_SIGNALER
    if coordonnee and rang_nouveau == RANG_PIECE and vient_du_crm(en_place):
        return SIGNALER
    if rang_nouveau > rang_en_place:
        return _plus_forte_arrive(vivant, date_en_place, date_nouvelle)
    if rang_nouveau < rang_en_place:
        if vivant and date_nouvelle and date_en_place is None and _presumee_ancienne(en_place):
            return SIGNALER
        return _plus_faible_arrive(vivant, date_en_place, date_nouvelle)
    if rang_nouveau == RANG_PIECE and arbitre is not None:
        verdict = arbitre(en_place, nouvelle)
        if verdict is not None:
            return verdict
    if rang_nouveau == RANG_PIECE and piece_obligatoire(nouvelle) != piece_obligatoire(en_place):
        if piece_obligatoire(nouvelle):
            return _plus_forte_arrive(vivant, date_en_place, date_nouvelle)
        return _plus_faible_arrive(vivant, date_en_place, date_nouvelle)
    if date_en_place and date_nouvelle and date_nouvelle > date_en_place:
        return REMPLACER_ET_SIGNALER
    return SIGNALER


CHAMPS_IMPORTANTS: frozenset[tuple[str, str]] = frozenset({
    ("personne", "nom_naissance"),
    ("personne", "nom_usage"),
    ("personne", "prenoms"),
    ("personne", "date_naissance"),
    ("personne", "nationalite"),
    ("personne", "adresse"),
    ("personne", "code_postal"),
    ("personne", "ville"),
    ("personne", "email"),
    ("personne", "telephone"),
    ("situation_familiale", "situation_matrimoniale"),
    ("situation_familiale", "regime_matrimonial"),
    ("situation_familiale", "nombre_enfants"),
    ("situation_familiale", "personnes_a_charge"),
    ("situation_professionnelle", "profession"),
    ("situation_professionnelle", "statut"),
    ("situation_professionnelle", "employeur"),
    ("lcbft", "us_person"),
    ("lcbft", "personne_politiquement_exposee"),
    ("lcbft", "residences_fiscales"),
})


BLOCS_IMPORTANTS: frozenset[str] = frozenset({"revenus"})


def champ_important(chemin: str) -> bool:
    """Ce champ mérite-t-il d'être signalé quand une source plus faible le contredit ?"""
    morceaux = chemin.split(".")
    if len(morceaux) != 2:
        return False
    bloc, attribut = morceaux
    for prefixe in ("personne", "situation_professionnelle"):
        if bloc.startswith(prefixe + "_") and bloc[len(prefixe) + 1:].isdigit():
            bloc = prefixe
    return bloc in BLOCS_IMPORTANTS or (bloc, attribut) in CHAMPS_IMPORTANTS


_BLOCS_A_CHAMPS = (
    "personne_1", "personne_2", "situation_familiale", "situation_professionnelle_1",
    "situation_professionnelle_2", "revenus", "lcbft",
)


def solder_hors_champs_importants(fiche) -> None:
    """Hors de `CHAMPS_IMPORTANTS`, aucune contradiction n'est signalée."""
    from calculateurs_charlie.schemas.commun import ChampExtrait, ValeurEcartee
    from calculateurs_charlie.texte.formats_fr import date_fr
    from calculateurs_charlie.texte.normalisation import meme_valeur

    solder_les_fausses_contradictions(fiche)

    def ranger(champ, valeur, origine, source, citation) -> None:
        if valeur is None or meme_valeur(champ.valeur, valeur):
            return
        if any(meme_valeur(e.valeur, valeur) for e in champ.valeurs_ecartees):
            return
        champ.valeurs_ecartees.append(
            ValeurEcartee(valeur=valeur, origine=origine, source=source, citation=citation)
        )

    for nom_bloc in _BLOCS_A_CHAMPS:
        bloc = getattr(fiche, nom_bloc, None)
        if bloc is None:
            continue
        for attribut in type(bloc).model_fields:
            champ = getattr(bloc, attribut)
            if not isinstance(champ, ChampExtrait) or champ.valeur is None:
                continue
            if champ_important(f"{nom_bloc}.{attribut}"):
                continue
            if champ.valeurs_en_conflit or champ.sources_en_conflit:
                concurrentes = champ.sources_en_conflit or [
                    ValeurEcartee(valeur=v) for v in champ.valeurs_en_conflit
                ]
                for c in concurrentes:
                    ranger(champ, c.valeur, c.origine, c.source, c.citation)
                champ.valeurs_en_conflit = []
                champ.sources_en_conflit = []
            if champ.statut == "conflit":
                champ.statut = "extrait"
            if champ.valeur_orale is not None:
                source = champ.source_orale
                jour = date_fr(source.date_rendez_vous) if source and source.date_rendez_vous else ""
                origine = f"rendez-vous du {jour}" if jour and jour != "-" else "rendez-vous"
                ranger(champ, champ.valeur_orale, origine, source, champ.citation_orale)
                champ.valeur_orale = champ.citation_orale = champ.source_orale = None


_CONSEILLER = ("valide", "corrige")


def _parole(source) -> bool:
    return source is not None and rang_de_la_source(source) == RANG_ORAL


def _tenue_ecrite(champ) -> bool:
    """La valeur tenue est-elle écrite ?"""
    return champ.statut in _CONSEILLER or rang_de_la_source(champ.source) > RANG_ORAL


def _origine_de(source) -> str | None:
    """Ce que la valeur adoptée dit de sa provenance."""
    from calculateurs_charlie.texte.formats_fr import date_fr

    if source is None:
        return None
    if source.document_id == "conversation":
        jour = date_fr(source.date_rendez_vous) if source.date_rendez_vous else ""
        return f"rendez-vous du {jour}" if jour and jour != "-" else "rendez-vous"
    return None


def _ranger_a_cote(champ, valeur, origine, source, citation) -> None:
    from calculateurs_charlie.schemas.commun import ValeurEcartee
    from calculateurs_charlie.texte.fausses_contradictions import meme_ecriture

    if valeur is None or meme_ecriture(champ.valeur, valeur):
        return
    if any(meme_ecriture(e.valeur, valeur) for e in champ.valeurs_ecartees):
        return
    champ.valeurs_ecartees.append(
        ValeurEcartee(valeur=valeur, origine=origine, source=source, citation=citation)
    )


def _adopter(champ, valeur, source, origine, citation) -> None:
    """La valeur plus complète devient celle du champ ; l'ancienne se range à côté."""
    from calculateurs_charlie.schemas.commun import Preuve

    ancienne = (champ.valeur, (champ.preuve.origine if champ.preuve else None), champ.source, champ.citation)
    champ.valeur, champ.source, champ.citation, champ.certitude = valeur, source, citation, None
    champ.preuve = Preuve(origine=origine, citation=citation) if origine else None
    champ.statut = "extrait"
    _ranger_a_cote(champ, *ancienne)


def _voie_comparable(chemin: str, bloc, valeur):
    """La voie comparable d'une adresse, si sa commune est la même."""
    if not chemin.endswith(".adresse") or not isinstance(valeur, str):
        return valeur
    from calculateurs_charlie.texte.fausses_contradictions import villes_equivalentes
    from calculateurs_charlie.texte.normalisation_kyc import ranger_adresse

    voie, code_postal, ville = ranger_adresse(valeur, None, None)
    tenu_cp = getattr(getattr(bloc, "code_postal", None), "valeur", None)
    tenue_ville = getattr(getattr(bloc, "ville", None), "valeur", None)
    if code_postal and tenu_cp and code_postal != tenu_cp:
        return None
    if ville and tenue_ville and not villes_equivalentes(ville, tenue_ville):
        from calculateurs_charlie.texte.normalisation import meme_valeur

        if not meme_valeur(ville, tenue_ville):
            return None
    return voie or valeur


def solder_un_champ(chemin: str, champ, bloc=None) -> None:
    """Retire d'un champ ce qui ne le contredit pas."""
    from calculateurs_charlie.schemas.commun import ValeurEcartee
    from calculateurs_charlie.texte.fausses_contradictions import (
        ADRESSE,
        VILLE,
        ecrits_compatibles,
        la_parole_peut_preciser,
        nature_du_champ,
        parole_compatible,
        sans_valeur,
        un_ecrit_peut_preciser,
        valeur_la_plus_complete,
    )

    code_postal = getattr(getattr(bloc, "code_postal", None), "valeur", None)
    champ.valeurs_ecartees = [
        e for e in champ.valeurs_ecartees if not sans_valeur(e.valeur, orale=_parole(e.source))
    ]
    if (
        champ.valeur is not None and champ.statut == "extrait" and _parole(champ.source)
        and sans_valeur(champ.valeur)
    ):
        champ.valeur = champ.source = champ.citation = champ.certitude = champ.preuve = None
        champ.statut = "manquant"
    conseiller = champ.statut in _CONSEILLER

    def plus_complete(valeur) -> bool:
        if conseiller or champ.valeur is None:
            return False
        meilleure = valeur_la_plus_complete(chemin, champ.valeur, valeur, code_postal=code_postal)
        return meilleure is not None and meilleure != champ.valeur

    if champ.valeur_orale is not None:
        orale = champ.valeur_orale
        if sans_valeur(orale):
            champ.valeur_orale = champ.citation_orale = champ.source_orale = None
        elif champ.valeur is not None and parole_compatible(
            chemin, champ.valeur, orale, tenue_ecrite=_tenue_ecrite(champ), code_postal=code_postal,
        ):
            source, citation = champ.source_orale, champ.citation_orale
            champ.valeur_orale = champ.citation_orale = champ.source_orale = None
            if la_parole_peut_preciser(chemin) and plus_complete(orale):
                _adopter(
                    champ, valeur_la_plus_complete(chemin, champ.valeur, orale, code_postal=code_postal),
                    source, _origine_de(source), citation,
                )

    if champ.valeurs_en_conflit or champ.sources_en_conflit:
        concurrentes = champ.sources_en_conflit or [ValeurEcartee(valeur=v) for v in champ.valeurs_en_conflit]
        restent: list = []
        for c in concurrentes:
            orale = _parole(c.source)
            if sans_valeur(c.valeur, orale=orale):
                continue
            tenue = champ.valeur
            comparable = _voie_comparable(chemin, bloc, c.valeur)
            compatible = tenue is not None and comparable is not None and (
                parole_compatible(chemin, tenue, comparable, tenue_ecrite=_tenue_ecrite(champ), code_postal=code_postal)
                if orale else ecrits_compatibles(chemin, tenue, comparable, code_postal=code_postal)
            )
            if not compatible:
                restent.append(c)
                continue
            peut = la_parole_peut_preciser(chemin) if orale else un_ecrit_peut_preciser(chemin)
            if peut and plus_complete(comparable):
                _adopter(
                    champ, valeur_la_plus_complete(chemin, tenue, comparable, code_postal=code_postal),
                    c.source, c.origine, c.citation,
                )
            else:
                _ranger_a_cote(champ, c.valeur, c.origine, c.source, c.citation)
        if len(restent) != len(concurrentes):
            champ.sources_en_conflit = [c for c in restent if c.source is not None or c.origine]
            champ.valeurs_en_conflit = [c.valeur for c in restent]
            if not restent and champ.statut == "conflit":
                champ.statut = "extrait"

    if champ.valeur is not None and champ.statut == "extrait" and nature_du_champ(chemin) in (ADRESSE, VILLE):
        for e in list(champ.valeurs_ecartees):
            if e.source is None or rang_de_la_source(e.source) <= RANG_ORAL:
                continue
            comparable = _voie_comparable(chemin, bloc, e.valeur)
            if comparable is None or not ecrits_compatibles(chemin, champ.valeur, comparable, code_postal=code_postal):
                continue
            if plus_complete(comparable):
                _adopter(
                    champ, valeur_la_plus_complete(chemin, champ.valeur, comparable, code_postal=code_postal),
                    e.source, e.origine, e.citation,
                )


TYPE_AVIS_IMPOSITION = "avis_imposition"


def _annee(valeur) -> int | None:
    try:
        return int(valeur) if valeur is not None and not isinstance(valeur, bool) else None
    except (TypeError, ValueError):
        return None


def ceder_a_l_avis_plus_recent(champ, valeur, source, *, annee_ancienne: int | None, citation=None) -> None:
    """La valeur d'un avis d'une année plus récente remplace celle du champ."""
    from calculateurs_charlie.schemas.commun import est_refusee

    if valeur is None or est_refusee(champ.valeurs_refusees, valeur):
        return
    ancienne = (champ.valeur, champ.source, champ.citation)
    autres = [
        c for c in champ.sources_en_conflit
        if not (c.source is not None and meme_source(c.source, source))
    ]
    champ.sources_en_conflit = autres
    champ.valeurs_en_conflit = [v for v in champ.valeurs_en_conflit if v != valeur]
    champ.valeur, champ.source, champ.citation = valeur, source, citation
    champ.certitude, champ.preuve = None, None
    champ.statut = "conflit" if champ.valeurs_en_conflit else "extrait"
    origine = f"Revenus {annee_ancienne}" if annee_ancienne else None
    if ancienne[0] is not None:
        _ranger_a_cote(champ, ancienne[0], origine, ancienne[1], ancienne[2])


def solder_les_avis_d_annees_successives(fiche) -> None:
    """L'avis le plus récent prend la place d'un avis plus ancien, case par case."""
    from calculateurs_charlie.schemas.commun import ChampExtrait

    revenus = getattr(fiche, "revenus", None)
    if revenus is None:
        return
    tenue = _annee(revenus.annee_reference.valeur)
    if tenue is None:
        return
    recent = None
    for c in [*revenus.annee_reference.sources_en_conflit, *revenus.annee_reference.valeurs_ecartees]:
        annee = _annee(c.valeur)
        if c.source is None or (c.source.type_piece or "") != TYPE_AVIS_IMPOSITION or annee is None:
            continue
        if annee > tenue and (recent is None or annee > recent[0]):
            recent = (annee, c.source)
    if recent is None:
        return
    from calculateurs_charlie.schemas.commun import est_refusee

    avis = recent[1]
    ancien = revenus.annee_reference.source
    cedes: set[int] = set()
    for nom in type(revenus).model_fields:
        champ = getattr(revenus, nom)
        if not isinstance(champ, ChampExtrait):
            continue
        concurrente = next(
            (
                c for c in [*champ.sources_en_conflit, *champ.valeurs_ecartees]
                if c.source is not None and meme_source(c.source, avis)
                and not est_refusee(champ.valeurs_refusees, c.valeur)
            ),
            None,
        )
        if concurrente is not None:
            champ.valeurs_ecartees = [e for e in champ.valeurs_ecartees if e is not concurrente]
            ceder_a_l_avis_plus_recent(
                champ, concurrente.valeur, concurrente.source, annee_ancienne=tenue, citation=concurrente.citation,
            )
            cedes.add(id(champ))
    if ancien is None or (ancien.type_piece or "") != TYPE_AVIS_IMPOSITION or id(revenus.annee_reference) not in cedes:
        return
    for nom in type(revenus).model_fields:
        champ = getattr(revenus, nom)
        if not isinstance(champ, ChampExtrait) or id(champ) in cedes:
            continue
        if champ.valeur is None or champ.statut != "extrait" or not meme_source(champ.source, ancien):
            continue
        valeur, source, citation = champ.valeur, champ.source, champ.citation
        champ.valeur, champ.source, champ.citation, champ.preuve = None, None, None, None
        champ.statut = "manquant"
        _ranger_a_cote(champ, valeur, f"Revenus {tenue}", source, citation)


def solder_les_fausses_contradictions(fiche) -> None:
    """`solder_un_champ` sur chaque champ à valeur unique de la fiche."""
    from calculateurs_charlie.schemas.commun import ChampExtrait

    solder_les_avis_d_annees_successives(fiche)
    for nom_bloc in _BLOCS_A_CHAMPS:
        bloc = getattr(fiche, nom_bloc, None)
        if bloc is None:
            continue
        for attribut in type(bloc).model_fields:
            champ = getattr(bloc, attribut)
            if isinstance(champ, ChampExtrait):
                solder_un_champ(f"{nom_bloc}.{attribut}", champ, bloc)
                marquer_la_seance_qui_dit_autrement(f"{nom_bloc}.{attribut}", champ)
    for nom_liste in LISTES_A_LIGNES:
        for ligne in getattr(fiche, nom_liste, None) or []:
            solder_une_ligne(ligne)


LISTES_A_LIGNES = ("patrimoine_financier", "patrimoine_immobilier", "passif", "couvertures", "societes")


def marquer_la_seance_qui_dit_autrement(chemin: str, champ) -> None:
    """Marque deux déclarations orales qui se contredisent."""
    from calculateurs_charlie.texte.fausses_contradictions import parole_compatible

    seance = getattr(champ.source, "rendez_vous_id", None) if _parole(champ.source) else None
    jour = (getattr(champ.source, "date_rendez_vous", None) or "")[:10] if seance else ""
    for e in champ.valeurs_ecartees:
        meme_jour_autre_seance = (
            bool(jour) and _parole(e.source)
            and getattr(e.source, "rendez_vous_id", None) not in (None, seance)
            and (getattr(e.source, "date_rendez_vous", None) or "")[:10] == jour
        )
        contredit = (
            meme_jour_autre_seance and champ.valeur is not None
            and not parole_compatible(chemin, champ.valeur, e.valeur, tenue_ecrite=False)
        )
        e.ecart = True if contredit else None


def _marquer_le_declare_qui_s_ecarte(ligne, champ: str, ecartees: list, ecrite: bool) -> None:
    """Marque un montant oral qui s'écarte de la valeur écrite."""
    from calculateurs_charlie.texte.fausses_contradictions import est_un_montant, montants_proches, nombre

    tenue = getattr(ligne, champ, None)
    montant = ecrite and est_un_montant(champ) and nombre(tenue) is not None
    for e in ecartees:
        s_ecarte = montant and _parole(e.source) and nombre(e.valeur) is not None and not montants_proches(tenue, e.valeur)
        e.ecart = True if s_ecarte else None


def solder_une_ligne(ligne) -> None:
    """La même règle sur une ligne (avoir, bien, crédit, couverture, société)."""
    from calculateurs_charlie.schemas.commun import ValeurEcartee
    from calculateurs_charlie.texte.fausses_contradictions import (
        ecrits_compatibles,
        parole_compatible,
        sans_valeur,
        un_ecrit_peut_preciser,
        valeur_la_plus_complete,
    )

    ecartes = getattr(ligne, "montants_ecartes", None)
    conflits = getattr(ligne, "montants_en_conflit", None)
    if not ecartes and not conflits:
        return
    conseiller = getattr(ligne, "statut", None) in _CONSEILLER
    ecrite = conseiller or rang_de_la_source(getattr(ligne, "source", None)) > RANG_ORAL
    for champ, valeurs in list((ecartes or {}).items()):
        gardees = [e for e in valeurs if not sans_valeur(e.valeur, orale=_parole(e.source))]
        if gardees:
            ecartes[champ] = gardees
            _marquer_le_declare_qui_s_ecarte(ligne, champ, gardees, ecrite)
        else:
            del ecartes[champ]
    sources = getattr(ligne, "sources_en_conflit", None) or {}
    for champ, valeurs in list((conflits or {}).items()):
        tenue = getattr(ligne, champ, None)
        restent = []
        for v in valeurs:
            origine = next((e for e in sources.get(champ, []) if e.valeur == v), None)
            src = origine.source if origine is not None else None
            orale = _parole(src)
            if sans_valeur(v, orale=orale):
                continue
            compatible = tenue is not None and (
                parole_compatible(champ, tenue, v, tenue_ecrite=ecrite) if orale else ecrits_compatibles(champ, tenue, v)
            )
            if not compatible:
                restent.append(v)
                continue
            meilleure = valeur_la_plus_complete(champ, tenue, v)
            if not orale and not conseiller and un_ecrit_peut_preciser(champ) and meilleure != tenue:
                setattr(ligne, champ, meilleure)
                v = tenue
            if ecartes is not None and v is not None and v != getattr(ligne, champ, None):
                ecartes.setdefault(champ, []).append(
                    origine if origine is not None and origine.valeur == v
                    else ValeurEcartee(valeur=v, origine=None, source=None)
                )
        if restent:
            conflits[champ] = restent
            sources[champ] = [e for e in sources.get(champ, []) if e.valeur in restent]
        else:
            del conflits[champ]
            sources.pop(champ, None)
