"""LE DIAGNOSTIC DE PRÉVOYANCE : ce que les régimes obligatoires et les contrats en place versent en
cas d'arrêt de travail, d'invalidité et de décès, ce que le foyer aurait besoin de recevoir, et
l'écart entre les deux, risque par risque.

Il compose `obligatoire` (les prestations des régimes de base, par statut, au barème de l'année)
et `periodes` (le découpage d'un arrêt de travail), et pose les besoins sous des HYPOTHÈSES
AFFICHÉES et modifiables :
- arrêt de travail et invalidité : un revenu de remplacement (par défaut 100 % du revenu net
  d'activité), plus les frais professionnels fixes d'un indépendant s'il les donne ;
- décès : le capital restant dû des crédits que l'assurance emprunteur ne rembourse pas, et le
  niveau de vie des survivants (échelle d'équivalence de l'Insee : 1 pour le premier adulte, 0,5
  pour toute autre personne de 14 ans ou plus, 0,3 pour un enfant de moins de 14 ans), maintenu
  jusqu'à ce que le plus jeune enfant atteigne l'âge de fin d'études.

CE QU'IL NE FAIT JAMAIS : inventer une garantie. Un contrat dont le montant n'est pas connu se dit
(`manques`) et ne compte pour rien ; une assurance emprunteur dont la quotité n'est pas connue
donne une FOURCHETTE (aucun remboursement, remboursement complet), jamais un point. Les montants
sont en euros de l'année du barème, sans revalorisation ni actualisation.
"""

from __future__ import annotations

from dataclasses import dataclass, field, replace
from datetime import date

from calculateurs_charlie.prevoyance import collectif as C
from calculateurs_charlie.prevoyance import obligatoire as O
from calculateurs_charlie.prevoyance import parametres as P
from calculateurs_charlie.prevoyance.periodes import Tranche, bornes, montant_le_jour

STATUTS = O.STATUTS
_eur = O._eur


@dataclass(frozen=True)
class Periode:
    du_jour: int
    au_jour: int
    obligatoire_jour: float
    employeur_jour: float
    contrats_jour: float
    besoin_mensuel: float | None
    # LES MINIMUMS : une prestation dont la base n'est pas connue n'est jamais comptée pour 0
    # dans un écart affirmé. Le régime obligatoire calculé sur le net faute de brut (le brut est
    # au moins le net), le maintien de salaire d'une ancienneté inconnue, un contrat sans
    # montant : ce que la période verse est alors un MINIMUM, et son écart un MAXIMUM (« au
    # plus »), jamais un chiffre sûr.
    obligatoire_au_moins: bool = False
    employeur_au_moins: bool = False
    contrats_au_moins: bool = False
    # LES CONTRATS COLLECTIFS À PART : ce que le contrat d'entreprise verse ce jour-là, en sus
    # du régime et de l'employeur ; `contrats_jour` reste celui des contrats individuels.
    collectif_jour: float = 0.0
    collectif_au_moins: bool = False

    @property
    def au_plus(self) -> bool:
        """L'écart est un maximum : une part de ce qui est versé n'est qu'un minimum."""
        return (
            self.obligatoire_au_moins or self.employeur_au_moins or self.contrats_au_moins
            or self.collectif_au_moins
        )

    @property
    def total_jour(self) -> float:
        return self.obligatoire_jour + self.employeur_jour + self.collectif_jour + self.contrats_jour

    @property
    def total_mensuel(self) -> float:
        return round(self.total_jour * P.JOURS_PAR_MOIS, 2)

    @property
    def ecart_mensuel(self) -> float | None:
        if self.besoin_mensuel is None:
            return None
        return round(self.besoin_mensuel - self.total_mensuel, 2)


@dataclass(frozen=True)
class LigneIj:
    """Une source d'indemnités, comme un tableau d'indemnités journalières la montre : qui
    verse, combien par jour (net de CSG et de CRDS), du combientième au combientième jour."""

    groupe: str  # "regimes" | "employeur" | "collectifs" | "individuels"
    libelle: str
    par_jour: float
    du_jour: int
    au_jour: int
    au_moins: bool = False
    # Un NIVEAU garanti (contrat collectif en % du salaire) : le total que la source assure,
    # sécurité sociale et employeur compris ; elle verse la différence.
    niveau: bool = False


@dataclass(frozen=True)
class ArretDeTravail:
    periodes: tuple[Periode, ...]
    besoin_mensuel: float | None
    franchise_contrats: int | None
    notes: tuple[str, ...]
    sources: tuple[LigneIj, ...] = ()
    # Le besoin saisi, plutôt que le revenu net d'activité.
    besoin_saisi: bool = False

    @property
    def perte_sur_l_horizon(self) -> float | None:
        """Ce qui manque, cumulé sur l'horizon de l'arrêt (jours d'écart positifs)."""
        if self.besoin_mensuel is None:
            return None
        total = 0.0
        for p in self.periodes:
            ecart = p.ecart_mensuel
            if ecart is not None and ecart > 0:
                total += ecart / P.JOURS_PAR_MOIS * (p.au_jour - p.du_jour + 1)
        return round(total, 2)

    @property
    def perte_au_plus(self) -> bool:
        """La perte cumulée est un maximum : une période en manque n'a qu'un minimum versé."""
        return any(p.au_plus for p in self.periodes if p.ecart_mensuel is not None and p.ecart_mensuel > 0)


@dataclass(frozen=True)
class LigneInvalidite:
    groupe: str  # "regimes" | "collectifs" | "individuels"
    libelle: str
    annuelle: float
    au_moins: bool = False


@dataclass(frozen=True)
class NiveauInvalidite:
    """Ce que l'invalidité verse à un niveau (plus de 33 %, plus de 66 %, 100 %, perte
    totale et irréversible d'autonomie), source par source : la pension des régimes nette
    de prélèvements, les rentes des contrats brutes ; et le reste à couvrir."""

    seuil: str
    libelle: str
    lignes: tuple[LigneInvalidite, ...]
    besoin_annuel: float | None
    capital: float = 0.0

    @property
    def total_annuel(self) -> float:
        return round(sum(x.annuelle for x in self.lignes), 2)

    @property
    def au_plus(self) -> bool:
        return any(x.au_moins for x in self.lignes)

    @property
    def ecart_annuel(self) -> float | None:
        if self.besoin_annuel is None:
            return None
        return round(self.besoin_annuel - self.total_annuel, 2)


