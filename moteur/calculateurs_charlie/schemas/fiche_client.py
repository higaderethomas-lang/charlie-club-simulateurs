"""Fiche client consolidée d'un foyer."""

import re
import unicodedata
from typing import Any, Literal
from uuid import uuid4

from pydantic import BaseModel, Field, PrivateAttr, field_validator, model_validator

from calculateurs_charlie.texte.etat_civil_piece import (
    lieu_avec_la_france,
    lieu_en_casse_normale,
    lieu_sans_minuscule_en_tete,
    lieu_sans_date,
    nom_sans_libelle,
)
from calculateurs_charlie.texte.normalisation_kyc import (
    CODES_DE_NATIONALITE,
    code_postal_naissance_contredit,
    code_postal_naissance_resolu,
    commune_et_code_postal_naissance,
    commune_et_pays_naissance,
    est_intitule_de_case,
    forme_non_nominative,
    lieu_naissance_canonique,
    lieu_naissance_imprime,
    lieu_sans_marqueur_etranger,
    meme_lieu_naissance,
    meme_nom,
    meme_pays_de_naissance,
    nationalite_en_toutes_lettres,
    nationalite_plausible,
    pays_de_naissance_connu,
    premier_prenom_affichable,
    ranger_adresse,
    voie_la_plus_complete,
    voies_compatibles,
)
from calculateurs_charlie.texte.normalisation_kyc import normaliser_adresse, normaliser_nom, prenom_usuel
from calculateurs_charlie.texte.plis import plier_texte
from calculateurs_charlie.texte.valeurs_lues import (
    avec_accents_surs,
    profession_lue,
    sans_puce_de_tete,
    ville_lue,
)
from calculateurs_charlie.texte.vocabulaires import SITUATIONS_AVEC_REGIME, famille
from calculateurs_charlie.texte.formats_fr import date_courte as _date_fr
from calculateurs_charlie.schemas.commun import (
    SOURCES_DU_CRM,
    CertitudeLue,
    ChampExtrait,
    MontantSaisi,
    Source,
    ValeurEcartee,
    est_refusee,
    est_une_piece,
)
from calculateurs_charlie.schemas.note_client import NoteClient
from calculateurs_charlie.schemas.piece_identite_detenue import PieceIdentiteDetenue
from calculateurs_charlie.schemas.fiche_produits_declares import AvoirFinancier, ValeurDatee


def _types_justificatif_par_casse() -> dict[str, str]:
    """Vocabulaire des types de justificatif, lu sur le schéma de la pièce."""
    from typing import Literal as _Literal, get_args, get_origin

    try:
        from calculateurs_charlie.schemas.justificatif_domicile import JustificatifDomicile

        annotation = JustificatifDomicile.model_fields["type_justificatif"].annotation
        codes: tuple = ()
        for arg in get_args(annotation) or (annotation,):
            if get_origin(arg) is _Literal:
                codes = get_args(arg)
                break
    except Exception:  # noqa: BLE001
        return {}
    return {str(c).casefold(): str(c) for c in codes}


_TYPES_JUSTIFICATIF_PAR_CASSE = _types_justificatif_par_casse()

_TELEPHONE_SEPARATEURS = re.compile("[-\\s.\u2010-\u2015\u200b-\u200f\u202a-\u202e\u2060\ufeff]+")
_TELEPHONE_RESIDU = re.compile(r"^\?+|\?+$")
_TELEPHONE_COMPLET = re.compile(r"0\d{9}|\+\d{8,15}")
_TELEPHONE_COMPOSABLE = re.compile(r"\+?[\d()]*\d[\d()]*")


def nombre_enfants_retenu(situation) -> int | None:
    """Le nombre d'enfants du foyer."""
    if situation is None:
        return None
    if isinstance(situation, dict):
        declare = situation.get("nombre_enfants")
        enfants = situation.get("enfants") or []
    else:
        declare = getattr(situation, "nombre_enfants", None)
        enfants = getattr(situation, "enfants", None) or []
    if isinstance(declare, dict):
        declare = declare.get("valeur") if declare.get("valeur") is not None else declare.get("valeur_orale")
    elif declare is not None and not isinstance(declare, (int, float, str)):
        ecrit = getattr(declare, "valeur", None)
        declare = ecrit if ecrit is not None else getattr(declare, "valeur_orale", None)
    nommes = len(enfants)
    try:
        declare = int(declare) if declare not in (None, "") and not isinstance(declare, bool) else None
    except (TypeError, ValueError):
        declare = None
    if declare is None:
        return nommes or None
    return max(declare, nommes)


def detention_couple_retenue(bien) -> str | None:
    """La qualification du bien dans le couple : la saisie, sinon la proposition."""
    saisie = (getattr(bien, "detention_couple", None) or "").strip()
    return saisie or getattr(bien, "detention_couple_proposee", None)


CHARGES_DU_BIEN: tuple[tuple[str, str], ...] = (
    ("charges_copropriete_annuelles", "Charges de copropriété non récupérables"),
    ("assurance_pno_annuelle", "Assurance propriétaire non occupant"),
    ("frais_gestion_annuels", "Frais de gestion"),
    ("travaux_annuels", "Travaux de l'année"),
    ("charges_annuelles", "Autres charges"),
)


def charges_du_bien(bien) -> float | None:
    """Les charges annuelles d'un bien entier, hors taxe foncière et intérêts d'emprunt : la somme
    des postes saisis (`CHARGES_DU_BIEN`), ou None.
    """
    montants = [getattr(bien, champ, None) for champ, _ in CHARGES_DU_BIEN]
    dits = [float(m) for m in montants if isinstance(m, (int, float)) and not isinstance(m, bool) and m > 0]
    return round(sum(dits), 2) if dits else None


def parts_dans_le_couple(bien) -> tuple[float, float] | None:
    """(part de la personne 1, part de la personne 2) d'un bien détenu en indivision par le couple,
    en fractions qui font 1, ou None. Sans objet sur un bien commun : la communauté se partage par
    moitié (C. civ. art. 1475).
    """
    part = getattr(bien, "part_personne_1_pct", None)
    if part is None or isinstance(part, bool) or not 0 <= float(part) <= 100:
        return None
    if (detention_couple_retenue(bien) or "").strip() == BIEN_COMMUN:
        return None
    p1 = float(part) / 100.0
    return p1, 1.0 - p1


def donation_entre_epoux_de(situation, rang: int) -> bool | None:
    """La donation au dernier vivant consentie par l'époux `rang` (1 ou 2), ou None. Chaque époux
    consent la sienne (C. civ. art. 1094-1) ; seule celle du premier mourant ouvre ses options au
    survivant.
    """
    couple = getattr(getattr(situation, "donation_entre_epoux", None), "valeur", None)
    par = getattr(situation, "donation_entre_epoux_par", None)
    if couple is False:
        return False
    if par in (None, "les_deux"):
        return couple
    return par == f"personne_{rang}"


PALIERS_MONTANT_OPERATIONS: tuple[tuple[float, float | None, str], ...] = (
    (0, 15_000, "Moins de 15 000 €"),
    (15_000, 50_000, "15 000 € à 50 000 €"),
    (50_000, 150_000, "50 000 € à 150 000 €"),
    (150_000, 500_000, "150 000 € à 500 000 €"),
    (500_000, 1_000_000, "500 000 € à 1 000 000 €"),
    (1_000_000, None, "Plus de 1 000 000 €"),
)


def palier_montant_operations(montant: float | None) -> str | None:
    if montant is None:
        return None
    for bas, haut, libelle in PALIERS_MONTANT_OPERATIONS:
        if montant >= bas and (haut is None or montant < haut):
            return libelle
    return None


def montant_operations_des_projets(fiche) -> str | None:
    """Le palier du montant envisagé des opérations, ou None."""
    objectifs = getattr(getattr(fiche, "recueil_declaratif", None), "objectifs_detail", None) or []
    montants = [
        float(o.montant) for o in objectifs
        if isinstance(getattr(o, "montant", None), (int, float)) and o.montant > 0
    ]
    return palier_montant_operations(sum(montants)) if montants else None


def nom_de_famille_imprime(valeur) -> str:
    """Le nom de famille en capitales."""
    return str(valeur or "").strip().upper()


def un_seul_prenom(valeur):
    """Le prénom usuel d'une valeur de prénom(s), stable à la relecture."""
    if not isinstance(valeur, str):
        return valeur
    return prenom_usuel(prenom_usuel(valeur)) or valeur


def _un_seul_prenom_de_proche(personne: dict) -> dict:
    """Un enfant ou un proche (dict libre), son prénom réduit (`un_seul_prenom`)."""
    reduite = {cle: un_seul_prenom(personne[cle]) for cle in ("prenom", "prenoms") if isinstance(personne.get(cle), str)}
    if all(personne[cle] == v for cle, v in reduite.items()):
        return personne
    return {**personne, **reduite}


_PAS_UN_PRENOM = frozenset({"non", "oui", "neant", "aucun", "aucune", "nc", "n/a", "na", "sans", "rien", "-"})
_TRACES_D_UN_PROCHE = ("date_naissance", "age_declare", "age_crm", "nom", "lieu_naissance")


def _mots_du_prenom(valeur) -> list[str]:
    from calculateurs_charlie.texte.normalisation import sans_accents

    return sans_accents(str(valeur or "")).lower().replace(",", " ").split()


def _sans_faux_prenom(personne: dict) -> dict | None:
    if " ".join(_mots_du_prenom(personne.get("prenom"))) not in _PAS_UN_PRENOM or not personne.get("prenom"):
        return personne
    if not any(personne.get(cle) for cle in _TRACES_D_UN_PROCHE):
        return None
    return {**personne, "prenom": None}


def _meme_enfant(a: dict, b: dict) -> bool:
    """Deux lignes d'un même enfant : l'un des prénoms est parmi ceux de l'autre, même nom ou nom
    absent, et pas deux dates de naissance différentes.
    """
    pa, pb = set(_mots_du_prenom(a.get("prenom"))), set(_mots_du_prenom(b.get("prenom")))
    if not pa or not pb or not (pa <= pb or pb <= pa):
        return False
    na, nb = (" ".join(_mots_du_prenom(x.get("nom"))) for x in (a, b))
    if na and nb and na != nb:
        return False
    da, db = a.get("date_naissance"), b.get("date_naissance")
    return not (da and db and str(da) != str(db))


def enfant_anonyme(enfant) -> bool:
    """Un enfant dont rien n'est connu."""
    return isinstance(enfant, dict) and not any(
        str(enfant.get(cle) or "").strip()
        for cle in ("prenom", "nom", "date_naissance", "dossier_id", "age", "handicap")
    )


def _enfants_sans_doublon(enfants: list[dict]) -> list[dict]:
    """Un enfant, une ligne."""
    sortie: list[dict] = []
    for e in enfants:
        double = next((i for i, x in enumerate(sortie) if _meme_enfant(x, e)), None)
        if double is None:
            sortie.append(e)
            continue
        garde, autre = (sortie[double], e) if sortie[double].get("date_naissance") or not e.get("date_naissance") else (e, sortie[double])
        fusion = {**{k: v for k, v in autre.items() if v not in (None, "", [])}, **{k: v for k, v in garde.items() if v not in (None, "", [])}}
        usuel = min((garde, autre), key=lambda x: len(_mots_du_prenom(x.get("prenom"))))
        fusion["prenom"] = usuel.get("prenom")
        if usuel.get("prenom_source"):
            fusion["prenom_source"] = usuel["prenom_source"]
        sortie[double] = fusion
    return sortie


def premier_prenom(prenoms: str | None) -> str | None:
    """UN prenom, le premier, Initiale majuscule : « GÉRALDINE, MARIE » -> « Géraldine »."""
    if not prenoms:
        return prenoms
    return premier_prenom_affichable(prenoms) or prenoms


def _cases_adresse(valeur) -> tuple[str, str, str] | None:
    """Les trois cases d'une adresse écrite en clair, sous forme comparable."""
    if not isinstance(valeur, str) or not valeur.strip():
        return None
    voie, cp, ville = ranger_adresse(valeur, None, None)
    cases = (
        normaliser_adresse(voie or ""),
        (cp or "").strip(),
        normaliser_nom(ville or ""),
    )
    return cases if any(cases) else None


_DEDUIT_DU_CODE_POSTAL = "déduit du code postal"
_DEDUIT_DE_LA_VILLE = "déduit de la ville"


def _vide(champ: ChampExtrait) -> bool:
    return champ.valeur is None and champ.statut == "manquant" and not champ.valeurs_en_conflit


def _deduite_par(champ: ChampExtrait, origine: str) -> bool:
    return (
        champ.statut == "extrait" and champ.source is not None and champ.source.document_id == "derivation"
        and champ.preuve is not None and champ.preuve.origine == origine
    )


def _champ_deduit(valeur: str, origine: str, ancien: ChampExtrait) -> ChampExtrait:
    from calculateurs_charlie.schemas.commun import Preuve

    return ChampExtrait(
        valeur=valeur, statut="extrait", source=Source(document_id="derivation"),
        preuve=Preuve(origine=origine), valeurs_refusees=ancien.valeurs_refusees,
    )


def _purger_adresses_concurrentes(champ, retenue: tuple) -> None:
    """Retire des valeurs concurrentes celles qui redisent l'adresse retenue."""
    if not any(retenue):
        return
    cible = _cases_adresse(
        " ".join(str(x) for x in retenue if x)
    )
    if cible is None:
        return

    def redit_la_meme(valeur) -> bool:
        cases = _cases_adresse(valeur)
        if cases is None:
            return False
        if cible[0] and cases[0] and not voies_compatibles(cible[0], cases[0]):
            return False
        return all(not (x and y) or x == y for x, y in zip(cible[1:], cases[1:]))

    _garder_la_voie_la_plus_complete(champ, redit_la_meme, retenue[1], retenue[2])
    _retirer_les_redites(champ, redit_la_meme)


def _garder_la_voie_la_plus_complete(champ, redit_la_meme, code_postal=None, ville=None) -> None:
    """De deux ecritures de la meme adresse, le champ garde celle qui en dit le plus."""
    if champ.statut in ("valide", "corrige") or not isinstance(champ.valeur, str):
        return
    retenue = champ.valeur
    concurrentes = [
        *champ.valeurs_en_conflit,
        *(e.valeur for e in champ.valeurs_ecartees),
        *(e.valeur for e in champ.sources_en_conflit),
    ]
    for valeur in concurrentes:
        if not isinstance(valeur, str) or not redit_la_meme(valeur):
            continue
        voie = ranger_adresse(valeur, code_postal, ville)[0]
        meilleure = voie_la_plus_complete(retenue, voie)
        if meilleure and meilleure != retenue:
            retenue = meilleure
    champ.valeur = retenue


def _purger_noms_concurrents(champ) -> None:
    """Retire des valeurs concurrentes celles qui redisent le nom retenu."""
    retenu = champ.valeur
    if not isinstance(retenu, str) or not retenu.strip():
        return
    _retirer_les_redites(champ, lambda valeur: isinstance(valeur, str) and meme_nom(retenu, valeur))


def _purger_lieux_concurrents(champ) -> None:
    """Retire des valeurs concurrentes celles qui redisent le lieu de naissance retenu."""
    retenu = champ.valeur
    if not retenu:
        return
    _retirer_les_redites(champ, lambda valeur: meme_lieu_naissance(retenu, valeur))


def _retirer_les_redites(champ, redit_la_meme) -> None:
    """Vide les trois listes de valeurs concurrentes de ce qui redit la valeur retenue, et fait
    suivre le statut.
    """
    champ.valeurs_en_conflit = [
        v for v in champ.valeurs_en_conflit if not redit_la_meme(v)
    ]
    champ.sources_en_conflit = [
        s for s in champ.sources_en_conflit if not redit_la_meme(s.valeur)
    ]
    champ.valeurs_ecartees = [
        s for s in champ.valeurs_ecartees if not redit_la_meme(s.valeur)
    ]
    if (
        not champ.valeurs_en_conflit
        and not champ.sources_en_conflit
        and champ.statut == "conflit"
    ):
        champ.statut = "valide" if champ.source is None else "extrait"


