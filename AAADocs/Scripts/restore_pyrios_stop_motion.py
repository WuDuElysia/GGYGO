"""在移动收势动作中补原 FBX 的根运动数据，逐键核对并保留已编辑的曲线。"""
from pathlib import Path
import sys
import unreal as ue

sys.path.insert(0, str(Path(__file__).resolve().parent))
import anim_rootmotion_extract as origin
import bake_anim_rootmotion_curves as bake

SOURCE = Path("F:/AnimeStudio/Exports/ZZZ/Avatar_Male_Size03_Pyrois_Model/anim")
FOLDER = "/Game/Characters/Player/Pyrios/Animation/Movement"


def main():
    for suffix in ("Run_End","Walk_End"):
        name = "Avatar_Male_Size03_Pyrois_Ani_"+suffix
        seq = ue.load_asset(FOLDER+"/"+name)
        rec,error = origin.build_clip_record(name,str(SOURCE/(name+".fbx")),str(SOURCE/(name+".json")))
        if not rec: raise ValueError(error)
        length = bake.sequence_length(seq)
        source_length = rec["clipLength"]
        if min(abs(length-source_length),abs(length-rec["duration"])) > 0.002:
            raise ValueError(f"{name} 源动作和目标的时长不同：{source_length}, {length}")
        writes,_ = bake.prepare_curve_writes(rec,bake.sampled_key_count(seq),length)
        names = set(map(str,ue.AnimationLibrary.get_animation_curve_names(seq,ue.RawCurveTrackTypes.RCT_FLOAT)))
        missing = {key:tv for key,tv in writes.items() if key not in names}
        for key,(times,values) in missing.items():
            bake.add_curve(seq,key)
            if bake.write_float_keys(seq,key,times,values) != len(times):
                raise RuntimeError("曲线写入失败："+key)
        worst=0
        for key,(times,values) in writes.items():
            for t,expected in zip(times,values):
                actual=bake.read_float_at(seq,key,t)
                if actual is None or abs(actual-expected)>0.001*max(1,abs(expected)):
                    raise ValueError(f"{name} {key} {t}：{actual} / {expected}")
                worst=max(worst,abs(actual-expected))
        if missing and not ue.EditorAssetLibrary.save_loaded_asset(seq,False):
            raise RuntimeError("保存失败 "+name)
        ue.log(f"PYRIOS_STOP {name} curves={len(writes)} added={len(missing)} error={worst:.6f}")


if __name__=="__main__":
    main()
