"""UE 5.9 编队界面制作。仅在专用编辑器运行，按目标包保存。重复制作会重建本工具拥有的 WBP。"""
import unreal as u

UI = u.get_editor_subsystem(u.WidgetBlueprintEditorSubsystem)
BP = u.BlueprintEditorLibrary
AS = u.EditorAssetLibrary
FOLDER = "/Game/BP/GamePlay/Squad"
NAME = "WBP_Squad"
PATH = FOLDER + "/" + NAME
PC = "/Game/BP/GamePlay/BP_PlayerController"
IMC = "/Game/Input/Mappings/IMC_Squad"
SOURCE = "/Game/Input/Actions/IA_SwitchCharacter_Prev"
ROSTER = [("Pyrios", "佩洛伊斯"), ("YiXuan", "仪玄"), ("Zankou", "残虹"), ("Remielle", "Remielle")]
ROOT = "/Script/GGYGO.GGYGOSquadView."
INK, PAPER, DIM = "10141E", "F5F7FF", "ABB9CA"
ACCENT, AQUA = "EDFF62", "65F4D1"
V = u.Vector2D
W = {}


def need(value, reason):
    if not value:
        raise RuntimeError(reason)
    return value


def color(code, alpha=1):
    return u.LinearColor(*[(int(code[n:n+2], 16) / 255.) ** 2.2 for n in (0, 2, 4)], alpha)


def slate(code, alpha=1):
    return u.SlateColor(specified_color=color(code, alpha))


def brush(code, radius=0, alpha=1, edge=None):
    b = u.SlateBrush()
    b.draw_as = u.SlateBrushDrawType.ROUNDED_BOX
    b.tint_color = slate(code, alpha)
    outline = b.outline_settings
    outline.rounding_type = u.SlateBrushRoundingType.FIXED_RADIUS
    outline.corner_radii = u.Vector4(radius, radius, radius, radius)
    outline.use_brush_transparency = True
    outline.width = 1.5 if edge else 0
    outline.color = slate(edge or code)
    b.outline_settings = outline
    return b


def add(kind, name, parent, x, y, w, h, var=False, anchor=0, skew=0):
    info = UI.create_and_add_widget(bp, kind, name, parent)
    obj = info.widget
    need(obj and str(info.widget_name) == name, name + " " + str(info.widget_name))
    if var:
        UI.toggle_widget_as_variable(bp, obj, True, False)
    W[name] = obj
    if parent:
        s = info.slot
        if anchor == 1:
            s.set_anchors(u.Anchors(minimum=V(0, 0), maximum=V(1, 1)))
            s.set_offsets(u.Margin(0, 0, 0, 0))
        else:
            if anchor:
                s.set_anchors(u.Anchors(minimum=V(anchor, anchor), maximum=V(anchor, anchor)))
                s.set_alignment(V(.5, .5))
            s.set_position(V(x, y))
            s.set_size(V(w, h))
    if skew:
        obj.set_render_shear(V(skew, 0))
    return obj


def plate(p, name, x, y, w, h, tint, r=5, alpha=1, edge=None, var=False, anchor=0, skew=0):
    o = add(u.Border, name, p, x, y, w, h, var, anchor, skew)
    o.set_editor_property("background", brush(tint, r, alpha, edge))
    o.set_visibility(u.SlateVisibility.HIT_TEST_INVISIBLE)
    return o


def label(p, name, x, y, w, h, text, size, tint=PAPER, align=0, var=False, italic=False):
    if name.startswith("SlotKey") or name == "OpenKey":
        box = add(u.ScaleBox, name+"Fit", p, x, y-1, w, 30)
        box.set_editor_property("stretch_direction", u.StretchDirection.DOWN_ONLY)
        o = UI.create_and_add_widget(bp, u.TextBlock, name, box).widget
        UI.toggle_widget_as_variable(bp, o, True, False)
        W[name] = o
    else:
        o = add(u.TextBlock, name, p, x, y, w, h, var)
    font = o.get_editor_property("font")
    font.size = size
    font.typeface_font_name = "BoldItalic" if italic else "Bold"
    o.set_font(font)
    o.set_text(text)
    o.set_color_and_opacity(slate(tint))
    o.set_editor_property('justification', [u.TextJustify.LEFT, u.TextJustify.CENTER, u.TextJustify.RIGHT][align])
    o.set_visibility(u.SlateVisibility.HIT_TEST_INVISIBLE)
    return o


