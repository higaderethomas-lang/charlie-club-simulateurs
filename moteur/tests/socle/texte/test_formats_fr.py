def test_date_courte_depuis_une_date_ou_une_chaine_iso():
    from datetime import date, datetime

    from calculateurs_charlie.texte.formats_fr import date_courte

    assert date_courte(date(2026, 10, 6)) == "06/10/2026"
    assert date_courte(datetime(2026, 1, 2, 9, 30)) == "02/01/2026"
    assert date_courte("2026-10-06T08:00:00") == "06/10/2026"
    assert date_courte("bientôt") == "bientôt"
    assert date_courte(None) == ""


def test_l_age_dit_vaut_un_an():
    from datetime import date

    from calculateurs_charlie.texte.formats_fr import AgeDit, age_dit_vieilli

    assert age_dit_vieilli(12, "2026-10-13", date(2026, 10, 15)) == AgeDit(12, 12)
    assert age_dit_vieilli(12, "2025-10-16", date(2026, 10, 15)) == AgeDit(12, 12)
    assert age_dit_vieilli(12, "2025-10-15", date(2026, 10, 15)) == AgeDit(13, 14)
