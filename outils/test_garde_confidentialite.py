"""Tests de la garde de confidentialite. Les noms ci-dessous sont inventes."""
import subprocess
import sys
from pathlib import Path

from outils.garde_confidentialite import Trouvaille, charger_interdits, scanner

GARDE = Path(__file__).with_name("garde_confidentialite.py")
TIRET_LONG = "\u2014"
TIRET_MOYEN = "\u2013"
POINT_MEDIAN = "\u00b7"


def test_trouve_un_nom_interdit(tmp_path):
    (tmp_path / "a.py").write_text("x = 1\n# vu chez Zorvalia\n")
    assert scanner(tmp_path, ["Zorvalia"]) == [Trouvaille("a.py", 2, "Zorvalia")]


def test_ignore_la_casse_et_les_accents(tmp_path):
    (tmp_path / "a.md").write_text("kemaris\n")
    assert len(scanner(tmp_path, ["K\u00e9maris"])) == 1
    (tmp_path / "b.md").write_text("ZORVAL\u00c8S\n")
    assert [t.fichier for t in scanner(tmp_path, ["zorvales"])] == ["b.md"]


def test_trouve_un_secret(tmp_path):
    (tmp_path / "a.env").write_text("MISTRAL_API" "_KEY=abcd1234abcd1234abcd1234abcd1234\n")
    assert scanner(tmp_path, [])[0].motif == "secret"


def test_trouve_une_cle_sk(tmp_path):
    (tmp_path / "a.py").write_text('k = "sk' '-abcdefghijklmnopqrstuvwx"\n')
    assert [t.motif for t in scanner(tmp_path, [])] == ["secret"]


def test_secret_trop_court_ignore(tmp_path):
    (tmp_path / "a.py").write_text("API" "_KEY=court\n")
    assert scanner(tmp_path, []) == []


def test_trouve_la_typographie_interdite(tmp_path):
    (tmp_path / "a.md").write_text(f"ok\na {TIRET_LONG} b\nc {TIRET_MOYEN} d\ne {POINT_MEDIAN} f\n")
    assert scanner(tmp_path, []) == [
        Trouvaille("a.md", 2, "typographie"),
        Trouvaille("a.md", 3, "typographie"),
        Trouvaille("a.md", 4, "typographie"),
    ]


def test_ignore_node_modules_et_venv(tmp_path):
    for dossier in ("node_modules", ".venv", ".next", ".git", ".superpowers"):
        (tmp_path / dossier).mkdir()
        (tmp_path / dossier / "x.js").write_text("Zorvalia\n")
    (tmp_path / "docs" / "superpowers").mkdir(parents=True)
    (tmp_path / "docs" / "superpowers" / "spec.md").write_text("Zorvalia\n")
    assert scanner(tmp_path, ["Zorvalia"]) == []


def test_ne_signale_pas_un_mot_courant_contenant_le_nom(tmp_path):
    # entree courte : mot entier (lettres seulement)
    (tmp_path / "a.md").write_text("kemistes et xkemi\n")
    assert scanner(tmp_path, ["Kemi"]) == []
    (tmp_path / "b.md").write_text("chez Kemi, puis (kemi).\n")
    assert [t.fichier for t in scanner(tmp_path, ["Kemi"])] == ["b.md"]
    # entree longue : un mot voisin qui ne la contient pas n'est pas touche
    (tmp_path / "c.md").write_text("valtarctique\n")
    assert scanner(tmp_path, ["Valtar\u00e8s"]) == []


def test_motif_avec_separateurs_aux_bords(tmp_path):
    (tmp_path / "a.py").write_text('p = "/Us' 'ers/quelquun/x"\n')
    assert len(scanner(tmp_path, ["/Us" "ers/"])) == 1


def test_respecte_gitignore(tmp_path):
    subprocess.run(["git", "init", "-q"], cwd=tmp_path, check=True)
    (tmp_path / ".gitignore").write_text("prive.md\n")
    (tmp_path / "prive.md").write_text("Zorvalia\n")
    (tmp_path / "public.md").write_text("Zorvalia\n")
    assert [t.fichier for t in scanner(tmp_path, ["Zorvalia"])] == ["public.md"]


