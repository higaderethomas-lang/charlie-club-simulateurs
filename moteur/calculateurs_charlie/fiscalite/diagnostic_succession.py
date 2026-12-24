"""Le diagnostic succession d'un foyer : premier et second décès, droits, comparaisons.

Ce module assemble trois moteurs :
- la dévolution civile (`devolution` : liquidation du régime, héritiers, réserve) ;
- les droits d'un héritier sur sa part (`droits_succession` : abattements, barème, rappel des
  donations de moins de quinze ans, 757 B) et le prélèvement de l'art. 990 I, écrit ici pour la
  seule raison que l'abattement s'y partage en cas de clause démembrée ;
- la valeur de l'usufruit et de la nue-propriété (`bareme_usufruit`, art. 669 du CGI), les droits
  de donation (`droits_donation`) et les frais tarifés (`frais_succession`). Un fait absent se dit
  dans les avertissements.

LES RÈGLES FISCALES PROPRES AU DIAGNOSTIC, vérifiées :
- art. 764 bis du CGI : abattement de 20 % sur la résidence principale occupée au jour du décès
  par le conjoint, le partenaire de Pacs ou un enfant mineur ;
- art. 764 I 3° : les meubles meublants au forfait de 5 % de l'actif, sur demande (ils ne figurent
  pas au patrimoine déclaré) ;
- art. 775 : frais funéraires déductibles dans la limite de 1 500 EUR ;
- art. 796-0 bis et 796-0 ter : conjoint, partenaire de Pacs et frère ou sœur qui en remplit les
  conditions, exonérés de droits et du prélèvement de l'art. 990 I (BOFiP BOI-TCAS-AUT-60-20230330
  § 120) ;
- art. 990 I, clause démembrée : usufruitier et nus-propriétaires sont bénéficiaires au prorata de
  l'art. 669, l'abattement de 152 500 EUR se répartit dans la même proportion, et la fraction du
  conjoint exonéré est perdue (même BOFiP, § 310 et 320) ;
- art. 757 B : l'abattement global de 30 500 EUR se répartit entre les seuls bénéficiaires
  taxables, au prorata de leurs primes (BOI-ENR-DMTG-10-10-20-20-20230330 § 210 et 220), et selon
  l'art. 669 en cas de clause démembrée (§ 225) ;
- art. 1133 : l'usufruit qui s'éteint au second décès rejoint la nue-propriété sans droits ; art.
  768 et 774 bis : la dette de restitution d'un quasi-usufruit reste déductible quand il ne s'agit
  pas d'une somme dont le défunt s'était réservé l'usufruit (cas des capitaux d'une clause
  démembrée, lecture du texte, le commentaire du BOFiP n'a pas été lu).

- art. 1527 du Code civil (LEGIARTI000044073157, en vigueur depuis le 2022-01-01) : al. 2,
  l'avantage matrimonial est « sans effet pour tout l'excédent » de la quotité de l'art. 1094-1
  (LEGIARTI000006435800) quand un enfant n'est pas issu des deux époux ; al. 3, ces enfants
  peuvent renoncer à l'action, dans les formes des art. 929 à 930-1, avant le décès du survivant.
  Chiffré en valeur (art. 924, LEGIARTI000006433760), l'action ouverte aux seuls enfants d'une
  autre union ; ce qu'ils reçoivent est taxé comme une part de succession en ligne directe
  (lecture du texte : l'excédent est sans effet, il revient à la succession ; BOFiP non lu) ;
- art. 779 I du CGI (LEGIARTI000026292566, en vigueur depuis le 2013-01-01) : l'abattement de 100
  000 EUR vaut pour « chacun des enfants vivants ou représentés par suite de prédécès ou de
  renonciation », et « se divise d'après les règles de la dévolution légale » entre les
  représentants ; service-public F14198 (mise à jour du 2026-02-09) : abattement et barème du
  représenté, partagés entre les représentants ;
- art. 785 du CGI : abrogé le 2006-12-31 (Légifrance, version en vigueur du 1979-07-01 au
  2006-12-31) ; aucune règle fiscale propre à la renonciation depuis : le renonçant non représenté
  perd son abattement, ses cohéritiers taxent leur part accrue à leur lien ;
- art. 913, 920, 923 et 924 du Code civil : un legs s'impute sur la quotité disponible, se réduit
  à elle, le légataire indemnise les réservataires de l'excédent ; art. 1016 : les droits de
  mutation sont dus par le légataire, sauf testament contraire.

- capitaux d'assurance-vie hors taxation (`ContratAv.capitaux_exoneres`, primes d'avant le 13
  octobre 1998, BOI-TCAS-AUT-60) : reçus, ni prélèvement ni droits ;
- pacte Dutreil (art. 787 B du CGI, 75 % des titres sous engagement exonérés, `Membre.dutreil`,
  `Foyer.dutreil_communs`) ;
- prêts assurés (`Foyer.prets_assures`) : l'assurance rembourse le capital restant dû au décès de
  l'assuré, à hauteur de sa quotité ;
- borne inférieure (`BORNE_INFERIEURE`) : des biens sans valeur manquent à la masse, les droits
  des biens valorisés sont un minimum vrai ; non chiffrable si rien n'a de valeur.

- LES DROITS DÉJÀ PAYÉS SUR LES DONATIONS RAPPELÉES NE S'IMPUTENT PAS sur les droits de
  succession, et le calcul est juste ainsi : la perception de l'art. 784 relie les mutations
  successives « non par les droits liquidés mais par l'actif imposable » (BOI-ENR-DMTG-10-
  50-50-20230711, § 70, 100 et 290, relu le 2026-10-21) ; la base déjà taxée occupe les tranches
  basses et la part successorale entre au-dessus.
- LES DETTES ENTRE ÉPOUX OU PARTENAIRES (`Foyer.dettes_entre_epoux`) : passif de la succession de
  l'époux débiteur, à son décès quel que soit l'ordre (art. 768 du CGI), et créance dans le
  patrimoine de l'époux créancier. Le conjoint est héritier (le partenaire ou le concubin, s'il
  est légataire) : la dette n'est alors déductible que constatée par acte authentique ou sous
  seing privé enregistré avant le décès (art. 773, 2° ; BOI-ENR-DMTG-10-40-20-20-20240926) ; aucun
  champ ne le dit, l'hypothèse imprime la condition.

HYPOTHÈSES DE MÉTHODE, imprimées avec chaque résultat : patrimoine aux valeurs d'aujourd'hui
(aucune revalorisation), dettes déduites des montants déclarés nets, usufruit valorisé au barème
fiscal de l'art. 669 (y compris pour le partage civil), les donations déjà consenties supposées
faites aujourd'hui (rappelées si le décès survient moins de quinze ans après), les capitaux
d'assurance-vie après 70 ans comptés pour leurs primes.
"""

from __future__ import annotations

from dataclasses import dataclass, field, replace
from fractions import Fraction

from calculateurs_charlie.fiscalite.bareme_usufruit import part_usufruit_pct
from calculateurs_charlie.fiscalite.devolution import (
    LIBELLE_OPTION,
    REGIMES,
    STATUTS,
    Attribution,
    Liquidation,
    ValeurIndexee,
    acquets_franco_allemands,
    devolution,
    liquider,
    options_du_conjoint,
    part_pp_du_conjoint,
    quotite_disponible,
    reintegre_franco_allemand,
)
from calculateurs_charlie.fiscalite.droits_donation import (
    ajouter_aux_tranches,
    calculer_donation,
    droits_sur_tranches_libres,
)
from calculateurs_charlie.fiscalite.droits_succession import (
    ABATTEMENT_757B_GLOBAL,
    ABATTEMENT_990I,
    _TAUX_990I_1,
    _TAUX_990I_2,
    _TRANCHE_990I,
    calculer_succession,
)
from calculateurs_charlie.fiscalite.frais_succession import FraisSuccession, frais_de_succession
from calculateurs_charlie.texte.formats_fr import arrondi_half_up
from calculateurs_charlie.texte.formats_fr import euro as _eur

# « concubin_puis_enfants », la clause qui désigne le concubin. La clause type (« mon conjoint,
# à défaut mes enfants ») ne le vise pas : le concubin n'est pas le conjoint, il ne reçoit que
# désigné (voir `_beneficiaires_av`).
CLAUSES = ("conjoint_puis_enfants", "enfants", "demembree", "concubin_puis_enfants", "heritiers")
ORDRES = ("client_d_abord", "conjoint_d_abord")

ABATTEMENT_RESIDENCE_PCT = 20.0  # art. 764 bis
FORFAIT_MOBILIER_PCT = 5.0  # art. 764 I 3°
FRAIS_FUNERAIRES = 1_500.0  # art. 775
ABATTEMENT_ENFANT = 100_000.0  # art. 779 I, pour le rappel des donations déclarées
DELAI_RAPPEL_ANS = 15  # art. 784

_EXONERES = ("conjoint", "partenaire")
_LIEN_FISCAL = {
    "conjoint": "epoux_pacs",
    "partenaire": "epoux_pacs",
    "concubin": "autre",
    "enfant_commun": "enfant",
    "enfant_defunt": "enfant",
    # Art. 779 I : 100 000 EUR pour chacun des ascendants, barème en ligne directe.
    "parent": "enfant",
    "frere_soeur": "frere_soeur",
    "eloignes": "parent_4e_degre",
    # Art. 779 I : les représentants d'un enfant prédécédé ou renonçant ont l'abattement de
    # l'enfant, divisé entre eux, et le barème en ligne directe de l'art. 777.
    "representant_predecede": "enfant",
    "representant_renoncant": "enfant",
    # L'enfant renonçant ne reçoit que l'assurance-vie : le 757 B le taxe à son lien.
    "enfant_renoncant": "enfant",
}
_REPRESENTANTS = ("representant_predecede", "representant_renoncant")
DESCENDANTS = ("enfant_commun", "enfant_defunt", "enfant_renoncant") + _REPRESENTANTS

# Le lien du légataire d'une somme, et son tarif (art. 777 du CGI, relu sur Légifrance le
# 2026-10-08, LEGIARTI000030061736 en vigueur depuis le 2014-12-30) : petit-enfant hors
# représentation au barème en ligne directe ; frère ou sœur 35 % jusqu'à 24 430 EUR puis
# 45 % ; parent jusqu'au 4e degré 55 % ; au-delà et non-parent 60 %. Abattements : art.
# 779 IV (15 932), 779 V (7 967), 788 IV (1 594 à défaut d'autre abattement,
# LEGIARTI000042194220, en vigueur depuis le 2020-08-01). Ils vivent dans
# `droits_succession`, jamais recopiés ici.
LIENS_LEGATAIRE = ("petit_enfant", "frere_soeur", "neveu_niece", "parent_4e_degre", "autre")
_LIBELLE_LIEN = {
    "petit_enfant": "petit-enfant",
    "frere_soeur": "frère ou sœur",
    "neveu_niece": "neveu ou nièce",
    "parent_4e_degre": "parent jusqu'au 4e degré",
    "autre": "sans lien de parenté proche",
}


_LIBELLE_BENEFICIAIRE = {
    "conjoint": "Conjoint survivant",
    "partenaire": "Partenaire de Pacs",
    "concubin": "Concubin",
    "enfant_renoncant": "Enfant renonçant (assurance-vie seule)",
    "representant_predecede": "Petit-enfant représentant un enfant prédécédé",
}


@dataclass(frozen=True)
class ContratAv:
    """UN contrat d'assurance-vie dont le membre est l'assuré, avec SA clause. `clause` : une
    valeur de `CLAUSES`, ou None quand la clause est illisible ou absente, et la clause type (le
    conjoint, à défaut les enfants) s'applique alors, l'hypothèse le dit. `capitaux_990i` : les
    capitaux des primes versées avant 70 ans ; `primes_757b` : les primes versées après 70 ans."""

    clause: str | None = None
    capitaux_990i: float = 0.0
    primes_757b: float = 0.0
    libelle: str = ""
    # LES CAPITAUX HORS TAXATION : ceux des primes versées avant le 13 octobre 1998, avant 70
    # ans sur un contrat ouvert depuis le 20 novembre 1991, à tout âge sur un contrat plus
    # ancien (BOI-TCAS-AUT-60, tableau récapitulatif ; `assurance_vie_deces.ventiler_capitaux`).
    # Reçus par le bénéficiaire, ni prélèvement ni droits.
    capitaux_exoneres: float = 0.0


@dataclass(frozen=True)
class DonationRecue:
    """CE QU'UN ENFANT A DÉJÀ REÇU DU MEMBRE, ENFANT PAR ENFANT. Les deux effets sont distincts
    (`fiscalite.donations_consenties.recu_par_enfant`) :
    - `rapportee` : le rapport civil, sans délai (art. 843 et 860-1 du Code civil) ;
    - `abattement_consomme` et `base_taxee` : le rappel fiscal des donations de moins de
      quinze ans (art. 784 du CGI), l'abattement utilisé borné à celui du jour."""

    prenom: str = ""
    # Enfant des deux membres (ou d'une personne seule), sinon d'une autre union du membre.
    commun: bool = True
    recue: float = 0.0  # tout ce qu'il a reçu, pour son libellé
    rapportee: float = 0.0
    abattement_consomme: float = 0.0
    base_taxee: float = 0.0
    # Ce que ses donations rappelées occupent de chaque tranche du barème, par rang ; None :
    # `base_taxee` occupe les tranches basses du barème du jour (BOI-ENR-DMTG-10-50-50, § 290).
    tranches_occupees: tuple[float, ...] | None = None
    # LES DROITS DE DONATION DÉJÀ ACQUITTÉS sur tout ce qu'il a reçu du membre : calculés aux
    # tables pour un acte depuis le 17/08/2012, ceux que l'acte dit sinon
    # (`donations_consenties.RecuParEnfant.droits_payes`). None : un acte n'en dit rien et ne se
    # recalcule pas ; sa ligne le dit, sans chiffre. Ils ne s'imputent pas sur les droits de
    # succession (docstring du module) : ils servent la transmission totale.
    droits_payes: float | None = None


