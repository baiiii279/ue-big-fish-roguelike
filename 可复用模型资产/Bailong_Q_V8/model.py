import numpy as np,trimesh as tr
from scipy.interpolate import CubicSpline
from math import *
S=tr.Scene()
pal='fffaff e2dcfa c1b5e6 9485bd ffe1d6 ffa6af 392848 7551ab b592ff ead9ff ffffff b1b6d7 786791 fff2ec d4c4ff'.split()
parts={}
def add(n,c,m):
 parts.setdefault((n,c),[]).append(m)
def orb(n,c,p,r,a=0,k=2):
 m=tr.creation.icosphere(subdivisions=k)
 m.vertices*=r
 m.apply_transform(tr.transformations.rotation_matrix(a,[0,0,1]))
 m.apply_translation(p);add(n,c,m)
def grid(n,c,v,loop=True,cap=True):
 h,w,_=v.shape
 a=np.arange(h*w).reshape(h,w)[:-1];b=np.roll(a,-1,1)
 if not loop:a=a[:,:-1];b=b[:,:-1]
 f=np.vstack([np.stack(t,-1).reshape(-1,3) for t in [(a,b,b+w),(a,b+w,a+w)]])
 if cap:
  t=np.array([[0,i+1,i] for i in range(1,w-1)])
  f=np.vstack([f,t,t[:,::-1]+(h-1)*w])
 m=tr.Trimesh(v.reshape(-1,3),f,process=False)
 if m.volume<0:m.invert()
 add(n,c,m)
def tube(n,c,P,flat=1,w=10,steps=4):
 A=CubicSpline(range(len(P)),P)(np.linspace(0,len(P)-1,(len(P)-1)*steps+1))
 V=[];axis=np.array([0.,0.,1.])
 for p,d in zip(A,np.gradient(A[:,:3],axis=0)):
  d/=np.linalg.norm(d);u=np.cross(d,axis)
  if np.linalg.norm(u)<.001:u=np.cross(d,[1,0,0])
  u/=np.linalg.norm(u);axis=np.cross(u,d)
  V.append([p[:3]+max(.035,p[3])*(u*cos(t)+axis*flat*sin(t)) for t in np.arange(w)*tau/w])
 grid(n,c,np.array(V))
def gem(p,r):
 x,y,z=p
 tube('Amethyst',8,[(x,y+r,z,.01),(x,y,z,r*.55),(x,y-r,z,.01)],.8,5,1)
 orb('Light',10,(x-r*.12,y+r*.17,z+r*.37),(r*.09,r*.19,r*.08),-.45,1)
def rose(x,y,z,r):
 orb('Rose',3,(x,y,z),(r,r,.38*r))
 for i in range(8):
  a=i*2.4;l=r*(.63-.058*i)
  orb('Rose',0 if i%2==0 else 1,(x+l*cos(a),y+l*sin(a),z+r*(.3+.052*i)),(r*(.42-i*.023),r*(.55-i*.03),r*.23),a+.45,1)
 orb('Rose',10,(x,y,z+r*.73),[r*.2]*3)
