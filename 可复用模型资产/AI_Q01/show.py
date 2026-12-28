import numpy as np,trimesh as tr,cv2
from numba import njit
@njit(cache=True)
def draw(im,Z,V,F,L,C):
 for a,b,c in F:
  x,y,z=V[a];u,v,w=V[b]-V[a];p,q,r=V[c]-V[a];D=u*q-p*v
  if abs(D)<1e-7:continue
  for i in range(max(0,int(x+min(0.,u,p))),min(len(Z),int(x+max(0.,u,p))+1)):
   for j in range(max(0,int(y+min(0.,v,q))),min(len(Z),int(y+max(0.,v,q))+1)):
    t=((i-x)*q-(j-y)*p)/D;h=(u*(j-y)-v*(i-x))/D
    if t<0 or h<0 or t+h>1:continue
    d=z+w*t+r*h
    if d>Z[j,i]:
     Z[j,i]=d
     for k in range(3):im[j,i,k]=min(255,C[k]*(L[a]*(1-t-h)+L[b]*t+L[c]*h))
S=tr.load_scene(__import__('sys').argv[1]+'.glb')
print(S.bounds,len(S.geometry),sum(len(m.faces) for m in S.geometry.values()))
def render(a,size):
 im=np.full((size,size,3),[98,87,82],np.uint8);Z=np.full((size,size),-1000.)
 R=tr.transformations.rotation_matrix(a,[0,1,0])[:3,:3]
 for m in S.geometry.values():
  v=m.vertices@R.T*180
  v[:,:2]=v[:,:2]*[1,-1]+[130,244];v[:,:2]*=size/260
  N=m.vertex_normals@R.T
  L=.79+.245*np.maximum(0,N@[-.42,.66,.62])+.055*(1-abs(N[:,2]))**3
  draw(im,Z,v,m.faces,L,m.visual.material.baseColorFactor[:3])
 edge=(cv2.dilate(Z,np.ones((3,3),np.uint8))-Z>4)
 im[edge]=(im[edge]*.72)
 return cv2.resize(im[:,:,::-1],(size//2,size//2),interpolation=cv2.INTER_AREA)
cv2.imwrite(''+__import__('sys').argv[1]+'.png',render(0,1600))
cv2.imwrite(''+__import__('sys').argv[1]+'_views.png',np.hstack([render(a,800) for a in (0,-.88,3.14159)]))