def test_ignore_les_binaires(tmp_path):
    (tmp_path / "a.bin").write_bytes(b"\xff\xfe\x00Zorvalia\x80")
    assert scanner(tmp_path, ["Zorvalia"]) == []


def test_charger_interdits_ignore_commentaires_et_lignes_vides(tmp_path):
    f = tmp_path / "m.txt"
    f.write_text("# commentaire\n\nZorvalia\n  Kemaris  \n")
    assert charger_interdits(f) == ["Zorvalia", "Kemaris"]


def test_charger_interdits_absent(tmp_path):
    assert charger_interdits(tmp_path / "absent.txt") is None


def git(cwd, *args):
    subprocess.run(["git", *args], cwd=cwd, check=True, capture_output=True)


def lancer(*args, cwd):
    # Liste explicitement absente : le test ne depend pas de la liste du poste.
    liste = ["--interdits", str(cwd / "absent.txt")]
    return subprocess.run(
        [sys.executable, str(GARDE), *args, *liste], cwd=cwd, capture_output=True, text=True
    )


def test_cli_code_1_et_ligne_par_trouvaille(tmp_path):
    (tmp_path / "a.md").write_text(f"a {TIRET_LONG} b\n")
    r = lancer(str(tmp_path), cwd=tmp_path)
    assert r.returncode == 1
    assert r.stdout.splitlines() == ["a.md:1: typographie"]


def test_cli_code_0_quand_propre(tmp_path):
    (tmp_path / "a.md").write_text("rien\n")
    assert lancer(str(tmp_path), cwd=tmp_path).returncode == 0


def test_cli_sans_liste_dit_qu_elle_est_absente_mais_controle_le_reste(tmp_path):
    (tmp_path / "a.env").write_text("TO" "KEN=abcd1234abcd1234abcd\n")
    r = lancer(str(tmp_path), cwd=tmp_path)
    assert r.returncode == 1
    assert "a.env:1: secret" in r.stdout
    assert "mots_interdits.txt absent" in r.stderr


# --- correctifs de revue ---------------------------------------------------------------


def test_1_mode_indexes_lit_le_blob_indexe_pas_le_disque(tmp_path):
    git(tmp_path, "init", "-q")
    (tmp_path / "a.md").write_text("vu chez Zorvalia\n")
    git(tmp_path, "add", "a.md")
    (tmp_path / "a.md").write_text("propre\n")
    assert scanner(tmp_path, ["Zorvalia"], indexes=True) == [Trouvaille("a.md", 1, "Zorvalia")]
    assert scanner(tmp_path, ["Zorvalia"]) == []  # le disque, lui, est propre


def test_1_fichier_indexe_puis_supprime_du_disque(tmp_path):
    git(tmp_path, "init", "-q")
    (tmp_path / "a.md").write_text("vu chez Zorvalia\n")
    git(tmp_path, "add", "a.md")
    (tmp_path / "a.md").unlink()
    assert [t.motif for t in scanner(tmp_path, ["Zorvalia"], indexes=True)] == ["Zorvalia"]


def test_2_chiffres_et_tiret_bas_ne_protegent_pas_un_nom(tmp_path):
    for i, texte in enumerate(["zorvalia_key", "ZORVALIA_KEY", "zorvalia2", "ZorvaliaClient"]):
        (tmp_path / f"f{i}.md").write_text(texte + "\n")
    assert len(scanner(tmp_path, ["Zorvalia"])) == 4


def test_2_entree_courte_reste_mot_entier_mais_pas_collee_aux_chiffres(tmp_path):
    (tmp_path / "a.md").write_text("kemi2 kemi_x kemistes\n")
    assert len(scanner(tmp_path, ["Kemi"])) == 1  # une ligne, kemistes n'est pas touche


def test_3_noms_composes_toutes_variantes(tmp_path):
    variantes = [
        "Mont Rovan", "mont-rovan", "mont_rovan", "montrovan", "MontRovan",
        "mont  rovan", "mont \t rovan",
    ]
    for i, v in enumerate(variantes):
        (tmp_path / f"f{i}.md").write_text(f"ref {v} fin\n")
    assert len(scanner(tmp_path, ["Mont Rovan"])) == len(variantes)