def button(p, name, x, y, w, h, title, primary=False, target=False):
    o = add(u.Button, name, p, x, y, w, h, True)
    s = o.get_editor_property("widget_style")
    s.normal = brush(ACCENT if primary else ("1A202D" if target else "293242"), 9, 1, None if primary else "414C60")
    s.hovered = brush("F7FFAF" if primary else "405265", 9, 1, ACCENT)
    s.pressed = brush(AQUA if primary else "536177", 9)
    s.normal_padding = u.Margin(0, 0, 0, 0)
    s.pressed_padding = u.Margin(0, 1, 0, 0)
    o.set_editor_property('widget_style', s)
    if title:
        label(p, name+"Caption", x+2, y+h/2-17, w-4, 42, title, 17, INK if primary else PAPER, 1)
    return o


def layout():
    screen = add(u.CanvasPanel, "Screen", None, 0, 0, 0, 0)
    hud = add(u.CanvasPanel, "RosterHUD", screen, 38, 42, 375, 368, True)
    plate(hud, "HeaderBase", 0, 0, 257, 38, INK, 9, .92, skew=8)
    plate(hud, "EntryChip", 6, 5, 68, 28, ACCENT, 6, skew=8)
    label(hud, "OpenKey", 6, 5, 68, 29, "Tab", 14, INK, 1, True, True)
    label(hud, "EntryText", 92, 6, 151, 32, "编队   /   SQUAD", 14)
    for i in range(4):
        j = str(i+1)
        row = add(u.CanvasPanel, "HudRow"+j, hud, 0, 53+i*79, 354, 69, True)
        plate(row, "Panel"+j, 0, 0, 348, 67, INK, 12, .88, "394455", skew=6)
        active = add(u.CanvasPanel, "Pilot"+j, row, 0, 0, 350, 68, True)
        plate(active, "Edge"+j, 0, 0, 348, 67, "29323E", 12, 1, ACCENT, skew=6)
        plate(active, "Stripe"+j, 2, 8, 5, 51, ACCENT, 3, skew=6)
        plate(active, "NowChip"+j, 59, -5, 46, 18, ACCENT, 4, skew=8)
        label(active, "NowText"+j, 59, -6, 46, 24, "出战", 10, INK, 1)
        plate(row, "KeyBase"+j, 13, 12, 39, 42, "E8EDFA", 8, skew=7)
        label(row, "SlotKey"+j, 12, 18, 41, 38, j, 16, INK, 1, True, True)
        label(row, "Member"+j, 64, 13, 135, 36, "", 17, PAPER, 0, True)
        label(row, "NowHP"+j, 192, 16, 60, 34, "", 14, AQUA, 2, True, True)
        label(row, "Separator"+j, 254, 17, 15, 29, "/", 12, DIM, 1)
        label(row, "CapHP"+j, 272, 16, 68, 34, "", 14, PAPER, 0, True, True)
        bar = add(u.ProgressBar, "Life"+j, row, 63, 46, 265, 9, True, skew=8)
        style = bar.get_editor_property("widget_style")
        style.background_image = brush("414956", 4)
        style.fill_image = brush("FFFFFF", 4)
        bar.set_editor_property("widget_style", style)
        bar.set_fill_color_and_opacity(color(AQUA))
        bar.set_editor_property("bar_fill_style", u.ProgressBarFillStyle.SCALE)
        bar.set_editor_property("border_padding", V(0, 0))

    modal = add(u.CanvasPanel, "EditorLayer", screen, 0, 0, 0, 0, True, 1)
    modal.set_visibility(u.SlateVisibility.COLLAPSED)
    plate(modal, "Shade", 0, 0, 0, 0, "060910", 0, .74, anchor=1)
    panel = add(u.CanvasPanel, "EditorBody", modal, 0, 0, 1040, 670, False, .5)
    plate(panel, "BodyFill", 0, 0, 1040, 670, "111620", 24, .99, "515B6C")
    plate(panel, "TopMarker", 44, 40, 9, 46, ACCENT, 3, skew=12)
    label(panel, "Heading", 70, 28, 240, 72, "出战编队", 31)
    label(panel, "Subhead", 278, 47, 230, 42, "SQUAD   /   SETUP", 17, ACCENT, italic=True)
    button(panel, "Bindings", 664, 33, 162, 53, "键位设置")
    button(panel, "ClosePanel", 844, 33, 150, 53, "返回  Esc")
    plate(panel, "Divider", 46, 112, 948, 2, "30394B")
    label(panel, "Instruction", 48, 134, 930, 42, "选择槽位，再点选角色。移除后，后面的队员会依次前移。", 17, DIM)
    for i in range(4):
        j = str(i+1)
        x = 46+i*242
        button(panel, "Pick"+j, x, 195, 222, 124, "", target=True)
        plate(panel, "Selection"+j, x+10, 200, 202, 6, ACCENT, 3, var=True)
        label(panel, "Position"+j, x+19, 214, 118, 48, "0"+j, 22, ACCENT, italic=True)
        label(panel, "SlotHint"+j, x+94, 221, 108, 34, "首发" if i == 0 else "候补", 13, DIM, 2)
        label(panel, "DraftName"+j, x+19, 257, 193, 53, "", 23, PAPER, 0, True)
    button(panel, "MoveLeft", 46, 337, 139, 51, "向前移")
    button(panel, "MoveRight", 197, 337, 139, 51, "向后移")
    button(panel, "Remove", 348, 337, 139, 51, "移除")
    label(panel, "ChoiceHeading", 46, 424, 460, 47, "可用角色   /   ROSTER", 18, AQUA)
    for i in range(4):
        j = str(i+1)
        x = 46+i*242
        card = add(u.CanvasPanel, "Choice"+j, panel, x, 474, 222, 65, True)
        button(card, "Assign"+j, 0, 0, 222, 65, "")
        plate(card, "Tag"+j, 18, 19, 7, 27, [ACCENT, AQUA, "FF9968", "B9A4FF"][i], 3, skew=10)
        label(card, "Agent"+j, 40, 13, 172, 44, "", 20, PAPER, 0, True)
    plate(panel, "DividerBottom", 46, 562, 948, 2, "30394B")
    label(panel, "Notice", 46, 600, 714, 48, "", 16, PAPER, 0, True)
    button(panel, "Apply", 765, 585, 228, 62, "保存并应用", True)


