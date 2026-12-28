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
pal=colors+pal[4:]+extras
orb('Face',4,(0,145,4),(48,43,42),k=4)
orb('Crown',0,(0,154,-6),(54,51,47),k=4)
orb('Neck',4,(0,104,0),(10,14,10))
def face(x,y):return 4+42*sqrt(max(.01,1-(x/48)**2-((y-145)/43)**2))
for s in [-1,1]:
 def T(n,c,P,*a):tube(n,c,[(s*x,y,z,r) for x,y,z,r in P],*a)
 def O(n,c,x,y,z,a,b,d,t=0):orb(n,c,(s*x,y,z),(a,b,d),s*t)
 def F(c,P):
  T('Expression',c,[(x,y,face(x,y)+1.6,r) for x,y,r in P],.65,8)
 pal[7:10]=eye
 for c,x,y,a,h,d in [(10,20,136,12,10,.6),(7,19,136,9,10,1.2),(8,19,134,8,8,1.8),(9,19,131,6.5,4.6,2.2),(6,19,139,5.3,7,2.6),(10,16,141,2.6,2.5,3.2),(10,22,133,1.35,1.4,3.5)]:
  ang=np.arange(36)*tau/36
  x1=x+a*np.cos(ang);y1=y+h*np.sin(ang)
  grid('Eyes',c+11 if name=='Gemini' and s==1 and c in (7,8,9) else c,np.array([[(s*xx,yy,face(xx,yy)+d) for xx,yy in zip(x+(x1-x)*j,y+(y1-y)*j)] for j in [.001,.3,.65,1]]),True,False)
 F(6,[(7,141,.1),(13,145,1.3),(22,146,2),(30,143,2.1),(36,146,.05)])
 F(6,[(27,144,1),(31,140,1.3),(34,141,0)])
 F(12,[(26,128,0),(29,130,.6),(31,134,0)])
 F(12,[(10,154,.1),(18,157,.85),(29,155,.05)])
 F(5,[(25,125,0),(30,125,1.7),(35,126,0)])
 for i in range(3):F(13,[(27+i*2,124,.23),(28+i*2,126,.23)])
