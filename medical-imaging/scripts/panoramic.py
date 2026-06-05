#!/usr/bin/env python3
"""
CBCT Panoramic Reconstruction (OPG-like) + Cross-sections + Axial MIP
Аналог функций DENTRI-C / Romexis / i-Dixel — без проприетарного ПО.

Usage:
  python3 panoramic.py <dicom_dir> <output_dir> [options]

Options:
  --wc  Window Center (default 500 HU)
  --ww  Window Width  (default 3500 HU)
  --slab  Slab width in mm for panorama (default 15)
  --sections  Number of cross-sections (default 20)
  --jaw  upper | lower | both  (default: both)
"""

import os, sys, argparse
import numpy as np
from PIL import Image, ImageDraw, ImageFont
import pydicom
from scipy import ndimage


# ─────────────────────────── I/O ────────────────────────────

def load_volume(dicom_dir):
    """Load DICOM series → sorted 3D numpy array (HU), return volume + meta."""
    files = []
    for root, _, fnames in os.walk(dicom_dir):
        for f in fnames:
            if f.lower().endswith(".dcm") and "png" not in root:
                files.append(os.path.join(root, f))

    if not files:
        sys.exit(f"[ERROR] No DICOM files in {dicom_dir}")

    slices = []
    for path in files:
        ds = pydicom.dcmread(path)
        pos = getattr(ds, "ImagePositionPatient", None)
        z = float(pos[2]) if pos else 0.0
        slices.append((z, ds))

    # Sort superior → inferior (descending Z)
    slices.sort(key=lambda x: x[0], reverse=True)

    first = slices[0][1]
    slope     = float(getattr(first, "RescaleSlope",     1))
    intercept = float(getattr(first, "RescaleIntercept", 0))
    ps        = getattr(first, "PixelSpacing", [0.2, 0.2])
    st        = float(getattr(first, "SliceThickness", 0.2))

    volume = np.array([ds.pixel_array.astype(np.float32) * slope + intercept
                       for _, ds in slices])   # shape: (Z, Y, X)

    meta = {
        "pixel_spacing": [float(ps[0]), float(ps[1])],
        "slice_thickness": st,
        "z_positions": [z for z, _ in slices],
        "n_slices": len(slices),
        "shape": volume.shape,
    }
    print(f"[INFO] Volume loaded: {volume.shape}  voxel={st:.2f}×{float(ps[0]):.2f}×{float(ps[1]):.2f} mm")
    return volume, meta


# ─────────────────────────── Windowing ───────────────────────

def window(arr, wc=500, ww=3500):
    lo, hi = wc - ww / 2, wc + ww / 2
    return np.clip((arr - lo) / (hi - lo) * 255, 0, 255).astype(np.uint8)


# ─────────────────────────── Arch detection ──────────────────

def detect_arch(volume, meta, jaw="both"):
    """
    Auto-detect the dental arch parabola in the axial plane.
    Returns arrays arch_x, arch_y (pixel coords in axial slice).
    """
    nz, ny, nx = volume.shape

    # Pick the Z-range containing teeth
    # Dental crowns: roughly 45-70% of scan from top for full-jaw CBCT
    z0 = int(nz * 0.50)
    z1 = int(nz * 0.72)

    slab = volume[z0:z1]
    mip  = np.max(slab, axis=0)          # axial MIP of crown zone

    # Bone threshold — 300 HU is cortical/enamel start
    bone = (mip > 300).astype(np.uint8)

    # Morphological cleaning
    bone = ndimage.binary_closing(bone, iterations=4).astype(np.uint8)
    bone = ndimage.binary_opening(bone, iterations=2).astype(np.uint8)

    # Label components, pick largest
    labeled, n = ndimage.label(bone)
    if n == 0:
        print("[WARN] Arch auto-detect failed — using default parabola")
        return _default_arch(ny, nx)

    sizes = [(np.sum(labeled == i), i) for i in range(1, n + 1)]
    sizes.sort(reverse=True)
    arch_mask = (labeled == sizes[0][1])

    # Fit a degree-2 polynomial to the arch boundary
    ys, xs = np.where(arch_mask)
    if len(xs) < 20:
        return _default_arch(ny, nx)

    try:
        # Fit parabola: y = a*x^2 + b*x + c
        coeffs = np.polyfit(xs, ys, 2)
        poly   = np.poly1d(coeffs)
        x_arr  = np.linspace(xs.min(), xs.max(), 300)
        y_arr  = poly(x_arr)

        valid = (x_arr >= 0) & (x_arr < nx) & (y_arr >= 0) & (y_arr < ny)
        return x_arr[valid], y_arr[valid]
    except Exception as e:
        print(f"[WARN] Poly fit failed ({e}), using default")
        return _default_arch(ny, nx)


