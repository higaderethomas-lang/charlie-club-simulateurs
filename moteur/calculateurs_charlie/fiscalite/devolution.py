"""La dévolution civile d'une succession : liquidation du régime, héritiers, réserve.

Un diagnostic succession part des faits du foyer (statut du couple, régime, enfants, parents,
frères et sœurs) et dit QUI reçoit QUOI au décès, avant de chiffrer les droits. Ce module en est
la moitié civile : chaque règle suit son article du Code civil. La moitié fiscale (droits,
assurance-vie, scénarios de couple) est `diagnostic_succession`.

CE QUE LE MODULE FAIT, sur des montants nets déclarés (le patrimoine du foyer, rangé en biens
communs ou indivis et biens propres de chacun) :
- la LIQUIDATION du régime matrimonial : ce qui entre dans la succession du défunt ;
- la DÉVOLUTION : le conjoint (ses options légales ou celles d'une donation entre époux), les
  enfants (communs ou non), à défaut les parents et les frères et sœurs, le partenaire de Pacs ou
  le concubin légataire de la quotité disponible ;
- la RÉSERVE et la QUOTITÉ DISPONIBLE.

CE QU'IL FAIT AUSSI : la REPRÉSENTATION d'un enfant prédécédé ou renonçant par ses descendants,
partage par souche (art. 751 à 755) ; la part d'un renonçant non représenté accroît à ses
cohéritiers et il sort du compte des enfants pour la réserve (art. 805 et 913 al. 2). Le legs
d'une somme à un tiers et l'action en retranchement se chiffrent en valeur dans
`diagnostic_succession`.

Et les RÉCOMPENSES entre la communauté légale et le patrimoine propre de chaque époux, et le BONI
de communauté (règles plus bas).

Et le PRÉCIPUT : le survivant prélève des biens communs avant tout partage, hors succession.

Et les CLAUSES D'UNE SOCIÉTÉ D'ACQUÊTS : partage inégal et préciput, sur les biens de la société,
comme en communauté.

Et la REPRISE DES APPORTS d'une attribution intégrale (art. 1525 al. 2, relu sur Légifrance le
2026-10-29, LEGIARTI000006440553, en vigueur depuis le 1er février 1966 : « Sauf stipulation
contraire, elles n'empêchent pas les héritiers du conjoint prédécédé de faire la reprise des
apports et capitaux tombés dans la communauté du chef de leur auteur ») : les apports déclarés du
défunt (biens qu'il avait au mariage, reçus par succession ou donation), bornés à la communauté,
entrent dans sa succession ; le reste revient au survivant. Clause du contrat inconnue : la règle
de la loi, dite en hypothèse ; clause d'exclusion : rien n'est repris.

CE QU'IL NE FAIT PAS, et le résultat le dit : la fente au-delà des parents, la reprise des apports
sous une stipulation de parts inégales, la représentation d'un enfant d'une autre union. Ils
changent le partage, ils ne se devinent pas.

LES RÈGLES, vérifiées sur Légifrance le 2026-10-08 (versions en vigueur) :
- art. 1401, 1402 et 1475 : communauté réduite aux acquêts, moitié de la communauté au défunt ;
  art. 1526 : communauté universelle ; art. 1524 : attribution intégrale au survivant (pas une
  succession : art. 1525, un avantage matrimonial) ; art. 1527 al. 2 : action en retranchement des
  enfants qui ne sont pas issus des deux époux ;
- art. 1569 et 1575 : participation aux acquêts, créance de participation égale à la moitié de la
  différence des acquêts nets ;
- art. 515-5 (Pacs) et 815 (indivision) : les biens acquis ensemble se partagent par moitié, faute
  de preuve contraire ;
- art. 734 à 738-2 : ordres d'héritiers, parents et frères et sœurs (1/4 par parent, le reste aux
  frères et sœurs), droit de retour des parents ;
- art. 757 : en présence de descendants, le conjoint recueille à son choix l'usufruit de la
  totalité ou le quart en pleine propriété si tous les enfants sont communs, le quart en pleine
  propriété en présence d'un enfant d'une autre union ; art. 758-4 : à défaut de choix, il est
  réputé avoir opté pour l'usufruit ; art. 758-5 : le quart se calcule sur les biens existants
  augmentés des libéralités rapportables, et s'exerce sur les seuls biens existants ;
- art. 757-1 : sans descendants, 1/4 à chaque parent survivant, le reste au conjoint ; art. 757-2
  : sans descendants ni parents, tout au conjoint ; art. 757-3 : la moitié des biens reçus des
  parents revient alors aux frères et sœurs ;
- art. 912, 913 et 914-1 : réserve des enfants (1/2, 2/3, 3/4), réserve du conjoint (1/4 sans
  descendants) ; art. 922 : masse de calcul, biens existants et donations réunies fictivement ;
- art. 1094-1 : donation entre époux en présence d'enfants, trois options (quotité disponible
  ordinaire en pleine propriété, un quart en pleine propriété et trois quarts en usufruit, la
  totalité en usufruit) ; art. 1094 : sans descendants, tout ce dont il pourrait disposer en
  faveur d'un étranger ;
- art. 763 et 764 : droit temporaire (un an) et viager au logement du conjoint, art. 515-6 al. 3 :
  droit temporaire du partenaire de Pacs ; ils ne changent pas le partage en valeur et se disent.

LES RÉCOMPENSES ET LE BONI, relus sur Légifrance le 2026-10-29 :
- art. 1433 (LEGIARTI000006439724) : la communauté doit récompense à l'époux propriétaire toutes
  les fois qu'elle a tiré profit de biens propres, notamment quand elle a encaissé des deniers
  propres ou le prix d'un propre sans emploi ni remploi ;
- art. 1437 (LEGIARTI000006439725) : l'époux doit récompense quand une somme est prise sur la
  communauté pour ses dettes personnelles, le prix d'un propre, ou la conservation ou
  l'amélioration de ses biens personnels ;
- art. 1468 (LEGIARTI000006439849) : un compte des récompenses au nom de chaque époux ;
- art. 1469 (LEGIARTI000006440132) : la récompense est la plus faible de la dépense faite et du
  profit subsistant ; pas moins que la dépense quand elle était nécessaire ; pas moins que le
  profit quand la valeur a servi à acquérir, conserver ou améliorer un bien qui se retrouve dans
  le patrimoine emprunteur ;
- art. 1470 (LEGIARTI000006439858) : solde en faveur de la communauté, l'époux le rapporte à la
  masse commune ; en sa faveur, il prélève des biens communs ;
- art. 1472 (LEGIARTI000006440154) : communauté insuffisante, les prélèvements sont proportionnels
  aux récompenses dues (la faute d'un époux, al. 2, ne se devine pas) ;
- art. 1475 (LEGIARTI000006439865) : après les prélèvements, le surplus (le boni) se partage par
  moitié, ou selon la clause de partage inégal (art. 1520). URL :
  https://www.legifrance.gouv.fr/codes/article_lc/<identifiant>.

LE PRÉCIPUT, relu sur Légifrance le 2026-10-29 :
- art. 1515 (LEGIARTI000006440489) : le contrat de mariage peut autoriser le survivant, ou l'un
  des époux s'il survit, à prélever sur la communauté, avant tout partage, une somme ou certains
  biens en nature ;
- art. 1516 (LEGIARTI000006440498) : le préciput n'est pas une donation mais une convention de
  mariage ; il n'entre donc pas dans la succession du prémourant, et se mesure dans l'avantage
  matrimonial que l'action en retranchement atteint (art. 1527) ;
- art. 1519 (LEGIARTI000006440508) : les créanciers de la communauté passent avant ; le préciput
  s'exerce ici sur la masse nette déclarée, après les récompenses, et s'y borne.

TROIS AUTRES RÉGIMES :
- SÉPARATION DE BIENS AVEC SOCIÉTÉ D'ACQUÊTS : art. 1387 (LEGIARTI000006439078) : la loi ne régit
  l'association conjugale qu'à défaut de conventions spéciales ; art. 1497 (LEGIARTI000006440330)
  : les époux peuvent modifier la communauté légale par toute espèce de conventions ; art. 1536
  (séparation) pour le reste. La société d'acquêts est une communauté limitée aux biens que le
  contrat y met : ses biens se partagent par moitié comme une communauté (art. 1475), les biens
  personnels restent à chacun. Cass. 1re civ., 29 novembre 2017, n° 16-29.056
  (JURITEXT000036136428) : elle peut constituer un avantage matrimonial. URL :
  https://www.legifrance.gouv.fr/codes/article_lc/<identifiant> et
  https://www.legifrance.gouv.fr/juri/id/JURITEXT000036136428/.
- PARTICIPATION AUX ACQUÊTS OPTIONNELLE FRANCO-ALLEMANDE : accord du 4 février 2010 publié par le
  décret n° 2013-488 du 10 juin 2013, en vigueur le 1er mai 2013
  (https://www.legifrance.gouv.fr/jorf/id/JORFTEXT000027533762 ; texte relu dans le projet de loi
  de ratification, https://www.senat.fr/leg/pjl10-372.pdf). Art. 2 : les acquêts sont la
  différence entre patrimoine final et patrimoine originaire ; art. 7 : le décès dissout le régime
  ; art. 9 § 1 à 3 : le patrimoine originaire s'évalue à la prise d'effet (ou à l'acquisition d'un
  bien reçu ensuite), les immeubles à la dissolution, et une valeur prise avant la dissolution «
  est indexée sur la variation moyenne de l'indice général des prix à la consommation des États
  contractants » ; art. 12 § 1 : créance de participation égale à la moitié de la différence des
  acquêts ; art. 14 : la créance « est limitée à la moitié de la valeur du patrimoine de l'époux
  débiteur tel qu'il existe, après déduction des dettes », à la date retenue. Ses quatre points
  fins, relus au texte le 2026-10-29 (pjl10-372, accord et exposé) : ENRICHISSEMENT NÉGATIF : art.
  8 § 1 et 2 et art. 10 § 1, les dettes se comptent « même lorsqu'elles excèdent le montant de
  l'actif » : un patrimoine originaire négatif (des dettes remboursées pendant le mariage) fait
  des acquêts ; un patrimoine qui a fondu reste à la charge de son titulaire, ses acquêts valent
  zéro (art. 12 § 1 : seul l'excédent des acquêts de l'un sur ceux de l'autre ouvre la créance).
  INDEXATION BIEN PAR BIEN : art. 9 § 1, 2° et § 3, un bien reçu ensuite par donation ou
  succession s'évalue à sa date d'acquisition et s'indexe depuis cette date, pas depuis la prise
  d'effet ; art. 9 § 4, les dettes de même. DONATIONS RÉINTÉGRÉES : art. 10 § 2, s'ajoutent au
  patrimoine final les biens donnés (sauf donation modeste au regard du train de vie, ou bien
  originaire donné à un parent en ligne directe), cédés pour léser l'autre ou dissipés, sauf s'ils
  datent de plus de dix ans ou que l'autre y a consenti ; art. 11 § 2 et 3, à leur valeur du jour,
  indexée ; art. 14, phrase 2, le plafond de la créance monte de la moitié de ce qui est
  réintégré. MOYENNE DES INDICES : art. 9 § 3 et 11 § 3, « la variation moyenne de l'indice
  général des prix à la consommation des États contractants » ; l'exposé des motifs (choix de
  l'indice) écarte un taux fixé par un organisme au profit de cette moyenne, étendue à « tous les
  États contractants » s'il en adhère d'autres : la moyenne arithmétique des variations
  nationales, France et Allemagne aujourd'hui. La plus-value d'un bien originaire donné à un
  parent en ligne directe (art. 10 § 2, 1° b) ne se chiffre pas ici.
- RÉGIME ÉTRANGER : aucune liquidation selon la loi étrangère ; le calcul suppose le régime légal
  français (art. 1400) et le diagnostic le signale.

LA REPRÉSENTATION ET LA RENONCIATION, relues sur Légifrance le 2026-10-08 :
- art. 753 (LEGIARTI000006431076) : quand la représentation est admise, le partage s'opère par
  souche, et au sein d'une souche par tête ;
- art. 754 (LEGIARTI000006431079, en vigueur depuis le 2007-01-01) : « On représente les
  prédécédés, on ne représente les renonçants que dans les successions dévolues en ligne directe
  ou collatérale » ;
- art. 805 (LEGIARTI000006431749) : « L'héritier qui renonce est censé n'avoir jamais été héritier
  » ; sa part échoit à ses représentants, à défaut accroît à ses cohéritiers ;
- art. 913 al. 2 (LEGIARTI000043982288) : l'enfant qui renonce n'est compté pour la réserve que
  s'il est représenté ou tenu au rapport (art. 845, non chiffré ici).
"""

