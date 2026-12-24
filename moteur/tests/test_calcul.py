"""Le point d'entrée des calculateurs : références rejouées, refus nommés, aucune exception."""

import json
import logging
from datetime import date
from pathlib import Path

import pytest

from calculateurs_charlie import calcul
from calculateurs_charlie.boite_a_outils.catalogue import CALCULATEURS, cles_calculateurs
from calculateurs_charlie.boite_a_outils.outils import refus_des_parametres
from calculateurs_charlie.calcul import CalculRefuse, calculer
from calculateurs_charlie.horloge import aujourd_hui, horloge_temporaire

REFERENCES = Path(__file__).parent / "references"
JOUR = date(2026, 12, 23)
MOTEUR_URSSAF = {"remuneration_dirigeant", "comparaison_statuts_dirigeant"}


def reference(cle: str) -> dict:
    return json.loads((REFERENCES / f"{cle}.json").read_text(encoding="utf-8"))


def en_json(resultat: dict) -> dict:
    """Le résultat tel qu'une API le rend : les tuples deviennent des listes."""
    return json.loads(json.dumps(resultat, ensure_ascii=False, allow_nan=False))


def test_une_reference_par_calculateur():
    assert {f.stem for f in REFERENCES.glob("*.json")} == set(cles_calculateurs())
    assert all(reference(c)["attendu"]["kpis"] for c in cles_calculateurs())


@pytest.mark.parametrize("cle", cles_calculateurs())
def test_meme_resultat_que_la_reference(cle, request, caplog):
    """Le dirigeant se calcule ici sur des réponses enregistrées du moteur URSSAF."""
    ref = reference(cle)
    if cle in MOTEUR_URSSAF:
        request.getfixturevalue("moteur_urssaf_rejoue")
    assert en_json(calculer(cle, ref["parametres"], jour=JOUR)) == ref["attendu"]
    assert [r.getMessage() for r in caplog.records if r.levelno >= logging.WARNING] == []


def test_une_baisse_des_prix_se_calcule_sous_le_regime_franco_allemand():
    """Des biens reçus dont les prix ont baissé de 5 % en France depuis leur réception."""
    ref = reference("cas/diagnostic_succession_franco_allemand")
    assert ref["parametres"]["recu_variation_france_pct_client"] == -5
    resultat = calculer("diagnostic_succession", ref["parametres"], jour=JOUR)
    assert en_json(resultat) == ref["attendu"]


VARIATIONS_PAR_PERSONNE = [
    f"{origine}_variation_{pays}_pct_{qui}"
    for origine in ("recu", "reintegre")
    for pays in ("france", "allemagne")
    for qui in ("client", "conjoint")
]


@pytest.mark.parametrize("champ", VARIATIONS_PAR_PERSONNE)
def test_une_variation_de_prix_par_personne_est_un_pourcentage(champ):
    parametres = reference("cas/diagnostic_succession_franco_allemand")["parametres"]
    baisse = calculer("diagnostic_succession", {**parametres, champ: -5}, jour=JOUR)
    assert "kpis" in baisse
    demesuree = calculer("diagnostic_succession", {**parametres, champ: 1001}, jour=JOUR)
    assert "1000 % au plus" in demesuree["refus"]
    totale = calculer("diagnostic_succession", {**parametres, champ: -100}, jour=JOUR)
    assert "supérieur à -100 %" in totale["refus"]


def test_seules_ces_variations_portent_pct_ailleurs_qu_en_fin_de_cle():
    cles = {champ.cle for info in CALCULATEURS for champ in info.champs if "_pct" in champ.cle}
    assert {c for c in cles if not c.endswith("_pct")} == set(VARIATIONS_PAR_PERSONNE)


@pytest.mark.parametrize("cle", cles_calculateurs())
def test_les_parametres_de_reference_passent_le_catalogue(cle):
    assert refus_des_parametres(cle, reference(cle)["parametres"]) is None


def test_calculer_ne_modifie_pas_les_parametres_recus():
    parametres = {"revenu_imposable": 60_000, "situation": "couple", "annee_revenus": 2026}
    copie = dict(parametres)
    assert "kpis" in calculer("impot_revenu", parametres, jour=JOUR)
    assert parametres == copie


