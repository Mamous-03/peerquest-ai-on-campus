"""Zero-dependency procedural cosmic Vault Wing artwork generator (pure Python stdlib PNG)."""

import hashlib
import math
from pathlib import Path
import struct
import zlib

# Curated dark cosmic palettes aligned with PeerQuest UI (#0b0914 obsidian + neon accents)
_WING_PALETTES: tuple[tuple[tuple[int, int, int], tuple[int, int, int], tuple[int, int, int]], ...] = (
    ((124, 92, 255), (52, 211, 153), (239, 68, 68)),    # Violet + Emerald + Crimson eyes
    ((99, 102, 241), (34, 211, 238), (244, 63, 94)),    # Indigo + Cyan + Rose eyes
    ((168, 85, 247), (52, 211, 153), (249, 115, 22)),   # Amethyst + Emerald + Ember eyes
    ((139, 92, 246), (45, 212, 191), (239, 68, 68)),    # Electric Violet + Teal + Crimson eyes
    ((192, 132, 252), (56, 189, 248), (251, 113, 133)), # Lavender + Sky + Ruby eyes
    ((124, 77, 255), (16, 185, 129), (248, 113, 113)),  # Neon Purple + Mint + Crimson eyes
)


def _png_chunk(tag: bytes, payload: bytes) -> bytes:
    """Wrap a raw PNG chunk with length and CRC32."""
    return (
        struct.pack(">I", len(payload))
        + tag
        + payload
        + struct.pack(">I", zlib.crc32(tag + payload) & 0xFFFFFFFF)
    )


def _clamp_u8(val: float) -> int:
    """Clamp float channel into byte range [0, 255]."""
    if val <= 0.0:
        return 0
    if val >= 255.0:
        return 255
    return int(val)