from __future__ import annotations

from dataclasses import dataclass, replace
from fractions import Fraction

STATUTS = ("marie", "pacs", "concubin", "seul")
REGIMES = (
    "communaute_legale",
    "separation_biens",
    "separation_biens_societe_acquets",
    "participation_acquets",
    "participation_acquets_franco_allemande",
    "communaute_universelle",
    "communaute_universelle_attribution_integrale",
    "regime_etranger",
)

LIBELLE_OPTION = {
    "usufruit_total": "l'usufruit de la totalité",
    "quart_pleine_propriete": "le quart en pleine propriété",
    "quart_pp_trois_quarts_usufruit": "un quart en pleine propriété et trois quarts en usufruit",
    "quotite_disponible_pp": "la quotité disponible en pleine propriété",
}

_COMMUNAUTAIRES = (
    "communaute_legale",
    # La société d'acquêts se partage comme une communauté : partage inégal et préciput.
    "separation_biens_societe_acquets",
    "communaute_universelle",
    "communaute_universelle_attribution_integrale",
)


# --- Liquidation du régime ---------------------------------------------------------


@dataclass(frozen=True)
class Liquidation:
    """Ce que le décès fait du patrimoine du foyer, AVANT tout héritage."""

    regime: str | None
    # Ce qui entre dans la succession du défunt (net).
    actif_successoral: float
    # Ce que le survivant garde DE SON CHEF : ses biens propres, sa moitié de la
    # communauté ou de l'indivision, sa créance de participation. Il ne l'hérite pas.
    part_du_survivant: float
    # Créance de participation : positive quand la succession la doit au survivant,
    # négative quand le survivant la doit à la succession (art. 1575).
    creance_participation: float
    attribution_integrale: bool
    explication: str
    # Communauté légale : la masse commune après rapports et prélèvements de récompenses (art.
    # 1475), None hors communauté légale.
    boni_communaute: float | None = None
    # Solde du compte de récompenses de chaque époux (art. 1468) : positif quand la
    # communauté lui doit (il prélève, réduit à due proportion si elle est insuffisante),
    # négatif quand il doit à la communauté (il rapporte).
    solde_recompenses_defunt: float = 0.0
    solde_recompenses_survivant: float = 0.0
    # Ce qui ne se prélève pas faute de biens communs suffisants (art. 1472).
    recompenses_non_prelevees: float = 0.0
    # Le préciput exercé par le survivant (art. 1515), borné à la masse commune.
    preciput: float = 0.0
    # La reprise des apports du défunt par ses héritiers (art. 1525 al. 2), attribution
    # intégrale seule : comprise dans `actif_successoral`.
    reprise_apports: float = 0.0


