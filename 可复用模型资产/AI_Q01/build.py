import sys
name=sys.argv[1]
g,m,f,c=[name==x for x in ['Grok','Gemini','GLM','Claude']]
colors,eye,accent=[
('ffe0b4 ffead3 302338 941a39','2046bd 489afc a6f4ff','ffd173'),
('a885ef d99af8 352653 7745ad','a30d65 ff4caa ffc9e4','ffd57b'),
('262338 3d405e 191928 fafaff','435479 879fcd d0f8ff','cad9ed'),
('ed581e ff9037 332536 fff1d5','95431a ff9b30 fff093','ffbe51')
][[g,m,f,c].index(True)]
colors=colors.split();eye=eye.split()
extras=[accent,'fff9f1','ff8524','aa5016','ffc735','fff1a3']
exec(open('base.py').read())
c=name=="Claude"
def bow(x,y,z,r,k=2):
 for j in [-1,1]:orb('Ribbon',k,(x+j*r*.62,y,z),(r*.72,r*.5,r*.32),j*.17)
 orb('Knot',15,(x,y,z+r*.25),[r*.32]*3)
def star(x,y,z,r):
 for j in [-1,1]:
  tube('Star',15,[(x,y+r*j,z,.05),(x,y,z,r*.34),(x+j*r*.83,y,z,.05)],.5,8,2)
  tube('Star',15,[(x,y-r*j,z,.05),(x,y,z,r*.34),(x+j*r*.83,y,z,.05)],.5,8,2)
 gem((x,y,z+2),r*.52)
def flower(x,y,z,r):
 for a in np.arange(12)*pi/6:
  orb('Daisy',17,(x+cos(a)*r*.56,y+sin(a)*r*.56,z),(r*.51,r*.19,r*.16),a,1)
 orb('Pollen',15,(x,y,z+r*.16),[r*.28]*3)
def ring(x,y,z,r,k=15):
 tube('Ring',k,[(x+r*cos(a),y+r*sin(a),z,1.1) for a in np.linspace(0,tau,15)],1,8,2)
def stripe(k,P,w=.6):
 tube('Piping',k,[(*a,w) for a in P],1,8,3)
tube('Smile',6,[(x,119+.06*x*x,face(x,119+.06*x*x)+.6,r) for x,r in [(-4,.1),(0,.68),(4,.1)]])
if g or m:orb('Mouth',5,(0,118,36.9),(5,3,1))
for s in [-1,1]:
 if g or m:T('Fang',10,[(3,120,39,.9),(3,118,39,.05)])
 for i in range(3):
  x=6+i*12;d=(0 if f else (6 if c else 3))
  T('Bangs',0,[(x*.42,200,9,6),(x*.75,185,34-i*2,12),(x,168,44-i*4,10),(x+d,155+i,44-i*4,5),(x+d+5,149+i,43-i*4,0)],.66,16)
  T('Gloss',1,[(x-3,179,45-i*3,0),(x,175,49-i*4,1.4),(x+3,176,48-i*4,0)],.32)
 T('Locks',0,[(31,186,19,13),(41,159,25,11),(41,135,25,9),(35,118,26,5),(28,116,26,0)],.7,16)
 for i in range(4):
  x=8+i*12;z=-41+i*8
  if g:x+=23
  a=3 if f else 14
  T('Hair',i%2,[(x*.73,166,z,15),(x,125,z,16),(x+a,95,z,15),(x+.45*a,65,z,14),(x+a,38,z,11),(x+1,24,z,7),(x-10,31 if not f else 17,z,0)],.84,14)
 if g:
  T('Ear',4,[(42,140,5,7),(64,150,3,0)],.62)
  O('Pony',0,57,170,-15,21,24,19)
  bow(s*56,169,20,14)
 if m or f:
  for k,z,h in [(0,0,0),(16 if f else 5,10,8)]:
   T('Ear',k,[(32,178,z,20-h),(44,200,z,16-h*.8),(58 if f else 48,232-h,z,0)],.68,16)
 O('Boot',16 if f or c else 2,12,14,2,6,10,6)
 O('Toe',3 if c else 2,12,6,6,9,6,14)
 O('Stud',15,12,10,18,2,2,1)
 O('Puff',16 if f or c else 2,21,86,1,10,11,10)
 T('Sleeve',16 if f or c or m else 2,[(23,85,2,8),(30,72,6,7),(39,60,14,12 if m else 8)])
 T('Cuff',15,[(37,63,12,12 if m else 8),(39,60,14,13 if m else 9)])
 O('Hand',4,42,55,16,5,6,5,.5)
 if c or g:
  bow(s*31,40,21,7)
  if c:flower(s*31,40,24,4)
 if m:star(s*40,48,21,6)
