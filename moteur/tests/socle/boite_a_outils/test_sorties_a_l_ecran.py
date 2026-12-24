from calculateurs_charlie.boite_a_outils.amortissement import calculer_amortissement
from calculateurs_charlie.boite_a_outils.assurance_vie import projeter_assurance_vie
from calculateurs_charlie.boite_a_outils.epargne import projeter_epargne
from calculateurs_charlie.boite_a_outils.montants import eur
from calculateurs_charlie.boite_a_outils.presentation import (
    LIBELLE_TOTAL_VERSE,
    Presentation,
    presenter_amortissement,
    presenter_cession_titres,
    presenter_epargne,
    presenter_flat_tax,
    presenter_per,
    presenter_pv_immo,
)
from calculateurs_charlie.boite_a_outils.presentation_epargne import presenter_assurance_vie
from calculateurs_charlie.fiscalite.cession_titres import calculer_cession_titres
from calculateurs_charlie.fiscalite.flat_tax import comparer_flat_tax_bareme
from calculateurs_charlie.fiscalite.per_deduction import calculer_per_deduction
from calculateurs_charlie.fiscalite.plus_value_immobiliere import calculer_plus_value_immobiliere


def _pv(**k):
    return calculer_plus_value_immobiliere(
        prix_achat=200_000, prix_vente=350_000, annee_cession=2026, **k
    )


def test_le_forfait_travaux_ne_joue_que_coche_et_au_dela_de_cinq_ans():
    """Art. 150 VB, II, 4° du CGI : 15 % du prix d'acquisition, pour un immeuble bâti détenu depuis
    plus de cinq ans.
    """
    decoche = _pv(duree_detention_ans=10, forfait_travaux=False)
    assert decoche.travaux_retenus == 0.0
    assert decoche.prix_acquisition_corrige == 215_000.0
    coche = _pv(duree_detention_ans=10, forfait_travaux=True)
    assert coche.travaux_retenus == 30_000.0
    assert coche.prix_acquisition_corrige == 245_000.0
    assert _pv(duree_detention_ans=5, forfait_travaux=True).travaux_retenus == 0.0


def test_l_hypothese_dit_les_travaux_comme_ils_ont_ete_retenus():
    decoche = presenter_pv_immo(_pv(duree_detention_ans=10, forfait_travaux=False))
    assert "Aucuns travaux ajoutés au prix d'acquisition." in decoche.hypotheses
    assert not any("15 %" in h for h in decoche.hypotheses)
    assert not any(l[0].startswith("Travaux") for l in decoche.tableau.lignes)
    coche = presenter_pv_immo(_pv(duree_detention_ans=10, forfait_travaux=True))
    assert any(h.startswith("Travaux au forfait de 15 %") for h in coche.hypotheses)
    assert ("Travaux (forfait 15 %)", eur(-30_000), eur(-30_000)) in coche.tableau.lignes


def _flat_tax(nature: str, montant: float = 10_000):
    return comparer_flat_tax_bareme(
        montant=montant, nature=nature, revenu_imposable=30_000, nombre_parts=1,
        situation="celibataire", annee_revenus=2025,
    )


def test_le_tableau_pfu_bareme_montre_ce_que_chaque_option_impose():
    """10 000 de dividendes, célibataire à 30 000 (revenus 2025). PFU : 12,8 % du brut, 1 280, et
    17,2 % de prélèvements sociaux, 1 720 (dividende de 2025, produit de placement) : 3 000.
    Barème : 10 000 - 4 000 d'abattement (art. 158, 3, 2°) - 680 de CSG déductible l'année même
    (6,8 points, art. 154 quinquies) = 5 320 imposés ; l'impôt du foyer passe de 2 104 à 3 700,
    soit 1 596 ; total 3 316.
    """
    r = _flat_tax("dividendes")
    p = presenter_flat_tax(r)
    assert p.tableau.colonnes == ("Poste", "PFU", "Option barème")
    lignes = {l[0]: l[1:] for l in p.tableau.lignes}
    assert lignes["Abattement de 40 % des dividendes (option barème seulement)"] == ("-", eur(-4_000))
    assert lignes["CSG déductible de l'année (6,8 points, option barème seulement)"] == ("-", eur(-680))
    assert lignes["Revenu imposé"] == (eur(10_000), eur(5_320))
    assert lignes["Impôt sur le revenu"] == (eur(1_280), eur(1_596))
    assert lignes["Total prélevé"] == (eur(3_000), eur(3_316))
    assert r.total_pfu == r.ir_pfu + r.prelevements_sociaux
    assert r.total_bareme == r.ir_bareme + r.prelevements_sociaux
    assert not any("année suivante" in l[0] for l in p.tableau.lignes)


def test_la_csg_d_une_plus_value_se_dit_gain_de_l_annee_suivante_hors_du_total():
    r = _flat_tax("plus_value")
    p = presenter_flat_tax(r)
    lignes = {l[0]: l[1:] for l in p.tableau.lignes}
    assert lignes["Revenu imposé"] == (eur(10_000), eur(10_000))
    assert lignes["Total prélevé"] == (eur(r.ir_pfu + 1_860), eur(r.ir_bareme + 1_860))
    derniere = p.tableau.lignes[-1]
    assert derniere[0] == "Économie d'impôt de l'année suivante (CSG déductible), non comptée ci-dessus"
    assert derniere[1:] == ("-", eur(r.economie_csg_annee_suivante))
    assert r.economie_csg_annee_suivante == 204.0