@dataclass(frozen=True)
class Invalidite:
    obligatoire_brute_annuelle: float | None  # invalidité totale (2e catégorie)
    obligatoire_partielle_annuelle: float | None  # invalidité partielle (1re catégorie)
    obligatoire_nette_annuelle: float | None
    contrats_annuels: float
    besoin_annuel: float | None
    annees_jusqu_a_la_retraite: int | None
    notes: tuple[str, ...]
    # Même règle que `Periode` : pension calculée sur le net faute de brut, ou contrat sans
    # montant ; la couverture est alors un minimum, l'écart un maximum.
    obligatoire_au_moins: bool = False
    contrats_au_moins: bool = False
    # L'INVALIDITÉ PAR TAUX : chaque niveau, ses sources et son reste à couvrir. Les champs
    # ci-dessus restent ceux de l'invalidité totale (100 %).
    par_taux: tuple[NiveauInvalidite, ...] = ()
    besoin_saisi: bool = False

    @property
    def au_plus(self) -> bool:
        return self.obligatoire_au_moins or self.contrats_au_moins

    @property
    def couverture_annuelle(self) -> float | None:
        if self.obligatoire_nette_annuelle is None:
            return None
        return round(self.obligatoire_nette_annuelle + self.contrats_annuels, 2)

    @property
    def ecart_annuel(self) -> float | None:
        if self.besoin_annuel is None or self.couverture_annuelle is None:
            return None
        return round(self.besoin_annuel - self.couverture_annuelle, 2)

    @property
    def ecart_cumule(self) -> float | None:
        e = self.ecart_annuel
        if e is None or self.annees_jusqu_a_la_retraite is None:
            return None
        return round(max(e, 0.0) * self.annees_jusqu_a_la_retraite, 2)


@dataclass(frozen=True)
class LigneDeces:
    libelle: str
    montant: float
    nature: str  # "capital" | "rentes" (rentes cumulées sur la durée)


@dataclass(frozen=True)
class Deces:
    # Besoins
    credits_restant_du: float | None
    credits_couverts: float | None  # None : quotité non connue (fourchette)
    revenu_cible_annuel: float | None
    revenu_survivants_annuel: float | None
    duree_ans: int
    perte_revenus: float | None  # cumulée sur la durée, rentes déduites
    # Couverture
    capitaux: tuple[LigneDeces, ...]
    rentes: tuple[LigneDeces, ...]
    notes: tuple[str, ...]
    # Les rentes des survivants comptées au minimum (réversion ou rente calculée sur le net
    # faute de brut, réversion non chiffrée, contrat sans montant) : la perte de revenus, le
    # besoin et l'écart sont des maximums.
    rentes_au_moins: bool = False
    au_plus: bool = False
    # LE DÉCÈS EN REVENUS : ce dont les survivants ont besoin chaque année hors du revenu propre
    # du conjoint, ce que les rentes leur versent la première année (pension de conjoint, rentes
    # éducation ; régimes et contrats), et ce qui reste à couvrir, par an. Le besoin en capital
    # le cumule déjà sur la durée du maintien : c'est le même besoin, vu par an.
    besoin_revenus_annuel: float | None = None
    rentes_premiere_annee: tuple[LigneDeces, ...] = ()
    # Les besoins saisis, à la place de ceux du calcul.
    besoin_capital_saisi: float | None = None
    besoin_revenus_saisi: bool = False

    @property
    def rentes_premiere_annee_total(self) -> float:
        return round(sum(x.montant for x in self.rentes_premiere_annee), 2)

    @property
    def ecart_revenus_annuel(self) -> float | None:
        if self.besoin_revenus_annuel is None:
            return None
        return round(self.besoin_revenus_annuel - self.rentes_premiere_annee_total, 2)

    @property
    def credits_a_rembourser(self) -> tuple[float, float] | None:
        """(au moins, au plus) ce que le foyer devrait encore : un point quand la quotité
        est connue, une fourchette sinon."""
        if self.credits_restant_du is None:
            return None
        if self.credits_couverts is None:
            return (0.0, round(self.credits_restant_du, 2))
        reste = round(max(self.credits_restant_du - self.credits_couverts, 0.0), 2)
        return (reste, reste)

    @property
    def capitaux_total(self) -> float:
        return round(sum(c.montant for c in self.capitaux), 2)

    @property
    def besoin(self) -> tuple[float, float] | None:
        """Le capital qu'il faudrait au foyer : crédits restant à rembourser et perte de revenus des
        survivants (rentes déjà déduites). Une fourchette si un crédit l'est. Le besoin saisi,
        s'il l'est, prend sa place.
        """
        if self.besoin_capital_saisi is not None:
            v = round(float(self.besoin_capital_saisi), 2)
            return (v, v)
        credits = self.credits_a_rembourser or (0.0, 0.0)
        perte = self.perte_revenus or 0.0
        if self.credits_a_rembourser is None and self.perte_revenus is None:
            return None
        return (round(credits[0] + perte, 2), round(credits[1] + perte, 2))

    @property
    def ecart(self) -> tuple[float, float] | None:
        b = self.besoin
        if b is None:
            return None
        return (round(b[0] - self.capitaux_total, 2), round(b[1] - self.capitaux_total, 2))


@dataclass(frozen=True)
class ResultatPrevoyance:
    statut: str
    caisse: str | None
    cause_arret: str
    fonction_publique: str | None
    situation_couple: str
    annee_bareme: int
    jour: date
    age: int | None
    revenu_net_annuel: float | None
    revenu_brut_annuel: float | None
    taux_maintien_pct: float
    arret: ArretDeTravail | None
    invalidite: Invalidite | None
    deces: Deces
    madelin: object | None  # `independants.PlafondMadelin`
    hypotheses: tuple[str, ...] = field(default=())
    manques: tuple[str, ...] = field(default=())
    alertes: tuple[str, ...] = field(default=())
    non_couvert: tuple[str, ...] = field(default=())
    sources: tuple[str, ...] = field(default=())


def annee_de_bareme(jour: date) -> int:
    """L'année des barèmes : celle du jour si elle est chargée, sinon la plus récente
    chargée qui la précède (jamais une extrapolation)."""
    connues = sorted(P.ANNEES_CHARGEES)
    avant = [a for a in connues if a <= jour.year]
    return max(avant) if avant else connues[0]


def _unites(conjoint: bool, enfants_moins_14: int, enfants_14_et_plus: int, avec_assure: bool) -> float:
    """Les unités de consommation du foyer (échelle de l'Insee) ; l'assuré, quand il est
    compté, est le premier adulte."""
    adultes = (1 if avec_assure else 0) + (1 if conjoint else 0)
    if adultes == 0:
        # Plus d'adulte au foyer : les enfants seuls, le premier compté comme un adulte
        # reviendrait à imaginer un tuteur ; on compte leur seule part.
        return enfants_moins_14 * P.UC_ENFANT_MOINS_14 + enfants_14_et_plus * P.UC_AUTRE_PERSONNE
    return (
        P.UC_PREMIER_ADULTE
        + (adultes - 1) * P.UC_AUTRE_PERSONNE
        + enfants_moins_14 * P.UC_ENFANT_MOINS_14
        + enfants_14_et_plus * P.UC_AUTRE_PERSONNE
    )


