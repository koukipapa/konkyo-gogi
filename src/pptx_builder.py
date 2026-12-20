from __future__ import annotations

from pathlib import Path

from pptx import Presentation
from pptx.util import Pt

from schemas.state import SlideDeck


def build_pptx(deck: SlideDeck, out_path: Path) -> None:
    prs = Presentation()
    blank_layout = prs.slide_layouts[6]
    for slide_data in sorted(deck.slides, key=lambda s: s.slide_num):
        slide = prs.slides.add_slide(blank_layout)
        title_box = slide.shapes.add_textbox(Pt(40), Pt(30), Pt(640), Pt(60))
        tf = title_box.text_frame
        tf.text = slide_data.title
        tf.paragraphs[0].font.size = Pt(28)
        body = slide.shapes.add_textbox(Pt(40), Pt(100), Pt(640), Pt(400))
        bf = body.text_frame
        bf.clear()
        for i, bullet in enumerate(slide_data.bullets):
            p = bf.paragraphs[0] if i == 0 else bf.add_paragraph()
            p.text = bullet
            p.level = 0
            p.font.size = Pt(18)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    prs.save(str(out_path))