def _retirer_une_nationalite_qui_n_en_est_pas_une(champ: ChampExtrait) -> None:
    """Retire une nationalité lue qui n'en a pas la forme."""
    if not champ.valeur or champ.statut not in ("extrait", "conflit"):
        return
    if nationalite_plausible(champ.valeur) is not None:
        return
    candidates = [v for v in champ.valeurs_en_conflit if nationalite_plausible(v) is not None]
    champ.citation = None
    champ.confiance = None
    champ.certitude = None
    if candidates:
        champ.valeur = candidates[0]
        champ.source = None
        champ.valeurs_en_conflit = candidates[1:]
        champ.sources_en_conflit = [
            e for e in champ.sources_en_conflit if e.valeur in champ.valeurs_en_conflit
        ]
        champ.statut = "conflit" if champ.valeurs_en_conflit else "extrait"
        return
    champ.valeur = None
    champ.source = None
    champ.valeurs_en_conflit = []
    champ.sources_en_conflit = []
    champ.statut = "manquant"


def _lu_sur_une_piece(champ: ChampExtrait) -> bool:
    """La valeur retenue a-t-elle été lue sur une pièce ?"""
    return (
        champ.statut in ("extrait", "conflit")
        and champ.source is not None
        and bool(champ.source.type_piece)
    )


def _nettoyer_un_champ_lu(champ: ChampExtrait, nettoyer) -> None:
    """Passe une valeur LUE et ses concurrentes par `nettoyer` (valeur -> valeur ou None)."""
    def propre(valeur):
        return nettoyer(valeur) if isinstance(valeur, str) else valeur

    def forme(valeur) -> str:
        return " ".join(str(valeur).split()).casefold()

    machine = champ.statut in ("extrait", "conflit")
    if machine and isinstance(champ.valeur, str):
        nettoyee = propre(champ.valeur)
        if nettoyee != champ.valeur:
            champ.valeur = nettoyee
            champ.citation = None
    retenue = forme(champ.valeur) if champ.valeur is not None else None

    def garder(valeur) -> bool:
        return valeur is not None and forme(valeur) != retenue

    en_conflit = [propre(v) for v in champ.valeurs_en_conflit]
    sources = [s.model_copy(update={"valeur": propre(s.valeur)}) for s in champ.sources_en_conflit]
    ecartees = [s.model_copy(update={"valeur": propre(s.valeur)}) for s in champ.valeurs_ecartees]
    if (
        en_conflit != list(champ.valeurs_en_conflit)
        or [s.valeur for s in sources] != [s.valeur for s in champ.sources_en_conflit]
        or not all(garder(v) for v in en_conflit)
    ):
        champ.valeurs_en_conflit = list(dict.fromkeys(v for v in en_conflit if garder(v)))
        champ.sources_en_conflit = [s for s in sources if garder(s.valeur)]
    if [s.valeur for s in ecartees] != [s.valeur for s in champ.valeurs_ecartees]:
        champ.valeurs_ecartees = [s for s in ecartees if garder(s.valeur)]
    if not machine:
        return
    if champ.valeur is None and champ.valeurs_en_conflit:
        champ.valeur = champ.valeurs_en_conflit[0]
        premiere = next((s for s in champ.sources_en_conflit if s.valeur == champ.valeur), None)
        champ.source = getattr(premiere, "source", None)
        champ.valeurs_en_conflit = champ.valeurs_en_conflit[1:]
        champ.sources_en_conflit = [s for s in champ.sources_en_conflit if s is not premiere]
    if champ.valeur is None:
        if champ.statut != "manquant":
            champ.source = None
            champ.confiance = None
            champ.certitude = None
            champ.statut = "manquant"
        return
    if champ.statut == "conflit" and not champ.valeurs_en_conflit:
        champ.statut = "extrait"


class AdresseNormalisee(BaseModel):
    """L'adresse mise en forme par la Base adresse nationale."""

    source: str = "ban"
    libelle_source: str | None = None
    consulte_le: str | None = None
    niveau_preuve: str = "agrege"
    score: float | None = None
    label: str | None = None
    code_insee: str | None = None
    longitude: float | None = None
    latitude: float | None = None
    saisie: dict[str, str | None] = Field(default_factory=dict)
    valeurs: dict[str, str | None] = Field(default_factory=dict)


class Identite(BaseModel):
    civilite: ChampExtrait[str] = ChampExtrait()
    nom_naissance: ChampExtrait[str] = ChampExtrait()
    nom_usage: ChampExtrait[str] = ChampExtrait()
    prenoms: ChampExtrait[str] = ChampExtrait()
    lien_avec_titulaire: ChampExtrait[str] = ChampExtrait()
    date_naissance: ChampExtrait[str] = ChampExtrait()
    lieu_naissance: ChampExtrait[str] = ChampExtrait()
    code_postal_naissance: ChampExtrait[str] = ChampExtrait()
    pays_naissance: ChampExtrait[str] = ChampExtrait()
    nationalite: ChampExtrait[str] = ChampExtrait()
    pieces_identite: list[PieceIdentiteDetenue] = Field(default_factory=list)
    adresse: ChampExtrait[str] = ChampExtrait()
    code_postal: ChampExtrait[str] = ChampExtrait()
    ville: ChampExtrait[str] = ChampExtrait()
    date_justificatif_domicile: str | None = None
    type_justificatif_domicile: str | None = None
    emetteur_justificatif_domicile: str | None = None
    justificatifs_domicile_titulaires: list[str] = Field(default_factory=list)
    personnes_hebergees_justificatif: list[str] = Field(default_factory=list)
    justificatifs_domicile_lus: list[dict] = Field(default_factory=list)
    pieces_identite_hebergeant: list[dict] = Field(default_factory=list)
    qualite_occupant: ChampExtrait[str] = ChampExtrait()
    loyer_mensuel: float | None = None
    charges_locatives_mensuelles: float | None = None
    email: ChampExtrait[str] = ChampExtrait()
    telephone: ChampExtrait[str] = ChampExtrait()
    telephone_secondaire: ChampExtrait[str] = ChampExtrait()
    numero_fiscal: ChampExtrait[str] = ChampExtrait()
    adresse_fiscale_differente: ChampExtrait[bool] = ChampExtrait()
    adresse_normalisee: AdresseNormalisee | None = None

    @model_validator(mode="after")
    def _ranger_adresse(self) -> "Identite":
        """Range l'adresse en trois cases : voie, code postal, ville."""
        voie, cp, ville = ranger_adresse(
            self.adresse.valeur, self.code_postal.valeur, self.ville.valeur
        )
        if voie is None:
            return self
        self.adresse.valeur = voie
        if self.code_postal.valeur is None and cp:
            self.code_postal.valeur = cp
            self.code_postal.source = self.adresse.source
            self.code_postal.statut = self.adresse.statut
        if ville and self.ville.valeur is None:
            self.ville.valeur = ville
            self.ville.source = self.adresse.source
            self.ville.statut = self.adresse.statut
        _purger_adresses_concurrentes(
            self.adresse,
            (self.adresse.valeur, self.code_postal.valeur, self.ville.valeur),
        )
        return self

    @model_validator(mode="after")
    def _commune_et_code_postal_du_domicile(self) -> "Identite":
        """Complète la ville par le code postal, et le code postal par la ville."""
        from calculateurs_charlie.texte.communes import codes_postaux, ville_du_code_postal

        ville, cp = self.ville, self.code_postal
        ville_deduite = _deduite_par(ville, _DEDUIT_DU_CODE_POSTAL)
        cp_deduit = _deduite_par(cp, _DEDUIT_DE_LA_VILLE)
        if ville_deduite or (_vide(ville) and cp.valeur and not cp_deduit):
            nom = ville_du_code_postal(cp.valeur) if cp.valeur and not cp_deduit else None
            if nom and not est_refusee(ville.valeurs_refusees, nom):
                self.ville = _champ_deduit(nom, _DEDUIT_DU_CODE_POSTAL, ville)
                voie = ranger_adresse(self.adresse.valeur, cp.valeur, nom)[0] if self.adresse.valeur else None
                if voie:
                    self.adresse.valeur = voie
            elif ville_deduite:
                self.ville = ChampExtrait(valeurs_refusees=ville.valeurs_refusees)
        ville = self.ville
        if cp_deduit or (_vide(cp) and ville.valeur and not _deduite_par(ville, _DEDUIT_DU_CODE_POSTAL)):
            trouves = codes_postaux(ville.valeur) if ville.valeur and not _deduite_par(
                ville, _DEDUIT_DU_CODE_POSTAL) else ()
            if len(trouves) == 1 and not est_refusee(cp.valeurs_refusees, trouves[0]):
                self.code_postal = _champ_deduit(trouves[0], _DEDUIT_DE_LA_VILLE, cp)
            elif cp_deduit:
                self.code_postal = ChampExtrait(valeurs_refusees=cp.valeurs_refusees)
        return self

    @model_validator(mode="after")
    def _retirer_les_adresses_qui_n_en_sont_pas(self) -> "Identite":
        """Retire une adresse lue qui n'en est pas une."""
        from calculateurs_charlie.schemas.piece_identite_gardes import adresse_plausible

        lues_sur_une_piece = {
            e.valeur for e in (*self.adresse.sources_en_conflit, *self.adresse.valeurs_ecartees)
            if isinstance(e.valeur, str) and e.source is not None
            and e.source.type_piece == "piece_identite" and not adresse_plausible(e.valeur)
        }
        if lues_sur_une_piece:
            _retirer_les_redites(self.adresse, lambda valeur: valeur in lues_sur_une_piece)
        return self

    @model_validator(mode="after")
    def _retirer_les_intitules_de_case(self) -> "Identite":
        """Retire un intitulé de case lu comme une valeur."""
        def phrase_ou_intitule(v) -> bool:
            return est_intitule_de_case(v) or forme_non_nominative(v) is not None

        for champ, rebut in (
            (self.prenoms, phrase_ou_intitule), (self.nom_naissance, phrase_ou_intitule),
            (self.nom_usage, phrase_ou_intitule), (self.lieu_naissance, est_intitule_de_case),
        ):
            champ.valeurs_en_conflit = [v for v in champ.valeurs_en_conflit if not rebut(v)]
            champ.sources_en_conflit = [s for s in champ.sources_en_conflit if not rebut(s.valeur)]
            champ.valeurs_ecartees = [s for s in champ.valeurs_ecartees if not rebut(s.valeur)]
            if champ.statut == "conflit" and not champ.valeurs_en_conflit:
                champ.statut = "extrait"
        _purger_noms_concurrents(self.nom_usage)
        _purger_noms_concurrents(self.nom_naissance)
        return self

    @model_validator(mode="after")
    def _etat_civil_lu_sans_libelle(self) -> "Identite":
        """Retire les libellés de case d'un état civil lu."""
        for champ in (self.prenoms, self.nom_naissance, self.nom_usage):
            _nettoyer_un_champ_lu(champ, lambda v: nom_sans_libelle(v)[0])
        for champ in (self.ville, self.lieu_naissance, self.nationalite, self.adresse):
            _nettoyer_un_champ_lu(champ, sans_puce_de_tete)
        for champ, regle in (
            (self.ville, ville_lue), (self.nationalite, avec_accents_surs), (self.adresse, avec_accents_surs),
        ):
            if _lu_sur_une_piece(champ):
                _nettoyer_un_champ_lu(champ, regle)
        lieu = self.lieu_naissance
        machine = lieu.statut in ("extrait", "conflit")
        source_du_lieu = lieu.source
        date_retenue = (
            lieu_sans_date(lieu.valeur, CODES_DE_NATIONALITE)[1]
            if machine and isinstance(lieu.valeur, str) else None
        )
        _nettoyer_un_champ_lu(lieu, lambda v: lieu_sans_date(v, CODES_DE_NATIONALITE)[0])
        if date_retenue and not self.date_naissance.valeur:
            self.date_naissance.valeur = date_retenue
            self.date_naissance.source = source_du_lieu
            self.date_naissance.statut = "extrait"
        lue_sur_une_piece = (
            machine and lieu.valeur and lieu.source is not None
            and lieu.source.type_piece == "piece_identite"
        )
        if lue_sur_une_piece:
            from calculateurs_charlie.schemas.piece_identite_gardes import piece_francaise

            francaise = any(
                piece_francaise(piece.type, self.nationalite.valeur)
                for piece in self.pieces_identite
            )
            lieu.valeur = lieu_en_casse_normale(
                lieu_avec_la_france(lieu_naissance_canonique(lieu.valeur), piece_francaise=francaise)
            )
        return self

    @model_validator(mode="after")
    def _un_seul_prenom(self) -> "Identite":
        """Réduit les prénoms au prénom usuel."""
        from calculateurs_charlie.texte.fausses_contradictions import sans_valeur

        def reduire(valeur):
            return valeur if sans_valeur(valeur) else un_seul_prenom(valeur)

        champ = self.prenoms
        if champ.statut not in ("extrait", "conflit") and isinstance(champ.valeur, str):
            champ.valeur = reduire(champ.valeur) or champ.valeur
        _nettoyer_un_champ_lu(champ, reduire)
        if isinstance(champ.valeur_orale, str):
            champ.valeur_orale = reduire(champ.valeur_orale) or champ.valeur_orale
            if isinstance(champ.valeur, str) and champ.valeur.casefold() == champ.valeur_orale.casefold():
                champ.valeur_orale = champ.citation_orale = champ.source_orale = None
        return self

    @model_validator(mode="after")
    def _ranger_type_justificatif(self) -> "Identite":
        """Range le type de justificatif dans le vocabulaire du schema des pieces."""
        brut = (self.type_justificatif_domicile or "").strip()
        if not brut:
            return self
        canonique = _TYPES_JUSTIFICATIF_PAR_CASSE.get(brut.casefold())
        self.type_justificatif_domicile = canonique or brut
        return self

    @model_validator(mode="after")
    def _ranger_lieu_naissance(self) -> "Identite":
        """Sort le code postal du lieu de naissance ecrit en chaine libre."""
        brut = (self.lieu_naissance.valeur or "").strip()
        nu, etranger = lieu_sans_marqueur_etranger(brut)
        if etranger and nu:
            self.lieu_naissance.valeur = lieu_naissance_imprime(nu, self.pays_naissance.valeur)
            brut = self.lieu_naissance.valeur
        resolu = code_postal_naissance_resolu(brut, self.code_postal_naissance.valeur)
        range_ = commune_et_code_postal_naissance(self.lieu_naissance.valeur)
        if range_ is not None:
            self.lieu_naissance.valeur = range_[0]
        if brut:
            self.lieu_naissance.valeur = lieu_naissance_canonique(self.lieu_naissance.valeur)
            self.lieu_naissance.valeur = lieu_sans_minuscule_en_tete(self.lieu_naissance.valeur)
        if self.code_postal_naissance.valeur is None:
            if resolu:
                self.code_postal_naissance.valeur = resolu
                self.code_postal_naissance.source = self.lieu_naissance.source
                self.code_postal_naissance.statut = self.lieu_naissance.statut
        elif resolu:
            self.code_postal_naissance.valeur = resolu
        _purger_lieux_concurrents(self.lieu_naissance)
        return self

    @model_validator(mode="after")
    def _code_postal_naissance_de_la_commune(self) -> "Identite":
        """Corrige un code postal de naissance d'un autre département que la commune."""
        cp, lieu = self.code_postal_naissance, self.lieu_naissance
        officiel = code_postal_naissance_contredit(lieu.valeur, cp.valeur)
        if not officiel or cp.statut in ("corrige", "valide") or est_refusee(cp.valeurs_refusees, officiel):
            return self
        du_crm = cp.source is not None and cp.source.document_id in SOURCES_DU_CRM
        origine = (cp.preuve.origine if cp.preuve is not None else None) or ("logiciel client" if du_crm else None)
        cp.valeurs_ecartees = [*cp.valeurs_ecartees, ValeurEcartee(valeur=cp.valeur, origine=origine, source=cp.source)]
        cp.valeur, cp.source, cp.preuve = officiel, lieu.source, lieu.preuve
        cp.statut = lieu.statut if lieu.statut in ("extrait", "corrige", "valide") else "extrait"
        cp.valeurs_en_conflit, cp.sources_en_conflit = [], []
        return self

    @model_validator(mode="after")
    def _pays_de_naissance_de_la_piece(self) -> "Identite":
        """Le pays écrit sur la pièce prime."""
        lieu, pays = self.lieu_naissance, self.pays_naissance
        if not lieu.valeur or pays.statut == "corrige":
            return self
        de_la_piece = lieu.statut == "corrige" or (
            lieu.source is not None and est_une_piece(lieu.source.document_id)
        )
        if not de_la_piece:
            return self
        _commune, ecrit = commune_et_pays_naissance(lieu.valeur)
        if not ecrit or not pays_de_naissance_connu(ecrit) or est_refusee(pays.valeurs_refusees, ecrit):
            return self
        if pays.valeur and meme_pays_de_naissance(pays.valeur, ecrit):
            return self
        if pays.valeur and (pays.source is None or pays.source.document_id not in SOURCES_DU_CRM):
            return self
        if pays.valeur:
            pays.valeurs_ecartees = [
                *pays.valeurs_ecartees,
                ValeurEcartee(valeur=pays.valeur, origine="logiciel client", source=pays.source),
            ]
        pays.valeur, pays.source = ecrit, lieu.source
        pays.statut = lieu.statut if lieu.statut in ("extrait", "corrige", "valide") else "extrait"
        pays.valeurs_en_conflit, pays.sources_en_conflit = [], []
        return self

    @model_validator(mode="after")
    def _nationalite_en_toutes_lettres(self) -> "Identite":
        """« FRA », « FR » -> « Française »."""
        if self.nationalite.statut not in ("corrige", "valide"):
            from calculateurs_charlie.texte.pays_et_nationalite import nationalite_d_un_fragment

            fragment = nationalite_d_un_fragment(self.nationalite.valeur)
            if fragment:
                self.nationalite.valeur = fragment
        _retirer_une_nationalite_qui_n_en_est_pas_une(self.nationalite)
        if self.nationalite.valeur:
            self.nationalite.valeur = nationalite_en_toutes_lettres(self.nationalite.valeur)
        return self

    @model_validator(mode="after")
    def _le_vocabulaire_du_crm_se_range(self) -> "Identite":
        """Range le pays de naissance dans la liste fermée."""
        from calculateurs_charlie.texte.accords import civilite_de_la_liste
        from calculateurs_charlie.texte.pays_et_nationalite import pays_de_naissance_au_propre

        pays = self.pays_naissance
        if isinstance(pays.valeur, str) and pays.valeur.strip() and pays.statut not in ("corrige", "valide"):
            pays.valeur = pays_de_naissance_au_propre(pays.valeur)
        civilite = self.civilite
        if isinstance(civilite.valeur, str) and civilite.valeur.strip():
            rangee = civilite_de_la_liste(civilite.valeur)
            if rangee and rangee != civilite.valeur:
                civilite.valeur = rangee
        return self

    @model_validator(mode="after")
    def _une_seule_piece_identite(self) -> "Identite":
        """Au plus UNE pièce d'identité par personne, tous types confondus : la plus récente."""
        if len(self.pieces_identite) < 2:
            return self
        import logging

        from calculateurs_charlie.schemas.piece_identite_regles import piece_retenue

        retenue = piece_retenue(self.pieces_identite, naissance=self.date_naissance.valeur)
        for piece in self.pieces_identite:
            if piece is not retenue:
                logging.getLogger(__name__).debug(
                    "piece d'identite sortie de la fiche : %s, remplacee par %s "
                    "(une seule piece par personne)", piece.type, retenue.type,
                )
        self.pieces_identite = [retenue]
        return self

    def lieu_naissance_complet(self, defaut: str = "") -> str:
        """Le lieu de naissance : « Commune (Pays) »."""
        from calculateurs_charlie.texte.normalisation_kyc import lieu_naissance_imprime

        imprime = lieu_naissance_imprime(self.lieu_naissance.valeur, self.pays_naissance.valeur)
        return (lieu_en_casse_normale(imprime) or imprime) if imprime else defaut

    @model_validator(mode="after")
    def _coller_le_telephone(self) -> "Identite":
        """Retire les séparateurs d'un numéro de téléphone."""
        for champ in (self.telephone, self.telephone_secondaire):
            brut = (champ.valeur or "").strip()
            if not brut:
                continue
            colle = _TELEPHONE_SEPARATEURS.sub("", brut)
            if _TELEPHONE_COMPLET.fullmatch(sans_residu := _TELEPHONE_RESIDU.sub("", colle)):
                colle = sans_residu
            if colle and _TELEPHONE_COMPOSABLE.fullmatch(colle):
                champ.valeur = colle
        return self

    def adresse_postale(self, defaut: str = "") -> str:
        """L'adresse entière (« voie, CP ville »)."""
        voie = (self.adresse.valeur or "").strip()
        fin = " ".join(x for x in [(self.code_postal.valeur or "").strip(), self.ville_imprimee()] if x)
        if voie and fin:
            return f"{voie}, {fin}"
        return voie or fin or defaut

    def ville_imprimee(self, defaut: str = "") -> str:
        """La ville du domicile, au propre."""
        from calculateurs_charlie.texte.communes import ville_au_code_postal

        ville = (self.ville.valeur or "").strip()
        if not ville:
            return defaut
        return (
            ville_au_code_postal(ville, self.code_postal.valeur)
            or lieu_en_casse_normale(ville) or ville
        )