def clear():
    event = u.BlueprintGraphEditor.get_graph_editor(BP.find_event_graph(bp))
    event.remove_nodes(event.list_all_nodes())
    for name in list(BP.list_graph_names(bp)):
        if str(name).startswith(("RefreshDraft", "DisplaySlot", "ReadChoices", "CloseEditor")):
            BP.remove_function_graph(bp, name)
    rows = UI.get_widgets(bp).widgets
    if rows:
        need(UI.remove_widget(bp, rows[0].widget), "旧控件树")
    BP.compile_blueprint(bp)
    W.clear()


def prepare():
    global bp
    bp = u.find_object(None, PATH+"."+NAME) or (AS.load_asset(PATH) if AS.does_asset_exist(PATH) else None)
    if bp:
        need(isinstance(u.get_default_object(bp.generated_class()), u.GGYGOSquadView), "父类不符")
    else:
        bp = UI.create_widget_blueprint(FOLDER, NAME, u.GGYGOSquadView)
    clear()
    layout()
    need(BP.compile_blueprint(bp), "布局编译")
    cdo = u.get_default_object(bp.generated_class())
    cdo.set_editor_property("is_focusable", True)
    choices = []
    for key, title in ROSTER:
        choice = u.GGYGOSquadChoice()
        need(choice.import_text('(Member="GGYGOPawnData:DA_Pawn_'+key+'",DisplayName="'+title+'")'), key)
        choices.append(choice)
    cdo.set_editor_property("choices", choices)


