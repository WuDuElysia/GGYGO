"""用招式原材质的刃缘或高光贴图，让刀纹随粒子寿命掠过刀面。"""
import unreal as ue

from zzz_fx_material_ue import configure_native_custom


EDGE = """
float u = saturate(UV.x);
float v = saturate(UV.y);
float phase = saturate(Age);
float3 edge = Texture2DSample(Ink,InkSampler,float2(.12+.77*u,.012+.072*v)).rgb;
float3 flank = Texture2DSample(Ink,InkSampler,float2(.12+.77*u,.054+.067*v)).rgb;
float gleam = max(edge.r,max(edge.g,edge.b));
float split = saturate(2.*abs(flank.b-flank.r));
float p = u-lerp(.14,.72,smoothstep(.05,.75,phase));
float flash = exp2(-pow(p/(p>0 ? .13:.27),2))*(1-smoothstep(.53,.97,phase));
float ridge = exp2(-pow((v-.072-.022*(split-.5))/(.033+fwidth(v)),2));
float3 tint = Base/max(.16,max(Base.r,max(Base.g,Base.b)));
return Base*(.64+.42*gleam+.54*flash)
     +tint*ridge*gleam*(.34+3.1*flash)*(.51+.49*split);
"""

FACE = """
float u = saturate(UV.x);
float v = saturate(UV.y);
float age = saturate(Age);
float2 st = saturate(float2(.19+.76*u-.085*age,.026+.66*v));
float body = Texture2DSample(Ink,InkSampler,st).r;
float inner = Texture2DSample(Ink,InkSampler,saturate(st+float2(.027,.083))).r;
float pen = saturate((body-inner)*4.);
float seam = .14+.27*u+.085*(1-body)-.053*age;
float distanceToSeam = v-seam;
float fold = exp2(-pow(distanceToSeam/(.045+fwidth(v)),2));
float release = 1-smoothstep(.42,.91,age);
float light = exp2(-pow((u-.16-.53*age)/.235,2));
float3 tint = Base/max(.18,max(Base.r,max(Base.g,Base.b)));
float fold2 = exp2(-pow((distanceToSeam+.12-.045*inner)/(.028+fwidth(v)),2));
float rib = (fold+.43*fold2)*(.23+.77*sqrt(body));
return Base*(.28+.95*body+1.24*pen)
     +tint*(pen*1.65+rib*(.83+3.0*light))*(.72+1.7*release);
"""


def ink_opacity(mat, emissive, edge):
    """用同一笔纹在刃腹中留出透光的分叉，原粒子的溶解与收势继续生效。"""
    edit = ue.MaterialEditingLibrary
    prop = ue.MaterialProperty.MP_OPACITY
    original = edit.get_material_property_input_node(mat,prop)
    if original is None:
        raise RuntimeError('原材质缺少刀面透明度 '+mat.get_name())
    label = '顺刃透光的原刀纹'
    mode = '1.' if edge else '0.'
    code = """
float u = saturate(UV.x);
float v = saturate(UV.y);
float age = saturate(Age);
float x = saturate(.08+.82*u-.06*age);
float sh = Texture2DSample(Ink,InkSampler,float2(x,.018+.25*v)).r;
float offset = v-.17-.35*u-.14*(1-sh)+.055*age;
float w = max(.028,fwidth(v));
float side = smoothstep(-.48,-.06,offset)*(1-smoothstep(.04,.42,offset));
float stroke = exp2(-pow(offset/(w+.037),2));
float partner = exp2(-pow((offset+.103+.055*sh)/(w+.029),2));
float flare = 1-smoothstep(.38,.93,age);
float coverage = lerp(.20,1.,saturate(.26+1.4*sh+.65*side))
               * (1-flare*saturate(.87*stroke+.69*partner));
float keepEdge = 1-smoothstep(.012,.13,abs(v-.04));
return saturate(Opacity*lerp(coverage,1.,keepEdge*EDGE_WEIGHT));
""".replace('EDGE_WEIGHT',mode)
    if isinstance(original,ue.MaterialExpressionCustom) and original.get_editor_property('description') == label:
        if original.get_editor_property('code') == code:
            return False
        original.set_editor_property('code',code)
        return True
    inputs = list(edit.get_inputs_for_material_expression(mat,emissive))
    if len(inputs) != 4 or not isinstance(inputs[-1],ue.MaterialExpressionTextureObjectParameter):
        raise RuntimeError('刀纹共享输入不符 '+mat.get_name())
    node = edit.create_material_expression(mat,ue.MaterialExpressionCustom,840,780)
    output = edit.get_material_property_input_node_output_name(mat,prop)
    pins = [(original,output,'Opacity'),(inputs[1],'','UV'),(inputs[2],'','Age'),(inputs[3],'','Ink')]
    configure_native_custom(ue,node,[key for _,_,key in pins],code,'CMOT_Float1',label,native_sync=lambda _,fn:fn())
    for expr,pin,key in pins:
        if not edit.connect_material_expressions(expr,pin,node,key):
            raise RuntimeError('刀纹透光接线失败 '+key)
    if not edit.connect_material_property(node,'',prop):
        raise RuntimeError('刀纹透光输出连接失败')
    return True


