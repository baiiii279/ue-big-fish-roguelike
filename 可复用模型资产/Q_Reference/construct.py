import bpy as b, os
from math import *
from mathutils import Vector
sc=b.data.scenes.new('Q Art Four')
b.context.window.scene=sc
D=os.path.abspath(os.path.join(D,'../Q_Reference'))
M={}
def mat(h):
 if h not in M:
  a=b.data.materials.new('Q3_'+h);a.diffuse_color=tuple((i/255)**2.2 for i in bytes.fromhex(h))+(1,);a.use_nodes=True
  bs=next(q for q in a.node_tree.nodes if q.type=='BSDF_PRINCIPLED');bs.inputs['Base Color'].default_value=a.diffuse_color
  bs.inputs['Emission Color'].default_value=a.diffuse_color;bs.inputs['Emission Strength'].default_value=.48
  M[h]=a
 return M[h]
def put(n,geo,h):
 o=b.data.objects.new(n,geo);col.objects.link(o);o.parent=root;geo.materials.append(mat(h));return o
def V(x,z,d):return Vector((x,-d,z))/180
def path(n,h,P,thin=1):
 a=b.data.curves.new(n,'CURVE');a.dimensions='3D';a.bevel_depth=1/180;a.bevel_resolution=3;a.resolution_u=7;a.use_fill_caps=True
 q=a.splines.new('BEZIER');q.bezier_points.add(len(P)-1)
 for pt,(x,z,d,r) in zip(q.bezier_points,P):
  pt.co=V(x,z,d/thin);pt.handle_left_type=pt.handle_right_type='AUTO';pt.radius=max(.025,r)
 o=put(n,a,h);o.scale.y=thin;return o
def rows(n,h,R,k=48):
 verts=[];faces=[]
 for j,(x,z,d,w,y,ruff) in enumerate(R):
  for i in range(k):
   a=i*tau/k;t=sin(12*a)*ruff
   verts.append(V(x+(w+t)*sin(a),z+t*.56,d+(y+t)*cos(a)))
   if j:
    u=j*k+i;v=j*k+(i+1)%k;faces.append((u-k,u,v,v-k))
 faces.extend([tuple(range(k)),tuple(reversed(range(len(verts)-k,len(verts))))])
 me=b.data.meshes.new(n);me.from_pydata(verts,[],faces)
 for f in me.polygons:f.use_smooth=True
 return put(n,me,h)
def ball(n,h,x,z,d,w,l,y,rot=0):
 o=rows(n,h,[(0,l*cos(i*pi/14),0,w*sin(i*pi/14)+.001,y*sin(i*pi/14)+.001,0) for i in range(15)],24)
 o.location=V(x,z,d);o.rotation_euler.y=rot
def trim(x,y,d,r):
 n,h='Ring',gold
 path(n,h,[(x+r*cos(a*pi/6),y+r*sin(a*pi/6),d,r*.105) for a in range(13)])
def bow(x,y,d,w,h):
 for t in [-1,1]:
  ball('Satin loop',h,x+t*w*.65,y,d,w*.72,w*.55,w*.24,t*.23)
  path('Ribbon',h,[(x,y,d,2),(x+t*w*.6,y-w,d-1,w*.29),(x+t*w,y-w*1.6,d-1,w*.32)],.29)
 ball('Tie',h,x,y,d+2,w*.32,w*.36,2)
def flower(x,z,d,r):
 for j in range(12):
  a=j*pi/6;ball('Petal','ff9129',x+r*.54*sin(a),z+r*.54*cos(a),d,r*.14,r*.48,1,a)
 ball('Pollen',gold,x,z,d+1,r*.29,r*.29,1)
def star(x,z,d,r):
 for a in range(4):
  t=a*pi/2;path('Prism',gold,[(x,z,d,r*.38),(x+r*sin(t),z+r*cos(t),d,.01)],.28)
 ball('Opal','f8bbff',x,z,d+1.6,r*.24,r*.24,1)