def diagnostiquer(
    *,
    statut: str,
    jour: date,
    caisse_liberale: str | None = None,
    annee_naissance: int | None = None,
    anciennete_ans: int | None = None,
    revenu_net_annuel: float | None = None,
    revenu_brut_annuel: float | None = None,
    revenu_moyen_invalidite: float | None = None,
    frais_professionnels_annuels: float | None = None,
    situation_couple: str | None = None,
    revenu_net_conjoint: float | None = None,
    annee_naissance_conjoint: int | None = None,
    enfants_a_charge: int = 0,
    enfants_moins_de_14_ans: int | None = None,
    age_plus_jeune_enfant: int | None = None,
    age_aine_enfant: int | None = None,
    ages_enfants: tuple[int, ...] | None = None,
    capital_restant_du: float | None = None,
    capital_assure_deces: float | None = None,
    capital_deces_contrats: float | None = None,
    rente_conjoint_contrats: float | None = None,
    rente_education_contrats: float | None = None,
    ij_contrats_jour: float | None = None,
    franchise_contrats_jours: int | None = None,
    rente_invalidite_contrats: float | None = None,
    contrats_sans_montant: int = 0,
    assurance_vie: float | None = None,
    trimestres_acquis: int | None = None,
    points_retraite_complementaire: float | None = None,
    revenu_fiscal_reference: float | None = None,
    nombre_parts: float | None = None,
    domicile: str | None = None,
    taux_maintien_pct: float = 100,
    age_fin_etudes: int = 25,
    duree_maintien_ans: int | None = None,
    cause_arret: str = "maladie",
    taux_incapacite_pct: float | None = None,
    fonction_publique: str | None = None,
    traitement_indiciaire_brut_annuel: float | None = None,
    classe_prevoyance: int | None = None,
    points_prevoyance: float | None = None,
    # Contrats individuels : le dernier jour indemnisé, la franchise d'un accident, celle d'une
    # hospitalisation (dite seulement), les rentes d'invalidité par niveau (ce que les contrats
    # versent À ce niveau ; `rente_invalidite_contrats` est celle de l'invalidité totale), le
    # capital versé en invalidité totale.
    ij_contrats_fin_jour: int | None = None,
    franchise_accident_contrats_jours: int | None = None,
    franchise_hospitalisation_contrats_jours: int | None = None,
    rente_invalidite_33_contrats: float | None = None,
    rente_invalidite_66_contrats: float | None = None,
    rente_invalidite_ptia_contrats: float | None = None,
    capital_invalidite_contrats: float | None = None,
    # Le contrat collectif : ses garanties en % des tranches du salaire brut, et ce que
    # l'attestation chiffre déjà en euros ; le maintien de salaire conventionnel.
    collectif_assiette: str | None = None,
    collectif_capital_deces_pct: float | None = None,
    capital_deces_collectifs: float | None = None,
    collectif_ij_pct: float | None = None,
    ij_collectifs_jour: float | None = None,
    collectif_ij_franchise_jours: int | None = None,
    collectif_ij_fin_jour: int | None = None,
    collectif_invalidite_cat1_pct: float | None = None,
    collectif_invalidite_cat2_pct: float | None = None,
    collectif_invalidite_cat3_pct: float | None = None,
    rente_invalidite_collectifs: float | None = None,
    collectif_rente_education_pct: float | None = None,
    collectif_rente_conjoint_pct: float | None = None,
    maintien_salaire_jours: int | None = None,
    # Les besoins saisis, à la place de ceux du calcul.
    besoin_arret_mensuel: float | None = None,
    besoin_invalidite_annuel: float | None = None,
    besoin_deces_capital: float | None = None,
    besoin_deces_revenu_annuel: float | None = None,
) -> ResultatPrevoyance | None:
    """Le diagnostic d'UNE personne du foyer, ou None (statut inconnu). Aucun champ n'est
    obligatoire : ce qui manque retire sa part du résultat et se dit."""
    if statut not in STATUTS:
        return None
    situation = situation_couple if situation_couple in O.SITUATIONS_COUPLE else "seul"
    en_couple = situation != "seul"
    annee = annee_de_bareme(jour)
    manques: list[str] = []
    alertes: list[str] = []
    hypotheses: list[str] = []
    cause = cause_arret if cause_arret in O.CAUSES_ARRET else "maladie"
    non_couvert: list[str] = list(O.non_couvert(statut, caisse_liberale, cause))
    age = None if annee_naissance is None else jour.year - annee_naissance
    # Le millésime suivant, tant qu'il n'est pas publié : la dernière valeur connue, dite.
    for quoi, minimum in P.a_charger(jour):
        hypotheses.append(
            f"Montants non encore publiés : {quoi}. Les derniers montants publiés sont "
            + ("retenus, un minimum (une revalorisation ne les baisse jamais)." if minimum else "retenus.")
        )

    # --- Les droits obligatoires, au barème de l'année ---------------------------------
    # LE BRUT BORNÉ PAR LE NET, quand seul le net est connu. Le net est le brut moins les
    # cotisations salariales : le brut est AU MOINS le net, une borne vraie, sans approximation.
    # Les prestations croissent avec le brut et sont plafonnées (indemnités à 1,4 Smic, pension au
    # plafond de la sécurité sociale) : calculées sur le net, elles sont des minimums ; calculées
    # sur un brut sans limite, leurs maximums. Égales, le brut exact n'y change rien et le chiffre
    # est sûr ; sinon les écarts se disent « au plus ».
    brut = revenu_brut_annuel
    brut_par_le_net = (
        statut in ("salarie", "dirigeant_assimile")
        and (brut is None or brut <= 0)
        and revenu_net_annuel is not None
        and revenu_net_annuel > 0
    )
    if brut_par_le_net:
        brut = float(revenu_net_annuel)
    options_droits = dict(
        statut=statut,
        caisse=caisse_liberale,
        annee=annee,
        jour=jour,
        revenu_net_annuel=revenu_net_annuel,
        revenu_moyen_invalidite=revenu_moyen_invalidite,
        anciennete_ans=anciennete_ans,
        enfants_a_charge=enfants_a_charge,
        cause=cause,
        fonction_publique=fonction_publique,
        traitement_indiciaire_brut_annuel=traitement_indiciaire_brut_annuel,
        trimestres_acquis=trimestres_acquis,
        annee_naissance=annee_naissance,
        taux_incapacite_pct=taux_incapacite_pct,
        classe_prevoyance=classe_prevoyance,
        points_prevoyance=points_prevoyance,
        situation_couple=situation,
    )
    droits = O.droits(revenu_brut_annuel=brut, **options_droits)
    arret_au_moins = invalidite_au_moins = deces_au_moins = False
    haut = None
    if brut_par_le_net:
        haut = O.droits(revenu_brut_annuel=_BRUT_SANS_LIMITE, **options_droits)
        arret_au_moins = _tranches(droits.arret) != _tranches(haut.arret)
        invalidite_au_moins = _pensions(droits.invalidite) != _pensions(haut.invalidite)
        deces_au_moins = (droits.deces.capitaux, droits.deces.rentes) != (haut.deces.capitaux, haut.deces.rentes)
    manques.extend(droits.manques)
    hypotheses.extend(droits.hypotheses)

    besoin_mensuel = None
    if revenu_net_annuel is not None and revenu_net_annuel > 0:
        besoin_annuel = revenu_net_annuel * taux_maintien_pct / 100
        if frais_professionnels_annuels:
            besoin_annuel += frais_professionnels_annuels
        besoin_mensuel = round(besoin_annuel / 12, 2)
    elif statut != "sans_activite" and besoin_arret_mensuel is None:
        manques.append("le revenu net d'activité, qui fixe le revenu à maintenir")
    # Les besoins saisis prennent la place du revenu net d'activité, risque par risque ;
    # l'hypothèse le dit.
    besoin_invalidite = None if besoin_mensuel is None else round(besoin_mensuel * 12, 2)
    if besoin_invalidite_annuel is not None and besoin_invalidite_annuel > 0:
        besoin_invalidite = round(float(besoin_invalidite_annuel), 2)
        hypotheses.append(f"Revenu à maintenir en invalidité : {_eur(besoin_invalidite)} par an (fixé par le conseiller).")
    if besoin_arret_mensuel is not None and besoin_arret_mensuel > 0:
        besoin_mensuel = round(float(besoin_arret_mensuel), 2)
        hypotheses.append(f"Revenu à maintenir en arrêt de travail : {_eur(besoin_mensuel)} par mois (fixé par le conseiller).")
    collectif = C.GarantiesCollectives(
        assiette=C.normaliser_assiette(collectif_assiette) or (collectif_assiette if collectif_assiette in C.ASSIETTES else None),
        capital_deces_pct=collectif_capital_deces_pct,
        capital_deces=capital_deces_collectifs,
        ij_pct=collectif_ij_pct,
        ij_jour=ij_collectifs_jour,
        ij_franchise_jours=collectif_ij_franchise_jours,
        ij_fin_jour=collectif_ij_fin_jour,
        invalidite_pct={1: collectif_invalidite_cat1_pct, 2: collectif_invalidite_cat2_pct, 3: collectif_invalidite_cat3_pct},
        rente_invalidite=rente_invalidite_collectifs,
        rente_education_pct=collectif_rente_education_pct,
        rente_conjoint_pct=collectif_rente_conjoint_pct,
    )
    brut_collectif = revenu_brut_annuel if (revenu_brut_annuel or 0) > 0 else None
    if not collectif.vide and any((collectif_capital_deces_pct, collectif_ij_pct, collectif_invalidite_cat1_pct,
                                   collectif_invalidite_cat2_pct, collectif_invalidite_cat3_pct,
                                   collectif_rente_education_pct, collectif_rente_conjoint_pct)):
        base = C.assiette(brut_collectif, collectif.assiette, annee)
        if base is None:
            manques.append("le salaire brut, sur lequel le contrat collectif calcule ses garanties")
        else:
            hypotheses.append(
                f"Contrat collectif : garanties en pourcentage du salaire brut de "
                f"{_eur(brut_collectif)} par an pris sur les "
                f"{C.LIBELLES_ASSIETTE[collectif.assiette or P.ASSIETTE_COLLECTIVE_PAR_DEFAUT]}"
                f" du plafond de la sécurité sociale, soit {_eur(base)}"
                + ("" if collectif.assiette else " (assiette non précisée, celle des contrats usuels)")
                + " ; indemnités et rentes garanties sécurité sociale comprise."
            )

    # --- Arrêt de travail ---------------------------------------------------------------
    arret = None
    if droits.arret is not None:
        contrats: list[Tranche] = []
        horizon = P.HORIZON_ARRET_JOURS
        if ij_contrats_jour:
            # La franchise d'un accident, quand l'arrêt étudié en est un.
            franchise = franchise_contrats_jours
            if cause == "accident_travail" and franchise_accident_contrats_jours is not None:
                franchise = franchise_accident_contrats_jours
            debut = (franchise or 0) + 1
            fin = min(int(ij_contrats_fin_jour), horizon) if ij_contrats_fin_jour else horizon
            if debut <= fin:
                contrats.append(Tranche(debut, fin, float(ij_contrats_jour)))
        # LE CONTRAT COLLECTIF : ce qu'il chiffre en euros s'ajoute ; ce qu'il garantit en
        # pourcentage du salaire brut est un NIVEAU, sécurité sociale et employeur compris (la
        # règle des contrats d'entreprise), net de CSG et de CRDS comme les indemnités du
        # régime : il verse la différence, jamais moins que rien.
        collectifs: list[Tranche] = []
        niveaux_collectifs: list[Tranche] = []
        debut_c = (collectif.ij_franchise_jours or 0) + 1
        fin_c = min(int(collectif.ij_fin_jour), horizon) if collectif.ij_fin_jour else horizon
        if debut_c <= fin_c:
            if collectif.ij_jour:
                collectifs.append(Tranche(debut_c, fin_c, float(collectif.ij_jour)))
            niveau = C.niveau_ij_collectif_jour(collectif, brut_collectif, annee)
            if niveau:
                niveaux_collectifs.append(Tranche(debut_c, fin_c, round(niveau * (1 - P.prelevements_ij_pct(jour) / 100), 2)))
        # LE MAINTIEN DE SALAIRE CONVENTIONNEL : la convention collective ou l'accord
        # d'entreprise qui garantit le salaire net entier pendant un nombre de jours ;
        # l'employeur verse ce que le régime ne verse pas. Il tient lieu du maintien légal (art.
        # L1226-1 du code du travail : « sauf dispositions conventionnelles plus favorables »).
        maintien: list[Tranche] = []
        if maintien_salaire_jours and statut in ("salarie", "dirigeant_assimile"):
            if revenu_net_annuel:
                maintien.append(Tranche(1, min(int(maintien_salaire_jours), horizon), round(float(revenu_net_annuel) / 365, 2)))
                hypotheses.append(
                    f"Maintien du salaire net par l'employeur pendant {int(maintien_salaire_jours)} jours "
                    "(convention ou accord d'entreprise), indemnités de la sécurité sociale comprises."
                )
            else:
                manques.append("le revenu net, que le maintien de salaire de l'employeur garantit")
        debut_maintien_inconnu, fin_maintien_inconnu = 1, 0
        if (
            statut == "salarie"
            and anciennete_ans is None
            and droits.arret.obligatoire
            and revenu_net_annuel
        ):
            m = P.MAINTIEN_EMPLOYEUR
            j1, j2 = m.durees[-1][1], m.durees[-1][2]
            debut_maintien_inconnu = 1 if cause == "accident_travail" else m.carence_jours + 1
            fin_maintien_inconnu = debut_maintien_inconnu + j1 + j2 - 1
        sources = [list(droits.arret.obligatoire), list(droits.arret.employeur), contrats,
                   collectifs, niveaux_collectifs, maintien]
        # Les jours où le minimum cesse d'être sûr bornent aussi les périodes : la fenêtre
        # d'un maintien inconnu, les tranches du brut maximum.
        if fin_maintien_inconnu:
            sources.append([Tranche(debut_maintien_inconnu, fin_maintien_inconnu, 0.0)])
        if arret_au_moins and haut is not None and haut.arret is not None:
            sources += [list(haut.arret.obligatoire), list(haut.arret.employeur)]
        periodes = []
        for du, au in bornes(sources, P.HORIZON_ARRET_JOURS):
            obligatoire_jour = montant_le_jour(droits.arret.obligatoire, du)
            employeur_jour = montant_le_jour(droits.arret.employeur, du)
            # Le maintien conventionnel REMPLACE le maintien légal, qu'il améliore : pendant
            # ses jours, le salaire net entier ; après, rien de l'employeur.
            maintenu = bool(maintien)
            if maintenu:
                employeur_jour = max(montant_le_jour(maintien, du) - obligatoire_jour, 0.0)
            niveau = montant_le_jour(niveaux_collectifs, du)
            collectif_jour = montant_le_jour(collectifs, du) + max(niveau - obligatoire_jour - employeur_jour, 0.0)
            periodes.append(
                Periode(
                    du_jour=du,
                    au_jour=au,
                    obligatoire_jour=round(obligatoire_jour, 2),
                    employeur_jour=round(employeur_jour, 2),
                    contrats_jour=round(montant_le_jour(contrats, du), 2),
                    besoin_mensuel=besoin_mensuel,
                    obligatoire_au_moins=arret_au_moins and _verse_moins(droits.arret, haut.arret, du, au),
                    employeur_au_moins=(du <= fin_maintien_inconnu and au >= debut_maintien_inconnu) and not maintenu,
                    contrats_au_moins=contrats_sans_montant > 0,
                    collectif_jour=round(collectif_jour, 2),
                )
            )
        periodes = _fusionner(periodes)
        if franchise_hospitalisation_contrats_jours is not None and ij_contrats_jour:
            hypotheses.append(
                f"Contrats individuels : en cas d'hospitalisation, la franchise est de "
                f"{int(franchise_hospitalisation_contrats_jours)} jours."
            )
        arret = ArretDeTravail(
            periodes=tuple(periodes),
            besoin_mensuel=besoin_mensuel,
            franchise_contrats=franchise_contrats_jours if ij_contrats_jour else None,
            notes=droits.arret.notes,
            sources=tuple(_sources_arret(periodes, statut, caisse_liberale, fonction_publique, niveaux_collectifs)),
            besoin_saisi=besoin_arret_mensuel is not None and besoin_arret_mensuel > 0,
        )

    # --- Invalidité ---------------------------------------------------------------------
    invalidite = None
    if droits.invalidite is not None:
        inv = droits.invalidite
        taux_pension = 0.0 if inv.exoneree else O.taux_prelevements_pension(revenu_fiscal_reference, nombre_parts, annee, domicile)
        nette = None
        if inv.totale_annuelle is not None:
            nette = round(inv.totale_annuelle * (1 - taux_pension / 100), 2)
        annees = None
        if annee_naissance is not None:
            annees = max(O.age_legal_retraite(annee_naissance) - (jour.year - annee_naissance), 0)
        # L'INVALIDITÉ PAR TAUX : la pension des régimes à chaque niveau (la 1re catégorie
        # au-delà de 66 %, la 2e à 100 %, la 3e en perte totale d'autonomie ; rien sous 66 %,
        # seuil de toute pension d'invalidité), les rentes des contrats collectifs (un niveau
        # garanti, pension comprise) et individuels (ce que chaque contrat verse au niveau
        # atteint).
        regime_brut: dict[str, float] = {}
        regime_au_moins: dict[str, bool] = {}
        if inv.partielle_annuelle is not None:
            regime_brut["66"] = inv.partielle_annuelle
        if inv.totale_annuelle is not None:
            regime_brut["100"] = inv.totale_annuelle
            regime_brut["ptia"] = inv.ptia_annuelle if inv.ptia_annuelle is not None else inv.totale_annuelle
            regime_au_moins["ptia"] = inv.ptia_annuelle is None
        individuels = C.par_seuil({
            "33": rente_invalidite_33_contrats, "66": rente_invalidite_66_contrats,
            "100": rente_invalidite_contrats, "ptia": rente_invalidite_ptia_contrats,
        })
        collectives, _chiffre = C.rentes_invalidite_collectives(collectif, brut_collectif, annee, regime_brut)
        libelle_regime = _libelle_regime_invalidite(statut, caisse_liberale, fonction_publique, cause)
        par_taux = []
        for seuil in C.SEUILS_INVALIDITE:
            lignes = []
            if regime_brut.get(seuil):
                # LA MAJORATION POUR TIERCE PERSONNE N'EST SOUMISE À AUCUN PRÉLÈVEMENT (ni CSG, ni
                # CRDS, ni CASA, ni impôt ; service-public.gouv.fr F672, vérifié le 01/04/2026) :
                # seule la pension l'est.
                majoration = (
                    max(inv.ptia_annuelle - inv.totale_annuelle, 0.0)
                    if seuil == "ptia" and inv.ptia_annuelle is not None else 0.0
                )
                lignes.append(LigneInvalidite(
                    "regimes", libelle_regime,
                    round((regime_brut[seuil] - majoration) * (1 - taux_pension / 100) + majoration, 2),
                    au_moins=regime_au_moins.get(seuil, False) or (invalidite_au_moins and seuil != "33"),
                ))
            if collectives.get(seuil):
                lignes.append(LigneInvalidite("collectifs", "Contrats collectifs", collectives[seuil]))
            if individuels.get(seuil):
                lignes.append(LigneInvalidite("individuels", "Contrats individuels", round(individuels[seuil], 2),
                                              au_moins=contrats_sans_montant > 0))
            capital = float(capital_invalidite_contrats or 0.0) if seuil in ("100", "ptia") else 0.0
            if not lignes and not capital:
                continue
            par_taux.append(NiveauInvalidite(seuil, C.LIBELLES_SEUIL[seuil], tuple(lignes), besoin_invalidite, round(capital, 2)))
        invalidite = Invalidite(
            obligatoire_brute_annuelle=inv.totale_annuelle,
            obligatoire_partielle_annuelle=inv.partielle_annuelle,
            obligatoire_nette_annuelle=nette,
            contrats_annuels=round(float(individuels.get("100") or 0.0) + float(collectives.get("100") or 0.0), 2),
            besoin_annuel=besoin_invalidite,
            annees_jusqu_a_la_retraite=annees,
            notes=inv.notes,
            obligatoire_au_moins=invalidite_au_moins and inv.totale_annuelle is not None,
            contrats_au_moins=contrats_sans_montant > 0,
            par_taux=tuple(par_taux),
            besoin_saisi=besoin_invalidite_annuel is not None and besoin_invalidite_annuel > 0,
        )

    # --- Décès --------------------------------------------------------------------------
    sam = None
    plafond = P.pass_annuel(annee)
    if plafond is not None:
        base_sam = revenu_moyen_invalidite or brut
        sam = None if not base_sam else min(float(base_sam), plafond)
    reversions, h_rev, m_rev = O.reversions_acquises(
        statut=statut, jour=jour, annee=annee, annee_naissance=annee_naissance,
        trimestres_acquis=trimestres_acquis, sam=sam,
        points_complementaire=points_retraite_complementaire,
        traitement=traitement_indiciaire_brut_annuel or revenu_brut_annuel,
    )
    if brut_par_le_net and not revenu_moyen_invalidite and plafond is not None and sam is not None and sam < plafond:
        # La réversion sur un salaire annuel moyen tiré du net : un minimum.
        haut_rev, _, _ = O.reversions_acquises(
            statut=statut, jour=jour, annee=annee, annee_naissance=annee_naissance,
            trimestres_acquis=trimestres_acquis, sam=plafond,
            points_complementaire=points_retraite_complementaire,
            traitement=traitement_indiciaire_brut_annuel or revenu_brut_annuel,
        )
        deces_au_moins = deces_au_moins or tuple(haut_rev) != tuple(reversions)
    if en_couple and situation == "marie":
        hypotheses.extend(h_rev)
        manques.extend(m_rev)
    elif statut == "fonctionnaire" and enfants_a_charge:
        hypotheses.extend(h for h in h_rev if "orphelin" in h)
    deces = _deces(
        reversions=reversions,
        situation=situation,
        droits=droits,
        jour=jour,
        annee=annee,
        statut=statut,
        revenu_net_annuel=revenu_net_annuel,
        en_couple=en_couple,
        revenu_net_conjoint=revenu_net_conjoint,
        annee_naissance_conjoint=annee_naissance_conjoint,
        enfants_a_charge=enfants_a_charge,
        enfants_moins_de_14_ans=enfants_moins_de_14_ans,
        age_plus_jeune_enfant=age_plus_jeune_enfant,
        age_aine_enfant=age_aine_enfant,
        ages_enfants=ages_enfants,
        capital_restant_du=capital_restant_du,
        capital_assure_deces=capital_assure_deces,
        capital_deces_contrats=capital_deces_contrats,
        rente_conjoint_contrats=rente_conjoint_contrats,
        rente_education_contrats=rente_education_contrats,
        taux_maintien_pct=taux_maintien_pct,
        age_fin_etudes=age_fin_etudes,
        duree_maintien_ans=duree_maintien_ans,
        manques=manques,
        hypotheses=hypotheses,
        capital_deces_collectif=C.capital_deces_collectif(collectif, brut_collectif, annee)[0],
        rentes_collectives=_rentes_collectives(collectif, brut_collectif, annee, hypotheses),
        besoin_deces_capital=besoin_deces_capital,
        besoin_deces_revenu_annuel=besoin_deces_revenu_annuel,
    )

    # Les rentes des survivants comptées au minimum : sur le net faute de brut, ou la réversion
    # d'un conjoint marié non chiffrée faute de carrière ; un contrat sans montant compte pour 0.
    # La perte de revenus et l'écart deviennent des maximums.
    rentes_au_moins = deces_au_moins or bool(en_couple and situation == "marie" and m_rev)
    deces = replace(
        deces,
        rentes_au_moins=deces_au_moins,
        au_plus=bool((rentes_au_moins and deces.perte_revenus) or contrats_sans_montant > 0),
    )
    if brut_par_le_net:
        net = f"{revenu_net_annuel:,.0f}".replace(",", "\u202f")
        if arret_au_moins or invalidite_au_moins or deces_au_moins:
            hypotheses.append(
                f"Salaire brut non saisi : les prestations de la sécurité sociale sont calculées "
                f"sur le salaire net de {net} € par an, que le brut égale au moins (le net est "
                "le brut moins les cotisations salariales) ; elles sont des minimums, les "
                "écarts des maximums."
            )
            manques.append(
                "le salaire brut, qui chiffre exactement les prestations de la sécurité sociale "
                "(comptées au minimum, sur le salaire net)"
            )
        else:
            hypotheses.append(
                f"Salaire brut non saisi : il est au moins égal au salaire net de {net} € par an "
                "(le net est le brut moins les cotisations salariales) ; à ce niveau, les prestations de "
                "la sécurité sociale atteignent leur plafond, le brut exact n'y change rien."
            )

    if contrats_sans_montant:
        manques.append(
            f"les garanties de {contrats_sans_montant} contrat"
            f"{'s' if contrats_sans_montant > 1 else ''} de prévoyance en place, dont le "
            "montant n'est pas connu : ils ne sont comptés pour rien"
        )
    if assurance_vie:
        hypotheses.append(
            "Les contrats d'assurance-vie (épargne transmise aux bénéficiaires désignés) ne "
            "sont pas comptés dans la couverture : ils restent disponibles au décès, en sus."
        )

    madelin = O.plafond_madelin(statut, revenu_net_annuel or revenu_brut_annuel, annee)

    return ResultatPrevoyance(
        statut=statut,
        caisse=caisse_liberale if statut == "profession_liberale" else None,
        cause_arret=cause,
        fonction_publique=fonction_publique if statut == "fonctionnaire" else None,
        situation_couple=situation,
        annee_bareme=annee,
        jour=jour,
        age=age,
        revenu_net_annuel=revenu_net_annuel,
        revenu_brut_annuel=revenu_brut_annuel,
        taux_maintien_pct=taux_maintien_pct,
        arret=arret,
        invalidite=invalidite,
        deces=deces,
        madelin=madelin,
        hypotheses=tuple(dict.fromkeys(hypotheses)),
        manques=tuple(dict.fromkeys(manques)),
        alertes=tuple(alertes),
        non_couvert=tuple(non_couvert),
        sources=O.sources(statut, caisse_liberale, annee, cause),
    )