@dataclass(frozen=True)
class DetteEntreEpoux:
    """UNE DETTE D'UN MEMBRE DU COUPLE ENVERS L'AUTRE ; la condition de sa déduction (art. 773, 2° du
    CGI) se dit dans les hypothèses. Les montants des biens du foyer la portent encore : ni
    retranchée des biens du débiteur, ni ajoutée à ceux du créancier ; le diagnostic fait les deux
    (`_scenario`).
    """

    debiteur: str  # client | conjoint
    montant: float


@dataclass(frozen=True)
class Membre:
    """Les faits d'UNE personne du foyer (le client, ou son conjoint)."""

    age: int | None = None
    # Biens propres (ou personnels) nets de leurs dettes.
    propres: float = 0.0
    # Participation aux acquêts seule : son enrichissement net pendant le mariage.
    acquets: float | None = None
    # Régime franco-allemand : ce que l'art. 10 § 2 de l'accord réintègre à son patrimoine
    # final, indexé ; relève le plafond de la créance qu'il doit (art. 14).
    reintegrations: float = 0.0
    # Ses enfants nés d'une autre union.
    enfants_autre_union: int = 0
    # Sans descendants : ses parents vivants (0 à 2) et ses frères et sœurs.
    parents_vivants: int = 0
    freres_soeurs: int = 0
    # Assurance-vie dont il est l'assuré : capitaux des primes versées avant 70 ans,
    # primes versées après 70 ans.
    av_avant_70: float = 0.0
    av_apres_70: float = 0.0
    # Ses contrats un par un, chacun avec sa clause : quand ils sont donnés, ils
    # remplacent `av_avant_70`, `av_apres_70` et la clause du foyer (`_contrats_av`).
    contrats_av: tuple[ContratAv, ...] = ()
    # Donations qu'il a déjà consenties, depuis moins de quinze ans, à CHACUN de ses
    # enfants (en avancement de part successorale).
    donations_par_enfant: float = 0.0
    # UNE DONATION REÇUE EN PLUS PAR CERTAINS ENFANTS COMMUNS : `enfants_gratifies` d'entre eux
    # ont chacun reçu `donation_en_plus` au-delà de `donations_par_enfant`, en avancement de
    # part, depuis moins de quinze ans. Rapportée (art. 843, 858 et 860-1 du Code civil) : le
    # gratifié prend d'autant moins dans la succession ; rappelée (art. 784 du CGI) : sa part
    # entre au barème après la base que la donation a déjà taxée. Voir `_deces`.
    donation_en_plus: float = 0.0
    enfants_gratifies: int = 0
    # LE DÉTAIL, ENFANT PAR ENFANT : un enfant par entrée, ceux qui n'ont rien reçu n'y sont pas.
    # Donné, il REMPLACE les trois champs précédents, que l'appelant laisse à zéro (le formulaire
    # du calculateur, lui, garde les trois).
    donations_recues: tuple[DonationRecue, ...] = ()
    # Son testament lègue une somme à un tiers (hors conjoint et enfants), et le lien du
    # légataire avec lui (`LIENS_LEGATAIRE`).
    legs_tiers: float = 0.0
    lien_legataire: str = "autre"
    # LES TITRES SOUS PACTE DUTREIL : la valeur de ses titres PROPRES couverts par un engagement
    # de conservation en cours (art. 787 B du CGI, exonération de 75 %).
    dutreil: float = 0.0
    # SES RÉCOMPENSES, communauté légale seule, déjà évaluées (art. 1469) : ce que la communauté
    # lui doit (art. 1433), ce qu'il doit à la communauté (art. 1437). Voir
    # `devolution.liquider`.
    recompense_due_par_communaute: float = 0.0
    recompense_due_a_communaute: float = 0.0
    # SES APPORTS À UNE COMMUNAUTÉ UNIVERSELLE : les biens qu'il avait au mariage et ceux reçus
    # par succession ou donation, tombés dans la communauté de son chef, en valeur déclarée ;
    # ses héritiers les reprennent sous une attribution intégrale, sauf clause contraire (art.
    # 1525 al. 2 du Code civil, `devolution._reprise_des_apports`).
    apports_communaute: float = 0.0


@dataclass(frozen=True)
class PretAssure:
    """UN PRÊT ASSURÉ : au décès d'un assuré, l'assureur rembourse le capital restant dû à hauteur
    de sa quotité ; la dette s'éteint et ne se déduit plus de la succession (elle est déjà
    retranchée de `biens_communs` ou des biens propres). Quotités en %, de 0 à 100 chacune
    (200 % à deux têtes)."""

    capital_restant_du: float
    quotite_client_pct: float = 0.0
    quotite_conjoint_pct: float = 0.0
    # Le bien qui porte la dette : « commune » (la communauté, l'indivision) ou le membre.
    charge: str = "commune"


@dataclass(frozen=True)
class Foyer:
    statut: str = "marie"
    regime: str | None = None
    client: Membre = field(default_factory=Membre)
    conjoint: Membre = field(default_factory=Membre)
    # La communauté (régimes communautaires) ou les biens indivis par moitié, nets.
    biens_communs: float = 0.0
    part_communaute_survivant_pct: float = 50.0
    enfants_communs: int = 0
    # La donation au dernier vivant que le CLIENT a consentie ; celle du conjoint, quand elle
    # diffère (C. civ. art. 1094-1). None : la même que celle du client.
    donation_entre_epoux: bool = False
    donation_entre_epoux_conjoint: bool | None = None
    option_conjoint: str | None = None
    legs_quotite_disponible: bool = False
    clause_av: str = "conjoint_puis_enfants"
    residence_principale: float = 0.0
    detention_rp: str = "commune"
    frais_funeraires: bool = True
    forfait_mobilier: bool = False
    frere_soeur_exonere: bool = False
    lieu_notaire: str = "metropole"
    # Parmi les enfants communs : ceux qui sont prédécédés et que leurs descendants
    # représentent, aux deux décès, et le nombre de ces descendants par enfant.
    enfants_predecedes: int = 0
    petits_enfants_par_souche: int = 1
    # Parmi les enfants communs : ceux qui renoncent au PREMIER décès (une renonciation
    # vaut pour une succession), et si leurs descendants viennent à leur place (art. 754).
    enfants_renoncants: int = 0
    renoncants_representes: bool = False
    # Les enfants d'une autre union ont renoncé à l'action en retranchement (art. 1527
    # al. 3 du Code civil, acte notarié des art. 929 à 930-1).
    renonciation_retranchement: bool = False
    # Les biens du foyer sans valeur : un bien immobilier ou une société sans valeur rend le
    # diagnostic NON CHIFFRABLE (`ResultatDiagnostic.statut`). Le champ porte leurs libellés.
    biens_sans_valeur: tuple[str, ...] = ()
    # Titres COMMUNS (ou indivis) sous pacte Dutreil, pour leur valeur entière (art. 787 B).
    dutreil_communs: float = 0.0
    # Les prêts assurés : au premier décès, l'assurance de la tête qui décède les rembourse.
    prets_assures: tuple[PretAssure, ...] = ()
    # LES CONTRATS D'ASSURANCE-VIE SOUSCRITS À DEUX PAR DES ÉPOUX COMMUNS EN BIENS. Dénoués au
    # décès du survivant (`communs_au_premier_deces` faux) : le premier décès est neutre, leur
    # valeur de rachat n'entre pas dans l'actif de communauté pour les droits (RM n° 78192, JO
    # AN 23/02/2016, p. 1648, successions ouvertes depuis le 01/01/2016) ; leurs capitaux sont
    # versés au second décès, aux art. 990 I et 757 B. Dénoués au premier décès (vrai) : versés
    # au décès du premier des deux, qui en est l'assuré. Chacun garde sa clause.
    contrats_av_communs: tuple[ContratAv, ...] = ()
    communs_au_premier_deces: bool = False
    # Les dettes d'un membre du couple envers l'autre (`DetteEntreEpoux`).
    dettes_entre_epoux: tuple[DetteEntreEpoux, ...] = ()
    # LE PRÉCIPUT PAR BIEN (art. 1515 du Code civil) : régimes communautaires seuls. La
    # résidence principale commune, et la valeur des autres biens communs, que le survivant
    # prélève avant partage ; au profit du survivant quel qu'il soit, ou du seul « client » ou
    # « conjoint » s'il survit.
    preciput_residence: bool = False
    preciput_autres_biens: float = 0.0
    preciput_beneficiaire: str = "survivant"
    # LA CLAUSE DE REPRISE DES APPORTS du contrat de mariage (attribution intégrale) : True,
    # la reprise de la loi ; False, exclue par le contrat ; None, clause inconnue (la loi,
    # dite en hypothèse).
    reprise_des_apports: bool | None = None


@dataclass(frozen=True)
class LigneHeritier:
    """Ce que reçoit et paie CHACUNE des `nombre` personnes d'une même catégorie."""

    qualite: str
    libelle: str
    nombre: int
    droit: str
    # Valeur reçue dans la succession (usufruit et nue-propriété à l'art. 669).
    recu: float
    part_taxable: float
    assurance_vie: float
    droits_succession: float
    prelevement_990i: float
    total_droits: float
    net: float
    exonere: bool
    # Valeur en pleine propriété À TERME (la nue-propriété comptée entière : l'usufruit
    # la rejoint au second décès sans droits, art. 1133).
    valeur_a_terme: float = 0.0
    # Les prénoms des enfants de la ligne, quand le détail des donations les donne.
    prenoms: tuple[str, ...] = ()
    # A déjà reçu, en avancement de part, plus que sa part : rien de la succession.
    hors_partage: bool = False
    # CE QU'IL A DÉJÀ REÇU DU DÉFUNT PAR DONATION, et les droits qu'il en a acquittés, par
    # personne. None : des droits qu'aucune pièce ne dit et qui ne se recalculent pas.
    donations_recues: float = 0.0
    droits_donations: float | None = 0.0


@dataclass(frozen=True)
class Deces:
    rang: int
    defunt: str  # client | conjoint
    age_defunt: int | None
    age_survivant: int | None
    liquidation: Liquidation
    actif_successoral: float
    abattement_residence: float
    meubles_forfait: float
    frais_funeraires: float
    actif_taxable: float
    reserve: Fraction
    quotite_disponible: Fraction
    option_conjoint: str | None
    options_ouvertes: tuple[str, ...]
    lignes: tuple[LigneHeritier, ...]
    droits: float
    frais: FraisSuccession | None
    regles: tuple[str, ...]
    avertissements: tuple[str, ...]
    # Pour le second décès : ce que le survivant reçoit en pleine propriété (succession
    # et assurance-vie), la créance de restitution qu'il doit aux enfants.
    recu_par_survivant: float = 0.0
    creance_restitution: float = 0.0
    residence_survivant: float = 0.0
    # Le legs d'une somme à un tiers, après réduction à la quotité disponible.
    legs_tiers: float = 0.0
    # L'avantage matrimonial mesuré contre le régime légal, et ce que l'action en
    # retranchement en reprend pour les enfants d'une autre union (art. 1527 al. 2).
    avantage_matrimonial: float = 0.0
    retranchement: float = 0.0


@dataclass(frozen=True)
class Scenario:
    libelle: str
    premier: Deces
    second: Deces | None
    droits_donation: float
    droits_total: float
    frais_total: float
    cout_total: float
    transmis_descendants: float
    # Les droits que paient les descendants seuls (un concubin, des frères et sœurs en
    # paient aussi : le coût total les compte, celui-ci non).
    droits_descendants: float = 0.0
    # Sans descendant (frères et sœurs, parents, légataires), ce que reçoivent nets tous les
    # héritiers autres que le survivant du couple : le « transmis aux enfants » y vaut 0 EUR.
    transmis_heritiers: float = 0.0


@dataclass(frozen=True)
class DonationEnvisagee:
    donateur: str
    donataires: int
    montant_par_donataire: float
    droits_par_donataire: float
    abattement_par_donataire: float
    base_taxable_par_donataire: float
    nue_propriete_pct: float | None
    avertissements: tuple[str, ...]


@dataclass(frozen=True)
class ResultatDiagnostic:
    foyer: Foyer
    ordre: str
    principal: Scenario
    ordre_inverse: Scenario | None
    options: tuple[Scenario, ...]
    avec_donation: Scenario | None
    donations: tuple[DonationEnvisagee, ...]
    patrimoine_total: float
    avertissements: tuple[str, ...]
    hypotheses: tuple[str, ...]
    # « chiffre » : les montants valent ; « non_chiffrable » : une part de la masse n'a pas de
    # valeur (`Foyer.biens_sans_valeur`), les montants sont partiels et ne s'affichent pas.
    statut: str = "chiffre"
    biens_sans_valeur: tuple[str, ...] = ()
    # BORNE INFÉRIEURE : des biens sans valeur manquent à la masse ; les droits croissent avec
    # elle, ceux du calcul sur les biens valorisés sont un minimum vrai. Le total des deux décès
    # de l'ordre retenu, et par héritier ; None quand le statut n'est pas `BORNE_INFERIEURE`.
    droits_au_moins: float | None = None
    droits_au_moins_par_heritier: tuple[tuple[str, int, int, float, tuple[str, ...]], ...] = ()


def _r(v: float) -> float:
    return float(arrondi_half_up(v, 0))


CHIFFRE, NON_CHIFFRABLE, BORNE_INFERIEURE = "chiffre", "non_chiffrable", "borne_inferieure"
# Art. 787 B du CGI (version issue de la loi n° 2026-103, art. 8) : les titres sous engagement de
# conservation exonérés à hauteur de 75 % de leur valeur.
EXONERATION_DUTREIL_PCT = 75.0
# Le libellé des capitaux décès hors assurance-vie (régimes, prévoyance, PER), posés en
# `ContratAv` par `preremplissage_succession.capitaux_deces_de_la_fiche`.
PREFIXE_CAPITAL_DECES = "Capital décès : "


def _contrats_av(m: Membre, clause_foyer: str) -> tuple[ContratAv, ...]:
    """Les contrats du membre, ou un contrat agrégé de ses montants sous la clause du foyer."""
    if m.contrats_av:
        return m.contrats_av
    if m.av_avant_70 or m.av_apres_70:
        return (ContratAv(clause_foyer, m.av_avant_70, m.av_apres_70),)
    return ()


def _av_total(m: Membre) -> float:
    return sum(c.capitaux_990i + c.primes_757b + c.capitaux_exoneres for c in _contrats_av(m, "conjoint_puis_enfants"))


