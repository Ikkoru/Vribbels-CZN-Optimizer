"""Item art as Qt pixmaps: `icon_art`'s compositing, drawn at the
device pixel ratio of the widget that shows it.

An icon is `icon_art.ICON_NATIVE_SIZE` in LOGICAL pixels at every
scale, as every other distance in the Qt build is: the art is
composited at that size times the ratio, in device pixels, and the
pixmap carries the ratio, so Qt paints it one image pixel to one
screen pixel. At a ratio of 2 the art is the native one doubled by
nearest neighbour; between 1 and 2 it is resampled, as the Tk build's
is at the same scale (`icon_art._resized`).

**A pixmap is drawn for one ratio.** A window moved to a monitor of
another scale changes its widgets' ratio, and what shows art draws it
again then (`ItemIcon.changeEvent`'s owner, `MaterialsTab.event`).
"""

import functools
from pathlib import Path

from PySide6.QtCore import QSize, Qt
from PySide6.QtGui import QImage, QPixmap
from PySide6.QtWidgets import QLabel, QSizePolicy

import icon_art
from game_data.constants import item_art
from views.palette import COLORS

# A caption's size over an icon's corner, in LOGICAL pixels: the Tk
# tab's row names' 12 points at 96 dpi, which the caption is meant to
# read as the voice of.
CORNER_FONT_PX = round(12 * 96 / 72)


def device_size(ratio):
    """An icon's size in device pixels at `ratio`."""
    return tuple(max(1, round(side * ratio))
                 for side in icon_art.ICON_NATIVE_SIZE)


def logical_size():
    return QSize(*icon_art.ICON_NATIVE_SIZE)


@functools.cache
def art_paths(res_id):
    """(icon path or "", plate path or None, whether it draws) for one
    item. Fixed for the session: the art ships with the program.

    An item whose art is not in the repo draws its PLATE alone --
    `item_art` gives it an empty icon name, which is not the same as
    an id no table knows, and only the latter draws as text.
    """
    images = icon_art.IMAGES_DIR
    art = item_art(res_id)
    icon_path = images / art.icon if art and art.icon else None
    plate = (images / icon_art.RARITY_DIR / art.plate
             if art and art.plate else None)
    drawable = art is not None and (icon_path is None or icon_path.exists())
    return (str(icon_path) if icon_path else "",
            str(plate) if plate and Path(plate).exists() else None,
            drawable)


def to_pixmap(image, ratio):
    """A PIL image as a QPixmap carrying `ratio`."""
    image = image.convert("RGBA")
    data = image.tobytes("raw", "RGBA")
    qimage = QImage(data, image.width, image.height, image.width * 4,
                    QImage.Format_RGBA8888).copy()
    pixmap = QPixmap.fromImage(qimage)
    pixmap.setDevicePixelRatio(ratio)
    return pixmap


def icon_pixmap(res_id, quantity, ratio, caption="", caption_colour=None,
                background="bg"):
    """Item `res_id`'s icon with `quantity` over its corner and
    `caption` over the other, at `ratio`; None for an item with no art
    (`art_paths`) or art that will not read."""
    icon_path, plate_path, drawable = art_paths(res_id)
    if not drawable:
        return None
    fill = None
    if caption_colour:
        hex_ = COLORS.get(caption_colour, caption_colour).lstrip("#")
        fill = tuple(int(hex_[i:i + 2], 16) for i in (0, 2, 4)) + (255,)
    try:
        image = icon_art.icon_image(
            icon_path, quantity, device_size(ratio),
            background=COLORS.get(background, background),
            plate_path=plate_path, corner_text=caption,
            corner_font_px=round(CORNER_FONT_PX * ratio), corner_fill=fill)
    except Exception:                                    # noqa: BLE001
        return None
    return to_pixmap(image, ratio)


def plate_pixmap(rarity, ratio, background="bg"):
    """A rarity plate alone at an icon's size, or None."""
    from game_data.constants import rarity_plate
    path = icon_art.IMAGES_DIR / icon_art.RARITY_DIR / rarity_plate(rarity)
    try:
        image = icon_art.plate_image(str(path), device_size(ratio),
                                     COLORS.get(background, background))
    except Exception:                                    # noqa: BLE001
        return None
    return to_pixmap(image, ratio)


def preload(res_ids, ratio):
    """Read every item's art into `icon_art`'s cache on a worker, so the
    first draw finds it waiting."""
    pairs = [art_paths(r)[:2] for r in res_ids if art_paths(r)[2]]
    icon_art.preload_art(pairs, device_size(ratio))


class ItemIcon(QLabel):
    """One item's place: an icon's size whether or not its art is drawn
    yet, so the layout is the one the art will have. Art that cannot
    draw shows the count as text in the same place."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setAlignment(Qt.AlignCenter)
        self.setFixedSize(logical_size())
        self.setSizePolicy(QSizePolicy.Fixed, QSizePolicy.Fixed)
        self.shown = None

    def show_art(self, pixmap, fallback=""):
        """`pixmap`, or `fallback` as text where there is none."""
        if pixmap is not None:
            self.setPixmap(pixmap)
            self.shown = ("art", pixmap.cacheKey())
        else:
            self.clear()
            self.setText(str(fallback))
            self.shown = ("text", str(fallback))
