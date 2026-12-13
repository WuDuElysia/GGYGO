"""从原图制作尚无玩法入口的攻击姿态。只生成可视化 Montage，不向角色授予能力。"""
import json
from pathlib import Path
import re
import unreal as ue
from wire_pyrios_original_attack_nodes import BASE, require


def align_pair(author, montage, clips, frame, end_frame, end_blend):
    result = author.align_montage_section_to_frame(montage, "FullBody", clips, ["Main", "End"], frame, end_frame, end_blend)
    require(result.succeeded, montage.get_path_name() + " " + str(result.error))
    require(abs(result.section_starts[1] - frame / 60.) < .000001 and (end_frame < 0 or
            abs(result.duration_seconds - (frame+end_frame)/60.) < .000001), "End 边界或片尾读回不符")


def production_boundaries():
    assets = ue.EditorAssetLibrary
    author = ue.GGYGOLinearMontageAuthorLibrary
    failures = []
    for suffix, frame, end_frame in (("Normal_01", 100, 198), ("Normal_02", 80, 300), ("Normal_03", 83, 391),
                                     ("Rush_01", 67, 215), ("Special_01", 120, 220), ("ExSpecial_01", 140, 150)):
        package = BASE + "Animation/Attack/AM_Pyrios_Attack_" + suffix
        try:
            montage = require(assets.load_asset(package), package)
            require(montage.get_outermost() not in ue.EditorLoadingAndSavingUtils.get_dirty_content_packages(),
                    "存在未保存改动 " + package)
            require(not ue.EditorLevelLibrary.get_pie_worlds(True), "请在 PIE 退出后制作")
            source = BASE + "Animation/Avatar_Male_Size03_Pyrois_Ani_Attack_" + suffix
            clips = [require(assets.load_asset(source + end), source + end) for end in ("", "_End")]
            align_pair(author, montage, clips, frame, end_frame, .1)
            if montage.get_outermost() in ue.EditorLoadingAndSavingUtils.get_dirty_content_packages():
                require(assets.save_loaded_asset(montage, False), "保存失败 " + package)
        except RuntimeError as error:
            failures.append(package + " " + str(error))
    return failures


def read_original_states():
    project=Path(ue.Paths.convert_relative_path_to_full(ue.Paths.project_dir()))
    manual=(project/"AAADocs/Assets/Pyrios/Pyrios_原动画节点.html").read_text("utf-8-sig")
    data=json.loads(re.search(r'<script[^>]*id="data"[^>]*>(.*?)</script>',manual,re.S)[1])
    return {s["path"]:s for s in data["states"]}


def run():
    require(not ue.EditorLevelLibrary.get_pie_worlds(True),"请在 PIE 退出后制作姿态")
    states = read_original_states()
    names=("Attack_Normal_Enhance_","Attack_Counter","ReflectBullet","Attack_ParryAid_","Attack_BeHitAid",
           "ZipLine_Exit","ZipLine_Fall","ZipLine_HitFly","Attack_AssaultAid","SwitchIn_Attack","SwitchOut_Attack","SwitchIn_Execute_")
    failures = []
    for state in states.values():
        try:
            author_pose(state, states, names)
        except RuntimeError as error:
            failures.append(state["key"] + " " + str(error))
    return failures


def author_pose(state, states, names):
    directory = BASE+"Animation/"+("Movement" if state["key"].startswith("ZipLine") else "Attack")
    assets = ue.EditorAssetLibrary
    author = ue.GGYGOLinearMontageAuthorLibrary
    key=state["key"]
    if not key.startswith(names) or key.endswith("_End"):
        return
    paired=[e for e in state["edges"] if e["hasExit"] and not e["cond"]
            and e["to"]==state["path"]+"_End"]
    require(len(paired)<=1,"原状态有多个自然收招 "+key)
    group=[state]+([states[paired[0]["to"]]] if paired else [])
    terminal = [e for e in group[-1]["edges"] if not e["cond"] and e["hasExit"] and e["byFrame"] and e["fixed"] and e["to"].endswith("Exit")]
    require(not paired or any(part["loop"] for part in group) or len(terminal) == 1, "缺少收招自然退出 " + key)
    tail = (terminal[0]["frame"], terminal[0]["blend"]) if terminal else (-1, -1.)
    clips=[]
    for part in group:
        require(len(part["clips"])==1 and part["speed"]==1.0,"状态不是单一正常速率原片 "+part["key"])
        clip=require(ue.load_asset(BASE+"Animation/"+part["clips"][0]),part["key"])
        clips.append(clip)
    # ReflectBullet 两个状态共享循环原片，前一段 24 帧后到下一状态；不拼成两遍线性全片。
    finite_loop = key == "ZipLine_HitFly" and terminal
    if any(part["loop"] for part in group) and not finite_loop:
        return
    sections=["Main","End"] if len(group)==2 else ["Main"]
    name="AM_Pyrios_"+key
    package=directory+"/"+name
    montage=ue.load_asset(package) if assets.does_asset_exist(package) else None
    def align():
        if paired:
            align_pair(author, montage, clips, paired[0]["frame"], *tail)
        else:
            result = author.align_montage_section_to_frame(montage, "FullBody", clips, sections, tail[0], -1, tail[1])
            require(result.succeeded and abs(result.duration_seconds-tail[0]/60.) < .000001, package+" "+str(result.error))

    if finite_loop and montage:
        result=author.author_loop_until_frame(montage,"FullBody",clips[0],"Main",18,tail[0],tail[1])
        require(result.succeeded,str(result.error))
        return
    if montage and (paired or terminal):
        require(montage.get_outermost() not in ue.EditorLoadingAndSavingUtils.get_dirty_content_packages(),
                "已有未保存姿态 " + package)
        align()
        if montage.get_outermost() in ue.EditorLoadingAndSavingUtils.get_dirty_content_packages():
            require(assets.save_loaded_asset(montage, False), "保存姿态失败 " + package)
        return
    if montage:
        fact=author.validate_montage(montage,"FullBody",clips,sections,key.startswith("Attack_Normal_Enhance_"))
        require(fact.succeeded,"现有同名 Montage 与原片不符 "+package+" "+str(fact.error))
        return
    require(not ue.find_object(None,package+"."+name),"另有未落盘的同名 Montage "+package)
    factory=ue.AnimMontageFactory()
    factory.set_editor_property("source_animation",clips[0])
    montage=require(ue.AssetToolsHelpers.get_asset_tools().create_asset(name,directory,ue.AnimMontage,factory),package)
    fact=(author.author_loop_until_frame(montage,"FullBody",clips[0],"Main",18,tail[0],tail[1]) if finite_loop else
          author.author_new_montage(montage,"FullBody",clips,sections,key.startswith("Attack_Normal_Enhance_")))
    require(fact.succeeded,str(fact.error))
    if (paired or terminal) and not finite_loop:
        align()
    require(not ue.EditorLevelLibrary.get_pie_worlds(True) and assets.save_loaded_asset(montage,False),
            "姿态 Montage 保存失败 "+package)