@dataclass(frozen=True)
class ValeurIndexee:
    """Une valeur du régime franco-allemand prise avant la dissolution : un bien reçu
    pendant le mariage (art. 9 § 1, 2°) ou une donation réintégrée (art. 11 § 2), avec la
    hausse des prix de chaque pays depuis sa date. Négative pour une dette (art. 9 § 4)."""

    valeur: float
    variation_prix_france_pct: float | None
    variation_prix_allemagne_pct: float | None


def variation_moyenne_des_prix(france_pct: float | None, allemagne_pct: float | None) -> float | None:
    """La variation moyenne des indices des prix des États contractants (art. 9 § 3 et 11
    § 3) : la moyenne arithmétique des deux, None sans l'une d'elles."""
    if france_pct is None or allemagne_pct is None:
        return None
    return (france_pct + allemagne_pct) / 2.0


def valeur_indexee(v: ValeurIndexee) -> float:
    """La valeur indexée, ou la valeur seule sans les deux variations : un indice ne
    s'invente pas."""
    moyenne = variation_moyenne_des_prix(v.variation_prix_france_pct, v.variation_prix_allemagne_pct)
    return v.valeur if moyenne is None else v.valeur * (1.0 + moyenne / 100.0)


def reintegre_franco_allemand(reintegrations: tuple[ValeurIndexee, ...] = ()) -> float:
    """Ce que l'art. 10 § 2 ajoute au patrimoine final : les donations, cessions pour
    léser l'autre et dissipations de moins de dix ans, sans son accord, indexées (art. 11)."""
    return sum(max(0.0, valeur_indexee(r)) for r in reintegrations)


def acquets_franco_allemands(
    acquets: float,
    *,
    originaire_a_indexer: float = 0.0,
    variation_prix_france_pct: float | None = None,
    variation_prix_allemagne_pct: float | None = None,
    biens_recus: tuple[ValeurIndexee, ...] = (),
    reintegrations: tuple[ValeurIndexee, ...] = (),
) -> float:
    """Les acquêts du régime franco-allemand, patrimoine originaire indexé (art. 2 et 9 § 3
    de l'accord du 4 février 2010, décret n° 2013-488, vérifié le 2026-10-29 sur
    https://www.legifrance.gouv.fr/jorf/id/JORFTEXT000027533762 et
    https://www.senat.fr/leg/pjl10-372.pdf).

    `acquets` : patrimoine final moins patrimoine originaire, déclaré, les immeubles du
    patrimoine originaire à leur valeur au décès (art. 9 § 2, non indexés).
    `originaire_a_indexer` : la part du patrimoine originaire évaluée avant la dissolution
    (hors immeubles), dettes déduites (art. 9 § 4). Son indexation est la moyenne
    arithmétique des variations des deux indices des prix à la consommation, en %, depuis
    la prise d'effet du régime. Sans l'une des deux variations, rien ne s'indexe : un
    indice ne s'invente pas. Négative quand les dettes d'origine excèdent l'actif (art. 8
    § 1) : l'indexation creuse la dette, les acquêts montent.
    `biens_recus` : les biens reçus ensuite par donation ou succession, comptés dans le
    patrimoine originaire déclaré, chacun indexé depuis sa propre date (art. 9 § 1, 2°).
    `reintegrations` : absentes du patrimoine final déclaré, elles s'y ajoutent indexées
    (art. 10 § 2 et 11).
    """
    origine = (ValeurIndexee(originaire_a_indexer, variation_prix_france_pct, variation_prix_allemagne_pct),)
    hausse_de_l_origine = sum(valeur_indexee(v) - v.valeur for v in origine + tuple(biens_recus))
    return acquets - hausse_de_l_origine + reintegre_franco_allemand(reintegrations)


def _preciput(voulu: float, masse: float) -> tuple[float, str]:
    """Le préciput exercé sur `masse`, et sa phrase (art. 1515 et 1516)."""
    v = max(0.0, voulu)
    if not v:
        return 0.0, ""
    exerce = min(v, max(0.0, masse))
    texte = (
        f" Le survivant prélève {round(exerce):,} € de biens communs par préciput, avant tout "
        "partage et hors succession (art. 1515 et 1516 du Code civil)"
    ).replace(",", " ")
    if exerce < v - 0.5:
        texte += f", réduit à la masse commune ({round(v):,} € stipulés)".replace(",", " ")
    return exerce, texte + "."


