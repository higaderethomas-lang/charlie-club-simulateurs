from calculateurs_charlie.boite_a_outils.preremplissage_prevoyance import caisse_de_la_situation
from calculateurs_charlie.fiscalite.diagnostic_succession import (
    NON_CHIFFRABLE,
    ContratAv,
    Foyer,
    Membre,
    diagnostiquer,
)
from calculateurs_charlie.schemas.fiche_client import FicheClient


def _c(valeur, statut="valide", **extra):
    return {"valeur": valeur, "statut": statut, **extra}


def _ligne(deces, qualite):
    return next(l for l in deces.lignes if l.qualite == qualite)


def test_chaque_contrat_suit_sa_clause():
    """65 000 EUR désignant « mes enfants » et 200 000 EUR désignant le conjoint : le
    conjoint reçoit les 200 000 seuls, chaque enfant 32 500, sous l'abattement de 152 500
    de l'art. 990 I (0 EUR de prélèvement)."""
    client = Membre(age=60, contrats_av=(
        ContratAv("enfants", 65_000.0, 0.0, "contrat A"),
        ContratAv("conjoint_puis_enfants", 200_000.0, 0.0, "contrat B"),
    ))
    f = Foyer(statut="marie", regime="communaute_legale", biens_communs=400_000, enfants_communs=2,
              client=client, conjoint=Membre(age=58), frais_funeraires=False)
    d = diagnostiquer(f).principal.premier
    assert _ligne(d, "conjoint").assurance_vie == 200_000
    enfant = _ligne(d, "enfant_commun")
    assert enfant.assurance_vie == 32_500 and enfant.prelevement_990i == 0


def test_le_757_b_se_partage_tous_contrats_confondus():
    """Primes après 70 ans : 100 000 EUR aux enfants, 50 000 EUR au conjoint exonéré. Les 30 500 EUR
    globaux vont aux seuls taxables, au prorata (BOI-ENR-DMTG-10-10-20-20 § 210) : 15 250 par
    enfant, 34 750 réintégrés chacun.
    """
    client = Membre(age=80, contrats_av=(
        ContratAv("enfants", 0.0, 100_000.0),
        ContratAv("conjoint_puis_enfants", 0.0, 50_000.0),
    ))
    f = Foyer(statut="marie", regime="communaute_legale", enfants_communs=2, client=client,
              conjoint=Membre(age=78), frais_funeraires=False, option_conjoint="usufruit_total",
              donation_entre_epoux=True)
    d = diagnostiquer(f).principal.premier
    enfant = _ligne(d, "enfant_commun")
    assert enfant.assurance_vie == 50_000
    assert enfant.droits_succession == 0
    assert _ligne(d, "conjoint").assurance_vie == 50_000


def test_le_moteur_seul_dit_non_chiffrable_meme_sans_rien_de_chiffre():
    f = Foyer(statut="seul", enfants_communs=1, biens_sans_valeur=("résidence principale",))
    r = diagnostiquer(f)
    assert r is not None and r.statut == NON_CHIFFRABLE


def _infirmiere() -> FicheClient:
    return FicheClient.model_validate({
        "personne_1": {"prenoms": _c("Irène"), "date_naissance": _c("1980-02-20")},
        "situation_familiale": {"situation_matrimoniale": _c("Célibataire")},
        "situation_professionnelle_1": {
            "statut": _c("Travailleur non salarié (TNS)"),
            "profession": _c("Profession libérale (secteur médical)"),
            "denomination_entreprise": "Cabinet infirmier du Port",
            "forme_entreprise": "EI",
        },
        "societes": [{"denomination": "Cabinet infirmier du Port", "forme": "EI",
                      "activite": "Infirmière"}],
    })


def test_la_caisse_se_lit_a_l_activite_de_l_entreprise_individuelle():
    fiche = _infirmiere()
    caisse, origine = caisse_de_la_situation(fiche, fiche.situation_professionnelle_1, 1)
    assert caisse == "carpimko" and "activité" in origine


def test_une_activite_qui_contredit_la_profession_ne_designe_rien():
    fiche = FicheClient.model_validate({
        "situation_professionnelle_1": {
            "profession": _c("Profession libérale (secteur médical)"),
            "denomination_entreprise": "Étude du Port",
        },
        "societes": [{"denomination": "Étude du Port", "activite": "Avocat"}],
    })
    assert caisse_de_la_situation(fiche, fiche.situation_professionnelle_1, 1) == (None, None)
