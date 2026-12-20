import shapely as sh, numpy as np, cairosvg
from shapely.affinity import rotate
from shapely.geometry import LineString as L,Polygon as P,Point
from math import *
def stroke(a,w):return L(a).buffer(w/2,quad_segs=6)
def radial(o,n=8,offset=0):return sh.union_all([rotate(o,i*360/n+offset,origin=(0,0)) for i in range(n)])
def leaf(y,h,w,depth):
 def pt(t,x):
  return (x*w*max(0,sin(pi*t))**.84,y+h*t)
 edge=[pt(t,1) for t in np.linspace(0,1,151)]
 outline=P(edge+[(-x,z) for x,z in edge[::-1]]).buffer(0)
 a=[outline.boundary.buffer(2.1),stroke([(0,y),(0,y+h)],3.6)]
 def fork(f,g,t,u,d):
  def vein(v):
   k=t+(u-t)*v
   return (1-v)*f(k)+v*g(k)
  a.append(stroke([vein(v) for v in np.linspace(0,1,24)],2.65+.25*d))
  if d:
   fork(vein,g,.18,.99,0)
 for s in [-1,1]:
  def branch(t):
   p=np.array(pt(t-.185,0))
   diff=np.array(pt(t,s))-p
   norm=np.array([-diff[1],diff[0]])*s
   return lambda v:p+v*diff-.105*norm*sin(pi*v)
  ts=np.linspace(.24,.94,6 if depth else 5)
  for i,t in enumerate(ts):
   f=branch(t)
   a.append(stroke([f(v) for v in np.linspace(0,1,36)],3))
   if i and i<len(ts)-1:
    fork(branch(ts[i-1]),f,.17,.51,int(depth and i in [2,3,4]))
 return sh.union_all(a).intersection(outline.buffer(2.1)) if not depth else (sh.union_all(a).intersection(outline.buffer(2.1)),outline)
m,o=leaf(87,210,61,1)
main=radial(m)
second=radial(leaf(90,175,39,0),8,22.5).difference(radial(o))
core=Point(0,0).buffer(94,quad_segs=128)
for i in range(16):
 u=np.exp(1j*pi*i/8)
 r=86 if i%2==0 else 68
 z=[u*(22+(r-22)*t+1j*s*(12.5 if i%2==0 else 5.6)*sin(pi*t)**.89) for s in (1,-1) for t in np.linspace(0,1,80)[::s]]
 core=core.difference(P([(a.real,a.imag) for a in z]))
vein=stroke([(0,21),(0,88)],2.8)
for s in [-1,1]:
 for t in [35,55]:vein=vein.union(stroke([(0,t),(s*14,t+17)],2.65))
core=core.union(radial(vein))
core=core.difference(Point(0,0).buffer(8,quad_segs=40))
g=sh.union_all([core,main.difference(core.convex_hull),second.difference(core.convex_hull)]).buffer(1.2).buffer(-1.2)
if g.geom_type=="MultiPolygon":g=max(g.geoms,key=lambda x:x.area)
print(g.geom_type,len(g.interiors))
holes=[p for p in g.interiors if P(p).buffer(-1.65).area>1]
g=P(g.exterior,holes).simplify(.045)
print(g.is_valid,len(holes),g.area)
def path(r):
 return 'M'+' '.join('%.3f,%.3f'%p for p in list(r.coords)[:-1])+'Z'
header='<svg xmlns="http://www.w3.org/2000/svg" width="12in" height="12in" viewBox="-302 -302 604 604" '
paths=[path(r) for r in [*g.interiors,g.exterior]]
svg=header+'stroke="#000000" stroke-width="0.45" fill="none" stroke-linejoin="round">\n<g id="Openings">\n'+''.join('<path d="'+d+'"/>\n' for d in paths[:-1])+'</g>\n<path id="Outline" d="'+paths[-1]+'"/></svg>'
open('Felce.svg','w').write(svg)
sim=header+'fill="#30271f" fill-rule="evenodd"><path d="'+''.join(paths)+'"/></svg>'
cairosvg.svg2png(bytestring=sim.encode(),write_to='show.png',background_color='#fffaf0',output_width=850,output_height=850)
import re
rings=[np.array(list(map(float,re.findall(r'-?\d+\.\d+',d)))).reshape(-1,2) for d in paths]
v=P(rings[-1],rings[:-1]);assert v.is_valid
print(v.buffer(-1).geom_type,len(v.interiors))
cairosvg.svg2png(bytestring=svg.encode(),write_to='outline.png',output_width=960,output_height=960,background_color='white')
cairosvg.svg2png(bytestring=sim.encode(),write_to='Felce-Preview.png',output_width=2400,output_height=2400,background_color='#fffaf0')