def _prelevement_990i(capitaux: float, abattement: float) -> float:
    base = max(0.0, capitaux - abattement)
    premiere = min(base, _TRANCHE_990I) * _TAUX_990I_1 / 100.0
    seconde = max(0.0, base - _TRANCHE_990I) * _TAUX_990I_2 / 100.0
    return premiere + seconde


def _communautaire(foyer: Foyer) -> bool:
    return foyer.statut == "marie" and (foyer.regime or "communaute_legale") in (
        "communaute_legale",
        "separation_biens_societe_acquets",
        "communaute_universelle",
        "communaute_universelle_attribution_integrale",
    )


def _communautaire_regime(regime: str | None) -> bool:
    return (regime or "communaute_legale") in (
        "communaute_legale",
        "separation_biens_societe_acquets",
        "communaute_universelle",
        "communaute_universelle_attribution_integrale",
    )


def _part_survivant_communaute(foyer: Foyer) -> float:
    if not _communautaire(foyer):
        return 0.5
    return min(100.0, max(0.0, foyer.part_communaute_survivant_pct)) / 100.0


# --- Un décès ------------------------------------------------------------------------


@dataclass(frozen=True)
class _Contexte:
    """Ce qu'un décès lit du scénario : ses âges, le rappel des donations."""

    age_defunt: int | None
    age_survivant: int | None
    rappel: bool
    # Donations faites aujourd'hui par le défunt à chacun de ses enfants (scénario avec
    # donation) : (abattement consommé, base taxée, valeur civile).
    donation_du_jour: tuple[float, float, float] = (0.0, 0.0, 0.0)
    # La même, pour les enfants qui ont déjà reçu une donation en plus : leur abattement
    # restant et leur base déjà taxée diffèrent.
    donation_du_jour_gratifies: tuple[float, float, float] = (0.0, 0.0, 0.0)
    # La même, par profil de `Membre.donations_recues` (`_profil`) : chaque enfant a son
    # abattement restant et sa base déjà taxée.
    donation_du_jour_recues: tuple[tuple[tuple, tuple[float, float, float]], ...] = ()


@dataclass(frozen=True)
class _Part:
    """Ce qui distingue une ligne d'enfants des autres : le « en plus » du formulaire, ou le
    profil du détail enfant par enfant, et les prénoms qu'il porte."""

    en_plus: float = 0.0
    recue: DonationRecue | None = None
    prenoms: tuple[str, ...] = ()

    @property
    def rapportee(self) -> float:
        return self.en_plus + (self.recue.rapportee if self.recue is not None else 0.0)


def _profil(d: DonationRecue) -> tuple:
    """Deux enfants au même profil partagent une ligne."""
    return (
        d.commun, round(d.recue), round(d.rapportee), round(d.abattement_consomme), round(d.base_taxee),
        None if d.droits_payes is None else round(d.droits_payes),
    )


def _grouper(recues: list[DonationRecue]) -> list[tuple[DonationRecue, tuple[str, ...]]]:
    groupes: dict[tuple, list[DonationRecue]] = {}
    for d in recues:
        groupes.setdefault(_profil(d), []).append(d)
    return [(liste[0], tuple(d.prenom for d in liste)) for liste in groupes.values()]


def _gratifies(defunt: Membre, communs_acceptants: int) -> tuple[int, float]:
    """(nombre d'enfants communs gratifiés en plus, montant reçu en plus par chacun)."""
    if defunt.donation_en_plus <= 0 or defunt.enfants_gratifies <= 0 or communs_acceptants <= 0:
        return 0, 0.0
    return min(defunt.enfants_gratifies, communs_acceptants), defunt.donation_en_plus


def _rappel_784(deja_donne: float) -> tuple[float, float]:
    """(abattement consommé, base déjà taxée) des donations de moins de quinze ans d'un
    parent à UN enfant : l'abattement de l'art. 779 I d'abord, le reste au barème (art.
    784 du CGI ; BOI-ENR-DMTG-10-50-50-20120912 § 70, 110 et 280). Les droits que cette base
    a coûtés ne s'imputent pas : la base suffit (même BOI, version du 2023-07-11, § 100)."""
    if deja_donne <= 0:
        return 0.0, 0.0
    return min(ABATTEMENT_ENFANT, deja_donne), max(0.0, deja_donne - ABATTEMENT_ENFANT)


def _beneficiaires_av(
    *,
    clause: str,
    statut: str,
    survivant_present: bool,
    attributions: tuple[Attribution, ...],
    descendants: tuple[tuple[str, int, Fraction], ...],
    us_pct: float | None,
) -> dict[str, tuple[Fraction, Fraction]]:
    """{qualité: (part en capital par personne, part démembrée en nue-propriété par
    personne)} des capitaux d'assurance-vie, selon la clause.

    `descendants` : (qualité, nombre, part par personne) des enfants bénéficiaires, la
    clause type les désignant « vivants ou représentés » : un enfant renonçant reste
    bénéficiaire (l'assurance-vie est hors succession, art. L132-12 du code des
    assurances), les descendants d'un enfant prédécédé prennent sa part par souche.
    """
    # La clause type désigne « le conjoint » : l'époux, ou le partenaire de PACS que les clauses
    # usuelles nomment avec lui. Le concubin n'en est pas ; il ne reçoit que sur la clause qui
    # le désigne.
    conjoint_q = {"marie": "conjoint", "pacs": "partenaire"}.get(statut)
    if statut == "concubin" and clause == "concubin_puis_enfants":
        conjoint_q = "concubin"
    vers_conjoint = survivant_present and conjoint_q is not None
    if clause == "demembree" and vers_conjoint and descendants and us_pct is not None and statut in ("marie", "pacs"):
        np = Fraction(100 - us_pct) / 100
        sortie = {conjoint_q: (Fraction(0), Fraction(0))}
        for q, _, part in descendants:
            sortie[q] = (Fraction(0), np * part)
        return sortie
    if clause == "enfants" and descendants:
        return {q: (part, Fraction(0)) for q, _, part in descendants}
    if clause == "heritiers":
        # « Mes héritiers » : chacun en proportion de sa part héréditaire, même renonçant
        # (art. L132-8 du code des assurances) ; le conjoint héritier en est.
        return _au_prorata_des_heritiers(attributions)
    if vers_conjoint:
        return {conjoint_q: (Fraction(1), Fraction(0))}
    if descendants:
        return {q: (part, Fraction(0)) for q, _, part in descendants}
    # Ni conjoint ni enfants : les héritiers, à proportion de leur part.
    return _au_prorata_des_heritiers(attributions)


def _au_prorata_des_heritiers(attributions: tuple[Attribution, ...]) -> dict[str, tuple[Fraction, Fraction]]:
    total = sum((a.pp + a.us + a.np) * a.nombre for a in attributions)
    if not total:
        return {}
    return {a.qualite: ((a.pp + a.us + a.np) / total, Fraction(0)) for a in attributions}


@dataclass(frozen=True)
class _Enfants:
    """Les enfants d'un défunt, tels que la succession et l'assurance-vie les voient."""

    # Souches qui viennent à la succession (enfants communs acceptants, souches
    # représentées) : ce que reçoit `devolution`.
    communs_succession: int
    representes_predeces: int
    representes_renonciation: int
    renoncants: int
    par_souche: int
    # Enfants vivants (donataires possibles) : communs vivants et d'une autre union.
    vivants: int
    # Souches comptées pour la réserve (art. 913 al. 2).
    souches: int


def _enfants(foyer: Foyer, enfants_communs: int, autre_union: int, renonciation: bool) -> _Enfants:
    k = max(1, foyer.petits_enfants_par_souche)
    pred = min(max(0, foyer.enfants_predecedes), enfants_communs)
    ren = min(max(0, foyer.enfants_renoncants), enfants_communs - pred) if renonciation else 0
    ren_rep = ren if foyer.renoncants_representes else 0
    communs = enfants_communs - (ren - ren_rep)
    return _Enfants(
        communs_succession=communs,
        representes_predeces=pred,
        representes_renonciation=ren_rep,
        renoncants=ren,
        par_souche=k,
        vivants=enfants_communs - pred + autre_union,
        souches=communs + autre_union,
    )


def _descendants_av(e: _Enfants, enfants_communs: int, autre_union: int) -> tuple[tuple[str, int, Fraction], ...]:
    """Les enfants bénéficiaires d'une clause « mes enfants vivants ou représentés »."""
    souches = enfants_communs + autre_union
    if souches <= 0:
        return ()
    part = Fraction(1, souches)
    sortie = []
    acceptants = enfants_communs - e.representes_predeces - e.renoncants
    if acceptants > 0:
        sortie.append(("enfant_commun", acceptants, part))
    if e.renoncants:
        sortie.append(("enfant_renoncant", e.renoncants, part))
    if e.representes_predeces:
        sortie.append(("representant_predecede", e.representes_predeces * e.par_souche, part / e.par_souche))
    if autre_union:
        sortie.append(("enfant_defunt", autre_union, part))
    return tuple(sortie)


def _preciput_au_premier_deces(foyer: Foyer, survivant_cle: str) -> tuple[float, bool]:
    """(valeur du préciput, la résidence commune en est) au premier décès, quand le survivant en
    est le bénéficiaire (art. 1515 du Code civil)."""
    if foyer.statut != "marie" or not _communautaire(foyer) or foyer.regime == "communaute_universelle_attribution_integrale":
        return 0.0, False
    if foyer.preciput_beneficiaire not in ("survivant", survivant_cle):
        return 0.0, False
    residence = foyer.preciput_residence and foyer.detention_rp == "commune" and foyer.residence_principale > 0
    valeur = max(0.0, foyer.preciput_autres_biens) + (max(0.0, foyer.residence_principale) if residence else 0.0)
    return valeur, residence


def _recompenses(defunt: Membre, survivant: Membre | None) -> dict[str, float]:
    """Les comptes de récompenses des deux époux, pour `liquider`."""
    return {
        "recompenses_dues_au_defunt": defunt.recompense_due_par_communaute,
        "recompenses_dues_par_defunt": defunt.recompense_due_a_communaute,
        "recompenses_dues_au_survivant": survivant.recompense_due_par_communaute if survivant else 0.0,
        "recompenses_dues_par_survivant": survivant.recompense_due_a_communaute if survivant else 0.0,
    }


