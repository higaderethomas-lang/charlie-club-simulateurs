from __future__ import annotations

import json
import os
import stat
import sys
import time
from datetime import date

import pytest

from calculateurs_charlie.horloge import horloge_temporaire
from club_api.fiche_v1 import FicheV1, ValeurFiche, nouvel_id
from club_api.stockage import (
    RACINE_PAR_DEFAUT,
    TAILLE_MAXIMALE,
    FicheIllisible,
    FicheIntrouvable,
    IdentifiantInvalide,
    Stockage,
)


def fiche(nom="BUFFETT", prenom="Warren", **champs) -> FicheV1:
    return FicheV1(id=nouvel_id(), nom=nom, prenom=prenom, champs={
        cle: ValeurFiche(valeur=v, statut="saisie") for cle, v in champs.items()})


def test_aller_retour_stockage(tmp_path):
    s = Stockage(tmp_path)
    f = fiche(date_naissance="1930-08-30", revenu_salaires=120000.0, enfants_a_charge=2)
    s.ecrire(f)
    assert s.lire(f.id) == f
    assert type(s.lire(f.id).champs["enfants_a_charge"].valeur) is int
    assert s.lister() == [f]
    assert (tmp_path / "clients" / f"{f.id}.json").is_file()


def test_une_racine_vide_ne_liste_rien(tmp_path):
    assert Stockage(tmp_path / "absente").lister() == []


def test_la_racine_par_defaut_est_au_depot():
    assert RACINE_PAR_DEFAUT.name == "donnees"
    assert (RACINE_PAR_DEFAUT.parent / "api" / "club_api").is_dir()


def test_la_liste_est_triee_par_nom(tmp_path):
    s = Stockage(tmp_path)
    for nom, prenom in (("MUNGER", "Charlie"), ("BUFFETT", "Warren"), ("GRAHAM", "Benjamin")):
        s.ecrire(fiche(nom, prenom))
    assert [f.nom for f in s.lister()] == ["BUFFETT", "GRAHAM", "MUNGER"]


@pytest.mark.parametrize("mauvais", ["../fuite", "a/b", "", ".", "A" * 32, "a" * 32 + "\n", "a" * 33])
def test_id_avec_slash_refuse(tmp_path, mauvais):
    s = Stockage(tmp_path / "donnees")
    forcee = fiche().model_copy(update={"id": mauvais})
    for geste in (lambda: s.lire(mauvais), lambda: s.supprimer(mauvais), lambda: s.ecrire(forcee)):
        with pytest.raises(IdentifiantInvalide):
            geste()
    assert not [p for p in tmp_path.rglob("*") if p.is_file()]


def test_supprimer(tmp_path):
    s = Stockage(tmp_path)
    f = fiche()
    s.ecrire(f)
    s.supprimer(f.id)
    assert s.lister() == []
    for geste in (s.lire, s.supprimer):
        with pytest.raises(FicheIntrouvable):
            geste(f.id)


@pytest.mark.skipif(sys.platform == "win32", reason="droits POSIX")
def test_les_fichiers_ne_sont_lisibles_que_par_leur_proprietaire(tmp_path):
    s = Stockage(tmp_path / "donnees")
    f = fiche()
    s.ecrire(f)
    chemin = tmp_path / "donnees" / "clients" / f"{f.id}.json"
    os.chmod(chemin, 0o644)
    s.ecrire(f)
    assert stat.S_IMODE(chemin.stat().st_mode) == 0o600
    assert stat.S_IMODE(chemin.parent.stat().st_mode) == 0o700


def test_une_ecriture_interrompue_garde_l_ancienne_fiche(tmp_path, monkeypatch):
    s = Stockage(tmp_path)
    f = fiche()
    s.ecrire(f)

    def panne(*_):
        raise OSError("disque plein")

    monkeypatch.setattr(os, "replace", panne)
    with pytest.raises(OSError):
        s.ecrire(f.model_copy(update={"nom": "GRAHAM"}))
    assert s.lire(f.id).nom == "BUFFETT"
    assert len(list((tmp_path / "clients").iterdir())) == 1


