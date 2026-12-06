"""The UI scale a user may choose, and what each choice is worth.

Read by both shells: Tk's `ui.scaling` scales its distances and fonts by
the factor, and the Qt shell hands it to Qt as `QT_SCALE_FACTOR`. No
imports, so either can read it before anything else loads.

200% is the one whole multiple: every pixel doubles with no remainder.
"""

SCALE_CHOICES = ("100%", "125%", "150%", "175%", "200%")
DEFAULT_SCALE = "100%"


def parse(word):
    """The factor a choice word is worth: `200%` -> 2, `125%` -> 1.25.

    A whole factor comes back as an int, so 100% and 200% compute
    exactly as they always have. Anything this build does not offer is
    1: a settings file carrying an unknown scale draws at the size
    everything is measured at rather than stopping the launch.
    """
    spelled = str(word).strip()
    if spelled not in SCALE_CHOICES:
        return 1
    value = int(spelled.rstrip("%")) / 100
    return int(value) if value.is_integer() else value