class Graph:
    def __init__(self, name=None, args=None):
        graph = BP.add_function_graph(bp, name) if name else BP.find_event_graph(bp)
        self.g = u.BlueprintGraphEditor.get_graph_editor(graph)
        if name:
            self.g.set_function_is_private()
            for key, kind in (args or {}).items():
                t = BP.get_object_reference_type(kind.static_class()) if kind else BP.get_basic_type_by_name("int")
                need(self.g.add_graph_input_parameter(key, t, ""), "缺少参数 " + key)
            self.start = self.g.list_all_nodes()[0]

    @staticmethod
    def put(node, x, y):
        need(node, "节点创建失败").set_node_pos(u.IntPoint(x, y))
        return node

    def event(self, name, x, y):
        return self.put(self.g.find_event_node(name) or BP.add_event_override(bp, name, u.IntPoint(x,y)), x,y)

    def click(self, name, x, y):
        old = {n.get_name() for n in self.g.list_all_nodes()}
        need(UI.bind_to_event_property(bp, "OnClicked", name, u.Button, False), "按钮绑定 " + name)
        node, = [n for n in self.g.list_all_nodes() if n.get_name() not in old]
        return self.put(node, x, y)

    def widget(self, name, x, y):
        return (self.put(self.g.add_get_member_variable_node(name, ""), x, y), name)

    def pin(self, node, name, value):
        dst = need(node.find_input_pin(name), "缺少输入 "+name)
        if isinstance(value, tuple):
            src, key = value
            need(need(src.find_output_pin(key), "缺少输出 "+key).try_create_connection(dst), key+" -> "+name)
        else:
            need(dst.set_pin_value(str(value)), name+"="+str(value))

    def call(graph, path, x, y, prev=None, **pins):
        if path.startswith("@"):
            path = bp.generated_class().get_path_name() + "." + path[1:]
        elif "." not in path:
            path = ROOT + path
        else:
            path = "/Script/" + path
        n = graph.put(graph.g.add_call_function_node(path), x, y)
        if prev:
            pins["execute"] = prev if isinstance(prev, tuple) else (prev,"then")
        for k,v in pins.items():
            graph.pin(n,k,v)
        return n

    def branch(self, prev, test, x, y):
        n = self.put(self.g.add_branch_node(), x,y)
        self.pin(n, "execute", (prev,"then"))
        self.pin(n, "Condition", test)
        return n

    def set(self, prev, target, prop, value, x, y):
        methods = {"show":("Widget.SetVisibility","InVisibility"), "text":("TextBlock.SetText","InText"),
                   "alpha":("Widget.SetRenderOpacity","InOpacity"), "bar":("ProgressBar.SetPercent","InPercent"),
                   "enable":("Widget.SetIsEnabled","bInIsEnabled")}
        fn, pin = methods[prop]
        widget = target if isinstance(target, tuple) else self.widget(target, x-45,y-88)
        return self.call("UMG."+fn,x,y,prev,**{"self":widget,pin:value})

    def opacity(self, test, x, y):
        return self.call("Engine.KismetMathLibrary.SelectFloat",x,y,A=1,B=0,bPickA=test), "ReturnValue"

    def number(self, source, x, y):
        return self.call("Engine.KismetTextLibrary.Conv_DoubleToText",x,y,Value=source,
                         bUseGrouping=False, MaximumFractionalDigits=0), "ReturnValue"