# --- Le jour du calcul --------------------------------------------------------------


def test_le_jour_donne_fixe_toutes_les_dates_puis_se_retire():
    avant = aujourd_hui()
    parametres = {
        "annee_naissance": 1980,
        "mois_naissance": 5,
        "trimestres_rachetes": 8,
        "revenu_moyen": 60_000,
    }
    a_46_ans = calculer("rachat_trimestres", parametres, jour=date(2026, 10, 16))
    a_45_ans = calculer("rachat_trimestres", parametres, jour=date(2026, 1, 15))
    assert a_46_ans["kpis"][0] != a_45_ans["kpis"][0]
    assert aujourd_hui() == avant


def test_sans_jour_l_horloge_en_place_s_applique():
    parametres = reference("credit")["parametres"]
    with horloge_temporaire(lambda: JOUR):
        assert calculer(
            "rachat_trimestres", reference("rachat_trimestres")["parametres"]
        ) == calculer("rachat_trimestres", reference("rachat_trimestres")["parametres"], jour=JOUR)
    assert "kpis" in calculer("credit", parametres)


# --- Une saisie ne lève jamais ------------------------------------------------------


def verifier_refus(resultat: dict, cle: object) -> None:
    assert set(resultat) == {"calculateur", "refus"}
    assert resultat["calculateur"] == cle
    assert isinstance(resultat["refus"], str) and resultat["refus"].strip()


def test_saisie_vide_rend_un_refus_nomme():
    resultat = calculer("impot_revenu", {}, jour=JOUR)
    verifier_refus(resultat, "impot_revenu")
    assert "année des revenus" in resultat["refus"]


@pytest.mark.parametrize("cle", ["inconnu", "", None, 12, ["impot_revenu"], {"cle": 1}])
def test_cle_inconnue_rend_un_refus(cle):
    resultat = calculer(cle, {})
    verifier_refus(resultat, cle)
    assert resultat["refus"] == "Calculateur inconnu."


@pytest.mark.parametrize("parametres", [None, [], "abc", 3, [("revenu_imposable", 1)]])
def test_des_parametres_qui_ne_sont_pas_un_objet_sont_refuses(parametres):
    resultat = calculer("impot_revenu", parametres, jour=JOUR)
    verifier_refus(resultat, "impot_revenu")
    assert "objet" in resultat["refus"]


def test_un_parametre_inconnu_est_nomme():
    resultat = calculer("impot_revenu", {"revenu_imposable": 1, "bonus": 1, 3: "x"}, jour=JOUR)
    verifier_refus(resultat, "impot_revenu")
    assert "bonus" in resultat["refus"]


GENRE_FAUX = ["abc", None, [1], {"a": 1}, float("nan"), float("inf"), object()]


@pytest.mark.parametrize("cle", cles_calculateurs())
def test_un_champ_du_mauvais_genre_est_nomme(cle):
    info = next(c for c in CALCULATEURS if c.cle == cle)
    for champ in info.champs:
        for valeur in GENRE_FAUX:
            resultat = calculer(cle, {**reference(cle)["parametres"], champ.cle: valeur}, jour=JOUR)
            verifier_refus(resultat, cle)
            assert champ.libelle in resultat["refus"], (champ.cle, valeur)


@pytest.mark.parametrize("cle", cles_calculateurs())
def test_une_valeur_demesuree_est_nommee(cle):
    info = next(c for c in CALCULATEURS if c.cle == cle)
    for champ in info.champs:
        if champ.genre not in ("nombre", "entier"):
            continue
        for valeur in (10**400, -(10**400), 10**15):
            resultat = calculer(cle, {**reference(cle)["parametres"], champ.cle: valeur}, jour=JOUR)
            verifier_refus(resultat, cle)
            assert champ.libelle in resultat["refus"], (champ.cle, valeur)