def _liquider_communaute_legale(
    communs: float, pd: float, ps: float, q: float, inegal: bool, clause: str,
    dues_au_defunt: float, dues_par_defunt: float, dues_au_survivant: float, dues_par_survivant: float,
    preciput: float = 0.0, regime: str = "communaute_legale",
) -> Liquidation:
    """Communauté légale : comptes de récompenses, prélèvements, boni (art. 1468 à 1475).

    LA COMMUNAUTÉ UNIVERSELLE passe par ici, tous les biens dans la masse (`communs`, sans
    propres) : les règles de la communauté légale valent pour la communauté conventionnelle en
    tout ce que le contrat ne change pas (art. 1497 du Code civil, Légifrance relu le
    2026-10-29). Avec l'attribution intégrale (`q` = 1), le boni va au survivant, et la
    récompense que la communauté doit au défunt entre dans sa succession : « l'époux qui retient
    la totalité de la communauté est obligé d'en acquitter toutes les dettes » (art. 1524 al.
    2). Ce que le défunt doit à la communauté ne rend pas sa succession négative : sans propres,
    elle s'éteint à zéro."""
    universelle = regime != "communaute_legale"
    solde_d = max(0.0, dues_au_defunt) - max(0.0, dues_par_defunt)
    solde_s = max(0.0, dues_au_survivant) - max(0.0, dues_par_survivant)
    rapports_d, rapports_s = max(0.0, -solde_d), max(0.0, -solde_s)
    prel_d, prel_s = max(0.0, solde_d), max(0.0, solde_s)
    masse = communs + rapports_d + rapports_s
    non_preleve = 0.0
    if prel_d + prel_s > masse:
        # Art. 1472 al. 1 : au prorata des récompenses dues.
        ratio = masse / (prel_d + prel_s)
        non_preleve = prel_d + prel_s - masse
        prel_d, prel_s = prel_d * ratio, prel_s * ratio
    boni = masse - prel_d - prel_s
    pre, texte_pre = _preciput(preciput, boni)
    boni -= pre
    actif = pd + boni * (1.0 - q) + prel_d - rapports_d
    survivant = ps + boni * q + prel_s - rapports_s + pre
    if universelle and actif < 0:
        survivant, actif = survivant + actif, 0.0
    texte = (
        "Biens propres du défunt et "
        + ("moitié de la communauté" if not inegal else "sa part de la communauté")
        + " (art. 1401 et 1475 du Code civil)."
    )
    if solde_d or solde_s:
        morceaux = []
        for qui, solde in (("du défunt", solde_d), ("du survivant", solde_s)):
            if solde > 0:
                morceaux.append(f"la communauté doit {round(solde):,} € au compte {qui} (art. 1433)".replace(",", " "))
            elif solde < 0:
                morceaux.append(f"le compte {qui} doit {round(-solde):,} € à la communauté (art. 1437)".replace(",", " "))
        if regime == "communaute_universelle_attribution_integrale":
            texte = (
                "La communauté universelle revient au survivant par la clause d'attribution "
                f"intégrale (art. 1524 du Code civil), {round(boni):,} € après récompenses : ".replace(",", " ")
                + " ; ".join(morceaux)
                + ". Le survivant acquitte les dettes de la communauté, la récompense due au "
                "défunt comprise, qui seule entre dans sa succession (art. 1468, 1497 et 1524 "
                "du Code civil)."
            )
        else:
            texte = (
                ("Tous les biens sont communs (art. 1526) : " if universelle else "Biens propres du défunt et ")
                + ("moitié" if not inegal else "sa part")
                + f" du boni de communauté, {round(boni):,} € après récompenses : ".replace(",", " ")
                + " ; ".join(morceaux)
                + ". L'époux débiteur rapporte, l'époux créancier prélève (art. 1468 à 1470 et "
                "1475" + (", et 1497 pour la communauté universelle" if universelle else "") + " du Code civil)."
            )
        if non_preleve:
            texte += (
                f" Communauté insuffisante : les prélèvements se réduisent au prorata, "
                f"{round(non_preleve):,} € ne se prélèvent pas (art. 1472 du Code civil).".replace(",", " ")
            )
    return Liquidation(
        regime, actif, survivant, 0.0, q >= 1.0, texte + texte_pre + clause,
        boni_communaute=boni,
        solde_recompenses_defunt=solde_d,
        solde_recompenses_survivant=solde_s,
        recompenses_non_prelevees=non_preleve,
        preciput=pre,
    )


