#!/usr/bin/env python3
"""Perbarui halaman unduh ELNUX dan NuKids dari update.json masing-masing.

Dipakai GitHub Action (tiap jam + manual) dan bisa dijalankan lokal:
  python3 scripts/perbarui_unduhan.py [--root <dir-repo>]

Sumber kebenaran:
- ELNUX: penunjuk update-mainnet di rilis GitHub nux-wallet
  (versi, 3 URL unduh, 3 SHA-256, catatanId).
- NuKids: update.json OTA di VPS
  (versionCode, SHA-256 arm64, URL arm64, catatan).
  SHA-256 x86_64 tidak ada di update.json, jadi dihitung dengan
  mengunduh APK x86_64 — hanya bila versionCode berubah.

Halaman tidak pernah diambil dari nol: skrip hanya mengganti isi
elemen bertanda id (lencana-versi, judul-build, unduh-*, sha-*,
ukuran-*, catatan). Bila satu sisi gagal diunduh, sisi itu dilewati dengan peringatan dan
sisi lain tetap diperbarui; keluar 1 hanya bila kedua sisi gagal.
"""
import argparse
import hashlib
import html
import json
import re
import sys
import time
import urllib.error
import urllib.request

ELNUX_JSON = "https://github.com/Nusanian/nux-wallet/releases/download/update-mainnet/update.json"
NUKIDS_JSON = "https://catchnux.taobot.org/nukids/update.json"


def ambil_json(url):
    for percobaan in range(3):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "perbarui-unduhan"})
            with urllib.request.urlopen(req, timeout=60) as r:
                return json.loads(r.read().decode("utf-8"))
        except (urllib.error.URLError, TimeoutError, json.JSONDecodeError) as e:
            print(f"  gagal ambil {url} (percobaan {percobaan + 1}/3): {e}")
            time.sleep(5)
    raise SystemExit(f"GAGAL: tidak bisa mengambil {url}")


def ukuran_mb(url):
    """Ukuran berkas dari Content-Length (HEAD, ikuti redirect)."""
    try:
        req = urllib.request.Request(url, method="HEAD",
                                     headers={"User-Agent": "perbarui-unduhan"})
        with urllib.request.urlopen(req, timeout=60) as r:
            panjang = r.headers.get("Content-Length")
        if panjang:
            return f"{round(int(panjang) / 1_000_000)} MB"
    except (urllib.error.URLError, TimeoutError, ValueError) as e:
        print(f"  ukuran {url} tidak didapat: {e}")
    return None


def unduh_sha256(url):
    h = hashlib.sha256()
    req = urllib.request.Request(url, headers={"User-Agent": "perbarui-unduhan"})
    with urllib.request.urlopen(req, timeout=300) as r:
        while True:
            potong = r.read(1024 * 1024)
            if not potong:
                break
            h.update(potong)
    return h.hexdigest()


def ganti_isi(teks, id_elemen, tag, isi_baru):
    pola = re.compile(
        r'(<{}[^>]*\bid="{}"[^>]*>).*?(</{}>)'.format(tag, re.escape(id_elemen), tag),
        re.DOTALL)
    baru, n = pola.subn(lambda m: m.group(1) + isi_baru + m.group(2), teks, count=1)
    if n == 0:
        raise SystemExit(f"GAGAL: elemen #{id_elemen} tidak ditemukan")
    return baru


def ganti_href(teks, id_elemen, url_baru):
    pola = re.compile(
        r'(<a[^>]*\bid="{}"[^>]*href=")[^"]*(")'.format(re.escape(id_elemen)))
    baru, n = pola.subn(lambda m: m.group(1) + url_baru + m.group(2), teks, count=1)
    if n == 0:
        raise SystemExit(f"GAGAL: tautan #{id_elemen} tidak ditemukan")
    return baru


def ambil_isi(teks, id_elemen, tag):
    m = re.search(
        r'<{}[^>]*\bid="{}"[^>]*>(.*?)</{}>'.format(tag, re.escape(id_elemen), tag),
        teks, re.DOTALL)
    return m.group(1).strip() if m else ""


def daftar_catatan(teks_catatan):
    baris_semua = [b.strip() for b in (teks_catatan or "").splitlines()]
    baris_semua = [b for b in baris_semua if b]
    # Baris pertama yang berakhir ":" adalah judul (mis. "ELNUX mainnet — ...:"),
    # bukan butir — lewati supaya tidak jadi bullet.
    if baris_semua and baris_semua[0].endswith(":"):
        baris_semua = baris_semua[1:]
    butir = []
    for baris in baris_semua:
        if baris.startswith("- "):
            baris = baris[2:].strip()
        # Butir ikon launcher (oranye testnet / hijau mainnet) sudah lewat
        # masanya — jangan tampilkan lagi di halaman unduh.
        if "ikon launcher" in baris.lower():
            continue
        butir.append("<li>{}</li>".format(html.escape(baris)))
    return "\n      ".join(butir)