def functions():
    g = Graph("DisplaySlot", dict(Position=None, Row=u.CanvasPanel, PilotLabel=u.CanvasPanel,
                                  NameLabel=u.TextBlock, KeyCap=u.TextBlock, HPLabel=u.TextBlock,
                                  LimitLabel=u.TextBlock, Gauge=u.ProgressBar))
    e = g.start
    data = g.call("ReadSlot",320,410,Index=(e,"Position"))
    valid = g.branch(e,(data,"ReturnValue"),690,0)
    g.set((valid,"else"), (e,"Row"),"show","Collapsed",1000,340)
    step = g.set(valid,(e,"Row"),"show","HitTestInvisible",1000,0)
    for x, param, key in [(1310,"NameLabel","MemberName"),(1620,"KeyCap","KeyLabel")]:
        step = g.set(step,(e,param),"text",(data,key),x,0)
    step = g.set(step,(e,"HPLabel"),"text",g.number((data,"Health"),1770,460),2010,0)
    step = g.set(step,(e,"LimitLabel"),"text",g.number((data,"MaxHealth"),2260,460),2530,0)
    step = g.set(step,(e,"Gauge"),"bar",(data,"Fraction"),2850,0)
    active = g.branch(step,(data,"Active"),3210,0)
    g.set(active,(e,"PilotLabel"),"show","HitTestInvisible",3550,0)
    g.set((active,"else"),(e,"PilotLabel"),"show","Collapsed",3550,320)

    g = Graph("RefreshDraft")
    step = g.start
    for i in range(4):
        j, x = str(i+1), 445+i*821
        data = g.call("ReadDraft",x-272,345,Index=i)
        step = g.set(step, "DraftName"+j,"text",(data,"MemberName"),x,0)
        step = g.set(step, "Selection"+j,"alpha",g.opacity((data,"ReturnValue"),x+92,370),x+390,0)
    can = g.call("CanEditDraft",3600,330)
    step = g.set(step,"Apply","enable",(can,"ReturnValue"),3910,0)
    valid = g.branch(step,(can,"ReturnValue"),4270,0)
    g.set(valid,"Notice","text","保存后立即生效。保留队员的生命值和冷却。",4630,0)
    g.set((valid,"else"),"Notice","text","仅主机的首位本地玩家可保存，请检查编队存档。",4630,445)

    g = Graph("ReadChoices")
    step = g.start
    for i in range(4):
        x,j = 352+i*1110, str(i+1)
        item = g.call("ReadChoice",x-188,423,Index=i)
        step = g.set(step,"Agent"+j,"text",(item,"MemberName"),x,0)
        step = g.set(step,"Choice"+j,"alpha",g.opacity((item,"ReturnValue"),x+143,425),x+394,0)
        step = g.set(step,"Choice"+j,"enable",(item,"ReturnValue"),x+742,0)

    g = Graph("CloseEditor")
    step = g.set(g.start,"EditorLayer","show","Collapsed",346,0)
    step = g.set(step,"RosterHUD","show","HitTestInvisible",714,0)
    g.call("EndDraft",1080,0,step)
    need(BP.compile_blueprint(bp), "编译刷新函数")