def _deces(
    *,
    rang: int,
    defunt_cle: str,
    statut: str,
    regime: str | None,
    defunt: Membre,
    survivant: Membre | None,
    biens_communs: float,
    part_communaute_survivant: float,
    enfants_communs: int,
    foyer: Foyer,
    ctx: _Contexte,
    donation_entre_epoux: bool,
    option_conjoint: str | None,
    residence_dans_succession: float,
    residence_survivant: float,
    creance_deductible: float = 0.0,
    renonciation: bool = False,
    preciput: float = 0.0,
) -> Deces:
    avert: list[str] = []
    regles_sup: list[str] = []
    survivant_present = survivant is not None and statut in ("marie", "pacs", "concubin")
    liq = liquider(
        statut=statut if survivant_present or statut == "seul" else "seul",
        regime=regime,
        biens_communs=biens_communs,
        propres_defunt=defunt.propres,
        propres_survivant=survivant.propres if survivant else 0.0,
        acquets_defunt=defunt.acquets,
        acquets_survivant=survivant.acquets if survivant else None,
        reintegrations_defunt=defunt.reintegrations,
        reintegrations_survivant=survivant.reintegrations if survivant else 0.0,
        part_communaute_survivant=part_communaute_survivant,
        **_recompenses(defunt, survivant),
        preciput=preciput if survivant_present else 0.0,
        apports_defunt=defunt.apports_communaute,
        reprise_des_apports=foyer.reprise_des_apports,
    )
    autre_union = max(0, defunt.enfants_autre_union)
    enf = _enfants(foyer, max(0, enfants_communs), autre_union, renonciation)
    if enf.renoncants:
        regles_sup.append(
            ("Un enfant renonce" if enf.renoncants == 1 else f"{enf.renoncants} enfants renoncent")
            + " à la succession : censé n'avoir jamais été héritier, sa part "
            + (
                "échoit à ses descendants (art. 754 et 805 du Code civil)."
                if enf.representes_renonciation
                else "accroît à ses cohéritiers, et il n'est plus compté pour la réserve "
                "(art. 805 et 913 al. 2 du Code civil)."
            )
        )
    actif_net = max(0.0, liq.actif_successoral - creance_deductible)
    meubles = actif_net * FORFAIT_MOBILIER_PCT / 100.0 if foyer.forfait_mobilier and actif_net > 0 else 0.0
    funeraires = min(FRAIS_FUNERAIRES, actif_net + meubles) if foyer.frais_funeraires else 0.0
    actif = max(0.0, actif_net + meubles - funeraires)

    # Le rapport civil n'a pas de délai : toutes les donations aux enfants comptent.
    donations_aux_enfants = enf.vivants * (defunt.donations_par_enfant + ctx.donation_du_jour[2])
    acceptants = max(0, enfants_communs) - enf.representes_predeces - enf.renoncants
    n_gratifies, en_plus = _gratifies(defunt, acceptants)
    donations_aux_enfants += n_gratifies * en_plus
    # Le détail enfant par enfant : les enfants communs qui viennent à la succession, et ceux
    # d'une autre union du défunt.
    recues = {
        "enfant_commun": [d for d in defunt.donations_recues if d.commun][: max(0, acceptants)],
        "enfant_defunt": [d for d in defunt.donations_recues if not d.commun][: max(0, autre_union)],
    }
    donations_aux_enfants += sum(d.rapportee for liste in recues.values() for d in liste)
    masse = actif + donations_aux_enfants

    # Le legs d'une somme à un tiers : il s'impute sur la quotité disponible, et se
    # réduit à elle s'il l'excède (art. 913, 920 et 924 du Code civil).
    legs = 0.0
    if defunt.legs_tiers > 0 and actif > 0:
        if enf.souches:
            qd_legs = quotite_disponible(enf.souches)
        elif statut == "marie" and survivant_present:
            qd_legs = Fraction(3, 4)  # art. 914-1 : réserve du conjoint d'un quart
        else:
            qd_legs = Fraction(1)
        plafond = min(actif, float(qd_legs) * masse)
        legs = min(defunt.legs_tiers, plafond)
        if legs < defunt.legs_tiers - 0.5:
            avert.append(
                f"Le legs de {_eur(defunt.legs_tiers)} excède la quotité disponible : il se réduit "
                f"à {_eur(legs)} (art. 920 du Code civil), le légataire indemnisant les "
                "réservataires de l'excédent (art. 924)."
            )
        regles_sup.append(
            "Le legs à un tiers s'impute sur la quotité disponible (art. 913 du Code civil) ; "
            "les droits du conjoint s'exercent sur les biens dont le défunt n'a pas disposé "
            "(art. 758-5) ; les droits de mutation sont dus par le légataire (art. 1016)."
        )
    elif defunt.legs_tiers > 0:
        avert.append(
            f"Le legs de {_eur(defunt.legs_tiers)} ne s'exécute pas à ce décès : rien n'entre "
            "dans la succession (le régime matrimonial attribue tout au survivant)."
        )
    base = actif - legs  # ce que les héritiers se partagent

    # L'abattement de la résidence principale : occupée par le conjoint ou le partenaire.
    occupant = survivant_present and statut in ("marie", "pacs")
    abattement_rp = residence_dans_succession * ABATTEMENT_RESIDENCE_PCT / 100.0 if occupant else 0.0
    abattement_rp = min(abattement_rp, base)
    # LE PACTE DUTREIL (art. 787 B du CGI) : 75 % de la valeur des titres sous engagement qui
    # entrent dans la succession, ses titres propres et sa part des titres communs, exonérés.
    # Comme l'abattement de la résidence, l'exonération allège la part taxable de chaque
    # héritier au prorata de ce qu'il reçoit.
    part_dans_communs = 0.0
    if survivant_present and biens_communs:
        communautaire = statut == "marie" and _communautaire_regime(regime)
        part_dans_communs = 1.0 - (part_communaute_survivant if communautaire else 0.5)
    titres_dutreil = max(0.0, defunt.dutreil) + max(0.0, foyer.dutreil_communs) * part_dans_communs
    exoneration_dutreil = min(titres_dutreil * EXONERATION_DUTREIL_PCT / 100.0, max(0.0, base - abattement_rp))
    if exoneration_dutreil >= 1.0:
        regles_sup.append(
            f"Pacte Dutreil : {_eur(exoneration_dutreil)} exonérés, 75 % des titres sous "
            "engagement de conservation qui entrent dans la succession (art. 787 B du CGI)."
        )
    ratio_fiscal = (base - abattement_rp - exoneration_dutreil) / base if base > 0 else 0.0

    us_pct = part_usufruit_pct(ctx.age_survivant) if survivant_present else None
    part_pp = None
    ouvertes = options_du_conjoint(
        enfants_communs=enf.communs_succession,
        enfants_defunt=autre_union,
        donation_entre_epoux=donation_entre_epoux,
    ) if statut == "marie" and survivant_present else ()
    if statut == "marie" and survivant_present and enf.souches and (donations_aux_enfants > 0 or legs > 0):
        voulue = option_conjoint if option_conjoint in ouvertes else None
        qd = quotite_disponible(enf.souches)
        fraction = qd if voulue == "quotite_disponible_pp" else Fraction(1, 4)
        part_pp = part_pp_du_conjoint(
            fraction=fraction,
            actif=actif,
            donations_aux_enfants=donations_aux_enfants,
            reserve=1 - qd,
            legs=legs,
            legs_sur_la_quotite=voulue in ("quotite_disponible_pp", "quart_pp_trois_quarts_usufruit"),
        )
    elif statut in ("pacs", "concubin") and survivant_present and legs > 0 and foyer.legs_quotite_disponible and base > 0:
        qd = quotite_disponible(enf.souches)
        part_pp = Fraction(max(0.0, min(base, float(qd) * masse - legs)) / base).limit_denominator(10**6)
    dev = devolution(
        statut=statut if survivant_present else "seul",
        enfants_communs=enf.communs_succession,
        enfants_defunt=autre_union,
        parents_vivants=defunt.parents_vivants,
        freres_soeurs=defunt.freres_soeurs,
        donation_entre_epoux=donation_entre_epoux,
        option_conjoint=option_conjoint,
        legs_quotite_disponible=foyer.legs_quotite_disponible,
        usufruit_valorisable=us_pct is not None,
        part_conjoint_pp=part_pp,
        representes_predeces=enf.representes_predeces,
        representes_renonciation=enf.representes_renonciation,
        representants_par_souche=enf.par_souche,
    )
    avert.extend(dev.avertissements)

    us = Fraction(int(us_pct)) / 100 if us_pct is not None else Fraction(0)
    np_ = 1 - us

    # L'ACTION EN RETRANCHEMENT (art. 1527 al. 2 du Code civil) : l'avantage
    # matrimonial, mesuré contre le partage du régime légal (moitié de la communauté au
    # défunt), est sans effet pour ce qui excède la quotité de l'art. 1094-1 au
    # préjudice d'un enfant qui n'est pas issu des deux époux. Chiffré en valeur : chaque
    # enfant d'une autre union reçoit ce qui manque à sa réserve individuelle, à la
    # charge du survivant (indemnité de réduction, art. 924).
    avantage = retranchement = retranche_un = 0.0
    if statut == "marie" and survivant_present and autre_union and _communautaire_regime(regime):
        # Le partage du régime légal, récompenses comprises (art. 1468 à 1475).
        reference = liquider(
            statut="marie",
            regime="communaute_legale",
            biens_communs=biens_communs,
            propres_defunt=defunt.propres,
            propres_survivant=survivant.propres if survivant else 0.0,
            **_recompenses(defunt, survivant),
        ).actif_successoral
        avantage = max(0.0, reference - liq.actif_successoral)
        if avantage >= 1.0 and foyer.renonciation_retranchement:
            regles_sup.append(
                "Les enfants d'une autre union ont renoncé à l'action en retranchement, par acte "
                "notarié (art. 1527 al. 3 et 929 à 930-1 du Code civil) : l'avantage matrimonial "
                "reste entier au survivant ; ils gardent une hypothèque légale et peuvent exiger "
                "un inventaire."
            )
        elif avantage >= 1.0:
            qd = quotite_disponible(enf.souches)
            reserve_un = float(1 - qd) * (reference + donations_aux_enfants) / enf.souches
            att = next((a for a in dev.attributions if a.qualite == "enfant_defunt"), None)
            recu_un = float(att.pp + att.us * us + att.np * np_) * base if att else 0.0
            deja_un = defunt.donations_par_enfant + ctx.donation_du_jour[2]
            deja_un += sum(d.rapportee for d in recues["enfant_defunt"]) / autre_union
            manque_un = max(0.0, reserve_un - recu_un - deja_un)
            retranchement = min(avantage, manque_un * autre_union)
            retranche_un = retranchement / autre_union
            if retranchement >= 1.0:
                liq = replace(liq, part_du_survivant=liq.part_du_survivant - retranchement)
                regles_sup.append(
                    f"Action en retranchement : l'avantage matrimonial de {_eur(avantage)} excède "
                    "la quotité disponible au préjudice "
                    + ("de l'enfant d'une autre union" if autre_union == 1 else "des enfants d'une autre union")
                    + f", qui reçoit {_eur(retranche_un)} pour remplir sa réserve (art. 1527 al. 2 "
                    "et 1094-1 du Code civil) ; les enfants communs ne l'exercent pas. Taxé "
                    "comme une part de succession en ligne directe."
                )
            else:
                retranchement = retranche_un = 0.0

    # L'ASSURANCE-VIE DU DÉFUNT, CONTRAT PAR CONTRAT, CHACUN SELON SA CLAUSE. Les capitaux se
    # cumulent par bénéficiaire avant les abattements, qui sont PAR BÉNÉFICIAIRE tous contrats
    # confondus (990 I : 152 500 EUR ; 757 B : 30 500 EUR globaux, partagés au prorata des
    # primes ; BOFiP BOI-TCAS-AUT-60-20230330 § 120 et 310, BOI-ENR-DMTG-10-10-20-20-20230330 §
    # 210 à 225). Sans contrats détaillés, les montants agrégés du membre et la clause du foyer
    # (le calculateur saisi à la main).
    descendants_av = _descendants_av(enf, max(0, enfants_communs), autre_union)
    contrats = _contrats_av(defunt, foyer.clause_av)

    def exonere_q(q: str) -> bool:
        return q in _EXONERES or (q == "frere_soeur" and foyer.frere_soeur_exonere)

    # Par bénéficiaire (une personne de la qualité) : capitaux 990 I en pleine propriété,
    # en nue-propriété (valeur de l'art. 669), primes 757 B idem, et la valeur à terme.
    cap_pc: dict[str, float] = {}
    cap_pn: dict[str, float] = {}
    exo_q: dict[str, float] = {}  # capitaux hors taxation (primes d'avant le 13/10/1998)
    primes_q: dict[str, float] = {}
    terme_q: dict[str, float] = {}
    perdu_757b = 0.0  # la part d'usufruit exonérée d'une clause démembrée (§ 220 et 320)
    creance = 0.0
    sans_beneficiaire = False
    for c in contrats:
        benef = _beneficiaires_av(
            clause=c.clause if c.clause in CLAUSES else "conjoint_puis_enfants",
            statut=statut,
            survivant_present=survivant_present,
            attributions=dev.attributions,
            descendants=descendants_av,
            us_pct=us_pct,
        )
        if not benef:
            sans_beneficiaire = sans_beneficiaire or bool(c.capitaux_990i or c.primes_757b or c.capitaux_exoneres)
            continue
        demembre = any(pn for _, pn in benef.values())
        if demembre:
            # Capitaux en quasi-usufruit au conjoint : il en doit la restitution.
            creance += c.capitaux_990i + c.primes_757b + c.capitaux_exoneres
            perdu_757b += c.primes_757b * float(1 - (Fraction(100 - us_pct) / 100 if us_pct is not None else 1))
        for q, (pc, pn) in benef.items():
            cap_pc[q] = cap_pc.get(q, 0.0) + float(pc) * c.capitaux_990i
            cap_pn[q] = cap_pn.get(q, 0.0) + float(pn) * c.capitaux_990i
            primes_q[q] = primes_q.get(q, 0.0) + float(pc + pn) * c.primes_757b
            exo_q[q] = exo_q.get(q, 0.0) + float(pc + pn) * c.capitaux_exoneres
            np_c = Fraction(100 - us_pct) / 100 if (pn and us_pct is not None) else Fraction(1)
            terme_q[q] = terme_q.get(q, 0.0) + float(pc + (pn / np_c if pn else 0)) * (
                c.capitaux_990i + c.primes_757b + c.capitaux_exoneres
            )

    nombres = {a.qualite: a.nombre for a in dev.attributions}
    nombres.update({q: n for q, n, _ in descendants_av if q not in nombres})
    nombres.update({q: 1 for q in primes_q if q not in nombres})
    poids_757b = {q: v for q, v in primes_q.items() if not exonere_q(q)}
    total_taxable_757b = sum(v * nombres.get(q, 1) for q, v in poids_757b.items()) + perdu_757b

    # Un bénéficiaire de l'assurance-vie qui n'hérite pas (partenaire ou concubin sans
    # testament, enfant renonçant) a sa ligne : il reçoit les capitaux, et le
    # prélèvement le concerne.
    attributions = list(dev.attributions)
    presentes = {a.qualite for a in attributions}
    for q in primes_q:
        if q not in presentes and (cap_pc.get(q) or cap_pn.get(q) or primes_q.get(q) or exo_q.get(q)):
            attributions.append(
                Attribution(
                    q,
                    _LIBELLE_BENEFICIAIRE.get(q, q),
                    nombres.get(q, 1),
                    Fraction(0),
                    Fraction(0),
                    Fraction(0),
                    "rien dans la succession",
                )
            )

    # LE RAPPORT D'UNE DONATION REÇUE EN PLUS (art. 843, 858 et 860-1 du Code civil, lecture du
    # texte) : la somme donnée se réunit fictivement à la masse que se partagent les enfants, et
    # le gratifié la prend en moins. Chaque enfant reçoit sa part plus le rapport divisé par
    # tête, le gratifié moins ce qu'il a reçu. La ligne des enfants communs se scinde : les
    # gratifiés d'un côté, les autres de l'autre. Le rapport se fait en valeur (art. 860 et
    # 860-1 : la somme donnée pour son montant), et l'égalité se fait sur la valeur de ce que
    # chacun reçoit AUJOURD'HUI (art. 829 : les biens partagés estimés compte tenu des charges
    # qui les grèvent). Quand le conjoint a l'usufruit, la masse des enfants est une
    # nue-propriété (barème de l'art. 669) et la donation, une pleine propriété que l'usufruit
    # ne touche pas (art. 757 : les biens existants) : l'écart entre le gratifié et les autres
    # est la donation entière. Le détail enfant par enfant généralise la scission : une ligne
    # par profil (ce qu'il rapporte, l'abattement et la base que ses donations ont pris), le
    # rapport de chacun se réunit à la masse, chacun prend sa part moins ce qu'il rapporte.
    entrees: list[tuple[Attribution, int, _Part]] = []
    for a in attributions:
        if a.qualite == "enfant_commun" and n_gratifies:
            k = min(n_gratifies, a.nombre)
            entrees.append((a, k, _Part(en_plus=en_plus)))
            if a.nombre > k:
                entrees.append((a, a.nombre - k, _Part()))
        elif recues.get(a.qualite):
            reste = a.nombre
            for d, prenoms in _grouper(recues[a.qualite][: a.nombre]):
                entrees.append((a, len(prenoms), _Part(recue=d, prenoms=prenoms)))
                reste -= len(prenoms)
            if reste > 0:
                entrees.append((a, reste, _Part()))
        else:
            entrees.append((a, a.nombre, _Part()))
    enfants_du_defunt = ("enfant_commun", "enfant_defunt")
    tetes = sum(n for a, n, _ in entrees if a.qualite in enfants_du_defunt)
    rapporte_total = n_gratifies * en_plus + sum(
        n * part.recue.rapportee for a, n, part in entrees if part.recue is not None and a.qualite in enfants_du_defunt
    )
    # LE RAPPORT EN MOINS PRENANT, BORNÉ À ZÉRO. Chaque enfant prend sa part de l'actif plus le
    # rapport divisé par tête, moins ce qu'il rapporte ; celui dont la donation dépasse cette
    # part ne prend rien, et les autres se partagent l'actif qui revient aux enfants et leurs
    # propres rapports, jusqu'à ce qu'aucun ne soit négatif. L'excédent qu'il garde relève de
    # l'indemnité de rapport ou de la réduction (art. 843 et suivants, 924 du Code civil), hors
    # du calcul, et une hypothèse le dit.
    ajustements: dict[int, float] = {}
    hors_partage: set[int] = set()
    if rapporte_total and tetes:
        enfants = [(k, a, n, part) for k, (a, n, part) in enumerate(entrees) if a.qualite in enfants_du_defunt]

        def civile(a) -> float:
            return float(a.pp + a.us * us + a.np * np_) * base

        actif_enfants = sum(n * civile(a) for _, a, n, _ in enfants)
        par_tete = 0.0
        while True:
            restants = [(k, n, part) for k, _, n, part in enfants if k not in hors_partage]
            t = sum(n for _, n, _ in restants)
            if not t:
                break
            par_tete = (actif_enfants + sum(n * part.rapportee for _, n, part in restants)) / t
            nouveaux = {k for k, _, part in restants if par_tete - part.rapportee < 0}
            if not nouveaux:
                break
            hors_partage |= nouveaux
        for k, a, _, part in enfants:
            cible = 0.0 if k in hors_partage else par_tete - part.rapportee
            ajustements[k] = cible - civile(a)
    profils_du_jour = dict(ctx.donation_du_jour_recues)

    lignes: list[LigneHeritier] = []
    droits_total = 0.0
    recu_survivant = 0.0
    for k, (a, nombre, part) in enumerate(entrees):
        recu_en_plus = part.en_plus
        sup = retranche_un if a.qualite == "enfant_defunt" else 0.0
        valeur_civile = float(a.pp + a.us * us + a.np * np_) * base + sup
        a_terme = float(a.pp + a.np) * base + sup
        rapport = ajustements.get(k, 0.0)
        if k in hors_partage:
            valeur_civile = a_terme = sup
        elif rapport:
            # La nue-propriété reçue en plus vaut, à l'extinction de l'usufruit, son
            # équivalent en pleine propriété.
            en_pp, recue = float(a.pp + a.np) * base, valeur_civile - sup
            valeur_civile += rapport
            a_terme += rapport * (en_pp / recue if recue > 0 else 1.0)
        part_taxable = max(0.0, (valeur_civile - sup) * ratio_fiscal + sup)
        en_pp, en_np = cap_pc.get(a.qualite, 0.0), cap_pn.get(a.qualite, 0.0)
        cap_990 = en_pp + en_np
        primes_757 = primes_q.get(a.qualite, 0.0)
        # En nue-propriété, l'abattement suit la part de l'art. 669 (§ 310) ; un
        # bénéficiaire à la fois plein et nu-propriétaire le reçoit au prorata.
        if en_np and np_:
            abatt_990 = ABATTEMENT_990I * (en_pp + en_np) / (en_pp + en_np / float(np_))
        else:
            abatt_990 = ABATTEMENT_990I
        lien = _LIEN_FISCAL[a.qualite]
        exo = exonere_q(a.qualite)
        abatt_conso, base_ant = 0.0, 0.0
        occupees = None
        # Ce qu'il a déjà reçu du défunt et les droits qu'il en a payés : un fait, quel que soit
        # le délai du rappel. Les montants du formulaire, supposés donnés aujourd'hui (hypothèse
        # affichée), au barème du jour en ligne directe.
        don_recu, droits_don = 0.0, 0.0
        if a.qualite in ("enfant_commun", "enfant_defunt", "enfant_renoncant"):
            if part.recue is not None:
                don_recu = part.recue.recue
                droits_don = part.recue.droits_payes if don_recu else 0.0
            else:
                don_recu = defunt.donations_par_enfant + recu_en_plus
                droits_don = droits_sur_tranches_libres(_rappel_784(don_recu)[1], ()) if don_recu > 0 else 0.0
        if a.qualite in ("enfant_commun", "enfant_defunt", "enfant_renoncant"):
            if ctx.rappel:
                # Art. 784 : la donation reçue en plus est rappelée avec les autres. Ses droits
                # payés ne s'imputent pas : la perception ajoute la valeur des biens donnés,
                # rangés dans les tranches les plus basses (BOI-ENR-DMTG-10-50-50-20120912 § 70) ;
                # un don plus gros que celui des autres enfants, rapporté, abaisse les droits du
                # gratifié de ceux que cette base a déjà payés.
                if part.recue is not None:
                    # Le détail : l'abattement que ses donations ont réellement utilisé et la
                    # base qu'elles ont taxée (un acte d'avant 2012 compris, une donation hors
                    # part ou une donation-partage aussi : rappelées, non rapportées).
                    abatt_conso, base_ant = part.recue.abattement_consomme, part.recue.base_taxee
                    du_jour = profils_du_jour.get(_profil(part.recue), ctx.donation_du_jour)
                    occupees = part.recue.tranches_occupees
                    if occupees is not None and du_jour[1]:
                        occupees = ajouter_aux_tranches(occupees, du_jour[1])
                else:
                    abatt_conso, base_ant = _rappel_784(defunt.donations_par_enfant + recu_en_plus)
                    du_jour = ctx.donation_du_jour_gratifies if recu_en_plus else ctx.donation_du_jour
                abatt_conso += du_jour[0]
                base_ant += du_jour[1]
        elif a.qualite in _REPRESENTANTS:
            # Art. 779 I al. 2 : l'abattement de l'enfant représenté se divise entre ses
            # représentants selon la dévolution légale (par souche, puis par tête).
            abatt_conso = ABATTEMENT_ENFANT * (1.0 - 1.0 / enf.par_souche)
        droits = p990 = 0.0
        if not exo:
            dispo_757 = (
                ABATTEMENT_757B_GLOBAL * poids_757b.get(a.qualite, 0.0) / total_taxable_757b
                if total_taxable_757b
                else 0.0
            )
            if part_taxable > 0 or primes_757 > 0:
                rs = calculer_succession(
                    part_taxable=part_taxable,
                    lien=lien,
                    abattement_consomme=abatt_conso,
                    base_taxable_anterieure=base_ant,
                    tranches_occupees_anterieures=occupees,
                    primes_apres_70=primes_757,
                    abattement_757b_disponible=dispo_757,
                )
                droits = rs.droits_succession if rs else 0.0
            p990 = _r(_prelevement_990i(cap_990, abatt_990))
        total = droits + p990
        av_recu = cap_990 + primes_757 + exo_q.get(a.qualite, 0.0)
        if recu_en_plus:
            suffixe = f" ayant déjà reçu {_eur(recu_en_plus)} de plus"
        elif part.recue is not None and part.recue.recue:
            suffixe = f" ayant déjà reçu {_eur(part.recue.recue)}"
        else:
            suffixe = ""
        lignes.append(
            LigneHeritier(
                qualite=a.qualite,
                libelle=a.libelle + suffixe,
                nombre=nombre,
                droit=(
                    f"rien de la succession : a déjà reçu {_eur(part.rapportee)}, plus que sa part"
                    if k in hors_partage
                    else a.droit
                    + (f" et {_eur(sup)} par retranchement" if sup else "")
                    + (f", moins {_eur(part.rapportee)} rapportés" if part.rapportee else "")
                ),
                recu=_r(valeur_civile),
                part_taxable=_r(part_taxable),
                assurance_vie=_r(av_recu),
                droits_succession=_r(droits),
                prelevement_990i=_r(p990),
                total_droits=_r(total),
                net=_r(valeur_civile + av_recu - total),
                exonere=exo,
                # Des capitaux en nue-propriété, la créance de restitution entière.
                valeur_a_terme=_r(a_terme + terme_q.get(a.qualite, 0.0) - total),
                prenoms=part.prenoms,
                hors_partage=k in hors_partage,
                donations_recues=_r(max(0.0, don_recu)),
                droits_donations=None if droits_don is None else _r(droits_don),
            )
        )
        droits_total += total * nombre
        if a.qualite in ("conjoint", "partenaire", "concubin"):
            recu_survivant += float(a.pp) * base + av_recu - total
    # Le légataire d'une somme : ses droits selon son lien avec le défunt (art. 777 et
    # 788 IV du CGI), à sa charge (art. 1016 du Code civil).
    if legs > 0:
        lien_l = defunt.lien_legataire if defunt.lien_legataire in LIENS_LEGATAIRE else "autre"
        rs = calculer_succession(part_taxable=legs, lien=lien_l)
        droits_l = rs.droits_succession if rs else 0.0
        lignes.append(
            LigneHeritier(
                qualite="legataire",
                libelle=f"Légataire ({_LIBELLE_LIEN[lien_l]})",
                nombre=1,
                droit=f"un legs de {_eur(legs)}",
                recu=_r(legs),
                part_taxable=_r(legs),
                assurance_vie=0.0,
                droits_succession=_r(droits_l),
                prelevement_990i=0.0,
                total_droits=_r(droits_l),
                net=_r(legs - droits_l),
                exonere=False,
                valeur_a_terme=_r(legs - droits_l),
            )
        )
        droits_total += droits_l
    # Capitaux en quasi-usufruit au conjoint (clause démembrée) : il en dispose, et doit
    # leur valeur aux nus-propriétaires à son décès.
    if creance:
        recu_survivant += creance
    if sans_beneficiaire:
        avert.append("Assurance-vie sans bénéficiaire identifiable : capitaux non répartis.")

    frais = frais_de_succession(
        actif_brut=actif_net + meubles,
        immeubles=residence_dans_succession,
        lieu=foyer.lieu_notaire,
    )
    return Deces(
        rang=rang,
        defunt=defunt_cle,
        age_defunt=ctx.age_defunt,
        age_survivant=ctx.age_survivant if survivant_present else None,
        liquidation=liq,
        actif_successoral=_r(actif),
        abattement_residence=_r(abattement_rp),
        meubles_forfait=_r(meubles),
        frais_funeraires=_r(funeraires),
        actif_taxable=_r(base - abattement_rp + legs),
        reserve=dev.reserve,
        quotite_disponible=dev.quotite_disponible,
        option_conjoint=dev.option_conjoint,
        options_ouvertes=dev.options_ouvertes,
        lignes=tuple(lignes),
        droits=_r(droits_total),
        frais=frais,
        regles=dev.regles + tuple(regles_sup),
        avertissements=tuple(avert),
        recu_par_survivant=max(0.0, recu_survivant),
        creance_restitution=creance,
        residence_survivant=residence_survivant
        + residence_dans_succession * float(next((a.pp for a in dev.attributions if a.qualite in ("conjoint", "partenaire", "concubin")), 0)),
        legs_tiers=_r(legs),
        avantage_matrimonial=_r(avantage),
        retranchement=_r(retranchement),
    )


