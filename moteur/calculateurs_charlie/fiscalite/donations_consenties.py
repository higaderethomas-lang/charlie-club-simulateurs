"""Les donations déjà consenties par le foyer, chiffrées : valeur fiscale, abattement consommé,
droits, date de reconstitution de l'abattement.

LES RÈGLES, vérifiées :
- art. 784 du CGI : les donations passées depuis moins de quinze ans entre le même donateur et le
  même donataire sont rappelées, l'abattement qu'elles ont consommé ne se reconstitue qu'à quinze
  ans révolus, et la base qu'elles ont taxée occupe les tranches basses du barème
  (BOI-ENR-DMTG-10-50-50-20120912 § 70) ;
- art. 669 du CGI : la donation avec réserve d'usufruit est taxée sur la nue-propriété, selon
  l'âge du donateur au jour de l'acte (`bareme_usufruit`) ;
- art. 777, 779 et 790 B à 790 F : barèmes et abattements, lus dans `droits_donation` (millésimes
  `MILLESIMES_DMTG`, abattement en ligne directe de 100 000 EUR depuis le 17 août 2012). Une
  donation plus ancienne n'est pas recalculée : ses droits sont ceux que l'acte dit
  (`droits_payes`), sinon ils restent inconnus. ELLE RESTE RAPPELÉE pourtant : l'abattement
  qu'elle a réellement utilisé, à la table de sa date (`_ABATTEMENT_ENFANT_AVANT_2012`), se déduit
  de celui du jour, dans la limite de celui-ci, et la base qu'elle a taxée occupe les tranches
  basses (BOI-ENR-DMTG-10-50-50, § 120 et 280 : « chaque transmission selon la législation en
  vigueur à sa date, sans revenir sur les perceptions antérieures ») ;
- un acte depuis le 17 août 2012 : LE CALCUL AUX TABLES FAIT FOI (abattement de 100 000 EUR de
  l'art. 779 I) ; les droits saisis restent sur la ligne (`droits_payes`) ;
- présent d'usage : hors du champ des droits et du rappel (BOI-ENR-DMTG-20-10-20-10 § 250).
- art. 843 et 860-1 du Code civil : une donation en avancement de part est rapportée à la
  succession du donateur pour sa valeur ; une donation hors part ne l'est pas ; la
  donation-partage n'est pas rapportée (art. 1078), elle s'impute sur la réserve. LE RAPPORT CIVIL
  N'A PAS DE DÉLAI, le rappel fiscal en a un (quinze ans) : deux montants distincts par enfant.

Une valeur absente laisse la ligne sans chiffre.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date

from calculateurs_charlie.fiscalite.bareme_usufruit import part_nue_propriete_pct
from calculateurs_charlie.fiscalite.droits_donation import (
    _LIENS_LIGNE_DIRECTE,
    LIENS,
    abattement_du_lien,
    ajouter_aux_tranches,
    calculer_donation,
    tranches_occupees,
)
from calculateurs_charlie.texte.formats_fr import annees_revolues

DELAI_RAPPEL_ANS = 15  # art. 784
# L'abattement en ligne directe vaut 100 000 EUR depuis le 17 août 2012 (loi n° 2012-958,
# art. 5) : avant, les droits d'un acte ne se recalculent pas avec les tables d'aujourd'hui.
DEBUT_TABLES = date(2012, 8, 17)

# L'ABATTEMENT EN LIGNE DIRECTE AVANT LE 17 AOÛT 2012 (art. 779 I, versions successives) : (date
# d'effet, montant). 300 000 F jusqu'en 2001 (45 735 EUR), 46 000 EUR en 2002 et 2003
# (BOI-ENR-DMTG-10-50-50, § 280 et 310, exemples de 1999 et 2003), 50 000 EUR depuis le 1er
# janvier 2004, 150 000 EUR depuis le 22 août 2007 (loi n° 2007-1223, art. 8) indexés chaque 1er
# janvier sur la première tranche de l'impôt sur le revenu (5 614 EUR en 2007 ; 5 687, 5 852, 5
# 875 et 5 963 EUR de 2008 à 2011, d'où 151 950, 156 359, 156 974 et 159 325 EUR), gelés à 159
# 325 EUR jusqu'au 16 août 2012 (loi n° 2012-958, art. 5 : BOFiP ACTU-2012-00003). Les autres
# liens : seulement depuis 2011, où leurs abattements valaient déjà ceux d'aujourd'hui (gel de
# la loi n° 2011-900) ; avant, ils ne s'inventent pas et la donation reste hors du calcul, dite
# à l'écran.
_ABATTEMENT_ENFANT_AVANT_2012: tuple[tuple[date, float], ...] = (
    (date(1992, 1, 1), 45_735.0),
    (date(2002, 1, 1), 46_000.0),
    (date(2004, 1, 1), 50_000.0),
    (date(2007, 8, 22), 150_000.0),
    (date(2008, 1, 1), 151_950.0),
    (date(2009, 1, 1), 156_359.0),
    (date(2010, 1, 1), 156_974.0),
    (date(2011, 1, 1), 159_325.0),
)
_GEL_DES_ABATTEMENTS = date(2011, 1, 1)
# Le barème de l'art. 669 d'aujourd'hui vaut pour les actes depuis le 1er janvier 2004 (loi
# n° 2003-1311) : la nue-propriété d'un acte plus ancien ne se chiffre pas avec lui.
_BAREME_669_DEPUIS = date(2004, 1, 1)
_RAPPEL_ANCIEN_ANS = 10


def abattement_a_la_date(lien: str | None, d: date | None) -> float | None:
    """L'abattement personnel en vigueur à la date d'un acte, ou None quand la table de
    cette date n'est pas écrite ici (jamais extrapolé)."""
    if lien is None or d is None:
        return None
    if d >= DEBUT_TABLES or (lien != "enfant" and d >= _GEL_DES_ABATTEMENTS):
        return abattement_du_lien(lien)
    if lien != "enfant":
        return None
    montant = None
    for debut, valeur in _ABATTEMENT_ENFANT_AVANT_2012:
        if d >= debut:
            montant = valeur
    return montant


