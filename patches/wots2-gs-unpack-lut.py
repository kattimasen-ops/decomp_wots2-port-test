#!/usr/bin/env python3
"""
patches/wots2-gs-unpack-lut.py   (v1)

Schnellere Farb-Umwandlung in src/hal/gs.cpp. unpack() wandelt jede GS-Farbe pro
Vertex in vier Floats um und teilt dabei durch 'scale' (128 oder 255). Weil scale
erst zur Laufzeit feststeht, sind das pro Vertex drei echte Gleitkomma-Divisionen.
Auf dem Cortex-A35 kostet jede rund 14-19 Takte und laeuft nicht parallel. Bei
einigen 100 000 Vertices pro Frame (draw_mesh wird fuer jede Dreiecksecke gerufen)
ist das spuerbar.

Neu: Zwei Tabellen mit je 256 Eintraegen, beim Programmstart einmal mit exakt
derselben Rechnung gefuellt ((float)i / 128.0f und (float)i / 255.0f). unpack() liest
nur noch nach. Das Ergebnis ist BITGLEICH zum Original (alle 256 Werte x beide
Skalen sowie 40 Mio. Zufallsfarben geprueft).

Der Patch prueft den Rumpf von unpack() streng und tut nichts, wenn er anders aussieht.

Idempotent: Marker 'wots2_gs_unpack_lut_v1'.
Zieldatei: src/hal/gs.cpp
"""
import pathlib
import re
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import wots2_patchlib as pl  # noqa: E402

MARKER = "wots2_gs_unpack_lut_v1"

SIG = r'static\s+void\s+unpack\s*\(\s*u32\s+rgba\s*,\s*float\s+out\[4\]\s*,\s*bool\s+textured\s*=\s*true\s*\)'

EXPECTED = '''
    const float scale = textured ? 128.0f : 255.0f;
    out[0] = (rgba & 0xFF) / scale;
    out[1] = ((rgba >> 8) & 0xFF) / scale;
    out[2] = ((rgba >> 16) & 0xFF) / scale;
    out[3] = ((rgba >> 24) & 0xFF) / 128.0f;
'''

NEW = '''// wots2_gs_unpack_lut_v1 (wots2-gs-unpack-lut.py): Tabellen statt Divisionen, Ergebnis bitgleich.
struct Wots2UnpackLut {
    float v128[256], v255[256];
    Wots2UnpackLut() {
        for (int i = 0; i < 256; i++) {
            v128[i] = (float)i / 128.0f;
            v255[i] = (float)i / 255.0f;
        }
    }
};
static const Wots2UnpackLut s_wots2UnpackLut;
static void unpack(u32 rgba, float out[4], bool textured = true) {
    const float* t = textured ? s_wots2UnpackLut.v128 : s_wots2UnpackLut.v255;
    out[0] = t[rgba & 0xFF];
    out[1] = t[(rgba >> 8) & 0xFF];
    out[2] = t[(rgba >> 16) & 0xFF];
    out[3] = s_wots2UnpackLut.v128[(rgba >> 24) & 0xFF];
}'''


def norm(s):
    s = re.sub(r'//[^\n]*', '', s)
    return re.sub(r'\s+', '', s)


def patch(path):
    p = pathlib.Path(path)
    if not p.exists():
        pl.fail('Zieldatei %s existiert nicht' % path)
        return
    t = p.read_text()
    if MARKER in t:
        print('  Unpack-LUT bereits vorhanden.')
        return
    hit = pl.find_function(t, SIG)
    if hit is None:
        pl.fail('unpack(u32, float[4], bool) nicht gefunden')
        return
    s, b, e = hit
    if norm(t[b + 1:e - 1]) != norm(EXPECTED):
        pl.fail('unpack(): Rumpf sieht anders aus als erwartet (anderer Patch war davor?)')
        return
    t = t[:s] + NEW + t[e:]
    p.write_text(t)
    print('  unpack() liest jetzt aus zwei 256er-Tabellen (bitgleich).')


if __name__ == '__main__':
    target = sys.argv[1] if len(sys.argv) > 1 else 'src/hal/gs.cpp'
    print('Patche %s' % target)
    patch(target)
    pl.finish()
    print('Fertig.')