# Un brut plus haut que tout plafond des régimes (le plus haut : 8 plafonds annuels de la
# sécurité sociale, salaire utile d'une rente d'accident du travail) : il donne le maximum de
# chaque prestation qui croît avec le brut.
_BRUT_SANS_LIMITE = 1e9


def _tranches(arret) -> tuple | None:
    return None if arret is None else (arret.obligatoire, arret.employeur)


def _verse_moins(bas, haut, du: int, au: int) -> bool:
    """Sur ces jours, le régime et l'employeur versent-ils moins au brut minimum qu'au brut
    maximum ? Un maintien de salaire comble la différence : le total, alors, est sûr."""
    if haut is None:
        return bas is not None
    tranches = list(bas.obligatoire) + list(bas.employeur) + list(haut.obligatoire) + list(haut.employeur)
    jours = {du} | {t.du_jour for t in tranches if du < t.du_jour <= au} | {t.au_jour + 1 for t in tranches if du < t.au_jour + 1 <= au}
    for j in jours:
        b = montant_le_jour(bas.obligatoire, j) + montant_le_jour(bas.employeur, j)
        h = montant_le_jour(haut.obligatoire, j) + montant_le_jour(haut.employeur, j)
        if round(h - b, 2) > 0:
            return True
    return False


def _pensions(inv) -> tuple | None:
    return None if inv is None else (inv.totale_annuelle, inv.partielle_annuelle)