NATURES = {
    "don_manuel": "Don manuel",
    "donation_simple": "Donation simple",
    "donation_partage": "Donation-partage",
    "present_d_usage": "Présent d'usage",
}


@dataclass(frozen=True)
class DonationChiffree:
    """UNE donation à UN donataire, telle que le fisc la voit."""

    donateur: str  # personne_1 | personne_2
    donataire: str  # le prénom (et le nom) imprimé
    lien: str | None
    date: date | None
    nature: str | None
    reserve_usufruit: bool
    hors_part: bool
    bien: str | None
    # Valeur en pleine propriété reçue (la moitié d'une donation conjointe).
    valeur: float | None
    nue_propriete_pct: float | None
    valeur_fiscale: float | None
    abattement: float | None
    part_taxable: float | None
    droits: float | None  # calculés aux tables, ou ceux de l'acte
    droits_payes: float | None  # ceux que l'acte ou le donateur indiquent (la moitié d'un acte conjoint)
    taux_moyen_pct: float | None
    # Le lendemain du quinzième anniversaire de l'acte : l'abattement consommé revient.
    reconstitution: date | None
    rappelee: bool  # moins de quinze ans au jour du calcul
    rapportable: bool  # en avancement de part, rapportée à la succession
    a_preciser: str = ""  # le fait qui manque pour chiffrer
    # LA VALEUR AU JOUR DE L'ACTE : « historique » quand elle se lit à l'historique du bien donné
    # (`valeurs_datees`), « saisie » sinon.
    origine_valeur: str = "saisie"
    note: str = ""
    # CE QUE SA BASE TAXÉE OCCUPE DE CHAQUE TRANCHE DU BARÈME, par rang, en ligne directe ; None
    # hors ligne directe, ou quand le barème de sa date n'est pas écrit (un acte d'avant 2002
    # qui a taxé une base).
    tranches_occupees: tuple[float, ...] | None = None
    # LE RANG DE LA LIGNE DANS `situation_familiale.donations[]` : le chiffrage trie par date et
    # dédouble un acte conjoint ; ce rang permet de retrouver la ligne d'origine.
    index_fiche: int | None = None