def _aine_d_abord(personnes: list[dict]) -> list[dict]:
    """Range des proches du plus âgé au plus jeune."""

    def _naissance(p: dict) -> str:
        v = p.get("date_naissance")
        return v.strip() if isinstance(v, str) else ""

    def _age(p: dict) -> int | None:
        v = p.get("age_declare")
        return v if isinstance(v, int) and not isinstance(v, bool) else None

    def _dit_le(p: dict):
        from calculateurs_charlie.texte.formats_fr import _jour_dit

        return _jour_dit(p.get("age_declare_le"))

    rangs = [i for i, p in enumerate(personnes) if _naissance(p) or _age(p) is not None]
    classables = [personnes[i] for i in rangs]
    dates = sorted((p for p in classables if _naissance(p)), key=_naissance)
    declares = [p for p in classables if not _naissance(p)]
    if declares and all(_dit_le(p) for p in declares):
        ages = sorted(declares, key=lambda p: (_dit_le(p).year - (_age(p) or 0), _dit_le(p).timetuple().tm_yday))
    else:
        ages = sorted(declares, key=lambda p: -(_age(p) or 0))

    range_ = list(personnes)
    for rang, personne in zip(rangs, [*dates, *ages]):
        range_[rang] = personne
    return range_


class FoyerFiscal(BaseModel):
    """Les cases du foyer d'un avis d'imposition."""

    nombre_enfants_a_charge: ChampExtrait[int] = ChampExtrait()
    nombre_enfants_invalides: ChampExtrait[int] = ChampExtrait()
    nombre_enfants_residence_alternee: ChampExtrait[int] = ChampExtrait()
    nombre_enfants_alternes_invalides: ChampExtrait[int] = ChampExtrait()
    nombre_enfants_majeurs_rattaches: ChampExtrait[int] = ChampExtrait()
    nombre_enfants_maries_rattaches: ChampExtrait[int] = ChampExtrait()
    nombre_personnes_invalides_recueillies: ChampExtrait[int] = ChampExtrait()
    parent_isole: ChampExtrait[bool] = ChampExtrait()
    vivant_seul_enfant_eleve: ChampExtrait[bool] = ChampExtrait()
    declarant_1_invalide: ChampExtrait[bool] = ChampExtrait()
    declarant_2_invalide: ChampExtrait[bool] = ChampExtrait()
    declarant_1_ancien_combattant: ChampExtrait[bool] = ChampExtrait()
    declarant_2_ancien_combattant: ChampExtrait[bool] = ChampExtrait()


_ENFANTS_DU_FOYER_FISCAL = (
    "nombre_enfants_a_charge",
    "nombre_enfants_residence_alternee",
    "nombre_enfants_majeurs_rattaches",
    "nombre_enfants_maries_rattaches",
)


def plancher_enfants_des_cases(cases) -> int | None:
    """F + H + J + N sur les cases lues ; None si aucune ne l'est."""
    nombres = []
    for nom in _ENFANTS_DU_FOYER_FISCAL:
        valeur = getattr(cases, nom, None)
        if hasattr(valeur, "valeur"):
            if getattr(valeur, "statut", None) == "conflit":
                continue
            valeur = valeur.valeur
        if isinstance(valeur, (int, float)) and not isinstance(valeur, bool):
            nombres.append(int(valeur))
    return sum(nombres) if nombres else None


# Un bien acquis pendant une communauté est commun, avant elle propre à celui qui l'a acquis (C.
# civ. art. 1401 et 1405 ; communauté de meubles et acquêts : art. 1498 ancien) ; la communauté
# universelle met tout en commun (art. 1526) ; un PACS sous indivision met en indivision, pour
# moitié, ce qui est acquis pendant le pacte (art. 515-5 dans sa rédaction de 1999).

BIEN_COMMUN = "Bien commun"
BIEN_PROPRE = "Bien propre"
BIEN_INDIVIS = "Indivision (moitié chacun)"


def detention_dans_le_couple(
    famille_situation: str | None, regime: str | None, date_union, date_acquisition,
    a_titre_gratuit: bool | None = None,
) -> tuple[str, str] | None:
    """(qualification, motif) d'un bien, ou None quand rien ne se déduit.

    Un bien reçu par succession, donation ou legs reste propre sous une communauté d'acquêts (C.
    civ. art. 1405) et sous la communauté de meubles et acquêts pour les immeubles (art. 1498
    ancien) ; la communauté universelle comprend aussi les biens à venir (art. 1526).
    """
    from calculateurs_charlie.texte.formats_fr import date_courte
    from calculateurs_charlie.texte.regimes_matrimoniaux import (
        COMMUNAUTE_ACQUETS,
        COMMUNAUTE_MEUBLES_ACQUETS,
        COMMUNAUTE_UNIVERSELLE,
        COMMUNAUTE_UNIVERSELLE_ATTRIBUTION,
        PACS_INDIVISION,
        normaliser,
    )
    from calculateurs_charlie.texte.vocabulaires import date_en_triplet

    if famille_situation not in ("mariage", "pacs") or not (regime or "").strip():
        return None
    canonique = normaliser(regime)
    union, acquis = date_en_triplet(date_union), date_en_triplet(date_acquisition)
    if canonique in (COMMUNAUTE_UNIVERSELLE, COMMUNAUTE_UNIVERSELLE_ATTRIBUTION):
        return BIEN_COMMUN, f"Déduit du régime : {canonique.lower()}, tout bien est commun"
    if a_titre_gratuit and canonique in (COMMUNAUTE_ACQUETS, COMMUNAUTE_MEUBLES_ACQUETS, PACS_INDIVISION):
        article = "art. 515-5" if canonique == PACS_INDIVISION else "art. 1405"
        return BIEN_PROPRE, (
            f"Déduit du régime ({canonique if canonique == PACS_INDIVISION else canonique.lower()}) : "
            f"reçu par succession, donation ou legs (C. civ. {article})"
        )
    if union is None or acquis is None:
        return None
    pendant = acquis >= union
    quand = (
        f"acquis le {date_courte(date_acquisition)}, "
        f"{'après' if pendant else 'avant'} l'union du {date_courte(date_union)}"
    )
    if canonique in (COMMUNAUTE_ACQUETS, COMMUNAUTE_MEUBLES_ACQUETS):
        return (BIEN_COMMUN if pendant else BIEN_PROPRE), f"Déduit du régime ({canonique.lower()}) : {quand}"
    if canonique == PACS_INDIVISION:
        return (BIEN_INDIVIS if pendant else BIEN_PROPRE), f"Déduit du régime ({canonique}) : {quand}"
    return None


def _un_zero_n_est_pas_un_texte(champ: ChampExtrait[str]) -> ChampExtrait[str]:
    """Un texte « 0 » se lit comme vide."""
    if isinstance(champ.valeur, str) and champ.valeur.strip() in ("0", "0.0", "0,0"):
        champ.valeur = None
        champ.source = None
        champ.citation = None
        champ.confiance = None
        champ.statut = "conflit" if champ.valeurs_en_conflit else "manquant"
    return champ


class DonationConsentie(BaseModel):
    """Une donation déjà consentie par une personne du foyer à un donataire. Avec réserve d'usufruit,
    la nue-propriété se valorise selon l'âge du donateur au jour de l'acte (art. 669 du CGI).
    """

    donateur: Literal["personne_1", "personne_2", "commun"] | None = None
    prenom: str | None = None
    nom: str | None = None
    lien: str | None = None
    date: str | None = None
    nature: Literal["don_manuel", "donation_simple", "donation_partage", "present_d_usage"] | None = None
    hors_part: bool | None = None
    reserve_usufruit: bool | None = None
    bien: str | None = None
    valeur: float | None = None
    droits_payes: float | None = None
    confiance: float | None = None
    source: Source | None = None
    statut: str = "extrait"
    part_du_bien_pct: float | None = None


class SituationFamiliale(BaseModel):
    situation_matrimoniale: ChampExtrait[str] = ChampExtrait()
    regime_matrimonial: ChampExtrait[str] = ChampExtrait()
    date_union: ChampExtrait[str] = ChampExtrait()
    lieu_union: ChampExtrait[str] = ChampExtrait()
    donation_entre_epoux: ChampExtrait[bool] = ChampExtrait()
    donation_entre_epoux_par: Literal["personne_1", "personne_2", "les_deux"] | None = None
    notaire_contrat: ChampExtrait[str] = ChampExtrait()
    personnes_a_charge: ChampExtrait[int] = ChampExtrait()
    nombre_enfants: ChampExtrait[int] = ChampExtrait()
    foyer_fiscal: FoyerFiscal = Field(default_factory=FoyerFiscal)
    enfants: list[dict] = Field(
        default_factory=list, description="prenom, date_naissance, a_charge, handicap, enfant_de, adoption, decede",
    )
    autres_proches: list[dict] = Field(
        default_factory=list, description="lien, prenom, nom, date_naissance, dossier_id, enfant_parent",
    )
    donations: list[DonationConsentie] = Field(default_factory=list)

    @field_validator("enfants", "autres_proches", mode="before")
    @classmethod
    def _que_des_personnes(cls, liste, info):
        """Une liste de personnes ne garde que des personnes."""
        if isinstance(liste, list):
            personnes = [x for x in (_sans_faux_prenom(e) for e in liste if isinstance(e, dict)) if x is not None]
            if info.field_name == "enfants":
                personnes = _enfants_sans_doublon(personnes)
            return [_un_seul_prenom_de_proche(e) for e in personnes]
        return liste

    @field_validator("situation_matrimoniale", "regime_matrimonial", "lieu_union", "notaire_contrat", mode="after")
    @classmethod
    def _pas_de_zero_en_texte(cls, champ: ChampExtrait[str]) -> ChampExtrait[str]:
        return _un_zero_n_est_pas_un_texte(champ)

    @field_validator("situation_matrimoniale", mode="after")
    @classmethod
    def _situation_dans_le_vocabulaire(cls, champ: ChampExtrait[str]) -> ChampExtrait[str]:
        """Range la situation dans sa forme canonique."""
        from calculateurs_charlie.texte.vocabulaires import normaliser

        if isinstance(champ.valeur, str):
            champ.valeur = normaliser("situation_matrimoniale", champ.valeur) or champ.valeur
        return champ

    @model_validator(mode="after")
    def _un_nombre_d_enfants_ne_peut_pas_etre_negatif(self) -> "SituationFamiliale":
        """Un nombre d'enfants négatif est rejeté."""
        champ = getattr(self, "nombre_enfants", None)
        valeur = getattr(champ, "valeur", None)
        if valeur is not None and valeur < 0:
            raise ValueError(
                "Le nombre d'enfants ne peut pas etre negatif : il commande les parts "
                "fiscales du foyer."
            )
        return self

    @model_validator(mode="after")
    def _un_celibataire_n_a_pas_de_regime(self) -> "SituationFamiliale":
        """Retire un régime qui ne fait que répéter une situation sans régime."""
        if not (self.regime_matrimonial.valeur or "").strip():
            return self
        du_regime = famille("situation_matrimoniale", self.regime_matrimonial.valeur)
        situation = famille("situation_matrimoniale", self.situation_matrimoniale.valeur)
        if du_regime is not None and du_regime == situation and situation not in SITUATIONS_AVEC_REGIME:
            self.regime_matrimonial = ChampExtrait()
        return self

    # Sans contrat, le régime légal s'applique : communauté réduite aux acquêts (art. 1400 C.
    # civ.) ou séparation des patrimoines du PACS (art. 515-5).
    @model_validator(mode="after")
    def _le_regime_legal_se_pre_pose(self) -> "SituationFamiliale":
        from calculateurs_charlie.texte.vocabulaires import regime_legal

        champ = self.regime_matrimonial
        situation = famille("situation_matrimoniale", self.situation_matrimoniale.valeur)
        legal = regime_legal(situation, self.date_union.valeur)
        if champ.statut == "defaut":
            if legal is None:
                import logging

                logging.getLogger(__name__).info(
                    "regime matrimonial : defaut retire, la situation n'en designe plus aucun",
                )
                self.regime_matrimonial = ChampExtrait()
            elif champ.valeur != legal:
                champ.valeur = legal
            return self
        if (
            legal is not None
            and champ.valeur is None
            and champ.statut == "manquant"
            and not champ.valeurs_en_conflit
        ):
            champ.valeur = legal
            champ.statut = "defaut"
        return self

    @model_validator(mode="after")
    def _le_nombre_d_enfants_se_pre_pose_depuis_la_liste(self) -> "SituationFamiliale":
        champ = self.nombre_enfants
        plancher = max(len(self.enfants), plancher_enfants_des_cases(self.foyer_fiscal) or 0)
        if champ.statut == "defaut":
            if plancher == 0:
                self.nombre_enfants = ChampExtrait()
            elif champ.valeur != plancher:
                champ.valeur = plancher
            self._la_parole_qui_dit_le_nombre_tenu_se_tait()
            return self
        if (
            plancher > 0
            and champ.valeur is None
            and champ.statut == "manquant"
            and not champ.valeurs_en_conflit
        ):
            champ.valeur = plancher
            champ.statut = "defaut"
        self._la_parole_qui_dit_le_nombre_tenu_se_tait()
        return self

    @model_validator(mode="after")
    def _un_enfant_sans_prenom_nourrit_le_nombre(self) -> "SituationFamiliale":
        """Un enfant sans prénom, ni nom, ni date de naissance ne compte que dans le nombre
        d'enfants.
        """
        anonymes = [e for e in self.enfants if enfant_anonyme(e)]
        if not anonymes:
            return self
        self.enfants = [e for e in self.enfants if not enfant_anonyme(e)]
        champ = self.nombre_enfants
        nommes = max(len(self.enfants), plancher_enfants_des_cases(self.foyer_fiscal) or 0)
        if champ.statut == "defaut" or (champ.valeur is None and champ.statut == "manquant"):
            champ.valeur = max(nommes, len(anonymes))
            if len(anonymes) > nommes:
                champ.statut = "extrait"
                citation = next((e.get("citation") for e in anonymes if e.get("citation")), None)
                if citation and not champ.citation:
                    champ.citation = str(citation)
                source = next((e.get("source") for e in anonymes if isinstance(e.get("source"), dict)), None)
                if source and champ.source is None:
                    try:
                        champ.source = Source.model_validate(source)
                    except ValueError:
                        pass
            elif champ.statut == "manquant":
                champ.statut = "defaut"
            self._la_parole_qui_dit_le_nombre_tenu_se_tait()
        return self

    def _la_parole_qui_dit_le_nombre_tenu_se_tait(self) -> None:
        champ = self.nombre_enfants
        if champ.valeur is None or champ.valeur_orale is None:
            return
        try:
            dit = int(float(str(champ.valeur_orale).strip()))
        except (TypeError, ValueError):
            return
        if dit == champ.valeur:
            champ.valeur_orale = champ.citation_orale = champ.source_orale = None

    @field_validator("autres_proches")
    @classmethod
    def _par_lien_puis_du_plus_age_au_plus_jeune(cls, proches: list[dict]) -> list[dict]:
        """Range les proches par lien, puis du plus âgé au plus jeune."""
        from calculateurs_charlie.texte.vocabulaires import rang_du_lien

        def _rang(p: dict) -> int:
            return rang_du_lien(p.get("lien"))

        par_lien = sorted(proches, key=_rang)
        sortie: list[dict] = []
        for rang in sorted({_rang(p) for p in par_lien}):
            sortie.extend(_aine_d_abord([p for p in par_lien if _rang(p) == rang]))
        return sortie

    @field_validator("enfants")
    @classmethod
    def _du_plus_age_au_plus_jeune(cls, enfants: list[dict]) -> list[dict]:
        """L'aîné d'abord."""
        return _aine_d_abord(enfants)