orb('Face',4,(0,145,4),(48,43,42),k=4)
orb('Crown',0,(0,154,-6),(54,51,47),k=4)
orb('Neck',4,(0,104,0),(10,14,10))
def face(x,y):return 4+42*sqrt(max(.01,1-(x/48)**2-((y-145)/43)**2))
for s in [-1,1]:
 def T(n,c,P,*a):tube(n,c,[(s*x,y,z,r) for x,y,z,r in P],*a)
 def O(n,c,x,y,z,a,b,d,t=0):orb(n,c,(s*x,y,z),(a,b,d),s*t)
 def F(c,P):
  T('Expression',c,[(x,y,face(x,y)+1.6,r) for x,y,r in P],.65,8)
 for c,x,y,a,h,d in [(10,20,136,12,10,.6),(7,19,136,9,10,1.2),(8,19,134,8,8,1.8),(9,19,131,6.5,4.6,2.2),(6,19,139,5.3,7,2.6),(10,16,141,2.6,2.5,3.2),(10,22,133,1.35,1.4,3.5)]:
  ang=np.arange(36)*tau/36
  x1=x+a*np.cos(ang);y1=y+h*np.sin(ang)
  grid('Eyes',c,np.array([[(s*xx,yy,face(xx,yy)+d) for xx,yy in zip(x+(x1-x)*j,y+(y1-y)*j)] for j in [.001,.3,.65,1]]),True,False)
 F(6,[(7,141,.1),(13,145,1.3),(22,146,2),(30,143,2.1),(36,146,.05)])
 F(6,[(27,144,1),(31,140,1.3),(34,141,0)])
 F(12,[(26,128,0),(29,130,.6),(31,134,0)])
 F(12,[(10,154,.1),(18,157,.85),(29,155,.05)])
 F(5,[(25,125,0),(30,125,1.7),(35,126,0)])
 for i in range(3):F(13,[(27+i*2,124,.23),(28+i*2,126,.23)])
 T('Ear',4,[(42,139,4,9),(54,141,4,6),(69,148,3,0)],.58)
 T('Ear',5,[(49,139,8,3),(56,141,7,2),(65,146,5,0)],.4)
 T('Silver',11,[(55,138,8,.65),(56,129,9,.65)])
 gem((56*s,124,9),6)
 for i in range(4):
  x=13+i*10;z=-42+i*7
  T('Waves',i%2,[(x*.7,166,z,15),(x,122,z,17),(x+10,94,z,15),(x+7,72,z,13),(x+18,48,z,11),(x+13,31,z,7),(x+1,25,z,0)],.82,14)
 T('Side locks',0,[(31,185,20,10),(40,159,26,11),(42,134,24,9),(38,109,24,6),(44,94,24,3),(49,92,24,0)],.82,16)
 T('Curl',1,[(42,169,13,7),(47,130,14,7),(54,112,15,4),(66,114,14,0)],.6)
 for j in range(3):
  x=6+12*j
  T('Fringe',0,[(x*.45,201,10,4),(x*.78,187,33-j*2,11),(x,166,45-j*4,10),(x+2,155-j*2,44-j*4,6),(x+6,151-j*3,43-j*4,0)],.62,16)
  T('Silk shine',10,[(x-3,181,44-j*3,0),(x-2,174,49-j*4,1.5),(x,169,51-j*4,0)],.3)
 horn=[(39,177,-1,12),(51,194,-3,10),(50,212,-6,6),(53,224,-10,3),(60,231,-12,0)]
 T('Horn',1,horn,1,16)
 for j in range(1,8):
  P=CubicSpline(range(5),horn)(np.array([j*.45-.09,j*.45,j*.45+.07]))
  P[:,3]+=[-.25,.9,-.2];T('Horn ridges',2,P,1,12,2)
 T('Arms',4,[(14,91,1,8),(26,79,4,7),(43,59,13,5)])
 O('Hands',4,44,55,15,5.6,7,5,.5);O('Hands',4,40,58,19,2.6,4,2,.4)
 T('Sleeves',0,[(21,87,3,8),(29,74,6,9),(36,64,9,14),(39,59,10,16)],1,18)
 T('Cuff',2,[(36,64,9,14.3),(38,61,10,16)],1,18,1)
 T('Silver',11,[(22,85,3,8.7),(24,82,4,9)],1,16,1)
 O('Shoes',2,12,7,7,9,7,14);O('Boot',0,12,15,1,7,13,8)
 rose(s*12,9,19,4)
 rose(s*19,65,17,6)
 T('Chain',12,[(19,65,18,.65),(12,59,23,.7),(0,56,26,.7)])
 # wing
 root=(72,115,-29)
 ends=[(26,62,-28),(61,60,-31),(87,57,-32),(115,45,-34)]
 for j,(x,y,z) in enumerate(ends):
  T('Spars',1,[(*root,3.3),((72+x)/2+(6 if j==3 else 0),(115+y)/2+4,-31,2),(x,y,z,.1)])
  if j==0:continue
  V=[]
  for t in np.linspace(.001,1,13):
   row=[]
   for u in np.linspace(0,1,13):
    p=np.array(ends[j-1])*(1-u)+np.array(ends[j])*u
    p[1]+=12*sin(pi*u)
    a,b,d=np.array(root)*(1-t)+p*t
    row.append([s*(a+(6*u if j==3 else 0)*4*t*(1-t)),b+16*t*(1-t),d-5*sin(pi*u)*sin(pi*t)])
   V.append(row)
  grid('Wing membrane',2 if j!=2 else 14,np.array(V),False,False)
 T('Wing',1,[(12,79,-18,5),(49,84,-29,4),(72,115,-29,4),(62,127,-29,0)])
tube('Mantle',1,[(0,153,-32,27),(0,115,-31,34),(0,69,-31,30),(0,34,-25,20)],.54,24)
for i in range(-2,3):
 x=i*10
 tube('Back curls',0,[(x*.48,190,-28,4),(x,156,-46,11),(x+3,124,-48,10),(x-2,93,-50,9),(x+6,61,-48,8),(x,42,-44,6),(x-8,40,-39,0)],.67,14)
rose(46,166,35,10)
tube('Smile',6,[(x,119+.055*x*x,face(x,119+.055*x*x)+.5,r) for x,r in [(-4,.1),(0,.66),(4,.1)]])
tube('Ahoge',0,[(0,201,7,2),(6,215,7,2.7),(-4,222,7,1.8),(-14,217,7,0)])
for c,P in [(0,[(103,12),(90,21),(69,18),(55,25),(27,37)]),(2,[(73,19),(67,20)]),(1,[(35,36),(19,43)]),(0,[(26,42),(16,46)]),(3,[(31,39),(29,40)])]:
 grid('Gown',c,np.array([[(sin(a)*(r+sin(12*a)*r*.048),y+sin(12*a)*r*.038,cos(a)*(r+sin(12*a)*r*.048)*.82) for a in np.arange(96)*tau/96] for y,r in P]))
for y,z,r in [(94,18,6),(82,17,3),(54,27,6)]:gem((0,y,z),r)
tail=[(0,63,-24,15),(47,40,-37,14),(77,19,-21,11),(87,15,14,8),(74,19,38,5),(59,29,42,2),(59,39,43,0)]
tube('Tail',1,tail,1,20,8)
for x,y,z,r in tail[1:5]:
 tube('Spine',2,[(x,y+r*.65,z,4),(x+4,y+r+6,z+2,0)],.55)
for (n,c),ms in parts.items():
 m=tr.util.concatenate(ms);m.vertices/=180
 m.visual=tr.visual.TextureVisuals(material=tr.visual.material.PBRMaterial(name='Porcelain_'+str(c),baseColorFactor=list(bytes.fromhex(pal[c]))+[255],metallicFactor=.45 if c==11 else 0,roughnessFactor=.24 if c==8 else .63,doubleSided=True))
 _=m.vertex_normals
 S.add_geometry(m,node_name=n+'_'+str(c))
S.export('Bailong_Q_V8.glb')