def events():
    g = Graph()
    step = g.event("OnSquadChanged",0,0)
    key = g.call("GetEditorKey",100,258)
    step = g.set(step,"OpenKey","text",(key,"ReturnValue"),395,0)
    for i in range(4):
        x,j = 1150+i*815,str(i+1)
        pins = {key:g.widget(name+j,x-352,-125+k*90) for k,(key,name) in enumerate([
            ("Row","HudRow"),("PilotLabel","Pilot"),("NameLabel","Member"),("KeyCap","SlotKey"),
            ("HPLabel","NowHP"),("LimitLabel","CapHP"),("Gauge","Life")])}
        step = g.call("@DisplaySlot",x,0,step,Position=i,**pins)
    step = g.event("OnEditRequested",0,900)
    step = g.call("BeginDraft",340,900,step)
    step = g.branch(step,(step,"ReturnValue"),728,900)
    step = g.call("@ReadChoices",1100,900,step)
    step = g.call("@RefreshDraft",1490,900,step)
    step = g.set(step,"RosterHUD","show","Collapsed",1900,900)
    g.set(step,"EditorLayer","show","SelfHitTestInvisible",2320,900)
    for i in range(4):
        for x, btn, fn, pin in [(0,"Pick","SelectSlot","Index"),(1400,"Assign","PlaceMember","ChoiceIndex")]:
            y = 1400+i*360
            step = g.click(btn+str(i+1),x,y)
            step = g.call(fn,x+401,y,step,**{pin:i})
            g.call("@RefreshDraft",x+793,y,step)
    for i, (btn, direction) in enumerate([("MoveLeft",-1),("MoveRight",1),("Remove",0)]):
        y = 1400+i*360
        step = g.click(btn,2800,y)
        step = g.call("MoveMember",3190,y,step,Direction=direction) if direction else g.call("RemoveMember",3190,y,step)
        g.call("@RefreshDraft",3580,y,step)
    step = g.click("Apply",0,3080)
    step = g.call("SaveDraft",400,3080,step)
    step = g.branch(step,(step,"ReturnValue"),790,3080)
    g.set(step,"Notice","text","已保存并应用。返回游戏即可切换队员。",1190,3080)
    g.set((step,"else"),"Notice","text","未应用。请保留可出战角色，待动作和冷却结束后重试。",1190,3520)
    for i, event in enumerate(["ClosePanel","OnCancelRequested","Bindings"]):
        y = 3020+i*385
        step = g.event(event,2440,y) if i == 1 else g.click(event,2440,y)
        step = g.call("@CloseEditor",2840,y,step)
        if i == 2:
            g.call("OpenInputSettings",3220,y,step)
    need(BP.compile_blueprint(bp), "编译编队事件图")


def inputs():
    context = need(AS.load_asset(IMC), IMC)
    action_list = []
    for key, suffix, title in [("One","1","切换至 1 号位"), ("Two","2","切换至 2 号位"),
                                ("Three","3","切换至 3 号位"), ("Four","4","切换至 4 号位"),
                                ("Tab","Menu","打开编队")]:
        path = "/Game/Input/Actions/IA_Squad" + suffix
        action = AS.load_asset(path) if AS.does_asset_exist(path) else AS.duplicate_asset(SOURCE, path)
        need(action, path)
        setting = action.get_editor_property("player_mappable_key_settings")
        need(setting and setting.get_outer() == action, "改键对象归属错误")
        setting.set_editor_property("name", "SquadSlot"+suffix if suffix != "Menu" else "SquadMenu")
        setting.set_editor_property("display_name", title)
        setting.set_editor_property("display_category", "队伍")
        action_list.append(action)
        found = [m.key.export_text() for m in context.default_key_mappings.mappings if m.action == action]
        if found:
            need(found == [key], "已有不同映射 " + path)
        else:
            value = u.Key()
            need(value.import_text(key), key)
            need(all(m.key.export_text() != key for m in context.default_key_mappings.mappings), key + " 冲突")
            context.map_key(action, value)
    controller = need(AS.load_asset(PC), PC)
    cdo = u.get_default_object(controller.generated_class())
    need(cdo.get_editor_property("squad_switch_input_mapping") == context, "生产 IMC 不匹配")
    need(context in cdo.get_editor_property("player_mappable_input_mappings"), "尚未注册编队改键")
    cdo.set_editor_property("switch_to_slot_actions", action_list[:4])
    cdo.set_editor_property("open_squad_action", action_list[4])
    cdo.set_editor_property("squad_view_class", bp.generated_class())
    need(BP.compile_blueprint(controller), "控制器编译失败")
    cdo = u.get_default_object(controller.generated_class())
    need(list(cdo.get_editor_property("switch_to_slot_actions")) == action_list[:4], "槽位顺序不符")
    return [*action_list, context, bp, controller]


def main():
    prepare()
    functions()
    events()
    cdo = u.get_default_object(bp.generated_class())
    need(cdo.get_editor_property("is_focusable"), "编队页无法获取焦点")
    need(len(cdo.get_editor_property("choices")) == 4, "角色目录未保存")
    for asset in inputs():
        need(AS.save_loaded_asset(asset, False), asset.get_name()+" 保存失败")


if __name__ == "__main__":
    main()
