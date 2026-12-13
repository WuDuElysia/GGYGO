"""将一个可改键的特殊技授予正式 Pyrios。按依赖顺序逐包保存，可在冷启动后接续。"""
from pathlib import Path
import unreal as ue


def require(value, reason):
    if not value:
        raise RuntimeError(reason)
    return value


def idle():
    require(not ue.EditorLevelLibrary.get_pie_worlds(True)
            and not ue.get_editor_subsystem(ue.UnrealEditorSubsystem).get_game_world(),
            "PIE 正在运行，不能制作或保存特殊技输入")


def writable(asset):
    idle()
    require(asset.get_outermost() not in ue.EditorLoadingAndSavingUtils.get_dirty_content_packages(),
            "目标包有未保存工作，不能覆盖 "+asset.get_path_name())


def save(asset, disk):
    idle()
    require(ue.EditorAssetLibrary.save_loaded_asset(asset, False),
            "保存失败 "+asset.get_path_name()+"；保留现场。冷启动后可从首个未落盘包继续")
    require(disk.is_file(),"保存返回成功但目标文件不存在 "+str(disk))


def run():
    idle()
    base="/Game/Characters/Player/Pyrios/"
    content=Path(ue.Paths.convert_relative_path_to_full(ue.Paths.project_content_dir()))

    def disk(asset):
        return content/(asset.get_path_name().split(".")[0].removeprefix("/Game/")+".uasset")

    pawn=require(ue.load_asset(base+"DA/DA_Pawn_Pyrios"),"缺少正式 PawnData")
    config=require(pawn.get_editor_property("input_config"),"正式 PawnData 缺少输入配置")
    sets=[value for value in pawn.get_editor_property("ability_sets") if value and value.get_name()=="DA_AbilitySet_Pyrios"]
    require(len(sets)==1,"正式 PawnData 必须引用唯一的角色能力集")
    grants=sets[0]
    context=require(ue.load_asset("/Game/Input/Mappings/IMC_Default"),"缺少默认 IMC")
    bp=require(ue.load_asset(base+"Abilities/GA_Pyrios_Attack_Special_01"),"缺少普通特殊技 GA")
    action_path="/Game/Input/Actions/IA_Attack_Special"
    filename=content/"Input/Actions/IA_Attack_Special.uasset"
    name="InputTag.Attack.Special"
    tag=ue.GameplayTag()
    require(tag.import_text('(TagName="'+name+'")') and ue.GameplayTagLibrary.is_gameplay_tag_valid(tag),name)
    action=ue.load_asset(action_path) if filename.is_file() else ue.find_object(None,action_path+".IA_Attack_Special")
    if action:
        require(isinstance(action,ue.InputAction) and action.get_path_name()==action_path+".IA_Attack_Special",
                "特殊技输入同名对象类型或路径冲突")
        writable(action)
    def mappings():
        return list(context.get_editor_property("default_key_mappings").get_editor_property("mappings"))
    on_e=[r for r in mappings() if str(r.get_editor_property("key").get_editor_property("key_name"))=="E"]
    require(not on_e or (action and len(on_e)==1 and on_e[0].get_editor_property("action")==action),"E 已有其它占用")
    inherit=ue.PlayerMappableKeySettingBehaviors.INHERIT_SETTINGS_FROM_ACTION
    def check_mapping():
        same=[r for r in mappings() if r.get_editor_property("action")==action]
        require(len(same)==1 and str(same[0].get_editor_property("key").get_editor_property("key_name"))=="E"
                and same[0].get_editor_property("setting_behavior")==inherit,"已有特殊技设置行或默认键与本次配置冲突")
    rows_for_name=[r for r in mappings() if str(ue.EnhancedInputLibrary.get_mapping_name(r)).casefold()=="attackspecial"]
    require(all(action and r.get_editor_property("action")==action for r in rows_for_name),
            "AttackSpecial 设置行名已被其它输入使用")
    if on_e: check_mapping()
    elif action: require(all(r.get_editor_property("action")!=action for r in mappings()),"特殊技已有其它默认键")
    def target_rows(owner, field):
        return [r for r in owner.get_editor_property(field)
                if r.get_editor_property("input_tag").export_text()==tag.export_text()]

    input_rows=target_rows(config,"ability_input_actions")
    require(not input_rows or (action and len(input_rows)==1 and input_rows[0].get_editor_property("input_action")==action),
            "特殊技输入标签已被其它动作使用")
    if action:
        require(all(r.get_editor_property("input_tag").export_text()==tag.export_text()
                    for r in config.get_editor_property("ability_input_actions") if r.get_editor_property("input_action")==action),
                "特殊技输入已绑定其它能力标签")
    ability=bp.generated_class()
    granted=list(grants.get_editor_property("granted_gameplay_abilities"))
    by_tag=target_rows(grants,"granted_gameplay_abilities")
    by_ability=[r for r in granted if r.get_editor_property("ability")==ability]
    require((not by_tag and not by_ability) or (len(by_tag)==len(by_ability)==1 and by_tag[0].get_editor_property("ability")==ability),
            "普通特殊技已有不同授予或其它能力占用了特殊技标签")
    for owner in (context,config,grants):
        writable(owner)
    if not action:
        require(not filename.exists(),"已落盘 IA 无法加载")
        action=require(ue.AssetToolsHelpers.get_asset_tools().create_asset("IA_Attack_Special",
                "/Game/Input/Actions",ue.InputAction,ue.InputAction_Factory()),"创建特殊技输入失败")
        action.set_editor_property("value_type",ue.InputActionValueType.BOOLEAN)
        settings=ue.new_object(ue.PlayerMappableKeySettings,outer=action)
        for field,value in (("name","AttackSpecial"),("display_name","特殊技"),("display_category","战斗")):
            settings.set_editor_property(field,value)
        action.set_editor_property("player_mappable_key_settings",settings)
    settings=action.get_editor_property("player_mappable_key_settings")
    require(action.get_editor_property("value_type")==ue.InputActionValueType.BOOLEAN and settings and
            all(str(settings.get_editor_property(k))==v for k,v in
                (("name","AttackSpecial"),("display_name","特殊技"),("display_category","战斗"))),"已有 IA 的可改键设置不符")
    if not filename.is_file():
        save(action,filename)
    if not on_e:
        key=ue.Key()
        key.set_editor_property("key_name","E")
        context.map_key(action,key)
        # UE Python 读回的 Key 是另一个包装对象。按动作、键名和设置继承方式检查实际映射。
        check_mapping()
        save(context,disk(context))
    field="ability_input_actions"
    rows=target_rows(config,field)
    if not rows:
        row=ue.GGYGOInputAction(input_action=action,input_tag=tag)
        config.set_editor_property(field,list(config.get_editor_property(field))+[row])
        rows=target_rows(config,field)
        require(len(rows)==1 and rows[0].get_editor_property("input_action")==action,"输入配置写入失败")
        save(config,disk(config))
    require(len(rows)==1 and rows[0].get_editor_property("input_action")==action,"特殊技输入冲突")
    field="granted_gameplay_abilities"
    rows=target_rows(grants,field)
    if not rows:
        row=ue.GGYGOAbilitySet_GameplayAbility()
        require(row.import_text('(Ability="'+bp.generated_class().get_path_name()+'",AbilityLevel=1,InputTag=(TagName="'+name+'"))'),
                "能力授予行无效")
        grants.set_editor_property(field,list(grants.get_editor_property(field))+[row])
        rows=target_rows(grants,field)
        require(len(rows)==1 and rows[0].get_editor_property("ability")==bp.generated_class(),"能力授予写入失败")
        save(grants,disk(grants))
    require(len(rows)==1 and rows[0].get_editor_property("ability")==bp.generated_class(),"特殊技授予冲突")
