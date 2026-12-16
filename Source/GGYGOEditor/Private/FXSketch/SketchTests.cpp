/** @file SketchTests.cpp @brief 校验草图几何、读写和编辑器页签的真实动画预览。 */
#include "SketchViewport.h"

#if WITH_DEV_AUTOMATION_TESTS
#include "Framework/Application/SlateApplication.h"
#include "Layout/WidgetPath.h"
#include "HAL/FileManager.h"
#include "Framework/Docking/TabManager.h"
#include "ImageUtils.h"
#include "Misc/AutomationTest.h"
#include "Misc/FileHelper.h"
#include "Settings/LevelEditorViewportSettings.h"
#include "UnrealWidget.h"
#include "Widgets/Docking/SDockTab.h"
#include "Widgets/Input/SSearchableComboBox.h"
#include "Widgets/Input/SButton.h"
#include "Widgets/Input/SEditableText.h"
#include "Widgets/Text/STextBlock.h"

namespace GGYGO::FXSketch
{
IMPLEMENT_SIMPLE_AUTOMATION_TEST(FSketchModelTest,"GGYGO.Editor.FXSketch.Geometry",
	EAutomationTestFlags::EditorContext | EAutomationTestFlags::EngineFilter)

bool FSketchModelTest::RunTest(const FString&)
{
	FSheet S;
	if (!TestTrue(TEXT("加载弧线预设"), S.Configure(false)))
	{
		return false;
	}
	FBand Band;
	S.Active().Points[0] = FVector(120,0,70);
	S.Active().Points[1] = FVector(-120,0,70);
	S.Active().Points[2] = FVector(0,-120,70);
	TestTrue(TEXT("顺序经过弧顶的大弧"),Band.Fit(S.Active(),false) && FMath::IsNearlyEqual(Band.Angle,1.5*UE_DOUBLE_PI,1.e-5));
	TestTrue(TEXT("起终点"),Band.Position(0,0).Equals(S.Active().Points[0],.001) && Band.Position(1,0).Equals(S.Active().Points[2],.001));
	S.Move(1,S.Active().Points[2]);
	TestFalse(TEXT("拒绝重合点"),Band.Fit(S.Active(),false));
	FSheet Ring;
	if (!TestTrue(TEXT("加载环形预设"), Ring.Configure(true)))
	{
		return false;
	}
	const FVector Spoke = Ring.Active().Points[1]-Ring.Active().Points[0];
	Ring.Move(0,FVector(14,77,4));
	TestTrue(TEXT("圆心移动保持半径"),(Ring.Active().Points[1]-Ring.Active().Points[0]).Equals(Spoke));
	Ring.Active().Repeat = 4;
	Ring.Active().Mask[20]=0;
	TestTrue(TEXT("接缝一致"),Ring.Active().Sample(0,.3f)==Ring.Active().Sample(1,.3f));
	Ring.AddArea(EArea::Column,0,{{14,77,4},{44,77,4}},230);
	Ring.Active().Name=TEXT("中心光柱");
	Ring.Active().Purpose=TEXT("核心由白转蓝");
	Ring.AddArea(EArea::Box,1,{{10,70,4},{23,88,4}},150);
	Ring.AddArea(EArea::Polygon,0,{{0,30,4},{50,40,4},{-30,80,4}},70);
	Ring.Selected=0;
	Ring.TranslateTree(FVector(10,20,30));
	TestTrue(TEXT("祖先移动携带后代"),Ring.Areas[2].Points[0].Equals(FVector(20,90,34)) && Ring.Areas[3].Outline[0].Equals(FVector(10,50,34)));
	Ring.Selected=1;
	Ring.RemoveTree();
	TestTrue(TEXT("只删除选中组"),Ring.Areas.Num()==2 && Ring.Areas[1].Parent==0 && Ring.Areas[1].Shape==EArea::Polygon);
	Ring.Restore();
	Ring.Selected=0;
	FString File;
	const FString Root = FPaths::ProjectSavedDir()/TEXT("Automation/FXSketch");
	if (!TestTrue(TEXT("另存测试草图"),Ring.Save(Root,File))) { return false; }
	TestFalse(TEXT("拒绝跨动作读取"),S.Load(File,300));
	FSheet Reload;
	TestTrue(TEXT("读取同动作"),Reload.Configure(true) && Reload.Load(File,300));
	TestTrue(TEXT("遮罩与坐标无损"),Reload.Active().Mask==Ring.Active().Mask && Reload.Active().Points[0].Equals(Ring.Active().Points[0]) && Reload.Active().Repeat==4);
	TestTrue(TEXT("子区域用途与高度读回"),Reload.Areas.Num()==4 && Reload.Areas[1].Purpose==Ring.Areas[1].Purpose
		&& Reload.Areas[2].Parent==1 && Reload.Areas[1].Height==230 && Reload.Areas[3].Outline.Num()==3);
	return true;
}

IMPLEMENT_SIMPLE_AUTOMATION_TEST(FSketchTrailTest,"GGYGO.Editor.FXSketch.Trail",
	EAutomationTestFlags::EditorContext | EAutomationTestFlags::EngineFilter)

bool FSketchTrailTest::RunTest(const FString&)
{
	FSheet S;
	if (!TestTrue(TEXT("载入初始示例"),S.Configure(false))) {return false;}
	S.AddArea(EArea::Column,0,{{0,0,0},{30,0,0}},80);
	S.AddArea(EArea::Box,1,{{0,0,0},{30,30,0}},20);
	S.Selected=0;
	S.RemoveTree(true);
	if (!TestTrue(TEXT("只删示例，子级上移"),S.Areas.Num()==2 && S.Areas[0].Parent==-1 && S.Areas[1].Parent==0)) {return false;}
	S.Restore();
	S.RemoveTree();
	TestTrue(TEXT("整组删至空白"),!S.HasArea() && S.Areas.IsEmpty());
	const FString Root=FPaths::ProjectSavedDir()/TEXT("Automation/FXSketch");
	FString File;
	FSheet Reload;
	if (!TestTrue(TEXT("空画布往返"),Reload.Configure(false) && S.Save(Root,File) && Reload.Load(File,80) && !Reload.HasArea())) {return false;}
	S.AddArea(EArea::Trail,INDEX_NONE,{},0);
	auto& Trail=S.Active();
	for (int32 I=8;I>=0;--I)
	{
		Trail.SetKey(4*I,FVector(150,0,40).RotateAngleAxis(90.*I,FVector::UpVector),32);
	}
	TestTrue(TEXT("两圈同位不合并，尾帧可落点"),Trail.Keys.Num()==9 && Trail.Fade==32 &&
		Trail.Evaluate(0).Equals(Trail.Evaluate(16),.001) && Trail.Evaluate(0).Equals(Trail.Evaluate(32),.001));
	TestTrue(TEXT("线性取样"),Trail.Evaluate(2).Equals(FVector(75,75,40),.001));
	TestEqual(TEXT("只补所选逆序区间"),Trail.FillBetween(8,4,1),3);
	TestTrue(TEXT("区间外无新增"),Trail.KeyAt(2)==INDEX_NONE && Trail.KeyAt(10)==INDEX_NONE);
	TestEqual(TEXT("重复补帧不覆盖"),Trail.FillBetween(4,8,1),0);
	Trail.bSmooth=true;
	Trail.RefreshTrail(32);
	TestTrue(TEXT("平滑经过所有手绘帧并更新中间点"),Trail.Evaluate(4).Equals(FVector(0,150,40),.001)
		&& Trail.Evaluate(6).Equals(FVector(-93.75,93.75,40),.001)
		&& Trail.Keys[Trail.KeyAt(6)].Position.Equals(Trail.Evaluate(6)));
	const FVector Fixed(-100,125,80);
	S.Move(Trail.KeyAt(6),Fixed);
	Trail.SetKey(8,FVector(-154,0,40),32);
	TestTrue(TEXT("修改补帧点即锁为手绘帧"),Trail.Evaluate(6).Equals(Fixed) && !Trail.Keys[Trail.KeyAt(6)].bGenerated);
	TestEqual(TEXT("跨多段只补缺帧"),Trail.FillBetween(0,32,1),21);
	const FVector At=Trail.Evaluate(7);
	Trail.Translate(FVector(16,2,12));
	TestTrue(TEXT("平移含所有插值点"),Trail.Evaluate(7).Equals(At+FVector(16,2,12)));
	TestTrue(TEXT("读回多圈、尾帧与补帧标识"),S.Save(Root,File) && Reload.Load(File,32) && Reload.Active().bSmooth
		&& Reload.Active().Keys.Num()==33 && Reload.Active().Keys[7].bGenerated && Reload.Active().Evaluate(6).Equals(Fixed+FVector(16,2,12)));
	TestFalse(TEXT("超时长草稿拒读"),Reload.Load(File,31));
	TestEqual(TEXT("拒读后不改帧点"),Reload.Active().Keys.Num(),33);
	Trail.DeleteKey(0,32);
	TestTrue(TEXT("删除端点清理悬空补帧"),Trail.Start==4 && Trail.Keys[0].Frame==4);
	Trail.SetKey(4,FVector(1,2,3),32);
	TestTrue(TEXT("同帧只改一个点"),Trail.Keys.Num()==29 && Trail.Evaluate(4).Equals(FVector(1,2,3)));
	S.AddArea(EArea::Trail,INDEX_NONE,{},0);
	auto& Sub=S.Active();
	Sub.SetKey(8.2f,FVector(10,0,0),32);
	Sub.SetKey(8.4f,FVector(20,0,0),32);
	Sub.SetKey(9.1f,FVector(55,0,0),32);
	TestEqual(TEXT("逆序按 0.2 补帧，保留 F8.4 手绘点和不整除的末点"),Sub.FillBetween(9.1f,8.2f,.2f),3);
	TestEqual(TEXT("同区间重复补点不叠加"),Sub.FillBetween(8.2f,9.1f,.2f),0);
	TestTrue(TEXT("同一整数帧内各点互不覆盖"),Sub.Keys.Num()==6 && Sub.KeyAt(8.2f)==0 && Sub.KeyAt(8.4f)==1 &&
		!Sub.Keys[1].bGenerated && Sub.KeyAt(8.6f)==2 && Sub.KeyAt(9.f)==4 && Sub.Finish==9.1f);
	S.Frame=8.6f;
	if (!TestTrue(TEXT("小数帧与旧整数轨迹共同存取"),S.Save(Root,File) && Reload.Load(File,32) && Reload.Frame==8.6f &&
		Reload.Active().KeyAt(8.6f)==2 && Reload.Active().Keys[2].bGenerated && Reload.Active().Keys[2].Position.Equals(FVector(30,0,0),.001))) {return false;}
	Sub.SetKey(8.2f+.2f,FVector(20,1,0),32);
	TestTrue(TEXT("浮点步进抵达相同十分位只更新对应点"),Sub.Keys.Num()==6 && Sub.Keys[1].Position.Y==1);
	Sub.DeleteKey(1,32);
	TestTrue(TEXT("单独删除小数点位"),Sub.KeyAt(8.4f)==INDEX_NONE && Sub.KeyAt(8.2f)==0 && Sub.KeyAt(8.6f)==1);
	return true;
}

static TSharedPtr<SWidget> FindWidget(TSharedRef<SWidget> Widget, const TCHAR* Type)
{
	if (Widget->GetTypeAsString().EndsWith(Type))
	{
		return Widget;
	}
	FChildren* Nodes = Widget->GetChildren();
	for (int32 I=0; I<Nodes->Num(); ++I)
	{
		if (auto Match=FindWidget(Nodes->GetChildAt(I),Type)) { return Match; }
	}
	return nullptr;
}

static TSharedPtr<SWidget> FindTagged(TSharedRef<SWidget> Widget,FName Tag)
{
	if (Widget->GetTag()==Tag) {return Widget;}
	FChildren* Nodes=Widget->GetChildren();
	for (int32 I=0;I<Nodes->Num();++I)
	{
		if (auto Match=FindTagged(Nodes->GetChildAt(I),Tag)) {return Match;}
	}
	return nullptr;
}

static TSharedPtr<SWidget> FindCoordinate(TSharedRef<SWidget> Widget,FName Tag)
{
	auto Field=FindTagged(Widget,Tag);
	return Field ? FindWidget(Field.ToSharedRef(),TEXT("SEditableText")) : nullptr;
}

static bool TypeFrameValue(TSharedRef<SWidget> Root,FName Tag,const FString& Value)
{
	auto Spinner=FindTagged(Root,Tag);
	if (!Spinner) {return false;}
	auto& App=FSlateApplication::Get();
	App.SetKeyboardFocus(Spinner,EFocusCause::SetDirectly);
	auto Entry=StaticCastSharedPtr<SEditableText>(FindWidget(Spinner.ToSharedRef(),TEXT("SEditableText")));
	if (!Entry || !Entry->HasKeyboardFocus()) {return false;}
	Entry->SelectAllText();
	for (TCHAR Ch:Value) {App.ProcessKeyCharEvent(FCharacterEvent(Ch,FModifierKeysState(),0u,false));}
	const FKeyEvent Enter(EKeys::Enter,FModifierKeysState(),0u,false,13,13);
	App.ProcessKeyDownEvent(Enter);
	App.ProcessKeyUpEvent(Enter);
	App.ClearKeyboardFocus(EFocusCause::Mouse);
	return true;
}

static bool DragInViewport(const TSharedRef<SWidget>& Handles, const TSharedRef<SWindow>& Window,
	const FKey& Button, FVector2D From, FVector2D Delta)
{
	auto& App = FSlateApplication::Get();
	const FWidgetPath Hit = App.LocateWindowUnderMouse(From, {Window}, false, 0);
	if (!Hit.ContainsWidget(&Handles.Get()))
	{
		return false;
	}
	const FVector2D To = From + Delta;
	const TSet<FKey> Pressed = {Button};
	const TSet<FKey> Released;
	App.RoutePointerDownEvent(Hit, FPointerEvent(0, From, From, Pressed, Button, 0, FModifierKeysState()));
	App.RoutePointerMoveEvent(Hit, FPointerEvent(0, To, From, Pressed, EKeys::Invalid, 0, FModifierKeysState()), false);
	App.RoutePointerUpEvent(Hit, FPointerEvent(0, To, To, Released, Button, 0, FModifierKeysState()));
	return true;
}

// 从可见控件的实际文字定位按钮，走 Slate 命中与点击，避免跳过按钮绑定。
static bool ClickLabel(TSharedRef<SWidget> Widget,const TCHAR* Text)
{
	if (!Widget->GetVisibility().IsVisible()) {return false;}
	if (Widget->GetTypeAsString().EndsWith(TEXT("STextBlock")) &&
		StaticCastSharedRef<STextBlock>(Widget)->GetText().ToString()==Text)
	{
		const FGeometry& G=Widget->GetCachedGeometry();
		FWidgetPath Path;
		if (!FSlateApplication::Get().GeneratePathToWidgetUnchecked(Widget,Path)) {return false;}
		const FVector2D Pos=G.LocalToAbsolute(G.GetLocalSize()*.5f);
		const FWidgetPath Hit=FSlateApplication::Get().LocateWindowUnderMouse(Pos,{Path.GetWindow()},false,0);
		if (!Hit.IsValid()) {return false;}
		for (int32 I=Hit.Widgets.Num()-1;I>=0;--I)
		{
			const auto& Item=Hit.Widgets[I].Widget;
			if (Item->GetTypeAsString().EndsWith(TEXT("SButton")) && Path.ContainsWidget(&Item.Get()))
			{
				// 离屏实例不移动物理指针。命中同一按钮后由 Slate 触发其正式点击委托。
				StaticCastSharedRef<SButton>(Item)->SimulateClick();
				return true;
			}
		}
		return false;
	}
	FChildren* Nodes=Widget->GetChildren();
	for (int32 I=0;I<Nodes->Num();++I)
	{
		if (ClickLabel(Nodes->GetChildAt(I),Text)) {return true;}
	}
	return false;
}

// 从真实拾取缓冲找出 UE 渲染的轴或平面，不假定箭头在某个固定像素。
static bool FindAxis(FSketchClient& C,EAxisList::Type Axis,FVector2D Size,FVector2D& Out)
{
	const FIntPoint Extent=C.Viewport->GetSizeXY();
	const FVector2D At=C.Project(C.GetWidgetLocation(),FVector2D(Extent));
	const FIntPoint Center=At.IntPoint();
	const FIntRect Region(FMath::Max(Center.X-120,0),FMath::Max(Center.Y-120,0),
		FMath::Min(Center.X+120,Extent.X),FMath::Min(Center.Y+120,Extent.Y));
	TArray<HHitProxy*> Hits;
	C.Viewport->GetHitProxyMap(Region,Hits);
	double Best=0;
	for (int32 I=0;I<Hits.Num();++I)
	{
		if (!Hits[I] || !Hits[I]->IsA(HWidgetAxis::StaticGetType()) || static_cast<HWidgetAxis*>(Hits[I])->Axis!=Axis) {continue;}
		const FVector2D Pixel=FVector2D(Region.Min)+FVector2D(I%Region.Width()+.5,I/Region.Width()+.5);
		const double Distance=(Pixel-At).Size();
		if (Distance>Best)
		{
			Best=Distance;
			Out=Pixel*Size/FVector2D(Extent);
		}
	}
	return Best>0;
}

class FPreviewCheck : public IAutomationLatentCommand
{
public:
	explicit FPreviewCheck(FAutomationTestBase* InTest) : Test(InTest) {}
	virtual bool Update() override
	{
		if (!Tab)
		{
			const FTabId Id(TEXT("GGYGO.FXSketch"));
			if (FGlobalTabmanager::Get()->FindExistingLiveTab(Id))
			{
				Test->AddError(TEXT("已有打开的草图，跳过编辑操作"));
				return true;
			}
			Tab = FGlobalTabmanager::Get()->TryInvokeTab(Id);
			if (!Test->TestTrue(TEXT("打开注册页签"),Tab.IsValid())) { return true; }
			return false;
		}
		if (++Ticks < 55) { return false; }
		auto V = StaticCastSharedPtr<SSketchViewport>(FindWidget(Tab->GetContent(),TEXT("SSketchViewport")));
		if (!V || V->Sketch->MaxFrame <= 0 || V->Sketch->Rect.IsEmpty())
		{
			if (Ticks < 180) {return false;}
			Test->AddError(V ? TEXT("未绘制视口 ")+V->Sketch->Status : FString(TEXT("未找到草绘控件")));
			Tab->RequestCloseTab();
			return true;
		}
		auto& C = *V->Sketch;
		const auto& S = C.Sheet();
		Test->AddInfo(FString::Printf(TEXT("预览 %d  帧 %.3f  剑尖 %s"),C.Current,S.Frame,*C.Tip.ToString()));
		if (Stage==0) {Test->TestTrue(TEXT("横劈全身姿态对照"),C.Tip.Equals(FVector(42.68,222.4,40.51),3));}
		if (Stage==2) {Test->TestTrue(TEXT("砸地全身姿态对照"),C.Tip.Equals(FVector(4.92,129.81,-64.72),3));}
		const FVector2D Size(C.Rect.Size());
		const FVector P=!S.HasArea() ? C.Tip : S.Active().IsTrail() && S.Active().Keys.Num() ? S.Active().Keys[0].Position :
			S.Active().Shape==EArea::Polygon ? S.Active().Outline[0]:S.Active().Points[0];
		Test->TestTrue(TEXT("屏幕点还原到三维"),C.Cursor(C.Project(P,Size),Size,P).Equals(P,.05));
		TArray<FColor> Pixels;
		FIntVector Extent;
		if (Test->TestTrue(TEXT("回读页签"), FSlateApplication::Get().TakeScreenshot(Tab->GetContent(),Pixels,Extent)))
		{
			TArray64<uint8> PNG;
			FImageUtils::PNGCompressImageArray(Extent.X,Extent.Y,Pixels,PNG);
			IFileManager::Get().MakeDirectory(*(FPaths::ProjectSavedDir()/TEXT("Automation/FXSketch")),true);
			const FString Path = FPaths::ProjectSavedDir()/TEXT("Automation/FXSketch")/FString::Printf(TEXT("View%d.png"),Stage);
			Test->TestTrue(TEXT("保存实际视口"),PNG.Num()>0 && FFileHelper::SaveArrayToFile(PNG,*Path));
		}
		++Stage;
		Ticks=0;
		if (Stage==1)
		{
			auto Handles=FindWidget(Tab->GetContent(),TEXT("SSketchHandles"));
			FWidgetPath Path;
			auto& App=FSlateApplication::Get();
			if (Handles && App.GeneratePathToWidgetUnchecked(Handles.ToSharedRef(),Path))
			{
				const auto& G=Handles->GetCachedGeometry();
				const FVector2D From=G.LocalToAbsolute(C.Project(P,G.GetLocalSize()));
				const TSharedRef<SWidget> Surface = Handles.ToSharedRef();
				const auto Window = Path.GetWindow();
				const FRotator Initial = C.GetViewRotation();
				const FVector Focus = C.Focus;
				const float Distance = C.Distance;
				if (!DragInViewport(Surface, Window, EKeys::LeftMouseButton, From, FVector2D(-19,-15)))
				{
					Test->AddError(TEXT("起点位置没有命中草绘层"));
					Tab->RequestCloseTab();
					return true;
				}
				Test->TestTrue(TEXT("Slate 拖动起点"),FVector::Dist(P,S.Active().Points[0])>5);
				Test->TestTrue(TEXT("拖点不转动视角"), C.GetViewRotation().Equals(Initial));
				C.Sheet().Restore();
				// 选点后直接命中 UE 的平移手柄，加入垂直于轴的手抖量。
				for (int32 Axis=0;Axis<3;++Axis)
				{
					C.Viewport->InvalidateHitProxy();
					FVector2D Hit;
					const EAxisList::Type Type=EAxisList::Type(1<<Axis);
					if (!Test->TestTrue(TEXT("实际绘制 UE 平移轴"),FindAxis(C,Type,G.GetLocalSize(),Hit))) {continue;}
					const FVector2D Direction=(Hit-C.Project(P,G.GetLocalSize())).GetSafeNormal();
					const FVector2D Mouse=G.LocalToAbsolute(Hit);
					const FVector2D Drag=Direction*22.+FVector2D(-Direction.Y,Direction.X)*9.;
					Test->TestTrue(TEXT("命中平移轴"),DragInViewport(Surface,Window,EKeys::LeftMouseButton,Mouse,Drag));
					const FVector Delta=S.Active().Points[0]-P;
					Test->AddInfo(FString::Printf(TEXT("轴 %d 拖动位移 %s"),Axis,*Delta.ToString()));
					Test->TestTrue(TEXT("仅沿所选轴正向移动，另两轴保持"),Delta[Axis]>1 &&
						Delta[(Axis+1)%3]==0 && Delta[(Axis+2)%3]==0 && S.Undo.Num()==1);
					C.Sheet().Restore();
				}
				C.Viewport->InvalidateHitProxy();
				FVector2D Corner;
				if (Test->TestTrue(TEXT("原生 XY 平面手柄"),FindAxis(C,EAxisList::XY,G.GetLocalSize(),Corner)))
				{
					DragInViewport(Surface,Window,EKeys::LeftMouseButton,G.LocalToAbsolute(Corner),FVector2D(42,-24));
					const FVector Delta=S.Active().Points[0]-P;
					Test->TestTrue(TEXT("平面只移动 XY 且可整体撤销"),Delta.X!=0 && Delta.Y!=0 && Delta.Z==0 && S.Undo.Num()==1);
					C.Sheet().Restore();
				}
				C.MoveOnAxis(2,107.125,true);
				Test->TestTrue(TEXT("数值输入精确修改 Z"),S.Active().Points[0].Equals(FVector(P.X,P.Y,107.125),.0001));
				C.Sheet().Restore();
				const FVector2D Blank = G.LocalToAbsolute(FVector2D(G.GetLocalSize()) * .15);
				const float Speed = GetDefault<ULevelEditorViewportSettings>()->MouseSensitivty;
				for (const FKey& Button : {EKeys::RightMouseButton, EKeys::LeftMouseButton})
				{
					const FVector2D Start = Button == EKeys::RightMouseButton ? From : Blank;
					Test->TestTrue(TEXT("命中草绘视口"), DragInViewport(Surface, Window, Button, Start, FVector2D(30,-20)));
					const FRotator Turn = C.GetViewRotation() - Initial;
					Test->AddInfo(FString::Printf(TEXT("%s 右上拖动，Yaw %.3f，Pitch %.3f，灵敏度 %.3f"),
						*Button.ToString(), Turn.Yaw, Turn.Pitch, Speed));
					Test->TestTrue(TEXT("右移向右，上移抬头，沿用编辑器灵敏度"),
						Turn.Equals(FRotator(20 * Speed, 30 * Speed, 0), .001));
					Test->TestTrue(TEXT("向左下拖回"), DragInViewport(Surface, Window, Button, Start, FVector2D(-30,20)));
					Test->TestTrue(TEXT("反向回到原朝向，焦点距离和草图保持"),
						C.GetViewRotation().Equals(Initial,.001) && C.Focus.Equals(Focus) &&
						C.Distance == Distance && S.Active().Points[0].Equals(P) && S.Undo.IsEmpty());
				}
			}
			else {Test->AddError(TEXT("找不到视口鼠标输入覆盖层"));}
			const FVector OldTip=C.Tip;
			C.Seek(S.Frame-.5f);
			Test->TestTrue(TEXT("拖帧改变姿态"),(C.Tip-OldTip).Size()>1);
			C.bOutline=true;
			C.Orbit(90,-89.9f,690);
			return false;
		}
		if (Stage==2 && Test->TestTrue(TEXT("切换砸地"),C.Open(1)))
		{
			C.bOutline=false;
			C.bTexture=true;
			C.BeginArea(EArea::Column);
			C.Pending={{0,181,-61},{45,181,-61}};
			C.FinishArea();
			C.Sheet().Active().Name=TEXT("中心光柱");
			C.Sheet().Active().Purpose=TEXT("白色亮芯，蓝色外焰");
			C.BeginArea(EArea::Column);
			C.Pending={{0,181,-61},{18,181,-61}};
			C.FinishArea();
			C.Sheet().Active().Name=TEXT("白色亮芯");
			C.Sheet().Active().Height=175;
			C.Select(1);
			Test->TestTrue(TEXT("建立嵌套区域"),C.Sheet().Areas.Num()==3 && C.Sheet().Areas[2].Parent==1);
			return false;
		}
		if (Stage==3)
		{
			C.Select(0);
			C.bTimed=true;
			C.Seek((S.Active().Start+S.Active().Finish)*.5f);
			Test->TestTrue(TEXT("时间窗内显示"),C.ShowSurface(S.Active()));
			return false;
		}
		if (Stage==4)
		{
			C.Seek(S.Active().Fade);
			Test->TestFalse(TEXT("消失帧隐藏"),C.ShowSurface(S.Active()));
			C.bTimed=false;
			C.Select(0);
			C.BeginArea(EArea::Polygon);
			auto Handles=FindWidget(Tab->GetContent(),TEXT("SSketchHandles"));
			if (!Handles) {Test->AddError(TEXT("未找到多边形输入层"));Tab->RequestCloseTab();return true;}
			const FGeometry G=Handles->GetCachedGeometry();
			const TSet<FKey> Button={EKeys::LeftMouseButton};
			for (const FVector& Point : TArray<FVector>{{-196,200,-61},{-120,232,-61},{-94,119,-61},{-180,142,-61}})
			{
				const FVector2D Screen=G.LocalToAbsolute(C.Project(Point,G.GetLocalSize()));
				Handles->OnMouseButtonDown(G,FPointerEvent(0,Screen,Screen,Button,EKeys::LeftMouseButton,0,FModifierKeysState()));
			}
			C.FinishArea();
			if (!Test->TestTrue(TEXT("四点闭合划分子区域"),S.Active().Outline.Num()==4 && S.Active().Parent==0
				&& S.Active().Outline[0].Equals(FVector(-196,200,-61),.05)))
			{
				Tab->RequestCloseTab();
				return true;
			}
			C.Seek(54);
			C.Sheet().Areas[0].Purpose=TEXT("落点向外扩一圈，边缘不规则");
			C.Sheet().Areas[2].Purpose=TEXT("中心短闪，先于外焰消失");
			C.Sheet().Areas[2].Fade=58;
			C.Sheet().Active().Name=TEXT("碎光");
			C.Sheet().Active().Purpose=TEXT("只在这个范围内向外散开");
			C.RefreshList();
			FString Example;
			if (Test->TestTrue(TEXT("导出当前三维分区"),S.Save(FPaths::ProjectSavedDir()/TEXT("Automation/FXSketch"),Example)))
			{
				C.Sheet().RemoveTree();
				Test->TestTrue(TEXT("读回完整分区"),C.Sheet().Load(Example,C.MaxFrame) && S.Areas.Num()==4
					&& S.Active().Name==TEXT("碎光") && S.Areas[2].Fade==58 && S.Active().Parent==0);
				C.Select(S.Selected);
			}
			return false;
		}
		if (Stage==5)
		{
			C.Open(0);
			C.bOutline=false;
			C.bTexture=true;
			C.Sheet().Active().Fill(true);
			return false;
		}
		if (Stage==6)
		{
			auto Picker=StaticCastSharedPtr<SSearchableComboBox>(FindWidget(Tab->GetContent(),TEXT("SSearchableComboBox")));
			const int32 Index=C.Actions.IndexOfByPredicate([](const auto& Name){return Name->EndsWith(TEXT("Attack_Normal_02"));});
			Test->AddInfo(FString::Printf(TEXT("菜单发现 %d 段动画"),C.Actions.Num()));
			if (!Test->TestTrue(TEXT("找到动作选择与第二段"),Picker && Index!=INDEX_NONE)) {Tab->RequestCloseTab();return true;}
			Picker->SetSelectedItem(C.Actions[Index],ESelectInfo::Direct);
			if (!Test->TestTrue(TEXT("通过菜单切换到无示例的第二段"),C.Current==Index && !C.Sheet().HasArea() && C.MaxFrame>28))
			{
				Tab->RequestCloseTab();return true;
			}
			C.Seek(4);
			return false;
		}
		if (Stage==7)
		{
			if (!Test->TestTrue(TEXT("点击新建按钮进入落点模式"),ClickLabel(Tab->GetContent(),TEXT("新建逐帧轨迹")) && C.bRecording && C.EditingTrail()))
			{
				Tab->RequestCloseTab();return true;
			}
			return false;
		}
		if (Stage==8)
		{
			auto Handles=FindWidget(Tab->GetContent(),TEXT("SSketchHandles"));
			FWidgetPath Path;
			if (!Handles || !FSlateApplication::Get().GeneratePathToWidgetUnchecked(Handles.ToSharedRef(),Path))
			{
				Test->AddError(TEXT("找不到落点视口"));Tab->RequestCloseTab();return true;
			}
			const auto& G=Handles->GetCachedGeometry();
			for (int32 I=0;I<6;++I)
			{
				const FVector Point=FVector(160,0,C.Tip.Z).RotateAngleAxis(I*90.,FVector::UpVector);
				const FVector2D Screen=G.LocalToAbsolute(C.Project(Point,G.GetLocalSize()));
				if (!Test->TestTrue(TEXT("路由草绘单击"),DragInViewport(Handles.ToSharedRef(),Path.GetWindow(),EKeys::LeftMouseButton,Screen,FVector2D::ZeroVector)
					&& S.Active().Keys.Num()==I+1 && S.Active().Keys.Last().Position.Equals(Point,.1) && S.Frame==8+4*I))
				{
					Tab->RequestCloseTab();return true;
				}
				FVector Selection;
				Test->TestTrue(TEXT("放点后立即可编辑，步长预览不抢选中"),C.SelectedPosition(Selection) && Selection.Equals(Point,.1));
			}
			const FVector Old=S.Active().Keys[1].Position;
			const FVector2D Target=G.LocalToAbsolute(C.Project(Old,G.GetLocalSize()));
			const int32 UndoBefore=S.Undo.Num();
			Test->TestTrue(TEXT("连续落点中点击旧点直接选中，没有多画或新增撤销"),DragInViewport(Handles.ToSharedRef(),Path.GetWindow(),EKeys::LeftMouseButton,Target,FVector2D::ZeroVector)
				&& !C.bRecording && C.SelectedHandle==1 && S.Frame==8 && S.Active().Keys.Num()==6 && S.Undo.Num()==UndoBefore);
			FVector2D Arrow;
			if (Test->TestTrue(TEXT("选回 F8 即可获得原生 Z 轴"),FindAxis(C,EAxisList::Z,G.GetLocalSize(),Arrow)))
			{
				DragInViewport(Handles.ToSharedRef(),Path.GetWindow(),EKeys::LeftMouseButton,G.LocalToAbsolute(Arrow),FVector2D(3,-35));
				const FVector Delta=S.Active().Keys[1].Position-Old;
				Test->TestTrue(TEXT("真实 Z 轴抬升已选旧点，保留帧号和点数"),Delta.Z>0 && Delta.X==0 && Delta.Y==0 &&
					S.Active().Keys.Num()==6 && S.Frame==8 && S.Undo.Num()==UndoBefore+1);
				C.Sheet().Restore();
				C.Invalidate();
			}
			return false;
		}
		if (Stage==9)
		{
			auto Entry=StaticCastSharedPtr<SEditableText>(FindCoordinate(Tab->GetContent(),TEXT("SketchCoordinate2")));
			auto& App=FSlateApplication::Get();
			if (Test->TestTrue(TEXT("选中旧点后 Z 坐标框可获取焦点"),Entry && Entry->IsEnabled() && App.SetKeyboardFocus(Entry)))
			{
				Entry->SelectAllText();
				for (TCHAR Ch:FString(TEXT("73.125"))) {App.ProcessKeyCharEvent(FCharacterEvent(Ch,FModifierKeysState(),0u,false));}
				const FKeyEvent Enter(EKeys::Enter,FModifierKeysState(),0u,false,13,13);
				App.ProcessKeyDownEvent(Enter);
				App.ProcessKeyUpEvent(Enter);
				Test->TestTrue(TEXT("键入 Z 值回车只修改第八帧"),S.Active().Keys[1].Position.Z==73.125 && S.Active().Keys.Num()==6 && S.Frame==8);
				Test->TestFalse(TEXT("回车后结束坐标录入"),Entry->HasKeyboardFocus());
				if (S.Active().Keys[1].Position.Z==73.125) {C.Sheet().Restore();}
			}
			Test->TestTrue(TEXT("精调后续画自动跳过已有帧"),ClickLabel(Tab->GetContent(),TEXT("继续落点")) && C.bRecording && S.Frame==28);
			// 重新进入落点后，等待帧号列表完成布局再走 Slate 命中。
			return false;
		}
		if (Stage==10)
		{
			Test->TestTrue(TEXT("点击帧号和补点按钮"),ClickLabel(Tab->GetContent(),TEXT("F8")) &&
				ClickLabel(Tab->GetContent(),TEXT("F12")) && ClickLabel(Tab->GetContent(),TEXT("平滑全部")) &&
				ClickLabel(Tab->GetContent(),TEXT("补中间帧")));
			// 轨迹跨越头顶，退后查看完整第二圈。
			C.Focus.Z=130;
			C.Orbit(118,-44,885);
			Test->TestTrue(TEXT("超过一圈，默认 0.2 帧补 F8.2 至 F11.8"),S.Active().Keys.Num()==25 && S.Active().KeyAt(11)!=INDEX_NONE
				&& S.Active().KeyAt(8.2f)==2 && S.Active().KeyAt(11.8f)==20 && S.Active().KeyAt(8.1f)==INDEX_NONE
				&& S.Active().bSmooth && S.Active().Start==4 && S.Active().Finish==24);
			return false;
		}
		if (Stage==11)
		{
			auto Entry=StaticCastSharedPtr<SEditableText>(FindCoordinate(Tab->GetContent(),TEXT("SketchCoordinate2")));
			double Display=0;
			Test->TestTrue(TEXT("从 F8 切换到 F12 后数值框显示对应高度"),Entry && LexTryParseString(Display,*Entry->GetText().ToString()) &&
				FMath::IsNearlyEqual(Display,S.Active().Keys[S.Active().KeyAt(12)].Position.Z,.001));
			C.PickKey(10,false);
			const int32 K=S.Active().KeyAt(10);
			if (!Test->TestTrue(TEXT("选中补帧点"),K!=INDEX_NONE && C.SelectedHandle==K)) {Tab->RequestCloseTab();return true;}
			const FVector Old=S.Active().Keys[K].Position;
			C.MoveOnAxis(0,Old.X+15,true);
			Test->TestTrue(TEXT("轴移补帧转为手绘，保留原帧"),S.Active().Keys[K].Position.Equals(Old+FVector(15,0,0),.001)
				&& !S.Active().Keys[K].bGenerated && S.Frame==10);
			C.Sheet().Restore();
			C.Select(S.Selected);
			C.bTimed=true; C.Seek(10);
			Test->TestTrue(TEXT("中间帧可见"),C.ShowSurface(S.Active()));
			return false;
		}
		if (Stage==12)
		{
			C.Seek(22);
			return false;
		}
		if (Stage==13)
		{
			const int32 Index=C.Current;
			C.Open(0);
			C.RemoveSelected(true);
			Test->TestFalse(TEXT("删除横劈示例至空白"),C.Sheet().HasArea());
			C.Open(Index);
			if (!Test->TestTrue(TEXT("不同动作独立保留轨迹"),S.HasArea() && S.Active().Keys.Num()==25 && S.Frame==22)) {Tab->RequestCloseTab();return true;}
			C.PickKey(10,false); C.DeleteKey();
			Test->TestTrue(TEXT("删除中间帧"),S.Active().KeyAt(10)==INDEX_NONE);
			C.Sheet().Restore(); C.Select(S.Selected);
			Test->TestTrue(TEXT("撤销恢复中间帧"),S.Active().KeyAt(10)!=INDEX_NONE);
			C.Seek(4);
			C.NewTrail();
			return false;
		}
		if (Stage==14)
		{
			auto Handles=FindWidget(Tab->GetContent(),TEXT("SSketchHandles"));
			FWidgetPath Path;
			if (!Handles || !FSlateApplication::Get().GeneratePathToWidgetUnchecked(Handles.ToSharedRef(),Path))
			{
				Test->AddError(TEXT("找不到小数帧落点视口"));Tab->RequestCloseTab();return true;
			}
			const auto& G=Handles->GetCachedGeometry();
			const FVector2D Screen=G.LocalToAbsolute(FVector2D(G.GetLocalSize())*.36);
			auto ClickPoint=[&](){return DragInViewport(Handles.ToSharedRef(),Path.GetWindow(),EKeys::LeftMouseButton,Screen,FVector2D::ZeroVector);};
			Test->TestTrue(TEXT("默认补帧间隔是 0.2 帧"),C.FillInterval==.2f);
			Test->TestTrue(TEXT("手输补帧间隔 0.3，再改回 0.2"),TypeFrameValue(Tab->GetContent(),TEXT("SketchInterval"),TEXT("0.3")) && C.FillInterval==.3f &&
				TypeFrameValue(Tab->GetContent(),TEXT("SketchInterval"),TEXT("0.2")) && C.FillInterval==.2f);
			Test->TestTrue(TEXT("手输落点步长 0.2"),TypeFrameValue(Tab->GetContent(),TEXT("SketchStep"),TEXT("0.2")) && C.Step==.2f);
			if (!Test->TestTrue(TEXT("F4 落点后自动前进到 F4.2"),ClickPoint() && S.Frame==4.2f && S.Active().Keys.Num()==1))
			{
				Tab->RequestCloseTab();return true;
			}
			// 直接手切到空帧，前一帧的点和输入位置在同一个屏幕像素。
			Test->TestTrue(TEXT("手切 F4.4 后在原位置再点，两个点都保留"),ClickLabel(Tab->GetContent(),TEXT("+0.2")) &&
				C.bRecording && S.Frame==4.4f && ClickPoint() && S.Active().Keys.Num()==2 &&
				S.Active().KeyAt(4)==0 && S.Active().KeyAt(4.4f)==1 && S.Frame==4.6f);
			return false;
		}
		if (Stage==15)
		{
			Test->TestTrue(TEXT("点小数帧按钮选回原点"),ClickLabel(Tab->GetContent(),TEXT("F4.4")) &&
				C.SelectedHandle==1 && !C.bRecording && S.Frame==4.4f);
			Test->TestTrue(TEXT("精调后手切空帧自动恢复落点"),ClickLabel(Tab->GetContent(),TEXT("-0.2")) &&
				C.bRecording && S.Frame==4.2f && C.SelectedHandle==FSketchClient::NoHandle);
			auto Handles=FindWidget(Tab->GetContent(),TEXT("SSketchHandles"));
			FWidgetPath Path;
			if (!Handles || !FSlateApplication::Get().GeneratePathToWidgetUnchecked(Handles.ToSharedRef(),Path))
			{
				Test->AddError(TEXT("找不到继续绘制视口"));Tab->RequestCloseTab();return true;
			}
			const auto& G=Handles->GetCachedGeometry();
			const FVector2D Pixel=G.LocalToAbsolute(FVector2D(G.GetLocalSize())*.61);
			Test->TestTrue(TEXT("在两点之间手动添加 F4.2"),DragInViewport(Handles.ToSharedRef(),Path.GetWindow(),EKeys::LeftMouseButton,Pixel,FVector2D::ZeroVector)
				&& S.Active().Keys.Num()==3 && S.Active().KeyAt(4.2f)==1 && S.Active().KeyAt(4.4f)==2);
			return false;
		}
		if (Stage==16)
		{
			Test->TestTrue(TEXT("按帧号选中 F4.2"),ClickLabel(Tab->GetContent(),TEXT("F4.2")) && C.SelectedHandle==1 && S.Frame==4.2f);
			Test->TestTrue(TEXT("手输切到空帧 F4.3，允许直接落点"),TypeFrameValue(Tab->GetContent(),TEXT("SketchFrame"),TEXT("4.3")) &&
				S.Frame==4.3f && C.bRecording && C.SelectedHandle==FSketchClient::NoHandle);
			if (!Test->TestTrue(TEXT("手输切回 F4.2 自动选中已有点"),TypeFrameValue(Tab->GetContent(),TEXT("SketchFrame"),TEXT("4.2")) &&
				S.Frame==4.2f && !C.bRecording && C.SelectedHandle==1))
			{
				Tab->RequestCloseTab();return true;
			}
			C.DeleteKey();
			Test->TestTrue(TEXT("只移除 F4.2"),S.Active().KeyAt(4.2f)==INDEX_NONE && S.Active().Keys.Num()==2);
			C.Sheet().Restore(); C.Select(S.Selected);
			Test->TestTrue(TEXT("恢复 F4.2"),S.Active().KeyAt(4.2f)==1);
			C.Open(0);
			Test->TestFalse(TEXT("空白草图不会重建示例"),C.Sheet().HasArea());
			C.Sheet().Restore(); C.Select(C.Sheet().Selected);
			Test->TestTrue(TEXT("恢复原示例"),C.Sheet().HasArea());
			return false;
		}
		C.bTimed=true;
		C.Seek(S.Active().Fade);
		Test->TestFalse(TEXT("消失帧隐藏"),C.ShowSurface(S.Active()));
		Tab->RequestCloseTab();
		Tab.Reset();
		return true;
	}
private:
	FAutomationTestBase* Test;
	TSharedPtr<SDockTab> Tab;
	int32 Ticks=0, Stage=0;
};

IMPLEMENT_SIMPLE_AUTOMATION_TEST(FSketchTabTest,"GGYGO.Editor.FXSketch.Preview",
	EAutomationTestFlags::EditorContext | EAutomationTestFlags::EngineFilter | EAutomationTestFlags::NonNullRHI)
bool FSketchTabTest::RunTest(const FString&)
{
	ADD_LATENT_AUTOMATION_COMMAND(FPreviewCheck(this));
	return true;
}
}
#endif
