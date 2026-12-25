"""The parts of our voice model's tools that need no graphics card and no model files."""

import json
import sys
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).parent.parent / "tools/voice_teacher"))
import align
import compare
import expression
import listen
import many
import mio
import recordings
import speak
import talking
import train
import tryout
import videos
import voices
import words

DELIVERIES = {"story", "explain", "stress", "question", "wonder", "excited", "thinking", "serious", "calm", "recap"}


def spoken(letters: list[tuple[int, int]], frames: int, symbols: int = 6) -> np.ndarray:
    """Scores of a listener that hears each (frame, symbol) clearly and a blank (0) elsewhere."""
    heard = np.zeros(frames, int)
    for frame, symbol in letters:
        heard[frame] = symbol
    scores = np.full((frames, symbols), 0.01)
    scores[np.arange(frames), heard] = 0.95
    return np.log(scores)


def test_letters_are_found_where_they_were_said():
    spans, quality = align.viterbi(spoken([(3, 1), (6, 2), (9, 2), (14, 5)], 20), [1, 2, 2, 5], blank=0)
    assert [start for start, _ in spans] == [3, 6, 9, 14]
    assert (quality > -0.1).all()


def test_a_word_that_was_not_said_gets_a_bad_score():
    _, quality = align.viterbi(spoken([(3, 1), (14, 5)], 20), [1, 3, 5], blank=0)
    assert quality[1] < -4
    with pytest.raises(ValueError):
        align.viterbi(spoken([], 3), [1, 1, 2], blank=0)


def test_word_times_reach_to_the_real_edges_of_the_sound():
    rate = 16000
    audio = np.zeros(2 * rate)
    noise = np.random.default_rng(0).normal(0, 0.2, 2 * rate)
    for start, end in ((0.30, 0.70), (1.00, 1.50)):
        audio[int(start * rate) : int(end * rate)] = noise[int(start * rate) : int(end * rate)]
    spans = [(19, 19), (30, 30), (54, 54), (65, 65)]  # 20 ms frames: letters are heard a little inside the words
    times, sure = align.word_times(spans, np.zeros(4), [0, 0, 1, 1], 2, 0.02, 2.0, audio, rate)
    assert times[0] == pytest.approx((0.30, 0.70), abs=0.03)
    assert times[1] == pytest.approx((1.00, 1.50), abs=0.03)
    assert not np.isnan(sure).any()


def test_prompt_keeps_indian_vowel_signs_and_marks():
    words = [{"text": "ಇದು", "stress": False, "pause_after": 0.25}, {"text": "ಸ್ಟ್ರಿಂಗ್!", "stress": True}]
    assert mio.prompt(words, "excited") == "ಇದು, *ಸ್ಟ್ರಿಂಗ್*! <happy>"
    assert mio.prompt(words, "thinking") == "ಇದು, *ಸ್ಟ್ರಿಂಗ್*!"
    assert mio.prompt(words, "thinking", frozenset(["thinking"])).endswith("<thinking>")
    assert mio.split_word("है।") == ("", "है", "।")


def test_recording_lines_cover_every_delivery_in_every_language():
    from videogen.lesson import parse_marks

    for language in recordings.LANGUAGES:
        found = recordings.sections(language)
        assert set(found) == DELIVERIES
        for lines in found.values():
            assert len(lines) == 8
            for line in lines:
                assert any(word["stress"] for word in recordings.marked_words(line))
                assert [w["text"] for w in recordings.marked_words(line)] == [w.text for w in parse_marks(line)]


def test_a_clear_take_wins():
    rate, times = 1000, [(0.1, 0.5), (0.5, 1.2)]
    words = [{"text": "so"}, {"text": "this", "stress": True}]
    audio = np.concatenate([np.full(500, 0.1), np.full(700, 0.3), np.zeros(100)])
    good = mio.judge(audio, rate, words, times, np.array([-0.1, -0.1]), True)
    assert good > mio.judge(audio, rate, words, times, np.array([-0.1, -3.0]), True)
    assert good > mio.judge(audio, rate, words, times, np.array([-0.1, -0.1]), False)
    assert good > mio.judge(audio[::-1], rate, words, times, np.array([-0.1, -0.1]), True)  # the wrong word is loud