def generate_unique_wing_png(
    output_dir: Path,
    chapter_id: str,
    wing_place: str,
    week_num: int,
) -> tuple[str, str]:
    """Render a deterministic minimalist 480x270 cosmic monster Vault Wing PNG using stdlib only."""
    output_dir.mkdir(parents=True, exist_ok=True)
    safe_id = "".join(ch for ch in chapter_id if ch.isalnum() or ch in ("-", "_"))[:40] or "custom"
    filename = f"wing-gen-{safe_id}.png"
    target_path = output_dir / filename

    digest = hashlib.sha256(f"{chapter_id}:{week_num}:{wing_place}".encode("utf-8")).digest()
    primary, accent, eye_col = _WING_PALETTES[digest[0] % len(_WING_PALETTES)]
    ring_count = 3 + (digest[1] % 2)
    portal_cx = 0.50 + ((digest[2] / 255.0) - 0.5) * 0.08
    portal_cy = 0.44 + ((digest[3] / 255.0) - 0.5) * 0.05
    spire_seed = digest[4] / 255.0

    width = 480
    height = 270

    # Precompute deterministic star positions
    stars: dict[tuple[int, int], int] = {}
    for idx in range(55):
        h = hashlib.sha256(digest + bytes([idx])).digest()
        sx = int.from_bytes(h[0:2], "big") % width
        sy = int.from_bytes(h[2:4], "big") % int(height * 0.72)
        stars[(sx, sy)] = 155 + (h[4] % 100)

    # Precompute sharp crystalline obsidian spire horizon along bottom third
    spire_y = [0] * width
    for x in range(width):
        nx = x / float(width)
        dist_center = abs(nx - portal_cx)
        arch_cut = max(0.0, 0.24 - dist_center) * 0.55
        shard_a = 0.075 * abs(((nx * 5.0 + spire_seed) % 1.0) - 0.5) * 2.0
        shard_b = 0.045 * abs(((nx * 11.0 + spire_seed * 1.7) % 1.0) - 0.5) * 2.0
        horizon_ny = min(0.95, 0.69 + shard_a + shard_b + arch_cut)
        spire_y[x] = int(horizon_ny * height)

    rows = bytearray()
    bg_base = (11, 9, 20)

    for y in range(height):
        rows.append(0)  # PNG filter type 0
        ny = y / float(height)
        for x in range(width):
            nx = x / float(width)
            dx = (nx - portal_cx) * (width / float(height))
            dy = ny - portal_cy
            dist = math.sqrt(dx * dx + dy * dy)

            # Deep radial nebula sky
            nebula = math.exp(-dist * 2.3)
            r = bg_base[0] + primary[0] * 0.28 * nebula + accent[0] * 0.08 * max(0.0, 1.0 - ny * 1.3)
            g = bg_base[1] + primary[1] * 0.22 * nebula + accent[1] * 0.14 * max(0.0, 1.0 - ny * 1.3)
            b = bg_base[2] + primary[2] * 0.36 * nebula + accent[2] * 0.10 * max(0.0, 1.0 - ny * 1.3)

            # Crisp starlight dots
            star_b = stars.get((x, y))
            if star_b is not None and y < spire_y[x]:
                r = max(r, star_b * 0.85)
                g = max(g, star_b * 0.88)
                b = max(b, float(star_b))

            # Glowing concentric portal rings around focal point
            for ring_i in range(ring_count):
                rad = 0.14 + ring_i * 0.105
                ring_d = abs(dist - rad)
                if ring_d < 0.022:
                    glow = math.exp(-(ring_d * 115.0) ** 2)
                    col = accent if ring_i == 0 else primary
                    r += col[0] * 0.88 * glow
                    g += col[1] * 0.88 * glow
                    b += col[2] * 0.88 * glow

            # Stylized monster sentinel silhouette (horned brow + shoulders) + fierce glowing eyes
            mon_dx = (nx - portal_cx) * (width / float(height))
            mon_dy = ny - (portal_cy + 0.025)
            head_r = math.sqrt((mon_dx * 1.25) ** 2 + (mon_dy * 1.25) ** 2)
            jaw_tap = abs(mon_dx) < max(0.0, 0.085 - max(0.0, mon_dy - 0.01) * 0.65) and 0.0 < mon_dy < 0.115
            shoulder_w = abs(mon_dx) < 0.26 and 0.07 < mon_dy < 0.45 and (mon_dy - 0.07) * 1.1 > (abs(mon_dx) - 0.06)
            ear_l = abs(mon_dx + 0.062) < 0.026 and -0.145 < mon_dy < -0.02 and (mon_dy + 0.145) > abs(mon_dx + 0.062) * 3.1
            ear_r = abs(mon_dx - 0.062) < 0.026 and -0.145 < mon_dy < -0.02 and (mon_dy + 0.145) > abs(mon_dx - 0.062) * 3.1
            if head_r < 0.095 or jaw_tap or shoulder_w or ear_l or ear_r:
                r = 12.0 + primary[0] * 0.06
                g = 10.0 + primary[1] * 0.05
                b = 24.0 + primary[2] * 0.10

            # Fierce slanted glowing sentinel eyes (angled downward inward)
            for sign in (-1.0, 1.0):
                ex = mon_dx - sign * 0.036
                ey = mon_dy + 0.004 + sign * ex * 0.45
                ed = (ex / 0.021) ** 2 + (ey / 0.0075) ** 2
                if ed < 3.8:
                    eye_glow = math.exp(-ed * 1.15)
                    r += eye_col[0] * 1.18 * eye_glow
                    g += eye_col[1] * 1.18 * eye_glow
                    b += eye_col[2] * 1.18 * eye_glow

            # Foreground obsidian horizon & neon bridge glow
            sy_lim = spire_y[x]
            if y >= sy_lim:
                rim = y - sy_lim
                if rim <= 2:
                    r += accent[0] * 0.72
                    g += accent[1] * 0.80
                    b += accent[2] * 0.72
                else:
                    r = 9.0 + primary[0] * 0.05
                    g = 7.0 + primary[1] * 0.04
                    b = 18.0 + primary[2] * 0.08
                    # Center bridge path down to bottom edge
                    bridge_half = 0.03 + max(0.0, ny - 0.72) * 0.42
                    if abs(nx - portal_cx) < bridge_half:
                        edge_d = abs(abs(nx - portal_cx) - bridge_half)
                        if edge_d < 0.012:
                            r += accent[0] * 0.65
                            g += accent[1] * 0.72
                            b += accent[2] * 0.65

            rows.append(_clamp_u8(r))
            rows.append(_clamp_u8(g))
            rows.append(_clamp_u8(b))

    ihdr = struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0)
    idat = zlib.compress(bytes(rows), level=6)
    png_bytes = (
        b"\x89PNG\r\n\x1a\n"
        + _png_chunk(b"IHDR", ihdr)
        + _png_chunk(b"IDAT", idat)
        + _png_chunk(b"IEND", b"")
    )
    target_path.write_bytes(png_bytes)
    return f"/story/{filename}", f"{wing_place} cosmic sentinel corridor"
