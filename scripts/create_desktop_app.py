import math
import struct
import subprocess
import zlib
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
ICON_PATH = REPO_ROOT / "assets" / "shaadi_solver.ico"

MAROON = (107, 29, 47, 255)      # #6B1D2F
MAROON_DARK = (74, 14, 28, 255)  # #4A0E1C
GOLD = (212, 175, 55, 255)       # #D4AF37
IVORY = (250, 246, 240, 255)     # #FAF6F0
TRANSPARENT = (0, 0, 0, 0)

ICON_SIZES = [16, 24, 32, 48, 64, 128, 256]


def _png_chunk(chunk_type: bytes, data: bytes) -> bytes:
    crc = zlib.crc32(chunk_type + data) & 0xFFFFFFFF
    return struct.pack(">I", len(data)) + chunk_type + data + struct.pack(">I", crc)


def _render_icon_png(size: int) -> bytes:
    """Render an s x s RGBA PNG of the Shaadi Seating Solver emblem."""
    raw = bytearray()
    cx = (size - 1) / 2.0
    cy = (size - 1) / 2.0
    radius = size * 0.46
    border_inner = size * 0.40
    crown_radius = size * 0.25

    for y in range(size):
        raw.append(0)  # PNG filter type 0 (None)
        ny = (y - cy) / max(1.0, size * 0.5)
        for x in range(size):
            nx = (x - cx) / max(1.0, size * 0.5)
            dist = math.hypot(x - cx, y - cy)

            if dist > radius:
                r, g, b, a = TRANSPARENT
            elif dist >= border_inner:
                r, g, b, a = GOLD
            else:
                # Subtle radial shading inside the maroon medallion
                shade = dist / max(1.0, border_inner)
                r = int(MAROON[0] * (1 - 0.25 * shade) + MAROON_DARK[0] * (0.25 * shade))
                g = int(MAROON[1] * (1 - 0.25 * shade) + MAROON_DARK[1] * (0.25 * shade))
                b = int(MAROON[2] * (1 - 0.25 * shade) + MAROON_DARK[2] * (0.25 * shade))
                a = 255

                # Crown / lotus silhouette in Ivory & Gold
                in_base = abs(nx) <= 0.46 and 0.14 <= ny <= 0.34
                in_left_peak = abs(nx + 0.30) <= 0.14 and -0.26 <= ny <= 0.16 and (ny >= -0.26 + abs(nx + 0.30) * 2.2)
                in_mid_peak = abs(nx) <= 0.18 and -0.40 <= ny <= 0.16 and (ny >= -0.40 + abs(nx) * 2.1)
                in_right_peak = abs(nx - 0.30) <= 0.14 and -0.26 <= ny <= 0.16 and (ny >= -0.26 + abs(nx - 0.30) * 2.2)

                if in_base or in_left_peak or in_mid_peak or in_right_peak:
                    r, g, b, a = IVORY
                elif dist <= crown_radius and abs(ny + 0.42) <= 0.07 and abs(nx) <= 0.07:
                    r, g, b, a = GOLD

            raw.extend((r, g, b, a))

    ihdr = struct.pack(">IIBBBBB", size, size, 8, 6, 0, 0, 0)
    idat = zlib.compress(bytes(raw), level=9)
    return (
        b"\x89PNG\r\n\x1a\n"
        + _png_chunk(b"IHDR", ihdr)
        + _png_chunk(b"IDAT", idat)
        + _png_chunk(b"IEND", b"")
    )


def generate_ico(output_path: Path) -> None:
    """Write a multi-resolution PNG-in-ICO file using pure Python."""
    output_path.parent.mkdir(parents=True, exist_ok=True)
    png_blobs = [(s, _render_icon_png(s)) for s in ICON_SIZES]

    header = struct.pack("<HHH", 0, 1, len(png_blobs))
    offset = 6 + 16 * len(png_blobs)
    entries = bytearray()
    payload = bytearray()

    for size, blob in png_blobs:
        dim = 0 if size >= 256 else size
        entries.extend(
            struct.pack("<BBBBHHII", dim, dim, 0, 0, 1, 32, len(blob), offset)
        )
        payload.extend(blob)
        offset += len(blob)

    output_path.write_bytes(header + bytes(entries) + bytes(payload))


def create_desktop_shortcut() -> Path:
    """Create 'Shaadi Seating Solver.lnk' on the current user's Windows Desktop."""
    target_exe = REPO_ROOT / ".venv" / "Scripts" / "pythonw.exe"
    script_arg = r"src\shadhi_solver\desktop_app.py"

    ps_script = f"""
$desktop = [Environment]::GetFolderPath('Desktop')
$lnkPath = Join-Path $desktop 'Shaadi Seating Solver.lnk'
$ws = New-Object -ComObject WScript.Shell
$sc = $ws.CreateShortcut($lnkPath)
$sc.TargetPath = '{str(target_exe).replace("'", "''")}'
$sc.Arguments = '{script_arg}'
$sc.WorkingDirectory = '{str(REPO_ROOT).replace("'", "''")}'
$sc.IconLocation = '{str(ICON_PATH).replace("'", "''")},0'
$sc.Description = 'Shaadi Seating Solver - Royal Wedding Banquet Optimizer'
$sc.Save()
Write-Output $lnkPath
""".strip()

    completed = subprocess.run(
        ["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-Command", ps_script],
        check=True,
        capture_output=True,
        text=True,
    )
    return Path(completed.stdout.strip())


def main() -> None:
    generate_ico(ICON_PATH)
    print(f"Generated icon: {ICON_PATH}")
    shortcut_path = create_desktop_shortcut()
    print(f"Created Desktop shortcut: {shortcut_path}")


if __name__ == "__main__":
    main()