ENFANT_DE = ("commun", "personne_1", "personne_2")


def enfant_de(enfant: dict) -> str:
    """L'union dont vient un enfant de la fiche : « personne_1 », « personne_2 » ou « commun » (la
    valeur par défaut, quand la carte ne dit rien).
    """
    valeur = enfant.get("enfant_de") if isinstance(enfant, dict) else None
    return valeur if valeur in ENFANT_DE else "commun"


def _prenom_plie(texte) -> str:
    from calculateurs_charlie.texte.normalisation import sans_diacritiques

    return " ".join(sans_diacritiques(str(premier_prenom(texte) or "")).lower().split())


def est_un_petit_enfant(proche) -> bool:
    """Un proche dont le lien dit un petit-enfant, sous toutes ses formes (« Petit-enfant », «
    petit-fils », « petite-fille »).
    """
    from calculateurs_charlie.texte.vocabulaires import normaliser

    lien = proche.get("lien") if isinstance(proche, dict) else None
    return bool(lien) and normaliser("lien_avec_titulaire", str(lien)) == "Petit-enfant"


def descendants_de_l_enfant(situation, enfant: dict) -> list[dict]:
    """Les petits-enfants rattachés à un enfant de la fiche."""
    prenom = _prenom_plie(enfant.get("prenom") if isinstance(enfant, dict) else None)
    if not prenom:
        return []
    return [
        p for p in getattr(situation, "autres_proches", None) or []
        if est_un_petit_enfant(p) and _prenom_plie(p.get("enfant_parent")) == prenom
    ]


def enfants_de_la_personne(fiche: "FicheClient", rang: int) -> list[dict]:
    """Les enfants d'une personne du foyer : les enfants communs et les siens propres."""
    autre = "personne_2" if rang == 1 else "personne_1"
    return [e for e in fiche.situation_familiale.enfants or [] if enfant_de(e) != autre]


class LigneCarriere(BaseModel):
    """Une ligne du relevé de carrière : une année, un régime, le salaire ou revenu porté au compte.
    """

    annee: int
    regime: str | None = None
    nature: str | None = None
    revenu: float | None = None
    trimestres: int | None = None
    points: float | None = None
    a_confirmer: bool = False


class PeriodeCarriere(BaseModel):
    """Une activité antérieure de la carrière déclarée."""

    statut: str | None = None
    debut: str | None = None
    fin: str | None = None
    revenu_debut: float | None = None
    revenu_fin: float | None = None
    section: str | None = None
    intitule: str | None = None


class SituationProfessionnelle(BaseModel):
    profession: ChampExtrait[str] = ChampExtrait()
    ancienne_profession: ChampExtrait[str] = ChampExtrait()
    csp: ChampExtrait[str] = ChampExtrait()
    csp_detaillee: ChampExtrait[str] = ChampExtrait()
    caisse_liberale: ChampExtrait[str] = ChampExtrait()
    secteur_activite: ChampExtrait[str] = ChampExtrait()
    statut: ChampExtrait[str] = ChampExtrait()
    employeur: ChampExtrait[str] = ChampExtrait()
    date_retraite_envisagee: ChampExtrait[str] = ChampExtrait()
    niveau_etudes: ChampExtrait[str] = ChampExtrait()
    nom_source: str | None = None
    champs_plats_de_piece: dict[str, str] = Field(default_factory=dict)
    siret_employeur: str | None = None
    siren_employeur: str | None = None
    type_contrat: str | None = None
    hors_periode_essai: bool | None = None
    date_fin_contrat: str | None = None
    salaire_brut_annuel_contractuel: float | None = None
    periode_dernier_bulletin: str | None = None
    date_anciennete: str | None = None
    salaire_brut_mensuel: float | None = None
    salaire_net_mensuel: float | None = None
    net_imposable_mensuel: float | None = None
    net_social_mensuel: float | None = None
    cumul_net_imposable_annuel: float | None = None
    cumul_brut_annuel: float | None = None
    taux_prelevement_source: float | None = None
    epargne_salariale_dispositif: str | None = None
    epargne_salariale_montant_mensuel: float | None = None
    prevoyance_mutuelle_mensuelle: float | None = None
    retraite_complementaire_mensuelle: float | None = None
    trimestres_acquis: int | None = None
    trimestres_requis: int | None = None
    age_depart_taux_plein: str | None = None
    date_depart_taux_plein: str | None = None
    pension_estimee_annuelle: float | None = None
    date_effet_pension: str | None = None
    dernier_revenu_annuel_reporte: float | None = None
    points_agirc_arrco: float | None = None
    points_rci: float | None = None
    points_cnavpl: float | None = None
    section_liberale: str | None = None
    points_section: float | None = None
    points_section_asv: float | None = None
    date_releve_retraite: str | None = None
    carriere_annuelle: list[LigneCarriere] = Field(default_factory=list)
    denomination_entreprise: str | None = None
    siren_entreprise: str | None = None
    forme_entreprise: str | None = None
    regime_fiscal: str | None = None
    exercice_reference: int | None = None
    cloture_exercice: ChampExtrait[str] = ChampExtrait()
    chiffre_affaires_annuel: float | None = None
    resultat_net_annuel: float | None = None
    benefice_imposable_annuel: float | None = None
    capitaux_propres: float | None = None
    compte_courant_associe: float | None = None
    revenu_tns_annuel: float | None = None
    date_debut_activite: str | None = None
    revenu_debut_activite: float | None = None
    evolution_revenu_pct: float | None = None
    traitement_indiciaire_annuel: float | None = None
    categorie_fonction_publique: str | None = None
    carriere_anterieure: list["PeriodeCarriere"] = Field(default_factory=list)
    # Taux d'incapacité permanente, en % (art. L351-1-4 CSS : 20 % et plus, départ à 60 ans) ;
    # points C2P (art. L4163-7 du code du travail : 10 points pour un trimestre de majoration) ;
    # inaptitude reconnue (art. L351-7 CSS : taux plein à 62 ans).
    taux_incapacite_permanente_pct: float | None = None
    points_c2p: float | None = None
    inaptitude_reconnue: bool | None = None
    maintien_salaire_jours: int | None = None
    besoin_prevoyance_arret_mensuel: float | None = None
    besoin_prevoyance_invalidite_annuel: float | None = None
    besoin_prevoyance_deces_capital: float | None = None
    besoin_prevoyance_deces_revenu_annuel: float | None = None

    @field_validator(
        "profession", "ancienne_profession", "csp", "secteur_activite", "statut", "employeur",
        "niveau_etudes", mode="after",
    )
    @classmethod
    def _pas_de_zero_en_texte(cls, champ: ChampExtrait[str]) -> ChampExtrait[str]:
        return _un_zero_n_est_pas_un_texte(champ)

    @model_validator(mode="after")
    def _valeurs_lues_en_francais(self) -> "SituationProfessionnelle":
        """Range l'activité lue dans son vocabulaire."""
        from calculateurs_charlie.texte.vocabulaires import normaliser

        if self.statut.statut in ("extrait", "conflit"):
            _nettoyer_un_champ_lu(self.statut, lambda v: normaliser("statut", v))
        for champ, regle in ((self.profession, profession_lue), (self.employeur, avec_accents_surs)):
            if _lu_sur_une_piece(champ):
                _nettoyer_un_champ_lu(champ, regle)
        return self

    @field_validator("cloture_exercice", mode="after")
    @classmethod
    def _cloture_en_jour_et_mois(cls, champ: ChampExtrait[str]) -> ChampExtrait[str]:
        from calculateurs_charlie.cloture_exercice import normaliser

        if champ.valeur:
            champ.valeur = normaliser(champ.valeur) or champ.valeur
        return champ


class Revenus(BaseModel):
    annee_reference: ChampExtrait[int] = ChampExtrait()
    salaires_personne_1: ChampExtrait[float] = ChampExtrait()
    salaires_personne_2: ChampExtrait[float] = ChampExtrait()
    pensions_retraites: ChampExtrait[float] = ChampExtrait()
    pensions_personne_1: ChampExtrait[float] = ChampExtrait()
    pensions_personne_2: ChampExtrait[float] = ChampExtrait()
    revenus_fonciers: ChampExtrait[float] = ChampExtrait()
    # Régime foncier (art. 32 du CGI) : « Micro-foncier » (case 4BE, recettes brutes de 15 000 EUR
    # au plus, abattement de 30 %) ou « Réel » (case 4BA, déclaration 2044).
    regime_foncier: ChampExtrait[str] = ChampExtrait()
    recettes_foncieres_micro: ChampExtrait[float] = ChampExtrait()
    revenus_capitaux_mobiliers: ChampExtrait[float] = ChampExtrait()
    revenus_capitaux_mobiliers_imposables: ChampExtrait[float] = ChampExtrait()
    option_bareme_rcm: ChampExtrait[bool] = ChampExtrait()
    bic_bnc_ba: ChampExtrait[float] = ChampExtrait()
    revenu_brut_global: ChampExtrait[float] = ChampExtrait()
    revenu_imposable: ChampExtrait[float] = ChampExtrait()
    revenu_fiscal_reference: ChampExtrait[float] = ChampExtrait()
    nombre_parts: ChampExtrait[float] = ChampExtrait()
    avis_non_resident: ChampExtrait[bool] = ChampExtrait()
    impot_net: ChampExtrait[float] = ChampExtrait()
    # L'impôt brut sort du barème, avant la décote, l'abattement DOM, les réductions et les
    # crédits ; l'abattement DOM (art. 197, I, 3 du CGI) le diminue de 30 % (Guadeloupe,
    # Martinique, Réunion) ou de 40 % (Guyane, Mayotte), plafonné.
    impot_brut: ChampExtrait[float] = ChampExtrait()
    abattement_dom: ChampExtrait[float] = ChampExtrait()
    deduction_frais_professionnels: ChampExtrait[float] = ChampExtrait()
    abattement_pensions: ChampExtrait[float] = ChampExtrait()
    tmi: ChampExtrait[float] = ChampExtrait()
    taux_prelevement_source: ChampExtrait[float] = ChampExtrait()
    plus_values: ChampExtrait[float] = ChampExtrait()
    ifi: ChampExtrait[float] = ChampExtrait()
    date_avis: ChampExtrait[str] = ChampExtrait()
    reference_avis: ChampExtrait[str] = ChampExtrait()
    plafond_epargne_retraite: ChampExtrait[float] = ChampExtrait()
    plafond_epargne_retraite_personne_2: ChampExtrait[float] = ChampExtrait()
    pensions_alimentaires_versees: ChampExtrait[float] = ChampExtrait()
    pensions_alimentaires_percues: ChampExtrait[float] = ChampExtrait()
    deficit_foncier: ChampExtrait[float] = ChampExtrait()
    revenus_etrangers: ChampExtrait[float] = ChampExtrait()
    prestations_sociales: ChampExtrait[float] = ChampExtrait()
    revenus_non_imposables: ChampExtrait[float] = ChampExtrait()
    prelevements_sociaux: ChampExtrait[float] = ChampExtrait()
    reductions_credits_impot: ChampExtrait[float] = ChampExtrait()
    rubriques_avis: list[str] = Field(default_factory=list)
    dons_interet_general: ChampExtrait[float] = ChampExtrait()
    dons_aide_personnes: ChampExtrait[float] = ChampExtrait()
    dons_aide_personnes_releve: ChampExtrait[float] = ChampExtrait()
    emploi_domicile_depenses: ChampExtrait[float] = ChampExtrait()
    frais_garde_enfants: ChampExtrait[float] = ChampExtrait()
    hebergement_dependance: ChampExtrait[float] = ChampExtrait()
    souscriptions_pme: ChampExtrait[float] = ChampExtrait()
    souscriptions_fcpi: ChampExtrait[float] = ChampExtrait()
    souscriptions_fip: ChampExtrait[float] = ChampExtrait()
    versements_per_personne_1: ChampExtrait[float] = ChampExtrait()
    versements_per_personne_2: ChampExtrait[float] = ChampExtrait()

    @model_validator(mode="after")
    def _une_annee_n_est_pas_un_ifi(self) -> "Revenus":
        """Une année lue comme un montant d'IFI est retirée."""
        ifi, annee = self.ifi, self.annee_reference.valeur
        try:
            annee = int(annee) if annee is not None else None
        except (TypeError, ValueError):
            annee = None
        valeur = ifi.valeur
        if (
            annee is not None and isinstance(valeur, (int, float)) and float(valeur).is_integer()
            and int(valeur) in (annee, annee + 1) and ifi.statut not in ("valide", "corrige")
        ):
            self.ifi = ChampExtrait()
        return self

    @model_validator(mode="after")
    def _les_bornes_fiscales(self) -> "Revenus":
        """Retire une valeur fiscale hors de sa borne : parts (art. 194 et 195 du CGI), revenu
        imposable et revenu fiscal de référence jamais négatifs (art. 156 du CGI).
        """

        def ecarter(champ: ChampExtrait) -> None:
            if champ.statut in ("valide", "corrige") or champ.valeur is None:
                return
            valeur, source, citation = champ.valeur, champ.source, champ.citation
            champ.valeur, champ.source, champ.citation, champ.preuve = None, None, None, None
            champ.confiance, champ.certitude = None, None
            champ.statut = "conflit" if champ.valeurs_en_conflit else "manquant"
            if not any(e.valeur == valeur for e in champ.valeurs_ecartees):
                champ.valeurs_ecartees.append(ValeurEcartee(valeur=valeur, source=source, citation=citation))

        def nombre(champ: ChampExtrait) -> float | None:
            v = champ.valeur
            return float(v) if isinstance(v, (int, float)) and not isinstance(v, bool) else None

        parts = nombre(self.nombre_parts)
        if parts is not None and not (1 <= parts <= 15 and abs(parts * 4 - round(parts * 4)) < 1e-6):
            ecarter(self.nombre_parts)
        for champ in (self.revenu_imposable, self.revenu_fiscal_reference):
            montant = nombre(champ)
            if montant is not None and montant < 0:
                ecarter(champ)
        impot, rfr = nombre(self.impot_net), nombre(self.revenu_fiscal_reference)
        if impot is not None and rfr is not None and impot > rfr:
            ecarter(self.impot_net)
            ecarter(self.revenu_fiscal_reference)
        self._l_impot_n_est_pas_une_autre_rubrique(ecarter)
        self._des_capitaux_mobiliers_dans_le_rfr(ecarter)
        return self

    def _des_capitaux_mobiliers_dans_le_rfr(self, ecarter) -> None:
        """Retire des capitaux mobiliers supérieurs au revenu fiscal de référence."""
        from calculateurs_charlie.texte.plausibilite_fiscale import rcm_plausibles

        rcm, rfr = self.revenus_capitaux_mobiliers, self.revenu_fiscal_reference
        if rcm.source is None or rfr.source is None or rcm.source.document_id != rfr.source.document_id:
            return
        if not all(isinstance(c.valeur, (int, float)) and not isinstance(c.valeur, bool) for c in (rcm, rfr)):
            return
        if not rcm_plausibles(rcm.valeur, rfr.valeur):
            ecarter(rcm)

    def _l_impot_n_est_pas_une_autre_rubrique(self, ecarter) -> None:
        """Retire un montant d'impôt lu à la place d'une autre rubrique."""
        from calculateurs_charlie.schemas.avis_imposition import est_un_avis
        from calculateurs_charlie.texte.plausibilite_fiscale import impot_confondu

        def lues_sur(_document_id: str | None) -> dict:
            champs = {
                "salaires_personne_1": self.salaires_personne_1, "salaires_personne_2": self.salaires_personne_2,
                "reductions_credits_impot": self.reductions_credits_impot,
                "revenu_fiscal_reference": self.revenu_fiscal_reference,
                "revenu_imposable": self.revenu_imposable, "revenu_brut_global": self.revenu_brut_global,
            }
            return {
                nom: c.valeur for nom, c in champs.items()
                if c.source is not None and est_un_avis(c.source.type_piece)
                and isinstance(c.valeur, (int, float)) and not isinstance(c.valeur, bool)
            }

        champ = self.impot_net
        source = champ.source
        if (
            isinstance(champ.valeur, (int, float)) and not isinstance(champ.valeur, bool)
            and source is not None and est_un_avis(source.type_piece)
            and impot_confondu(champ.valeur, lues_sur(source.document_id))
        ):
            ecarter(champ)
        propositions = [
            c for c in champ.sources_en_conflit
            if c.source is not None and est_un_avis(c.source.type_piece)
            and isinstance(c.valeur, (int, float)) and not isinstance(c.valeur, bool)
            and impot_confondu(c.valeur, lues_sur(c.source.document_id))
        ]
        if propositions:
            champ.sources_en_conflit = [c for c in champ.sources_en_conflit if c not in propositions]
            confondues = [c.valeur for c in propositions]
            champ.valeurs_en_conflit = [v for v in champ.valeurs_en_conflit if v not in confondues]
            if champ.statut == "conflit" and not champ.valeurs_en_conflit:
                champ.statut = "extrait" if champ.valeur is not None else "manquant"
            for c in propositions:
                if not any(e.valeur == c.valeur for e in champ.valeurs_ecartees):
                    champ.valeurs_ecartees.append(ValeurEcartee(valeur=c.valeur, source=c.source))


