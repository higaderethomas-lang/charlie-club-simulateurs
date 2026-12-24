from datetime import date

from calculateurs_charlie.boite_a_outils.montants import eur, pct_fr
from calculateurs_charlie.boite_a_outils.presentation import MENTION_AMF_SIMULATION, Presentation


def _tableau(p: Presentation, titre: str):
    tableaux = [t for t in (p.tableau, *p.tableaux) if t is not None and t.titre == titre]
    assert tableaux, [t.titre for t in (p.tableau, *p.tableaux) if t is not None]
    return tableaux[0]


def test_sous_plafonnement_le_tableau_des_tranches_le_dit():
    from calculateurs_charlie.boite_a_outils.presentation import presenter_impot_revenu
    from calculateurs_charlie.fiscalite.impot_revenu import calculer_impot_revenu

    r = calculer_impot_revenu(
        revenu_imposable=92_000, nombre_parts=3, annee_revenus=2025, situation="couple"
    )
    assert r.plafonnement_quotient > 0
    t = _tableau(presenter_impot_revenu(r), "Le barème, tranche par tranche")
    libelles = [ligne[0] for ligne in t.lignes]
    assert libelles[-2:] == ["Plafonnement du quotient familial", "Droits simples"]


def test_un_foyer_non_imposable_n_a_ni_tranches_ni_dessin():
    from calculateurs_charlie.boite_a_outils.presentation import presenter_impot_revenu
    from calculateurs_charlie.fiscalite.impot_revenu import calculer_impot_revenu

    p = presenter_impot_revenu(
        calculer_impot_revenu(
            revenu_imposable=9_000, nombre_parts=1, annee_revenus=2025, situation="celibataire"
        )
    )
    assert p.graphiques == () and p.tableaux == ()


def test_la_projection_du_patrimoine_porte_la_mention_de_l_amf():
    from calculateurs_charlie.boite_a_outils.presentation import presenter_projection
    from calculateurs_charlie.boite_a_outils.projection import projeter_depuis_formulaire

    r, _ = projeter_depuis_formulaire(
        {"horizon_ans": 10, "valeur_financier": 150_000, "taux_financier_pct": 3.0},
        jour=date(2026, 10, 2),
    )
    p = presenter_projection(r)
    assert p.hypotheses[-1] == MENTION_AMF_SIMULATION
    assert p.hypotheses[:-1] == r.hypotheses


def test_la_mention_de_l_amf_ne_sort_pas_des_projections():
    from calculateurs_charlie.boite_a_outils.credit import calculer_credit
    from calculateurs_charlie.boite_a_outils.presentation import presenter_credit

    p = presenter_credit(calculer_credit(capital=100_000, taux_annuel_pct=3.0, duree_mois=120))
    assert MENTION_AMF_SIMULATION not in p.hypotheses


def test_la_succession_se_suit_du_montant_recu_au_net_transmis():
    from calculateurs_charlie.boite_a_outils.presentation import presenter_succession
    from calculateurs_charlie.fiscalite.droits_succession import calculer_succession

    r = calculer_succession(
        part_taxable=400_000, lien="enfant", capitaux_avant_70=250_000, primes_apres_70=50_000
    )
    lignes = dict(_tableau(presenter_succession(r), "Du montant reçu au net transmis").lignes)
    assert lignes["Base taxable au barème"] == eur(r.base_succession)
    assert lignes["Prélèvement de l'article 990 I"] == eur(r.prelevement_990i)
    assert lignes["Net transmis"] == eur(r.net_transmis)
    exonere = presenter_succession(calculer_succession(part_taxable=500_000, lien="epoux_pacs"))
    assert dict(exonere.tableau.lignes)["Net transmis"] == eur(500_000)


def test_la_donation_se_suit_du_montant_donne_aux_droits():
    from calculateurs_charlie.boite_a_outils.presentation import presenter_donation
    from calculateurs_charlie.fiscalite.droits_donation import calculer_donation

    r = calculer_donation(montant=200_000, lien="enfant", nue_propriete=True, age_donateur=65)
    lignes = dict(_tableau(presenter_donation(r), "Du montant donné aux droits").lignes)
    assert lignes[f"Valeur de la nue-propriété ({pct_fr(r.nue_propriete_pct)}, art. 669)"] == eur(r.assiette)
    assert lignes["Abattement personnel"] == eur(-r.abattement_applique)
    assert lignes["Droits de donation"] == eur(r.droits)


def test_le_demembrement_et_le_droit_de_partage_ont_leur_tableau():
    from calculateurs_charlie.boite_a_outils.presentation import presenter_demembrement, presenter_droit_partage
    from calculateurs_charlie.fiscalite.demembrement import calculer_demembrement
    from calculateurs_charlie.fiscalite.droit_partage import calculer_droit_partage

    d = calculer_demembrement(valeur_pleine_propriete=100_000, age_usufruitier=71)
    t = presenter_demembrement(d).tableau
    assert t.lignes[1:] == (
        ("Usufruit", pct_fr(d.usufruit_pct), eur(d.usufruit)),
        ("Nue-propriété", pct_fr(d.nue_propriete_pct), eur(d.nue_propriete)),
    )
    p = calculer_droit_partage(actif_net_partage=600_000, nature="divorce_pacs")
    assert presenter_droit_partage(p).tableau.lignes[-1] == ("Droit de partage", eur(p.droit))