# --- Un scénario de couple -----------------------------------------------------------


def _age_plus(age: int | None, ans: int) -> int | None:
    return None if age is None else age + ans


def _residences(foyer: Foyer, defunt_cle: str, q: float) -> tuple[float, float]:
    """(part de la résidence principale dans la succession, part du survivant)."""
    rp = max(0.0, foyer.residence_principale)
    if not rp:
        return 0.0, 0.0
    if foyer.detention_rp == "commune":
        part_survivant = q if _communautaire(foyer) else 0.5
        return rp * (1.0 - part_survivant), rp * part_survivant
    if foyer.detention_rp == defunt_cle:
        return rp, 0.0
    return 0.0, rp


def _retirer(foyer: Foyer, qui: str, montant: float) -> Foyer:
    """Le foyer après une donation de `montant` par `qui` : la communauté d'abord pour
    des époux communs en biens (chacun pour sa moitié), ses biens propres sinon."""
    if montant <= 0:
        return foyer
    membre = foyer.client if qui == "client" else foyer.conjoint
    communs = foyer.biens_communs
    if _communautaire(foyer):
        depuis_communs = min(montant, communs / 2.0)
        reste = montant - depuis_communs
        depuis_propres = min(reste, membre.propres)
        reste -= depuis_propres
    else:
        depuis_propres = min(montant, membre.propres)
        reste = montant - depuis_propres
        depuis_communs = min(reste, communs / 2.0)
        reste -= depuis_communs
    membre = replace(membre, propres=membre.propres - depuis_propres)
    foyer = replace(foyer, biens_communs=communs - depuis_communs)
    return replace(foyer, **{qui: membre})


def _eteindre_les_prets(foyer: Foyer, premier_cle: str, second_cle: str | None, q: float) -> tuple[Foyer, float]:
    """(le foyer au premier décès, ce que l'assurance du survivant rendra à son patrimoine
    à son propre décès). Au premier décès, chaque prêt assuré est remboursé à hauteur de la
    quotité du défunt ; au second, le capital qui reste l'est à hauteur de celle du
    survivant, pour la part de la dette qui pesait sur lui (sa part de la communauté ou de
    l'indivision, ou toute la dette d'un bien qui lui est propre). Aucun amortissement entre
    les deux décès : le capital du jour, comme le reste du patrimoine."""
    if not foyer.prets_assures:
        return foyer, 0.0
    couple = second_cle is not None
    communs = foyer.biens_communs
    propres = {"client": foyer.client.propres, "conjoint": foyer.conjoint.propres}
    au_second = 0.0
    for p in foyer.prets_assures:
        crd = max(0.0, p.capital_restant_du)
        quotites = {"client": p.quotite_client_pct, "conjoint": p.quotite_conjoint_pct}
        rembourse = crd * min(1.0, max(0.0, quotites[premier_cle]) / 100.0)
        if couple and p.charge == "commune":
            communs += rembourse
        else:
            cle = p.charge if p.charge in propres else premier_cle
            propres[cle if couple else "client"] += rembourse
        if not couple:
            continue
        reste = crd - rembourse
        rembourse_2 = reste * min(1.0, max(0.0, quotites[second_cle]) / 100.0)
        if p.charge == "commune":
            communautaire = foyer.statut == "marie" and _communautaire_regime(foyer.regime)
            au_second += rembourse_2 * (q if communautaire else 0.5)
        elif p.charge == second_cle:
            au_second += rembourse_2
    foyer = replace(
        foyer,
        biens_communs=communs,
        client=replace(foyer.client, propres=propres["client"]),
        conjoint=replace(foyer.conjoint, propres=propres["conjoint"]),
    )
    return foyer, au_second


