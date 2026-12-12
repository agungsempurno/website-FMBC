#!/usr/bin/env python3
"""Kompres gambar FMBC sebelum masuk repo. Tanpa dependency (butuh ffmpeg di PATH).

Pakai:
    python tools/compress-images.py            # kompres asset/ in-place
    python tools/compress-images.py --check    # cuma lapor, exit 1 kalau ada yang kebesaran

Aturan:
    - JPEG > 300 KB  -> resize max 1920px (1560px kalau bukan gambar hero), kualitas q4/q5
    - PNG  > 300 KB  -> di-scale saja (transparansi aman). PNG tanpa alpha tetap PNG
                        supaya referensi di HTML/JSON tidak pecah; script menyarankan
                        konversi ke .jpg kalau masih > 800 KB.
"""
import argparse
import os
import shutil
import subprocess
import sys

LIMIT = 300_000          # byte; di bawah ini dibiarkan
PNG_WARN = 800_000       # PNG di atas ini: sarankan konversi ke .jpg
HERO = {"parallax.JPG", "parallaxvertikal.JPG", "cover.png", "cover.jpg", "foto_about.JPG"}
EXTS = (".jpg", ".jpeg", ".png")


def ffmpeg(*args):
    return subprocess.run(["ffmpeg", "-v", "error", "-y", *args], capture_output=True, text=True)


def compress(path, dry_run):
    """Return (bytes_before, bytes_after, note). bytes_after=before kalau tidak diubah."""
    before = os.path.getsize(path)
    name = os.path.basename(path)
    hero = name in HERO
    is_png = name.lower().endswith(".png")
    tmp = os.path.join(os.path.dirname(path), ".tmp_compress" + os.path.splitext(name)[1])

    if is_png:
        filt = f"scale=min({1920 if hero else 1400}\\,iw):-2:flags=lanczos"
        r = ffmpeg("-i", path, "-vf", filt, "-compression_level", "100", tmp)
    else:
        filt = f"scale=min({1920 if hero else 1560}\\,iw):-2:flags=lanczos"
        r = ffmpeg("-i", path, "-vf", filt, "-q:v", "4" if hero else "5", tmp)

    if r.returncode != 0 or not os.path.exists(tmp):
        if os.path.exists(tmp):
            os.remove(tmp)
        return before, before, "gagal (dilewati): " + r.stderr.strip()[:120]

    after = os.path.getsize(tmp)
    note = ""
    if after >= before:
        os.remove(tmp)
        note = "sudah optimal"
        if is_png and before > PNG_WARN:
            note = ("PNG besar tanpa gain dari ffmpeg -> sarankan ubah ke .jpg "
                    "(update referensi di HTML/JSON)")
        return before, before, note
    if dry_run:
        os.remove(tmp)
        return before, after, "akan dikompres"

    os.replace(tmp, path)
    if is_png and after > PNG_WARN:
        note = ("PNG masih besar -> pertimbangkan jadikan .jpg "
                "(update referensi di HTML/JSON)")
    return before, after, note or "dikompres"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("root", nargs="?", default="asset", help="folder gambar (default: asset)")
    ap.add_argument("--check", action="store_true", help="jangan ubah file; exit 1 kalau ada yang perlu dikompres")
    args = ap.parse_args()

    if not shutil.which("ffmpeg"):
        sys.exit("ffmpeg tidak ada di PATH.")

    total_before = total_after = 0
    touched = flagged = 0
    for dp, _, files in os.walk(args.root):
        if ".git" in dp.split(os.sep):
            continue
        for f in sorted(files):
            if not f.lower().endswith(EXTS):
                continue
            p = os.path.join(dp, f)
            size = os.path.getsize(p)
            total_before += size
            if size <= LIMIT:
                total_after += size
                continue
            before, after, note = compress(p, args.check)
            total_after += after
            if after < before:
                flagged += 1
                if not args.check:
                    touched += 1
            print(f"{before // 1024:>6} KB -> {after // 1024:>5} KB  {p}  {note}")

    mb = lambda b: f"{b / 1048576:.1f} MB"
    print(f"\nTotal: {mb(total_before)} -> {mb(total_after)}  "
          f"({flagged} file perlu dikompres)")

    if args.check:
        return 1 if flagged else 0
    print(f"{touched} file diubah. Commit seperti biasa.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