def liquider(
    *,
    statut: str,
    regime: str | None,
    biens_communs: float,
    propres_defunt: float,
    propres_survivant: float,
    acquets_defunt: float | None = None,
    acquets_survivant: float | None = None,
    part_communaute_survivant: float = 0.5,
    recompenses_dues_au_defunt: float = 0.0,
    recompenses_dues_par_defunt: float = 0.0,
    recompenses_dues_au_survivant: float = 0.0,
    recompenses_dues_par_survivant: float = 0.0,
    preciput: float = 0.0,
    reintegrations_defunt: float = 0.0,
    reintegrations_survivant: float = 0.0,
    apports_defunt: float = 0.0,
    reprise_des_apports: bool | None = None,
) -> Liquidation:
    """La liquidation du régime au décès, sur des montants nets déclarés.

    `biens_communs` : la communauté pour des époux communs en biens, les biens INDIVIS à parts
    égales pour des époux séparés, des partenaires de Pacs ou des concubins. `acquets_*`
    (participation aux acquêts seule) : l'enrichissement net de chacun pendant le mariage
    (patrimoine final moins patrimoine originaire), déclaré. `part_communaute_survivant`
    (régimes communautaires seuls) : la part de la communauté qui revient au survivant, la
    moitié sans clause ; une clause de partage inégal (art. 1520 du Code civil) la change,
    l'attribution intégrale la porte à 1. `recompenses_dues_*` : ce que la communauté doit à
    chaque époux (art. 1433) et ce qu'il lui doit (art. 1437).
    `preciput` (communauté légale ou universelle) : la valeur des biens communs que le survivant
    prélève avant partage (art. 1515), bornée à la masse commune.

    Séparation avec société d'acquêts : `biens_communs` porte les biens de la société
    (et les biens indivis), partagés comme une communauté, clauses comprises (partage
    inégal, préciput). Franco-allemand : `acquets_*` indexés (`acquets_franco_allemands`),
    créance plafonnée (art. 14 de l'accord), plafond relevé de la moitié des
    `reintegrations_*` indexées de l'époux qui la doit (`reintegre_franco_allemand`). Régime
    étranger : la liquidation du régime légal français, que le diagnostic signale.

    `apports_defunt` (attribution intégrale seule) : les apports et capitaux tombés dans la
    communauté du chef du défunt, en valeur déclarée ; `reprise_des_apports` : la clause du
    contrat de mariage, True quand elle laisse la reprise, False quand elle l'exclut, None
    inconnue (la loi s'applique, dite en hypothèse). Voir `_reprise_des_apports`.
    """
    communs = max(0.0, biens_communs)
    pd = max(0.0, propres_defunt)
    ps = max(0.0, propres_survivant)
    if statut != "marie":
        # Pacs, concubinage, personne seule : chacun ses biens, l'indivision par moitié.
        moitie = communs / 2.0 if statut in ("pacs", "concubin") else communs
        survivant = (ps + communs / 2.0) if statut in ("pacs", "concubin") else 0.0
        return Liquidation(
            regime=None,
            actif_successoral=pd + moitie,
            part_du_survivant=survivant,
            creance_participation=0.0,
            attribution_integrale=False,
            explication=(
                "Biens personnels du défunt, et sa moitié des biens indivis (art. 515-5 "
                "et 815 du Code civil)."
                if statut in ("pacs", "concubin")
                else "Biens du défunt."
            ),
        )
    regime = regime if regime in REGIMES else "communaute_legale"
    if regime == "regime_etranger":
        # Aucune liquidation selon la loi étrangère : le calcul suppose le régime légal français,
        # et `diagnostic_succession` le signale.
        regime = "communaute_legale"
    q = min(1.0, max(0.0, part_communaute_survivant))
    if regime == "communaute_universelle_attribution_integrale":
        q = 1.0
    inegal = regime in _COMMUNAUTAIRES and q != 0.5
    clause = (
        (" La société d'acquêts" if regime == "separation_biens_societe_acquets" else " La communauté")
        + " se partage selon la clause du contrat de mariage : "
        f"{round(q * 100, 2):g} % au survivant (art. 1520 et 1525 du Code civil)."
        if inegal and q < 1.0
        else ""
    )
    if regime == "communaute_legale":
        return _liquider_communaute_legale(
            communs, pd, ps, q, inegal, clause,
            recompenses_dues_au_defunt, recompenses_dues_par_defunt,
            recompenses_dues_au_survivant, recompenses_dues_par_survivant, preciput,
        )
    if regime == "separation_biens":
        return Liquidation(
            regime,
            pd + communs / 2.0,
            ps + communs / 2.0,
            0.0,
            False,
            "Biens personnels du défunt et sa moitié des biens indivis (art. 1536 et 1538 du Code civil).",
        )
    if regime == "separation_biens_societe_acquets":
        pre, texte_pre = _preciput(preciput, communs)
        masse = communs - pre
        return Liquidation(
            regime,
            pd + masse * (1.0 - q),
            ps + masse * q + pre,
            0.0,
            False,
            "Biens personnels du défunt et "
            + ("sa moitié" if not inegal else "sa part")
            + " des biens de la société d'acquêts, partagée comme une communauté (art. 1387, "
            "1497, 1475 et 1536 du Code civil)."
            + texte_pre
            + clause,
            preciput=pre,
        )
    if regime in ("participation_acquets", "participation_acquets_franco_allemande"):
        ad = max(0.0, acquets_defunt or 0.0)
        as_ = max(0.0, acquets_survivant or 0.0)
        # Art. 1575 (art. 12 de l'accord franco-allemand) : l'époux qui s'est le moins
        # enrichi a une créance égale à la moitié de la différence. Positive : due par la
        # succession au survivant.
        creance = (ad - as_) / 2.0
        texte = (
            "Biens personnels du défunt, sa moitié des biens indivis, et la créance de "
            "participation, moitié de la différence des acquêts nets (art. 1569 et 1575 "
            "du Code civil)."
        )
        if regime == "participation_acquets_franco_allemande":
            # Art. 14 de l'accord : la créance ne dépasse pas la moitié du patrimoine net
            # de l'époux qui la doit.
            # Phrase 2 : relevé de la moitié de ce que l'art. 10 § 2 lui a réintégré.
            if creance > 0:
                patrimoine_debiteur, reintegre = pd + communs / 2.0, max(0.0, reintegrations_defunt)
            else:
                patrimoine_debiteur, reintegre = ps + communs / 2.0, max(0.0, reintegrations_survivant)
            plafond = (patrimoine_debiteur + reintegre) / 2.0
            texte = (
                "Biens personnels du défunt, sa moitié des biens indivis, et la créance de "
                "participation, moitié de la différence des acquêts, patrimoine originaire "
                "indexé (art. 2, 9 et 12 de l'accord franco-allemand du 4 février 2010)."
            )
            if abs(creance) > plafond:
                creance = plafond if creance > 0 else -plafond
                texte += (
                    " Créance limitée à la moitié du patrimoine de l'époux qui la doit"
                    + (", et des biens réintégrés à son patrimoine final" if reintegre else "")
                    + f", {round(plafond):,} € (art. 14 de l'accord).".replace(",", " ")
                )
        return Liquidation(
            regime,
            pd + communs / 2.0 - creance,
            ps + communs / 2.0 + creance,
            creance,
            False,
            texte,
        )
    total = communs + pd + ps
    dues = (
        recompenses_dues_au_defunt, recompenses_dues_par_defunt,
        recompenses_dues_au_survivant, recompenses_dues_par_survivant,
    )
    if any(x > 0 for x in dues):
        # Les récompenses d'une communauté universelle : voir `_liquider_communaute_legale`.
        liq = _liquider_communaute_legale(
            total, 0.0, 0.0, q, inegal, clause, *dues,
            preciput if regime == "communaute_universelle" else 0.0, regime=regime,
        )
        if regime == "communaute_universelle":
            return liq
        return _reprise_des_apports(liq, apports_defunt, reprise_des_apports, liq.boni_communaute or 0.0)
    if regime == "communaute_universelle":
        pre, texte_pre = _preciput(preciput, total)
        return Liquidation(
            regime,
            (total - pre) * (1.0 - q),
            (total - pre) * q + pre,
            0.0,
            q >= 1.0,
            "Tous les biens sont communs : "
            + ("la moitié entre" if not inegal else "la part du défunt entre")
            + " dans la succession (art. 1526 du Code civil)."
            + texte_pre
            + clause,
            preciput=pre,
        )
    # Communauté universelle avec attribution intégrale au survivant.
    liq = Liquidation(
        regime,
        0.0,
        total,
        0.0,
        True,
        "La communauté universelle revient en entier au survivant par la clause "
        "d'attribution intégrale (art. 1524 du Code civil) : rien n'entre dans la "
        "succession au premier décès, et cet avantage matrimonial n'est pas taxé.",
    )
    return _reprise_des_apports(liq, apports_defunt, reprise_des_apports, total)


