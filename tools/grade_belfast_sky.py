#!/usr/bin/env python3
"""Generate the warm golden-hour derivative of the CC0 Belfast PureSky HDR.

The source remains unmodified.  This script only performs deterministic tonal
compression and a horizon-weighted color transform; it does not use or embed any
external copyrighted imagery.  Radiance RGBE read/write support is implemented
here directly so the build needs only numpy (BSD), not an image-codec library.
"""

from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "assets/textures/world/sky_dusk_belfast_sunset_puresky_2k.hdr"
OUT = ROOT / "assets/textures/world/sky_dusk_belfast_sunset_golden_cc0.hdr"


def _read_hdr_rgbe(path: Path) -> np.ndarray:
    """Read a Radiance `.hdr` RGBE file into float32 RGB radiance."""
    data = path.read_bytes()
    # Header text is followed by one blank line and then the resolution line.
    pos = data.find(b"\n\n") + 2
    res_end = data.find(b"\n", pos)
    res = data[pos:res_end].decode("ascii").split()
    if len(res) != 4 or res[0] != "-Y" or res[2] != "+X":
        raise ValueError(f"unsupported Radiance orientation in {path}: {res}")
    height, width = int(res[1]), int(res[3])
    pos = res_end + 1
    rgbe = np.zeros((height, width, 4), dtype=np.uint8)

    for y in range(height):
        if width >= 8 and width <= 32767 and data[pos] == 2 and data[pos + 1] == 2:
            scan_w = (int(data[pos + 2]) << 8) | int(data[pos + 3])
            if scan_w != width:
                raise ValueError("Radiance scanline width mismatch")
            pos += 4
            for channel in range(4):
                x = 0
                while x < width:
                    count = int(data[pos])
                    pos += 1
                    if count > 128:
                        # High-bit packets are runs: count-128 repetitions of the
                        # following single byte.  Low packets are literal bytes.
                        n = count - 128
                        rgbe[y, x:x + n, channel] = data[pos]
                        pos += 1
                        x += n
                    else:
                        if count == 0:
                            raise ValueError("zero-length Radiance RLE packet")
                        rgbe[y, x:x + count, channel] = np.frombuffer(data[pos:pos + count], dtype=np.uint8)
                        pos += count
                        x += count
        else:
            # Flat/uncompressed RGBE scanlines are legal in older Radiance files.
            row_bytes = width * 4
            rgbe[y] = np.frombuffer(data[pos:pos + row_bytes], dtype=np.uint8).reshape(width, 4)
            pos += row_bytes

    exponent = rgbe[:, :, 3].astype(np.float32)
    scale = np.power(2.0, exponent - 136.0, dtype=np.float32)
    rgb = rgbe[:, :, :3].astype(np.float32) * scale[:, :, None]
    rgb[rgbe[:, :, 3] == 0] = 0.0
    return rgb


def _encode_rle_channel(row: np.ndarray) -> bytes:
    """Encode one RGBE channel scanline using Radiance run/literal packets."""
    out = bytearray()
    x = 0
    width = int(row.shape[0])
    while x < width:
        run = 1
        while x + run < width and run < 127 and row[x + run] == row[x]:
            run += 1
        if run >= 3:
            out.extend((128 + run, int(row[x])))
            x += run
            continue
        # Collect a literal packet until the next useful run or the 128-byte cap.
        start = x
        x += run
        while x < width and x - start < 128:
            run = 1
            while x + run < width and run < 127 and row[x + run] == row[x]:
                run += 1
            if run >= 3 or x - start + run > 128:
                break
            x += run
        n = x - start
        out.append(n)
        out.extend(row[start:x].tobytes())
    return bytes(out)


def _write_hdr_rgbe(path: Path, rgb: np.ndarray) -> None:
    """Write float32 RGB radiance as a new-format RLE Radiance RGBE file."""
    height, width = rgb.shape[:2]
    maximum = rgb.max(axis=2)
    rgbe = np.zeros((height, width, 4), dtype=np.uint8)
    nonzero = maximum > 1.0e-32
    mantissa, exponent = np.frexp(maximum[nonzero])
    scale = mantissa * 256.0 / maximum[nonzero]
    rgbe[:, :, :3][nonzero] = np.clip(rgb[nonzero] * scale[:, None], 0.0, 255.0).astype(np.uint8)
    rgbe[:, :, 3][nonzero] = (exponent + 128).astype(np.uint8)

    with path.open("wb") as f:
        f.write(b"#?RADIANCE\nFORMAT=32-bit_rle_rgbe\n\n")
        f.write(f"-Y {height} +X {width}\n".encode("ascii"))
        for y in range(height):
            f.write(bytes((2, 2, (width >> 8) & 255, width & 255)))
            for channel in range(4):
                f.write(_encode_rle_channel(rgbe[y, :, channel]))


def soft_highlight(x: np.ndarray) -> np.ndarray:
    """Compress extreme sun values while preserving ordinary sky radiance."""
    return np.where(x > 1.05, 1.05 + (x - 1.05) / (1.0 + 0.38 * (x - 1.05)), x)


def main() -> None:
    src = _read_hdr_rgbe(SRC).astype(np.float32)  # linear float RGB radiance
    height = src.shape[0]

    y = np.arange(height, dtype=np.float32)[:, None]
    t = np.clip((y - height * 0.20) / (height * 0.36), 0.0, 1.0)
    horizon = (t * t * (3.0 - 2.0 * t)).astype(np.float32)

    # The evidence cameras frame low/mid cloud rather than the zenith.  A solid
    # baseline warm shift prevents the source's lavender deck from reading as a
    # stormy purple night sky, while the horizon receives the strongest golden
    # sunset transformation.
    warm = 0.46 + 0.54 * horizon
    multipliers = np.empty_like(src)
    multipliers[:, :, 0] = 1.0 + 0.25 * warm    # red
    multipliers[:, :, 1] = 1.0 + 0.025 * warm   # green
    multipliers[:, :, 2] = 1.0 - 0.32 * warm    # blue

    graded = np.empty_like(src)
    for channel in range(3):
        graded[:, :, channel] = soft_highlight(src[:, :, channel] * multipliers[:, :, channel])
    graded = graded.astype(np.float32)
    _write_hdr_rgbe(OUT, graded)
    print(f"wrote {OUT} max={graded.max():.3f} mean={graded.mean(axis=(0, 1))}")


if __name__ == "__main__":
    main()