def perbarui_elnux(root):
    print("ELNUX: ambil update.json ...")
    data = ambil_json(ELNUX_JSON)
    versi = data["versi"]  # mis. "Build 123"
    berkas = root + "/elnux/index.html"
    with open(berkas, encoding="utf-8") as f:
        teks = f.read()
    awal = teks
    teks = ganti_isi(teks, "lencana-versi", "span", "Mainnet &middot; " + html.escape(versi))
    teks = ganti_isi(teks, "judul-build", "span", html.escape(versi))
    for kunci, id_unduh, id_sha, id_ukuran in [
        ("", "unduh-arm64", "sha-arm64", "ukuran-arm64"),
        ("V7a", "unduh-v7a", "sha-v7a", "ukuran-v7a"),
        ("X64", "unduh-x64", "sha-x64", "ukuran-x64"),
    ]:
        url = data["urlUnduh" + kunci]
        teks = ganti_href(teks, id_unduh, url)
        teks = ganti_isi(teks, id_sha, "code", "SHA-256: " + data["sha256" + kunci])
        mb = ukuran_mb(url)
        if mb:
            teks = ganti_isi(teks, id_ukuran, "span", mb)
    teks = ganti_isi(teks, "catatan", "ul", daftar_catatan(data.get("catatanId", "")))
    if teks != awal:
        with open(berkas, "w", encoding="utf-8") as f:
            f.write(teks)
        print(f"  ELNUX diperbarui ke {versi}")
        return True
    print(f"  ELNUX sudah terbaru ({versi})")
    return False


def perbarui_nukids(root):
    print("NuKids: ambil update.json ...")
    data = ambil_json(NUKIDS_JSON)
    vc = int(data["versionCode"])
    berkas = root + "/nukids/index.html"
    with open(berkas, encoding="utf-8") as f:
        teks = f.read()
    awal = teks
    lencana_lama = ambil_isi(teks, "lencana-versi", "span")
    m = re.search(r"Build (\d+)", lencana_lama)
    vc_lama = int(m.group(1)) if m else None
    teks = ganti_isi(teks, "lencana-versi", "span", f"Build {vc}")
    teks = ganti_isi(teks, "judul-build", "span", f"Build {vc}")
    url_arm = data["urlUnduh"]
    teks = ganti_href(teks, "unduh-arm64", url_arm)
    teks = ganti_isi(teks, "sha-arm64", "code", "SHA-256: " + data["sha256"])
    mb = ukuran_mb(url_arm)
    if mb:
        teks = ganti_isi(teks, "ukuran-arm64", "span", mb)
    url_x64 = url_arm.replace("nukids-arm64-v8a.apk", "nukids-x86_64.apk")
    teks = ganti_href(teks, "unduh-x64", url_x64)
    mb = ukuran_mb(url_x64)
    if mb:
        teks = ganti_isi(teks, "ukuran-x64", "span", mb)
    sha_x64_lama = ambil_isi(teks, "sha-x64", "code").replace("SHA-256:", "").strip()
    if vc_lama != vc or not re.fullmatch(r"[0-9a-f]{64}", sha_x64_lama or ""):
        print("  versionCode berubah, unduh APK x86_64 untuk SHA-256 ...")
        teks = ganti_isi(teks, "sha-x64", "code", "SHA-256: " + unduh_sha256(url_x64))
    teks = ganti_isi(teks, "catatan", "ul", daftar_catatan(data.get("catatan", "")))
    if teks != awal:
        with open(berkas, "w", encoding="utf-8") as f:
            f.write(teks)
        print(f"  NuKids diperbarui ke Build {vc}")
        return True
    print(f"  NuKids sudah terbaru (Build {vc})")
    return False


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--root", default=".")
    args = parser.parse_args()
    berubah = False
    gagal = []
    for nama, fungsi in [("ELNUX", perbarui_elnux), ("NuKids", perbarui_nukids)]:
        try:
            berubah = fungsi(args.root) or berubah
        except SystemExit as e:
            # Satu sisi mati (mis. update.json NuKids 404 selama VPS
            # belum pulih) tidak boleh memblokir commit sisi lain.
            print(f"  PERINGATAN: {nama} dilewati: {e}")
            gagal.append(nama)
    print("ADA PERUBAHAN" if berubah else "TIDAK ADA PERUBAHAN")
    if len(gagal) == 2:
        raise SystemExit("GAGAL: kedua sisi tidak bisa diperbarui")


if __name__ == "__main__":
    main()