def _euros(montant: float) -> str:
    return f"{round(montant):,} €".replace(",", " ")


def _reprise_des_apports(liq: Liquidation, apports: float, clause: bool | None, masse: float) -> Liquidation:
    """LA REPRISE DES APPORTS PAR LES HÉRITIERS DU DÉFUNT (art. 1525 al. 2 du Code civil) :
    sauf stipulation contraire, l'attribution intégrale n'empêche pas les héritiers du conjoint
    prédécédé de reprendre les apports et capitaux tombés dans la communauté de son chef. La
    reprise, bornée à la communauté qui revient au survivant (`masse`), entre dans la
    succession du défunt (le survivant y vient lui-même en héritier) ; le reste demeure au
    survivant. Sans apport déclaré, rien n'est repris ; clause inconnue, la règle de la loi
    s'applique et l'explication le dit en hypothèse ; clause d'exclusion, rien n'est repris."""
    apports = max(0.0, apports)
    if clause is False:
        return replace(liq, explication=liq.explication + (
            " Le contrat de mariage exclut la reprise des apports par les héritiers du défunt "
            "(art. 1525 al. 2 du Code civil)."
        ))
    if apports <= 0:
        return replace(liq, explication=liq.explication + (
            " Sans apport déclaré du défunt, aucune reprise par ses héritiers n'est comptée "
            "(art. 1525 al. 2 du Code civil)."
        ))
    reprise = min(apports, max(0.0, masse))
    texte = (
        " Ses héritiers reprennent les apports et capitaux tombés dans la communauté de son chef, "
        f"{_euros(reprise)}, qui entrent dans sa succession (art. 1525 al. 2 du Code civil)"
        + (f" ; la communauté n'en couvre pas davantage que {_euros(masse)}" if reprise < apports else "")
        + "."
    )
    if clause is None:
        texte += (
            " Hypothèse : le contrat de mariage n'exclut pas cette reprise ; s'il l'exclut, toute "
            "la communauté revient au survivant."
        )
    return replace(
        liq,
        actif_successoral=liq.actif_successoral + reprise,
        part_du_survivant=liq.part_du_survivant - reprise,
        explication=liq.explication.replace(
            " : rien n'entre dans la succession au premier décès, et cet avantage matrimonial "
            "n'est pas taxé.",
            ", hors les apports repris ; cet avantage matrimonial n'est pas taxé.",
        ) + texte,
        reprise_apports=reprise,
    )


# --- Dévolution ----------------------------------------------------------------------


@dataclass(frozen=True)
class Attribution:
    """Ce qu'UNE personne d'une catégorie reçoit, en fractions de l'actif successoral.

    `pp` en pleine propriété, `us` en usufruit, `np` en nue-propriété. `nombre` dit
    combien de personnes reçoivent chacune cette même part.
    """

    # conjoint | partenaire | concubin | enfant_commun | enfant_defunt |
    # representant_predecede | representant_renoncant | parent | frere_soeur | eloignes
    qualite: str
    libelle: str
    nombre: int
    pp: Fraction
    us: Fraction
    np: Fraction
    droit: str  # en mots : « 1/4 en pleine propriété », « nue-propriété de 3/8 »...


@dataclass(frozen=True)
class Devolution:
    attributions: tuple[Attribution, ...]
    reserve: Fraction
    quotite_disponible: Fraction
    option_conjoint: str | None
    options_ouvertes: tuple[str, ...]
    regles: tuple[str, ...]
    avertissements: tuple[str, ...]


def quotite_disponible(nombre_enfants: int) -> Fraction:
    """Art. 913 : 1/2 avec un enfant, 1/3 avec deux, 1/4 avec trois ou plus ; tout sans
    descendant (la réserve du conjoint de l'art. 914-1 se traite à part)."""
    if nombre_enfants <= 0:
        return Fraction(1)
    if nombre_enfants == 1:
        return Fraction(1, 2)
    if nombre_enfants == 2:
        return Fraction(1, 3)
    return Fraction(1, 4)


def options_du_conjoint(*, enfants_communs: int, enfants_defunt: int, donation_entre_epoux: bool) -> tuple[str, ...]:
    """Les options ouvertes au conjoint en présence de descendants, ou () sans eux."""
    if enfants_communs + enfants_defunt <= 0:
        return ()
    if donation_entre_epoux:
        # Art. 1094-1 ; le quart en pleine propriété seul est dominé par l'option mixte.
        return ("usufruit_total", "quart_pp_trois_quarts_usufruit", "quotite_disponible_pp")
    if enfants_defunt > 0:
        return ("quart_pleine_propriete",)
    return ("usufruit_total", "quart_pleine_propriete")


def _fr(f: Fraction) -> str:
    return f"{f.numerator}/{f.denominator}" if f.denominator != 1 else str(f.numerator)


def _mots(pp: Fraction, us: Fraction, np: Fraction) -> str:
    morceaux = []
    if pp:
        morceaux.append("la totalité en pleine propriété" if pp == 1 else f"{_fr(pp)} en pleine propriété")
    if us:
        morceaux.append("l'usufruit de la totalité" if us == 1 else f"{_fr(us)} en usufruit")
    if np:
        morceaux.append("la nue-propriété de la totalité" if np == 1 else f"{_fr(np)} en nue-propriété")
    return " et ".join(morceaux) or "rien"


def _att(qualite: str, libelle: str, nombre: int, pp=Fraction(0), us=Fraction(0), np=Fraction(0)) -> Attribution:
    return Attribution(qualite, libelle, nombre, pp, us, np, _mots(pp, us, np))