def test_l_assurance_vie_et_l_epargne_cumulent_le_versement_de_depart():
    av = projeter_assurance_vie(
        valeur_initiale=100_000, versement_mensuel=500, duree_ans=15, annee_depart=2026,
        rendement_fonds_euros_pct=2.0,
    )
    ep = projeter_epargne(capital_initial=100_000, versement_mensuel=500, taux_annuel_pct=2.0, duree_ans=15)
    assert av.total_verse == ep.total_verse == 190_000.0
    assert av.lignes[0].verse_cumule == ep.projection[0].verse_cumule == 106_000.0
    assert av.lignes[-1].verse_cumule == av.total_verse
    pav, pep = presenter_assurance_vie(av), presenter_epargne(ep)
    assert pav.kpis[1].libelle == pep.kpis[1].libelle == LIBELLE_TOTAL_VERSE
    assert pav.tableau.colonnes[1] == pep.tableau.colonnes[2] == "Versé cumulé"
    assert pav.tableau.lignes[0][1] == eur(106_000)


def test_un_contrat_existant_compte_ses_primes_deja_versees():
    av = projeter_assurance_vie(
        valeur_initiale=120_000, primes_initiales=80_000, anciennete_initiale_ans=5,
        versement_mensuel=200, duree_ans=2, annee_depart=2026,
    )
    assert av.total_verse == 84_800.0
    assert av.lignes[0].verse_cumule == 82_400.0
    p = presenter_assurance_vie(av)
    assert p.kpis[1].libelle == "Total versé, primes déjà versées comprises"
    assert any(
        f"{eur(80_000)} de primes déjà versées" in l and f"{eur(4_800)} versés sur la durée" in l
        and eur(120_000) in l for l in p.lecture
    )
    assert not any("ne sont pas connues" in h for h in p.hypotheses)
    sans_primes = projeter_assurance_vie(
        valeur_initiale=120_000, anciennete_initiale_ans=5, duree_ans=2, annee_depart=2026,
    )
    assert sans_primes.total_verse == 120_000.0
    assert any("ne sont pas connues" in h for h in presenter_assurance_vie(sans_primes).hypotheses)


def test_la_mensualite_s_appelle_mensualite():
    r = calculer_amortissement(capital=200_000, taux_annuel_pct=3.5, duree_mois=240)
    p = presenter_amortissement(r)
    assert p.kpis[0].libelle == "Mensualité"
    textes = [k.libelle for k in p.kpis] + list(p.lecture) + list(p.hypotheses)
    textes += [g.titre for g in p.graphiques]
    assert not any("échéance" in t.lower() for t in textes)


def test_l_effort_net_d_epargne_porte_un_seul_nom():
    r = calculer_per_deduction(
        versement=6_000, statut="salarie", revenus_professionnels=60_000,
        revenu_imposable=60_000, nombre_parts=1, situation="celibataire", annee_revenus=2025,
    )
    p = presenter_per(r)
    assert p.kpis[1].libelle == "Effort net d'épargne"
    assert any("l'effort net d'épargne est de" in l for l in p.lecture)
    assert not any("effort réel" in l for l in p.lecture)


def _textes_en_ordre(p: Presentation) -> list[str]:
    textes = [t for k in p.kpis for t in (k.libelle, k.valeur)]
    textes += list(p.lecture) + list(p.hypotheses)
    for t in ((p.tableau,) if p.tableau else ()) + p.tableaux:
        textes += [t.titre, *t.colonnes, *(c for l in t.lignes for c in l)]
    for g in p.graphiques:
        textes += [g.titre, *g.abscisses, g.lecture]
    return textes


def test_le_pfu_se_nomme_en_entier_une_fois_puis_par_son_sigle():
    for p in (
        presenter_flat_tax(_flat_tax("dividendes")),
        presenter_cession_titres(
            calculer_cession_titres(
                prix_cession=1_100_000, prix_acquisition=100_000, revenu_imposable=100_000,
                nombre_parts=2, situation="couple", annee_cession=2025,
            )
        ),
    ):
        textes = " | ".join(_textes_en_ordre(p))
        assert textes.lower().count("prélèvement forfaitaire unique (pfu)") == 1
        premiere = textes.lower().find("prélèvement forfaitaire unique (pfu)")
        assert premiere < textes.find("PFU", premiere + 40) or "PFU" not in textes[premiere + 40:]
        assert "prélèvement forfaitaire" not in textes.lower().replace(
            "prélèvement forfaitaire unique (pfu)", ""
        )


def test_la_surtaxe_dit_qu_elle_ne_vise_pas_un_terrain_a_batir():
    """La surtaxe de l'art. 1609 nonies G ne vise pas un terrain à bâtir."""
    avec = calculer_plus_value_immobiliere(
        prix_achat=200_000, prix_vente=400_000, duree_detention_ans=3, annee_cession=2026,
        forfait_frais_acquisition=False,
    )
    assert avec.surtaxe > 0
    assert any("terrain à bâtir" in h for h in presenter_pv_immo(avec).hypotheses)
    sans = calculer_plus_value_immobiliere(
        prix_achat=200_000, prix_vente=220_000, duree_detention_ans=3, annee_cession=2026,
    )
    assert sans.surtaxe == 0
    assert not any("terrain à bâtir" in h for h in presenter_pv_immo(sans).hypotheses)
