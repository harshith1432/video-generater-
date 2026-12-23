"""Words the pictures use by themselves, in each language."""

LABELS: dict[str, dict[str, str]] = {
    "sun": {"en": "Sun", "kn": "ಸೂರ್ಯ"},
    "earth": {"en": "Earth", "kn": "ಭೂಮಿ"},
    "moon": {"en": "Moon", "kn": "ಚಂದ್ರ"},
    "sunlight": {"en": "Sunlight", "kn": "ಸೂರ್ಯನ ಬೆಳಕು"},
    "not_to_scale": {"en": "Not to scale", "kn": "ಅಳತೆಗೆ ತಕ್ಕಂತಿಲ್ಲ"},
    "our_view": {"en": "What we see from Earth", "kn": "ಭೂಮಿಯಿಂದ ಕಾಣುವುದು"},
    "always_half": {"en": "Half is always lit", "kn": "ಅರ್ಧ ಭಾಗ ಯಾವಾಗಲೂ ಬೆಳಗಿರುತ್ತದೆ"},
    "bright_half": {"en": "Bright half", "kn": "ಬೆಳಗಿದ ಅರ್ಧ"},
    "dark_half": {"en": "Dark half", "kn": "ಕತ್ತಲೆಯ ಅರ್ಧ"},
    "new_moon": {"en": "New moon", "kn": "ಅಮಾವಾಸ್ಯೆ"},
    "crescent": {"en": "Crescent", "kn": "ಬಾಲಚಂದ್ರ"},
    "first_quarter": {"en": "First quarter", "kn": "ಮೊದಲ ಪಾದ"},
    "full_moon": {"en": "Full moon", "kn": "ಹುಣ್ಣಿಮೆ"},
    "last_quarter": {"en": "Last quarter", "kn": "ಕೊನೆಯ ಪಾದ"},
    "cycle_days": {"en": "29.5 days", "kn": "29.5 ದಿನ"},
    "shadow": {"en": "Earth's shadow", "kn": "ಭೂಮಿಯ ನೆರಳು"},
    "eclipse": {"en": "Lunar eclipse", "kn": "ಚಂದ್ರಗ್ರಹಣ"},
    "lamp_is_sun": {"en": "Lamp = Sun", "kn": "ದೀಪ = ಸೂರ್ಯ"},
    "ball_is_moon": {"en": "Ball = Moon", "kn": "ಚೆಂಡು = ಚಂದ್ರ"},
    "you_see": {"en": "What you see", "kn": "ನಿಮಗೆ ಕಾಣುವುದು"},
}


def label(name: str, language: str) -> str:
    texts = LABELS[name]
    if language not in texts:
        raise ValueError(f"The picture label '{texts['en']}' has no {language} text yet. Add it in visuals/labels.py.")
    return texts[language]
