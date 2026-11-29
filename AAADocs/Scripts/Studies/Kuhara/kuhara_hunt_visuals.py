"""情报猎手学习场景的网格层。UV 横轴沿弹道，进度由同一条 Level Sequence 驱动。"""
import math
import unreal as u
from kuhara_material import EDIT, MEL, ROOT, TOOLS, save, texture

FOLDER = ROOT + "/Actions/Hunt"
V = u.Vector


def strip(name, rows):
    path = FOLDER + "/SM_055_" + name
    vertices, triangles, uv = [], [], []
    for i, (left, right) in enumerate(rows):
        vertices.extend((left, right))
        t = i / (len(rows) - 1)
        uv.extend((u.Vector2D(t, 0), u.Vector2D(t, 1)))
        if i:
            k = i * 2
            for a,b,c in ((k-2,k-1,k),(k,k-1,k+1)):
                if (vertices[b]-vertices[a]).cross(vertices[c]-vertices[a]).length() < .000001:
                    raise ValueError(f"{name} 第 {i} 段网格退化")
                triangles.append(u.IntVector(a,b,c))
    dyn = u.DynamicMesh()
    u.GeometryScript_MeshEdits.append_buffers_to_mesh(dyn, u.GeometryScriptSimpleMeshBuffers(
        vertices=vertices, triangles=triangles, uv0=uv))
    if EDIT.does_asset_exist(path):
        mesh = u.load_asset(path)
        _, result = u.GeometryScript_AssetUtils.copy_mesh_to_static_mesh(dyn, mesh,
            u.GeometryScriptCopyMeshToAssetOptions(), u.GeometryScriptMeshWriteLOD(lod_index=0), False)
    else:
        opts = u.GeometryScriptCreateNewStaticMeshAssetOptions(enable_recompute_normals=True,
            enable_recompute_tangents=True, enable_nanite=False, enable_collision=False)
        mesh, result = u.GeometryScript_NewAssetUtils.create_new_static_mesh_asset_from_mesh(dyn, path, opts)
    if result != u.GeometryScriptOutcomePins.SUCCESS or not mesh:
        raise RuntimeError("弹道网格生成失败 " + path)
    return save(mesh)


def helix(phase):
    rows = []
    for i in range(129):
        t = i / 128
        angle = phase + t * math.tau * 1.13
        edge = math.sin(t * math.pi) ** .72
        center = V(84.54 * math.cos(angle), 95.19 * math.sin(angle), 5 + 37 * t)
        side = V(7 * math.cos(angle), 7 * math.sin(angle), 11) * (.015 + edge)
        rows.append((center - side, center + side))
    return rows


def bolt(points, width):
    rows = []
    for i, center in enumerate(points):
        along = points[min(i+1, len(points)-1)] - points[max(i-1, 0)]
        side = along.cross(V(1, .27, .18)).normal()
        edge = math.sin(math.pi*i/(len(points)-1)) ** .35
        offset = side * (width * (.18 + .82 * edge))
        rows.append((center - offset, center + offset))
    return rows