_HORS_DESIGNATION_AVOIR = frozenset({
    "type", "type_deduit", "titulaire", "titulaire_nom", "confiance", "source", "statut",
    "citation", "certitude", "justifie_a_la_main", "justificatif_choix", "champs_de_piece",
})
_AVOIR_SANS_DESIGNATION = AvoirFinancier().model_dump(exclude=_HORS_DESIGNATION_AVOIR)


def avoir_lu_sans_rien_qui_le_designe(ligne: AvoirFinancier) -> bool:
    """Un « Autre placement » lu sans rien qui le désigne."""
    if ligne.statut in ("corrige", "valide") or ligne.type != "autre":
        return False
    porte = ligne.model_dump(exclude=_HORS_DESIGNATION_AVOIR)
    return porte == _AVOIR_SANS_DESIGNATION


class Couverture(BaseModel):
    """Contrat de prévoyance, mutuelle ou garantie emprunteur du foyer."""

    type: str | None = None
    assureur: str | None = None
    reference: str | None = None
    identifiants_crm: list[str] = Field(default_factory=list)
    souscription: str | None = None
    souscripteur: str | None = None
    assure_nom: str | None = None
    date_effet: str | None = None
    cotisation_annuelle: float | None = None
    beneficiaires: str | None = None
    ayants_droit: str | None = None
    garanties: list[dict] = Field(default_factory=list)
    confiance: float | None = None
    source: Source | None = None
    statut: str = "extrait"
    opportunite_id: str | None = None
    citation: str | None = None
    certitude: CertitudeLue = None
    montants_ecartes: dict[str, list[ValeurEcartee]] = Field(default_factory=dict)
    montants_en_conflit: dict[str, list[Any]] = Field(default_factory=dict)
    sources_en_conflit: dict[str, list[ValeurEcartee]] = Field(default_factory=dict)
    montants_refuses: dict[str, list[Any]] = Field(default_factory=dict)
    champs_de_piece: list[str] = Field(default_factory=list)


class IfiDeclare(BaseModel):
    """Agrégats de la déclaration d'IFI."""

    annee: int | None = None
    patrimoine_brut: float | None = None
    total_dettes: float | None = None
    patrimoine_net_taxable: float | None = None
    reduction_dons: float | None = None
    source: Source | None = None


class FluxRecurrent(BaseModel):
    """Fait patrimonial établi par les mouvements récurrents d'un relevé de compte."""

    nature: str | None = None
    libelle: str | None = None
    montant_mensuel: float | None = None
    sens: str | None = None
    occurrences: int | None = None
    source: Source | None = None
    montant_annuel: float | None = None
    periodicite: Literal["mensuelle", "trimestrielle", "semestrielle", "annuelle", "ponctuelle"] | None = None
    montant_periodique: float | None = None
    indexation_annuelle_pct: float | None = None
    date_debut: str | None = None
    date_fin: str | None = None
    jusqu_au_depart_en_retraite: bool | None = None
    personne: Literal["personne_1", "personne_2", "commun"] | None = None
    montant_imposable_annuel: float | None = None
    frais_reels_annuels: float | None = None


NATURES_PRET: dict[str, tuple[str, str]] = {
    "residence_principale": ("Prêt résidence principale", "immobilier"),
    "residence_secondaire": ("Prêt résidence secondaire", "immobilier"),
    "locatif": ("Prêt immobilier locatif", "immobilier"),
    "travaux": ("Prêt travaux", "immobilier"),
    "relais": ("Prêt relais", "immobilier"),
    "taux_zero": ("Prêt à taux zéro", "immobilier"),
    "action_logement": ("Prêt Action Logement", "immobilier"),
    "scpi": ("Prêt d'acquisition de SCPI", "immobilier"),
    "automobile": ("Prêt automobile", "consommation"),
    "personnel": ("Prêt personnel", "consommation"),
    "renouvelable": ("Crédit renouvelable", "consommation"),
    "etudiant": ("Prêt étudiant", "consommation"),
    "in_fine_adosse": ("Prêt in fine adossé", "in_fine"),
    "lombard": ("Crédit lombard", "autre"),
    "decouvert": ("Découvert bancaire", "autre"),
    "rachat_credits": ("Rachat de crédits", "autre"),
    "acquisition_parts": ("Prêt d'acquisition de parts ou d'actions", "professionnel"),
    "installation": ("Prêt d'installation professionnelle", "professionnel"),
}


class Credit(BaseModel):
    # `professionnel` : hors du passif IFI sauf actif imposable financé (CGI art. 974) ;
    # `dette_familiale` : déductibilité à l'IFI encadrée (CGI art. 974, II).
    type: Literal[
        "immobilier", "consommation", "in_fine", "autre", "engagement",
        "professionnel", "dette_fiscale", "dette_familiale",
    ] = "autre"
    preteur: str | None = None
    preteur_du_couple: Literal["personne_1", "personne_2"] | None = None
    reference: str | None = None
    identifiants_crm: list[str] = Field(default_factory=list)
    emprunteurs: str | None = None
    objet_financement: str | None = None
    bien_finance: str | None = None
    nature_taux: str | None = None
    capital_initial: float | None = None
    capital_restant_du: float | None = None
    date_capital_restant_du: str | None = None
    date_debut: str | None = None
    mensualite: float | None = None
    mensualite_hors_assurance: float | None = None
    periodicite_echeance: Literal[
        "mensuelle", "trimestrielle", "semestrielle", "annuelle"
    ] | None = None
    cout_assurance_mensuel: float | None = None
    quotite_assuree_pct_1: float | None = None
    quotite_assuree_pct_2: float | None = None
    taux_nominal: float | None = None
    taeg: float | None = None
    date_fin: str | None = None
    duree_mois: int | None = None
    garanties: list[str] = Field(default_factory=list)
    confiance: float | None = None
    source: Source | None = None
    statut: str = "extrait"
    citation: str | None = None
    certitude: CertitudeLue = None
    montants_ecartes: dict[str, list[ValeurEcartee]] = Field(default_factory=dict)
    montants_en_conflit: dict[str, list[Any]] = Field(default_factory=dict)

    justificatif_document_id: str | None = None
    justifie_a_la_main: bool = False
    justificatif_choix: dict[str, str] | None = None
    sources_en_conflit: dict[str, list[ValeurEcartee]] = Field(default_factory=dict)
    montants_refuses: dict[str, list[Any]] = Field(default_factory=dict)
    champs_de_piece: list[str] = Field(default_factory=list)
    type_pret: Literal[
        "echeances_constantes", "taux_revisable", "constantes_hors_assurance", "in_fine",
        "paliers", "renouvelable", "non_amortissable",
    ] | None = None
    convention_taux: Literal["proportionnel", "actuariel"] | None = None
    taux_assurance_pct: float | None = None
    assiette_assurance: Literal["capital_initial", "capital_restant"] | None = None
    differe_type: Literal["aucun", "partiel", "total"] | None = None
    differe_mois: int | None = None
    frais_dossier: float | None = None
    frais_garantie: float | None = None
    taea: float | None = None
    montant_engagement: float | None = None
    suivi_cabinet: Literal["cabinet", "ailleurs", "non_significatif"] | None = None
    nature_pret: Literal[
        "residence_principale", "residence_secondaire", "locatif", "travaux", "relais", "taux_zero",
        "action_logement", "scpi", "automobile", "personnel", "renouvelable", "etudiant",
        "in_fine_adosse", "lombard", "decouvert", "rachat_credits", "acquisition_parts", "installation",
    ] | None = None

    @model_validator(mode="after")
    def _la_nature_du_pret_donne_son_type(self) -> "Credit":
        if self.nature_pret and self.type == "autre":
            parent = NATURES_PRET.get(self.nature_pret, (None, "autre"))[1]
            if parent != "autre":
                self.type = parent
        return self

    @field_validator("garanties", mode="before")
    @classmethod
    def _garanties_en_liste(cls, valeur):
        """Sépare des garanties écrites d'une traite."""
        if valeur is None:
            return []
        if isinstance(valeur, str):
            return [g.strip() for g in re.split(r"[;,]", valeur) if g.strip()]
        return [g.strip() for g in valeur if isinstance(g, str) and g.strip()]

    @model_validator(mode="after")
    def _une_garantie_est_un_engagement(self) -> "Credit":
        if self.statut in ("corrige", "valide"):
            return self
        from calculateurs_charlie.texte.engagements import se_lit_comme_un_engagement

        if se_lit_comme_un_engagement(self):
            self.type = "engagement"
        return self


class EstimationDvf(BaseModel):
    """Estimation d'un bien par les ventes de la commune (base DVF)."""

    source: Literal["dvf"] = "dvf"
    niveau_preuve: Literal["estime"] = "estime"
    valeur: float | None = None
    prix_m2_median: float | None = None
    nombre_ventes: int = 0
    type_local: str
    surface: float
    code_insee: str
    commune: str | None = None
    premiere_vente: str | None = None
    derniere_vente: str | None = None
    calcule_le: str


class BienImmobilier(BaseModel):
    # `bois_forets` : exonérés aux trois quarts à l'IFI et en transmission (CGI art. 976 et 793) ;
    # `biens_ruraux` : exonérations partielles ; `local_professionnel` : bien professionnel
    # possible à l'IFI (CGI art. 975).
    nature: Literal[
        "residence_principale", "residence_secondaire", "locatif", "scpi", "parts_sci", "autre",
        "terrain", "bois_forets", "biens_ruraux", "local_professionnel",
    ] = "autre"
    adresse: str | None = None
    proprietaire: str | None = None
    societe_detentrice: str | None = None
    type_locaux: str | None = None
    references_cadastrales: str | None = None
    reference_contrat: str | None = None
    identifiants_crm: list[str] = Field(default_factory=list)
    clos_le: str | None = None
    opportunite_id: str | None = None
    societe_gestion: str | None = None
    notaire_acte: str | None = None
    valeur_estimee: float | None = None
    surface_habitable: float | None = None
    code_insee: str | None = None
    estimation_dvf: EstimationDvf | None = None
    valeur_locative_cadastrale: float | None = None
    taxe_fonciere_annuelle: float | None = None
    annee_taxe: int | None = None
    mode_detention: str | None = None
    detention_couple_proposee: str | None = None
    detention_couple_motif: str | None = None
    detention_couple: str | None = None
    part_personne_1_pct: float | None = None
    revenus_locatifs_annuels: float | None = None
    date_acquisition: str | None = None
    montant_acquisition: float | None = None
    # Un bien reçu par succession, donation ou legs reste propre sous une communauté d'acquêts (C.
    # civ. art. 1405).
    acquis_a_titre_gratuit: bool | None = None
    rendement_annuel_pct: float | None = None
    confiance: float | None = None
    source: Source | None = None
    statut: str = "extrait"
    citation: str | None = None
    certitude: CertitudeLue = None
    projet_cession: str | None = None
    montants_ecartes: dict[str, list[ValeurEcartee]] = Field(default_factory=dict)
    montants_en_conflit: dict[str, list[Any]] = Field(default_factory=dict)

    justificatif_document_id: str | None = None
    justifie_a_la_main: bool = False
    justificatif_choix: dict[str, str] | None = None
    sources_en_conflit: dict[str, list[ValeurEcartee]] = Field(default_factory=dict)
    montants_refuses: dict[str, list[Any]] = Field(default_factory=dict)
    champs_de_piece: list[str] = Field(default_factory=list)
    date_estimation: str | None = None
    revalorisation_annuelle_pct: float | None = None
    frais_acquisition: float | None = None
    date_achevement: str | None = None
    dispositif_fiscal: str | None = None
    dpe_classe: Literal["A", "B", "C", "D", "E", "F", "G"] | None = None
    dpe_date: str | None = None
    cession_programmee_date: str | None = None
    cession_programmee_montant: float | None = None
    suivi_cabinet: Literal["cabinet", "ailleurs", "non_significatif"] | None = None
    horizon: Literal["court", "moyen", "long"] | None = None
    disponibilite: Literal["immediate", "disponible", "differee"] | None = None
    risque: Literal["sans_risque", "defensif", "equilibre", "dynamique", "offensif"] | None = None
    # Un bien détenu en nue-propriété se valorise selon l'âge de l'usufruitier (art. 669 du CGI).
    date_naissance_usufruitier: str | None = None
    pinel_engagement_initial_ans: int | None = None
    pinel_prorogations: int | None = None
    travaux_amelioration: float | None = None
    amortissement_annuel: float | None = None
    valeur_mobilier: float | None = None
    charges_annuelles: float | None = None
    # Charges annuelles pour le bien entier ; les travaux de construction et d'agrandissement ne
    # se déduisent pas (CGI art. 31).
    charges_copropriete_annuelles: float | None = None
    assurance_pno_annuelle: float | None = None
    frais_gestion_annuels: float | None = None
    travaux_annuels: float | None = None
    valeurs_datees: list[ValeurDatee] = Field(default_factory=list)

    @field_validator("dpe_classe", mode="before")
    @classmethod
    def _classe_dpe_en_lettre(cls, valeur):
        """« classe d », « D » -> « D » ; None pour ce qui n'est pas une lettre de A à G."""
        from calculateurs_charlie.patrimoine_analyse import classe_dpe

        return classe_dpe(valeur)