def test_long_recordings_are_cut_between_lines():
    times = [(1.0, 1.5), (1.6, 2.0), (3.0, 3.4), (3.5, 4.0)]
    spans = recordings.cut(times, [2, 2], 6.0)
    assert spans[0] == pytest.approx((0.75, 2.25))
    assert spans[1] == pytest.approx((2.75, 4.25))


def test_training_continues_with_the_newest_finished_save(tmp_path):
    for step, finished in ((25, True), (50, True), (75, False)):
        folder = tmp_path / f"step_{step:05d}"
        folder.mkdir()
        if finished:
            (folder / "done").touch()
    assert train.newest(tmp_path).name == "step_00050"
    assert train.order_of(10, 3) == train.order_of(10, 5)[:30]
    rows = [{"id": str(n)} for n in range(24)]
    learn, check = train.split(rows, tmp_path)
    assert len(check) == 2 and not {r["id"] for r in learn} & {r["id"] for r in check}


RATE = 16000


def talk(seconds: float, level: float = 0.2, seed: int = 0) -> np.ndarray:
    """Noise that swells and pauses five times a second, like syllables."""
    t = np.arange(int(seconds * RATE)) / RATE
    return np.random.default_rng(seed).normal(0, level, len(t)) * np.clip(np.sin(2 * np.pi * 2.5 * t), 0, 1)


def test_videos_are_split_at_pauses_and_never_too_long():
    audio = np.concatenate([talk(5), np.zeros(RATE), talk(1), np.zeros(RATE), talk(30)])
    found = videos.pieces(audio, RATE)
    assert found[0] == pytest.approx((0, 5), abs=0.25)
    assert all(videos.SHORTEST <= end - start <= videos.LONGEST for start, end in found)
    assert not any(6 < start < 7 for start, _ in found)  # one second is too short
    assert sum(end - start for start, end in found) > 32
    assert videos.pieces(np.zeros(0), RATE) == []


def test_music_behind_the_voice_is_noticed():
    voice = talk(6)
    music = 0.03 * np.sin(2 * np.pi * 440 * np.arange(len(voice)) / RATE)
    assert videos.behind(voice, RATE) > videos.QUIET_BEHIND
    assert videos.behind(voice + music, RATE) < videos.QUIET_BEHIND


def test_words_and_language_are_read_from_letters():
    names = {0: "", 1: "ಸ", 2: "ರ", 3: "|"}
    scores = np.log(np.full((6, 4), 0.01))
    for frame, letter in enumerate([1, 1, 0, 3, 2, 2]):
        scores[frame, letter] = np.log(0.97)
    text, sure = videos.greedy(scores, 0, names)
    assert text == "ಸ ರ" and sure > -0.1
    assert [videos.language_of(t) for t in ("ಸರಿ ok", "ठीक है", "all good", "...")] == ["kn", "hi", "en", None]


def test_pieces_are_left_out_for_a_clear_reason():
    good = {
        "behind": 40.0,
        "like": 0.95,
        "weakest": 0.9,
        "sure": -0.1,
        "text": "one two three",
        "lang": "en",
        "start": 0,
        "end": 60,
    }
    rows = [
        good,
        good | {"behind": 10.0},
        good | {"like": 0.5},
        good | {"weakest": 0.6},
        good | {"sure": -2.0},
        good | {"text": "hm"},
    ]
    for row in rows:
        row["reason"] = videos.judge(row)
    assert [row["reason"] for row in rows] == [
        "",
        "music or noise",
        "another voice",
        "perhaps a second voice",
        "words not clear",
        "words not clear",
    ]
    assert "Good speech: 1.0 minutes" in videos.report(rows)


def test_zip_files_are_unpacked_only_into_their_own_folder(tmp_path):
    import zipfile

    with zipfile.ZipFile(tmp_path / "takeout.zip", "w") as pack:
        pack.writestr("Takeout/YouTube/videos/one.mp4", b"video")
        pack.writestr("../../outside.mp4", b"video")
        pack.writestr("Takeout/history.html", b"private")
    names = sorted(file.relative_to(tmp_path).as_posix() for file in videos.unpack(tmp_path))
    assert names == ["unpacked/one.mp4", "unpacked/outside.mp4"]
    assert not list(tmp_path.rglob("history.html"))


