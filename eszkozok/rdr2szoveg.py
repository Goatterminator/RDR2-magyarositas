#!/usr/bin/env python3
"""RDR2 feliratok kinyerése, ellenőrzése és összerakása.

  kinyer  DUMP KÜLDETÉS...   angol sorok -> forras/<küldetés>.tsv
  ellenoriz [KÜLDETÉS...]    a forditas/ és a forras/ összevetése
  epit    KIMENET.xml [KÜLDETÉS...]   forditas/ -> egy Translation.xml

DUMP: a github.com/cedricalpatch/Red-Dead-Redemption-2-Text-Files másolata.
KÜLDETÉS: a szövegtábla neve (wnt1aud) vagy azonosítója (0xCDD9BE04).
"""
import re
import sys
from pathlib import Path
from xml.sax.saxutils import escape

GYOKER = Path(__file__).resolve().parent.parent
FORRAS, FORDITAS = GYOKER / "forras", GYOKER / "forditas"
SOR = re.compile(r"^\s*(0x[0-9A-Fa-f]{8})\s*=\s*(.*)$")
KOD = re.compile(r"~[^~]*~")
JEL = "[ELLENŐRIZD]"


def joaat(nev):
    h = 0
    for b in nev.lower().encode():
        h = (h + b) & 0xFFFFFFFF
        h = (h + (h << 10)) & 0xFFFFFFFF
        h ^= h >> 6
    h = (h + (h << 3)) & 0xFFFFFFFF
    h ^= h >> 11
    return (h + (h << 15)) & 0xFFFFFFFF


def lathato(szoveg):
    return KOD.sub("", szoveg).strip()


def dekodol(nyers):
    """A dump vegyes kódolású: UTF-8, néhol Windows-1252."""
    try:
        return nyers.decode("utf-8-sig")
    except UnicodeDecodeError:
        return nyers.decode("cp1252", errors="replace")


def tsv(ut):
    """A fájl sorai {azonosító: szöveg} alakban, és a hibás sorok listája."""
    sorok, hibak = {}, []
    for n, sor in enumerate(ut.read_text(encoding="utf-8").splitlines(), 1):
        if not sor.strip():
            continue
        azon, tab, szoveg = sor.partition("\t")
        if not tab or not re.fullmatch(r"0x[0-9A-F]{8}", azon):
            hibak.append(f"{n}. sor: rossz formátum")
        elif azon in sorok:
            hibak.append(f"{azon}: kétszer szerepel")
        else:
            sorok[azon] = szoveg
    return sorok, hibak


def kinyer(dump, nevek):
    FORRAS.mkdir(exist_ok=True)
    for nev in nevek:
        h = nev[2:].upper() if nev.startswith("0x") else f"{joaat(nev):08X}"
        jeloltek = [Path(dump, f"0x{h[0]}", f"0x{h}.txt"), Path(dump, f"{nev}.txt")]
        ut = next((j for j in jeloltek if j.exists()), None)
        if ut is None:
            sys.exit(f"{nev}: nincs ilyen szövegtábla a dumpban")
        ki = []
        for nyers in ut.read_bytes().split(b"\n"):
            m = SOR.match(dekodol(nyers))
            if m and m[2].startswith("~z~") and lathato(m[2]):
                ki.append(f"0x{m[1][2:].upper()}\t{m[2].rstrip()}\n")
        (FORRAS / f"{nev}.tsv").write_text("".join(ki), encoding="utf-8")
        print(f"{nev}: {len(ki)} sor")


def ellenoriz(nevek):
    nevek = nevek or sorted(p.stem for p in FORDITAS.glob("*.tsv"))
    osszes_hiba = 0
    for nev in nevek:
        en, _ = tsv(FORRAS / f"{nev}.tsv")
        ut = FORDITAS / f"{nev}.tsv"
        hu, hibak = tsv(ut) if ut.exists() else ({}, ["nincs fordítás"])
        hibak += [f"{a}: hiányzik" for a in en if a not in hu]
        hibak += [f"{a}: ismeretlen azonosító" for a in hu if a not in en]
        hosszu = azonos = 0
        for a in en.keys() & hu.keys():
            e, m = en[a], hu[a]
            if KOD.findall(e) != KOD.findall(m) or m.count("~") % 2:
                hibak.append(f"{a}: eltérő kódok: {KOD.findall(e)} / {KOD.findall(m)}")
            if not lathato(m):
                hibak.append(f"{a}: üres fordítás")
            le, lm = len(lathato(e)), len(lathato(m.replace(JEL, "")))
            hosszu += lm > 25 and lm > le * 1.3
            azonos += lathato(e) == lathato(m) and " " in lathato(e)
        jelolt = sum(JEL in v for v in hu.values())
        print(f"{nev}: {len(hu)}/{len(en)} sor, {len(hibak)} hiba, "
              f"{jelolt} ellenőrizendő, {hosszu} hosszú, {azonos} változatlan")
        for h in hibak[:20]:
            print("   ", h)
        osszes_hiba += len(hibak)
    return 1 if osszes_hiba else 0


def epit(kimenet, nevek):
    sorok = {}
    for ut in [FORDITAS / f"{n}.tsv" for n in nevek] or sorted(FORDITAS.glob("*.tsv")):
        uj, hibak = tsv(ut)
        if hibak:
            sys.exit(f"{ut.name}: {hibak[0]}")
        for a, sz in uj.items():
            sz = sz.replace(JEL, "").rstrip()
            if sorok.setdefault(a, sz) != sz:
                sys.exit(f"{a}: két fájlban eltérő fordítással szerepel ({ut.name})")
    with open(kimenet, "w", encoding="utf-8", newline="\n") as f:
        f.write("<?xml version='1.0' encoding='utf-8'?>\n<StringTable>\n")
        for a, sz in sorok.items():
            f.write(f'  <String id="{a}">{escape(sz)}</String>\n')
        f.write("</StringTable>\n")
    print(f"{kimenet}: {len(sorok)} sor")


if __name__ == "__main__":
    match sys.argv[1:]:
        case ["kinyer", dump, *nevek] if nevek:
            kinyer(dump, nevek)
        case ["ellenoriz", *nevek]:
            sys.exit(ellenoriz(nevek))
        case ["epit", kimenet, *nevek]:
            epit(kimenet, nevek)
        case _:
            sys.exit(__doc__)
