for (n,c),ms in parts.items():
 m=tr.util.concatenate(ms);m.vertices/=180
 m.visual=tr.visual.TextureVisuals(material=tr.visual.material.PBRMaterial(name='Porcelain_'+str(c),baseColorFactor=list(bytes.fromhex(pal[c]))+[255],metallicFactor=.45 if c==11 else 0,roughnessFactor=.24 if c==8 else .63,doubleSided=True))
 _=m.vertex_normals
 S.add_geometry(m,node_name=n+'_'+str(c))
S.export(name+'.glb')