def donation_du_defunt(foyer: Foyer, cle: str) -> bool:
    """La donation au dernier vivant consentie par `cle` (« client » ou « conjoint ») : celle du
    conjoint quand elle est dite, sinon celle du client."""
    if cle == "conjoint" and foyer.donation_entre_epoux_conjoint is not None:
        return bool(foyer.donation_entre_epoux_conjoint)
    return bool(foyer.donation_entre_epoux)


def _scenario(
    foyer: Foyer,
    *,
    ordre: str,
    libelle: str,
    annees_avant_premier: int,
    annees_entre: int,
    donation_par_enfant: float = 0.0,
    donation_nue_propriete: bool = False,
    donation_entre_epoux: bool | None = None,
    option_conjoint: str | None = None,
) -> tuple[Scenario, tuple[DonationEnvisagee, ...]]:
    couple = foyer.statut in ("marie", "pacs", "concubin")
    premier_cle = "client" if ordre == "client_d_abord" or not couple else "conjoint"
    second_cle = "conjoint" if premier_cle == "client" else "client"
    # LA DONATION DU PREMIER MOURANT : seule elle ouvre ses options au survivant ; celle de
    # l'autre époux ne joue qu'à son propre décès.
    ddv = donation_du_defunt(foyer, premier_cle) if donation_entre_epoux is None else donation_entre_epoux
    option = foyer.option_conjoint if option_conjoint is None else option_conjoint

    # Les donations d'aujourd'hui : chaque parent à chacun de SES enfants.
    donations: list[DonationEnvisagee] = []
    du_jour: dict[str, tuple[float, float, float]] = {}
    du_jour_gratifies: dict[str, tuple[float, float, float]] = {}
    du_jour_recues: dict[str, dict[tuple, tuple[float, float, float]]] = {}
    droits_donation = 0.0
    transmis_par_donation = 0.0
    if donation_par_enfant > 0:
        donateurs = ("client", "conjoint") if couple else ("client",)
        for qui in donateurs:
            m: Membre = getattr(foyer, qui)
            # Les enfants vivants : un enfant prédécédé ne reçoit rien aujourd'hui.
            n = max(0, foyer.enfants_communs - max(0, foyer.enfants_predecedes)) + m.enfants_autre_union
            if n <= 0:
                continue
            # Les enfants qui ont déjà reçu une donation en plus ont moins d'abattement et
            # plus de base taxée : leur donation du jour se calcule à part.
            k, en_plus = _gratifies(m, max(0, foyer.enfants_communs - max(0, foyer.enfants_predecedes)))
            groupes: list[tuple[int, float, DonationRecue | None]] = (
                [(n - k, 0.0, None), (k, en_plus, None)] if k else [(n, 0.0, None)]
            )
            if m.donations_recues:
                # Le détail enfant par enfant : un calcul par profil, et celui des enfants sans
                # donation, toujours (sa valeur civile sert à la masse).
                profils = _grouper(list(m.donations_recues)[:n])
                avec = sum(len(noms) for _, noms in profils)
                groupes = [(n - avec, 0.0, None)] + [(len(noms), 0.0, d) for d, noms in profils]
            for nb, deja_en_plus, recue in groupes:
                if nb <= 0 and (recue is not None or not m.donations_recues):
                    continue
                occupees = None
                if recue is not None:
                    conso, base_ant = recue.abattement_consomme, recue.base_taxee
                    occupees = recue.tranches_occupees
                else:
                    conso, base_ant = _rappel_784(m.donations_par_enfant + deja_en_plus)
                r = calculer_donation(
                    montant=donation_par_enfant,
                    lien="enfant",
                    abattement_consomme=conso,
                    base_taxable_anterieure=base_ant,
                    tranches_occupees_anterieures=occupees,
                    age_donateur=m.age,
                    nue_propriete=donation_nue_propriete,
                )
                if r is None:
                    continue
                if recue is None and nb <= 0:
                    du_jour[qui] = (r.abattement_applique, r.base_taxable, donation_par_enfant)
                    continue
                donations.append(
                    DonationEnvisagee(
                        donateur=qui,
                        donataires=nb,
                        montant_par_donataire=donation_par_enfant,
                        droits_par_donataire=r.droits,
                        abattement_par_donataire=r.abattement_applique,
                        base_taxable_par_donataire=r.base_taxable,
                        nue_propriete_pct=r.nue_propriete_pct,
                        avertissements=r.avertissements,
                    )
                )
                droits_donation += r.droits * nb
                transmis_par_donation += (donation_par_enfant - r.droits) * nb
                if recue is not None:
                    du_jour_recues.setdefault(qui, {})[_profil(recue)] = (
                        r.abattement_applique, r.base_taxable, donation_par_enfant
                    )
                else:
                    cle_jour = du_jour_gratifies if deja_en_plus else du_jour
                    cle_jour[qui] = (r.abattement_applique, r.base_taxable, donation_par_enfant)
                foyer = _retirer(foyer, qui, donation_par_enfant * nb)

    q = _part_survivant_communaute(foyer)
    foyer, reste_au_second = _eteindre_les_prets(foyer, premier_cle, second_cle if couple else None, q)
    # LES DETTES ENTRE ÉPOUX : la créance entre au patrimoine du créancier, la dette se déduit
    # de la succession du débiteur à son décès, premier ou second (art. 768 du CGI). Déduite
    # après la liquidation, elle pèse aussi sur la part de communauté du débiteur quand ses
    # biens propres n'y suffisent pas. Second décès du débiteur : la part de la créance qu'il a
    # reçue du créancier est comptée dans son patrimoine, et la dette entière s'en déduit (la
    # confusion les annule) ; l'usufruit qu'il en a eu s'éteint, la dette reste due aux
    # nus-propriétaires.
    dette_de: dict[str, float] = {"client": 0.0, "conjoint": 0.0}
    if couple:
        for dette in foyer.dettes_entre_epoux:
            if dette.debiteur in dette_de and dette.montant > 0:
                dette_de[dette.debiteur] += dette.montant
        for cle in ("client", "conjoint"):
            if dette_de[cle]:
                autre = "conjoint" if cle == "client" else "client"
                m = getattr(foyer, autre)
                foyer = replace(foyer, **{autre: replace(m, propres=m.propres + dette_de[cle])})
    d1: Membre = getattr(foyer, premier_cle)
    s1: Membre | None = getattr(foyer, second_cle) if couple else None
    if couple and foyer.contrats_av_communs and foyer.communs_au_premier_deces:
        d1 = replace(d1, contrats_av=_contrats_av(d1, foyer.clause_av) + foyer.contrats_av_communs)
    rp_succ, rp_surv = _residences(foyer, premier_cle, q) if couple else (max(0.0, foyer.residence_principale), 0.0)
    preciput, rp_au_preciput = _preciput_au_premier_deces(foyer, second_cle) if couple else (0.0, False)
    if rp_au_preciput:
        # La résidence prélevée par préciput reste au survivant : hors succession.
        rp_succ, rp_surv = 0.0, max(0.0, foyer.residence_principale)
    rappel_1 = annees_avant_premier < DELAI_RAPPEL_ANS
    premier = _deces(
        rang=1,
        defunt_cle=premier_cle,
        statut=foyer.statut,
        regime=foyer.regime,
        defunt=d1,
        survivant=s1,
        biens_communs=foyer.biens_communs,
        part_communaute_survivant=q,
        enfants_communs=foyer.enfants_communs,
        foyer=foyer,
        ctx=_Contexte(
            age_defunt=_age_plus(d1.age, annees_avant_premier),
            age_survivant=_age_plus(s1.age, annees_avant_premier) if s1 else None,
            rappel=rappel_1,
            donation_du_jour=du_jour.get(premier_cle, (0.0, 0.0, 0.0)),
            donation_du_jour_gratifies=du_jour_gratifies.get(premier_cle, (0.0, 0.0, 0.0)),
            donation_du_jour_recues=tuple(du_jour_recues.get(premier_cle, {}).items()),
        ),
        donation_entre_epoux=ddv,
        option_conjoint=option,
        residence_dans_succession=rp_succ,
        residence_survivant=rp_surv,
        creance_deductible=dette_de[premier_cle],
        renonciation=True,
        preciput=preciput,
    )
    second = None
    if s1 is not None:
        # Le survivant, seul : ses biens, sa part de la liquidation, ce qu'il a reçu en pleine
        # propriété et en assurance-vie. L'usufruit s'éteint sans droits (1133). LA PART DU
        # SURVIVANT DANS LES FRAIS DU PREMIER DÉCÈS : les frais se répartissent entre les
        # héritiers au prorata de ce que chacun reçoit de la succession ; la part du survivant
        # sort de son patrimoine.
        recus = sum(l.recu * l.nombre for l in premier.lignes)
        part_frais = 0.0
        if premier.frais is not None and recus > 0:
            recu_survivant = sum(
                l.recu * l.nombre for l in premier.lignes if l.qualite in ("conjoint", "partenaire", "concubin")
            )
            part_frais = premier.frais.total * recu_survivant / recus
        patrimoine = max(
            0.0,
            premier.liquidation.part_du_survivant + premier.recu_par_survivant + reste_au_second - part_frais,
        )
        communautaire = foyer.statut == "marie" and _communautaire_regime(foyer.regime)
        seul = replace(
            s1,
            propres=patrimoine,
            acquets=None,
            reintegrations=0.0,
            # Ses récompenses sont réglées à la liquidation du premier décès.
            recompense_due_par_communaute=0.0,
            recompense_due_a_communaute=0.0,
            # Ses titres sous pacte Dutreil : les siens et sa part des titres communs.
            dutreil=max(0.0, s1.dutreil) + max(0.0, foyer.dutreil_communs) * (q if communautaire else 0.5),
            # Ses parents, ses frères et sœurs : ceux de sa fiche.
        )
        if foyer.contrats_av_communs and not foyer.communs_au_premier_deces:
            # Les contrats souscrits à deux, dénoués à son décès (RM n° 78192, JO AN 23/02/2016).
            seul = replace(seul, contrats_av=_contrats_av(s1, "enfants") + foyer.contrats_av_communs)
        rappel_2 = annees_avant_premier + annees_entre < DELAI_RAPPEL_ANS
        foyer_2 = replace(
            foyer,
            statut="seul",
            regime=None,
            biens_communs=0.0,
            residence_principale=0.0,
            clause_av="enfants",
            legs_quotite_disponible=False,
            dutreil_communs=0.0,
            prets_assures=(),
        )
        second = _deces(
            rang=2,
            defunt_cle=second_cle,
            statut="seul",
            regime=None,
            defunt=seul,
            survivant=None,
            biens_communs=0.0,
            part_communaute_survivant=0.5,
            enfants_communs=foyer.enfants_communs,
            foyer=foyer_2,
            ctx=_Contexte(
                age_defunt=_age_plus(s1.age, annees_avant_premier + annees_entre),
                age_survivant=None,
                rappel=rappel_2,
                donation_du_jour=du_jour.get(second_cle, (0.0, 0.0, 0.0)),
                donation_du_jour_gratifies=du_jour_gratifies.get(second_cle, (0.0, 0.0, 0.0)),
                donation_du_jour_recues=tuple(du_jour_recues.get(second_cle, {}).items()),
            ),
            donation_entre_epoux=False,
            option_conjoint=None,
            residence_dans_succession=0.0,
            residence_survivant=0.0,
            creance_deductible=premier.creance_restitution + dette_de[second_cle],
        )
        # Les immeubles du survivant pour les frais (attestation) : sa part de la
        # résidence principale.
        if second.frais is not None and premier.residence_survivant > 0:
            second = replace(
                second,
                frais=frais_de_succession(
                    actif_brut=second.actif_successoral + second.frais_funeraires,
                    immeubles=premier.residence_survivant,
                    lieu=foyer.lieu_notaire,
                ),
            )

    def _descendants(d: Deces | None) -> tuple[float, float]:
        if d is None:
            return 0.0, 0.0
        transmis = droits = 0.0
        for ligne in d.lignes:
            if ligne.qualite in DESCENDANTS:
                droits += ligne.total_droits * ligne.nombre
                # Au premier décès d'un couple, la nue-propriété compte entière ; au
                # second, la créance de restitution revient aux enfants sans droits.
                transmis += (ligne.valeur_a_terme if d.rang == 1 and second is not None else ligne.net) * ligne.nombre
        return transmis, droits

    t1, dd1 = _descendants(premier)
    t2, dd2 = _descendants(second)

    def _heritiers(d: Deces | None) -> float:
        if d is None:
            return 0.0
        return sum(
            (ligne.valeur_a_terme if d.rang == 1 and second is not None else ligne.net) * ligne.nombre
            for ligne in d.lignes
            if ligne.qualite not in ("conjoint", "partenaire", "concubin")
        )

    droits_total = premier.droits + (second.droits if second else 0.0) + droits_donation
    frais_total = (premier.frais.total if premier.frais else 0.0) + (
        second.frais.total if second and second.frais else 0.0
    )
    return (
        Scenario(
            libelle=libelle,
            premier=premier,
            second=second,
            droits_donation=_r(droits_donation),
            droits_total=_r(droits_total),
            frais_total=_r(frais_total),
            cout_total=_r(droits_total + frais_total),
            transmis_descendants=_r(t1 + t2 + transmis_par_donation),
            droits_descendants=_r(dd1 + dd2 + droits_donation),
            transmis_heritiers=_r(_heritiers(premier) + _heritiers(second) + transmis_par_donation),
        ),
        tuple(donations),
    )


def _libelle_ordre(ordre: str) -> str:
    return "Décès du client en premier" if ordre == "client_d_abord" else "Décès du conjoint en premier"


