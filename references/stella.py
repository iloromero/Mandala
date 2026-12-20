from math import *
from cmath import rect
import shapely as sh, cairosvg
from shapely.geometry import Polygon,LineString,box
from shapely.affinity import rotate,translate
def xy(z):return z.real,z.imag
def tile(R):
 w=3.3+R*.012
 parts=[]
 def loop(z,b=w):
  parts.append(LineString(list(map(xy,z+[z[0]]))).buffer(b/2,join_style='round'))
 loop([complex(x,y)*R for x,y in [(1,1),(-1,1),(-1,-1),(1,-1)]])
 if R<25:
  loop([rect(R,j*pi/2) for j in range(4)])
  return sh.union_all(parts)
 for j in range(8):
  u=rect(1,j*pi/4)
  h=sqrt(2) if j%2 else 1
  tlist=[i/50 for i in range(51)]
  def petal(a,b,d,width):
   loop([u*R*(a+(b-a)*t+1j*s*d*sin(pi*t)**.9) for s in (1,-1) for t in tlist[::s]],width)
  petal(.12,h,.239 if j%2 else .222,w)
  if R>60:petal(.365,h-.145,.105,w*.8)
  if R>120:
   if j%2:petal(.365,h-.30,.051,4)
   v=u*rect(1,pi/8)
   loop([v*R*(.655+.424*t+1j*s*.085*sin(pi*t)) for s in (1,-1) for t in tlist[::s]],4)
 if R>60:loop([rect(R*(.39 if i%2==0 else .215),i*pi/8) for i in range(16)],w*.86)
 if R>120:loop([rect(R*(.91 if i%2 else .937),i*pi/8) for i in range(16)],4)
 return sh.union_all(parts)
frame=box(-300,-300,300,300).difference(box(-292,-292,292,292))
parts=[frame,rotate(tile(292/sqrt(2)),45,origin=(0,0))]
tiles={r:tile(r) for r in [73,36.5,18.25]}
def corner(x,y,r):
 parts.append(translate(tiles[r],x-r,y-r))
 if r>19:
  corner(x-2*r,y,r/2)
  corner(x,y-2*r,r/2)
corner(292,292,73)
a=sh.union_all(parts[2:])
g=sh.union_all(parts[:2]+[rotate(a,i*90,origin=(0,0)) for i in range(4)]).buffer(1.05).buffer(-1.05)
print(g.geom_type)
holes=[Polygon(r).simplify(.055) for r in g.interiors if Polygon(r).buffer(-1.75).area>2.5]
def path(h):return 'M'+' '.join('%.3f,%.3f'%p for p in list(h.exterior.coords)[:-1])+'Z'
ds=[path(h) for h in holes]
header='<svg xmlns="http://www.w3.org/2000/svg" width="12in" height="12in" viewBox="-300 -300 600 600" '
svg=header+'stroke="#000000" stroke-width="0.45" stroke-linejoin="round" fill="none"><g id="Openings">\n'+''.join('<path d="'+d+'"/>\n' for d in ds)+'</g><rect id="Frame" x="-300" y="-300" width="600" height="600"/></svg>'
open('Stella.svg','w').write(svg)
sim=header+'fill="#352539" fill-rule="evenodd"><path d="M-300 -300H300V300H-300Z'+''.join(ds)+'"/></svg>'
def preview(n,name):
 cairosvg.svg2png(bytestring=sim.replace('-300 -300 600 600','-310 -310 620 620').encode(),write_to=name,output_width=n,output_height=n,background_color='#fff6e4')
preview(800,'s.png')
v=Polygon(box(-300,-300,300,300).exterior,[[tuple(map(float,p.split(','))) for p in d[1:-1].split()] for d in ds])
print(len(ds),v.is_valid,v.buffer(-1).geom_type)
if v.buffer(-1).geom_type=="MultiPolygon":print([(int(p.area),tuple(round(i) for i in p.bounds)) for p in v.buffer(-1).geoms][:10])
preview(2800,'Stella-Preview.png')
cairosvg.svg2png(bytestring=svg.encode(),write_to='stella-check.png',output_width=1500,output_height=1500)
