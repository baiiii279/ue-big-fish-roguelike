import numpy as np,trimesh as tr
from math import *
from PIL import Image,ImageDraw
src=open('build.py',encoding='utf-8-sig').read()
pal=[list(bytes.fromhex(c)) for c in eval(src.split('split(),')[1].split('):')[0])]
scenes={};faces=[]
Vector=np.array
def group(n,x,z):
 global X,Z,S,shift
 X=x;Z=z;S=scenes[n]=tr.Scene();shift=260 if n=='Moon' else 751
exec(src[src.index('def pt'):src.index('def finish')])
def add(n,v,f,ids):
 v=np.asarray(v)
 for i in set(ids):
  m=tr.Trimesh(v, np.array([p for p,j in zip(f,ids) if i==j]))
  m.visual=tr.visual.TextureVisuals(material=tr.visual.material.PBRMaterial(name='Tide'+str(i),baseColorFactor=pal[i]+[255],metallicFactor=.6 if i==5 else .16,roughnessFactor=.27,doubleSided=True))
  for p,q in zip(m.triangles,m.face_normals):
   if q[1]<0:faces.append((-p[:,1].mean(),p[:,[0,2]]*[300,-300]+[shift,254],np.clip(np.array(pal[i])*(.72+.34*max(0,q@[-.4,-.68,.6]))+45*max(0,q@[-.24,-.91,.34])**24,0,255)))
  m.apply_transform(tr.transformations.rotation_matrix(-pi/2,[1,0,0]))
  S.add_geometry(m,node_name=n+'_'+str(len(S.geometry)))
def ball(n,x,z,d,a,h,t,i):
 m=tr.creation.icosphere(subdivisions=2 if n=='Sapphire' else 3)
 add(n,m.vertices*[a/300,t/300,h/300]+pt(x,z,d),m.faces,[i]*len(m.faces))
exec(src[src.index('def loft'):src.index(' mesh=b.data')]+'''
 F=[];I=[]
 for j,p in enumerate(f):
  for l in range(1,len(p)-1):
   F.append([p[0],p[l+1],p[l]])
   I.append(colors[min(j%k,k-1-j%k)*len(colors)//(k//2)])
 add(n,v,F,I)
''')
exec(src[src.index('def stroke'):src.index('b.ops.mesh.primitive_ico')])
ball('Sapphire',417,214,69,22,22,22,2)
exec(src[src.index("ball('Glint'"):src.index('for C,offset')])
for name,scene in scenes.items():
 scene.export(name+'.glb')
 a=tr.load_scene(name+'.glb');print(name,a.bounds,len(a.geometry))
 assert np.isfinite(a.bounds).all()
im=Image.new('RGB',(2690,1024),'#e2eafa');draw=ImageDraw.Draw(im)
for d,p,c in sorted(faces,key=lambda x:x[0]):draw.polygon([tuple(x) for x in p*2],tuple(c.astype(int)))
im.resize((1076,410),Image.Resampling.LANCZOS).save('Preview.png')