def _date(v) -> date | None:
    try:
        return date.fromisoformat(str(v)[:10]) if v else None
    except ValueError:
        return None


def _lendemain_des_quinze_ans(d: date) -> date:
    try:
        anniversaire = d.replace(year=d.year + DELAI_RAPPEL_ANS)
    except ValueError:  # un 29 février
        anniversaire = date(d.year + DELAI_RAPPEL_ANS, 3, 1)
    return date.fromordinal(anniversaire.toordinal() + 1)


def _lire(d, cle):
    return d.get(cle) if isinstance(d, dict) else getattr(d, cle, None)


def chiffrer_donations(
    donations,
    *,
    naissances: dict[str, date | None],
    noms: dict[str, str | None] | None = None,
    jour: date,
    valeur_du_bien=None,
) -> list[DonationChiffree]:
    """Chaque donation, chiffrée dans l'ordre des dates, donateur par donateur et donataire par
    donataire (le rappel de l'art. 784 se suit entre les mêmes personnes).

    `donations` : les `DonationConsentie` de la fiche (ou des dicts de même forme). `naissances` :
    {"personne_1": date, "personne_2": date} (l'âge du donateur au jour d'une donation avec
    réserve d'usufruit). Une donation conjointe (« commun ») compte pour moitié chez chacun des
    deux donateurs.

    La valeur du bien au jour de l'acte, quand elle est connue, prime sur la valeur saisie : la
    part du donataire (`part_du_bien_pct`, sinon une part égale entre les donataires de l'acte) en
    fait sa valeur ; inconnue, la valeur saisie reste, et la note le dit.
    """
    donataires_par_acte: dict[tuple, int] = {}
    for don in donations or []:
        if _lire(don, "statut") != "a_confirmer":
            cle_acte = (_lire(don, "date"), _lire(don, "nature"), _lire(don, "bien"), _lire(don, "donateur"))
            donataires_par_acte[cle_acte] = donataires_par_acte.get(cle_acte, 0) + 1
    lignes: list[tuple] = []
    origines: dict[int, tuple[str, str]] = {}
    rang = {id(don): i for i, don in enumerate(donations or [])}
    for don in donations or []:
        if _lire(don, "statut") == "a_confirmer":
            continue
        donateur = _lire(don, "donateur")
        valeur = _lire(don, "valeur")
        if valeur_du_bien is not None and _lire(don, "bien") and _date(_lire(don, "date")):
            entier = valeur_du_bien(don, _date(_lire(don, "date")))
            if entier is None:
                origines[id(don)] = (
                    "saisie",
                    "Valeur du bien au jour de l'acte inconnue : la valeur déclarée de la donation est retenue.",
                )
            elif entier is not False:
                part_pct = _lire(don, "part_du_bien_pct")
                cle_acte = (_lire(don, "date"), _lire(don, "nature"), _lire(don, "bien"), donateur)
                fraction = float(part_pct) / 100.0 if part_pct else 1.0 / max(1, donataires_par_acte.get(cle_acte, 1))
                valeur = round(float(entier) * fraction, 2)
                origines[id(don)] = ("historique", "")
        donateurs = ("personne_1", "personne_2") if donateur == "commun" else (donateur,)
        part = 0.5 if donateur == "commun" else 1.0
        nom = " ".join(x for x in (_lire(don, "prenom"), (_lire(don, "nom") or "").upper() or None) if x)
        for qui in donateurs:
            lignes.append((qui, nom or "Donataire", don, None if valeur is None else float(valeur) * part))
    origine_de = lambda don: origines.get(id(don), ("saisie", ""))  # noqa: E731
    lignes.sort(key=lambda t: (_date(_lire(t[2], "date")) or date.min))

    sortie: list[DonationChiffree] = []
    # (donateur, donataire) -> [(date, abattement consommé, base taxée, chiffré)] des actes
    # passés ; « chiffré » faux : un acte d'avant le 17/08/2012 dont l'abattement utilisé ne
    # se lit pas aux tables, il rend inconnus les droits des actes qui le rappellent.
    historique: dict[tuple[str, str], list[tuple[date, float, float, bool, tuple[float, ...] | None]]] = {}
    for qui, donataire, don, valeur in lignes:
        d = _date(_lire(don, "date"))
        nature = _lire(don, "nature")
        lien = _lire(don, "lien") if _lire(don, "lien") in LIENS else None
        reserve = bool(_lire(don, "reserve_usufruit"))
        hors_part = bool(_lire(don, "hors_part"))
        droits_payes = _lire(don, "droits_payes")
        if droits_payes is not None and _lire(don, "donateur") == "commun":
            droits_payes = float(droits_payes) / 2.0
        rappelee = d is not None and _lendemain_des_quinze_ans(d) > jour
        reconstitution = _lendemain_des_quinze_ans(d) if d is not None else None
        rapportable = nature in ("don_manuel", "donation_simple") and not hors_part
        manque = []
        np_pct = None
        valeur_fiscale = valeur
        if reserve and d is not None and d < _BAREME_669_DEPUIS:
            # AVANT 2004, LE BARÈME DE L'ARTICLE 762 ANCIEN : celui de l'art. 669 ne vaut que
            # depuis le 1er janvier 2004 (loi n° 2003-1311, art. 19) ; l'ancien n'est pas écrit
            # ici, la valeur fiscale ne se devine pas.
            manque.append("valeur fiscale de la nue-propriété au barème d'avant 2004 (article 762 ancien du CGI)")
            valeur_fiscale = None
        elif reserve:
            naissance = naissances.get(qui) if qui else None
            age = annees_revolues(naissance, d) if naissance and d else None
            np_pct = part_nue_propriete_pct(age)
            if np_pct is None:
                manque.append("date de naissance du donateur")
                valeur_fiscale = None
            elif valeur is not None:
                valeur_fiscale = valeur * np_pct / 100.0
        if valeur is None:
            manque.append("valeur de la donation")
        if d is None:
            manque.append("date de la donation")
        if lien is None:
            manque.append("lien du donataire")

        cle = (qui or "", donataire)
        anterieures = [
            (dd, ab, base, chiffre, occ) for dd, ab, base, chiffre, occ in historique.get(cle, [])
            if d is not None and _lendemain_des_quinze_ans(dd) > d
        ]
        conso = sum(ab for _, ab, _, _, _ in anterieures)
        base_ant = sum(base for _, _, base, _, _ in anterieures)
        inconnues = [dd for dd, _, _, chiffre, _ in anterieures if not chiffre]
        # Les tranches que les actes rappelés occupent, rang par rang (ligne directe).
        directe = lien in _LIENS_LIGNE_DIRECTE
        occ_ant: tuple[float, ...] = ()
        for *_, occ in anterieures:
            if occ:
                occ_ant = tuple(
                    (occ_ant[i] if i < len(occ_ant) else 0.0) + (occ[i] if i < len(occ) else 0.0)
                    for i in range(max(len(occ_ant), len(occ)))
                )
        abattement = part_taxable = droits = taux = None
        occupees: tuple[float, ...] | None = None
        chiffre = True
        if nature == "present_d_usage":
            abattement = part_taxable = droits = 0.0
        elif valeur_fiscale is not None and lien is not None and d is not None and d >= DEBUT_TABLES:
            if inconnues:
                # Un acte ancien rappelé dont l'abattement utilisé ne se lit pas : les droits de
                # celui-ci ne se devinent pas.
                manque.append(
                    "abattement utilisé par la donation du " + ", du ".join(x.strftime("%d/%m/%Y") for x in inconnues)
                )
                chiffre = False
            else:
                r = calculer_donation(
                    montant=valeur_fiscale,
                    lien=lien,
                    abattement_consomme=min(conso, abattement_du_lien(lien) or 0.0),
                    base_taxable_anterieure=base_ant,
                    tranches_occupees_anterieures=occ_ant if directe and anterieures else None,
                )
                if r is not None:
                    abattement, part_taxable, droits = r.abattement_applique, r.base_taxable, r.droits
                    taux = round(droits / valeur_fiscale * 100.0, 2) if valeur_fiscale else None
                    if directe:
                        # SA propre occupation : ce qu'il prend de libre après les actes rappelés.
                        apres = ajouter_aux_tranches(occ_ant, part_taxable)
                        occupees = tuple(x - (occ_ant[i] if i < len(occ_ant) else 0.0) for i, x in enumerate(apres))
        elif d is not None and lien is not None:
            # UN ACTE D'AVANT LE 17 AOÛT 2012 : ses droits ne se recalculent pas, mais
            # l'abattement qu'il a utilisé à la table de sa date et la base qu'il a taxée
            # entrent au rappel des actes suivants.
            alors = abattement_a_la_date(lien, d)
            rappel_ancien = [
                dd for dd, *_ in historique.get(cle, [])
                if (d - dd).days < _RAPPEL_ANCIEN_ANS * 365.25
            ]
            if valeur_fiscale is not None and alors is not None and not rappel_ancien:
                abattement = min(valeur_fiscale, alors)
                part_taxable = round(valeur_fiscale - abattement, 2)
                # Rien de taxé, rien de dû : le barème commence au premier euro.
                if part_taxable == 0 and droits_payes is None:
                    droits = 0.0
                # Les tranches de SON barème : non écrites, l'acte reste affiché mais les droits
                # des actes qui le rappellent ne se devinent pas.
                occupees = tranches_occupees(part_taxable, lien, d)
                if directe and occupees is None:
                    chiffre = False
            else:
                chiffre = False
            if droits_payes is not None:
                droits = float(droits_payes)
        elif droits_payes is not None:
            droits = float(droits_payes)
        if d is not None and nature != "present_d_usage" and (abattement is not None or not chiffre):
            historique.setdefault(cle, []).append((d, abattement or 0.0, part_taxable or 0.0, chiffre, occupees))
        sortie.append(
            DonationChiffree(
                donateur=qui or "",
                donataire=donataire,
                lien=lien,
                date=d,
                nature=nature,
                reserve_usufruit=reserve,
                hors_part=hors_part,
                bien=_lire(don, "bien"),
                valeur=valeur,
                nue_propriete_pct=np_pct,
                valeur_fiscale=None if valeur_fiscale is None else round(valeur_fiscale, 2),
                abattement=abattement,
                part_taxable=part_taxable,
                droits=droits,
                droits_payes=None if droits_payes is None else float(droits_payes),
                taux_moyen_pct=taux,
                reconstitution=reconstitution if nature != "present_d_usage" else None,
                rappelee=rappelee and nature != "present_d_usage",
                rapportable=rapportable,
                a_preciser=", ".join(manque),
                origine_valeur=origine_de(don)[0],
                note=origine_de(don)[1],
                tranches_occupees=occupees,
                index_fiche=rang.get(id(don)),
            )
        )
    return sortie