def test_une_fiche_modifiee_en_memoire_est_revalidee(tmp_path):
    s = Stockage(tmp_path)
    f = fiche()
    f.champs["inconnu"] = ValeurFiche(valeur=1, statut="saisie")
    with pytest.raises(ValueError):
        s.ecrire(f)
    assert s.lister() == []


@pytest.mark.parametrize("contenu", [b"{", b"\xff\xfe", b"[]", b'{"id": "autre"}'])
def test_un_fichier_abime_est_signale_sans_casser_la_liste(tmp_path, caplog, contenu):
    s = Stockage(tmp_path)
    f = fiche()
    s.ecrire(f)
    abime = nouvel_id()
    (tmp_path / "clients" / f"{abime}.json").write_bytes(contenu)
    assert s.lister() == [f]
    assert s.inventaire().illisibles == [f"{abime}.json"]
    assert abime in caplog.text
    with pytest.raises(FicheIllisible):
        s.lire(abime)


def test_un_fichier_renomme_n_est_pas_pris_pour_un_autre_client(tmp_path):
    s = Stockage(tmp_path)
    f = fiche()
    s.ecrire(f)
    copie = nouvel_id()
    (tmp_path / "clients" / f"{copie}.json").write_text(json.dumps(f.model_dump()), encoding="utf-8")
    assert s.inventaire().illisibles == [f"{copie}.json"]


@pytest.mark.parametrize("genre", ["nombre", "chiffres", "imbrique", "trop_gros"])
def test_un_contenu_demesure_ne_casse_pas_la_liste(tmp_path, genre):
    s = Stockage(tmp_path)
    f = fiche()
    s.ecrire(f)
    abime = nouvel_id()
    modele = '{"id": "%s", "nom": "MUNGER", "prenom": "Charlie", "champs": {"%s": {"valeur": %s, "statut": "saisie"}}}'
    contenu = {
        "nombre": modele % (abime, "revenu_salaires", "9" * 400),
        "chiffres": modele % (abime, "nombre_enfants", "9" * 6000),
        "imbrique": "[" * 100_000,
        "trop_gros": modele % (abime, "nombre_enfants", "2") + " " * TAILLE_MAXIMALE,
    }[genre]
    (tmp_path / "clients" / f"{abime}.json").write_text(contenu, encoding="utf-8")
    assert s.lister() == [f]
    assert s.inventaire().illisibles == [f"{abime}.json"]
    with pytest.raises(FicheIllisible):
        s.lire(abime)


def test_une_fiche_enregistree_se_relit_meme_si_l_horloge_recule(tmp_path):
    s = Stockage(tmp_path)
    with horloge_temporaire(lambda: date(2026, 12, 23)):
        f = fiche(enfant_1_date_naissance="2026-12-01", annee_revenus=2026)
        s.ecrire(f)
    with horloge_temporaire(lambda: date(2020, 1, 1)):
        assert s.lire(f.id) == f
        assert s.inventaire().illisibles == []


def test_la_liste_retire_ses_vieux_fichiers_provisoires(tmp_path):
    s = Stockage(tmp_path)
    s.ecrire(fiche())
    dossier = tmp_path / "clients"
    vieux, recent, etranger = dossier / ".fiche-a.tmp", dossier / ".fiche-b.tmp", dossier / "notes.tmp"
    for chemin in (vieux, recent, etranger):
        chemin.write_text("x", encoding="utf-8")
    avant_hier = time.time() - 2 * 86400
    for chemin in (vieux, etranger):
        os.utime(chemin, (avant_hier, avant_hier))
    assert len(s.lister()) == 1
    assert not vieux.exists() and recent.exists() and etranger.exists()
