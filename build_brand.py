"""Render original PrintCAD release graphics using FreeCAD's bundled Qt."""
from pathlib import Path
import math
import FreeCAD
from PySide6 import QtCore as C,QtGui as G,QtWidgets as Q,QtSvg
app=Q.QApplication.instance() or Q.QApplication([])
base=Path(__file__).resolve().parent
logo=QtSvg.QSvgRenderer(str(base/"PrintCAD/PrintCAD.svg"))
assert logo.isValid()
def sheet(w,h):
    img=G.QImage(w,h,G.QImage.Format_ARGB32)
    img.fill(C.Qt.transparent)
    p=G.QPainter(img)
    p.setRenderHint(G.QPainter.Antialiasing)
    return img,p

img,p=sheet(512,512)
logo.render(p,C.QRectF(0,0,512,512))
p.end()
assert img.save(str(base/"docs/PrintCAD.png"))
img,p=sheet(1280,640)
p.fillRect(img.rect(),G.QColor("#102d3c"))
def label(x,y,text,size,ink,bold=False):
    f=G.QFont("Yu Gothic UI" if not text.isascii() else "Segoe UI")
    f.setPixelSize(size)
    f.setBold(bold)
    p.setFont(f)
    p.setPen(G.QColor(ink))
    p.drawText(x,y,text)
def plane(x,y,z):
    return C.QPointF(947+3.55*(x-y),438+1.74*(x+y)-z)
def line(a,b,ink,w):
    p.setPen(G.QPen(G.QColor(ink),w))
    p.drawLine(a,b)
for i in range(-14,15):
    for side in (1,):
        line(plane(10*i,-130*side,0),plane(10*i,130*side,0),"#1d4151",1)
        line(plane(-130*side,10*i,0),plane(130*side,10*i,0),"#1d4151",1)
def solid(pts,ink):
    p.setPen(C.Qt.NoPen)
    p.setBrush(G.QColor(ink))
    p.drawPolygon(G.QPolygonF(pts))
def board(x,y,u,v,z,h,colors):
    a,b,c,d=[plane(i,j,z) for i,j in [(x,y),(u,y),(u,v),(x,v)]]
    def down(pt):
        return pt+C.QPointF(0,h)
    solid([d,c,down(c),down(d)],colors[1])
    solid([b,c,down(c),down(b)],colors[2])
    solid([a,b,c,d],colors[0])
teal=["#8aedcf","#24b5a1","#148477"]
gold=["#ffcc73","#f49a38","#c2762a"]
board(-40,-28,40,28,40,24,teal)
board(-40,-28,40,-25,140,100,teal)
board(-40,-25,-37,25,140,100,teal)
for x in (-14,11):
    board(x,-25,x+3,25,122,82,teal)
board(37,-25,40,25,140,100,teal)
board(-40,25,40,28,140,100,teal)
board(-40,-28,40,28,238,16,gold)
for x,y in ((-34,-22),(-34,22),(34,-22),(34,22)):
    p.setBrush(G.QColor("#ab601c"))
    p.drawEllipse(plane(x,y,238),10,5)
grad=G.QLinearGradient(510,0,770,0)
grad.setColorAt(0,G.QColor("#102d3c"))
grad.setColorAt(1,G.QColor(16,45,60,0))
p.fillRect(C.QRect(0,0,770,640),grad)
logo.render(p,C.QRectF(66,64,76,76))
label(162,113,"5PM Lab",28,"#8aedcf",True)
label(66,282,"PrintCAD",111,"#ffffff",True)
label(73,363,"描いた形を、立体に。",46,"#f5fbfb",True)
label(75,423,"3Dプリントのための FreeCAD ワークベンチ",26,"#bed8e1")
line(C.QPointF(75,511),C.QPointF(124,511),"#ffbf5c",5)
label(75,561,"FreeCAD  1.0.2  /  1.1.0      ·      MIT License",22,"#8aedcf",True)
p.end()
assert img.save(str(base/"docs/PrintCAD-cover.png"))
