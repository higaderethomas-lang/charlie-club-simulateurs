"""Les donations déjà consenties : rappel fiscal (art. 784 et 779 I du CGI ; BOI-ENR-DMTG-10-50-50)
et rapport civil (art. 843 du Code civil), enfant par enfant.
"""

from datetime import date
from calculateurs_charlie.fiscalite.diagnostic_succession import DonationRecue, Foyer, Membre, diagnostiquer
from calculateurs_charlie.fiscalite.donations_consenties import (
    abattement_a_la_date,
    chiffrer_donations,
    recu_par_enfant,
)
from calculateurs_charlie.schemas.fiche_client import FicheClient

JOUR = date(2026, 10, 17)
NAISSANCES = {"personne_1": date(1950, 1, 1)}


def _don(prenom, valeur, le="2020-06-01", **en_plus):
    return {"donateur": "personne_1", "prenom": prenom, "lien": "enfant", "date": le,
            "nature": "donation_simple", "valeur": valeur, **en_plus}


def _recues(dons, enfants, jour=JOUR):
    ch = chiffrer_donations(dons, naissances=NAISSANCES, jour=jour)
    return tuple(
        DonationRecue(prenom=e, recue=r.recue, rapportee=r.rapportee,
                      abattement_consomme=r.abattement_consomme, base_taxee=r.base_taxee,
                      tranches_occupees=r.tranches_occupees)
        for e, r in recu_par_enfant(ch, "personne_1", enfants).items()
    )


def _seul(dons, enfants, actif=400_000):
    client = Membre(propres=actif, donations_recues=_recues(dons, enfants))
    return diagnostiquer(Foyer(statut="seul", client=client, enfants_communs=len(enfants), frais_funeraires=False))


def _par_prenom(r):
    sortie = {}
    for ligne in r.principal.premier.lignes:
        for p in ligne.prenoms or (None,):
            sortie[p] = (ligne.recu, ligne.droits_succession)
    return sortie


def test_la_base_taxee_par_l_acte_ancien_occupe_les_tranches_basses():
    """BOI-ENR-DMTG-10-50-50, § 290 : la donation la plus ancienne occupe les tranches basses du
    barème.
    """
    ch = chiffrer_donations([_don("Warren", 200_000, "2008-03-01"), _don("Warren", 100_000)],
                            naissances=NAISSANCES, jour=JOUR)
    assert (ch[0].abattement, ch[0].part_taxable, ch[0].droits) == (151_950, 48_050, None)
    assert (ch[1].abattement, ch[1].droits) == (0.0, 19_916)


def test_la_table_d_avant_2012_ne_s_invente_pas():
    assert [abattement_a_la_date("enfant", date(a, 6, 1)) for a in (2001, 2003, 2005, 2008, 2009, 2010, 2011)] == [
        45_735, 46_000, 50_000, 151_950, 156_359, 156_974, 159_325,
    ]
    assert abattement_a_la_date("enfant", date(2007, 9, 1)) == 150_000
    assert abattement_a_la_date("enfant", date(2012, 8, 17)) == 100_000
    assert abattement_a_la_date("petit_enfant", date(2009, 6, 1)) is None
    assert abattement_a_la_date("petit_enfant", date(2011, 6, 1)) == 31_865
    dons = [dict(_don("Warren", 50_000, "2009-06-01"), lien="petit_enfant"), dict(_don("Warren", 50_000), lien="petit_enfant")]
    recent = chiffrer_donations(dons, naissances=NAISSANCES, jour=JOUR)[1]
    assert recent.droits is None and "abattement utilisé par la donation du 01/06/2009" in recent.a_preciser


def test_une_donation_hors_part_est_rappelee_mais_pas_rapportee():
    r = _seul([_don("Warren", 100_000, hors_part=True)], ["Warren", "Charlie"])
    assert _par_prenom(r) == {"Warren": (200_000, 38_194), None: (200_000, 18_194)}


def test_trois_niveaux_de_donations_le_niveau_intermediaire_reste():
    r = _seul([_don("Warren", 100_000), _don("Benjamin", 50_000)], ["Warren", "Benjamin", "Charlie"])
    assert _par_prenom(r) == {
        "Warren": (83_333, 14_861), "Benjamin": (133_333, 14_861), None: (183_333, 14_861),
    }
    lignes = r.principal.premier.lignes
    assert sum(l.recu * l.nombre for l in lignes) == 400_000 - 1


def test_une_donation_rapportable_de_2005_est_rapportee_sans_etre_rappelee():
    r = _seul([_don("Warren", 200_000, "2005-06-01")], ["Warren", "Charlie"])
    assert _par_prenom(r) == {"Warren": (100_000, 0.0), None: (300_000, 38_194)}


def test_la_donation_envisagee_tient_compte_de_l_abattement_de_chacun():
    client = Membre(propres=400_000, donations_recues=_recues([_don("Warren", 100_000, hors_part=True)], ["Warren", "Charlie"]))
    r = diagnostiquer(Foyer(statut="seul", client=client, enfants_communs=2, frais_funeraires=False),
                      donation_par_enfant=50_000)
    assert sorted((d.donataires, d.droits_par_donataire) for d in r.donations) == [(1, 0.0), (1, 8_194)]


def _c(v):
    return {"valeur": v, "statut": "valide"}


def _fiche(donations, naissance="1950-01-01"):
    return FicheClient.model_validate({
        "personne_1": {"prenoms": _c("Hetty"), "date_naissance": _c(naissance)},
        "situation_familiale": {
            "situation_matrimoniale": _c("Veuve"), "nombre_enfants": _c(3),
            "enfants": [{"prenom": p} for p in ("Warren", "Benjamin", "Charlie")],
            "donations": donations,
        },
        "patrimoine_financier": [{"type": "livret", "valeur": 400_000, "titulaire": "personne_1", "statut": "valide"}],
    })