def diagnostiquer(
    foyer: Foyer,
    *,
    ordre: str = "client_d_abord",
    annees_avant_premier_deces: int = 0,
    annees_entre_deces: int = 0,
    donation_par_enfant: float = 0.0,
    donation_nue_propriete: bool = False,
) -> ResultatDiagnostic | None:
    """Le diagnostic complet, ou None quand il n'y a rien à transmettre."""
    if foyer.statut not in STATUTS:
        return None
    if foyer.regime is not None and foyer.regime not in REGIMES:
        return None
    if foyer.clause_av not in CLAUSES:
        foyer = replace(foyer, clause_av="conjoint_puis_enfants")
    couple = foyer.statut in ("marie", "pacs", "concubin")
    if not couple:
        foyer = replace(foyer, conjoint=Membre(), biens_communs=foyer.biens_communs)
    patrimoine = (
        max(0.0, foyer.biens_communs)
        + max(0.0, foyer.client.propres)
        + (max(0.0, foyer.conjoint.propres) if couple else 0.0)
        + _av_total(foyer.client)
        + (_av_total(foyer.conjoint) if couple else 0.0)
    )
    if patrimoine <= 0 and not foyer.biens_sans_valeur:
        return None
    ordre = ordre if ordre in ORDRES else "client_d_abord"
    a1 = max(0, annees_avant_premier_deces or 0)
    a2 = max(0, annees_entre_deces or 0)
    avert: list[str] = []
    if foyer.statut != "marie" and foyer.regime:
        foyer = replace(foyer, regime=None)
    if foyer.regime == "regime_etranger":
        # LE RÉGIME ÉTRANGER : aucune liquidation selon la loi étrangère. Le calcul suppose le
        # régime légal français, et le dit ; rien n'est bloqué.
        avert.append(
            "Mariage soumis à une loi étrangère : le calcul suppose le régime légal français "
            "(communauté réduite aux acquêts) ; la liquidation selon cette loi n'est pas faite."
        )
        foyer = replace(foyer, regime="communaute_legale")

    principal, _ = _scenario(
        foyer, ordre=ordre, libelle=_libelle_ordre(ordre), annees_avant_premier=a1, annees_entre=a2
    )
    inverse = None
    if couple:
        autre = "conjoint_d_abord" if ordre == "client_d_abord" else "client_d_abord"
        inverse, _ = _scenario(foyer, ordre=autre, libelle=_libelle_ordre(autre), annees_avant_premier=a1, annees_entre=a2)

    # Les options du conjoint marié en présence d'enfants : sans donation entre époux
    # (les options légales), puis avec (les trois de l'art. 1094-1).
    options: list[Scenario] = []
    premier_cle = "client" if ordre == "client_d_abord" else "conjoint"
    d1 = getattr(foyer, premier_cle)
    if foyer.statut == "marie" and foyer.enfants_communs + d1.enfants_autre_union > 0:
        for ddv in (False, True):
            for opt in options_du_conjoint(
                enfants_communs=foyer.enfants_communs,
                enfants_defunt=d1.enfants_autre_union,
                donation_entre_epoux=ddv,
            ):
                libelle = ("Avec donation entre époux : " if ddv else "Sans donation entre époux : ") + LIBELLE_OPTION[opt]
                s, _ = _scenario(
                    foyer,
                    ordre=ordre,
                    libelle=libelle,
                    annees_avant_premier=a1,
                    annees_entre=a2,
                    donation_entre_epoux=ddv,
                    option_conjoint=opt,
                )
                if s.premier.option_conjoint == opt:
                    options.append(s)

    avec_donation = None
    donations: tuple[DonationEnvisagee, ...] = ()
    if donation_par_enfant and donation_par_enfant > 0:
        avec_donation, donations = _scenario(
            foyer,
            ordre=ordre,
            libelle="Avec la donation envisagée aujourd'hui",
            annees_avant_premier=a1,
            annees_entre=a2,
            donation_par_enfant=donation_par_enfant,
            donation_nue_propriete=donation_nue_propriete,
        )
        if not donations:
            avec_donation = None
        elif a1 < DELAI_RAPPEL_ANS:
            avert.append(
                f"Décès simulé moins de {DELAI_RAPPEL_ANS} ans après la donation : elle est "
                "rappelée (art. 784 du CGI), et son abattement ne se reconstitue pas."
            )
        for d in donations:
            avert.extend(d.avertissements)

    membres = (foyer.client, foyer.conjoint) if couple else (foyer.client,)
    marie = foyer.statut == "marie"
    a_des_enfants = foyer.enfants_communs > 0 or any(m.enfants_autre_union > 0 for m in membres)
    tous_contrats = [c for m in membres for c in _contrats_av(m, foyer.clause_av)] + list(
        foyer.contrats_av_communs if couple else ()
    )
    demembrement = foyer.statut in ("marie", "pacs") or bool(donation_nue_propriete) or any(
        c.clause == "demembree" for c in tous_contrats
    )
    donations_connues = bool(donation_par_enfant) or any(
        m.donations_par_enfant > 0 or m.donation_en_plus > 0 or m.donations_recues for m in membres
    )
    apres_70 = any(c.primes_757b > 0 for c in tous_contrats)
    ni = [x for x in (
        "clause de préciput" if marie and not (foyer.preciput_residence or foyer.preciput_autres_biens > 0) else None,
        "représentation d'un enfant d'une autre union" if a_des_enfants else None,
    ) if x]
    dutreil = (
        "le pacte Dutreil exonère 75 % des titres sous engagement de conservation "
        "(art. 787 B du CGI) ; les exonérations de biens ruraux ou forestiers ne sont pas "
        "appliquées."
        if foyer.dutreil_communs or foyer.client.dutreil or foyer.conjoint.dutreil
        else "le pacte Dutreil et les exonérations de biens professionnels ou forestiers "
        "ne sont pas appliqués."
    )
    hypotheses = [
        "Patrimoine aux valeurs déclarées d'aujourd'hui, sans revalorisation, dettes déjà déduites.",
        *(["Usufruit et nue-propriété valorisés au barème de l'article 669 du CGI, selon l'âge de l'usufruitier au décès."]
          if demembrement else []),
        "Frais de notaire indicatifs : déclaration de succession, attestation immobilière "
        "sur la résidence principale, acte de notoriété, TVA ; ni débours, ni partage, ni "
        "inventaire.",
        *(["Donations déjà consenties supposées faites aujourd'hui, en avancement de part : "
           "rappelées si le décès survient moins de quinze ans après."] if donations_connues else []),
        ("Ni " + ", ni ".join(ni) + " ; " + dutreil) if ni else dutreil[:1].upper() + dutreil[1:],
        *(["L'assurance-vie après 70 ans est comptée pour ses primes ; les intérêts, exonérés, n'y figurent pas."]
          if apres_70 else []),
    ]
    contrats_du_foyer = [c for m in (foyer.client, foyer.conjoint) for c in m.contrats_av] + list(
        foyer.contrats_av_communs if couple else ()
    )
    # Les capitaux exonérés d'un régime obligatoire (capital décès de la sécurité sociale)
    # ne sont pas des primes d'avant 1998 : l'hypothèse ne vaut que pour l'assurance-vie.
    if any(c.capitaux_exoneres and not c.libelle.startswith(PREFIXE_CAPITAL_DECES) for c in contrats_du_foyer):
        hypotheses.append(
            "Assurance-vie : les capitaux des primes versées avant le 13 octobre 1998 sont hors "
            "taxation ; quand un contrat porte des primes de plusieurs périodes, ses capitaux "
            "sont répartis au prorata des primes de chacune, l'assureur les ventilant au décès "
            "selon la méthode de l'administration (BOI-TCAS-AUT-60, § 270)."
        )
    if any(c.libelle.startswith(PREFIXE_CAPITAL_DECES) for c in contrats_du_foyer):
        hypotheses.append(
            "Capitaux décès hors assurance-vie (régimes obligatoires, prévoyance, PER) : reçus "
            "selon leur bénéficiaire ; ceux des régimes sont exonérés ; un contrat de prévoyance "
            "temporaire décès n'est soumis au prélèvement de l'article 990 I que pour sa prime "
            "annuelle, quand la fiche la porte (une prime d'employeur inconnue n'est pas "
            "comptée) ; le PER l'est pour son capital ; un seul abattement de 152 500 € par "
            "bénéficiaire avec l'assurance-vie."
            + (
                " Ceux du conjoint survivant restent entiers dans son patrimoine jusqu'à son "
                "décès (aucune consommation supposée)."
                if couple else ""
            )
        )
    if couple:
        hypotheses.append(
            "Frais de notaire du premier décès répartis entre les héritiers au prorata de ce que "
            "chacun reçoit de la succession ; la part du survivant sort de son patrimoine."
        )
    if foyer.prets_assures:
        hypotheses.append(
            "Prêts assurés : au décès d'un emprunteur assuré, l'assurance rembourse le capital "
            "restant dû à hauteur de sa quotité, et la dette ne se déduit plus de sa succession."
        )
    if couple and any(d.montant > 0 for d in foyer.dettes_entre_epoux):
        # La condition de déduction (art. 773, 2° du CGI et BOI-ENR-DMTG-10-40-20-20-20240926 § 20
        # à 90) : la dette envers un héritier ou un légataire n'est déductible que constatée par
        # acte authentique ou sous seing privé enregistré avant le décès ; le conjoint marié est
        # héritier, le partenaire de Pacs ou le concubin seulement s'il est légataire. Aucun champ
        # ne dit l'acte : la condition se dit, elle ne s'affirme pas. En communauté, un prêt fait
        # de fonds communs ouvre une récompense, pas une créance personnelle : le calcul ne les
        # distingue pas, il le dit.
        entre = {"marie": "époux", "pacs": "partenaires de Pacs"}.get(foyer.statut, "concubins")
        phrase = (
            f"Dette entre {entre} : déduite de la succession du débiteur, à son décès, et comptée "
            "dans le patrimoine du créancier (art. 768 du CGI)."
        )
        if foyer.statut == "marie" or foyer.legs_quotite_disponible:
            qualite = "héritier" if foyer.statut == "marie" else "légataire"
            phrase += (
                f" Le créancier étant {qualite} du débiteur, la déduction suppose un acte "
                "authentique ou un acte sous seing privé enregistré avant le décès (art. 773, 2° du CGI)."
            )
        if _communautaire(foyer):
            phrase += (
                " Un prêt fait de fonds communs ouvre droit à récompense, non à une créance "
                "personnelle : le calcul retient une créance personnelle."
            )
        hypotheses.append(phrase)
    if foyer.enfants_predecedes or (foyer.enfants_renoncants and foyer.renoncants_representes):
        hypotheses.append(
            "Représentation : chaque souche reçoit la part de l'enfant qu'elle représente, "
            "divisée par tête entre ses descendants, qui se partagent aussi son abattement "
            "de 100 000 € (art. 779 I du CGI) ; les donations reçues par l'enfant représenté "
            "ne sont pas rappelées."
        )
    if any(m.donation_en_plus > 0 and m.enfants_gratifies > 0 for m in (foyer.client, foyer.conjoint)):
        hypotheses.append(
            "Donation reçue en plus par un enfant : rapportée à la succession pour son "
            "montant (art. 843 et 860-1 du Code civil), elle réduit d'autant sa part ; "
            "rappelée fiscalement (art. 784 du CGI), elle occupe les tranches basses du "
            "barème et allège ses droits de succession de ceux qu'elle a déjà supportés."
        )
    if any(m.donations_recues for m in (foyer.client, foyer.conjoint)):
        hypotheses.append(
            "Donations déjà consenties aux enfants, enfant par enfant : celles en avancement de "
            "part sont rapportées à la succession pour leur valeur, sans délai (art. 843 et "
            "860-1 du Code civil), une donation hors part ou une donation-partage ne l'est "
            "pas ; celles de moins de quinze ans sont rappelées fiscalement (art. 784 du CGI) : "
            "l'abattement qu'elles ont utilisé ne se reconstitue pas, et la base qu'elles ont "
            "taxée occupe les tranches basses du barème."
        )
    for d in (principal.premier, principal.second):
        for ligne in (d.lignes if d is not None else ()):
            if ligne.hors_partage:
                qui = (
                    " et ".join(ligne.prenoms) if ligne.prenoms and len(ligne.prenoms) == ligne.nombre
                    else "Un enfant"
                )
                phrase = (
                    f"{qui} a déjà reçu, en avancement de part, plus que sa part : rien ne lui "
                    "revient de la succession, et les autres enfants se partagent l'actif qui "
                    "revient aux enfants. L'excédent conservé relève de l'indemnité de rapport ou "
                    "de la réduction (art. 843 et suivants et 924 du Code civil), hors de ce calcul."
                )
                if phrase not in hypotheses:
                    hypotheses.append(phrase)
    if foyer.enfants_renoncants:
        hypotheses.append(
            "Renonciation au premier décès seulement (elle vaut pour une succession) ; "
            "l'enfant renonçant reste bénéficiaire de l'assurance-vie, hors succession. "
            "L'ancien article 785 du CGI, qui taxait la renonciation au tarif du renonçant, "
            "est abrogé depuis le 1er janvier 2007."
        )
    if foyer.client.legs_tiers or foyer.conjoint.legs_tiers:
        hypotheses.append(
            "Legs d'une somme d'argent, délivré sur les biens existants, droits à la charge "
            "du légataire ; le legs passe avant les droits du conjoint, qui s'exercent sur le "
            "reste sans entamer la réserve."
        )
    retranchement_possible = any(
        s.premier.avantage_matrimonial > 0
        for s in (principal, inverse)
        if s is not None and s.premier.liquidation.regime is not None
    ) and (foyer.client.enfants_autre_union or foyer.conjoint.enfants_autre_union)
    if retranchement_possible and not foyer.renonciation_retranchement:
        hypotheses.append(
            "Action en retranchement supposée exercée par les enfants d'une autre union : "
            "l'avantage matrimonial se mesure contre le régime légal (biens propres déclarés "
            "et moitié de la communauté), chacun reçoit en valeur ce qui manque à sa réserve "
            "individuelle."
        )
    if foyer.statut == "concubin" and foyer.clause_av != "concubin_puis_enfants" and (
        foyer.client.av_avant_70 or foyer.client.av_apres_70
        or foyer.conjoint.av_avant_70 or foyer.conjoint.av_apres_70
    ):
        hypotheses.append(
            "Assurance-vie : la clause « mon conjoint » ne vise pas le concubin ; les capitaux "
            "vont aux enfants, à défaut aux héritiers. Le concubin ne reçoit que désigné par "
            "la clause (choisir la clause qui le désigne)."
        )
    illisibles = [
        c.libelle or "un contrat"
        for c in [c for m in ((foyer.client, foyer.conjoint) if couple else (foyer.client,)) for c in m.contrats_av]
        + list(foyer.contrats_av_communs if couple else ())
        if c.clause not in CLAUSES
    ]
    if (
        couple and foyer.statut == "marie" and (foyer.regime or "communaute_legale") == "communaute_legale"
        and abs(foyer.client.propres) < 1 and abs(foyer.conjoint.propres) < 1
    ):
        # LA MÊME SUCCESSION QUEL QUE SOIT LE DÉFUNT SE DIT : un compte au nom d'un époux est
        # commun, sauf preuve contraire (art. 1402).
        hypotheses.append(
            "Communauté : les avoirs au nom d'un seul époux sont supposés communs (art. 1402 du "
            "Code civil), aucun bien propre n'est connu ; chaque époux laisse la moitié de la "
            "communauté."
        )
    heritiers_designes = [
        c.libelle or "un contrat"
        for c in [c for m in ((foyer.client, foyer.conjoint) if couple else (foyer.client,)) for c in m.contrats_av]
        + list(foyer.contrats_av_communs if couple else ())
        if c.clause == "heritiers"
    ]
    if heritiers_designes:
        hypotheses.append(
            "Clause « mes héritiers » ("
            + ", ".join(heritiers_designes[:3])
            + ") : les capitaux se répartissent entre les héritiers en proportion de leurs "
            "parts héréditaires, selon la dévolution légale (art. L132-8 du code des assurances)."
        )
    if illisibles:
        hypotheses.append(
            "Clause bénéficiaire illisible ou absente ("
            + ", ".join(illisibles[:3])
            + ") : la clause type est retenue, "
            # Sans conjoint ni enfant, ni l'un ni l'autre ne se lit.
            + (
                "le conjoint, à défaut les enfants." if foyer.statut in ("marie", "pacs") and a_des_enfants
                else "le conjoint." if foyer.statut in ("marie", "pacs")
                else "les enfants." if a_des_enfants
                else "les héritiers, en proportion de leurs parts héréditaires."
            )
        )
    if contrats_du_foyer:
        hypotheses.append(
            "Assurance-vie : la clause de chaque contrat s'applique à ses capitaux ; "
            "l'abattement de l'article 990 I du CGI vaut par bénéficiaire, tous contrats "
            "confondus, celui de l'article 757 B est unique et partagé entre les bénéficiaires."
        )
    statut_calcul = CHIFFRE
    droits_au_moins = None
    au_moins_par_heritier: tuple[tuple[str, int, int, float, tuple[str, ...]], ...] = ()
    if foyer.biens_sans_valeur:
        # Une borne basse : les droits croissent avec la masse, ceux des biens valorisés sont un
        # minimum. Non chiffrable seulement quand rien de la masse n'a de valeur.
        sans = (
            ", ".join(foyer.biens_sans_valeur[:4])
            + (" et d'autres biens" if len(foyer.biens_sans_valeur) > 4 else "")
        )
        if patrimoine > 0:
            statut_calcul = BORNE_INFERIEURE
            droits_au_moins = principal.droits_total
            au_moins_par_heritier = tuple(
                (ligne.libelle, ligne.nombre, d.rang, ligne.total_droits, ligne.prenoms)
                for d in (principal.premier, principal.second) if d is not None
                for ligne in d.lignes
            )
            avert.append(
                f"Droits minimum : {sans} sans valeur, hors du calcul ; les droits réels sont "
                "plus élevés."
            )
        else:
            statut_calcul = NON_CHIFFRABLE
            avert.append(f"Diagnostic non chiffrable : {sans} sans valeur, et aucun bien valorisé.")
    if foyer.clause_av == "demembree":
        hypotheses.append(
            "Clause démembrée : le conjoint dispose des capitaux en quasi-usufruit et en doit "
            "la restitution, déductible de sa succession (art. 768 ; l'art. 774 bis ne vise que "
            "les sommes dont le défunt s'était réservé l'usufruit)."
        )
    return ResultatDiagnostic(
        foyer=foyer,
        ordre=ordre,
        principal=principal,
        ordre_inverse=inverse,
        options=tuple(options),
        avec_donation=avec_donation,
        donations=donations,
        patrimoine_total=_r(patrimoine),
        avertissements=tuple(dict.fromkeys(avert)),
        hypotheses=tuple(hypotheses),
        statut=statut_calcul,
        biens_sans_valeur=tuple(foyer.biens_sans_valeur),
        droits_au_moins=droits_au_moins,
        droits_au_moins_par_heritier=au_moins_par_heritier,
    )


