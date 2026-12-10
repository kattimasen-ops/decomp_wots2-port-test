#!/usr/bin/env python3
"""
patches/wots2-model-batch-pool.py   (v1)

Weniger Speicher-Allokationen in Model::draw (src/native/model.cpp).

Fuer bewegte Modelle (Figuren) baut Model::draw jeden Frame die 'batches' neu:
'batches.clear()' gibt dabei den Vertex-Speicher jedes Batches frei, und das
naechste 'emplace_back' beginnt wieder bei null. Jeder Batch waechst dann per
push_back durch mehrfaches Verdoppeln und Umkopieren. Bei 20 bis 30 Figuren pro
Frame sind das tausende malloc/free/realloc.

Neu: Vor dem clear() wandert der Vertex-Speicher jedes Batches (geleert, aber mit
Kapazitaet) in einen Pool. Ein neuer Batch bekommt den naechsten freien Speicher
aus dem Pool. Das Ergebnis (Inhalt und Reihenfolge der Vertices) ist identisch,
nur die Zuteilung des Speichers aendert sich. Nur der Pfad fuer bewegte Modelle
('!fixed') ist betroffen, der feste Pfad (Karte) nicht.

Notausschalter: WOTS2_NO_BATCHPOOL=1.

Idempotent: Marker 'wots2_model_batch_pool_v1'.
Zieldatei: src/native/model.cpp
"""
import pathlib
import re
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import wots2_patchlib as pl  # noqa: E402

MARKER = "wots2_model_batch_pool_v1"

SIG = r'void\s+Model::draw\s*\(\s*const\s+float\s*\*\s*pose\s*,\s*sprites::Sheet\s*\*\s*shared\s*,\s*const\s+Lighting\s*\*\s*light\s*\)'

DECL = '''static std::vector<std::vector<hal::gs::Vtx3>> wots2_pool;   // wots2_model_batch_pool_v1: freier Vertex-Speicher
    static const bool wots2_pooled = (getenv("WOTS2_NO_BATCHPOOL") == nullptr);
'''
BEFORE_CLEAR = '''if (!fixed && wots2_pooled) {          // Speicher der Batches vom letzten Frame in den Pool
            for (Batch& wb : batches) {
                wb.verts.clear();
                if (wots2_pool.size() < 128)
                    wots2_pool.push_back(std::move(wb.verts));
            }
        }
        '''
AFTER_EMPLACE = '''
                if (!fixed && wots2_pooled && !wots2_pool.empty()) {
                    batch->verts = std::move(wots2_pool.back());
                    wots2_pool.pop_back();
                }'''


def patch(path):
    p = pathlib.Path(path)
    if not p.exists():
        pl.fail('Zieldatei %s existiert nicht' % path)
        return
    t = p.read_text()
    if MARKER in t:
        print('  Batch-Pool bereits vorhanden.')
        return
    hit = pl.find_function(t, SIG)
    if hit is None:
        pl.fail('Model::draw nicht gefunden')
        return
    s, b, e = hit
    body = t[b:e]

    a = list(re.finditer(pl.flex('static std::vector<Batch> scratch;'), body))
    c = list(re.finditer(pl.flex('batches.clear();'), body))
    d = list(re.finditer(pl.flex('batches.emplace_back(); batch = &batches.back();'), body))
    if len(a) != 1 or len(c) != 1 or len(d) != 1:
        pl.fail('Anker in Model::draw: scratch=%d, clear=%d, emplace_back=%d (erwartet je 1)' % (len(a), len(c), len(d)))
        return
    if 'hal::gs::Vtx3' not in body or 'batch->verts.push_back(point)' not in body:
        pl.fail('Batch-Typ unerwartet (verts ist kein Vektor von hal::gs::Vtx3?)')
        return
    # von hinten nach vorn
    new_body = (body[:d[0].end()] + AFTER_EMPLACE + body[d[0].end():])
    new_body = new_body[:c[0].start()] + BEFORE_CLEAR + new_body[c[0].start():]
    new_body = new_body[:a[0].end()] + '\n    ' + DECL.rstrip('\n') + new_body[a[0].end():]
    t = t[:b] + new_body + t[e:]
    if '<utility>' not in t:
        inc = pl.last_include_end(t)
        if inc < 0:
            pl.fail('kein #include gefunden')
            return
        t = t[:inc] + '#include <utility>\n' + t[inc:]
    p.write_text(t)
    print('  Batch-Pool eingebaut (Vertex-Speicher wird zwischen den Frames wiederverwendet).')


if __name__ == '__main__':
    target = sys.argv[1] if len(sys.argv) > 1 else 'src/native/model.cpp'
    print('Patche %s' % target)
    patch(target)
    pl.finish()
    print('Fertig.')