class PersonneDeSociete(BaseModel):
    """Base des personnes rattachées à une société : dirigeants et associés."""

    model_config = {"extra": "allow"}

    id: str | None = None
    nom: str | None = None
    prenom: str | None = None

    @field_validator("prenom", mode="after")
    @classmethod
    def _un_seul_prenom(cls, valeur: str | None) -> str | None:
        """Un seul prénom, comme sur l'état civil."""
        return un_seul_prenom(valeur)

    siren: str | None = None
    nationalite: str | None = None; pays_residence_fiscale: str | None = None; numero_fiscal: str | None = None
    email: str | None = None
    telephone: str | None = None
    dossier_id: str | None = None
    personne_politiquement_exposee: ChampExtrait[bool] = ChampExtrait()
    ppe_precision: ChampExtrait[str] = ChampExtrait()
    pays_a_risque_rapproches: list[str] = Field(default_factory=list)


class Dirigeant(PersonneDeSociete):
    """Un dirigeant déclaré au Kbis."""

    qualite: str | None = None
    date_naissance: str | None = None
    mois_naissance: str | None = None
    lieu_naissance: str | None = None
    nationalite: str | None = None
    domicile: str | None = None


_SOURCE_DEDUITE = "derivation"


class Associe(PersonneDeSociete):
    """Un associé et sa quote-part."""

    parts: int | None = None
    pourcentage: float | None = None
    apport: float | None = None
    droit: Literal["pleine_propriete", "nue_propriete", "usufruit"] | None = None
    date_naissance: str | None = None
    nationalite: str | None = None
    pourcentage_droits_vote: float | None = None
    modalite_controle: str | None = None
    date_entree_be: str | None = None
    beneficiaire_effectif: bool | None = None
    pays_residence: str | None = None
    numero_fiscal: str | None = None
    us_person: ChampExtrait[bool] = ChampExtrait()
    compte_courant: float | None = None
    dividendes_annuels: float | None = None

    @model_validator(mode="after")
    def _us_person_deduite(self):
        """US person déduite de la nationalité ou de la résidence."""
        from calculateurs_charlie.personne_morale import us_person_deduite

        champ = self.us_person
        source = champ.source
        deduite_avant = (
            champ.statut == "extrait" and source is not None and source.document_id == _SOURCE_DEDUITE
        )
        vide = champ.valeur is None and champ.statut == "manquant" and not champ.valeurs_en_conflit
        if not (vide or deduite_avant):
            return self
        valeur = us_person_deduite(self.nationalite, self.pays_residence)
        if valeur is None:
            if deduite_avant:
                self.us_person = ChampExtrait()
            return self
        from calculateurs_charlie.schemas.commun import Preuve

        residence_us = valeur and us_person_deduite(None, self.pays_residence) is True
        self.us_person = ChampExtrait(
            valeur=valeur,
            statut="extrait",
            source=Source(document_id=_SOURCE_DEDUITE),
            preuve=Preuve(origine="déduit de la résidence" if residence_us else "déduit de la nationalité"),
        )
        return self


class Interlocuteur(PersonneDeSociete):
    """Un autre interlocuteur de la société."""

    fonction: str | None = None


class ProvenanceRegistre(BaseModel):
    """Ce qu'un registre des entreprises a renseigné sur la société, et quand."""

    source: str
    libelle: str | None = None
    consulte_le: str | None = None
    mis_a_jour_le: str | None = None
    niveau_preuve: str = "agrege"
    valeurs: dict[str, Any] = Field(default_factory=dict)
    ecarts: list[dict[str, Any]] = Field(default_factory=list)

    def vigilances(self) -> list[tuple[tuple[str, ...], str]]:
        """Les mêmes phrases, chacune avec sa clé."""
        vigilances: list[tuple[tuple[str, ...], str]] = []
        if self.valeurs.get("cessee"):
            date_cessation = str(self.valeurs.get("date_cessation") or "")
            quand = _date_fr(date_cessation)
            vigilances.append((
                ("cessee", date_cessation),
                f"société cessée au registre{f' depuis le {quand}' if quand else ''}",
            ))
        vues: set[str] = set()
        for evenement in self.valeurs.get("evenements") or []:
            if not isinstance(evenement, dict) or not evenement.get("vigilance"):
                continue
            famille = evenement.get("famille") or ""
            if famille in vues:
                continue
            vues.add(famille)
            quoi = evenement.get("detail") or evenement.get("libelle") or "annonce"
            jour = str(evenement.get("date") or "")
            vigilances.append((
                ("bodacc", famille, jour, str(quoi)),
                f"{quoi} (BODACC du {_date_fr(evenement.get('date'))})",
            ))
        for changement in self.valeurs.get("changements") or []:
            if not isinstance(changement, dict) or not changement.get("detail"):
                continue
            jour = str(changement.get("date") or "")
            vigilances.append((
                ("changement", str(changement.get("nature") or ""), jour, str(changement["detail"])),
                f"{changement['detail']} (registre lu le {_date_fr(jour)})",
            ))
        return vigilances


class SocieteDuDirigeant(BaseModel):
    """Une société que le registre rend pour un membre du foyer, et sa qualité."""

    siren: str
    qualite: str | None = None
    denomination: str | None = None
    ajoutee_par: str | None = None


class ActeEnAttenteDeSociete(BaseModel):
    """Un acte au nom d'une SCI inconnue de la fiche."""

    denomination: str
    adresse_bien: str | None = None
    acte: dict[str, Any] = Field(default_factory=dict)
    source: Source | None = None
    etat: Literal["a_chercher", "introuvable", "incertain", "rattache"] = "a_chercher"
    cherche_le: str | None = None
    siren: str | None = None


class RechercheDirigeant(BaseModel):
    """Les sociétés d'un membre du foyer, cherchées au registre comme dirigeant."""

    personne: str
    cle: str
    libelle: str | None = None
    source: str = "registre_public"
    consulte_le: str | None = None
    societes: list[SocieteDuDirigeant] = Field(default_factory=list)


class Societe(BaseModel):
    """Société détenue par le foyer (SCI, holding...), issue des statuts et/ou du Kbis."""

    denomination: str | None = None
    forme: str | None = None
    regime_fiscal: str | None = None
    siren: str | None = None
    siret: str | None = None
    numero_rcs: str | None = None
    capital_social: MontantSaisi = None
    siege: str | None = None
    gerant: str | None = None
    objet_social: str | None = None
    code_ape: str | None = None
    activite: str | None = None
    numero_lei: str | None = None; activites_annexes: str | None = None
    date_immatriculation: str | None = None
    date_creation: str | None = None
    date_extrait_kbis: str | None = None
    date_declaration_be: str | None = None
    forme_declaration_be: str | None = None
    liquidation: str | None = None
    cloture_exercice: str | None = None
    exercice_reference: int | None = None
    chiffre_affaires_annuel: MontantSaisi = None
    resultat_net_annuel: MontantSaisi = None
    capitaux_propres: MontantSaisi = None
    tresorerie: MontantSaisi = None
    compte_courant_associe: MontantSaisi = None
    dettes_financieres: MontantSaisi = None
    total_dettes: MontantSaisi = None
    total_bilan: MontantSaisi = None
    associes: list[Associe] = Field(default_factory=list)
    dirigeants: list[Dirigeant] = Field(default_factory=list)
    interlocuteurs: list[Interlocuteur] = Field(default_factory=list)
    signataire_id: str | None = None
    confiance: float | None = None
    source: Source | None = None
    registre: ProvenanceRegistre | None = None
    siege_normalise: AdresseNormalisee | None = None
    statut: str = "extrait"
    citation: str | None = None
    certitude: CertitudeLue = None
    projet_cession: str | None = None
    montants_ecartes: dict[str, list[ValeurEcartee]] = Field(default_factory=dict)
    montants_en_conflit: dict[str, list[Any]] = Field(default_factory=dict)

    justificatif_document_id: str | None = None
    justifie_a_la_main: bool = False
    sources_en_conflit: dict[str, list[ValeurEcartee]] = Field(default_factory=dict)
    montants_refuses: dict[str, list[Any]] = Field(default_factory=dict)
    champs_de_piece: list[str] = Field(default_factory=list)
    champs_corriges: list[str] | None = None
    # Une holding animatrice anime son groupe : ses titres peuvent être des biens professionnels
    # (CGI art. 975 et BOI-PAT-IFI-30-10-40).
    holding: str | None = None
    nature_activite: str | None = None
    nombre_titres: int | None = None
    effectif_salaries: int | None = None
    valeur_estimee: float | None = None
    date_estimation: str | None = None
    methode_valorisation: str | None = None
    hypothese_valorisation: str | None = None
    revalorisation_annuelle_pct: float | None = None
    dividendes_annuels: float | None = None
    # Engagement de conservation Dutreil : à la succession, 75 % de la valeur des titres sont
    # exonérés (art. 787 B du CGI).
    engagement_dutreil: bool | None = None
    etablissements: str | None = None
    convention_collective: str | None = None

    @field_validator("cloture_exercice", mode="before")
    @classmethod
    def _cloture_en_jour_et_mois(cls, valeur):
        from calculateurs_charlie.cloture_exercice import normaliser

        if valeur in (None, ""):
            return None
        return normaliser(valeur) or str(valeur)


class NiveauVigilanceCrm(BaseModel):

    niveau: str | None = None
    date: str | None = None
    crm: str | None = None


class CartographieCrm(BaseModel):
    reponses: dict[str, str] = Field(default_factory=dict)
    commentaire: str | None = None
    crm: str | None = None
    score: float | None = None


class Lcbft(BaseModel):
    residences_fiscales: ChampExtrait[str] = ChampExtrait()
    us_person: ChampExtrait[bool] = ChampExtrait()
    tin_us: ChampExtrait[str] = ChampExtrait()
    numero_fiscal_etranger: ChampExtrait[str] = ChampExtrait()
    personne_politiquement_exposee: ChampExtrait[bool] = ChampExtrait()
    ppe_precision: ChampExtrait[str] = ChampExtrait()
    origine_des_fonds: ChampExtrait[str] = ChampExtrait()
    capacite_juridique: ChampExtrait[str] = ChampExtrait()
    objet_relation: ChampExtrait[str] = ChampExtrait()
    origine_du_patrimoine: ChampExtrait[str] = ChampExtrait()
    beneficiaire_effectif: ChampExtrait[str] = ChampExtrait()
    ppe_lien: ChampExtrait[str] = ChampExtrait()
    montant_operations: ChampExtrait[str] = ChampExtrait()
    frequence_operations: ChampExtrait[str] = ChampExtrait()
    mode_paiement: ChampExtrait[str] = ChampExtrait()
    reponses_controle: dict = Field(default_factory=dict)

    niveau_crm: NiveauVigilanceCrm | None = None
    cartographie_crm: CartographieCrm | None = None

    controle_revu_le: str | None = None
    controle_revu_par: str | None = None

    @model_validator(mode="after")
    def _defauts_du_cabinet(self):
        if isinstance(self.reponses_controle, dict) and "ppe" in self.reponses_controle:
            ancienne = str(self.reponses_controle.get("ppe") or "").strip().lower()
            champ = self.personne_politiquement_exposee
            libre = champ.statut in ("manquant", "defaut") and not champ.valeurs_en_conflit
            if ancienne == "oui" and champ.valeur is not True and libre:
                champ.valeur = True
                champ.statut = "corrige"
            if ancienne != "oui" or champ.valeur is True:
                self.reponses_controle = {k: v for k, v in self.reponses_controle.items() if k != "ppe"}
        if isinstance(self.reponses_controle, dict) and CRITERE_LIE_PPE in self.reponses_controle:
            ancienne = str(self.reponses_controle.get(CRITERE_LIE_PPE) or "").strip().lower()
            if ancienne != "oui" or self.poser_le_lien_ppe():
                self.reponses_controle = {
                    k: v for k, v in self.reponses_controle.items() if k != CRITERE_LIE_PPE
                }
        for champ in (self.us_person, self.personne_politiquement_exposee):
            if champ.valeur is None and champ.statut == "manquant" and not champ.valeurs_en_conflit:
                champ.valeur = False
                champ.statut = "defaut"
        for champ, defaut in (
            (self.origine_des_fonds, ORIGINE_DES_FONDS_PAR_DEFAUT),
            (self.residences_fiscales, RESIDENCE_FISCALE_PAR_DEFAUT),
            (self.capacite_juridique, CAPACITE_JURIDIQUE_PAR_DEFAUT),
            (self.origine_du_patrimoine, ORIGINE_DU_PATRIMOINE_PAR_DEFAUT),
            (self.mode_paiement, MODE_PAIEMENT_PAR_DEFAUT),
        ):
            if champ.valeur is None and champ.statut == "manquant" and not champ.valeurs_en_conflit:
                champ.valeur = defaut
                champ.statut = "defaut"
        if self.mode_paiement.statut == "defaut" and self.mode_paiement.valeur != MODE_PAIEMENT_PAR_DEFAUT:
            self.mode_paiement.valeur = MODE_PAIEMENT_PAR_DEFAUT
        return self


    def poser_le_lien_ppe(self) -> bool:
        """Reporte un lien avec une personne politiquement exposée à la question correspondante."""
        champ, lien = self.personne_politiquement_exposee, self.ppe_lien
        libre = champ.statut in ("manquant", "defaut") and not champ.valeurs_en_conflit
        if champ.valeur is not True and not libre:
            return False
        if champ.valeur is not True:
            champ.valeur, champ.statut = True, "corrige"
        texte = str(lien.valeur or "").strip()
        if not texte:
            lien.valeur, lien.statut = LIEN_PPE_REPRIS, "corrige"
            return True
        return lien_ppe_lu(texte) != LIEN_PPE_CLIENT


CRITERE_LIE_PPE = "lie_ppe"
LIEN_PPE_REPRIS = "Un proche ou un associé"

LIEN_PPE_CLIENT = "client"
LIEN_PPE_PROCHE = "proche"

_LE_CLIENT_LUI_MEME = re.compile(r"\b(?:lui|elle|moi|soi|eux|elles)\s*-?\s*memes?\b|\bpersonnellement\b")
_UN_PROCHE = frozenset({
    "conjoint", "conjointe", "epoux", "epouse", "mari", "femme", "compagnon", "compagne", "concubin",
    "concubine", "pacs", "partenaire", "enfant", "enfants", "fils", "fille", "pere", "mere", "parent",
    "parents", "frere", "soeur", "gendre", "bru", "oncle", "tante", "neveu", "niece", "cousin",
    "cousine", "associe", "associee", "associes", "affaires", "proche", "proches", "famille",
    "familial", "familiale", "collaborateur", "collaboratrice",
})


def lien_ppe_lu(texte: object) -> str | None:
    """`LIEN_PPE_CLIENT`, `LIEN_PPE_PROCHE`, ou None quand le texte ne tranche pas."""
    plat = unicodedata.normalize("NFKD", str(texte or "").lower().replace("œ", "oe"))
    plat = "".join(c for c in plat if not unicodedata.combining(c))
    client = bool(_LE_CLIENT_LUI_MEME.search(plat))
    proche = bool(_UN_PROCHE & set(re.findall(r"[a-z]+", plat)))
    if client != proche:
        return LIEN_PPE_CLIENT if client else LIEN_PPE_PROCHE
    return None


