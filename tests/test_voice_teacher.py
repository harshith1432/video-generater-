"""The parts of our voice model's tools that need no graphics card and no model files."""

import sys
from pathlib import Path

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).parent.parent / "tools/voice_teacher"))
import align
import mio
import recordings
import train
import videos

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
    rows = [{"id": n} for n in range(24)]
    learn, check = train.split(rows)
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
    good = {"behind": 40.0, "like": 0.95, "sure": -0.1, "text": "one two three", "lang": "en", "start": 0, "end": 60}
    rows = [good, good | {"behind": 10.0}, good | {"like": 0.5}, good | {"sure": -2.0}, good | {"text": "hm"}]
    for row in rows:
        row["reason"] = videos.judge(row)
    assert [row["reason"] for row in rows] == ["", "music or noise", "another voice", "words not clear", "words not clear"]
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