def test_3_nom_compose_coupe_par_un_retour_a_la_ligne(tmp_path):
    (tmp_path / "a.md").write_text("ok\nvu chez Mont\nRovan hier\n")
    assert scanner(tmp_path, ["Mont Rovan"]) == [Trouvaille("a.md", 2, "Mont Rovan")]


def test_4_formes_json_yaml_minuscules_et_prefixes(tmp_path):
    cles = {
        "json": '{"api' '_key": "abcd1234abcd1234abcd"}',
        "yaml": "api" "_key: abcd1234abcd1234abcd",
        "bas": "pass" "word = 'abcd1234abcd1234'",
        "passwd": "pass" "wd=abcd1234abcd1234",
        "gh": "x = 'gh" "p_abcdefghijklmnopqrstuvwxyz0123'",
        "aws": "id = AK" "IAABCDEFGHIJKLMNOP",
        "slack": "t = xo" "xb-1234567890-abcdefghij",
        "jwt": "j = ey" "Jabcdefghijkl.abcdefghijkl.sig",
        "pem": "-----BEGIN " "RSA PRIVATE KEY-----",
    }
    for nom, ligne in cles.items():
        (tmp_path / f"{nom}.txt").write_text(ligne + "\n")
    trouves = {t.fichier for t in scanner(tmp_path, []) if t.motif == "secret"}
    assert trouves == {f"{n}.txt" for n in cles}


def test_4_lecture_de_variable_ne_declenche_pas(tmp_path):
    (tmp_path / "a.py").write_text(
        'api' '_key = os.environ["MISTRAL_API_KEY"]\n'
        "def f(api" "_key: str, token" ": str = None): pass\n"
        'k = getenv("MY_SECRET_NAME_LONG")\n'
    )
    assert scanner(tmp_path, []) == []


def test_4_noms_de_fichiers_secrets_bloques(tmp_path):
    for nom in (".env", ".env.local", "cle.pem", "id.key"):
        (tmp_path / nom).write_text("rien\n")
    (tmp_path / ".env.example").write_text("rien\n")
    assert {t.fichier for t in scanner(tmp_path, [])} == {".env", ".env.local", "cle.pem", "id.key"}


def test_5_nom_de_fichier_et_de_dossier_scannes(tmp_path):
    (tmp_path / "zorvalia").mkdir()
    (tmp_path / "zorvalia" / "x.md").write_text("rien\n")
    (tmp_path / "notes-Zorvalia.md").write_text("rien\n")
    assert scanner(tmp_path, ["Zorvalia"]) == [
        Trouvaille("notes-Zorvalia.md", 0, "Zorvalia"),
        Trouvaille("zorvalia/x.md", 0, "Zorvalia"),
    ]


def test_6_decode_utf16_et_latin1(tmp_path):
    (tmp_path / "a.txt").write_bytes("vu chez Zorvalia\n".encode("utf-16"))
    (tmp_path / "b.txt").write_bytes("caf\u00e9 Zorvalia\n".encode("latin-1"))
    assert {t.fichier for t in scanner(tmp_path, ["Zorvalia"])} == {"a.txt", "b.txt"}