def test_une_donation_qui_depasse_la_part_ne_fait_jamais_un_recu_negatif():
    r = _seul([_don("Warren", 300_000)], ["Warren", "Benjamin", "Charlie"])
    assert _par_prenom(r) == {"Warren": (0.0, 0.0), None: (200_000, 18_194)}
    warren = next(l for l in r.principal.premier.lignes if l.prenoms == ("Warren",))
    assert warren.hors_partage and warren.net == 0
    assert any(h.startswith("Warren a déjà reçu, en avancement de part, plus que sa part") and "924" in h
               for h in r.hypotheses)


def test_l_exemple_du_bofip_les_tranches_du_bareme_de_2003():
    """BOI-ENR-DMTG-10-50-50, § 310 : 130 000 EUR donnés au fils A le 14/06/2003 (abattement de 46
    000, 84 000 taxés aux tranches de 2003) ; décès le 15/03/2015, actif net 430 000 EUR, deux
    fils. A : 150 000 EUR, 54 000 d'abattement, 96 000 taxés, 19 094 EUR ; B : 280 000, 34 194
    EUR.
    """
    jour = date(2015, 3, 15)
    dons = [_don("Warren", 130_000, "2003-06-14")]
    ch = chiffrer_donations(dons, naissances=NAISSANCES, jour=jour)
    assert (ch[0].abattement, ch[0].part_taxable) == (46_000, 84_000)
    assert ch[0].tranches_occupees == (7_600, 3_800, 3_600, 69_000, 0.0, 0.0, 0.0)
    client = Membre(propres=430_000, donations_recues=_recues(dons, ["Warren", "Charlie"], jour=jour))
    r = diagnostiquer(Foyer(statut="seul", client=client, enfants_communs=2, frais_funeraires=False))
    assert _par_prenom(r) == {"Warren": (150_000, 19_094), None: (280_000, 34_194)}


def test_les_tranches_d_un_bareme_non_ecrit_ne_se_devinent_pas():
    from calculateurs_charlie.fiscalite.droits_donation import tranches_occupees

    assert tranches_occupees(0.0, "enfant", date(1999, 6, 10)) == ()
    assert tranches_occupees(10_000, "enfant", date(1999, 6, 10)) is None
    assert tranches_occupees(600_000, "enfant", date(2009, 6, 1)) is None
    assert tranches_occupees(100_000, "enfant", date(2009, 6, 1))[:3] == (7_922, 3_961, 3_753)
    dons = [_don("Warren", 100_000, "1999-06-10"), _don("Warren", 100_000, "2013-06-01")]
    recent = chiffrer_donations(dons, naissances=NAISSANCES, jour=JOUR)[1]
    assert recent.droits is None and "01/06/1999" not in recent.a_preciser
    assert "10/06/1999" in recent.a_preciser


def test_une_reserve_d_usufruit_d_avant_2004_n_a_pas_de_valeur_fiscale_devinee():
    """Le barème de l'art. 669 ne vaut que depuis le 1er janvier 2004 (loi n° 2003-1311) :
    l'acte de 2000 n'est pas évalué avec lui (avant : nue-propriété à 40 % pour un donateur de 50 ans)."""
    (c,) = chiffrer_donations([_don("Warren", 300_000, "2000-06-01", reserve_usufruit=True)],
                              naissances=NAISSANCES, jour=JOUR)
    assert (c.nue_propriete_pct, c.valeur_fiscale) == (None, None)
    assert "article 762 ancien" in c.a_preciser


def test_les_droits_de_donation_payes_se_reprennent_de_la_fiche():
    from calculateurs_charlie.boite_a_outils.preremplissage_succession import donations_recues_de_la_fiche
    from calculateurs_charlie.fiscalite.donations_consenties import recu_par_enfant
    from calculateurs_charlie.boite_a_outils.preremplissage_succession import donations_de_la_fiche

    fiche = _fiche([_don("Warren", 150_000)])
    recues, _ = donations_recues_de_la_fiche(fiche, JOUR, couple=False)
    attendu = recu_par_enfant(donations_de_la_fiche(fiche, JOUR), "personne_1", ["Warren", "Benjamin", "Charlie"])
    warren = next(r for r in recues["client"] if r.prenom == "Warren")
    assert attendu["Warren"].droits_payes and warren.droits_payes == attendu["Warren"].droits_payes


def test_un_acte_conjoint_depuis_2012_garde_le_calcul_et_partage_la_saisie():
    dons = [{**_don("Warren", 150_000, "2022-05-10", nature="don_manuel"), "donateur": "commun", "droits_payes": 2_194}]
    ch = chiffrer_donations(dons, naissances={**NAISSANCES, "personne_2": date(1952, 1, 1)}, jour=JOUR)
    assert [(c.donateur, c.valeur, c.droits, c.droits_payes) for c in ch] == [
        ("personne_1", 75_000, 0.0, 1_097.0), ("personne_2", 75_000, 0.0, 1_097.0)]


def test_un_acte_conjoint_d_avant_2012_n_imprime_pas_ses_droits_deux_fois():
    dons = [{**_don("Warren", 400_000, "2005-03-01"), "donateur": "commun", "droits_payes": 18_000}]
    ch = chiffrer_donations(dons, naissances={**NAISSANCES, "personne_2": date(1952, 1, 1)}, jour=JOUR)
    assert sum(c.droits for c in ch) == 18_000
