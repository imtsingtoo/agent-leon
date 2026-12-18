"""Build the fictional demo PDF with coloured highlight annotations (stdlib only).

    python3 tests/make_demo_pdf.py            # writes the demo PDF into example/
    make_pdf(pages, objstm=True)              # bytes, with annotations packed in a compressed object stream

Each highlighted item is a whole line, so the highlight's QuadPoints cover exactly that line's text.
"""
import os
import zlib

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "..", "example", "chemistry", "sources", "Kitchen Chemistry Primer",
                   "Kitchen Chemistry Primer.pdf")

# (text, size, colour or None, comment)
RED, PURPLE, YELLOW, BLUE = (0.918, 0.322, 0.322), (0.733, 0.380, 0.898), (1.0, 0.816, 0.0), (0.031, 0.427, 0.867)
PAGES = [
    [("Kitchen Chemistry Primer", 18, None, ""),
     ("1. Browning", 13, BLUE, "Section 1"),
     ("The Maillard reaction joins sugars and amino acids above about 140 degrees C.", 10, RED, "Why seared food tastes savoury"),
     ("Dry surfaces brown faster, because water holds the surface at 100 degrees C.", 10, RED, ""),
     ("Most home cooks meet it every day without naming it.", 10, None, ""),
     ("Maillard reaction", 10, PURPLE, ""),
     ("Caramelization is the browning of sugar alone, without protein.", 10, YELLOW, "")],
    [("2. Emulsions", 13, BLUE, "Section 2"),
     ("Mustard keeps a vinaigrette together because it coats the oil droplets.", 10, RED, "Try this in the vinaigrette project"),
     ("emulsifier", 10, PURPLE, ""),
     ("An emulsion is a mix of two liquids that normally separate.", 10, YELLOW, ""),
     ("Shaking only delays the separation; it does not prevent it.", 10, None, "")],
]


def _esc(t):
    return t.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")


def make_pdf(pages=PAGES, objstm=False):
    W, H, X = 612, 792, 72
    objs = {1: b"<< /Type /Catalog /Pages 2 0 R >>", 3: b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>"}
    kids, annot_objs, nxt = [], {}, 4
    for lines in pages:
        page_no, content_no = nxt, nxt + 1
        nxt += 2
        y, ops, annots = H - 90, [], []
        for text, size, colour, comment in lines:
            ops.append(f"BT /F1 {size} Tf {X} {y} Td ({_esc(text)}) Tj ET")
            if colour:
                width = 0.5 * size * len(text) + 4  # generous: the whole line is the highlight
                x0, x1, y0, y1 = X - 2, min(W - 36, X + width), y - 0.25 * size, y + 0.9 * size
                quad = f"{x0:.1f} {y1:.1f} {x1:.1f} {y1:.1f} {x0:.1f} {y0:.1f} {x1:.1f} {y0:.1f}"
                c = " ".join(f"{v:.3f}" for v in colour)
                annot_objs[nxt] = (f"<< /Type /Annot /Subtype /Highlight /Rect [{x0:.1f} {y0:.1f} {x1:.1f} {y1:.1f}] "
                                   f"/QuadPoints [{quad}] /C [{c}] /T (demo) /Contents ({_esc(comment)}) "
                                   f"/P {page_no} 0 R /F 4 >>").encode()
                annots.append(f"{nxt} 0 R")
                nxt += 1
            y -= size * 2.2
        stream = "\n".join(ops).encode()
        objs[content_no] = b"<< /Length %d >>\nstream\n" % len(stream) + stream + b"\nendstream"
        objs[page_no] = (f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 {W} {H}] /Contents {content_no} 0 R "
                         f"/Resources << /Font << /F1 3 0 R >> >> /Annots [{' '.join(annots)}] >>").encode()
        kids.append(f"{page_no} 0 R")
    objs[2] = f"<< /Type /Pages /Kids [{' '.join(kids)}] /Count {len(kids)} >>".encode()
    if objstm:  # annotations inside a compressed object stream (as many PDF writers do)
        nums = sorted(annot_objs)
        body, head = b"", []
        for n in nums:
            head.append(f"{n} {len(body)}")
            body += annot_objs[n] + b"\n"
        header = (" ".join(head) + "\n").encode()
        data = zlib.compress(header + body)
        objs[nxt] = (f"<< /Type /ObjStm /N {len(nums)} /First {len(header)} /Filter /FlateDecode "
                     f"/Length {len(data)} >>\nstream\n").encode() + data + b"\nendstream"
    else:
        objs.update(annot_objs)
    out, offsets = bytearray(b"%PDF-1.5\n%\xe2\xe3\xcf\xd3\n"), {}
    for n in sorted(objs):
        offsets[n] = len(out)
        out += b"%d 0 obj\n" % n + objs[n] + b"\nendobj\n"
    size = max(objs) + 1
    xref = len(out)
    out += b"xref\n0 %d\n0000000000 65535 f \n" % size
    for n in range(1, size):
        out += b"%010d 00000 n \n" % offsets[n] if n in offsets else b"0000000000 65535 f \n"
    out += b"trailer\n<< /Size %d /Root 1 0 R >>\nstartxref\n%d\n%%%%EOF\n" % (size, xref)
    return bytes(out)


if __name__ == "__main__":
    with open(OUT, "wb") as fh:
        fh.write(make_pdf())
    print(f"wrote {os.path.relpath(OUT)}")