skin='ffe0d5';white='fffaff';ink='352135'
for i,(name,hair,light,dark,dress,under,iris) in enumerate([
 ('Grok','ffdaae','fff1d4','d59169','241c32','941f39','396ddd'),
 ('Gemini','b290fa','fcc3ff','7156ca','312155','fdfaff','d72b8b'),
 ('GLM','242237','474568','161327','1b192b','f6f4ff','6987aa'),
 ('Claude','ed5424','ffad4e','b63821','fff0d8','ffe2ba','df7a17')]):
 g,m,f,c=[i==j for j in range(4)]
 gold='cbd5ed' if f else 'ffcb68'
 col=b.data.collections.new(name+' Reference');sc.collection.children.link(col);root=b.data.objects.new(name+' Chibi',None);col.objects.link(root);root.location.x=(i-1.5)*1.24
 ball('Head',skin,0,146,0,49,43,41)
 ball('Hair dome',hair,0,155,-8,56,50,46)
 def face(x,z):return 41*sqrt(max(.03,1-(x/49)**2-((z-146)/43)**2))
 for t in [-1,1]:
  def lock(n,h,P,k=.65):path(n,h,[(x*t,z,d,r) for x,z,d,r in P],k)
  def stroke(h,P):lock('Makeup',h,[(x,z,face(x,z)+2,r) for x,z,r in P],.55)
  eye='f5ab24' if m and t==1 else iris
  for h,x,z,w,l,d in [(white,19,136,12,10,.3),(eye,19,136,9.8,10,.9),(ink,19,139,4 if not g else 1.6,7,1.6),('fff5d0' if c or m and t==1 else 'ffc3ed' if m else 'b8eeff',19,129,7,3,2.2),(white,15,141,2.25,2.25,3),(white,24,136,1.1,1.1,3),(white,21,132,.7,.7,3)]:
   a=ball
   o=rows('Iris',h,[(0,l*cos(j*pi/18),0,w*sin(j*pi/18)+.001,.12*sin(j*pi/18)+.001,0) for j in range(19)],32)
   for v in o.data.vertices:
    X=v.co.x*180+x*t;Z=v.co.z*180+z;v.co=V(X,Z,face(X,Z)+d-v.co.y*180)
  stroke(ink,[(6,140,0),(15,145,1.3),(25,146,1.9),(31,143 if c else 145,1.6),(36,144 if c else 149,0)])
  stroke(ink,[(26,145,1.1),(31,140,.9),(32,136,0)])
  stroke(dark,[(10,153,.05),(21,157,.85),(30,155,0)])
  stroke('ffadb1',[(22,125,.1),(29,125,1.8),(35,126,0)])
  for j in range(3):stroke('ff818c',[(25+j*2,124,.17),(26+j*2,126,.17)])
  for j in range(4):
   x=7+j*11;z=-42+j*7;w=4 if f else 13
   lock('Cascade',hair,[(x,174,z,14),(x+4,128,z,16),(x+w,93,z,15),(x+w*.55,57,z,14),(x+w,34,z,10),(x,21,z,6),(x-11,29,z,0)],.94)
  for j in range(3):
   x=6+j*12
   L=[(x*.4,200,10,5),(x*.7,184,34-j*2,12),(x,167,43-j*4,10),(x+(3 if f else 7),154+j,42-j*4,5),(x+(4 if f else 14),151+j*2,41-j*4,0)]
   if j==0 and (m or g):L[-1]=(1,151,46,0)
   lock('Fringe',hair,L,.56)
   lock('Light',light,[(x-4,179,44-j*3,0),(x,176,48-j*4,1.15),(x+4,177,47-j*4,0)],.36)
  lock('Cheek curl',hair,[(30,189,16,11),(44,161,21,12),(43,138,23,9),(37,122,26,5),(26,120,28,0)])
  lock('Contour',dark,[(50,164,23,.1),(51,141,24,.7),(44,123,27,.4),(33,119,28,0)])
  if not f:
   x=68 if g else 53
   for j in range(3):
    X=x+j*7;Z=-13+j*7
    L=[(43,171,Z,11),(X,142-j*10,Z,11),(X-5,114-j*9,Z,10),(X+8,78-j*7,Z,9),(X-3,46-j*6,Z,7),(X+6,26-j*3,Z,5),(X+16,32-j*3,Z,3),(X+12,40-j*3,Z,0)]
    lock('Spiral',light if j==1 and m else hair,L,.84)
    lock('Glaze',light,[(u+3,v,d+r*.85,r*.085) for u,v,d,r in L[1:]],.6)
  if g:
   lock('Elf ear',skin,[(42,139,7,7),(62,150,5,.1)])
   bow(t*53,171,23,15,dress)
  if m or f:
   for h,d,u in [(hair,-2,0),(white if f else 'ffb5d9',9,7)]:
    lock('Ear',h,[(35,179,d,21-u),(49,200,d,15-u*.72),(65 if f else 55,223-u,d,0)],.66)
  ball('Stocking',ink if g else white,14*t,16,2,7,15,7)
  ball('Shoe',dress if not f else ink,t*14,6,7,10,6,13)
  ball('Clasp',gold,t*14,9,18,2,2,1)
  if t==-1 and not f:
   X,Z=(14,88) if c else (34,104)
   lock('Bent sleeve',dress,[(19,87,3,10),(30,75,16,9),(X,Z-6,29,9)])
   ball('Palm',skin,-X,Z,32,5,6,4)
   for j in range(4):
    dx=(j-1.5)*2.5
    lock('Finger',skin,[(X+dx,Z+2,33,1.4),(X+dx*1.65,Z+(11 if not m or j in (1,2) else 4),33,1)])
  else:
   lock('Sleeve',white if f or m else dress,[(19,87,2,10),(29,75,7,8),(41,62,14,14 if m else 9)])
   ball('Hand',skin,t*44,57,17,6,4,4,-t*.45)
   for j in range(3):ball('Finger',skin,t*(45+j*2),54+j,19,1.4,3,1.5,-t*.5)
  if m:star(t*46,40,29,6)
  if c or g:bow(32*t,36,25,6,ink)
  if c:flower(t*32,36,28,4)
 path('Smile',ink,[(x,118+.05*x*x,face(x,118+.05*x*x)+1,r) for x,r in [(-5,0),(0,.6),(5,0)]])
 if g or m:
  ball('Smile','c94e6a',0,117,32,6,4,1.8)
  for t in [-1,1]:path('Fang',white,[(t*4,120,35,1.2),(t*3.6,117,35,.01)])
 rows('Bodice',dress,[(0,z,0,w,w*.8,0) for z,w in [(107,11),(92,21),(80,21),(69,18),(61,22)]])
 for h,P in [(under,[(53,33),(27,47),(18,48)]),(dress,[(66,21),(48,37),(32,46),(28,45)]),(gold,[(33,46.2),(31,46.5)]),(ink if not m else dark,[(76,20),(65,21)])]:
  rows('Pleats',h,[(0,z,0,w,w*.84,w*.046) for z,w in P],96)
 for t in [-1,1]:
  for z in (69,74):ball('Button',gold,t*5,z,17,1.4,1.4,1)
  path('Chain',gold,[(0,56,25,.52),(t*14,58,22,.52),(t*21,65,9,.52)])
  for j in range(4):
   a=(j+.5)*.34
   path('Lace',gold,[(t*47*sin(u),z,41*cos(u),.38) for u,z in [(a-.16,33),(a,38),(a+.16,33)]])
 bow(0,94,20,11,ink)
 if f or m:
  path('Tail',hair,[(0,50,-26,9),(60,39,-19,13),(85,66,-19,17),(86,94,-19,16)])
  path('Tuft',white if f else light,[(86,94,-19,16),(80,111,-19,12),(65,118,-19,0)])
 if f:
  for t in [-1,1]:
   ball('Sleep mask',dress,t*16,190,38,20,12,4,t*.1)
   path('Lid',white,[(t*8,191,43,.6),(t*16,188,43,.8),(t*25,192,43,.6)])
   for j in (12,16,20):path('Lash',white,[(j*t,189,43,.5),((j+1)*t,186,43,.5)])
  bow(43,178,34,12,dark)
  for x,z,d in [(43,178,39),(0,94,26)]:
   ball('Badge',ink,x,z,d,6,6,2)
   path('Z',white,[(x-3,z+3,d+2,.6),(x+3,z+3,d+2,.6),(x-3,z-3,d+2,.6),(x+3,z-3,d+2,.6)])
  for x,z in [(49,153),(52,145)]:
   path('Silver',gold,[(45,174,35,.4),(x,z,33,.4)]);ball('Bell',gold,x,z,33,3,3,3)
 if m:
  star(38,184,39,16);star(0,93,26,9);star(0,68,21,6)
  path('Loop',hair,[(0,201,7,2),(7,218,8,3),(-9,220,8,2),(-11,209,9,0)])
 if g:
  path('Crown',dress,[(-30,194,26,6),(0,201,27,8),(30,194,26,6)])
  for j in range(-3,4):path('Spike',dress,[(j*9,199-abs(j)*2,28,5),(j*9,216-abs(j)*3,28,0)])
  path('Crescent',gold,[(-15,226,35,0),(-29,222,35,4),(-32,210,35,5),(-23,203,35,4),(-10,207,35,0)])
  trim(0,201,37,8);trim(21,61,20,7)
  path('Pin',gold,[(-10,191,38,1),(10,211,38,1)])
 if c:
  bow(42,182,31,11,ink);flower(42,188,36,14);flower(0,94,26,6)
  for t in [-1,1]:
   path('Panel',ink,[(t*15,64,15,4),(t*23,44,26,6),(t*27,30,34,7)],.3)
   flower(t*26,37,34,4)
   path('Drop',gold,[(t*48,139,16,.7),(t*48,122,16,.7)])
   ball('Pendant',gold,t*48,120,16,2,5,2)
   path('Cape',dress,[(0,97,15,5),(t*17,91,13,7),(t*30,86,10,1)])
cam=b.data.objects.new('QCam',b.data.cameras.new('QCam'));sc.collection.objects.link(cam);cam.location=(0,-6,.64);cam.rotation_euler.x=pi/2;cam.data.type='ORTHO';cam.data.ortho_scale=5.12;sc.camera=cam
sc.world=b.data.worlds.new('Cloud');sc.world.use_nodes=True;next(q for q in sc.world.node_tree.nodes if q.type=='BACKGROUND').inputs[0].default_value=(.7,.79,1,1)
sc.render.engine='CYCLES';sc.cycles.samples=4;sc.cycles.use_denoising=True
sc.render.resolution_x=1500;sc.render.resolution_y=450;sc.render.resolution_percentage=100;sc.render.filepath=os.path.join(D,'Four.png')
sc.view_settings.view_transform='Standard'
for area in b.context.screen.areas:
 if area.type=='VIEW_3D':
  v=area.spaces.active;v.shading.type='SOLID';v.shading.color_type='MATERIAL';v.overlay.show_overlays=False;v.region_3d.view_perspective='CAMERA';v.region_3d.view_camera_zoom=9
print(len(sc.objects))
b.ops.render.render(write_still=True,scene=sc.name)
