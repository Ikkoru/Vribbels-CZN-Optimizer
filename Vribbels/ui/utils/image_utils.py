"""Item art as Tk images: `icon_art`'s PIL compositing, at the UI scale
(`icon_size`), turned into `PhotoImage`s.

**A pale edge around one of these icons is the WIDGET's, not the
asset's.** `tk.Label` defaults to a 2px border and a pixel of padding,
so the label carries no border at the call site; `icon_art` flattens
the icon onto the panel colour before Tk sees it.
"""

from PIL import Image, ImageTk

# The compositing and its levers, toolkit-free; the private names too,
# which `check_expiry_captions` reads off this module.
from icon_art import (  # noqa: F401
    BADGE_BORDER, BADGE_FILL, BADGE_FONT_RATIO, BADGE_MARGIN_RATIO,
    BADGE_PADDING_RATIO, BADGE_TEXT, CAPTION_BAND, CORNER_FONT_FILE,
    CORNER_MARGIN_RATIO, CORNER_PADDING_RATIO, ICON_NATIVE_SIZE, IMAGES_DIR,
    PLATE_NATIVE_SIZE, RARITY_DIR, RARITY_PLATE_RATIO, SHARPEN, _art,
    _art_on_disk, _badged, _flattened, _font, _frame_rect, _image, _image_at,
    _ink, _label_box, _plate_side, _plated, _resample, _resized,
    badge_image, blank_image, icon_image, plate_image, preload_images)
import icon_art

from .. import scaling


def icon_size():
    """The drawn size at the ACTIVE scale: the native one times the UI
    scale (`icon_art`'s resampling says how it gets there).

    **A function, not a constant.** The scale is fixed in `main` and
    this module is imported before that runs, so a constant computed at
    import time would hold the 100% size for every run -- and the icons
    would stay native while everything around them doubled.
    """
    return scaling.px(ICON_NATIVE_SIZE)


def preload_art(pairs, size=None):
    """`icon_art.preload_art` at the active scale's icon size."""
    icon_art.preload_art(pairs, icon_size() if size is None else size)


def create_badge(name, height, background):
    """The picture `name` under `IMAGES_DIR` at `height` pixels, its
    shape kept, flattened onto `background`: a link drawn as an image
    rather than a button. None if the file cannot be read."""
    try:
        return ImageTk.PhotoImage(badge_image(name, height, background))
    except OSError:
        return None


def create_blank_icon(background, size=None):
    """An icon's size of `background` and nothing else, as a PhotoImage.

    What an icon label holds until its art is drawn: a label asks for
    its image's size, so a blank the size of an icon lays the tab out
    exactly as the icons will.
    """
    size = tuple(icon_size() if size is None else size)
    return ImageTk.PhotoImage(Image.new("RGB", size, background))


def create_icon_with_quantity(icon_path: str, quantity: int,
                              size=None, background=None,
                              plate_path=None, corner_text="",
                              corner_font_px=0, corner_fill=None):
    """`icon_art.icon_image` as a PhotoImage ready for a Label, at the
    active scale by default; None if the file could not be read."""
    size = tuple(icon_size() if size is None else size)
    try:
        return ImageTk.PhotoImage(icon_image(
            icon_path, quantity, size, background, plate_path, corner_text,
            corner_font_px, corner_fill))
    except Exception as e:
        print(f"Error creating icon: {e}")
        return None


def create_plate_icon(plate_path, size=None, background=None):
    """`icon_art.plate_image` as a PhotoImage, at the active scale by
    default; None if the plate could not be read."""
    size = tuple(icon_size() if size is None else size)
    try:
        return ImageTk.PhotoImage(plate_image(plate_path, size, background))
    except Exception as e:
        print(f"Error creating plate icon: {e}")
        return None
