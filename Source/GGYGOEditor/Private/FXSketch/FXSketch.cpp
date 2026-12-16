/** @file FXSketch.cpp @brief 三维特效草绘工具、可涂写的 UV 展开图和草稿读写。 */
#include "FXSketch.h"
#include "SketchViewport.h"

#include "Framework/Application/SlateApplication.h"
#include "Framework/Docking/TabManager.h"
#include "HAL/FileManager.h"
#include "Rendering/DrawElements.h"
#include "Widgets/Docking/SDockTab.h"
#include "Widgets/Input/SButton.h"
#include "Widgets/Input/SEditableTextBox.h"
#include "Widgets/Input/SCheckBox.h"
#include "Widgets/Input/SSearchableComboBox.h"
#include "Widgets/Input/SSlider.h"
#include "Widgets/Input/SSpinBox.h"
#include "Widgets/Input/SNumericEntryBox.h"
#include "Widgets/Layout/SBox.h"
#include "Widgets/Layout/SScrollBox.h"
#include "Widgets/Text/STextBlock.h"
#include "WorkspaceMenuStructure.h"
#include "WorkspaceMenuStructureModule.h"

namespace GGYGO::FXSketch
{
static const FName TabName(TEXT("GGYGO.FXSketch"));

class SMask final : public SLeafWidget
{
public:
	SLATE_BEGIN_ARGS(SMask) {}
	SLATE_END_ARGS()
	void Construct(const FArguments&, TSharedRef<FSketchClient> InClient) { C = InClient; }
	virtual FVector2D ComputeDesiredSize(float) const override { return FVector2D(256,96); }

	virtual int32 OnPaint(const FPaintArgs&, const FGeometry& G, const FSlateRect&, FSlateWindowElementList& Out,
		int32 Layer, const FWidgetStyle&, bool) const override
	{
		if (!C->Sheet().HasArea()) {return Layer;}
		const auto& Mask = C->Sheet().Active().Mask;
		if (Mask.IsEmpty())
		{
			return Layer;
		}
		const FVector2f Step = FVector2f(G.GetLocalSize()) / FVector2f(Columns,Rows);
		for (int32 Y=0; Y<Rows; ++Y)
		{
			for (int32 X=0; X<Columns;)
			{
				const uint8 Value = Mask[Y*Columns + X];
				int32 End = X+1;
				while (End<Columns && Mask[Y*Columns+End]==Value)
				{
					++End;
				}
				const float V = Value/255.f;
				FSlateDrawElement::MakeBox(Out,Layer,
					G.ToPaintGeometry(Step*FVector2f(End-X,1),FSlateLayoutTransform(Step*FVector2f(X,Y))),
					FCoreStyle::Get().GetBrush("WhiteBrush"),ESlateDrawEffect::None,FLinearColor(V,V,V));
				X = End;
			}
		}
		return Layer;
	}

