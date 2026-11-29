"""按表现用途整理 Pyrios，按渲染方式整理 055 学习系统总览。通过编辑器 Slate 回调或 Python Commandlet 调用。"""
from pathlib import Path
import re
import tempfile
import unreal as ue


def role(name, enabled):
    key = name.casefold()
    if not enabled:
        return "已停用"
    if any(s in key for s in ("distor", "refract", "warp")):
        return "空间扰动"
    if any(s in key for s in ("smoke", "dust", "debris", "spark", "stone", "particle")):
        return "烟尘与碎屑"
    if any(s in key for s in ("shine", "shining", "light", "bloom", "halo", "glint")):
        return "辉光与高光"
    return "主体与轨迹"


GROUPS = ("主体与轨迹", "辉光与高光", "空间扰动", "烟尘与碎屑", "已停用")


def layout(system, categories=None):
    summary = ue.GGYGONiagaraCompileLibrary.authoring_get_system_summary(system)
    if not summary.succeeded:
        raise RuntimeError(summary.error)
    roles = {}
    for i, emitter in enumerate(summary.emitters):
        guid = emitter.emitter_handle_id.export_text().replace("-", "").upper()
        label = categories[str(emitter.emitter_name)] if categories else role(str(emitter.emitter_name), emitter.enabled)
        roles[guid] = (label, i)
    overview = [n for n in ue.ObjectIterator(ue.EdGraphNode)
                if n.get_class().get_name() == "NiagaraOverviewNode" and
                n.get_path_name().startswith(system.get_path_name() + ":")]
    with tempfile.TemporaryDirectory() as directory:
        groups = {key: [] for key in (dict.fromkeys(categories.values()) if categories else GROUPS)}
        header = []
        for node in overview:
            export = ue.AssetExportTask()
            export.object = node
            export.filename = str(Path(directory) / "node.t3d")
            export.exporter = ue.ObjectExporterT3D()
            export.automated = True
            export.prompt = False
            export.replace_identical = True
            if not ue.Exporter.run_asset_export_task(export):
                raise RuntimeError(node.get_path_name())
            data = Path(export.filename).read_bytes()
            text = data.decode("utf-16") if data.startswith((b"\xff\xfe", b"\xfe\xff")) else data.decode("utf-8-sig")
            match = re.search(r"^\s*EmitterHandleGuid=([0-9A-Fa-f]{32})", text, re.M)
            if match:
                group, index = roles[match[1].upper()]
                groups[group].append((index, node))
            else:
                header.append(node)
    if len(header) != 1 or len(overview) != len(roles) + 1:
        raise RuntimeError("系统总览与发射器数不匹配 " + system.get_name())
    positions = [(header[0], 0, 0, "系统")]
    y = 0
    for group in groups:
        members = sorted(groups[group], key=lambda pair: pair[0])
        for n, (_, node) in enumerate(members):
            row, column = divmod(n, 6)
            positions.append((node, 440 + 400 * column, y + 2048 * row, group if n == 0 else ""))
        if members:
            y += 2048 * ((len(members) + 5) // 6)
    changed = False
    for node, x, y, label in positions:
        if node.get_node_pos().to_tuple() != (x, y):
            node.set_node_pos(ue.IntPoint(x, y))
            changed = True
        if label and not node.get_node_comment():
            node.set_node_comment(label)
            node.set_node_comment_pinned(True)
            changed = True
    if changed and not ue.EditorAssetLibrary.save_loaded_asset(system, False):
        raise RuntimeError("布局保存失败 " + system.get_path_name())
    ue.log("NIAGARA_OVERVIEW " + system.get_name() + " emitters=" + str(len(roles)) + " changed=" + str(changed))


def layout_study():
    lib = ue.GGYGONiagaraCompileLibrary
    registry = ue.AssetRegistryHelpers.get_asset_registry()
    names = {"Sprite":"精灵", "Light":"灯光", "Ribbon":"拖尾", "Decal":"贴花"}
    for asset in registry.get_assets_by_path("/Game/Characters/Player/055_kuhara/FX/Study/Systems",recursive=True):
        if str(asset.asset_class_path.asset_name) != "NiagaraSystem":
            continue
        obj = asset.get_asset()
        tags = {}
        summary = lib.authoring_get_system_summary(obj)
        if not summary.succeeded:
            raise RuntimeError(summary.error)
        for em in summary.emitters:
            top = lib.authoring_get_renderer_identities(obj,str(em.emitter_name))
            if not top.succeeded:
                raise RuntimeError(top.error)
            kinds = [str(row.renderer_class).split(".")[-1].removeprefix("Niagara").removesuffix("RendererProperties") for row in top.renderers]
            tags[str(em.emitter_name)] = "／".join(dict.fromkeys(names.get(kind,kind) for kind in kinds)) + (" 多次绘制" if len(kinds)>1 else "")
        layout(obj,tags)


if __name__ == "__main__":
    registry = ue.AssetRegistryHelpers.get_asset_registry()
    registry.wait_for_completion()
    options = ue.AssetRegistryDependencyOptions(include_hard_package_references=True, include_soft_package_references=True)
    for asset in registry.get_assets_by_path("/Game/Characters/Player/Pyrios/FX", recursive=True):
        if str(asset.asset_class_path.asset_name) != "NiagaraSystem":
            continue
        refs = registry.get_referencers(asset.package_name, options)
        if any(str(r).startswith(("/Game/Characters/Player/Pyrios/Abilities/", "/Game/Characters/Player/Pyrios/FX/Skill/DA_", "/Game/BP/Character/", "/Game/GameplayCues/")) for r in refs):
            layout(asset.get_asset())

    layout_study()
