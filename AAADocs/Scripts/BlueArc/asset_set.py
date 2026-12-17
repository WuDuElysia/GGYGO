"""蓝火六招的正式目录与独立资源封装。只打包当前角色目录中的 UE 资产。"""
from argparse import ArgumentParser
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile

FX = "/Game/Characters/Player/Pyrios/FX/BlueArc"
PROJECT = Path(__file__).resolve().parents[3]


def packages(first_only):
    yield "NS_BlueArc"
    yield "M_BlueArc_Ember"
    for layer in ("Edge", "Wake"):
        yield "M_BlueArc_" + layer
        yield "SM_BlueArc_" + layer
    if first_only:
        return
    for layer in ("Edge", "Wake"):
        yield "Set/M_BlueArc_Set_" + layer
    for action in ("Rise", "Crash", "Rush", "Special", "ExSpecial"):
        yield "Set/NS_BlueArc_" + action
        for layer in ("Edge", "Wake"):
            yield f"Set/SM_BlueArc_{action}_{layer}"


def package(output, first_only=False):
    # 发行包沿用工程相对路径，旧版压缩包、角色包及重定向器都不混入。
    folder = Path("Content") / FX.removeprefix("/Game/")
    entries = {}
    for name in packages(first_only):
        path = folder / (name + ".uasset")
        data = (PROJECT / path).read_bytes()
        if (FX + "/" + name).encode() not in data or b"ObjectRedirector" in data:
            raise ValueError(f"不是目标目录的正式包 {path}")
        entries[path.as_posix()] = data
    output.parent.mkdir(parents=True, exist_ok=True)
    with ZipFile(output, "x", compression=ZIP_DEFLATED) as archive:
        for path, data in entries.items():
            archive.writestr(path, data)
    print(f"已封装 {len(entries)} 个正式包到 {output}")


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path, help="新建 zip 文件路径，不覆盖旧交付")
    parser.add_argument("--first-only", action="store_true", help="仅封装普攻首刀")
    args = parser.parse_args()
    package(args.output, args.first_only)
