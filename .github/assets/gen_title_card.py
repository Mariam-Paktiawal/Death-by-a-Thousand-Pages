#!/usr/bin/env python3

from PIL import Image, ImageDraw, ImageFont
import sys

W, H = 1920, 880
BG = (13, 17, 23)

img = Image.new('RGB', (W, H), BG)
d = ImageDraw.Draw(img)


def load_font(sz):
    for p in [
        "/usr/share/fonts/truetype/dejavu/DejaVuSansMono.ttf",
        "/usr/share/fonts/truetype/ubuntu/UbuntuMono-R.ttf",
        "/System/Library/Fonts/Menlo.ttc",
    ]:
        try:
            return ImageFont.truetype(p, sz)
        except (OSError, IOError):
            continue
    return ImageFont.load_default()


F_LABEL = load_font(38)
F_NODE  = load_font(28)
F_BUCK  = load_font(22)
F_ENTRY = load_font(22)

GREEN   = (63, 185, 80)
RED     = (248, 81, 73)
FG      = (200, 210, 220)
RB_RED  = (70, 12, 12)
RB_BLK  = (0, 0, 0)

LW  = 3
TIP = 14
TW  = 8


def centered_text(y, text, font, color):
    tw = d.textlength(text, font=font)
    d.text(((W - tw) / 2, y), text, fill=color, font=font)


def draw_box(cx, cy, w, h, label, font, outline, fill=None, text_color=FG):
    x0 = cx - w // 2
    y0 = cy - h // 2
    d.rectangle([x0, y0, x0 + w, y0 + h], outline=outline, fill=fill,
                width=LW)
    tw = d.textlength(label, font=font)
    bbox = d.textbbox((0, 0), label, font=font)
    th = bbox[3] - bbox[1]
    d.text((cx - tw / 2, cy - th / 2 - bbox[1]), label, fill=text_color,
           font=font)


def arrow_down(x, y1, y2, color, lw=LW):
    d.line([(x, y1), (x, y2 - TIP)], fill=color, width=lw)
    d.polygon([(x, y2), (x - TW, y2 - TIP), (x + TW, y2 - TIP)], fill=color)


CX = W // 2
LABEL_H = 46
LABEL_GAP = 14

TNODE_W, TNODE_H = 130, 50
L1 = 180
TVGAP = 100

BUCKET_W = 110
BUCKET_H = 40
N_BUCKETS = 8
ENODE_W = 98
ENODE_H = 38
CHAIN_GAP = 40
ENODE_GAP = 34

tree_section = LABEL_H + LABEL_GAP + TNODE_H // 2 + 2 * TVGAP + TNODE_H // 2
block_sep = 50
hash_label_h = LABEL_H + LABEL_GAP
max_chain = 2
hash_section = hash_label_h + BUCKET_H + CHAIN_GAP \
               + max_chain * ENODE_H + (max_chain - 1) * ENODE_GAP

total_h = tree_section + block_sep + hash_section
y0 = (H - total_h) // 2

tree_label_y = y0
tree_l0 = y0 + LABEL_H + LABEL_GAP + TNODE_H // 2
tree_l1 = tree_l0 + TVGAP
tree_l2 = tree_l1 + TVGAP

hash_label_y = y0 + tree_section + block_sep
bucket_cy = hash_label_y + hash_label_h + BUCKET_H // 2
chain_top = bucket_cy + BUCKET_H // 2 + CHAIN_GAP

centered_text(tree_label_y, "struct vm_area_struct", F_LABEL, GREEN)

node_defs = [
    ("VMA C", (CX, tree_l0),                RB_BLK),
    ("VMA A", (CX - L1, tree_l1),           RB_RED),
    ("VMA E", (CX + L1, tree_l1),           RB_RED),
    ("VMA B", (CX - L1 + L1 // 2, tree_l2), RB_BLK),
    ("VMA D", (CX + L1 - L1 // 2, tree_l2), RB_BLK),
]

nodes = {name: pos for name, pos, _ in node_defs}

for p, c in [("VMA C", "VMA A"), ("VMA C", "VMA E"),
             ("VMA A", "VMA B"), ("VMA E", "VMA D")]:
    px, py = nodes[p]
    ccx, ccy = nodes[c]
    d.line([(px, py + TNODE_H // 2), (ccx, ccy - TNODE_H // 2)],
           fill=GREEN, width=LW)

for name, (ncx, ncy), fill in node_defs:
    draw_box(ncx, ncy, TNODE_W, TNODE_H, name, F_NODE, GREEN, fill=fill)

centered_text(hash_label_y, "struct vma_hash_entry", F_LABEL, RED)

bx0 = (W - N_BUCKETS * BUCKET_W) // 2

for i in range(N_BUCKETS):
    bcx = bx0 + i * BUCKET_W + BUCKET_W // 2
    draw_box(bcx, bucket_cy, BUCKET_W - 2, BUCKET_H, str(i), F_BUCK, RED,
             text_color=FG)

chains = {
    0: ["VMA C"],
    2: ["VMA A", "VMA C"],
    4: ["VMA C", "VMA E"],
    6: ["VMA B", "VMA D"],
    7: ["VMA C"],
}

for bucket_idx, entries in chains.items():
    bcx = bx0 + bucket_idx * BUCKET_W + BUCKET_W // 2
    arrow_down(bcx, bucket_cy + BUCKET_H // 2, chain_top, RED)

    for j, label in enumerate(entries):
        ey = chain_top + j * (ENODE_H + ENODE_GAP) + ENODE_H // 2
        draw_box(bcx, ey, ENODE_W, ENODE_H, label, F_ENTRY, RED)
        if j < len(entries) - 1:
            next_top = chain_top + (j + 1) * (ENODE_H + ENODE_GAP)
            arrow_down(bcx, ey + ENODE_H // 2, next_top, RED)

out = sys.argv[1] if len(sys.argv) > 1 else "title_card.png"
img.save(out, "PNG")
print(f"Saved {W}x{H} to {out}")