def test_stress_is_found_in_the_sound():
    words, times = ["so", "this", "is", "gold", "here"], [(n * 0.4, n * 0.4 + 0.3) for n in range(5)]
    audio = np.random.default_rng(1).normal(0, 0.05, 2 * RATE)
    times[3] = (1.2, 1.58)
    audio[int(1.2 * RATE) : int(1.58 * RATE)] *= 6
    assert videos.stressed(audio, RATE, words, times) == [False, False, False, True, False]


def test_only_learned_ways_of_speaking_are_used():
    rows = [{"text": "one *two* <thinking>"}, {"text": "from a video."}]
    assert train.tags_in(rows) == ["thinking"]


def test_a_short_word_from_someone_else_is_noticed():
    class Ear:
        def print_of(self, part):
            other = float(np.mean(part > 0.5))
            return np.array([1 - other, other])

    mine = np.zeros(10 * RATE)
    both = mine.copy()
    both[7 * RATE : 8 * RATE] = 1
    wanted = np.array([[1.0, 0.0]])
    assert videos.likeness(Ear(), mine, wanted) == (1.0, 1.0)
    whole, weakest = videos.likeness(Ear(), both, wanted)
    assert whole >= videos.SAME_VOICE and weakest < videos.SAME_VOICE - videos.SHORT_PART


def test_the_listening_page_has_the_doubtful_pieces_and_near_misses():
    base = {"lang": "en", "file": "<a>.mp4", "text": "hello & more", "start": 0, "end": 5}
    rows = [base | {"id": f"g{n}", "like": 0.95, "weakest": 0.8 + n / 1000, "behind": 60 - n, "reason": ""} for n in range(40)]
    rows += [base | {"id": f"b{n}", "like": n / 20, "weakest": 0.1, "behind": 30, "reason": "another voice"} for n in range(12)]
    rows.append(base | {"id": "m", "like": 0.0, "weakest": 0.0, "behind": 9, "reason": "music or noise"})
    chosen = [row["id"] for row in videos.to_hear(rows)]
    assert chosen[:10] == [f"g{n}" for n in range(10)] and chosen[-8:] == [f"b{n}" for n in range(11, 3, -1)]
    assert chosen[10:18] == [f"g{n}" for n in range(39, 31, -1)]  # the loudest background
    assert len(chosen) == len(set(chosen)) and "m" not in chosen
    text = videos.page(videos.to_hear(rows), dict.fromkeys(chosen, b"sound"))
    assert text.count("<audio") == len(chosen) and "&lt;a&gt;.mp4" in text


def test_long_lines_can_be_aligned():
    targets = [1 + n % 3 for n in range(100)]  # more than 127 places on the path
    scores = np.full((300, 4), -9.0)
    for n, letter in enumerate(targets):
        scores[3 * n : 3 * n + 2, letter] = scores[3 * n + 2, 0] = 0.0
    spans, _ = align.viterbi(scores, targets, 0)
    assert spans[-1] == (297, 298)


def test_the_limit_follows_the_languages_of_the_sample():
    def at(*degrees):
        return np.array([[np.cos(np.radians(d)), np.sin(np.radians(d))] for d in degrees])

    assert videos.limit(at(0, 5, 10)) == videos.SAME_VOICE
    assert videos.limit(at(0, 5, 40)) == videos.LOWEST
    assert videos.limit(at(0, 5, 34)) == pytest.approx(np.cos(np.radians(29)) - 0.02)
    english = {"behind": 40.0, "like": 0.8, "weakest": 0.76, "sure": -0.1, "text": "one two three"}
    assert videos.judge(english) == "another voice" and videos.judge(english, 0.79) == ""