def _default_arch(ny, nx):
    """Fallback: generic dental-arch parabola centred in the image."""
    t  = np.linspace(-1, 1, 300)
    cx, cy = nx // 2, int(ny * 0.38)
    x  = cx + t * nx * 0.38
    y  = cy + t ** 2 * ny * 0.28
    ok = (x >= 0) & (x < nx) & (y >= 0) & (y < ny)
    return x[ok], y[ok]


# ─────────────────────────── Panoramic CPR ───────────────────

def build_panoramic(volume, meta, arch_x, arch_y,
                    slab_mm=15, wc=500, ww=3500):
    """
    Curved Planar Reformation along the dental arch.
    Each column of the output = vertical sampling at one arch point.
    """
    nz, ny, nx = volume.shape
    ps = meta["pixel_spacing"][0]
    slab_px = max(1, int(slab_mm / ps / 2))
    n_pts   = len(arch_x)

    panoramic = np.zeros((nz, n_pts), dtype=np.float32)

    for i in range(n_pts):
        ax, ay = arch_x[i], arch_y[i]

        # Arch normal (perpendicular direction)
        if i < n_pts - 1:
            dx, dy = arch_x[i+1] - ax, arch_y[i+1] - ay
        else:
            dx, dy = ax - arch_x[i-1], ay - arch_y[i-1]
        length = np.hypot(dx, dy) + 1e-9
        # Normal vector (rotated 90°)
        nvx, nvy = -dy / length, dx / length

        acc   = np.zeros(nz, dtype=np.float64)
        count = 0

        for s in range(-slab_px, slab_px + 1):
            sx = ax + s * nvx
            sy = ay + s * nvy
            if not (0 <= sx < nx - 1 and 0 <= sy < ny - 1):
                continue

            x0, y0 = int(sx), int(sy)
            x1, y1 = x0 + 1, y0 + 1
            fx, fy = sx - x0, sy - y0

            # Bilinear interpolation across all Z
            col = (volume[:, y0, x0] * (1-fy)*(1-fx) +
                   volume[:, y0, x1] * (1-fy)*fx     +
                   volume[:, y1, x0] * fy*(1-fx)     +
                   volume[:, y1, x1] * fy*fx)
            acc   += col
            count += 1

        if count:
            panoramic[:, i] = acc / count

    pano_w = window(panoramic, wc, ww)

    # Scale up for readability
    h, w  = pano_w.shape
    scale = max(1, min(4, 1200 // w))
    img   = Image.fromarray(pano_w).resize(
                (w * scale, h * scale), Image.LANCZOS)
    return img


# ─────────────────────────── Cross-sections ──────────────────

def build_crosssections(volume, meta, arch_x, arch_y,
                        n_sections=20, depth_mm=20, wc=500, ww=3500):
    """
    Build N cross-sectional images perpendicular to the arch.
    Each image = one 'tooth slice', height=Z, width=depth_mm.
    Returns list of PIL Images + x/y positions along arch.
    """
    nz, ny, nx = volume.shape
    ps      = meta["pixel_spacing"][0]
    depth_px = max(1, int(depth_mm / ps / 2))
    n_pts   = len(arch_x)
    step    = max(1, n_pts // n_sections)

    sections = []

    for i in range(0, n_pts, step):
        ax, ay = arch_x[i], arch_y[i]

        # Tangent direction along arch
        if i < n_pts - 1:
            dx, dy = arch_x[i+1] - ax, arch_y[i+1] - ay
        else:
            dx, dy = ax - arch_x[i-1], ay - arch_y[i-1]
        length = np.hypot(dx, dy) + 1e-9
        tx, ty = dx / length, dy / length

        w = 2 * depth_px + 1
        sec = np.zeros((nz, w), dtype=np.float32)

        for s in range(-depth_px, depth_px + 1):
            sx = ax + s * tx
            sy = ay + s * ty
            if not (0 <= sx < nx - 1 and 0 <= sy < ny - 1):
                continue
            x0, y0 = int(sx), int(sy)
            x1, y1 = x0 + 1, y0 + 1
            fx, fy = sx - x0, sy - y0

            col = (volume[:, y0, x0] * (1-fy)*(1-fx) +
                   volume[:, y0, x1] * (1-fy)*fx     +
                   volume[:, y1, x0] * fy*(1-fx)     +
                   volume[:, y1, x1] * fy*fx)
            sec[:, s + depth_px] = col

        sec_w = window(sec, wc, ww)
        # Scale width for readability
        img = Image.fromarray(sec_w).resize((w * 4, nz), Image.LANCZOS)
        sections.append((img, i, ax, ay))

    return sections


# ─────────────────────────── Arch overlay ────────────────────

def arch_overlay_image(volume, meta, arch_x, arch_y, wc=500, ww=3500):
    """Axial MIP at dental crown level with arch drawn in red."""
    nz, ny, nx = volume.shape
    z0, z1 = int(nz * 0.50), int(nz * 0.72)
    mip     = np.max(volume[z0:z1], axis=0)
    mip_w   = window(mip, wc, ww)
    rgb     = np.stack([mip_w] * 3, axis=2)

    for ax, ay in zip(arch_x.astype(int), arch_y.astype(int)):
        r0, r1 = max(0, ay-2), min(ny, ay+3)
        c0, c1 = max(0, ax-2), min(nx, ax+3)
        rgb[r0:r1, c0:c1] = [220, 40, 40]

    return Image.fromarray(rgb)


# ─────────────────────────── Axial key slices ────────────────

def save_key_axials(volume, meta, out_dir, wc=500, ww=3500):
    """Save 8 equidistant axial slices windowed for bone."""
    nz = volume.shape[0]
    os.makedirs(out_dir, exist_ok=True)
    for i, idx in enumerate(np.linspace(0, nz-1, 8, dtype=int)):
        img = Image.fromarray(window(volume[idx], wc, ww))
        img.save(os.path.join(out_dir, f"axial_{i+1:02d}_z{idx:04d}.png"))


# ─────────────────────────── Main ────────────────────────────

def main():
    p = argparse.ArgumentParser(description="CBCT Panoramic + Cross-sections")
    p.add_argument("dicom_dir",  help="Folder with .dcm files")
    p.add_argument("output_dir", help="Output folder")
    p.add_argument("--wc",  type=float, default=500,  help="Window center HU")
    p.add_argument("--ww",  type=float, default=3500, help="Window width HU")
    p.add_argument("--slab",     type=float, default=15, help="Panorama slab mm")
    p.add_argument("--sections", type=int,   default=20, help="Cross-sections count")
    args = p.parse_args()

    os.makedirs(args.output_dir, exist_ok=True)

    # 1. Load volume
    volume, meta = load_volume(args.dicom_dir)

    # 2. Detect arch
    print("[INFO] Detecting dental arch...")
    arch_x, arch_y = detect_arch(volume, meta)
    print(f"[INFO] Arch: {len(arch_x)} points")

    # 3. Arch overlay
    overlay = arch_overlay_image(volume, meta, arch_x, arch_y, args.wc, args.ww)
    overlay.save(os.path.join(args.output_dir, "00_arch_detection.png"))
    print("[OK] arch detection map saved")

    # 4. Panoramic reconstruction
    print("[INFO] Building panoramic (OPG)...")
    pano = build_panoramic(volume, meta, arch_x, arch_y,
                           slab_mm=args.slab, wc=args.wc, ww=args.ww)
    pano.save(os.path.join(args.output_dir, "01_panoramic_OPG.png"))
    print(f"[OK] Panoramic saved  ({pano.size[0]}×{pano.size[1]} px)")

    # 5. Cross-sections
    print("[INFO] Building cross-sections...")
    sections = build_crosssections(volume, meta, arch_x, arch_y,
                                   n_sections=args.sections,
                                   wc=args.wc, ww=args.ww)
    cs_dir = os.path.join(args.output_dir, "cross_sections")
    os.makedirs(cs_dir, exist_ok=True)
    for sec_img, idx, ax, ay in sections:
        sec_img.save(os.path.join(cs_dir, f"cs_{idx:04d}.png"))
    print(f"[OK] {len(sections)} cross-sections saved → {cs_dir}/")

    # 6. Key axial slices
    print("[INFO] Saving key axial slices...")
    save_key_axials(volume, meta,
                    os.path.join(args.output_dir, "axial_slices"),
                    args.wc, args.ww)
    print("[OK] Axial slices saved")

    print(f"\n✅ Done! All results in: {args.output_dir}")
    print("  00_arch_detection.png  — arch overlay on MIP")
    print("  01_panoramic_OPG.png   — panoramic reconstruction")
    print("  cross_sections/        — tooth cross-sections")
    print("  axial_slices/          — key axial slices")


if __name__ == "__main__":
    main()