def donations_aux_enfants(
    chiffrees: list[DonationChiffree], donateur: str, enfants: list[str]
) -> tuple[float, float, int]:
    """Ce que le diagnostic succession sait porter des donations d'un donateur à ses
    enfants (`diagnostic_succession.Membre`) : (donation reçue par CHACUN des enfants,
    donation reçue en plus par certains, nombre de ces enfants). Seules les donations de
    moins de quinze ans (rappel fiscal) et à un enfant comptent, pour leur valeur fiscale.

    `enfants` : les prénoms (et noms) des enfants, tels que `chiffrer_donations` les écrit.
    Quand les montants diffèrent sur plus de deux niveaux, le niveau le plus élevé fait le
    « en plus » (approximation dite par l'appelant)."""
    par_enfant = _rappele_par_enfant(chiffrees, donateur, enfants)
    if not par_enfant or not any(par_enfant.values()):
        return 0.0, 0.0, 0
    montants = sorted(par_enfant.values())
    plancher, plafond = montants[0], montants[-1]
    if plafond - plancher < 0.5:
        return plancher, 0.0, 0
    gratifies = sum(1 for v in montants if v - plancher >= 0.5 and abs(v - plafond) < 0.5)
    return plancher, plafond - plancher, gratifies


def _rappele_par_enfant(chiffrees: list[DonationChiffree], donateur: str, enfants: list[str]) -> dict[str, float]:
    """{enfant: valeur fiscale des donations de moins de quinze ans du donateur}."""
    par_enfant: dict[str, float] = {e: 0.0 for e in enfants}
    for c in chiffrees:
        if c.donateur != donateur or c.lien != "enfant" or not c.rappelee or c.valeur_fiscale is None:
            continue
        cle = next((e for e in enfants if e and _meme_personne(e, c.donataire)), c.donataire)
        par_enfant[cle] = par_enfant.get(cle, 0.0) + c.valeur_fiscale
    return par_enfant