for i in range(-2,3):
 x=i*12
 tube('Back',0,[(x*.4,190,-25,8),(x,155,-43,14),(x,100,-38,15),(x+4,48,-33,12),(x-3,24,-29,0)],.7)
def skirt(k,P):
 grid('Dress',k,np.array([[(sin(a)*r*(1+.045*sin(14*a)),y+sin(14*a)*r*.04,cos(a)*r*.82*(1+.045*sin(14*a))) for a in np.arange(112)*tau/112] for y,r in P]))
skirt(16 if f or c else 2,[(105,12),(88,21),(66,19),(51,27)])
skirt(2,[(77,20),(66,21)])
skirt(15,[(69,21),(67,22)])
skirt(3 if g else 16,[(47,29),(20,46),(17,44)])
skirt(3 if c else 2,[(66,21),(48,33),(29,44),(27,42)])
skirt(15,[(32,43),(30,44)])
for s in [-1,1]:
 for y,z in [(73,16),(82,16)]:orb('Stud',15,(s*6,y,z),(1.4,1.4,1.4))
 stripe(15,[(s*20,66,10),(s*12,61,18),(0,57,23)])
bow(0,94,18,10)
if f or m:
 tube('Tail',0,[(0,52,-25,9),(52,31,-30,12),(81,50,-22,17),(91,83,-18,18),(83,104,-17,14),(68,119,-15,.04)],1,20,6)
 body=parts.pop(('Tail',0))[0]
 tip=body.triangles_center[:,1]>81
 for mask,key,col in [(tip,'Tip',16 if f else 1),(~tip,'Tail',0)]:
  add(key,col,body.submesh([mask],append=True,repair=False))
if f:
 for s in [-1,1]:
  O('Mask',2,15,190,35,18,10,5,.15)
  stripe(16,[(s*7,192,40),(s*16,189,41),(s*24,193,40)],.9)
  for i in [12,16,20]:stripe(16,[(s*i,190,41),(s*(i+1),187,41)])
 bow(41,177,31,12,1)
 for x,y,z in [(41,176,36),(0,94,22)]:
  orb('Badge',2,(x,y,z),(6,6,2))
  stripe(16,[(x-3,y+3,z+2),(x+3,y+3,z+2),(x-3,y-3,z+2),(x+3,y-3,z+2)],.65)
 for x in (47,51):
  stripe(15,[(x,173,32),(x,151,32)])
  orb('Bell',15,(x,151,32),[3]*3)
 gem((0,85,21),5)
if m:
 star(39,184,34,16);star(0,91,23,9);star(0,68,20,6)
 tube('Curl',0,[(0,202,9,2),(5,219,8,3),(-8,224,7,2),(-12,213,6,0)])
if c:
 bow(40,182,31,12);flower(40,186,37,14);flower(0,94,23,6)
 for s in [-1,1]:
  stripe(15,[(s*48,139,16),(s*48,120,16)])
  orb('Drop',15,(s*48,119,16),(2,5,2))
  T('Panel',2,[(14,64,14,4),(19,47,23,6),(24,30,29,7)],.32)
  flower(24*s,36,32,5)
 tube('Apricot',17,[(0,64,18,5),(0,47,28,9),(0,30,37,12)],.2)
if g:
 tube('Tiara',2,[(-32,189,28,6),(0,194,30,8),(32,189,28,6)])
 for x in range(-30,31,10):tube('Point',2,[(x,192,30,6),(x,215-abs(x)*.3,30,0)])
 ring(0,195,39,8);stripe(15,[(-10,185,40),(10,205,40)],1)
 tube('Moon',15,[(-10,228,34,0),(-24,224,34,4),(-30,211,34,5),(-22,201,34,4),(-8,204,34,0)])
 ring(20,61,19,6)
exec(open('save.py').read())