def devolution(
    *,
    statut: str,
    enfants_communs: int = 0,
    enfants_defunt: int = 0,
    parents_vivants: int = 0,
    freres_soeurs: int = 0,
    donation_entre_epoux: bool = False,
    option_conjoint: str | None = None,
    legs_quotite_disponible: bool = False,
    usufruit_valorisable: bool = True,
    part_conjoint_pp: Fraction | None = None,
    representes_predeces: int = 0,
    representes_renonciation: int = 0,
    representants_par_souche: int = 1,
) -> Devolution:
    """Qui reçoit quoi, en fractions de l'actif successoral.

    `enfants_communs` : enfants du défunt ET du survivant ; `enfants_defunt` : enfants du
    défunt nés d'une autre union. `legs_quotite_disponible` : un testament lègue la
    quotité disponible en pleine propriété au partenaire de Pacs ou au concubin.
    `usufruit_valorisable` : faux quand l'âge du conjoint manque ; l'usufruit ne se
    valorise pas (art. 669 du CGI), l'option en pleine propriété est alors retenue et
    le résultat le dit. `part_conjoint_pp` : la part en pleine propriété du conjoint
    (quart ou quotité disponible), en fraction de l'actif existant, quand des
    donations antérieures en changent l'assiette (art. 758-5 et 922) ; calculée par
    l'appelant (`part_pp_du_conjoint`). Hors mariage, la même valeur fixe la part
    léguée au partenaire ou au concubin quand un legs à un tiers l'entame.
    `representes_predeces` et `representes_renonciation` : parmi `enfants_communs`, les
    souches où les descendants d'un enfant prédécédé ou renonçant viennent à sa place,
    `representants_par_souche` chacune (art. 751 à 754). Un renonçant que personne ne
    représente se retire de `enfants_communs` avant l'appel (art. 805 et 913 al. 2).
    """
    regles: list[str] = []
    avert: list[str] = []
    n_desc = max(0, enfants_communs) + max(0, enfants_defunt)
    reserve = Fraction(1) - quotite_disponible(n_desc) if n_desc else Fraction(0)
    qd = quotite_disponible(n_desc)
    atts: list[Attribution] = []

    # Les souches représentées sont comptées dans les enfants communs (art. 913-1 : les
    # descendants ne comptent que pour l'enfant dont ils tiennent la place).
    k = max(1, representants_par_souche)
    rep_pred = min(max(0, representes_predeces), max(0, enfants_communs))
    rep_ren = min(max(0, representes_renonciation), max(0, enfants_communs) - rep_pred)
    if rep_pred or rep_ren:
        regles.append(
            "Représentation : les descendants d'un enfant "
            + ("prédécédé" if rep_pred and not rep_ren else "renonçant" if rep_ren and not rep_pred else "prédécédé ou renonçant")
            + " viennent à sa place, et sa part se divise entre eux par souche (art. 751, "
            "753 et 754 du Code civil)."
        )

    def enfants(pp_total: Fraction, np_total: Fraction) -> None:
        """Les descendants se partagent à parts égales (art. 744 et 745), par souche en
        cas de représentation (art. 753)."""
        if n_desc == 0:
            return
        pp_un, np_un = pp_total / n_desc, np_total / n_desc
        vivants = enfants_communs - rep_pred - rep_ren
        if vivants > 0:
            atts.append(_att("enfant_commun", "Enfant commun", vivants, pp=pp_un, np=np_un))
        if rep_pred:
            atts.append(
                _att(
                    "representant_predecede",
                    "Petit-enfant représentant un enfant prédécédé",
                    rep_pred * k,
                    pp=pp_un / k,
                    np=np_un / k,
                )
            )
        if rep_ren:
            atts.append(
                _att(
                    "representant_renoncant",
                    "Petit-enfant représentant un enfant renonçant",
                    rep_ren * k,
                    pp=pp_un / k,
                    np=np_un / k,
                )
            )
        if enfants_defunt:
            atts.append(_att("enfant_defunt", "Enfant d'une autre union", enfants_defunt, pp=pp_un, np=np_un))

    if statut == "marie":
        if n_desc:
            ouvertes = options_du_conjoint(
                enfants_communs=enfants_communs,
                enfants_defunt=enfants_defunt,
                donation_entre_epoux=donation_entre_epoux,
            )
            # Avec une donation entre époux, le quart légal en pleine propriété reste
            # ouvert (art. 758-6 : les libéralités s'imputent sur les droits légaux) ; il
            # n'entre pas dans les comparaisons, l'option mixte le domine.
            permises = ouvertes + (
                ("quart_pleine_propriete",)
                if donation_entre_epoux and "quart_pleine_propriete" not in ouvertes
                else ()
            )
            choisie = option_conjoint if option_conjoint in permises else None
            if option_conjoint and choisie is None:
                avert.append(
                    f"Option du conjoint « {LIBELLE_OPTION.get(option_conjoint, option_conjoint)} » "
                    "non ouverte dans cette situation : "
                    + (
                        "en présence d'un enfant d'une autre union, sans donation entre époux, "
                        "le conjoint reçoit le quart en pleine propriété (art. 757 du Code civil)."
                        if enfants_defunt and not donation_entre_epoux
                        else "l'option par défaut est retenue."
                    )
                )
            if choisie is None:
                # Art. 758-4 : à défaut de choix, l'usufruit ; avec une donation entre
                # époux, l'usufruit de la totalité aussi (l'option la plus courante).
                choisie = "usufruit_total" if "usufruit_total" in ouvertes else ouvertes[0]
            if not usufruit_valorisable and choisie in ("usufruit_total", "quart_pp_trois_quarts_usufruit"):
                repli = "quotite_disponible_pp" if donation_entre_epoux else "quart_pleine_propriete"
                avert.append(
                    "L'âge du conjoint manque : son usufruit ne se valorise pas (art. 669 du "
                    f"CGI), l'option « {LIBELLE_OPTION[repli]} » est retenue à sa place."
                )
                choisie = repli
            if donation_entre_epoux:
                regles.append(
                    "Donation entre époux : le conjoint choisit entre la quotité disponible "
                    "en pleine propriété, un quart en pleine propriété et trois quarts en "
                    "usufruit, ou l'usufruit de la totalité (art. 1094-1 du Code civil)."
                )
            elif enfants_defunt:
                regles.append(
                    "Un enfant n'est pas issu des deux époux : le conjoint reçoit le quart en "
                    "pleine propriété (art. 757 du Code civil)."
                )
            else:
                regles.append(
                    "Tous les enfants sont communs : le conjoint choisit l'usufruit de la "
                    "totalité ou le quart en pleine propriété (art. 757 du Code civil) ; à "
                    "défaut de choix, l'usufruit (art. 758-4)."
                )
            if choisie == "usufruit_total":
                atts.append(_att("conjoint", "Conjoint survivant", 1, us=Fraction(1)))
                enfants(Fraction(0), Fraction(1))
            elif choisie == "quart_pleine_propriete":
                q = Fraction(1, 4) if part_conjoint_pp is None else part_conjoint_pp
                atts.append(_att("conjoint", "Conjoint survivant", 1, pp=q))
                enfants(1 - q, Fraction(0))
            elif choisie == "quart_pp_trois_quarts_usufruit":
                q = Fraction(1, 4) if part_conjoint_pp is None else part_conjoint_pp
                atts.append(_att("conjoint", "Conjoint survivant", 1, pp=q, us=1 - q))
                enfants(Fraction(0), 1 - q)
            else:  # quotite_disponible_pp
                q = qd if part_conjoint_pp is None else part_conjoint_pp
                atts.append(_att("conjoint", "Conjoint survivant", 1, pp=q))
                enfants(1 - q, Fraction(0))
            return Devolution(tuple(atts), reserve, qd, choisie, ouvertes, tuple(regles), tuple(avert))

        # Sans descendants : le conjoint est réservataire pour un quart (art. 914-1).
        reserve = Fraction(1, 4)
        qd = Fraction(3, 4)
        if donation_entre_epoux:
            atts.append(_att("conjoint", "Conjoint survivant", 1, pp=Fraction(1)))
            regles.append(
                "Sans descendants, la donation entre époux peut porter sur l'universalité "
                "des biens (art. 1094 du Code civil)."
            )
            if parents_vivants:
                avert.append(
                    "Les parents du défunt gardent un droit de retour sur les biens qu'ils lui "
                    "ont donnés, dans la limite d'un quart chacun (art. 738-2 du Code civil) : "
                    "non chiffré ici."
                )
        elif parents_vivants >= 2:
            atts.append(_att("conjoint", "Conjoint survivant", 1, pp=Fraction(1, 2)))
            atts.append(_att("parent", "Père ou mère", 2, pp=Fraction(1, 4)))
            regles.append("Sans descendants : un quart à chaque parent, le reste au conjoint (art. 757-1 du Code civil).")
        elif parents_vivants == 1:
            atts.append(_att("conjoint", "Conjoint survivant", 1, pp=Fraction(3, 4)))
            atts.append(_att("parent", "Père ou mère", 1, pp=Fraction(1, 4)))
            regles.append("Sans descendants : un quart au parent survivant, le reste au conjoint (art. 757-1 du Code civil).")
        else:
            atts.append(_att("conjoint", "Conjoint survivant", 1, pp=Fraction(1)))
            regles.append(
                "Sans descendants ni parents, le conjoint recueille toute la succession "
                "(art. 757-2 du Code civil)."
            )
            if freres_soeurs:
                avert.append(
                    "Les frères et sœurs recueillent la moitié des biens que le défunt avait "
                    "reçus de ses parents et qui se retrouvent en nature dans la succession "
                    "(art. 757-3 du Code civil) : à déduire de la part du conjoint si le "
                    "patrimoine en comporte."
                )
        return Devolution(tuple(atts), reserve, qd, None, (), tuple(regles), tuple(avert))

    # Pacs, concubinage, personne seule : le partenaire n'est pas héritier.
    legataire = None
    if statut == "pacs":
        legataire = ("partenaire", "Partenaire de Pacs (légataire)")
    elif statut == "concubin":
        legataire = ("concubin", "Concubin (légataire)")
    part_legs = Fraction(0)
    if legataire and legs_quotite_disponible:
        part_legs = qd if part_conjoint_pp is None else part_conjoint_pp
        atts.append(_att(legataire[0], legataire[1], 1, pp=part_legs))
        regles.append(
            "Le testament lègue la quotité disponible en pleine propriété "
            f"({_fr(qd) if qd != 1 else 'la totalité'}, art. 913 du Code civil) : le "
            "partenaire de Pacs et le concubin ne sont pas héritiers sans testament."
        )
    elif legataire:
        regles.append(
            "Sans testament, le partenaire de Pacs et le concubin n'héritent pas : la "
            "succession va aux héritiers du sang (art. 731 et 734 du Code civil)."
        )
    reste = 1 - part_legs
    if n_desc:
        enfants(reste, Fraction(0))
        regles.append("Les enfants se partagent la succession par parts égales (art. 735 et 744 du Code civil).")
    elif reste > 0:
        if parents_vivants and freres_soeurs:
            par_parent = Fraction(1, 4) * reste
            atts.append(_att("parent", "Père ou mère", parents_vivants, pp=par_parent))
            atts.append(
                _att("frere_soeur", "Frère ou sœur", freres_soeurs, pp=(reste - par_parent * parents_vivants) / freres_soeurs)
            )
            regles.append(
                "Sans descendants : un quart à chaque parent, le reste aux frères et sœurs "
                "(art. 738 du Code civil)."
            )
        elif freres_soeurs:
            atts.append(_att("frere_soeur", "Frère ou sœur", freres_soeurs, pp=reste / freres_soeurs))
            regles.append(
                "Sans descendants ni parents, les frères et sœurs recueillent la succession "
                "(art. 737 du Code civil)."
            )
        elif parents_vivants:
            atts.append(_att("parent", "Père ou mère", parents_vivants, pp=reste / parents_vivants))
            regles.append(
                "Sans descendants ni frères et sœurs, les parents recueillent la succession "
                "(art. 736 du Code civil)."
            )
            if parents_vivants == 1:
                avert.append(
                    "Un seul parent survivant : les ascendants de l'autre branche recueillent "
                    "la moitié s'il y en a (art. 738-1 du Code civil), non chiffré ici."
                )
        else:
            atts.append(_att("eloignes", "Héritiers plus éloignés", 1, pp=reste))
            avert.append(
                "Ni descendants, ni parents, ni frères et sœurs : la succession va aux "
                "ascendants et collatéraux plus éloignés (art. 734 et 746 du Code civil), "
                "leur part est taxée au lien déclaré « autre parent »."
            )
    return Devolution(tuple(atts), reserve, qd, None, (), tuple(regles), tuple(avert))