def source_blade_ink(source, edge):
    from pyrios_source_slashes import save_authored_material
    editor, edit = ue.EditorAssetLibrary, ue.MaterialEditingLibrary
    directory = '/Game/Characters/Player/Pyrios/FX/Dawn/'
    slot = '_MainTex' if edge else '_MaskTex'
    ink = edit.get_material_instance_texture_parameter_value(source,slot)
    allowed = ('Eff_MeleeTrail_089_',) if edge else ('Eff_MeleeTrail_116_','Eff_MeleeTrail_119_','Eff_MeleeTrail_247_','Eff_MeleeTrail_248_')
    if not isinstance(ink,ue.Texture2D) or not ink.get_name().startswith(allowed):
        raise RuntimeError('原刀纹槽与导出不符 '+source.get_name()+' '+slot)
    parent = source.parent
    if not isinstance(parent,ue.Material):
        raise RuntimeError('原刀面缺少可派生的材质图 '+source.get_path_name())
    role = 'Edge' if edge else 'Face'
    prefix = 'Pyrios_BladeInk_'+role+'_'
    master_path = directory+'M_'+prefix+parent.get_name().removeprefix('M_ZZZFX_ProjectConfigured_')
    code = EDGE if edge else FACE
    prop = ue.MaterialProperty.MP_EMISSIVE_COLOR
    if editor.does_asset_exist(master_path):
        mat = ue.load_asset(master_path)
        if editor.get_metadata_tag(mat,'Pyrios.BladeInkSource') != parent.get_path_name():
            raise RuntimeError('招式刀纹原图不符 '+master_path)
        node = edit.get_material_property_input_node(mat,prop)
        if not isinstance(node,ue.MaterialExpressionCustom) or node.get_editor_property('description') != '原图刀纹掠光':
            raise RuntimeError('招式刀纹接线不符 '+master_path)
        changed = node.get_editor_property('code') != code
        if changed:
            node.set_editor_property('code',code)
    else:
        mat = editor.duplicate_asset(parent.get_path_name(),master_path)
        if not isinstance(mat,ue.Material):
            raise RuntimeError('招式刀纹母材质创建失败 '+master_path)
        base = edit.get_material_property_input_node(mat,prop)
        if not base:
            raise RuntimeError('原刀面缺少自发光 '+parent.get_path_name())
        output = edit.get_material_property_input_node_output_name(mat,prop)
        uv = edit.create_material_expression(mat,ue.MaterialExpressionTextureCoordinate,480,500)
        age = edit.create_material_expression(mat,ue.MaterialExpressionParticleRelativeTime,480,650)
        brush = edit.create_material_expression(mat,ue.MaterialExpressionTextureObjectParameter,480,800)
        brush.set_editor_properties(dict(parameter_name='PyriosBladeInk',texture=ink,sampler_type=ue.MaterialSamplerType.SAMPLERTYPE_COLOR))
        node = edit.create_material_expression(mat,ue.MaterialExpressionCustom,840,340)
        pins = [(base,output,'Base'),(uv,'','UV'),(age,'','Age'),(brush,'','Ink')]
        configure_native_custom(ue,node,[pin for _,_,pin in pins],code,'CMOT_Float3','原图刀纹掠光',native_sync=lambda _,fn:fn())
        for expr,pin,field in pins:
            if not edit.connect_material_expressions(expr,pin,node,field):
                raise RuntimeError('原图刀纹输入连接失败 '+field)
        if not edit.connect_material_property(node,'',prop):
            raise RuntimeError('原图刀纹缺少发光输出')
        editor.set_metadata_tag(mat,'Pyrios.BladeInkSource',parent.get_path_name())
        changed = True
    changed = ink_opacity(mat,node,edge) or changed
    save_authored_material(mat,changed)

    instance_path = directory+'MI_'+prefix+source.get_name().rsplit('_',1)[-1]
    created = not editor.does_asset_exist(instance_path)
    instance = editor.duplicate_asset(source.get_path_name(),instance_path) if created else ue.load_asset(instance_path)
    if not isinstance(instance,ue.MaterialInstanceConstant) or instance.parent not in (parent,mat):
        raise RuntimeError('刀纹实例来源不符 '+instance_path)
    changed = created or instance.parent != mat
    if instance.parent != mat:
        edit.set_material_instance_parent(instance,mat)
    if edit.get_material_instance_texture_parameter_value(instance,'PyriosBladeInk') != ink:
        edit.set_material_instance_texture_parameter_value(instance,'PyriosBladeInk',ink)
        changed = True
    if instance.parent != mat or edit.get_material_instance_texture_parameter_value(instance,'PyriosBladeInk') != ink:
        raise RuntimeError('原图刀纹材质回读失败 '+instance_path)
    save_authored_material(instance,changed)
    return instance