@dataclass(frozen=True)
class RecuParEnfant:
    """CE QU'UN ENFANT A REÇU D'UN DONATEUR, EN DEUX MONTANTS QUI NE SE CONFONDENT PAS.

    - le RAPPORT CIVIL (art. 843 et 860-1 du Code civil) : les donations en avancement de
      part, sans délai, pour leur valeur en pleine propriété (au décès du donateur l'usufruit
      réservé rejoint la nue-propriété) ; ni la donation hors part (sauf réduction, hors du
      calcul), ni la donation-partage (art. 1078), ni le présent d'usage ;
    - le RAPPEL FISCAL (art. 784 du CGI) : les donations de moins de quinze ans au jour du
      calcul, par l'abattement qu'elles ont utilisé (borné à celui du jour) et la base
      qu'elles ont taxée."""

    enfant: str
    recue: float  # la valeur de toutes ses donations du donateur, en pleine propriété
    rapportee: float
    abattement_consomme: float
    base_taxee: float
    # Ce que ses donations rappelées occupent de chaque tranche du barème, par rang.
    tranches_occupees: tuple[float, ...] = ()
    # Les donations de moins de quinze ans hors du rappel faute d'être chiffrées : (acte lisible,
    # motif exact).
    hors_rappel: tuple[tuple[str, str], ...] = ()
    # LES DROITS DE DONATION ACQUITTÉS sur toutes ses donations du donateur : ceux des tables ou
    # de l'acte (`DonationChiffree.droits`) ; None quand un acte n'en dit rien et ne se
    # recalcule pas.
    droits_payes: float | None = 0.0


