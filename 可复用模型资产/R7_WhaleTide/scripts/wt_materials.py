import wt_lib as L


def make_materials():
    M = {}
    M['Abyss'] = L.make_material('WT_Abyss_Cobalt', '#07143F', metallic=0.55, roughness=0.24, coat=0.38, coat_roughness=0.10)
    M['CobaltDeep'] = L.make_material('WT_Cobalt_Deep', '#0C246C', metallic=0.46, roughness=0.25, coat=0.35, coat_roughness=0.10)
    M['CobaltLight'] = L.make_material('WT_Cobalt_Light', '#1E50C5', metallic=0.42, roughness=0.21, coat=0.42, coat_roughness=0.08)
    M['Azure'] = L.make_material('WT_Azure', '#1F6BDA', metallic=0.30, roughness=0.20, coat=0.45, coat_roughness=0.08)
    M['AquaBlue'] = L.make_material('WT_Aqua_Blue', '#3B9EEA', metallic=0.25, roughness=0.19, coat=0.48, coat_roughness=0.08)
    M['Ice'] = L.make_material('WT_Ice_Pearl', '#C6E8FF', metallic=0.18, roughness=0.19, coat=0.46, coat_roughness=0.08)
    M['IceBlue'] = L.make_material('WT_Ice_Blue', '#8FD7FF', metallic=0.20, roughness=0.17, coat=0.48, coat_roughness=0.07)
    M['Pearl'] = L.make_material('WT_Pearl_White', '#F4FAFF', metallic=0.06, roughness=0.24, coat=0.32, coat_roughness=0.12)
    M['PearlBlue'] = L.make_material('WT_Pearl_Blue', '#DDEFFF', metallic=0.11, roughness=0.24, coat=0.30, coat_roughness=0.12)
    M['Foam'] = L.make_material('WT_Foam_White', '#FFFFFF', metallic=0.02, roughness=0.22, coat=0.25, emission='#C4EBFF', emission_strength=0.08)
    M['Gold'] = L.make_material('WT_Moon_Gold', '#E7BE78', metallic=0.86, roughness=0.19, coat=0.28, coat_roughness=0.10)
    M['GoldPale'] = L.make_material('WT_Moon_Gold_Pale', '#F2D8A5', metallic=0.80, roughness=0.22, coat=0.25)
    M['Gem'] = L.make_material('WT_Ocean_Gem', '#0E52F2', metallic=0.06, roughness=0.065, coat=0.9, coat_roughness=0.04,
                                transmission=0.06, emission='#1268FF', emission_strength=0.24, ior=1.48)
    M['GemLight'] = L.make_material('WT_Ocean_Gem_Light', '#65CFFF', metallic=0.04, roughness=0.06, coat=0.85,
                                     transmission=0.08, emission='#49BCFF', emission_strength=0.32, ior=1.45)
    M['Sparkle'] = L.make_material('WT_Sparkle_Ice', '#8EDFFF', metallic=0.20, roughness=0.14, coat=0.6,
                                    emission='#75CCFF', emission_strength=0.65)
    M['WaterGlass'] = L.make_material('WT_Water_Glass', '#57B9FF', metallic=0.0, roughness=0.06, coat=0.6,
                                       emission='#318EE6', emission_strength=0.08, alpha=0.23,
                                       transmission=0.20, ior=1.333, blend=True)
    M['WaterRim'] = L.make_material('WT_Water_Rim', '#A7E2FF', metallic=0.08, roughness=0.13, coat=0.55,
                                     emission='#74CFFF', emission_strength=0.22, ior=1.333)
    M['WhaleAzure'] = L.make_material('WT_Whale_Azure', '#1E61D0', metallic=0.12, roughness=0.23, coat=0.40, coat_roughness=0.08)
    M['WhaleDeep'] = L.make_material('WT_Whale_Cobalt', '#103B9B', metallic=0.18, roughness=0.22, coat=0.40, coat_roughness=0.08)
    M['WhaleBelly'] = L.make_material('WT_Whale_Belly', '#D6EDFF', metallic=0.05, roughness=0.26, coat=0.28)
    M['WhaleBellyBlue'] = L.make_material('WT_Whale_Belly_Blue', '#8EC8F7', metallic=0.08, roughness=0.24, coat=0.32)
    M['EyeDark'] = L.make_material('WT_Eye_Navy', '#03112E', metallic=0.05, roughness=0.10, coat=0.65)
    M['EyeGlow'] = L.make_material('WT_Eye_Glow', '#E7FAFF', metallic=0.0, roughness=0.10, emission='#D4F5FF', emission_strength=1.2)
    return M