ORIGINE_DES_FONDS_PAR_DEFAUT = "Revenus d'activité, Épargne constituée"
ORIGINE_DES_FONDS_RETRAITE = "Pensions de retraite, Épargne constituée"
ORIGINE_DES_FONDS_CAPITAL = "Dividendes et revenus du capital, Épargne constituée"
ORIGINE_DES_FONDS_FONCIERS = "Revenus fonciers (loyers), Épargne constituée"
ORIGINE_DES_FONDS_MINEUR = "Épargne constituée"
ORIGINE_DES_FONDS_SOCIETE = "Résultats de l'activité, Trésorerie de la société"
ORIGINE_DU_PATRIMOINE_MINEUR = "Épargne constituée"
ORIGINE_DES_FONDS_SANS_ACTIVITE = "Épargne constituée"
ORIGINE_DU_PATRIMOINE_SANS_ACTIVITE = "Épargne constituée"
CAPACITE_JURIDIQUE_MINEUR = "Mineur"


def _dit_mineur_ou_majeur(capacite) -> str | None:
    """« mineur », « majeur » ou None (vide, ou une protection qui ne dit pas l'âge : « Tutelle »).
    """
    from calculateurs_charlie.texte.normalisation import sans_accents

    texte = sans_accents(str(capacite or ""))
    if "mineur" in texte:
        return "mineur"
    if any(mot in texte for mot in ("majeur", "capable", "curatelle", "sauvegarde", "habilitation", "mandat")):
        return "majeur"
    return None


def capacite_que_l_age_dit(identite, capacite, jour=None) -> str | None:
    """La capacité que l'âge impose quand `capacite` le contredit (« Mineur » sous dix-huit ans, «
    Majeur capable » au-delà), sinon None.
    """
    dit = _dit_mineur_ou_majeur(capacite)
    if dit is None or _naissance_lisible(identite) is None:
        return None
    mineure = personne_mineure(identite, jour)
    if dit == "majeur" and mineure:
        return CAPACITE_JURIDIQUE_MINEUR
    if dit == "mineur" and not mineure:
        return CAPACITE_JURIDIQUE_PAR_DEFAUT
    return None


def _naissance_lisible(identite):
    """La date de naissance d'une identité, si elle se lit (ISO ou JJ/MM/AAAA) et n'est pas à venir ;
    None sinon.
    """
    from datetime import date, datetime

    from calculateurs_charlie.horloge import aujourd_hui

    brut = str(getattr(getattr(identite, "date_naissance", None), "valeur", None) or "").strip()
    for lire in (lambda t: date.fromisoformat(t[:10]), lambda t: datetime.strptime(t[:10], "%d/%m/%Y").date()):
        try:
            naissance = lire(brut)
        except ValueError:
            continue
        return naissance if naissance <= aujourd_hui() else None
    return None


def personne_mineure(identite, jour=None) -> bool:
    """La personne a-t-elle moins de dix-huit ans révolus au jour donné (C. civ. art. 414) ?"""
    from datetime import date, datetime

    brut = str(getattr(getattr(identite, "date_naissance", None), "valeur", None) or "").strip()
    naissance = None
    for lire in (lambda t: date.fromisoformat(t[:10]), lambda t: datetime.strptime(t[:10], "%d/%m/%Y").date()):
        try:
            naissance = lire(brut)
            break
        except ValueError:
            continue
    if naissance is None:
        return False
    if jour is None:
        from calculateurs_charlie.horloge import aujourd_hui

        jour = aujourd_hui()
    if naissance > jour:
        return False
    anniversaire = (jour.month, jour.day) >= (naissance.month, naissance.day)
    return jour.year - naissance.year - (0 if anniversaire else 1) < 18


def _montant(champ) -> float | None:
    """Le montant d'un poste de revenu, ou None quand il est INCONNU : un revenu absent n'est pas un
    revenu nul.
    """
    if getattr(champ, "valeur", None) is None:
        return None
    try:
        return max(float(champ.valeur), 0.0)
    except (TypeError, ValueError):
        return None


def _somme(*montants: float | None) -> float | None:
    """La somme des postes connus ; None si aucun ne l'est."""
    connus = [m for m in montants if m is not None]
    return sum(connus) if connus else None


def _avis_au_dossier(rev) -> bool:
    """L'avis d'imposition est-il connu ?"""
    return any(
        getattr(getattr(rev, nom, None), "valeur", None) is not None
        for nom in ("revenu_fiscal_reference", "revenu_brut_global", "reference_avis")
    )


def _sans_activite_professionnelle_sans_revenu(fiche) -> bool:
    """Un adulte sans activité professionnelle ni revenu connu."""
    if getattr(fiche, "personne_morale", None) is not None:
        return False
    if personne_mineure(getattr(fiche, "personne_1", None)):
        return False
    pro = fiche.situation_professionnelle_1
    statut = str(getattr(getattr(pro, "statut", None), "valeur", "") or "").lower()
    if "sans activité professionnelle" not in statut:
        return False
    rev = fiche.revenus
    champs = [rev.salaires_personne_1, rev.bic_bnc_ba, rev.pensions_retraites,
              rev.revenus_capitaux_mobiliers, rev.plus_values, rev.revenus_fonciers]
    if getattr(fiche, "personne_2", None) is not None:
        champs.append(rev.salaires_personne_2)
    return all(_montant(c) is None for c in champs)


def origine_des_fonds_par_defaut(fiche) -> str:
    """L'origine des fonds par défaut, lue sur les revenus de la fiche."""
    if getattr(fiche, "personne_morale", None) is not None:
        return ORIGINE_DES_FONDS_SOCIETE
    if personne_mineure(getattr(fiche, "personne_1", None)):
        return ORIGINE_DES_FONDS_MINEUR
    if _sans_activite_professionnelle_sans_revenu(fiche):
        return ORIGINE_DES_FONDS_SANS_ACTIVITE
    rev = fiche.revenus
    exhaustif = _avis_au_dossier(rev)

    def lu(champ) -> float | None:
        montant = _montant(champ)
        return 0.0 if montant is None and exhaustif else montant

    postes = [lu(rev.salaires_personne_1), lu(rev.bic_bnc_ba)]
    if getattr(fiche, "personne_2", None) is not None:
        postes.append(lu(rev.salaires_personne_2))
    activite_lue = _somme(*postes)
    activite = activite_lue if all(p is not None for p in postes) else None
    pensions = lu(rev.pensions_retraites)
    capital = _somme(lu(rev.revenus_capitaux_mobiliers), lu(rev.plus_values))
    fonciers = lu(rev.revenus_fonciers)
    patrimoine = _somme(capital, fonciers)
    principale = ORIGINE_DES_FONDS_PAR_DEFAUT
    pro = fiche.situation_professionnelle_1
    statut = str(getattr(getattr(pro, "statut", None), "valeur", "") or "").lower()
    profession = str(getattr(getattr(pro, "profession", None), "valeur", "") or "").lower()
    ancienne = str(getattr(getattr(pro, "ancienne_profession", None), "valeur", "") or "").strip()
    retraite = "retrait" in statut or "retrait" in profession or bool(ancienne)
    if patrimoine is not None and activite is not None and pensions is not None and patrimoine > activite + pensions:
        principale = ORIGINE_DES_FONDS_CAPITAL if (capital or 0.0) >= (fonciers or 0.0) else ORIGINE_DES_FONDS_FONCIERS
    elif retraite and not (activite_lue or 0.0) > 0:
        principale = ORIGINE_DES_FONDS_RETRAITE
    elif activite == 0 and (pensions or 0.0) > 0:
        principale = ORIGINE_DES_FONDS_RETRAITE
    return _avec_les_sources_secondaires(principale, {
        "Revenus d'activité": activite_lue,
        "Pensions de retraite": pensions,
        "Revenus fonciers (loyers)": fonciers,
        "Dividendes et revenus du capital": lu(rev.revenus_capitaux_mobiliers),
        "Cession d'actifs financiers": lu(rev.plus_values),
    })


PART_D_UNE_SOURCE_SECONDAIRE = 0.10


def _avec_les_sources_secondaires(principale: str, postes: dict[str, float | None]) -> str:
    """La source principale, puis chaque revenu qui pèse le quart des revenus connus, puis l'épargne
    constituée.
    """
    from calculateurs_charlie.texte.vocabulaires import ORIGINES_DES_FONDS

    cases = [c.strip() for c in principale.split(",") if c.strip()]
    total = sum(m for m in postes.values() if m)
    if total > 0:
        for libelle, montant in postes.items():
            if montant and montant / total >= PART_D_UNE_SOURCE_SECONDAIRE and libelle not in cases:
                cases.append(libelle)
    rang = {c: i for i, c in enumerate(ORIGINES_DES_FONDS)}
    epargne = "Épargne constituée"
    tete = sorted((c for c in cases if c != epargne), key=lambda c: (c not in principale, rang.get(c, 99)))
    return ", ".join([*tete, epargne])
from calculateurs_charlie.texte.objet_relation import OBJET_RELATION_PAR_DEFAUT
RESIDENCE_FISCALE_PAR_DEFAUT = "France"
ORIGINE_DU_PATRIMOINE_PAR_DEFAUT = "Revenus professionnels accumulés"
MODE_PAIEMENT_PAR_DEFAUT = "Virement de son propre compte"
BENEFICIAIRE_EFFECTIF_PAR_DEFAUT = "Le client, pour son propre compte"


CODE_POSTAL_FRANCAIS = re.compile(r"^(?:(?:0[1-9]|[1-8]\d|9[0-5])\d{3}|97[1-8]\d{2})$")


_CINQ_CHIFFRES = re.compile(r"(?<!\d)(\d{2}) ?(\d{3})(?!\d)")
_QUATRE_CHIFFRES_APRES_VIRGULE = re.compile(r",\s*(\d{4})\s+([^\W\d_]+)")
_TYPES_DE_VOIE = frozenset({
    "rue", "avenue", "av", "boulevard", "bd", "chemin", "route", "allee", "impasse",
    "place", "quai", "cours", "lieu", "lieudit", "residence", "square", "voie", "sentier",
})


def pays_ecrit_dans_l_adresse(personne) -> str | None:
    """Le pays ÉTRANGER que l'adresse de la personne écrit en dernier segment (« 12 Bahnhofstrasse,
    8001 Zurich, Suisse » -> « Suisse »), ou None.
    """
    from calculateurs_charlie.texte.pays_naissance import code_pays_naissance

    def segments(champ: str) -> list[str]:
        texte = str(getattr(getattr(personne, champ, None), "valeur", None) or "")
        return [s.strip(" .") for s in texte.split(",") if s.strip(" .")]

    ville, adresse = segments("ville"), segments("adresse")
    queue = ville if ville else adresse
    if len(queue) < 2:
        return None
    dernier = " ".join(queue[-1].split())
    code = code_pays_naissance(dernier.lower())
    if code is None or code == code_pays_naissance("france"):
        return None
    return dernier.title() if dernier.isupper() else dernier


def adresse_hors_de_france(personne) -> bool:
    """L'adresse CONNUE de la personne est-elle hors de France ?"""
    code = re.sub(r"\s+", "", str(getattr(personne.code_postal, "valeur", None) or ""))
    if code and not code.strip("0"):
        code = ""
    if code:
        return len(code) == 5 and code.isdigit() and not CODE_POSTAL_FRANCAIS.match(code)
    adresse = str(getattr(personne.adresse, "valeur", None) or "")
    cinq = [c for c in _CINQ_CHIFFRES.findall(adresse) if "".join(c).strip("0")]
    if cinq:
        return not CODE_POSTAL_FRANCAIS.match("".join(cinq[-1]))
    for _code, mot in _QUATRE_CHIFFRES_APRES_VIRGULE.findall(adresse):
        if plier_texte(mot) not in _TYPES_DE_VOIE:
            return True
    return False
CAPACITE_JURIDIQUE_PAR_DEFAUT = "Majeur capable"


class ObjectifClient(BaseModel):
    """Un objectif, son horizon et son montant."""

    libelle: str = ""
    horizon: str | None = None
    montant: float | None = Field(default=None, ge=0)
    objectif_investissement: str | None = None
    priorite: int | None = Field(default=None, ge=1)
    objet_relation: str | None = None


class DeclarationRdv(BaseModel):
    """Une réponse donnée en entretien, datée, et si elle est confirmée."""

    rendez_vous_id: str | None = None
    date: str | None = None
    citation: str | None = None
    valeur: Any = None
    confirme: bool = False


class BesoinClient(BaseModel):
    """Un besoin exprimé hors de la liste d'objectifs."""

    id: str = Field(default_factory=lambda: uuid4().hex[:12])
    nature: Literal["projet", "contrainte", "cahier_des_charges"] = "projet"
    texte: str = ""
    horizon: str | None = None
    citation: str | None = None
    source: Source | None = None
    confirme: bool = False
    retire: bool = False
    texte_lu: str | None = None


class ValeurDeclaree(BaseModel):
    """La valeur déclarée d'une grandeur de la fiche."""

    valeur: Any = None
    minimum: float | None = None
    minimum_inclus: bool = True
    maximum: float | None = None
    maximum_inclus: bool = False

    def contient(self, montant: float) -> bool:
        """Le montant tombe-t-il dans la fourchette, bornes comprises ?"""
        if self.minimum is not None and (
            montant < self.minimum or (montant == self.minimum and not self.minimum_inclus)
        ):
            return False
        if self.maximum is not None:
            return montant <= self.maximum if self.maximum_inclus else montant < self.maximum
        return True
    libelle: str | None = None
    code: str | None = None
    date: str | None = None
    origine: str | None = None
    montant_connu: float | None = None
    niveau_preuve: Literal["declare"] = "declare"


class ChoixDeclare(BaseModel):
    code: str
    libelle: str


def _lignes_sans_code(lignes: list[ObjectifClient]) -> list[ObjectifClient]:
    """Remplace un code d'objectif par son libellé."""
    from calculateurs_charlie.texte.objectifs_catalogue import (
        CODE_AUTRES,
        forme_comparable,
        libelle_d_un_code,
    )

    def _combler(cible: ObjectifClient, autre: ObjectifClient) -> None:
        if cible.horizon is None and autre.horizon is not None:
            cible.horizon = autre.horizon
        if cible.montant is None and autre.montant is not None:
            cible.montant = autre.montant

    gardees: list[ObjectifClient] = []
    traduites: set[int] = set()
    for ligne in lignes:
        brut = ligne.libelle.strip()
        if brut == CODE_AUTRES and ligne.horizon is None and ligne.montant is None:
            continue
        traduit = libelle_d_un_code(brut)
        cle = forme_comparable(traduit or brut)
        meme = next((g for g in gardees if forme_comparable(g.libelle) == cle), None)
        if traduit is None:
            if meme is not None and id(meme) in traduites:
                _combler(ligne, meme)
                gardees[gardees.index(meme)] = ligne
                traduites.discard(id(meme))
            else:
                gardees.append(ligne)
            continue
        if meme is not None:
            _combler(meme, ligne)
            continue
        ligne = ligne.model_copy(update={"libelle": traduit})
        traduites.add(id(ligne))
        gardees.append(ligne)
    return gardees


class RecueilDeclaratif(BaseModel):
    """Objectifs, questionnaire, préférences, déclarations."""

    objectifs: list[str] = Field(default_factory=list)
    objectifs_detail: list[ObjectifClient] = Field(default_factory=list)
    horizon_placement: str | None = None
    profil_risque: str | None = None
    profil_niveau: int | None = None
    profil_bareme: str | None = None
    profil_risque_conseiller: str | None = None
    experience_financiere: str | None = None
    preferences_esg: ChampExtrait[str] = ChampExtrait()
    capacite_subir_pertes: str | None = None
    capacite_subir_pertes_derivee: str | None = None
    capacite_subir_pertes_niveau: str | None = None
    capacite_subir_pertes_niveau_derive: str | None = None
    resultats_du_crm: dict[str, str] = Field(default_factory=dict)
    epargne_mensuelle: str | None = None
    charges_fixes_mensuelles: str | None = None
    patrimoine_gere_cabinet: float | None = None
    connaissance_client: str = ""
    note_client: NoteClient | None = None
    note_du_client: str | None = None
    note_du_client_le: str | None = None
    questionnaire_profil_risque: dict = Field(default_factory=dict)
    questionnaire_version: int | None = None
    questionnaire_profil_risque_2: dict = Field(default_factory=dict)
    questions_prefillees: dict[str, str] = Field(default_factory=dict)
    reponses_importees: dict[str, str] = Field(default_factory=dict)
    questionnaire_saisi_le: str | None = None
    declarations_rdv: dict[str, DeclarationRdv] = Field(default_factory=dict)
    besoins: list[BesoinClient] = Field(default_factory=list)
    contradictions: dict[str, list[ValeurEcartee]] = Field(default_factory=dict)
    valeurs_refusees: dict[str, list[Any]] = Field(default_factory=dict)
    valeurs_orales: dict[str, DeclarationRdv] = Field(default_factory=dict)
    valeurs_declarees: dict[str, ValeurDeclaree] = Field(default_factory=dict)
    provenances_agents: dict[str, dict] = Field(default_factory=dict)
    objectifs_investissement: list[ChoixDeclare] = Field(default_factory=list)
    questions_liees_accordees: list[str] = Field(default_factory=list)

    @model_validator(mode="after")
    def _accorder_les_deux_formes_d_objectifs(self):
        """Accorde les libellés et les lignes d'objectifs."""
        if not self.objectifs_detail and self.objectifs:
            self.objectifs_detail = [
                ObjectifClient(libelle=str(libelle).strip())
                for libelle in self.objectifs
                if str(libelle).strip()
            ]
        if self.objectifs_detail:
            self.objectifs_detail = _lignes_sans_code(
                [ligne for ligne in self.objectifs_detail if ligne.libelle.strip()]
            )
            self.objectifs = [ligne.libelle.strip() for ligne in self.objectifs_detail]
        return self