def recu_par_enfant(chiffrees: list[DonationChiffree], donateur: str, enfants: list[str]) -> dict[str, RecuParEnfant]:
    """{enfant: ce qu'il a reçu du donateur}, pour les seuls enfants qui ont reçu quelque
    chose. `enfants` : les prénoms de la fiche ; un donataire « enfant » qui n'y est pas
    garde son nom."""
    cumul: dict[str, list] = {}
    for c in chiffrees:
        if c.donateur != donateur or c.lien != "enfant" or c.nature == "present_d_usage":
            continue
        cle = next((e for e in enfants if e and _meme_personne(e, c.donataire)), c.donataire)
        x = cumul.setdefault(cle, [0.0, 0.0, 0.0, 0.0, [], (), 0.0])
        x[0] += c.valeur or 0.0
        x[6] = None if x[6] is None or c.droits is None else x[6] + c.droits
        if c.rapportable and c.valeur is not None:
            x[1] += c.valeur
        if c.rappelee:
            if c.abattement is not None and c.part_taxable is not None and c.tranches_occupees is not None:
                x[2] += c.abattement
                x[3] += c.part_taxable
                o = c.tranches_occupees
                x[5] = tuple(
                    (x[5][i] if i < len(x[5]) else 0.0) + (o[i] if i < len(o) else 0.0)
                    for i in range(max(len(x[5]), len(o)))
                )
            else:
                x[4].append((_acte_lisible(c), _motif_hors_rappel(c)))
    plein = abattement_du_lien("enfant") or 0.0
    return {
        e: RecuParEnfant(
            enfant=e,
            recue=round(recue, 2),
            rapportee=round(rapportee, 2),
            abattement_consomme=round(min(plein, abatt), 2),
            base_taxee=round(base, 2),
            tranches_occupees=occ,
            hors_rappel=tuple(hors),
            droits_payes=None if droits is None else round(droits, 2),
        )
        for e, (recue, rapportee, abatt, base, hors, occ, droits) in cumul.items()
        if recue or abatt or base or hors
    }


