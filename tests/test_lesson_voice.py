from videogen import settings


def test_lessons_get_different_people_and_keep_them(tmp_path, monkeypatch):
    monkeypatch.setenv("VIDEOGEN_HOME", str(tmp_path))
    assert settings.lesson_voice("moon") == ""
    for name in ("woman_1", "man_1", "man_1b"):
        home = tmp_path / "voices" / "teacher" / "voices" / name
        home.mkdir(parents=True)
        (home / "speaker.pt").touch()
    found = [settings.lesson_voice(f"lesson_{n}") for n in range(40)]
    assert set(found) == {"woman_1", "man_1b"} and 10 < found.count("woman_1") < 30
    assert found[7] == settings.lesson_voice("lesson_7")
    assert settings.voice_name("man_1b") == "Man 1, calmer" and settings.voice_name("woman_2") == "Woman 2"