def material(kind):
    name = "M_055_Hunt" + kind
    path = FOLDER + "/" + name
    mat = u.load_asset(path) if EDIT.does_asset_exist(path) else TOOLS.create_asset(name, FOLDER, u.Material, u.MaterialFactoryNew())
    if EDIT.get_metadata_tag(mat, "055.HuntMaterial") == "5":
        return mat
    MEL.delete_all_material_expressions(mat)
    mat.set_editor_property("shading_model", u.MaterialShadingModel.MSM_UNLIT)
    mat.set_editor_property("blend_mode", u.BlendMode.BLEND_ADDITIVE)
    mat.set_editor_property("two_sided", True)
    uv = MEL.create_material_expression(mat, u.MaterialExpressionTextureCoordinate, -700, 0)
    progress = MEL.create_material_expression(mat, u.MaterialExpressionScalarParameter, -700, 140)
    progress.set_editor_property("parameter_name", "Travel")
    progress.set_editor_property("default_value", 0.)
    tex = MEL.create_material_expression(mat, u.MaterialExpressionTextureObject, -700, 280)
    tex.set_editor_property("texture", texture("/Game/FX/Tex/trail/" + ("T_Trail_045" if kind == "Cyan" else "T_Trail_043")))
    custom = MEL.create_material_expression(mat, u.MaterialExpressionCustom, -330, 80)
    custom.set_editor_property("output_type", u.CustomMaterialOutputType.CMOT_FLOAT3)
    pins = []
    for n in ("UV", "Progress", "Strands"):
        p = u.CustomInput()
        p.set_editor_property("input_name", n)
        pins.append(p)
    custom.set_editor_property("inputs", pins)
    # 绕目标的两条曲面分开显形和消散；飞行轨迹只显露已扫过的部分。
    profile = """
float edge=abs(UV.y*2.-1.);
float textureMask=Texture2DSample(Strands,StrandsSampler,float2(frac(UV.x*1.4-Progress*.22),UV.y)).r;
float vein=.5+.5*cos((UV.y+.11*textureMask)*33.+UV.x*5.);
float grain=.17+textureMask*1.85+pow(vein,7.)*.54;
float u=UV.x;
float tip=smoothstep(0.,.04,u)*(1.-smoothstep(.94,1.,u));
float core=exp2(-14.*edge*edge)*grain;
float halo=pow(saturate(1.-edge),1.2);
"""
    if kind == "Bolt":
        shape = """float head=Progress*1.45; float d=head-u;
float gate=smoothstep(-.035,.015,d)*(1.-smoothstep(.12,.47,d));
return gate*tip*(float3(.18,.12,1.3)*halo*2.6+float3(.53,1.35,2.3)*core*5.);"""
    else:
        col = "float3(.06,1.8,1.35)" if kind == "Cyan" else "float3(.46,.055,1.85)"
        shape = """float head=Progress*2.3;float d=head-u;
float gate=smoothstep(-.08,.12,d)*(1.-smoothstep(.5,1.28,d));
return """ + col + """*gate*tip*(.6*halo+3.5*core);"""
    if kind == "Impact":
        profile = """
float2 p=(UV-.5)*2.;
float age=Progress;
float r=length(p);
float2 dir=p/max(r,.001);
float2 q=float2(.9487*p.x+.3162*p.y,-.3162*p.x+.9487*p.y);
float extent=.28+.72*smoothstep(0.,.55,age);
q/=extent;
float first=saturate(1.-abs(q.x)/.95-abs(q.y)/.054);
float second=saturate(1.-abs(q.y)/.65-abs(q.x)/.042);
float2 sl=float2(.52*p.x+.854*p.y,-.854*p.x+.52*p.y)/extent;
float third=saturate(1.-abs(sl.x)/.53-abs(sl.y)/.033);
float spikes=max(max(first,second),third);
float filaments=Texture2DSample(Strands,StrandsSampler,float2(frac(atan2(p.y,p.x)/6.283+.5),saturate(r))).r;
float halo=exp2(-26.*r*r);
float ring=exp2(-60.*abs(r-(.12+.59*age)))*(.12+.43*filaments);
float theta=atan2(p.y,p.x);
float spokes=pow(abs(cos(theta*5.+.45*sin(theta*3.))),32.);
float shardDist=r/(.24+.74*age);
float shards=spokes*smoothstep(.19,.43,shardDist)*(1.-smoothstep(.51,1.,shardDist));
float fade=smoothstep(0.,.12,age)*(1.-smoothstep(.64,1.,age));
"""
        shape = """return fade*(float3(.52,.07,1.6)*(halo*.87+ring*.66+shards*.62)+float3(.79,.63,2.3)*spikes*4.8
                         +float3(2.8,3.6,3.8)*pow(spikes,2.)*2.8);"""
    custom.set_editor_property("code", profile + shape)
    for node, pin in ((uv,"UV"),(progress,"Progress"),(tex,"Strands")):
        if not MEL.connect_material_expressions(node, "", custom, pin):
            raise RuntimeError("接线失败 " + pin)
    if not MEL.connect_material_property(custom, "", u.MaterialProperty.MP_EMISSIVE_COLOR):
        raise RuntimeError("材质自发光接线失败")
    MEL.recompile_material(mat)
    EDIT.set_metadata_tag(mat, "055.HuntMaterial", "5")
    return save(mat)