def _acte_lisible(c: DonationChiffree) -> str:
    nature = (NATURES.get(c.nature or "") or "Donation").lower()
    return " ".join(
        x for x in (
            "la " + nature if not nature.startswith("don ") else "le " + nature,
            "avec réserve d'usufruit" if c.reserve_usufruit else None,
            f"du {c.date:%d/%m/%Y}" if c.date else None,
            f"à {c.donataire}",
        ) if x
    )


def _motif_hors_rappel(c: DonationChiffree) -> str:
    """Pourquoi une donation de moins de quinze ans n'a pas de valeur au rappel."""
    if c.reserve_usufruit and c.date is not None and c.date < _BAREME_669_DEPUIS:
        return "sa valeur fiscale relève du barème en vigueur au jour de l'acte (article 762 ancien du CGI)"
    if c.reserve_usufruit and c.nue_propriete_pct is None:
        return "sa valeur fiscale dépend de l'âge du donateur au jour de l'acte (article 669 du CGI)"
    if c.abattement is not None and c.tranches_occupees is None:
        return "le barème en vigueur à sa date n'est pas repris dans ce calcul"
    if c.valeur is None:
        return "sa valeur n'est pas renseignée"
    if c.date is not None and c.date < DEBUT_TABLES:
        return "l'abattement qu'elle a utilisé relève des règles d'avant le 17 août 2012"
    return "ses droits dépendent d'une donation antérieure d'avant le 17 août 2012"


def ecarts_du_formulaire(chiffrees: list[DonationChiffree], donateur: str, enfants: list[str]) -> list[str]:
    """Les enfants pour lesquels le formulaire du calculateur (un montant commun, un montant en plus
    pour certains, `donations_aux_enfants`) ne rend pas ce que dit le détail (`recu_par_enfant`) :
    un troisième niveau de donations, une donation hors part, une donation-partage inégale, une
    donation rapportable de plus de quinze ans, un acte d'avant 2012.
    """
    detail = recu_par_enfant(chiffrees, donateur, enfants)
    par_enfant, en_plus, gratifies = donations_aux_enfants(chiffrees, donateur, enfants)
    hauts = set(enfants_gratifies(chiffrees, donateur, enfants)) if gratifies else set()
    tous = list(dict.fromkeys([e for e in enfants if e] + list(detail)))
    plein = abattement_du_lien("enfant") or 0.0
    vide = lambda e: RecuParEnfant(e, 0.0, 0.0, 0.0, 0.0)  # noqa: E731
    lignes = []
    for e in tous:
        v = par_enfant + (en_plus if e in hauts else 0.0)
        d = detail.get(e) or vide(e)
        rappel_faux = (
            abs(min(plein, v) - d.abattement_consomme) >= 0.5
            or abs(max(0.0, v - plein) - d.base_taxee) >= 0.5
            or bool(d.hors_rappel)
        )
        # Le rapport ne dépend que des écarts entre enfants : un décalage commun à tous
        # (une donation-partage égale, comptée au formulaire) ne change rien au partage.
        lignes.append((e, round(d.rapportee - v, 2), rappel_faux))
    decalages = [x for _, x, _ in lignes]
    # Le décalage le plus fréquent est le commun ; à égalité, l'absence de décalage.
    courant = max(set(decalages), key=lambda x: (decalages.count(x), abs(x) < 0.5)) if decalages else 0.0
    return [e for e, x, faux in lignes if faux or abs(x - courant) >= 0.5]


def enfants_gratifies(chiffrees: list[DonationChiffree], donateur: str, enfants: list[str]) -> list[str]:
    """Les enfants qui ont reçu du donateur le « en plus » de `donations_aux_enfants`."""
    par_enfant = _rappele_par_enfant(chiffrees, donateur, enfants)
    if not par_enfant:
        return []
    plancher, plafond = min(par_enfant.values()), max(par_enfant.values())
    if plafond - plancher < 0.5:
        return []
    return [e for e, v in par_enfant.items() if abs(v - plafond) < 0.5]


def _meme_personne(a: str, b: str) -> bool:
    from calculateurs_charlie.texte.normalisation import sans_diacritiques

    pa = sans_diacritiques(a or "").lower().lower().split()
    pb = sans_diacritiques(b or "").lower().lower().split()
    return bool(pa and pb and pa[0] == pb[0])