def _fusionner(periodes: list[Periode]) -> list[Periode]:
    """Deux périodes voisines qui versent la même chose (et au même degré de
    certitude) n'en font qu'une."""
    sortie: list[Periode] = []

    def cle(x: Periode) -> tuple:
        return (x.obligatoire_jour, x.employeur_jour, x.contrats_jour, x.collectif_jour,
                x.obligatoire_au_moins, x.employeur_au_moins, x.contrats_au_moins)

    for p in periodes:
        if sortie and cle(sortie[-1]) == cle(p):
            prec = sortie.pop()
            p = replace(p, du_jour=prec.du_jour)
        sortie.append(p)
    return sortie


def _deces(
    *,
    droits,
    reversions,
    situation: str,
    jour: date,
    annee: int,
    statut: str,
    revenu_net_annuel,
    en_couple,
    revenu_net_conjoint,
    annee_naissance_conjoint,
    enfants_a_charge,
    enfants_moins_de_14_ans,
    age_plus_jeune_enfant,
    age_aine_enfant,
    ages_enfants,
    capital_restant_du,
    capital_assure_deces,
    capital_deces_contrats,
    rente_conjoint_contrats,
    rente_education_contrats,
    taux_maintien_pct,
    age_fin_etudes,
    duree_maintien_ans,
    manques: list[str],
    hypotheses: list[str],
    capital_deces_collectif: float | None = None,
    rentes_collectives: tuple = (),
    besoin_deces_capital: float | None = None,
    besoin_deces_revenu_annuel: float | None = None,
) -> Deces:
    notes: list[str] = list(droits.deces.notes)
    capitaux = [LigneDeces(c.libelle, c.montant, "capital") for c in droits.deces.capitaux]
    if capital_deces_collectif:
        capitaux.append(LigneDeces("Capitaux décès des contrats collectifs", float(capital_deces_collectif), "capital"))
    if capital_deces_contrats:
        capitaux.append(LigneDeces("Capitaux décès des contrats en place", float(capital_deces_contrats), "capital"))
    capital_saisi = None
    if besoin_deces_capital is not None and besoin_deces_capital > 0:
        capital_saisi = float(besoin_deces_capital)
        hypotheses.append(f"Besoin en capital au décès : {_eur(capital_saisi)} (fixé par le conseiller).")
    revenu_saisi = besoin_deces_revenu_annuel if (besoin_deces_revenu_annuel or 0) > 0 else None

    # Les crédits.
    couverts = None
    if capital_restant_du is not None and capital_restant_du > 0:
        if capital_assure_deces is not None:
            couverts = min(float(capital_assure_deces), float(capital_restant_du))
        else:
            manques.append(
                "la quotité de l'assurance emprunteur sur cette tête : le capital restant dû "
                "est donné en fourchette (aucun remboursement, remboursement complet)"
            )

    # La durée du maintien de revenu.
    enfants = max(int(enfants_a_charge or 0), 0)
    if duree_maintien_ans is not None:
        duree = max(int(duree_maintien_ans), 0)
        hypotheses.append(f"Maintien du niveau de vie des survivants pendant {duree} ans (saisi).")
    elif enfants and age_plus_jeune_enfant is not None:
        duree = max(age_fin_etudes - int(age_plus_jeune_enfant), 0)
        hypotheses.append(
            f"Maintien du niveau de vie des survivants jusqu'aux {age_fin_etudes} ans du plus "
            f"jeune enfant, soit {duree} ans."
        )
    elif enfants:
        duree = 0
        manques.append("l'âge du plus jeune enfant, qui fixe la durée du maintien de revenu")
    else:
        duree = 0
        hypotheses.append(
            "Sans enfant à charge, aucun maintien de revenu n'est compté par défaut : une "
            "durée de soutien au conjoint se saisit."
        )

    # Le niveau de vie à maintenir (échelle de l'Insee).
    moins_14 = enfants if enfants_moins_de_14_ans is None else min(max(enfants_moins_de_14_ans, 0), enfants)
    plus_14 = enfants - moins_14
    cible = survivants = perte = None
    besoin_revenus = None
    premiere: list[LigneDeces] = []
    rentes: list[LigneDeces] = []
    if (revenu_net_annuel is not None or revenu_saisi is not None) and duree > 0:
        conjoint_revenu = float(revenu_net_conjoint or 0.0) if en_couple else 0.0
        if revenu_saisi is not None:
            # Le besoin en revenus saisi : ce que les survivants doivent recevoir chaque année en
            # sus du revenu propre du conjoint.
            cible = round(conjoint_revenu + float(revenu_saisi), 2)
            hypotheses.append(
                f"Besoin en revenus des survivants : {_eur(float(revenu_saisi))} par an (fixé par le "
                f"conseiller), pendant {duree} ans."
            )
        else:
            if en_couple and revenu_net_conjoint is None:
                manques.append("le revenu du conjoint : le niveau de vie du foyer est compté sur le seul revenu de l'assuré")
            revenu_foyer = float(revenu_net_annuel) + conjoint_revenu
            uc_avant = _unites(en_couple, moins_14, plus_14, avec_assure=True)
            uc_apres = _unites(en_couple, moins_14, plus_14, avec_assure=False)
            cible = round(revenu_foyer / uc_avant * uc_apres * taux_maintien_pct / 100, 2)
            hypotheses.append(
                f"Niveau de vie des survivants : revenu du foyer divisé par ses unités de "
                f"consommation ({_uc(uc_avant)} avant, {_uc(uc_apres)} après le décès, échelle de "
                f"l'Insee), maintenu à {taux_maintien_pct:g} %."
            )
        besoin_revenus = round(max(cible - conjoint_revenu, 0.0), 2)
        # Les âges des enfants, pour les rentes d'orphelin qui cessent enfant par enfant. Tous
        # connus : exacts. Le plus jeune et l'aîné : les autres à l'âge de l'aîné, une borne
        # basse des rentes. Le plus jeune seul : tous à son âge, une borne haute, dite.
        ages = None
        if ages_enfants is not None and len(ages_enfants) == enfants:
            ages = tuple(int(a) for a in ages_enfants)
        elif age_plus_jeune_enfant is not None and age_aine_enfant is not None and enfants:
            jeune, aine = int(age_plus_jeune_enfant), max(int(age_aine_enfant), int(age_plus_jeune_enfant))
            ages = (jeune,) + (aine,) * (enfants - 1)
            if enfants > 2:
                hypotheses.append(
                    "Rentes d'orphelin : les enfants entre le plus jeune et l'aîné sont comptés à "
                    "l'âge de l'aîné, une borne basse."
                )
        elif enfants > 1 and age_plus_jeune_enfant is not None:
            hypotheses.append(
                "Rentes d'orphelin : sans l'âge de l'aîné, chaque enfant est compté à l'âge du "
                "plus jeune, une borne haute."
            )
            manques.append("l'âge de l'aîné des enfants, qui borne les rentes d'orphelin")
        # Ce que les survivants perçoivent, année par année.
        annuelles = O.rentes_survivants(
            rentes=tuple(droits.deces.rentes) + tuple(reversions) + tuple(rentes_collectives),
            annee=annee,
            jour=jour,
            situation_couple=situation,
            annee_naissance_conjoint=annee_naissance_conjoint,
            revenu_conjoint=conjoint_revenu,
            enfants=enfants,
            duree=duree,
            age_plus_jeune_enfant=age_plus_jeune_enfant,
            ages_enfants=ages,
            age_fin_etudes=age_fin_etudes,
        )
        contrats_annuels = float(rente_conjoint_contrats or 0.0) + float(rente_education_contrats or 0.0)
        perte = 0.0
        for k in range(duree):
            recu = conjoint_revenu + annuelles.par_annee[k] + contrats_annuels
            perte += max(cible - recu, 0.0)
        perte = round(perte, 2)
        survivants = round(conjoint_revenu, 2)
        for libelle, total in annuelles.totaux:
            if total > 0:
                rentes.append(LigneDeces(libelle, round(total, 2), "rentes"))
        if rente_conjoint_contrats:
            rentes.append(LigneDeces("Rente de conjoint des contrats", round(float(rente_conjoint_contrats) * duree, 2), "rentes"))
        if rente_education_contrats:
            rentes.append(LigneDeces("Rentes d'éducation des contrats", round(float(rente_education_contrats) * duree, 2), "rentes"))
        premiere = [LigneDeces(libelle, montant, nature) for libelle, nature, montant in annuelles.premiere_annee]
        if rente_conjoint_contrats:
            premiere.append(LigneDeces("Rente de conjoint des contrats", round(float(rente_conjoint_contrats), 2), "conjoint"))
        if rente_education_contrats:
            premiere.append(LigneDeces("Rentes d'éducation des contrats", round(float(rente_education_contrats), 2), "enfants"))
        notes.extend(annuelles.notes)
    elif revenu_net_annuel is None and statut != "sans_activite":
        pass  # déjà dit : le revenu net manque

    return Deces(
        credits_restant_du=None if capital_restant_du is None else float(capital_restant_du),
        credits_couverts=None if couverts is None else round(couverts, 2),
        revenu_cible_annuel=cible,
        revenu_survivants_annuel=survivants,
        duree_ans=duree,
        perte_revenus=perte,
        capitaux=tuple(capitaux),
        rentes=tuple(rentes),
        notes=tuple(notes),
        besoin_revenus_annuel=besoin_revenus,
        rentes_premiere_annee=tuple(premiere),
        besoin_capital_saisi=capital_saisi,
        besoin_revenus_saisi=revenu_saisi is not None,
    )