def test_6_binaire_signale_dans_ignores(tmp_path):
    (tmp_path / "img.bin").write_bytes(b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x01")
    ignores = []
    assert scanner(tmp_path, ["Zorvalia"], ignores=ignores) == []
    assert ignores == ["img.bin"]


def test_6_cli_liste_les_binaires_sur_stderr(tmp_path):
    (tmp_path / "img.bin").write_bytes(b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x01")
    r = lancer(str(tmp_path), cwd=tmp_path)
    assert r.returncode == 0
    assert "img.bin" in r.stderr


def test_7_fichier_suivi_de_force_dans_un_dossier_ignore_est_verifie(tmp_path):
    git(tmp_path, "init", "-q")
    (tmp_path / ".gitignore").write_text("node_modules/\ndocs/superpowers/\n")
    for d in ("node_modules/p", "docs/superpowers"):
        (tmp_path / d).mkdir(parents=True)
    (tmp_path / "node_modules" / "p" / "x.js").write_text("Zorvalia\n")
    (tmp_path / "docs" / "superpowers" / "spec.md").write_text("Zorvalia\n")
    assert scanner(tmp_path, ["Zorvalia"]) == []  # ignores et non suivis : sautes
    git(tmp_path, "add", "-f", "node_modules/p/x.js", "docs/superpowers/spec.md")
    assert {t.fichier for t in scanner(tmp_path, ["Zorvalia"])} == {
        "node_modules/p/x.js", "docs/superpowers/spec.md",
    }


def test_message_de_commit(tmp_path):
    msg = tmp_path / "MSG"
    msg.write_text("feat: ok\n\nCo-Authored-By: Claude Code <noreply@anthropic.com>\n# commentaire Zorvalia\n")
    assert lancer("--message", str(msg), cwd=tmp_path).returncode == 0
    liste = tmp_path / "liste.txt"
    liste.write_text("Zorvalia\n")
    msg.write_text("feat: pour Zorvalia\n")
    r = subprocess.run(
        [sys.executable, str(GARDE), "--message", str(msg), "--interdits", str(liste)],
        capture_output=True, text=True,
    )
    assert r.returncode == 1
    assert r.stdout == "message de commit:1: Zorvalia\n"


# --- seconde revue -------------------------------------------------------------------


def test_r1_ligne_geante_sans_backtracking(tmp_path):
    import time

    (tmp_path / "min.js").write_text("a-" * 500_000 + "\n")
    debut = time.monotonic()
    assert scanner(tmp_path, ["Zorvalia"]) == []
    assert time.monotonic() - debut < 2


def test_r1_repetition_d_un_nom_de_cle_sans_backtracking(tmp_path):
    import time

    # Chaque « token- » ouvre une recherche : sans borne, elle relit toute la fin de ligne.
    (tmp_path / "a.txt").write_text("token-" * 175_000 + "\n")
    debut = time.monotonic()
    assert scanner(tmp_path, []) == []
    assert time.monotonic() - debut < 5


def test_r2_indexes_hors_depot_git_echoue(tmp_path):
    r = lancer("--indexes", str(tmp_path), cwd=tmp_path)
    assert r.returncode != 0
    assert "git" in r.stderr


def test_r2_erreur_git_leve_une_erreur(tmp_path, monkeypatch):
    import pytest

    from outils import garde_confidentialite as g

    git(tmp_path, "init", "-q")
    (tmp_path / "a.md").write_text("x\n")
    git(tmp_path, "add", "a.md")
    reel = g._git

    def casse(racine, *args):
        return None if args[0] == "show" else reel(racine, *args)

    monkeypatch.setattr(g, "_git", casse)
    with pytest.raises(g.ErreurGit):
        scanner(tmp_path, [], indexes=True)


def test_r3_utf16_sans_bom_dans_les_deux_sens(tmp_path):
    (tmp_path / "be.txt").write_bytes("vu chez Zorvalia\n".encode("utf-16-be"))
    (tmp_path / "le.txt").write_bytes("vu chez Zorvalia\n".encode("utf-16-le"))
    assert {t.fichier for t in scanner(tmp_path, ["Zorvalia"])} == {"be.txt", "le.txt"}


def test_r4_sigle_en_majuscules_dans_un_compose_camelcase(tmp_path):
    (tmp_path / "a.py").write_text("c = XYZClient()\nd = getXYZ()\ne = XYZ_KEY\n")
    assert sorted(t.ligne for t in scanner(tmp_path, ["XYZ"])) == [1, 2, 3]


def test_r4_sigle_ne_touche_pas_les_mots_ordinaires(tmp_path):
    (tmp_path / "a.md").write_text("XYZZY et xyzabc et XYZabc et ABXYZ et XYZA\n")
    assert scanner(tmp_path, ["XYZ"]) == []


def test_entree_sans_lettre_ni_chiffre_est_ignoree(tmp_path):
    (tmp_path / "a.md").write_text("rien\n")
    assert scanner(tmp_path, ["", "--", "=", "///", "  "]) == []
