"""用已安装的 AnimeStudio CLI 从本机 ZZZ 资源中导出原镜头、特效动画和处决替身。"""
import argparse
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
from tempfile import TemporaryDirectory

from pyrios_camera_curves import convert


# 本次版本已定位的角色片段所在块。升级后若缺片，重新定位后再更新。
CLIP_BLOCKS = ("2788265342","1046828178","1376282251","1414704655","2898863557",
               "3077361824","3817944121","3979351637","4121720671","908681742","993312222")
RIG_BLOCKS = ("397635264","89707101")
PREFIX = "Avatar_Male_Size03_Pyrois_Cam_"


def publish(source,target):
    target.parent.mkdir(exist_ok=True,parents=True)
    if target.exists():
        if target.read_bytes()!=source.read_bytes():
            raise ValueError(f"现有导出与本次不同，请保留并核对 {target}")
    else:
        shutil.copyfile(source,target)


def rig_complete(folder, model, expected):
    animations = {p.stem for p in (folder / "anim").glob("*.fbx")}
    material_names = ("MAT_Monster_PyroisExecute_Body", "MAT_Monster_PyroisExecute_FX")
    return (
        (folder / (model + ".fbx")).is_file()
        and len(animations) == expected
        and all((folder / "anim" / (name + ".json")).is_file() for name in animations)
        and all((folder / "Materials" / (name + ".json")).is_file() for name in material_names)
    )


def run(cli, source, dest, args):
    subprocess.run([str(cli),str(source),str(dest),"--game","ZZZ",*args],
                   cwd=cli.parent,check=True)


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cli",type=Path,default=Path("F:/AnimeStudio/AnimeStudio/AnimeStudio.CLI/bin/Release/net9.0-windows/AnimeStudio.CLI.exe"))
    parser.add_argument("--blocks",type=Path,default=Path("F:/ZenlessZoneZero Game/ZenlessZoneZero_Data/StreamingAssets/Blocks"))
    parser.add_argument("--index",type=Path,default=Path("F:/AnimeStudio/Exports/ZZZ/AssetMapAll/zzz_assets.tsv"))
    parser.add_argument("--output",type=Path,default=Path(__file__).resolve().parents[2]/"Saved/Codex/PyriosOriginalPresentation")
    args=parser.parse_args()
    output=args.output.resolve()
    output.mkdir(parents=True,exist_ok=True)
    names=set()
    with args.index.open(encoding="utf-8-sig") as stream:
        for line in stream:
            _,kind,name,_=line.rstrip("\r\n").split("\t")
            if kind=="AnimationClip" and name.startswith((PREFIX,"Eff_Pyrois_")):
                names.add(name)
    if not names: raise ValueError("索引没有佩洛伊斯镜头或特效动画")
    with TemporaryDirectory(dir=output) as temporary:
        temp=Path(temporary)
        def target(n):
            return (output if n.startswith(PREFIX) else output/"CompanionClips")/(n+".anim")
        missing={n for n in names if not target(n).is_file()}
        for block in CLIP_BLOCKS + RIG_BLOCKS:
            if not missing: break
            folder=temp/block
            pattern="^(?:"+"|".join(re.escape(n) for n in sorted(missing))+")$"
            run(args.cli,args.blocks/(block+".blk"),folder,["--types","AnimationClip","--names",pattern])
            for file in folder.rglob("*.anim"):
                if file.stem in missing:
                    publish(file,target(file.stem))
                    missing.remove(file.stem)
        if missing: raise ValueError("当前版本仍缺片段："+", ".join(sorted(missing)))
        rig_input=temp/"RigBlocks"
        rig_input.mkdir()
        for block in RIG_BLOCKS:
            src=args.blocks/(block+".blk")
            try:
                os.link(src,rig_input/src.name)
            except OSError:
                shutil.copyfile(src,rig_input/src.name)
        for slot,expected in [(1,3),(2,5),(3,2)]:
            rig=output/"PartnerRigs"/str(slot)/"Animator"
            model=f"Monster_PyroisExecute_0{slot}_Model"
            if not rig_complete(rig, model, expected):
                stage=temp/f"Rig{slot}"
                run(args.cli,rig_input,stage,["--merge_load","--types","Animator","--names","^"+model+"$",
                                               "--split_animations","--anim_names",f"^(Monster_)?PyroisExecute_0{slot}_Ani_.*$"])
                files=stage/"Animator"
                if not rig_complete(files, model, expected):
                    raise ValueError(f"处决替身 {slot} 缺少完整模型、动作或材质")
                for file in files.rglob("*"):
                    if file.is_file(): publish(file,rig/file.relative_to(files))
    shots=[convert(target(n)) for n in sorted(names) if n.startswith(PREFIX)]
    (output/"shots.json").write_text(json.dumps(shots,allow_nan=False,separators=(",",":")),encoding="utf8")
    print(f"已导出 {len(shots)} 段镜头、{len(names)-len(shots)} 段特效动画及三套处决替身")


if __name__=="__main__":
    main()