def part_pp_du_conjoint(
    *,
    fraction: Fraction,
    actif: float,
    donations_aux_enfants: float,
    reserve: Fraction,
    legs: float = 0.0,
    legs_sur_la_quotite: bool = False,
) -> Fraction:
    """La part en pleine propriété du conjoint, en fraction de l'actif existant HORS
    LEGS, quand les enfants ont reçu des donations ou qu'un tiers reçoit un legs.

    Art. 758-5 (le quart légal) et 922 (la quotité disponible) : la part se calcule sur
    les biens existants AUGMENTÉS des donations, et ne s'exerce que sur les biens
    existants dont le défunt n'a pas disposé (758-5 al. 2 : le legs à un tiers passe
    avant), sans entamer la réserve des enfants (diminuée de ce qu'ils ont déjà reçu).
    `legs_sur_la_quotite` : la part du conjoint est une libéralité (donation entre
    époux) qui partage la quotité disponible avec le legs (art. 913 et 920).
    """
    legs = max(0.0, legs)
    base = actif - legs
    if base <= 0:
        return Fraction(0)
    masse = actif + max(0.0, donations_aux_enfants)
    voulue = float(fraction) * masse - (legs if legs_sur_la_quotite else 0.0)
    reserve_restante = max(0.0, float(reserve) * masse - max(0.0, donations_aux_enfants))
    possible = max(0.0, base - reserve_restante)
    return Fraction(max(0.0, min(voulue, possible, base)) / base).limit_denominator(10**6)