def test_words_are_used_only_when_two_models_agree():
    rough = "this is my vice so basicully i'm giving this vice"
    good = "This is my voice, so basically I'm giving this voice."
    assert words.agreement(rough, good) > 0.8
    assert words.agreement("ಸೋ ನಾನಿವಾಗ ನಂದು", "सो नानिवाग नंदु") > 0.9  # the same sounds in other letters
    assert words.agreement(good, "ಸೋ ನಾನಿವಾಗ") == 0
    assert words.text_of([{"text": " one\n two "}]) == "one two"
    rows = [{"id": name, "text": rough, "lang": "kn"} for name in "abcd"]
    heard = {"a": {"text": good, "agree": 0.9}, "b": {"text": "no", "agree": 0.1}, "c": {"text": good, "agree": 0.9}}
    heard = {name: found | {"langs": ["en"]} for name, found in heard.items()}
    found = videos.chosen_words(rows, heard, {"c": "", "b": "ಸರಿ"})
    assert [(row["id"], row["text"], row["lang"]) for row in found] == [("a", good, "en"), ("b", "ಸರಿ", "kn")]


def test_the_language_needs_both_models():
    assert words.language(1.0, "hi") == "kn"  # Kannada speech in Hindi letters
    assert [words.language(0.45, letters) for letters in ("en", "hi", "kn", None)] == ["en", "hi", "?", "?"]
    assert words.language(0.7, "hi") == "?"
    assert [len(part) / RATE for part in words.stretches(np.zeros(9 * RATE), RATE)] == [4, 4, 4, 4]
    assert [len(part) / RATE for part in words.stretches(np.zeros(3 * RATE), RATE)] == [3]


def test_english_may_have_a_few_odd_stretches():
    assert [
        words.spoken(list_) for list_ in (["kn"] * 3, ["en", "en", "?", "en"], ["en"] * 5 + ["hi"], ["kn", "?", "en", "en"])
    ] == ["kn", "en", "en", "en"]
    assert [words.spoken(list_) for list_ in (["kn", "kn", "en"], ["hi", "hi", "kn"], ["en", "en", "kn", "kn"], ["?"], [])] == [
        None
    ] * 5
    assert words.good({"text": "a", "agree": 0.7, "langs": ["en", "en"]})
    assert not words.good({"text": "a", "agree": 0.7, "langs": ["en", "en", "?"]})
    assert words.good({"text": "a", "agree": 0.5, "langs": ["kn", "kn"]}) and not words.good(
        {"text": "a", "agree": 0.5, "langs": ["en"]}
    )
    assert words.joined("that s it I don t know I m here") == "that's it I don't know I'm here"


def test_the_page_to_check_has_every_kind_of_doubt():
    rows, done = [], {}
    for n in range(60):
        name = ("en", "kn")[n % 2]
        rows.append({"id": f"p{n}", "weakest": 0.8 + (n * 7 % 60) / 1000, "behind": 20 + n, "text": "rough"})
        done[f"p{n}"] = {"text": "</script> text", "agree": 0.4 if name == "kn" and n > 30 else 0.9, "langs": [name] * 3}
    chosen = words.to_check(rows, done, ["p50", "gone"])
    assert chosen[0]["id"] == "p50" and len({row["id"] for row in chosen}) == len(chosen) == 17
    assert sum(done[row["id"]]["agree"] == 0.4 for row in chosen) == 5
    text = words.check_page(chosen, {row["id"]: b"sound" for row in chosen})
    assert text.count("</script>") == 1 and "Copy answers" in text
    script = text.split("<script>")[1]
    assert 'join("\\n")' in script and "\n" not in script.split('join("')[2].split('")')[0]


def test_the_melody_of_a_voice_is_measured():
    time = np.arange(2 * compare.RATE) / compare.RATE
    flat = sum(0.1 / n * np.sin(2 * np.pi * 120 * n * time) for n in (1, 2, 3))
    assert abs(np.median(compare.pitch_of(flat)) - 120) < 3
    swing = np.cumsum(120 * 2 ** (np.sin(2 * np.pi * time) / 3)) / compare.RATE  # four semitones up and down
    lively = sum(0.1 / n * np.sin(2 * np.pi * n * swing) for n in (1, 2, 3))
    one, other = compare.way_of_speaking(flat, "ab cd"), compare.way_of_speaking(lively, "ab cd")
    assert one["pitch"] < 0.5 and 6 < other["pitch"] < 9 and one["speed"] == 2