class ArbitragePlat(BaseModel):
    """Les métadonnées d'un champ sans `ChampExtrait`."""

    saisi: bool = False
    valeurs_en_conflit: list[Any] = Field(default_factory=list)
    sources_en_conflit: list[ValeurEcartee] = Field(default_factory=list)
    valeurs_refusees: list[Any] = Field(default_factory=list)


class RelationCabinet(BaseModel):
    date_entree_relation: ChampExtrait[str] = ChampExtrait()
    classification_mif: ChampExtrait[str] = ChampExtrait()
    mode_gestion: ChampExtrait[str] = ChampExtrait()


class PieceDeRevenusNonRattachee(BaseModel):
    """Une pièce de revenus dont le titulaire n'est pas identifié."""

    type_piece: str | None = None
    nom_lu: str | None = None
    motif: Literal["hors_foyer", "deux_personnes", "sans_nom"] = "hors_foyer"
    source: Source | None = None
    numeros_fiscaux_lus: list[str] = Field(default_factory=list)
    dossier_propose_id: str | None = None
    dossier_propose_libelle: str | None = None


class PieceDUnAutreClient(BaseModel):
    """Une pièce au nom d'une autre personne."""

    type_piece: str | None = None
    nom_lu: str | None = None
    dossier_id: str | None = None
    dossier_libelle: str | None = None
    source: Source | None = None


class PieceDUneAutreSociete(BaseModel):
    """Une pièce de société qui en désigne une autre."""

    type_piece: str | None = None
    siren_lu: str | None = None
    denomination_lue: str | None = None
    source: Source | None = None


class CompteHorsPatrimoine(BaseModel):
    """Un compte qu'un RIB identifie sans rien dire de son solde."""

    iban: str | None = None
    bic: str | None = None
    etablissement: str | None = None
    titulaire_nom: str | None = None
    titulaire: Literal["personne_1", "personne_2", "commun", "inconnu", "societe"] = "inconnu"
    source: Source | None = None

    @property
    def type(self) -> str:
        """Un RIB désigne un compte de dépôt."""
        return "compte_courant"


class ContratVuSurPiece(BaseModel):
    """Un contrat décrit par une pièce et absent du portefeuille connu."""

    categorie: Literal["financier", "immobilier", "passif", "couverture"]
    type: str | None = None
    etablissement: str | None = None
    reference: str | None = None
    intitule: str | None = None
    source: Source | None = None


class FicheClient(BaseModel):
    personne_1: Identite = Identite()
    personne_2: Identite | None = None
    situation_familiale: SituationFamiliale = SituationFamiliale()
    situation_professionnelle_1: SituationProfessionnelle = SituationProfessionnelle()
    situation_professionnelle_2: SituationProfessionnelle | None = None
    pieces_de_revenus_non_rattachees: list[PieceDeRevenusNonRattachee] = Field(default_factory=list)
    pieces_d_une_autre_societe: list[PieceDUneAutreSociete] = Field(default_factory=list)
    pieces_d_un_autre_client: list[PieceDUnAutreClient] = Field(default_factory=list)
    contrats_vus_sur_piece: list[ContratVuSurPiece] = Field(default_factory=list)
    comptes_hors_patrimoine: list[CompteHorsPatrimoine] = Field(default_factory=list)
    revenus: Revenus = Revenus()
    patrimoine_financier: list[AvoirFinancier] = Field(default_factory=list)
    patrimoine_financier_clos: list[AvoirFinancier] = Field(default_factory=list)
    patrimoine_immobilier: list[BienImmobilier] = Field(default_factory=list)
    patrimoine_immobilier_clos: list[BienImmobilier] = Field(default_factory=list)
    societes: list[Societe] = Field(default_factory=list)
    personne_morale: Societe | None = None
    passif: list[Credit] = Field(default_factory=list)
    flux_recurrents: list[FluxRecurrent] = Field(default_factory=list)
    couvertures: list[Couverture] = Field(default_factory=list)
    ifi_declare: IfiDeclare | None = None
    lcbft: Lcbft = Lcbft()
    recueil_declaratif: RecueilDeclaratif = RecueilDeclaratif()
    relation: RelationCabinet = RelationCabinet()
    alertes_ecartees: list[str] = Field(default_factory=list)
    arbitrages_plats: dict[str, ArbitragePlat] = Field(default_factory=dict)
    registre_dirigeants: list[RechercheDirigeant] = Field(default_factory=list)
    actes_en_attente_de_societe: list[ActeEnAttenteDeSociete] = Field(default_factory=list)
    dernier_etat_de_portefeuille: dict | None = None

    _avis_du_concubin: Revenus | None = PrivateAttr(default=None)

    @property
    def avis_du_concubin(self) -> "Revenus | None":
        """Les revenus (l'avis) du concubin lus dans sa fiche liée, ou None."""
        return self._avis_du_concubin

    def avec_l_avis_du_concubin(self, revenus: "Revenus | None") -> "FicheClient":
        """Joint à la fiche les revenus de la fiche liée du concubin."""
        self._avis_du_concubin = revenus
        return self

    _LISTES_A_LIGNES = (
        "patrimoine_financier", "patrimoine_immobilier", "passif",
        "couvertures", "societes", "flux_recurrents",
    )

    @model_validator(mode="after")
    def _pas_de_france_par_defaut_hors_de_france(self) -> "FicheClient":
        champ = self.lcbft.residences_fiscales
        # Un DROM est la France pour le domicile fiscal (CGI art. 4 B).
        if isinstance(champ.valeur, str) and champ.valeur.strip() and champ.statut not in ("corrige", "valide"):
            from calculateurs_charlie.texte.pays_et_nationalite import pays_de_naissance_au_propre

            champ.valeur = pays_de_naissance_au_propre(champ.valeur)
        if champ.statut != "defaut":
            return self
        pays = pays_ecrit_dans_l_adresse(self.personne_1)
        if pays:
            champ.valeur = pays
        elif adresse_hors_de_france(self.personne_1):
            self.lcbft.residences_fiscales = ChampExtrait()
        elif champ.valeur != RESIDENCE_FISCALE_PAR_DEFAUT:
            champ.valeur = RESIDENCE_FISCALE_PAR_DEFAUT
        return self

    @model_validator(mode="after")
    def _le_beneficiaire_effectif_se_pre_pose(self) -> "FicheClient":
        champ = self.lcbft.beneficiaire_effectif
        if self.personne_morale is not None:
            if champ.statut == "defaut":
                self.lcbft.beneficiaire_effectif = ChampExtrait()
            return self
        if champ.valeur is None and champ.statut == "manquant" and not champ.valeurs_en_conflit:
            champ.valeur = BENEFICIAIRE_EFFECTIF_PAR_DEFAUT
            champ.statut = "defaut"
        return self

    @model_validator(mode="after")
    def _l_origine_des_fonds_par_defaut_suit_la_fiche(self) -> "FicheClient":
        """L'origine des fonds par défaut suit les revenus de la fiche."""
        champ = self.lcbft.origine_des_fonds
        if champ.statut != "defaut":
            return self
        defaut = origine_des_fonds_par_defaut(self)
        if champ.valeur != defaut:
            champ.valeur = defaut
        return self

    @model_validator(mode="after")
    def _un_mineur_n_a_pas_les_defauts_d_un_adulte(self) -> "FicheClient":
        """Un mineur n'a pas les valeurs par défaut d'un adulte."""
        champ = self.lcbft.capacite_juridique
        selon_l_age = capacite_que_l_age_dit(self.personne_1, champ.valeur)
        if selon_l_age is not None and champ.statut not in ("corrige", "valide"):
            champ.valeur, champ.statut = selon_l_age, "defaut"
        if not personne_mineure(self.personne_1):
            if champ.statut == "defaut" and champ.valeur == CAPACITE_JURIDIQUE_MINEUR:
                champ.valeur = CAPACITE_JURIDIQUE_PAR_DEFAUT
            return self
        if champ.statut == "defaut" and champ.valeur != CAPACITE_JURIDIQUE_MINEUR:
            champ.valeur = CAPACITE_JURIDIQUE_MINEUR
        return self

    @model_validator(mode="after")
    def _l_origine_du_patrimoine_par_defaut_suit_la_fiche(self) -> "FicheClient":
        """L'origine du patrimoine par défaut suit la fiche."""
        champ = self.lcbft.origine_du_patrimoine
        if champ.statut != "defaut":
            return self
        defaut = (ORIGINE_DU_PATRIMOINE_MINEUR if personne_mineure(self.personne_1) else
                  ORIGINE_DU_PATRIMOINE_SANS_ACTIVITE if _sans_activite_professionnelle_sans_revenu(self) else
                  ORIGINE_DU_PATRIMOINE_PAR_DEFAUT)
        if champ.valeur != defaut:
            champ.valeur = defaut
        return self

    @model_validator(mode="after")
    def _le_badge_ne_va_qu_aux_champs_importants(self) -> "FicheClient":
        from calculateurs_charlie.schemas.hierarchie_sources import (
            solder_hors_champs_importants,
        )

        solder_hors_champs_importants(self)
        return self

    @model_validator(mode="after")
    def _la_voie_lue_en_capitales_s_ecrit_comme_on_l_ecrit(self) -> "FicheClient":
        """Met en casse normale une voie lue en capitales."""
        from calculateurs_charlie.texte.etat_civil_piece import voie_en_casse_normale

        for personne in (self.personne_1, self.personne_2):
            champ = personne.adresse if personne is not None else None
            if champ is None or champ.statut not in ("extrait", "conflit") or not isinstance(champ.valeur, str):
                continue
            champ.valeur = voie_en_casse_normale(champ.valeur) or champ.valeur
        return self

    @model_validator(mode="after")
    def _la_detention_dans_le_couple_se_propose(self) -> "FicheClient":
        fam = self.situation_familiale
        situation = famille("situation_matrimoniale", fam.situation_matrimoniale.valeur)
        for bien in self.patrimoine_immobilier:
            propose = detention_dans_le_couple(
                situation, fam.regime_matrimonial.valeur, fam.date_union.valeur, bien.date_acquisition,
                bien.acquis_a_titre_gratuit,
            )
            bien.detention_couple_proposee, bien.detention_couple_motif = propose or (None, None)
        return self

    @model_validator(mode="after")
    def _le_montant_des_operations_se_pre_pose(self) -> "FicheClient":
        champ = self.lcbft.montant_operations
        propose = montant_operations_des_projets(self)
        if propose is None:
            return self
        if champ.statut == "defaut":
            champ.valeur = propose
        elif champ.valeur in (None, "") and champ.statut == "manquant" and not champ.valeurs_en_conflit:
            champ.valeur, champ.statut = propose, "defaut"
        return self

    @model_validator(mode="after")
    def _l_objet_de_la_relation_se_pre_pose(self) -> "FicheClient":
        from calculateurs_charlie.texte.objet_relation import (
            composer_objet,
            objets_deduits,
            tenu_par_charlie,
        )

        champ = self.lcbft.objet_relation
        if champ.valeurs_en_conflit or not tenu_par_charlie(champ):
            return self
        deduit = composer_objet(objets_deduits(self))
        if deduit and not est_refusee(champ.valeurs_refusees, deduit):
            deja = (
                champ.statut == "extrait" and champ.valeur == deduit
                and champ.source is not None and champ.source.document_id == "derivation"
            )
            if not deja:
                self.lcbft.objet_relation = ChampExtrait(
                    valeur=deduit, statut="extrait", source=Source(document_id="derivation"),
                    valeurs_refusees=champ.valeurs_refusees,
                )
            return self
        if champ.statut != "defaut" or champ.valeur != OBJET_RELATION_PAR_DEFAUT:
            self.lcbft.objet_relation = ChampExtrait(
                valeur=OBJET_RELATION_PAR_DEFAUT, statut="defaut", valeurs_refusees=champ.valeurs_refusees,
            )
        return self

    @model_validator(mode="after")
    def _zero_personne_a_charge_se_pre_pose(self) -> "FicheClient":
        champ = self.situation_familiale.personnes_a_charge
        parts = self.revenus.nombre_parts.valeur
        situation = famille(
            "situation_matrimoniale", self.situation_familiale.situation_matrimoniale.valeur
        )
        zero_prouve = parts == 1.0 or (parts == 2.0 and situation in ("mariage", "pacs"))
        if champ.statut == "defaut":
            if not zero_prouve:
                self.situation_familiale.personnes_a_charge = ChampExtrait()
            elif champ.valeur != 0:
                champ.valeur = 0
            return self
        if (
            zero_prouve
            and champ.valeur is None
            and champ.statut == "manquant"
            and not champ.valeurs_en_conflit
        ):
            champ.valeur = 0
            champ.statut = "defaut"
        return self

    @model_validator(mode="after")
    def _retirer_les_lignes_sans_aucune_saisie(self) -> "FicheClient":
        """Retire les lignes entièrement vides."""
        for nom in self._LISTES_A_LIGNES:
            lignes = getattr(self, nom)
            if not lignes:
                continue
            defaut = type(lignes[0])()
            gardees = [ligne for ligne in lignes if ligne != defaut]
            if nom == "patrimoine_financier":
                gardees = [ligne for ligne in gardees if not avoir_lu_sans_rien_qui_le_designe(ligne)]
            if len(gardees) != len(lignes):
                setattr(self, nom, gardees)
        return self

    @model_validator(mode="after")
    def _la_parole_recente_se_signale_sur_les_lignes(self) -> "FicheClient":
        """Signale une parole nettement plus récente que la pièce d'une ligne."""
        from calculateurs_charlie.schemas.hierarchie_sources import (
            RANG_PIECE,
            SIGNALER,
            date_de_la_source,
            decider,
            rang_de_la_source,
        )
        from calculateurs_charlie.schemas.commun import est_refusee
        from calculateurs_charlie.texte.fausses_contradictions import est_un_montant, montants_proches

        for nom in ("patrimoine_financier", "patrimoine_immobilier", "passif", "couvertures", "societes"):
            for ligne in getattr(self, nom):
                if ligne.statut in ("corrige", "valide") or not ligne.montants_ecartes:
                    continue
                date_ligne = getattr(ligne, "date_valorisation", None) or date_de_la_source(ligne.source)
                if not date_ligne:
                    continue
                pieces = rang_de_la_source(ligne.source) == RANG_PIECE
                en_place = Source(document_id="piece", date_piece=date_ligne)
                for champ, ecartees in list(ligne.montants_ecartes.items()):
                    if not (pieces or champ in ligne.champs_de_piece):
                        continue
                    gardees = []
                    for ecartee in ecartees:
                        parole = ecartee.source is not None and ecartee.source.document_id == "conversation"
                        proche = est_un_montant(champ) and montants_proches(getattr(ligne, champ, None), ecartee.valeur)
                        if (
                            parole
                            and not proche
                            and not isinstance(ecartee.valeur, list)
                            and not est_refusee(ligne.montants_refuses.get(champ), ecartee.valeur)
                            and decider(en_place, ecartee.source) == SIGNALER
                        ):
                            conflits = ligne.montants_en_conflit.setdefault(champ, [])
                            if ecartee.valeur not in conflits:
                                conflits.append(ecartee.valeur)
                                ligne.sources_en_conflit.setdefault(champ, []).append(ecartee)
                            continue
                        gardees.append(ecartee)
                    if gardees:
                        ligne.montants_ecartes[champ] = gardees
                    else:
                        del ligne.montants_ecartes[champ]
        return self
