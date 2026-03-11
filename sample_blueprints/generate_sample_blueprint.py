"""
generate_sample_blueprint.py — uses reportlab (no network)
Single-floor office: 11 rooms, 2 exits, 1 existing extinguisher (under-placed for demo)
"""
from pathlib import Path
from reportlab.pdfgen import canvas
from reportlab.lib.pagesizes import landscape, letter
from reportlab.lib.colors import HexColor, white, black

OUTPUT = Path(__file__).parent / "sample_office_floor_plan.pdf"
W, H = landscape(letter)  # 792 x 612 pt

WALL   = HexColor("#1a1d2e")
FLOOR  = HexColor("#f5f3ee")
CORR   = HexColor("#ebe8e0")
KITCH  = HexColor("#fdf0d5")
HAZ    = HexColor("#fff0d0")
DOOR   = HexColor("#2563eb")
EXIT   = HexColor("#16a34a")
TEXT   = HexColor("#1e2030")
DIM    = HexColor("#7a80a0")
GRID   = HexColor("#dde0ea")
EXT_G  = HexColor("#15803d")
TITLEBG= HexColor("#1a2040")

def go():
    c = canvas.Canvas(str(OUTPUT), pagesize=(W, H))
    M = 45
    BX, BY = M + 15, M + 50
    BW = W - M*2 - 125
    BH = H - M*2 - 72

    CORR_H = 48
    CORR_Y = BY + BH * 0.40
    TOP_Y  = BY + BH

    # grid
    c.setStrokeColor(GRID); c.setLineWidth(0.3)
    for x in range(int(BX), int(BX+BW), 72): c.line(x, BY, x, TOP_Y)
    for y in range(int(BY), int(TOP_Y), 72): c.line(BX, y, BX+BW, y)

    # title block
    c.setFillColor(TITLEBG); c.rect(BX, TOP_Y+5, BW, 26, fill=1, stroke=0)
    c.setFillColor(white); c.setFont("Helvetica-Bold", 9)
    c.drawString(BX+10, TOP_Y+14, "ACME TECH INC.  —  FLOOR 1 PLAN  —  SCALE: 1\" = 24'-0\"")
    c.setFont("Helvetica", 7); c.drawRightString(BX+BW-8, TOP_Y+14, "DWG NO: A-101  REV: 0")

    # outer walls
    c.setFillColor(FLOOR); c.setStrokeColor(WALL); c.setLineWidth(3)
    c.rect(BX, BY, BW, BH, fill=1, stroke=1)

    def room(x, y, w, h, num, lbl, fill=None, haz=False):
        f = fill or FLOOR
        c.setFillColor(f); c.setStrokeColor(WALL); c.setLineWidth(1.8)
        c.rect(x, y, w, h, fill=1, stroke=1)
        cx_, cy_ = x+w/2, y+h/2
        c.setFillColor(TEXT); c.setFont("Helvetica-Bold", 7.5)
        c.drawCentredString(cx_, cy_+5, num)
        c.setFillColor(DIM); c.setFont("Helvetica", 6)
        c.drawCentredString(cx_, cy_-6, lbl)
        if haz:
            c.setFillColor(HexColor("#cc4400")); c.setFont("Helvetica-Bold", 5.5)
            c.drawCentredString(cx_, cy_-18, "HIGH VOLTAGE")

    # corridor
    c.setFillColor(CORR); c.setStrokeColor(WALL); c.setLineWidth(1.5)
    c.rect(BX, CORR_Y, BW, CORR_H, fill=1, stroke=1)
    c.setFillColor(DIM); c.setFont("Helvetica", 6.5)
    c.drawCentredString(BX+BW/2, CORR_Y+CORR_H/2-3, "MAIN CORRIDOR — 13'-0\" WIDE")

    REC=105; O1=100; O2=100; CF1=130; EL=80; BT=80; KT=95; CF2=130
    OO = REC+O1+O2
    bot_h = CORR_Y - BY
    top_h = TOP_Y - (CORR_Y + CORR_H)
    top_b = CORR_Y + CORR_H

    # south rooms
    room(BX,             BY, REC, bot_h, "101", "RECEPTION")
    room(BX+REC,         BY, O1,  bot_h, "102", "OFFICE 1")
    room(BX+REC+O1,      BY, O2,  bot_h, "103", "OFFICE 2")
    room(BX+REC+O1+O2,   BY, CF1, bot_h, "104", "CONF. RM 1")
    room(BX+REC+O1+O2+CF1, BY, EL, bot_h, "105", "ELECTRICAL", fill=HAZ, haz=True)
    bx0 = BX+REC+O1+O2+CF1+EL
    bts = int(bot_h*0.5)
    room(bx0, BY+bts, BT, bot_h-bts, "106", "BATH M")
    room(bx0, BY,     BT, bts,        "107", "BATH F")
    rem_s = BX+BW - (bx0+BT)
    if rem_s > 5: room(bx0+BT, BY, rem_s, bot_h, "108", "STORAGE")

    # north rooms
    room(BX,        top_b, OO,  top_h, "109", "OPEN PLAN OFFICE")
    c.setFillColor(TEXT); c.setFont("Helvetica-Bold", 9)
    c.drawCentredString(BX+OO/2, top_b+top_h/2+4, "109")
    c.setFillColor(DIM); c.setFont("Helvetica", 7)
    c.drawCentredString(BX+OO/2, top_b+top_h/2-9, "OPEN PLAN OFFICE")

    room(BX+OO,        top_b, CF2, top_h, "110", "CONF. RM 2")
    room(BX+OO+CF2,    top_b, KT,  top_h, "111", "KITCHEN", fill=KITCH)
    c.setFillColor(HexColor("#8b4513")); c.setFont("Helvetica", 6)
    c.drawCentredString(BX+OO+CF2+KT/2, top_b+top_h/2-18, "GAS RANGE")
    rem_t = BX+BW - (BX+OO+CF2+KT)
    if rem_t > 5: room(BX+OO+CF2+KT, top_b, rem_t, top_h, "112", "STORAGE")

    # doors
    def door(x, y, w=18, clr=DOOR):
        c.setFillColor(clr); c.setLineWidth(0)
        c.rect(x, y-2, w, 4, fill=1, stroke=0)
        c.setStrokeColor(clr); c.setLineWidth(1)
        c.arc(x-2, y-w*0.8, x+w*1.4, y+w*0.8, startAng=90, extent=90)

    def exit_mark(x, y, lbl):
        c.setFillColor(EXIT); c.setLineWidth(0)
        c.rect(x, y-3, 26, 6, fill=1, stroke=0)
        c.setFillColor(EXIT); c.setFont("Helvetica-Bold", 5.5)
        c.drawString(x, y-13, lbl)

    exit_mark(BX+55, BY, "MAIN ENTRANCE (EXIT)")
    exit_mark(BX+BW-90, TOP_Y, "EMERGENCY EXIT")

    for dx in [BX+REC/2-9, BX+REC+O1/2-9, BX+REC+O1+O2/2-9,
               BX+REC+O1+O2+CF1/2-9, BX+REC+O1+O2+CF1+EL/2-9]:
        door(dx, CORR_Y)
    for dx in [BX+OO/2-9, BX+OO+CF2/2-9, BX+OO+CF2+KT/2-9]:
        door(dx, CORR_Y+CORR_H)

    # existing extinguisher (one only — deliberately insufficient)
    ex, ey = BX+28, CORR_Y+CORR_H/2
    c.setFillColor(EXT_G); c.setStrokeColor(EXT_G); c.setLineWidth(2)
    c.circle(ex, ey, 9, fill=1, stroke=1)
    c.setFillColor(white); c.setFont("Helvetica-Bold", 5.5)
    c.drawCentredString(ex, ey-2, "FE")
    c.setFillColor(DIM); c.setFont("Helvetica", 5)
    c.drawCentredString(ex, ey-14, "EXIST.")

    # scale bar
    sb_x, sb_y = BX, BY-30
    c.setFillColor(WALL); c.rect(sb_x, sb_y, 72, 7, fill=1, stroke=0)
    c.setFillColor(HexColor("#cccccc")); c.rect(sb_x+36, sb_y, 36, 7, fill=1, stroke=0)
    c.setFillColor(TEXT); c.setFont("Helvetica", 5.5)
    c.drawString(sb_x, sb_y-9, "0     12'    24'")
    c.drawString(sb_x+90, sb_y, "SCALE: 1\" = 24'-0\"")

    # north arrow
    nx, ny = W-M-30, BY+30
    c.setStrokeColor(WALL); c.setFillColor(WALL); c.setLineWidth(1.5)
    c.line(nx, ny, nx, ny+28)
    c.setFont("Helvetica-Bold", 10); c.drawCentredString(nx, ny+31, "N")

    # room schedule
    lx, ly = W-M-110, BY+BH-8
    c.setFillColor(HexColor("#f0f0f5")); c.setStrokeColor(WALL); c.setLineWidth(0.8)
    c.rect(lx-5, ly-162, 122, 172, fill=1, stroke=1)
    c.setFillColor(TEXT); c.setFont("Helvetica-Bold", 7)
    c.drawString(lx, ly-10, "ROOM SCHEDULE")
    sched = [("101","Reception"),("102","Office 1"),("103","Office 2"),
             ("104","Conference Rm 1"),("105","Electrical / Server"),
             ("106","Bathroom (M)"),("107","Bathroom (F)"),("108","Storage"),
             ("109","Open Plan Office"),("110","Conference Rm 2"),
             ("111","Kitchen"),("112","Storage")]
    c.setFont("Helvetica", 5.8)
    for i,(n,nm) in enumerate(sched):
        c.setFillColor(TEXT); c.drawString(lx, ly-24-i*11.5, f"{n}  {nm}")

    c.save()
    print(f"✅  {OUTPUT}")
    print(f"   Building ~{BW/72*24:.0f}ft x {BH/72*24:.0f}ft  |  12 rooms  |  2 exits  |  1 FE")

if __name__ == "__main__":
    go()
