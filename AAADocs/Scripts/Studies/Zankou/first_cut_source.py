"""从首刀的已烹饪 CPU 脚本恢复粒子属性运算，保留各曲线自己的时间域。"""

import re
import struct
from pathlib import Path


# 为迁移到新 Niagara graph 逐条读取旧 VectorVM 的未优化指令。
def program(script, header):
    vm = script["CachedScriptVM"]
    code = memoryview(bytes(vm["ByteCode"]["Data"]))
    ops = {
        int(i): (n, k, int(a), int(b))
        for n, k, a, b, i in re.findall(
            r"VVM_OP_XM\(\s*(\w+)\s*,\s*(\w+)\s*,\s*(\d+)\s*,\s*(\d+).*?/\*\s*(\d+)\s*\*/", header
        )
    }
    cursor = 0
    registers = {}
    nodes = []
    outputs = {}

    def add(*args):
        nodes.append(args)
        return len(nodes) - 1

    def words(n):
        nonlocal cursor
        vals = struct.unpack_from("<" + "H" * n, code, cursor)
        cursor += 2 * n
        return vals

    def arg(i, const):
        return add("constant", i) if const else registers[i]

    while cursor < len(code):
        name, kind, ni, no = ops[code[cursor]]
        cursor += 1
        if name == "done":
            break
        if name == "enter_stat_scope":
            cursor += 2
        elif name == "exit_stat_scope":
            continue
        elif kind == "Input":
            db, idx, dst = words(3)
            registers[dst] = add("input", db, name, idx)
        elif kind == "Output":
            mask = code[cursor]
            cursor += 1
            db, idx, src, dst = words(4)
            outputs[name, dst] = arg(src, mask)
        elif name == "acquireindex":
            cursor += 1
            db, src, dst = words(3)
            registers[dst] = add("writeIndex")
        elif name == "acquire_id":
            db, a, b = words(3)
            registers[a] = add("exec_index")
            registers[b] = add("tag")
        elif name == "update_id":
            cursor += 6
        elif name == "exec_index":
            (dst,) = words(1)
            registers[dst] = add("exec_index")
        elif name == "external_func_call":
            fn = vm["CalledVMExternalFunctions"][code[cursor]]
            cursor += 1
            ni = len(fn["InputParamLocations"])
            data = words(ni + fn["NumOutputs"])
            args = [None if y == 65535 else arg(y & 32767, not y & 32768) for y in data[:ni]]
            call = add("call", fn["Name"], fn["OwnerName"], args)
            for component, y in enumerate(data[ni:]):
                if y != 65535:
                    registers[y] = add("component", call, component)
        elif kind == "Op":
            mask = code[cursor]
            cursor += 1
            a = words(ni + no)
            registers[a[-1]] = add(name, *[arg(y, mask & (1 << j)) for j, y in enumerate(a[:ni])])
        else:
            raise ValueError((cursor, name))
    return nodes, outputs


def interfaces(objects, script):
    by_path = {
        x.get("Outer", {}).get("ObjectName", "").split(":")[-1].rstrip("'")
        + "."
        + x["Name"]: x.get("Properties", {})
        for x in objects
    }
    curves = {}
    for row in script.get("ResolvedDataInterfaces", []):
        path = row.get("ResolvedDataInterface", {}).get("ObjectName", "").split(":")[-1].rstrip("'")
        record = by_path.get(path)
        if record and "ShaderLUT" in record:
            curves[row["CompileName"]] = record
    return curves


types = {
    "NiagaraFloat": ("Float", 1),
    "Vector4f": ("Vector4", 4),
    "Vector3f": ("Vector", 3),
    "Vector2f": ("Vector2", 2),
    "Quat4f": ("Quat", 4),
    "NiagaraPosition": ("Position", 3),
    "LinearColor": ("LinearColor", 4),
    "NiagaraInt32": ("Int32", 1),
}


def layout(script):
    offsets = {"Float": 0, "Int32": 0}
    rows = []
    for attr in script["CachedScriptVM"]["Attributes"]:
        ty, n = types[attr["TypeDef"]["ClassStructOrEnum"]["ObjectName"].split("'")[1]]
        kind = "Int32" if ty == "Int32" else "Float"
        rows.append((attr["Name"], ty, n, offsets[kind]))
        offsets[kind] += n
    return rows


def phase_script(objects, owner, phase):
    return next(
        x["Properties"]
        for x in objects
        if x["Name"] == phase and ":" + owner + "'" in x.get("Outer", {}).get("ObjectName", "")
    )


def literal(value):
    return format(value, ".9g") + (
        ".0"
        if float(value).is_integer() and "e" not in format(value, ".9g") and "." not in format(value, ".9g")
        else ""
    )


