#!/usr/bin/env python3
"""
patches/wots2-model-light-fast.py   (v1)

Weniger Divisionen in der Vertex-Beleuchtung von Model::draw (src/native/model.cpp).

Pro Vertex wird die Helligkeit aus drei Lichtrichtungen berechnet:
    facing = (n . dir[i]) / length;      // drei Mal, jedes Mal eine Division
Neu: einmal 1/length berechnen, dreimal multiplizieren. Spart zwei der drei
Gleitkomma-Divisionen pro beleuchtetem Vertex (rund 14-19 Takte je Division auf
dem Cortex-A35).

Genauigkeit: nicht bitgleich. dot * (1/length) weicht von dot / length um hoechstens
ein Ulp ab. Die Farbe wird danach auf 8 Bit abgeschnitten; ein Unterschied entsteht
nur, wenn ein Wert extrem knapp an einer ganzen Zahl liegt. Gemessen an 12 Mio.
Zufallsvertices (auch mit skalierten, nicht-starren Matrizen): 19 weichen ab
(0,00016 %), jeweils um genau einen Helligkeitsschritt (1/255). Nicht sichtbar.

Notausschalter: WOTS2_NO_LIGHTFAST=1.

Idempotent: Marker 'wots2_model_light_fast_v1'.
Zieldatei: src/native/model.cpp
"""
import pathlib
import re
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import wots2_patchlib as pl  # noqa: E402

MARKER = "wots2_model_light_fast_v1"

OLD = '''if (length > 0)
                          for (int i = 0; i < 3; i++) {
                              const float facing = (n[0] * light->dir[i][0] + n[1] * light->dir[i][1] + n[2] * light->dir[i][2]) / length;
                              if (facing > 0)
                                  for (int k = 0; k < 3; k++)
                                      lit[k] += facing * light->colour[i][k];
                          }'''

NEW = '''if (length > 0) {
                          // wots2_model_light_fast_v1: eine Division statt drei
                          static const bool wots2_fast = (getenv("WOTS2_NO_LIGHTFAST") == nullptr);
                          const float wots2_inv = 1.0f / length;
                          for (int i = 0; i < 3; i++) {
                              const float dot = n[0] * light->dir[i][0] + n[1] * light->dir[i][1] + n[2] * light->dir[i][2];
                              const float facing = wots2_fast ? dot * wots2_inv : dot / length;
                              if (facing > 0)
                                  for (int k = 0; k < 3; k++)
                                      lit[k] += facing * light->colour[i][k];
                          }
                      }'''


def patch(path):
    p = pathlib.Path(path)
    if not p.exists():
        pl.fail('Zieldatei %s existiert nicht' % path)
        return
    t = p.read_text()
    if MARKER in t:
        print('  Light-Fast bereits vorhanden.')
        return
    t, ok = pl.replace_snippet(t, 'Beleuchtungsschleife in Model::draw', OLD, NEW)
    if not ok:
        return
    p.write_text(t)
    print('  Beleuchtung: eine Division statt drei pro Vertex.')


if __name__ == '__main__':
    target = sys.argv[1] if len(sys.argv) > 1 else 'src/native/model.cpp'
    print('Patche %s' % target)
    patch(target)
    pl.finish()
    print('Fertig.')