def test_each_run_is_compared_at_its_best_and_last_save(tmp_path):
    for step, check in ((25, 7.2), (50, 7.0), (75, 7.1)):
        folder = tmp_path / f"runs/v1/step_{step:05d}"
        folder.mkdir(parents=True)
        (folder / "done").write_text(json.dumps({"check": check}))
    assert list(compare.saves_to_try(tmp_path, ["v1"])) == ["untrained", "v1/step_00050", "v1/step_00075"]
    assert list(listen.versions(tmp_path, "v1/step_00050")) == ["untrained", "v1/step_00050"]


def test_the_blind_page_does_not_tell_which_voice_is_which():
    takes = [{"letter": letter, "sound": "AAAA"} for letter in "AB"]
    text = listen.listening_page("t", [{"id": "en_0", "text": "</script>", "takes": takes}])
    assert text.count("</script>") == 1 and "untrained" not in text and "__" not in text and 'join("\\n")' in text


def test_kept_lines_stay_kept_when_recordings_are_added(tmp_path):
    old = [{"id": f"v{n}"} for n in range(30)]
    learned, kept = train.split(old, tmp_path)
    assert [row["id"] for row in kept] == ["v5", "v17", "v29"] and len(learned) == 27
    more, held = train.split([{"id": f"a{n}"} for n in range(12)] + old, tmp_path)
    assert [row["id"] for row in held] == ["a5", "v5", "v17", "v29"] and len(more) == 38


def test_the_name_of_a_recording_tells_its_language():
    assert words.told("Hindi_free.ogg") == "hi" and words.told("WhatsApp video.mp4") is None
    assert words.told("hindi.mp4") is None and words.told("Setu hindi_x.mp4") is None


def test_pauses_vary_and_follow_small_words():
    read = tryout.spoken_words("Okay, *so* look. | And then || it *really floats* here.")
    assert [word["text"] for word in read] == ["Okay,", "so", "look.", "And", "then", "it", "really", "floats", "here."]
    assert [word["stress"] for word in read] == [False, True, False, False, False, False, True, True, False]
    assert [word["pause_after"] for word in read] == [0, 0, 0.25, 0, 0.5, 0, 0, 0, 0]
    many = [speak.natural_pauses(read, f"line {n}") for n in range(40)]
    assert many[0] == speak.natural_pauses(read, "line 0") and len({line[4]["pause_after"] for line in many}) > 20
    assert all(0.4 <= line[4]["pause_after"] <= 0.63 for line in many)
    assert 8 < sum(line[3]["pause_after"] > 0 for line in many) < 32  # after "And", now and then
    assert not any(line[place]["pause_after"] for line in many for place in (1, 5, 6, 7, 8))


def test_a_high_and_a_low_clean_voice_are_chosen():
    names = [f"kn/knf_{speaker:05d}_{line:011d}.wav" for speaker in range(3) for line in range(10 + 10 * speaker)]
    assert list(voices.by_speaker([*names, "line_index.tsv"])) == ["knf_00001", "knf_00002"]
    found = voices.two_voices([{"pitch": 180 + n, "behind": 60 - n, "speaker": n} for n in range(12)])
    assert [one["speaker"] for one in found] == [5, 0]


def test_the_page_of_the_new_voices_is_one_file():
    takes = [{"id": "woman_1_en", "language": "English", "sound": "AAAA"}]
    text = tryout.try_page("t", [{"title": "</script>", "takes": takes}])
    assert text.count("</script>") == 1 and "__" not in text and 'join("\\n")' in text