# 数组按接口、采样点、通道排列。每条曲线沿自己的 MinTime 和 InvTimeRange 采样。
def particle_stage(objects, owner, phase, header, mode="main"):
    script = phase_script(objects, owner, phase)
    nodes, outputs = program(script, header)
    curves = interfaces(objects, script)
    rows = layout(script)
    spawn = phase == "SpawnScript"
    store = script["ScriptExecutionParamStore"]
    sz = store.get("ParameterSize", 0)
    literals = bytes(script["CachedScriptVM"]["ScriptLiterals"])
    base = (640 + sz) * (2 if spawn else 1)
    params = bytes(store.get("ParameterData", []))
    offsets = {
        a["Offset"]: a["Name"].split(".")[-1]
        for a in store.get("SortedParameterOffsets", [])
        if a["TypeDef"]["UnderlyingType"] != 1
    }
    lines = []
    table = []
    curves_at = {}
    cache = {}
    inputs = {}
    written = []
    for name, ty, n, start in rows:
        for j in range(n):
            inputs[ty == "Int32", start + j] = "Particles." + name + ("." + "xyzw"[j] if n > 1 else "")

    def constant(i, integer):
        if i >= base:
            return (
                str(struct.unpack_from("<i", literals, i - base)[0])
                if integer
                else literal(struct.unpack_from("<f", literals, i - base)[0])
            )
        if spawn and 640 + sz <= i < base:
            previous = i - 640 - sz
            if previous == 620:
                return "max(Emitter.Age-Engine.DeltaTime,0.0)"
            return constant(previous, integer)
        if i >= 640 and i - 640 < len(params):
            name = offsets.get(i - 640, "")
            if name == "ExecutionCount":
                return "Engine.ExecutionCount"
            if name == "SpawnInterval":
                return "(Engine.DeltaTime/max(float(Engine.ExecutionCount),1.0))"
            if name == "InterpSpawnStartDt":
                return "0.0"
            return (
                str(struct.unpack_from("<i", params, i - 640)[0])
                if integer
                else literal(struct.unpack_from("<f", params, i - 640)[0])
            )
        if i in (0, 4):
            return "Engine.DeltaTime"
        if i == 8:
            return "(1.0/max(Engine.DeltaTime,0.000001))"
        if i == 620:
            return "Emitter.Age"
        if i == 612:
            return "Engine.Emitter.TotalSpawnedParticles"
        if i in (624, 628):
            return "int(Emitter.RandomSeed)" if i == 624 else "int(Engine.Emitter.InstanceSeed)"
        if 576 <= i < 588:
            return "Engine.Owner.Scale." + "xyz"[(i - 576) // 4]
        if 592 <= i <= 604:
            return "Engine.Owner.LWCTile." + "xyzw"[(i - 592) // 4]
        for begin, matrix in (
            (96, "SystemLocalToWorld"),
            (160, "SystemWorldToLocal"),
            (352, "SystemLocalToWorldNoScale"),
            (416, "SystemWorldToLocalNoScale"),
        ):
            if begin <= i < begin + 64:
                idx = (i - begin) // 4
                return f"Engine.Owner.{matrix}[{idx//4}][{idx%4}]"
        raise ValueError((owner, phase, "uniform", i))

    def expression(k, integer=False):
        if (k, integer) in cache:
            return cache[k, integer]
        n = nodes[k]
        op = n[0]
        if op == "constant":
            return constant(n[1], integer)
        if op == "exec_index":
            return "ExecIndex()"
        if op == "input":
            val = inputs[n[2].endswith("int32"), n[3]]
            return "(Particles.Age-Engine.DeltaTime)" if val == "Particles.Age" and not spawn else val
        dst = "s" + str(k) + ("i" if integer else "")
        type_name = "int" if integer else "float"
        if op == "component":
            fn = nodes[n[1]]
            name, owner_fn, args = fn[1:]
            if name == "SampleField":
                return "Particles.CutField." + "xyz"[n[2]]
            if name == "GetSubUVDetails":
                return str(sprite_frames)
            if name == "FastMatrixToQuaternion":
                return "Particles.CutSurfaceRotation." + "xyzw"[n[2]]
            if name in ("GetTriangle", "GetTriangleWSInterpolated"):
                prop = (
                    "CutSurfacePosition",
                    "CutSurfaceVelocity",
                    "CutSurfaceNormal",
                    "CutSurfaceB",
                    "CutSurfaceT",
                )[n[2] // 3]
                return "Particles." + prop + "." + "xyz"[n[2] % 3]
            if name not in ("SampleCurve", "SampleColorCurve", "SampleVectorCurve"):
                raise ValueError(("interface", name))
            data = curves[owner_fn]
            num = {"SampleColorCurve": 4, "SampleVectorCurve": 3, "SampleCurve": 1}[name]
            if owner_fn not in curves_at:
                curves_at[owner_fn] = len(table)
                table.extend(data["ShaderLUT"])
            a = expression(args[-1])
            last = len(data["ShaderLUT"]) // num - 1
            idx = f"u{k}"
            lines.append(
                f"float {idx}=saturate(({a}-{literal(data.get('LUTMinTime',0))})*{literal(data.get('LUTInvTimeRange',1))})*{literal(last)};"
            )
            begin = curves_at[owner_fn] + n[2]
            lines.append(
                f"float a{k}, b{k}; {{{{DI}}}}.Get({begin}+int({idx})*{num},a{k}); {{{{DI}}}}.Get({begin}+min(int({idx})+1,{last})*{num},b{k});"
            )
            val = f"lerp(a{k},b{k},frac({idx}))"
        elif op in (
            "add",
            "sub",
            "mul",
            "div",
            "addi",
            "muli",
            "bit_and",
            "bit_or",
            "bit_lshift",
            "bit_rshift",
            "logic_and",
            "logic_or",
            "cmpeqi",
            "cmple",
            "cmplt",
            "cmpgt",
        ):
            int_op = op in (
                "addi",
                "muli",
                "bit_and",
                "bit_or",
                "bit_lshift",
                "bit_rshift",
                "cmpeqi",
                "logic_and",
                "logic_or",
            )
            a, b = [expression(x, int_op) for x in n[1:]]
            symbol = {
                "add": "+",
                "addi": "+",
                "sub": "-",
                "mul": "*",
                "muli": "*",
                "div": "/",
                "bit_and": "&",
                "bit_or": "|",
                "bit_lshift": "<<",
                "bit_rshift": ">>",
                "logic_or": "||",
                "logic_and": "&&",
                "cmpeqi": "==",
                "cmplt": "<",
                "cmple": "<=",
                "cmpgt": ">",
            }[op]
            val = f"({a} {symbol} {b})"
            if int_op and op not in ("logic_and", "logic_or", "cmpeqi"):
                type_name = "int"
        elif op == "select":
            val = f"({expression(n[1],True)} ? {expression(n[2],integer)} : {expression(n[3],integer)})"
        elif op == "f2i":
            val = "int(" + expression(n[1]) + ")"
            type_name = "int"
        elif op == "b2i":
            val = "int(" + expression(n[1], True) + ")"
            type_name = "int"
        elif op == "rcp":
            val = "rcp(" + expression(n[1]) + ")"
        elif op == "rsq":
            val = "rsqrt(max(1e-30," + expression(n[1]) + "))"
        elif op == "mad":
            a, b, c = map(expression, n[1:])
            val = f"({a}*{b}+{c})"
        elif op == "i2f":
            val = "float(" + expression(n[1], True) + ")"
        elif op == "random":
            val = "rand(" + expression(n[1]) + ")"
        elif op in (
            "clamp",
            "min",
            "max",
            "abs",
            "sqrt",
            "sin",
            "cos",
            "acos",
            "floor",
            "frac",
            "pow",
            "lerp",
        ):
            val = op + "(" + ",".join(map(expression, n[1:])) + ")"
        elif op == "neg":
            val = "(-" + expression(n[1]) + ")"
        else:
            raise ValueError((owner, phase, op))
        lines.append(f"{type_name} {dst}={val};")
        cache[k, integer] = dst
        return dst

    sprite = next(
        (
            x["Properties"]
            for x in objects
            if x["Type"] == "NiagaraSpriteRendererProperties" and ":" + owner + "'" in str(x["Outer"])
        ),
        {},
    )
    sub = sprite.get("SubImageSize", {"X": 1, "Y": 1})
    sprite_frames = int(sub["X"] * sub["Y"])
    if mode == "field":
        call = next(n for n in nodes if n[0] == "call" and n[1] == "SampleField")
        coord = [expression(k) for k in call[3]]
        if table:
            raise ValueError("力场坐标间接依赖曲线")
        lines += [
            "float3 field; {{DI}}.SampleField(float3(" + ",".join(coord) + "),field);",
            "{{OUT:Particles.CutFieldReady}}=true;",
            "{{OUT:Particles.CutField}}=field;",
        ]
        return [], "\n".join(lines), [("CutField", "Vector")]
    if mode == "surface":
        call = next(n for n in nodes if n[0] == "call" and n[1] == "GetFilteredTriangleAt")
        value = expression(call[3][-1], True)
        lines += [
            "{{OUT:Particles.SourceCurveReady}}=true;",
            "{{OUT:Particles.CutTriangleIndex}}=" + value + ";",
        ]
        return table, "\n".join(lines), [("CutTriangleIndex", "Int")]
    for name, ty, num, start in rows:
        if name.startswith("Previous.") or name in ("Age", "NormalizedAge", "UniqueID"):
            continue
        if not spawn and name == "Lifetime":
            continue
        vals = [expression(outputs["outputdata_float", start + j]) for j in range(num)]
        if vals == [inputs[False, start + j] for j in range(num)]:
            continue
        rhs = "float" + str(num) + "(" + ",".join(vals) + ")" if num > 1 else vals[0]
        written.append((name, ty, rhs))
    if not table:
        raise ValueError("空曲线 " + owner)
    lines.append("{{OUT:Particles.SourceCurveReady}}=true;")
    for name, _, rhs in written:
        lines.append("{{OUT:Particles." + name + "}}=" + rhs + ";")
    return table, "\n".join(lines), [(name, ty) for name, ty, _ in written]
