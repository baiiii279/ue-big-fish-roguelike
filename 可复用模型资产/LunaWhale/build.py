import bpy as b, os
os.chdir(os.path.dirname(os.path.abspath(__file__)))
from math import *
from mathutils import Vector
b.ops.wm.read_factory_settings(use_empty=True)
s=b.context.scene
M=[]
for name,c in zip('Midnight Iris Azure Ice Pearl Gold Ocean Sky'.split(),['161662','343eba','618afa','bbeaff','faf6ff','ffbe69','1641bd','80caff']):
 m=b.data.materials.new(name);m.use_nodes=True
 p=m.node_tree.nodes.get('Principled BSDF')
 m.diffuse_color=tuple((v/255)**2.2 for v in bytes.fromhex(c))+(1,)
 p.inputs[0].default_value=m.diffuse_color;p.inputs['Metallic'].default_value=.68 if name=='Gold' else .24;p.inputs['Roughness'].default_value=.24
 M.append(m)
def group(n,x,z):
 global C,X,Z
 C=b.data.collections.new(n);s.collection.children.link(C);X=x;Z=z
def pt(x,z,d):return ((x-X)/300,-d/300,(Z-z)/300)
def finish(o,i):
 for c in list(o.users_collection):c.objects.unlink(o)
 C.objects.link(o);o.data.materials.append(M[i])
 for f in o.data.polygons:f.use_smooth=True
 return o
def ball(n,x,z,d,a,h,t,i):
 b.ops.mesh.primitive_uv_sphere_add(segments=32,ring_count=16,location=pt(x,z,d))
 o=finish(b.context.object,i);o.name=n;o.scale=(a/300,t/300,h/300);return o
