"""Save pictures out of the game client as PNG, for `Vribbels/images/`.

    python docs/client_image.py --list currency_gacha
    python docs/client_image.py --decoder DLL --item-icon OUT_DIR NAME ...

`NAME` is a file as `--list` prints it, or its last part without `.sct`
(an item table's `icon` column). `--item-icon` cuts the picture to the
part the Materials tab's icons keep; without it the whole picture is
written.

A picture is an `.sct` file: an 80-byte header (the padded size and the
drawn size, four 16-bit figures at 24; the pixel format at 20), then
one LZ4 block holding ASTC 4x4 texels (format 40). Python has no ASTC
decoder, so `--decoder`, or the environment variable
TEXTURE2D_DECODER, names a `Texture2DDecoderNative.dll`: AssetRipper
and AssetStudio both ship one. Reads the client, writes only OUT_DIR.
"""

import argparse
import ctypes
import os
import struct
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "Vribbels"))

import game_client                          # noqa: E402

HEADER = 80
ASTC_4X4 = 40
# What the Materials tab's icons keep of a 120 by 120 one: left, top,
# right, bottom.
ITEM_ICON = (4, 5, 116, 118)


def unpacked(block):
    """An LZ4 block's bytes."""
    out, at = bytearray(), 0

    def length(nibble, at):
        while nibble >= 15:
            more = block[at]
            at, nibble = at + 1, nibble + more
            if more != 255:
                break
        return nibble, at
    while at < len(block):
        token = block[at]
        literal, at = length(token >> 4, at + 1)
        out += block[at:at + literal]
        at += literal
        if at >= len(block):            # the last sequence has no match
            break
        back = len(out) - (block[at] | block[at + 1] << 8)
        match, at = length(token & 15, at + 2)
        for step in range(match + 4):   # may run into what it copies
            out.append(out[back + step])
    return bytes(out)


def picture(blob, decoder):
    """An `.sct` file's picture, as a PIL image."""
    from PIL import Image
    kind, = struct.unpack_from("<I", blob, 20)
    if blob[:4] != b"SCT2" or kind != ASTC_4X4:
        raise ValueError(f"not an ASTC 4x4 picture (format {kind})")
    wide, high, width, height = struct.unpack_from("<4H", blob, 24)
    texels = unpacked(blob[HEADER:])
    pixels = ctypes.create_string_buffer(wide * high * 4)
    if not decoder.DecodeASTC(texels, wide, high, 4, 4, pixels):
        raise ValueError("the decoder refused it")
    return Image.frombytes("RGBA", (wide, high), pixels.raw, "raw",
                           "BGRA").crop((0, 0, width, height))


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--client", default=None)
    parser.add_argument("--decoder", default=os.environ.get(
        "TEXTURE2D_DECODER"))
    parser.add_argument("--list", metavar="PART")
    parser.add_argument("--item-icon", action="store_true")
    parser.add_argument("out", nargs="?")
    parser.add_argument("names", nargs="*")
    args = parser.parse_args(argv)
    client = game_client.Client(args.client or game_client.DEFAULT_INSTALL)
    files = [name for name in client.archive.files if name.endswith(".sct")]
    if args.list is not None:
        print("\n".join(sorted(n for n in files if args.list in n)))
        return 0
    if not args.out or not args.names or not args.decoder:
        parser.error("name OUT_DIR, the pictures and --decoder")
    decoder = ctypes.CDLL(args.decoder)
    for name in args.names:
        found = [f for f in files if f == name or Path(f).stem == name]
        if len(found) != 1:
            print(f"{name}: {found or 'no such picture'}")
            continue
        image = picture(client.archive.read(found[0]), decoder)
        if args.item_icon:
            image = image.crop(ITEM_ICON)
        path = Path(args.out) / (Path(found[0]).stem + ".png")
        image.save(path)
        print(f"{path}: {image.width} x {image.height}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