	virtual FReply OnMouseButtonDown(const FGeometry& G, const FPointerEvent& E) override
	{
		if (!C->Sheet().HasArea() || C->MaxFrame <= 0 || (E.GetEffectingButton()!=EKeys::LeftMouseButton && E.GetEffectingButton()!=EKeys::RightMouseButton))
		{
			return FReply::Unhandled();
		}
		C->Sheet().Remember();
		C->bTexture = true;
		C->bRecording = C->bOutline = C->bTimed = C->bPlaying = false;
		C->Status.Reset();
		Ink = E.GetEffectingButton()==EKeys::LeftMouseButton ? 0 : 255;
		Paint(G,E,true);
		return FReply::Handled().CaptureMouse(SharedThis(this));
	}
	virtual FReply OnMouseMove(const FGeometry& G, const FPointerEvent& E) override
	{
		if (HasMouseCapture())
		{
			Paint(G,E,false);
		}
		return FReply::Handled();
	}
	virtual FReply OnMouseButtonUp(const FGeometry&, const FPointerEvent&) override
	{
		return FReply::Handled().ReleaseMouseCapture();
	}
private:
	void Paint(const FGeometry& G, const FPointerEvent& E, bool bFirst)
	{
		FVector2D At = FVector2D(G.AbsoluteToLocal(E.GetScreenSpacePosition())) / FVector2D(G.GetLocalSize()) * FVector2D(Columns,Rows);
		At.X = FMath::Clamp(At.X,0.,double(Columns-1));
		At.Y = FMath::Clamp(At.Y,0.,double(Rows-1));
		if (bFirst)
		{
			Previous = At;
		}
		const int32 Steps = FMath::Max(1,FMath::CeilToInt((At-Previous).Size()));
		for (int32 I=1; I<=Steps; ++I)
		{
			const FVector2D P = FMath::Lerp(Previous,At,double(I)/Steps);
			for (int32 Y=-1; Y<=1; ++Y)
			{
				for (int32 X=-1; X<=1; ++X)
				{
					const int32 Row = FMath::Clamp(FMath::RoundToInt(P.Y)+Y,0,Rows-1);
					const int32 Col = FMath::Clamp(FMath::RoundToInt(P.X)+X,0,Columns-1);
					C->Sheet().Active().Mask[Row*Columns+Col] = Ink;
				}
			}
		}
		Previous = At;
		C->Invalidate();
		Invalidate(EInvalidateWidgetReason::Paint);
	}
	TSharedPtr<FSketchClient> C;
	FVector2D Previous;
	uint8 Ink = 0;
};

static FString Directory()
{
	return FPaths::ConvertRelativePathToFull(FPaths::ProjectSavedDir() / TEXT("FXSketch"));
}

static void Save(FSketchClient& C)
{
	FString File;
	if (C.Placing) { C.SetStatus(TEXT("请先完成或取消正在划的区域")); return; }
	for (const auto& A:C.Sheet().Areas)
	{
		if (!A.IsValid()) { C.SetStatus(A.Name+TEXT(" 的轮廓或宽度无效，未保存")); return; }
	}
	C.SetStatus(C.Sheet().Save(Directory(), File)
		? TEXT("已存到 Saved/FXSketch/") + FPaths::GetCleanFilename(File)
		: FString(TEXT("未保存，请检查轮廓、宽度和目录权限")));
}

static void ReadLatest(FSketchClient& C)
{
	TArray<FString> Names;
	if (C.Placing) {C.SetStatus(TEXT("请先完成或取消正在划的区域"));return;}
	const FString Prefix=C.Sheet().FilePrefix+TEXT("_");
	IFileManager::Get().FindFiles(Names, *(Directory() / (Prefix+TEXT("*.json"))),true,false);
	Names.RemoveAll([&](const FString& Name){return !FPaths::GetBaseFilename(Name).RightChop(Prefix.Len()).IsNumeric();});
	Names.Sort();
	if (Names.IsEmpty() || !C.Sheet().Load(Directory() / Names.Last(),C.MaxFrame))
	{
		C.SetStatus(TEXT("没有可用的同动作草稿，已保留当前内容"));
		return;
	}
	C.bPlaying = C.bTimed = C.bOutline = false;
	C.bTexture = C.bHandles = true;
	C.Select(C.Sheet().Selected);
	C.Seek(C.Sheet().Frame);
	C.SetStatus(TEXT("已读取 ") + Names.Last());
}

static FText Message(const FSketchClient& C)
{
	if (!C.Status.IsEmpty() || C.MaxFrame<=0) { return FText::FromString(C.Status); }
	if (!C.Sheet().HasArea()) {return FText::FromString(TEXT("空白草图，选择新建轨迹或画区域"));}
	const FArea& D=C.Sheet().Active();
	if (D.IsTrail())
	{
		return FText::FromString(FString::Printf(TEXT("%s   ·   %d 点   ·   %s"),*D.Name,D.Keys.Num(),
			D.bSmooth?TEXT("平滑"):TEXT("折线")));
	}
	if (!D.IsValid()) {return FText::FromString(TEXT("请检查名称、点位与带宽，宽度应小于半径"));}
	FBand Band;
	const FString Detail = D.IsBand() && Band.Fit(D,D.Shape==EArea::Ring) ?
		FString::Printf(TEXT("半径 %.0f cm   圆心角 %.0f°"),Band.Radius,FMath::RadiansToDegrees(Band.Angle)) :
		FString::Printf(TEXT("高度 %.0f cm"),D.Height);
	return FText::FromString(D.Name + TEXT("   ·   ") + Detail);
}

static void Mark(FSketchClient& C, float FDraft::* Field)
{
	FSheet& S = C.Sheet();
	FArea Next = S.Active();
	Next.*Field = S.Frame;
	if (!((Next.IsTrail() ? Next.Start<=Next.Finish : Next.Start<Next.Finish) && Next.Finish<Next.Fade))
	{
		C.SetStatus(TEXT("时间顺序应为起光 < 到位 < 消失。整体后移时先定消失帧。"));
		return;
	}
	S.Remember();
	S.Active() = MoveTemp(Next);
	C.SetStatus(TEXT("已更新时点，点慢放查看"));
}

static TSharedRef<SDockTab> Spawn(const FSpawnTabArgs&)
{
	auto V = SNew(SSketchViewport);
	auto C = V->Sketch.ToSharedRef();
	if (C->MaxFrame<=0)
	{
		return SNew(SDockTab).TabRole(ETabRole::NomadTab)[SNew(STextBlock).Text(FText::FromString(C->Status))];
	}
	auto Picker=SNew(SSearchableComboBox)
		.OptionsSource(&C->Actions)
		.InitiallySelectedItem(C->Actions[C->Current])
		.bAlwaysSelectItem(true)
		.ContentPadding(FMargin(8,6))
		.OnGenerateWidget_Lambda([](TSharedPtr<FString> Name){
			return SNew(STextBlock).Text(FText::FromString(*Name));})
		.OnSelectionChanged_Lambda([C](TSharedPtr<FString> Name,ESelectInfo::Type Type){
			if (Type!=ESelectInfo::OnNavigation && Name)
			{
				const int32 Index=C->Actions.IndexOfByKey(Name);
				if (Index!=C->Current) {C->Open(Index);}
			}
		})
		[SNew(STextBlock).Text_Lambda([C](){return FText::FromString(*C->Actions[C->Current]);})
			.ToolTipText_Lambda([C](){return FText::FromString(C->Sheet().Sequence);})];
	auto Coordinates=SNew(SHorizontalBox);
	C->CoordinateRow=Coordinates;
	for (int32 Axis=0;Axis<3;++Axis)
	{
		Coordinates->AddSlot().AutoWidth().Padding(3,0).VAlign(VAlign_Center)
		[SNew(STextBlock).Text(FText::FromString(FString::Chr(TEXT("XYZ")[Axis])))
			.ColorAndOpacity(FSketchClient::AxisColor(Axis)).Font(FCoreStyle::GetDefaultFontStyle("Bold",10))];
		Coordinates->AddSlot().FillWidth(1).Padding(1,0)
		[SNew(SNumericEntryBox<double>).Tag(FName(*FString::Printf(TEXT("SketchCoordinate%d"),Axis)))
			.AllowSpin(false).MaxFractionalDigits(3).UndeterminedString(FText::FromString(TEXT("—")))
			.IsEnabled_Lambda([C,Axis](){
				FVector Point;
				return C->SelectedPosition(Point) && (C->SelectedHandle!=-2 || Axis==2);
			})
			.Value_Lambda([C,Axis]()->TOptional<double>{
				FVector Point;
				if (!C->SelectedPosition(Point)) {return {};}
				return Point[Axis];
			})
			.OnValueCommitted_Lambda([C,Axis](double Value,ETextCommit::Type Commit){
				if (Commit!=ETextCommit::OnCleared) {C->MoveOnAxis(Axis,Value,true);}
				// 数字框默认回车后继续持有文本，切换帧点前让它回到读取选中坐标的状态。
				if (Commit==ETextCommit::OnEnter) {C->CommitCoordinates();}
			})];
	}
	auto Sidebar = SNew(SVerticalBox);
	auto Target=Sidebar;
	auto Row = [&Target](TSharedRef<SWidget> Widget, float Gap=3.f)
	{
		Target->AddSlot().AutoHeight().Padding(0,Gap)[Widget];
	};
	auto Note = [&Row](const TCHAR* Text, bool bHeading=false)
	{
		Row(SNew(STextBlock).Text(FText::FromString(Text)).AutoWrapText(true)
			.Font(FCoreStyle::GetDefaultFontStyle(bHeading ? "Bold" : "Regular",bHeading ? 11 : 9))
			.ColorAndOpacity(bHeading ? FLinearColor(.23f,.8f,1) : FLinearColor(.69f,.76f,.82f)), bHeading ? 6 : 2);
	};
	auto Buttons = [&Row,C](std::initializer_list<TPair<const TCHAR*, TFunction<void(FSketchClient&)>>> List)
	{
		auto H = SNew(SHorizontalBox);
		for (auto& Item : List)
		{
			H->AddSlot().FillWidth(1).Padding(1,0)
			[SNew(SButton).ContentPadding(FMargin(3,3)).HAlign(HAlign_Center).Text(FText::FromString(Item.Key))
				.OnClicked_Lambda([C,Action=Item.Value](){ Action(C.Get()); return FReply::Handled(); })];
		}
		Row(H);
	};
	auto Slider = [&Row,C](const TCHAR* Label, float FDraft::* Field, float Limit)
	{
		Row(SNew(SHorizontalBox)
			+SHorizontalBox::Slot().AutoWidth().VAlign(VAlign_Center)
			[SNew(SBox).WidthOverride(100)[SNew(STextBlock).Text_Lambda([C,Label,Field](){
				return FText::FromString(FString::Printf(TEXT("%s  %.0f"),Label,C->Sheet().HasArea()?C->Sheet().Active().*Field:0.f));})]]
			+SHorizontalBox::Slot()
			[SNew(SSlider).MinValue(1).MaxValue(Limit).StepSize(1)
				.Value_Lambda([C,Field](){return C->Sheet().HasArea()?C->Sheet().Active().*Field:1.f;})
				.OnMouseCaptureBegin_Lambda([C](){C->Sheet().Remember(); C->Status.Reset();})
				.OnValueChanged_Lambda([C,Field](float Value){C->Sheet().Active().*Field = FMath::RoundToFloat(Value); C->Invalidate();})]);
	};

	Note(TEXT("区域    选择后可改名、标用途"),true);
	auto Tree=SNew(SVerticalBox);
	C->List=Tree;
	C->RefreshList();
	Row(SNew(SBox).MaxDesiredHeight(150)[SNew(SScrollBox)+SScrollBox::Slot()[Tree]]);
	auto Selection=SNew(SVerticalBox).Visibility_Lambda([C](){return C->Sheet().HasArea()?EVisibility::Visible:EVisibility::Collapsed;});
	Row(Selection); Target=Selection;
	auto Field=[&](const TCHAR* Hint,FString FArea::* Member)
	{
		Row(SNew(SEditableTextBox).HintText(FText::FromString(Hint))
			.Text_Lambda([C,Member](){return C->Sheet().HasArea()?FText::FromString(C->Sheet().Active().*Member):FText::GetEmpty();})
			.OnTextCommitted_Lambda([C,Member](const FText& Text,ETextCommit::Type){
				auto& S=C->Sheet();
				if (!S.HasArea()) {return;}
				const FString Value=Text.ToString().TrimStartAndEnd();
				if (Member==&FArea::Name && Value.IsEmpty()) {C->SetStatus(TEXT("区域需要名称"));return;}
				if (S.Active().*Member!=Value)
				{
					S.Remember(); S.Active().*Member=Value; C->Status.Reset(); C->RefreshList();
				}
			}));
	};
	Field(TEXT("区域名称"),&FArea::Name);
	Field(TEXT("用途，例如中心白亮，外层蓝焰向上散"),&FArea::Purpose);
	Buttons({{TEXT("显示 / 隐藏"),[](auto& A){auto& S=A.Sheet(); S.Remember();
			const bool Show=!S.IsShown(S.Selected);
			S.Active().bVisible=Show;
			if (Show) {for (int32 I=S.Active().Parent; I>=0; I=S.Areas[I].Parent) {S.Areas[I].bVisible=true;}}
			A.Select(S.Selected);}},
		{TEXT("仅删此区"),[](auto& A){A.RemoveSelected(true);}},
		{TEXT("删除整组"),[](auto& A){A.RemoveSelected(false);}}});
	Row(SNew(SCheckBox).IsChecked_Lambda([C](){return C->bChild?ECheckBoxState::Checked:ECheckBoxState::Unchecked;})
		.OnCheckStateChanged_Lambda([C](ECheckBoxState State){C->bChild=State==ECheckBoxState::Checked; C->CancelArea();})
		[SNew(STextBlock).Text(FText::FromString(TEXT("画为选中区域的子区域（取消则独立）")))]);
	Target=Sidebar;
	Buttons({{TEXT("新建逐帧轨迹"),[](auto& A){A.NewTrail();}}});
	Buttons({{TEXT("多边形"),[](auto& A){A.BeginArea(EArea::Polygon);}},
		{TEXT("圆柱"),[](auto& A){A.BeginArea(EArea::Column);}}, {TEXT("方框"),[](auto& A){A.BeginArea(EArea::Box);}}});
	Buttons({{TEXT("画环带"),[](auto& A){A.BeginArea(EArea::Ring);}}, {TEXT("画弧线"),[](auto& A){A.BeginArea(EArea::Arc);}}});
	auto PlacingBox=SNew(SVerticalBox).Visibility_Lambda([C](){return C->Placing?EVisibility::Visible:EVisibility::Collapsed;});
	Row(PlacingBox); Target=PlacingBox;
	Buttons({{TEXT("退一点"),[](auto& A){if (!A.Pending.IsEmpty()){A.Pending.Pop();}}},
		{TEXT("完成"),[](auto& A){A.FinishArea();}}, {TEXT("取消"),[](auto& A){A.CancelArea();}}});
	Target=Sidebar;
	auto Volume=SNew(SVerticalBox).Visibility_Lambda([C](){return !C->Sheet().HasArea() || C->Sheet().Active().IsBand()?EVisibility::Collapsed:EVisibility::Visible;});
	Row(Volume); Target=Volume;
	Row(SNew(SHorizontalBox)
		+SHorizontalBox::Slot().AutoWidth().VAlign(VAlign_Center)[SNew(STextBlock).Text(FText::FromString(TEXT("高度 cm   ")))]
		+SHorizontalBox::Slot()[SNew(SSpinBox<float>).MinValue(0).MaxValue(3000).Delta(1)
			.Value_Lambda([C](){return C->Sheet().HasArea()?C->Sheet().Active().Height:0.f;})
			.OnBeginSliderMovement_Lambda([C](){C->Sheet().Remember();})
			.OnValueChanged_Lambda([C](float H){C->Sheet().Active().Height=H; C->Status.Reset();})]);
	Target=Sidebar;
	Note(TEXT("点选后拖轴或两轴之间的直角。绿点移动整组。"));
	Note(TEXT("Shift + 拖动升降。黄点是剑尖。"));
	Note(TEXT("右键转视角，中键平移，滚轮缩放。结束落点后也可左拖空白处转视角。"));
	Buttons({{TEXT("斜俯"),[](auto& A){A.Focus=FVector(0,A.Sheet().bRing?92:30,48); A.Orbit(118,-44,A.Sheet().bRing?790:722);}},
		{TEXT("顶视"),[](auto& A){A.Orbit(90,-89.9f,742);}}, {TEXT("侧视"),[](auto& A){A.Orbit(180,0,680);}}});
	Buttons({{TEXT("线框"),[](auto& A){A.bOutline=true;}},
		{TEXT("纯色"),[](auto& A){A.bOutline=A.bTexture=false;}},
		{TEXT("纹理"),[](auto& A){A.bOutline=false; A.bTexture=true;}},
		{TEXT("标记"),[](auto& A){if (A.bRecording) {A.StopRecording();} A.bHandles=!A.bHandles; A.Invalidate();}}});
	auto Brush=SNew(SVerticalBox).Visibility_Lambda([C](){return C->Sheet().HasArea() && C->Sheet().Active().IsBand()?EVisibility::Visible:EVisibility::Collapsed;});
	Row(Brush);Target=Brush;
	Slider(TEXT("带宽 cm"),&FDraft::Width,200);
	Note(TEXT("亮刃与环带    画黑白遮罩"),true);
	Note(TEXT("横向沿弧走，顶边是外沿。左键擦黑，右键补白，黑色挖空，白色留光。"));
	Row(SNew(SMask,C));
	Buttons({{TEXT("全白"),[](auto& A){A.Sheet().Remember(); A.Sheet().Active().Fill(false); A.bOutline=false; A.bTexture=true; A.Status.Reset();}},
		{TEXT("火齿示例"),[](auto& A){A.Sheet().Remember(); A.Sheet().Active().Fill(true); A.bOutline=false; A.bTexture=true; A.Status.Reset();}}});
	Slider(TEXT("平铺次数"),&FDraft::Repeat,8);
	auto Timing=SNew(SVerticalBox).Visibility_Lambda([C](){return C->Sheet().HasArea()?EVisibility::Visible:EVisibility::Collapsed;});
	Target=Sidebar;
	Row(Timing);
	Target=Timing;
	Note(TEXT("区域时序    将动作停在关键帧"),true);
	Row(SNew(STextBlock).Text_Lambda([C](){
		if (!C->Sheet().HasArea()) {return FText::GetEmpty();}
		const FDraft& D = C->Sheet().Active();
		return FText::FromString(FString::Printf(TEXT("起光 %.1f      到位 %.1f      消失 %.1f"),D.Start,D.Finish,D.Fade));}));
	auto ManualTiming=SNew(SVerticalBox).Visibility_Lambda([C](){return C->EditingTrail()?EVisibility::Collapsed:EVisibility::Visible;});
	Row(ManualTiming); Target=ManualTiming;
	Buttons({{TEXT("定起光"),[](auto& A){Mark(A,&FDraft::Start);}},
		{TEXT("定展开"),[](auto& A){Mark(A,&FDraft::Finish);}}, {TEXT("定消失"),[](auto& A){Mark(A,&FDraft::Fade);}}});
	Target=Timing;
	Row(SNew(SButton).Text(FText::FromString(TEXT("轨迹按首末点展开 · 定消失帧")))
		.Visibility_Lambda([C](){return C->EditingTrail()?EVisibility::Visible:EVisibility::Collapsed;})
		.OnClicked_Lambda([C](){Mark(C.Get(),&FDraft::Fade);return FReply::Handled();}));
	auto Footer=SNew(SVerticalBox);
	Target=Footer;
	Buttons({{TEXT("完整草图"),[](auto& A){A.bRecording=A.bPlaying=A.bTimed=false; A.Status.Reset();}},
		{TEXT("随帧预览"),[](auto& A){A.bRecording=false; A.bTimed=true; A.Status.Reset();}},
		{TEXT("慢放 / 停"),[](auto& A){
			if (!A.bPlaying) { float Start,End; A.Sheet().Range(Start,End,A.MaxFrame); A.Seek(FMath::Max(0.f,Start-2)); }
			A.bRecording=false; A.bTimed=true; A.bPlaying=!A.bPlaying; A.Status.Reset();}}});
	Buttons({{TEXT("撤销"),[](auto& A){
			auto& S=A.Sheet(); if (A.Placing){ A.CancelArea(); return; } if (!S.Undo.IsEmpty()) { S.Restore(); A.Select(S.Selected); }}},
		{TEXT("读最近"),ReadLatest}, {TEXT("另存草图"),Save}});
	Note(TEXT("保存在 Saved/FXSketch，关页前请另存。"));
	Row(SNew(STextBlock).Text_Lambda([C](){return Message(C.Get());}).AutoWrapText(true).ColorAndOpacity(FLinearColor(1,.75f,.28f)));

	// 帧号和补点放在时间轴旁，切换右侧区域时仍能看见当前帧与操作模式。
	auto TrailTools=SNew(SVerticalBox).Visibility_Lambda([C](){return C->EditingTrail()?EVisibility::Visible:EVisibility::Collapsed;});
	Target=TrailTools;
	auto Keys=SNew(SVerticalBox);
	C->KeyList=Keys;
	Row(SNew(SBox).MaxDesiredHeight(84)[SNew(SScrollBox)+SScrollBox::Slot()[Keys]]);
	Row(SNew(STextBlock).Text_Lambda([C](){
		FString Line;
		if (C->bTimed || !C->bHandles) {Line=TEXT("预览中，点「继续落点」可回到编辑。");}
		else if (C->bRecording)
		{
			const float Frame=C->DrawingFrame(C->Sheet().Frame);
			const bool bExisting=C->EditingTrail() && C->Sheet().Active().KeyAt(Frame)!=INDEX_NONE;
			Line=TEXT("下一点 ")+FrameLabel(Frame)+(bExisting ? TEXT("   已有点，点空白处替换") :
				C->SelectedHandle==FSketchClient::NoHandle ? TEXT("   单击放置新点，可与旧点重叠。点下方帧号可编辑旧点。") :
				TEXT("   点空白处继续，点旧点编辑，Ctrl + 单击重叠落点。"));
		}
		else if (C->SecondKey!=FSketchClient::NoFrame) {Line=FString::Printf(TEXT("已选 %s → %s    每 %.1f 帧补一点，保留已有点。"),*FrameLabel(C->FirstKey),*FrameLabel(C->SecondKey),C->FillInterval);}
		else if (C->FirstKey!=FSketchClient::NoFrame) {Line=FrameLabel(C->FirstKey)+TEXT("   再点一个帧号选择区间，或切到空帧继续画。");}
		else {Line=TEXT("依次点两个帧号，可补中间帧。蓝色为手绘点，灰色为补帧点。Shift 拖动升降。");}
		return FText::FromString(Line);
	}).AutoWrapText(true).ColorAndOpacity(FLinearColor(.37f,.81f,1.f)));
	auto Control=SNew(SHorizontalBox);
	Control->AddSlot().AutoWidth().Padding(1,0)
	[SNew(SButton).Text_Lambda([C](){return FText::FromString(C->bRecording ? TEXT("结束落点"):TEXT("继续落点"));})
		.ButtonColorAndOpacity_Lambda([C](){return C->bRecording?FLinearColor(.05f,.44f,.65f):FLinearColor(.25f,.29f,.31f);})
		.OnClicked_Lambda([C](){
			if (C->bRecording) {C->StopRecording();}
			else
			{
				C->Select(C->Sheet().Selected);
				C->bRecording=true;
				const auto& D=C->Sheet().Active();
				float Frame=C->DrawingFrame(C->Sheet().Frame);
				// 从旧点继续时接在末尾，避免按下一次就覆盖刚校过的点。
				if (C->Step>0 && D.KeyAt(Frame)!=INDEX_NONE && D.Keys.Last().Frame<C->DrawingFrame(C->MaxFrame))
				{
					Frame=C->DrawingFrame(D.Keys.Last().Frame+C->Step);
				}
				C->Seek(Frame);
			}
			return FReply::Handled();
		})];
	Control->AddSlot().AutoWidth().Padding(8,0,4,0).VAlign(VAlign_Center)[SNew(STextBlock).Text(FText::FromString(TEXT("落点步长")))];
	Control->AddSlot().AutoWidth()[SNew(SBox).WidthOverride(58)
		[SNew(SSpinBox<float>).Tag(TEXT("SketchStep")).MinValue(0).MaxValue(120).Delta(.1f).MaxFractionalDigits(1)
			.Value_Lambda([C](){return C->Step;})
			.ToolTipText(FText::FromString(TEXT("每落一点自动前进的帧数，0 表示停在当前帧")))
			.OnValueChanged_Lambda([C](float Step){C->Step=SnapFrame(Step);})]];
	Control->AddSlot().AutoWidth().Padding(4,0).VAlign(VAlign_Center)[SNew(STextBlock).Text(FText::FromString(TEXT("帧")))];
	Control->AddSlot().FillWidth(1).Padding(2,0)
	[SNew(SButton).HAlign(HAlign_Center).Text_Lambda([C](){
		return FText::FromString(C->EditingTrail() && C->Sheet().Active().bSmooth?TEXT("恢复折线"):TEXT("平滑全部"));})
		.OnClicked_Lambda([C](){C->Smooth();return FReply::Handled();})];
	Control->AddSlot().AutoWidth().Padding(8,0,4,0).VAlign(VAlign_Center)[SNew(STextBlock).Text(FText::FromString(TEXT("补帧间隔")))];
	Control->AddSlot().AutoWidth()[SNew(SBox).WidthOverride(58)
		[SNew(SSpinBox<float>).Tag(TEXT("SketchInterval")).MinValue(.1f).MaxValue(120.f).Delta(.1f).MaxFractionalDigits(1)
			.ToolTipText(FText::FromString(TEXT("从选区较早的点开始，按此间隔插入缺少的点，单位为帧")))
			.Value_Lambda([C](){return C->FillInterval;})
			.OnValueChanged_Lambda([C](float Interval){C->FillInterval=FMath::Max(.1f,SnapFrame(Interval));})]];
	Control->AddSlot().AutoWidth().VAlign(VAlign_Center).Padding(4,0)[SNew(STextBlock).Text(FText::FromString(TEXT("帧")))];
	Control->AddSlot().FillWidth(1).Padding(2,0)
	[SNew(SButton).HAlign(HAlign_Center).Text(FText::FromString(TEXT("补中间帧")))
		.OnClicked_Lambda([C](){C->FillKeys();return FReply::Handled();})];
	Control->AddSlot().FillWidth(1).Padding(2,0)
	[SNew(SButton).HAlign(HAlign_Center).Text(FText::FromString(TEXT("删除此帧")))
		.OnClicked_Lambda([C](){C->DeleteKey();return FReply::Handled();})];
	Row(Control);
	auto Timeline = SNew(SHorizontalBox);
	auto Step = [Timeline,C](const TCHAR* Text,float Amount){
		Timeline->AddSlot().AutoWidth().Padding(2,0)
		[SNew(SButton).Text(FText::FromString(Text)).OnClicked_Lambda([C,Amount](){
			C->Scrub(C->Sheet().Frame+Amount); return FReply::Handled();})];
	};
	Step(TEXT("-4"),-4); Step(TEXT("-1"),-1); Step(TEXT("-0.2"),-.2f); Step(TEXT("-0.1"),-.1f);
	Timeline->AddSlot().FillWidth(1).Padding(6,0)
	[SNew(SSlider).Value_Lambda([C](){return C->Sheet().Frame/FMath::Max(1.f,C->MaxFrame);})
		.OnValueChanged_Lambda([C](float U){C->Scrub(U*C->MaxFrame);})];
	Step(TEXT("+0.1"),.1f); Step(TEXT("+0.2"),.2f); Step(TEXT("+1"),1); Step(TEXT("+4"),4);
	Timeline->AddSlot().AutoWidth().VAlign(VAlign_Center).Padding(6,0)
	[SNew(SSpinBox<float>).Tag(TEXT("SketchFrame")).MinValue(0).Delta(.1f).MaxFractionalDigits(1)
		.MaxValue_Lambda([C](){return TOptional<float>(C->MaxFrame);})
		.Value_Lambda([C](){return C->Sheet().Frame;})
		.OnValueChanged_Lambda([C](float F){C->Scrub(F);})];
	Timeline->AddSlot().AutoWidth().VAlign(VAlign_Center)[SNew(STextBlock).Text(FText::FromString(TEXT("帧  /  60 Hz")))];

	return SNew(SDockTab).TabRole(ETabRole::NomadTab)
		[SNew(SHorizontalBox)
			+SHorizontalBox::Slot().FillWidth(1)
			[SNew(SVerticalBox)
				+SVerticalBox::Slot().FillHeight(1)[V]
				+SVerticalBox::Slot().AutoHeight().Padding(8,2)[TrailTools]
				+SVerticalBox::Slot().AutoHeight().Padding(8,9)[Timeline]]
			+SHorizontalBox::Slot().AutoWidth().Padding(10,5)
			[SNew(SBox).WidthOverride(332)
				[SNew(SVerticalBox)
					+SVerticalBox::Slot().AutoHeight().Padding(0,4)
					[SNew(STextBlock).Text_Lambda([C](){return FText::FromString(FString::Printf(TEXT("选择动作    ·    %d 个动画，可搜索"),C->Actions.Num()));})
						.Font(FCoreStyle::GetDefaultFontStyle("Bold",11)).ColorAndOpacity(FLinearColor(.23f,.8f,1))]
					+SVerticalBox::Slot().AutoHeight()[Picker]
					+SVerticalBox::Slot().AutoHeight().Padding(0,6,0,3)
					[SNew(STextBlock).Text_Lambda([C](){
						FVector Point;
						if (!C->SelectedPosition(Point)) {return FText::FromString(TEXT("单击点选，拖 UE 移动手柄或输入坐标  ·  cm"));}
						const auto& D=C->Sheet().Active();
						if (C->SelectedHandle==-2) {return FText::FromString(TEXT("顶点高度  ·  仅 Z 轴  ·  cm"));}
						if (C->SelectedHandle==-1) {return FText::FromString(TEXT("整组位置  ·  cm"));}
						if (D.IsTrail()) {return FText::FromString(TEXT("选中 ")+FrameLabel(D.Keys[C->SelectedHandle].Frame)+TEXT("  ·  轨迹点坐标  ·  cm"));}
						return FText::FromString(D.Shape==EArea::Arc?TEXT("弧线点坐标  ·  cm"):TEXT("底面点坐标  ·  Z 抬升整组  ·  cm"));
					}).ColorAndOpacity(FLinearColor(.69f,.76f,.82f))]
					+SVerticalBox::Slot().AutoHeight().Padding(0,0,0,4)[Coordinates]
					+SVerticalBox::Slot().FillHeight(1)[SNew(SScrollBox)+SScrollBox::Slot()[Sidebar]]+SVerticalBox::Slot().AutoHeight()[Footer]]]];
}

void RegisterTab()
{
	FTabManager::RegisterDefaultTabWindowSize(TabName,FVector2D(1190,812));
	FGlobalTabmanager::Get()->RegisterNomadTabSpawner(TabName,FOnSpawnTab::CreateStatic(&Spawn))
		.SetDisplayName(FText::FromString(TEXT("3D 特效草绘")))
		.SetGroup(WorkspaceMenu::GetMenuStructure().GetToolsCategory())
		.SetIcon(FSlateIcon(FAppStyle::GetAppStyleSetName(), "ClassIcon.ParticleSystem"));
}

void UnregisterTab()
{
	if (FSlateApplication::IsInitialized())
	{
		FTabManager::UnregisterDefaultTabWindowSize(TabName);
		FGlobalTabmanager::Get()->UnregisterNomadTabSpawner(TabName);
	}
}
}