def loft(n,pts,colors,k=20,steps=8):
 v=[];f=[];A=[Vector(p) for p in pts]
 for j in range((len(A)-1)*steps+1):
  u=min(j//steps,len(A)-2);t=j/steps-u
  a,l,r,h=A[max(u-1,0)],A[u],A[u+1],A[min(u+2,len(A)-1)]
  B=r-a;D=2*a-5*l+4*r-h;E=3*(l-r)+h-a
  x,z,d,w,y=l+.5*t*(B+t*(D+t*E))
  dx,dz=(B+2*t*D+3*t*t*E)[:2];q=atan2(dz,dx)
  for i in range(k):
   ang=2*pi*i/k;off=max(.06,w)*cos(ang)
   v.append(pt(x-sin(q)*off,z+cos(q)*off,d+max(.04,y)*sin(ang)))
   if j:
    m=j*k+i;o=j*k+(i+1)%k;f.append((m-k,o-k,o,m))
 f.extend([tuple(reversed(range(k))),tuple(range(len(v)-k,len(v)))])
 mesh=b.data.meshes.new(n);mesh.from_pydata(v,[],f);obj=b.data.objects.new(n,mesh);finish(obj,colors[0])
 for i in colors[1:]:mesh.materials.append(M[i])
 for i,p in enumerate(mesh.polygons):p.material_index=min(i%k,k-1-i%k)*len(colors)//(k//2)
 import bmesh
 bm=bmesh.new();bm.from_mesh(mesh);bmesh.ops.recalc_face_normals(bm,faces=bm.faces[:]);bm.to_mesh(mesh);bm.free()
def stroke(n,d,i,*ps):loft(n,[(x,z,d,w,w*.64) for x,z,w in ps],[i],12,5)
def star(x,z,d,w,i):
 for a,h in [(w,w*.18),(w*.18,w*1.34)]:ball('Starlight',x,z,d,a,h,1.5,i)
group('Moon',254,334)
loft('Lunar edge',[(38,254,0,0,0),(85,195,0,14,5),(167,159,0,32,10),(260,158,0,43,14),(341,188,0,49,16),(397,250,0,53,17),(417,335,0,54,17),(398,418,0,51,15),(338,487,0,41,12),(251,523,0,29,9),(154,512,0,14,5),(82,461,0,0,0)],[3,4,4,3,2,1,0,0,1,2],40)
stroke('Foam',16,3,(301,499,0),(360,470,6),(405,451,10),(430,410,7),(414,390,5),(397,405,7),(410,415,0))
stroke('Foam',16,7,(342,480,0),(376,451,9),(400,451,0))
stroke('Surf',14,7,(111,173,0),(195,146,4),(257,154,5),(303,183,0))
for x,z,d,w in [(429,365,19,10),(237,143,15,6),(514,333,6,14)]:star(x,z,d,w,3)
for x,z,end in [(270,180,286),(469,304,442)]:
 stroke('Chain',20,5,(x,z,2),(x+6,z+18,2),(x-5 if x==270 else 490,end-43,1.6))
 a=265 if x==270 else 490
 star(a,end-43,23,13 if x==270 else 22,5);star(a,end-43,25,9 if x==270 else 16,4)
 stroke('Drop',22,5,(a,end-36,2),(a,end-9,2))
 loft('Crystal',[(a,end-10,22,0,0),(a,end+6,22,9,7),(a,end+23,22,0,0)],[6,2,3,7],8)
for x,z,w,i in [(398,345,31,4),(469,323,24,4),(349,316,20,4),(502,272,17,4),(342,128,14,4),(402,115,20,0)]:
 loft('Silk',[(417,214,25,8,5),((417+x)/2,(214+z)/2,31,w*.72,9),(x,z,32,w,6),(x+(x-417)*.055,z+(z-214)*.055,32,w*.72,4),(x+(x-417)*.08,z+(z-214)*.08,32,0,0)],[i,i,3 if i==4 else 1,i,i])
for sign in [-1,1]:
 loft('Bow',[(417,214,39,7,6),(417+sign*36,216,42,32,16),(417+sign*70,218,40,44,19),(417+sign*83,219,38,31,9),(417+sign*85,219,37,0,0)],[0,1,0,0,0,1,0])
 stroke('Pleat',59,0,(417,215,0),(417+sign*47,214,9),(417+sign*69,211,0))
ball('Gilt bezel',417,214,60,27,27,11,5)
b.ops.mesh.primitive_ico_sphere_add(subdivisions=3,radius=.073,location=pt(417,214,69))
o=finish(b.context.object,2);o.name='Sapphire'
for p in o.data.polygons:p.use_smooth=False
ball('Glint',409,205,89,5,5,2,4)
group('Ripple',1160,288)
for i,P in enumerate([[(1230,234,0),(1340,229,13),(1405,209,14),(1420,197,0)],[(1334,189,0),(1414,142,13),(1490,132,20),(1526,146,14),(1500,186,0)],[(1402,282,0),(1490,221,12),(1561,203,17),(1642,235,12),(1696,221,7),(1682,184,0)],[(1350,332,0),(1450,284,8),(1533,271,26),(1570,276,20),(1585,280,0)],[(1307,365,0),(1387,369,8),(1465,335,22),(1495,315,0)]]):
 stroke('Current',-10+i*5,[1,7,2,7,2][i],*P)
loft('Tidal pearl',[(998,283,0,0,0),(1024,284,0,49,48),(1094,286,0,86,85),(1175,288,0,100,99),(1260,286,0,83,82),(1334,267,0,33,32),(1382,259,0,0,0)],[3,7,7,7,3],32)
stroke('Undertow',0,2,(1170,384,0),(1270,360,14),(1350,316,9),(1376,310,0))
stroke('Whale',98,6,(1048,298,0),(1062,299,23),(1091,304,36),(1124,317,29),(1159,322,18),(1180,301,6))
stroke('Belly',121,3,(1057,313,0),(1080,324,6),(1112,341,4),(1134,344,0))
for P in [[(1180,310,2),(1173,292,9),(1176,279,0)],[(1178,307,4),(1193,299,10),(1204,292,0)],[(1096,265,0),(1088,249,6),(1084,244,0)],[(1097,260,0),(1101,237,7),(1112,226,0)],[(1101,264,0),(1114,252,6),(1120,249,0)]]:stroke('Fluke',108,6,*P)
ball('Eye',1088,304,122,3,3,2,4)
for x,z,w in [(1607,325,19),(1216,266,16),(1444,203,8)]:star(x,z,103,w,4 if x<1300 else 7)
for x,z in [(1300,175),(1221,165),(1647,160),(1306,390),(1500,365)]:
 stroke('Mist',0,2,(x-25,z+10,0),(x,z,10),(x+12,z+3,6),(x+14,z+6,0))
for C,offset in zip(list(s.collection.children),[-1.56,.37]):
 b.ops.object.select_all(action='DESELECT')
 for o in C.objects:o.select_set(True)
 b.ops.export_scene.fbx(filepath=os.path.abspath(C.name+'.fbx'),use_selection=True,axis_forward='-Y',axis_up='Z')
 for o in C.objects:o.location.x+=offset
b.ops.object.select_all(action='DESELECT')
b.ops.object.camera_add(location=(0,-7,0),rotation=(pi/2,0,0))
cam=s.camera=b.context.object;cam.data.type='ORTHO';cam.data.ortho_scale=4.95
s.world=b.data.worlds.new('Studio');s.world.color=(.66,.71,.91)
for pos,power in [((-3,-4,4),420),((3,-2,2),150),((0,2,3),340)]:
 b.ops.object.light_add(type='AREA',location=pos)
 o=b.context.object;o.rotation_euler=(-Vector(pos)).to_track_quat('-Z','Y').to_euler();o.data.energy=power;o.data.shape='DISK';o.data.size=3
s.render.engine='CYCLES';s.cycles.samples=4;s.cycles.use_denoising=True
s.render.resolution_x=1120;s.render.resolution_y=480;s.render.resolution_percentage=100;s.render.filepath=os.path.abspath('Preview.png')
for area in b.context.screen.areas:
 if area.type=='VIEW_3D':
  a=area.spaces.active;a.region_3d.view_perspective='CAMERA';a.overlay.show_overlays=False;a.shading.color_type='MATERIAL';a.shading.show_cavity=True
s.render.use_file_extension=True
b.context.preferences.filepaths.save_version=0
b.ops.wm.save_as_mainfile(filepath=os.path.abspath('LunaWhale.blend'))
b.ops.render.render(write_still=True)