# --- Depuis le formulaire du catalogue -----------------------------------------------


def _n(p: dict, cle: str) -> float | None:
    v = p.get(cle)
    if isinstance(v, bool) or v is None or v == "":
        return None
    try:
        return float(v)
    except (TypeError, ValueError):
        return None


def _e(p: dict, cle: str) -> int | None:
    v = _n(p, cle)
    return None if v is None else int(v)


def _b(p: dict, cle: str, defaut: bool) -> bool:
    v = p.get(cle)
    return v if isinstance(v, bool) else defaut


def _t(p: dict, cle: str) -> str | None:
    v = p.get(cle)
    return v.strip() if isinstance(v, str) and v.strip() else None


_DETENTION = {"commune": "commune", "propre_client": "client", "propre_conjoint": "conjoint"}


def foyer_depuis_formulaire(p: dict) -> Foyer:
    """Le foyer que décrivent les champs du calculateur `diagnostic_succession`. Un champ
    vide vaut zéro ou le défaut de la loi (communauté légale, partage par moitié)."""
    regime = _t(p, "regime_matrimonial")
    statut = _t(p, "statut") or ("marie" if regime else "seul")
    clause_foyer = _t(p, "clause_beneficiaire") or "conjoint_puis_enfants"

    def capitaux_deces(qui: str) -> tuple[ContratAv, ...]:
        """LES CAPITAUX DÉCÈS HORS ASSURANCE-VIE DU FORMULAIRE, agrégés en un contrat à la clause du
        foyer (voir `preremplissage_succession.capitaux_deces_de_la_fiche`) ; l'assurance-vie du
        membre devient alors un contrat à côté de lui.
        """
        soumis = max(0.0, _n(p, f"capitaux_deces_990i_{qui}") or 0.0)
        exoneres = max(0.0, _n(p, f"capitaux_deces_{qui}") or 0.0)
        if not soumis and not exoneres:
            return ()
        avant = max(0.0, _n(p, f"av_{qui}_avant_70") or 0.0)
        apres = max(0.0, _n(p, f"av_{qui}_apres_70") or 0.0)
        av = (ContratAv(clause_foyer, avant, apres, "Assurance-vie"),) if avant or apres else ()
        return av + (
            ContratAv(clause_foyer, soumis, 0.0, PREFIXE_CAPITAL_DECES + "régimes, prévoyance et PER",
                      capitaux_exoneres=exoneres),
        )

    def reintegrations(qui: str) -> tuple[ValeurIndexee, ...]:
        """Régime franco-allemand : les donations et dissipations à réintégrer (art. 10 § 2
        de l'accord), avec la hausse des prix depuis leur date (art. 11 § 3)."""
        if regime != "participation_acquets_franco_allemande":
            return ()
        montant = max(0.0, _n(p, f"reintegre_{qui}") or 0.0)
        if not montant:
            return ()
        return (ValeurIndexee(
            montant, _n(p, f"reintegre_variation_france_pct_{qui}"), _n(p, f"reintegre_variation_allemagne_pct_{qui}"),
        ),)

    def acquets(qui: str) -> float | None:
        """Les acquêts déclarés ; sous le régime franco-allemand, le patrimoine originaire
        indexé bien par bien, dettes d'origine comprises, et les donations réintégrées
        (art. 8 à 11 de l'accord, `devolution.acquets_franco_allemands`)."""
        declares = _n(p, f"acquets_{qui}")
        if declares is None or regime != "participation_acquets_franco_allemande":
            return declares
        recu = _n(p, f"recu_originaire_{qui}") or 0.0
        return acquets_franco_allemands(
            declares,
            originaire_a_indexer=_n(p, f"originaire_a_indexer_{qui}") or 0.0,
            variation_prix_france_pct=_n(p, "variation_prix_france_pct"),
            variation_prix_allemagne_pct=_n(p, "variation_prix_allemagne_pct"),
            biens_recus=(ValeurIndexee(
                recu, _n(p, f"recu_variation_france_pct_{qui}"), _n(p, f"recu_variation_allemagne_pct_{qui}"),
            ),) if recu else (),
            reintegrations=reintegrations(qui),
        )

    def membre(qui: str) -> Membre:
        return Membre(
            contrats_av=capitaux_deces(qui),
            age=_e(p, f"age_{qui}"),
            propres=max(0.0, _n(p, f"biens_propres_{qui}") or 0.0),
            acquets=acquets(qui),
            reintegrations=reintegre_franco_allemand(reintegrations(qui)),
            enfants_autre_union=max(0, _e(p, f"enfants_{qui}_autre_union") or 0),
            parents_vivants=min(2, max(0, _e(p, f"parents_vivants_{qui}") or 0)),
            freres_soeurs=max(0, _e(p, f"freres_soeurs_{qui}") or 0),
            av_avant_70=max(0.0, _n(p, f"av_{qui}_avant_70") or 0.0),
            av_apres_70=max(0.0, _n(p, f"av_{qui}_apres_70") or 0.0),
            donations_par_enfant=max(0.0, _n(p, f"donations_{qui}_par_enfant") or 0.0),
            donation_en_plus=max(0.0, _n(p, f"donation_en_plus_{qui}") or 0.0),
            enfants_gratifies=max(0, _e(p, f"enfants_gratifies_{qui}") or 0),
            legs_tiers=max(0.0, _n(p, f"legs_tiers_{qui}") or 0.0),
            lien_legataire=_t(p, f"lien_legataire_{qui}") or "autre",
            recompense_due_par_communaute=max(0.0, _n(p, f"recompense_due_par_communaute_{qui}") or 0.0),
            recompense_due_a_communaute=max(0.0, _n(p, f"recompense_due_a_communaute_{qui}") or 0.0),
            apports_communaute=max(0.0, _n(p, f"apports_communaute_{qui}") or 0.0),
        )

    # LA DONATION AU DERNIER VIVANT ET QUI L'A CONSENTIE : vide, les deux.
    ddv = bool(_b(p, "donation_entre_epoux", False))
    par = _t(p, "donation_entre_epoux_par") if _t(p, "donation_entre_epoux_par") in ("titulaire", "co_titulaire") else None
    # LA DETTE ENTRE ÉPOUX DU FORMULAIRE : un montant et son prêteur ; le débiteur est l'autre.
    # Sans prêteur, la ligne ne dit pas qui doit : elle ne compte pas.
    dette = max(0.0, _n(p, "dette_entre_epoux") or 0.0)
    debiteur = {"titulaire": "conjoint", "co_titulaire": "client"}.get(_t(p, "preteur_dette_entre_epoux") or "")
    part = _n(p, "part_communaute_survivant_pct")
    return Foyer(
        statut=statut,
        regime=regime if statut == "marie" else None,
        client=membre("client"),
        conjoint=membre("conjoint"),
        biens_communs=max(0.0, _n(p, "biens_communs") or 0.0),
        part_communaute_survivant_pct=50.0 if part is None else part,
        enfants_communs=max(0, _e(p, "enfants_communs") or 0),
        donation_entre_epoux=ddv and par != "co_titulaire",
        donation_entre_epoux_conjoint=None if par is None else ddv and par == "co_titulaire",
        option_conjoint=_t(p, "option_conjoint"),
        legs_quotite_disponible=_b(p, "legs_quotite_disponible", False),
        clause_av=clause_foyer,
        residence_principale=max(0.0, _n(p, "residence_principale") or 0.0),
        detention_rp=_DETENTION.get(_t(p, "detention_residence") or "commune", "commune"),
        frais_funeraires=_b(p, "frais_funeraires", True),
        forfait_mobilier=_b(p, "forfait_mobilier", False),
        frere_soeur_exonere=_b(p, "frere_soeur_exonere", False),
        lieu_notaire=_t(p, "lieu_notaire") or "metropole",
        enfants_predecedes=max(0, _e(p, "enfants_predecedes") or 0),
        petits_enfants_par_souche=max(1, _e(p, "petits_enfants_par_souche") or 1),
        enfants_renoncants=max(0, _e(p, "enfants_renoncants") or 0),
        renoncants_representes=_b(p, "renoncants_representes", False),
        renonciation_retranchement=_b(p, "renonciation_retranchement", False),
        dettes_entre_epoux=(DetteEntreEpoux(debiteur, dette),) if dette and debiteur else (),
        preciput_residence=_b(p, "preciput_residence", False),
        preciput_autres_biens=max(0.0, _n(p, "preciput_autres_biens") or 0.0),
        preciput_beneficiaire={"titulaire": "client", "co_titulaire": "conjoint"}.get(
            _t(p, "preciput_beneficiaire") or "", "survivant"
        ),
        reprise_des_apports={"reprise_selon_la_loi": True, "reprise_exclue": False}.get(
            _t(p, "clause_reprise_apports") or ""
        ),
    )


def diagnostiquer_depuis_formulaire(p: dict) -> ResultatDiagnostic | None:
    """Le diagnostic des paramètres validés à l'écran, ou None sans rien à transmettre."""
    return diagnostiquer(
        foyer_depuis_formulaire(p),
        ordre=_t(p, "ordre_deces") or "client_d_abord",
        annees_avant_premier_deces=max(0, _e(p, "delai_premier_deces_ans") or 0),
        annees_entre_deces=max(0, _e(p, "delai_entre_deces_ans") or 0),
        donation_par_enfant=max(0.0, _n(p, "donation_envisagee_par_enfant") or 0.0),
        donation_nue_propriete=_b(p, "donation_envisagee_nue_propriete", False),
    )