@pytest.mark.parametrize("cle", cles_calculateurs())
def test_aux_bornes_un_resultat_lisible_ou_un_refus_jamais_un_defaut_du_code(cle, caplog):
    """Chaque champ, poussé seul à ses extrêmes ou retiré : un résultat sérialisable ou un refus."""
    info = next(c for c in CALCULATEURS if c.cle == cle)
    base = reference(cle)["parametres"]
    for champ in info.champs:
        valeurs = {
            "nombre": (-1, 0, 0.01, 100, 1000, -1000, 1e12, -1e12),
            "entier": (-1, 0, 1, 50, 100, 130, 1900, 2026, 2100, 9999, 10_000, -(10**12), 10**12),
            "booleen": (True, False),
            "choix": champ.choix,
        }[champ.genre]
        essais = [{**base, champ.cle: v} for v in valeurs]
        essais.append({k: v for k, v in base.items() if k != champ.cle})
        essais.append({champ.cle: valeurs[-1]})
        for parametres in essais:
            resultat = en_json(calculer(cle, parametres, jour=JOUR))
            assert ("refus" in resultat) != ("kpis" in resultat), (champ.cle, parametres[champ.cle])
    assert [r.getMessage() for r in caplog.records if r.levelname == "ERROR"] == []


@pytest.mark.parametrize(
    "cle, champ, valeur, mot",
    [
        ("diagnostic_prevoyance", "enfants_a_charge", 10**12, "100 personnes au plus"),
        ("credit", "revenus_mensuels", -1, "ne peut pas être négative"),
        ("impot_revenu", "enfants", -1, "ne peut pas être négative"),
        ("rachat_trimestres", "annee_naissance", 0, "l'année 0 n'est pas plausible"),
        ("rachat_trimestres", "mois_debut_activite", 50, "un mois de 1 à 12"),
        ("rente_retraite", "taux_rendement_pct", -1000, "supérieur à -100 %"),
    ],
)
def test_le_refus_nomme_le_champ_et_dit_pourquoi(cle, champ, valeur, mot):
    info = next(c for c in CALCULATEURS if c.cle == cle)
    libelle = next(ch.libelle for ch in info.champs if ch.cle == champ)
    resultat = calculer(cle, {**reference(cle)["parametres"], champ: valeur}, jour=JOUR)
    verifier_refus(resultat, cle)
    assert libelle in resultat["refus"]
    assert mot in resultat["refus"]


def test_un_taux_negatif_se_calcule_la_ou_il_a_un_sens():
    parametres = {**reference("rente_retraite")["parametres"], "taux_rendement_pct": -2}
    assert "kpis" in calculer("rente_retraite", parametres, jour=JOUR)


def test_un_pret_que_l_arrondi_solde_un_mois_trop_tot_se_lisse():
    """3 euros sur 5 ans à 5 % : l'échéance arrondie rembourse tout avant le dernier mois."""
    resultat = calculer("lissage_prets", {"capital": 3, "taux_annuel_pct": 5, "duree_ans": 5})
    assert "kpis" in resultat


def test_un_defaut_du_code_se_refuse_et_s_ecrit_au_journal(monkeypatch, caplog):
    def en_defaut(p):
        raise TypeError("argument inattendu")

    monkeypatch.setitem(calcul.CALCULS, "credit", en_defaut)
    resultat = calculer("credit", reference("credit")["parametres"], jour=JOUR)
    verifier_refus(resultat, "credit")
    assert "argument inattendu" not in resultat["refus"]
    (trace,) = [r for r in caplog.records if r.levelname == "ERROR"]
    assert "credit" in trace.getMessage() and "TypeError" in trace.getMessage()


@pytest.mark.parametrize("erreur", [TypeError, ValueError])
def test_le_journal_ne_recopie_aucune_valeur_saisie(monkeypatch, caplog, erreur):
    def en_defaut(p):
        raise erreur(f"montant illisible : {p['capital']}")

    monkeypatch.setitem(calcul.CALCULS, "credit", en_defaut)
    calculer("credit", {**reference("credit")["parametres"], "capital": 187654}, jour=JOUR)
    assert "187654" not in caplog.text
    # Le type de l'erreur et son endroit suffisent pour la retrouver.
    assert erreur.__name__ in caplog.text
    assert "test_calcul.py ligne" in caplog.text


def test_calcul_refuse_porte_son_motif():
    refus = CalculRefuse("il manque un champ")
    assert refus.motif == str(refus) == "il manque un champ"


def test_chaque_calculateur_du_catalogue_a_son_calcul():
    assert set(calcul.CALCULS) == set(cles_calculateurs())