def _uc(n: float) -> str:
    return f"{n:g}".replace(".", ",")


def _regime_de_la_caisse(caisse: str | None) -> str:
    """« CARMF (médecins) » -> « Régime des médecins (CARMF) », comme les relevés des
    caisses le disent ; une section sans profession nommée garde son sigle."""
    libelle = O.LIBELLES_CAISSE.get(caisse or "")
    if not libelle or caisse == "autre_section":
        return "Caisse de la profession"
    if " (" in libelle:
        sigle, profession = libelle.rstrip(")").split(" (", 1)
        return f"Régime des {profession} ({sigle})"
    return libelle


def _libelle_regime_invalidite(statut: str, caisse: str | None, fonction: str | None, cause: str) -> str:
    """Le nom de la pension d'invalidité du régime de la personne."""
    if statut == "fonctionnaire":
        return "Retraite pour invalidité"
    if statut == "profession_liberale":
        return _regime_de_la_caisse(caisse)
    if statut == "independant":
        return "Sécurité sociale des indépendants"
    if cause == "accident_travail":
        return "Sécurité sociale (rente d'incapacité permanente)"
    return "Sécurité sociale"


def _libelle_regime_arret(statut: str, caisse: str | None, du_jour: int) -> str:
    if statut == "profession_liberale":
        if du_jour <= 90 and caisse != "cnbf":
            return "Régime commun des professions libérales (CNAVPL)"
        return _regime_de_la_caisse(caisse)
    if statut == "independant":
        return "Sécurité sociale des indépendants"
    if statut == "fonctionnaire":
        return "Traitement maintenu (congé de maladie)"
    return "Sécurité sociale"


