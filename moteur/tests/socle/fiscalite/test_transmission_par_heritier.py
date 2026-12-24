"""La transmission par héritier. Les droits déjà payés sur les donations rappelées ne s'imputent pas
sur les droits de succession (art. 784 du CGI ; BOI-ENR-DMTG-10-50-50, § 70, 100 et 290).
"""

from dataclasses import replace
from datetime import date

from calculateurs_charlie.fiscalite.diagnostic_succession import (
    DetteEntreEpoux,
    DonationRecue,
    Foyer,
    Membre,
    diagnostiquer,
)
from calculateurs_charlie.fiscalite.donations_consenties import chiffrer_donations, recu_par_enfant
from calculateurs_charlie.fiscalite.droits_donation import droits_sur_tranches_libres

JOUR = date(2026, 10, 21)


def _profil_3() -> Foyer:
    client = Membre(
        age=74, propres=7_450_000, av_avant_70=779_933, av_apres_70=300_000,
        donations_par_enfant=180_000, donation_en_plus=100_000, enfants_gratifies=1,
    )
    return Foyer(statut="seul", client=client, enfants_communs=3, clause_av="enfants", frais_funeraires=False)


def _enfants(deces):
    gratifie = next(l for l in deces.lignes if l.qualite == "enfant_commun" and "rapportés" in l.droit)
    autres = next(l for l in deces.lignes if l.qualite == "enfant_commun" and "rapportés" not in l.droit)
    return gratifie, autres


def test_les_droits_de_succession_restent_ceux_de_reference():
    gratifie, autres = _enfants(diagnostiquer(_profil_3()).principal.premier)
    assert (gratifie.droits_succession, autres.droits_succession) == (937_125, 957_125)


def test_par_les_tranches_ou_par_imputation_le_meme_chiffre():
    gratifie, _ = _enfants(diagnostiquer(_profil_3()).principal.premier)
    part = 2_416_667 + 89_833
    brut = droits_sur_tranches_libres(180_000 + part, ())
    deja = droits_sur_tranches_libres(180_000, ())
    assert abs((brut - deja) - gratifie.droits_succession) <= 1


def test_chaque_enfant_porte_ses_donations_et_les_droits_qu_il_en_a_payes():
    gratifie, autres = _enfants(diagnostiquer(_profil_3()).principal.premier)
    assert (gratifie.donations_recues, gratifie.droits_donations) == (280_000, 34_194)
    assert (autres.donations_recues, autres.droits_donations) == (180_000, 14_194)


def test_le_detail_enfant_par_enfant_porte_les_droits_de_l_acte():
    dons = [{"donateur": "personne_1", "prenom": "Warren", "lien": "enfant", "date": "2020-06-01",
             "nature": "donation_simple", "valeur": 150_000}]
    ch = chiffrer_donations(dons, naissances={"personne_1": date(1950, 1, 1)}, jour=JOUR)
    r = recu_par_enfant(ch, "personne_1", ["Warren", "Charlie"])["Warren"]
    assert r.droits_payes == 8_194
    recues = (DonationRecue(prenom="Warren", recue=r.recue, rapportee=r.rapportee,
                            abattement_consomme=r.abattement_consomme, base_taxee=r.base_taxee,
                            tranches_occupees=r.tranches_occupees, droits_payes=r.droits_payes),)
    d = diagnostiquer(Foyer(statut="seul", client=Membre(propres=400_000, donations_recues=recues),
                            enfants_communs=2, frais_funeraires=False)).principal.premier
    warren = next(l for l in d.lignes if l.prenoms == ("Warren",))
    charlie = next(l for l in d.lignes if l.qualite == "enfant_commun" and not l.prenoms)
    assert (warren.donations_recues, warren.droits_donations) == (150_000, round(r.droits_payes))
    assert (charlie.donations_recues, charlie.droits_donations) == (0.0, 0.0)


def test_des_droits_d_acte_inconnus_ne_s_inventent_pas():
    recues = (DonationRecue(prenom="Warren", recue=200_000, rapportee=200_000, droits_payes=None),)
    d = diagnostiquer(Foyer(statut="seul", client=Membre(propres=400_000, donations_recues=recues),
                            enfants_communs=2, frais_funeraires=False)).principal.premier
    warren = next(l for l in d.lignes if l.prenoms == ("Warren",))
    assert warren.donations_recues == 200_000 and warren.droits_donations is None


def test_sans_donation_rien_ne_change():
    d = diagnostiquer(Foyer(statut="seul", client=Membre(propres=400_000), enfants_communs=2)).principal.premier
    assert all((l.donations_recues, l.droits_donations) == (0.0, 0.0) for l in d.lignes)


def _couple(**kw) -> Foyer:
    return Foyer(
        statut="marie", regime="separation_biens", enfants_communs=2, frais_funeraires=False,
        client=Membre(age=60, propres=600_000), conjoint=Membre(age=58, propres=200_000), **kw,
    )


def test_la_dette_du_defunt_envers_son_conjoint_se_deduit_de_sa_succession():
    sans = diagnostiquer(_couple()).principal.premier
    avec = diagnostiquer(_couple(dettes_entre_epoux=(DetteEntreEpoux("client", 100_000),))).principal.premier
    assert sans.actif_successoral - avec.actif_successoral == 100_000
    assert any("Dette entre époux" in h for h in diagnostiquer(
        _couple(dettes_entre_epoux=(DetteEntreEpoux("client", 100_000),))).hypotheses)


def test_la_creance_du_conjoint_entre_dans_sa_succession_quand_il_decede_en_premier():
    base = diagnostiquer(_couple()).ordre_inverse
    r = diagnostiquer(_couple(dettes_entre_epoux=(DetteEntreEpoux("client", 100_000),))).ordre_inverse
    assert r.premier.actif_successoral - base.premier.actif_successoral == 100_000
    assert r.second.actif_successoral < base.second.actif_successoral


def test_la_dette_pese_sur_le_debiteur_et_profite_au_creancier():
    f = _couple(dettes_entre_epoux=(DetteEntreEpoux("client", 100_000),))
    assert diagnostiquer(f).principal.premier.actif_successoral == 500_000
    assert diagnostiquer(f, ordre="conjoint_d_abord").principal.premier.actif_successoral == 300_000


def test_une_personne_seule_n_a_pas_de_dette_entre_epoux():
    f = replace(_couple(dettes_entre_epoux=(DetteEntreEpoux("client", 100_000),)), statut="seul", regime=None)
    assert not any("Dette entre" in h for h in diagnostiquer(f).hypotheses)