def test_pauses_are_found_between_the_words():
    quiet = np.random.default_rng(1).normal(0, 0.002, int(0.5 * RATE))
    voice = np.random.default_rng(2).normal(0, 0.2, 2 * RATE)
    audio = np.concatenate([voice[: int(1.5 * RATE)], quiet, voice, quiet[: RATE // 10], voice])
    (start, end), *more = talking.silences(audio, RATE)
    assert abs(start - 1.5) < 0.05 and abs(end - 2.0) < 0.05 and not more
    assert talking.around([(1.5, 2.0)], ["a", "so", "b"], [(0, 0.7), (0.8, 1.5), (2.0, 3.0)]) == [("so", "b")]


def test_a_way_of_speaking_is_read_from_its_name():
    assert compare.way_of("untrained at 1.2") == (1.2, "") and compare.way_of("v1/step_00025") == (0.8, "")
    assert compare.way_of("untrained at 0.8 <happy>") == (0.8, "<happy>")


def test_the_apps_voices_get_a_complete_order(tmp_path):
    assert set(voices.MADE_UP) == {"woman_1", "woman_2", "man_1", "man_2"}
    for voice, language in voices.MADE_UP.values():
        order = voices.lines_to_say(tmp_path, voice, language, tmp_path)
        assert order["voice"] == voice and len({line["wav"] for line in order["lines"]}) == 4
        assert all({"text", "stress", "pause_after"} == set(word) for line in order["lines"] for word in line["words"])


def test_files_are_spread_over_the_whole_set():
    names = [name for _, name in many.files_of("kn")]
    assert len(set(names)) == 24 and names[0].endswith("00000-of-00061.parquet") and names[-1].endswith("00060-of-00061.parquet")
    assert len({name for _, name in many.files_of("hi")}) == 24 and len(many.files_of("en")) == 3


def test_texts_keep_fillers_and_lose_marks():
    assert (
        many.clean(many.without_marks("{F Uh, } [ I, + I ] think {D you know, } that's it. /"))
        == "Uh, I, I think you know, that's it."
    )
    assert many.clean("ಸೊ ಇದು ತುಂಬಾ ಚೆನ್ನಾಗಿದೆ.") == "ಸೊ ಇದು ತುಂಬಾ ಚೆನ್ನಾಗಿದೆ."
    assert not many.clean("we paid 200 for all of it") and not many.clean("so [laughter] that was it then")


def test_lively_clear_unscripted_clips_are_chosen():
    row = {"text": "a b c d", "duration": 10.0, "scenario": "Extempore", "lang": "kn"}
    rows = [row | {"id": f"r{n}", "lively": n / 1000, "speaker": f"s{n % 50}"} for n in range(1000)]
    bad = [{"scenario": "Read"}, {"duration": 30.0}, {"text": ""}]
    rows += [row | {"id": f"bad{n}", "lively": 0.7, "speaker": "x"} | change for n, change in enumerate(bad)]
    chosen = many.choose(rows, 1.0)
    assert sum(one["duration"] for one in chosen) == 3600 and not any(one["id"].startswith("bad") for one in chosen)
    assert all(0.49 < one["lively"] < 0.98 for one in chosen)
    alone = many.choose([one | {"speaker": "same"} for one in rows], 1.0)
    assert sum(one["duration"] for one in alone) == 600


def test_everyday_words_are_told_from_book_words():
    assert many.everyday("ಸೊ ಇವಾಗ ನಾವು ಹೋಗ್ತೀವಿ ಅಲ್ವಾ", "kn") == 4 and many.everyday("ಅವರು ಪುಸ್ತಕವನ್ನು ಓದುತ್ತಾರೆ ಎಂದು", "kn") == -3
    assert many.everyday("मतलब वो ऐसे नहीं करता", "hi") == 3 and many.everyday("यह पुस्तक तथा वह लेख", "hi") == -3
    row = {"duration": 10.0, "scenario": "Extempore", "lang": "hi", "speaker": "a", "lively": 0.2}
    rows = [row | {"id": str(n), "text": "वो मतलब ऐसे था" if n % 2 else "यह वह तथा था"} for n in range(20)]
    assert all("मतलब" in one["text"] for one in many.choose(rows, 100 / 3600))
    for language, lines in tryout.EVERYDAY.items():
        assert sum(many.everyday(line.replace("*", ""), language) for _, line in lines) >= 5


def test_a_blend_is_read():
    assert voices.blend_of("woman_1=woman_2:0.4") == ("woman_1", "woman_2", 0.4)
    with pytest.raises(SystemExit):
        voices.blend_of("woman_1=woman_2")


def test_only_finished_sentences_get_a_full_stop():
    assert many.ending("ನೀರು ಬೇಗ ಆರುತ್ತೆ", "kn") == "." and many.ending("ಒಂದು ರೀತಿಯ ಸುಲಿಗೆಯೇ ಆಗಿದೆ ಅಂದರೆ", "kn") == ","
    assert many.ending("बहुत अच्छा लग रहा है", "hi") == "." and many.ending("अगर जो ऑर्डर करना है तो", "hi") == ","
    assert many.ending("so this is it", "en") == "."


def test_a_calmer_everyday_clip_comes_before_a_lively_formal_one():
    row = {"duration": 10.0, "scenario": "Extempore", "lang": "kn"}
    texts = ["ಸೊ ಇವಾಗ ಹೋಗ್ತೀವಿ ಅಲ್ವಾ", "ಅವರು ಪುಸ್ತಕವನ್ನು ಓದುತ್ತಾರೆ ಎಂದು", "ನಮ್ಮ ಊರು ತುಂಬಾ ಚೆನ್ನಾಗಿದೆ"]
    rows = [row | {"id": str(n), "speaker": str(n), "text": texts[n % 3], "lively": n / 60} for n in range(60)]
    chosen = many.choose(rows, 1.0)
    kinds = [texts.index(one["text"]) for one in chosen]
    assert 1 not in kinds and kinds == sorted(kinds) and min(one["lively"] for one in chosen if one["text"] == texts[0]) < 0.4


def test_an_important_word_is_higher_and_the_times_follow_the_pace():
    if not expression.possible():
        pytest.skip("this ffmpeg cannot change the pitch")
    rate, words = 24000, [{"text": "a"}, {"text": "b", "stress": True}, {"text": "c"}]
    tone = np.sin(2 * np.pi * 150 * np.arange(3 * rate) / rate) * 0.2
    marks = [(0.0, 1.0), (1.0, 2.0), (2.0, 3.0)]
    out, times = expression.shape(tone, rate, words, marks, "thinking")
    pace = expression.FEELINGS["thinking"]["pace"]
    assert abs(len(out) / rate - 3 / pace) < 0.05 and times[1] == (1 / pace, 2 / pace)

    def pitch(at: float) -> float:
        part = out[int(at * rate) : int(at * rate) + rate // 4]
        return np.argmax(np.abs(np.fft.rfft(part * np.hanning(len(part)), 2**17))) * rate / 2**17

    assert pitch(0.4 / pace) == pytest.approx(150 * 2 ** (-0.8 / 12), rel=0.03)  # half a semitone
    assert pitch(1.4 / pace) == pytest.approx(150 * 2 ** (0.7 / 12), rel=0.03)


def test_every_way_of_speaking_has_a_feeling():
    from voice_shared import DELIVERY

    assert set(expression.FEELINGS) == set(DELIVERY)
    flat, moving = np.full(50, 120.0), 120 * 2 ** (np.sin(np.arange(50)) / 2)
    assert expression.lively(flat, np.zeros(50)) == 0 < expression.lively(moving, np.sin(np.arange(50)))


def test_english_is_never_told_a_feeling_the_model_does_not_know():
    assert expression.feel("wonder", "kn") == "<surprise>" and expression.feel("wonder", "en") == "<happy>"
    assert expression.feel("question", "en") == "" and expression.feel("excited", "en") == "<happy>"
    assert "<surprise>" not in {expression.feel(delivery, "en") for delivery in DELIVERIES}


def test_a_thought_runs_on_until_its_sentence_ends():
    words = [{"text": "It", "pause_after": 0.25}, {"text": "shines.", "pause_after": 0.25}, {"text": "This", "pause_after": 0.5}]
    assert [word["pause_after"] for word in speak.flowing(words, "explain")] == [0, 0.25, 0.5]
    assert [word["pause_after"] for word in speak.flowing(words, "stress")] == [0.25, 0.25, 0.5]


def test_kannada_has_feeling_and_english_is_steady(monkeypatch, tmp_path):
    monkeypatch.setattr(speak, "Voice", lambda *_, **__: SimpleNamespace(rate=24000))
    monkeypatch.setattr(expression, "possible", lambda: True)
    assert speak.Speaker(tmp_path, "woman_1", "kn").expressive
    assert not speak.Speaker(tmp_path, "woman_1", "en").expressive and not speak.Speaker(tmp_path, "woman_1", "hi").expressive
    assert speak.Speaker(tmp_path, "woman_1", "en", expressive=True).expressive
