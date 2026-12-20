from math import *
import shapely as sh,cairosvg
from shapely.geometry import Point,LineString,Polygon
from cmath import rect
items=[]
def xy(z):return z.real,z.imag
def ring(c,r,w):
 p=Point(*xy(c))
 items.append(p.buffer(r+w/2,quad_segs=120).difference(p.buffer(r-w/2,quad_segs=120)))
def flower(c,r,n,turn=1):
 ring(c,r,3.4)
 core=(.45 if r>100 else .23)*r
 ring(c,core,3.3)
 for j in range(n):
  line=[]
  for k in range(81):
   t=k/80
   line.append(xy(c+rect(core+t*(r-core),2*pi*j/n+turn*(1.17*t+.18*sin(pi*t)))))
  items.append(LineString(line).buffer(1.53))
def pack(c,R,n,depth,angle=0):
 ring(c,R,4.6)
 a=pi/n
 r=R*sin(a)/(1+sin(a))
 d=R-r
 for j in range(n):
  phi=angle+2*a*j
  b=c+rect(d,phi)
  if depth:pack(b,r,6,0,phi)
  else:flower(b,r,6,-1)
  g=(R*R+d*d-2*R*d*cos(a)-r*r)/(2*(R+r-d*cos(a)))
  if g>10:flower(c+rect(R-g,phi+a),g,5)
 if depth:
  flower(c,R-2*r,24)
  flower(c,.45*(R-2*r),12,-1)
 else:flower(c,R-2*r,8)
pack(0,294,8,1)
g=sh.union_all(items).buffer(1.35).buffer(-1.35)
print(g.geom_type)
if g.geom_type=='MultiPolygon':g=max(g.geoms,key=lambda p:p.area)
holes=[Polygon(r).simplify(.04) for r in g.interiors if Polygon(r).buffer(-1.5).area>2]
def path(h):return 'M'+' '.join('%.3f,%.3f'%p for p in list(h.exterior.coords)[:-1])+'Z'
ds=[path(h) for h in holes]
header='<svg xmlns="http://www.w3.org/2000/svg" width="12in" height="12in" viewBox="-300 -300 600 600" '
svg=header+'stroke="#000000" stroke-width="0.45" stroke-linejoin="round" fill="none"><g id="Openings">\n'+''.join('<path d="'+d+'"/>\n' for d in ds)+'</g><circle id="Rim" cx="0" cy="0" r="300"/></svg>'
open('Luna.svg','w').write(svg)
sim=header+'fill="#173537" fill-rule="evenodd"><path d="M300 0A300 300 0 1 1 -300 0A300 300 0 1 1 300 0Z'+''.join(ds)+'"/></svg>'
cairosvg.svg2png(bytestring=sim.replace('-300 -300 600 600','-312 -312 624 624').encode(),write_to='luna.png',output_width=820,output_height=820,background_color='#fff8ea')
print(len(ds))
v=Polygon(Point(0,0).buffer(300,quad_segs=512).exterior,[[tuple(map(float,p.split(','))) for p in d[1:-1].split()] for d in ds])
assert v.is_valid and v.buffer(-1).geom_type=='Polygon'
print(v.is_valid,v.buffer(-1).geom_type)
cairosvg.svg2png(bytestring=sim.replace('-300 -300 600 600','-312 -312 624 624').encode(),write_to='Luna-Preview.png',output_width=2800,output_height=2800,background_color='#fff8ea')
cairosvg.svg2png(bytestring=svg.encode(),write_to='lines.png',output_width=1200,output_height=1200)
