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
#include "Widgets/Docking/SDockTab.h"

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
		const FVector P=S.Active().Shape==EArea::Polygon ? S.Active().Outline[0]:S.Active().Points[0];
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
