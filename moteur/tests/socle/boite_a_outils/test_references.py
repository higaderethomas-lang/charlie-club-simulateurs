from datetime import date
from calculateurs_charlie.boite_a_outils.presentation import Presentation
from calculateurs_charlie.boite_a_outils.references import avec_references, ligne_references

JOUR = date(2026, 10, 14)


def test_annee_des_revenus_saisie():
    ligne = ligne_references("impot_revenu", {"annee_revenus": 2024}, JOUR)
    assert ligne.endswith("barèmes des revenus 2024.")
    assert "article" in ligne and "CGI" in ligne


def test_sans_annee_le_bareme_du_jour():
    ligne = ligne_references("succession", {"part_taxable": 400_000}, JOUR)
    assert "articles 777 et 779 du CGI" in ligne
    assert ligne.endswith("barèmes en vigueur en 2026.")


def test_ifi_suit_sa_regle_de_millesime():
    assert ligne_references("ifi", {"annee": 2025}, JOUR).endswith("barème de l'IFI 2025.")
    assert ligne_references("ifi", {"annee": 2026}, JOUR).endswith("barème de l'IFI 2026.")
    assert ligne_references("ifi", {}, JOUR).endswith("barème de l'IFI 2027.")


def test_calcul_financier_le_dit():
    ligne = ligne_references("credit", {"capital": 1}, JOUR)
    assert "aucun barème fiscal ou social" in ligne


def test_deja_trace_rien_ajoute():
    assert ligne_references("diagnostic_ir", {"annee_revenus": 2025}, JOUR) is None


def test_ligne_ajoutee_une_fois_en_derniere_hypothese():
    p = Presentation(kpis=(), lecture=(), hypotheses=("Une hypothèse.",))
    une = avec_references(p, "donation", {}, JOUR)
    deux = avec_references(une, "donation", {}, JOUR)
    assert une.hypotheses[0] == "Une hypothèse."
    assert une.hypotheses[-1].startswith("Références : ")
    assert deux.hypotheses == une.hypotheses


def test_rente_avec_volet_fiscal_dit_son_annee():
    assert "aucun barème" in ligne_references("rente_retraite", {}, JOUR)
    ligne = ligne_references("rente_retraite", {"annee_versement": 2026}, JOUR)
    assert "article 158 du CGI" in ligne and "barème des revenus 2026" in ligne