def _sources_arret(
    periodes: list[Periode], statut: str, caisse: str | None, fonction: str | None,
    niveaux_collectifs: list[Tranche] | None = None,
) -> list[LigneIj]:
    """Les sources d'indemnités, comme un tableau d'indemnités journalières les montre :
    les périodes voisines où une même source verse le même montant n'en font qu'une. Un
    contrat collectif qui garantit un NIVEAU se dit par ce niveau, une ligne par tranche,
    plutôt que par le complément qu'il verse jour après jour."""
    del fonction
    lignes: list[LigneIj] = []
    niveaux = list(niveaux_collectifs or [])
    for groupe, montant, au_moins in (
        ("regimes", lambda p: p.obligatoire_jour, lambda p: p.obligatoire_au_moins),
        ("employeur", lambda p: p.employeur_jour, lambda p: p.employeur_au_moins),
        ("collectifs", lambda p: p.collectif_jour, lambda p: p.collectif_au_moins),
        ("individuels", lambda p: p.contrats_jour, lambda p: p.contrats_au_moins),
    ):
        courante = None
        if groupe == "collectifs" and niveaux:
            lignes.extend(LigneIj("collectifs", "Contrats collectifs", round(t.par_jour, 2), t.du_jour, t.au_jour, niveau=True)
                          for t in niveaux)
            continue
        for p in periodes:
            v = round(montant(p), 2)
            if v <= 0:
                courante = None
                continue
            if groupe == "regimes":
                libelle = _libelle_regime_arret(statut, caisse, p.du_jour)
            else:
                libelle = {"employeur": "Maintien de salaire de l'employeur", "collectifs": "Contrats collectifs",
                           "individuels": "Contrats individuels"}[groupe]
            if courante is not None and courante.libelle == libelle and courante.par_jour == v and courante.au_jour + 1 == p.du_jour:
                courante = replace(courante, au_jour=p.au_jour)
                lignes[-1] = courante
                continue
            courante = LigneIj(groupe, libelle, v, p.du_jour, p.au_jour, au_moins=bool(au_moins(p)))
            lignes.append(courante)
    return lignes


def _rentes_collectives(collectif, brut, annee: int, hypotheses: list[str]) -> tuple:
    """Les rentes éducation et de conjoint d'un contrat collectif en % du salaire, comme
    des rentes de survivants : par enfant tant qu'il a l'âge de la garantie, au conjoint
    (marié, pacsé) sur la durée du maintien de revenu."""
    montants, _chiffre = C.rentes_survivants_collectives(collectif, brut, annee)
    rentes = []
    if montants.get("education"):
        rentes.append(O.RenteSurvivant(
            "Rentes éducation des contrats collectifs", montants["education"], "enfants",
            marie_seulement=False, age_fin=P.RENTE_EDUCATION_COLLECTIVE_AGE_FIN,
            age_fin_etudes=P.RENTE_EDUCATION_COLLECTIVE_AGE_FIN_ETUDES,
        ))
        hypotheses.append(
            f"Rente éducation du contrat collectif : {_eur(montants['education'])} par an et par enfant, "
            f"jusqu'à {P.RENTE_EDUCATION_COLLECTIVE_AGE_FIN} ans ({P.RENTE_EDUCATION_COLLECTIVE_AGE_FIN_ETUDES} "
            "en cas d'études), l'âge de la garantie type quand le contrat ne le dit pas."
        )
    if montants.get("conjoint"):
        rentes.append(O.RenteSurvivant(
            "Rente de conjoint des contrats collectifs", montants["conjoint"], "conjoint", marie_seulement=False,
        ))
    return tuple(rentes)
