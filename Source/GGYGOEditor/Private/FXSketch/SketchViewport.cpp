/** @file SketchViewport.cpp @brief 编辑器预览在 Mesh 原点采样单节点动画，几何只画入本视口。 */
#include "SketchViewport.h"

#include "Animation/AnimSequence.h"
#include "AssetRegistry/IAssetRegistry.h"
#include "Misc/ConfigCacheIni.h"
#include "Misc/PackageName.h"
#include "Components/SkeletalMeshComponent.h"
#include "DynamicMeshBuilder.h"
#include "Framework/Application/SlateApplication.h"
#include "Engine/Engine.h"
#include "EditorModes.h"
#include "EditorModeManager.h"
#include "MouseDeltaTracker.h"
#include "UnrealWidget.h"
#include "Widgets/Input/SButton.h"
#include "Widgets/Layout/SWrapBox.h"
#include "Widgets/Text/STextBlock.h"
#include "Engine/SkeletalMesh.h"
#include "Materials/Material.h"
#include "Rendering/DrawElements.h"
#include "SceneManagement.h"
#include "Settings/LevelEditorViewportSettings.h"
#include "Styling/CoreStyle.h"

namespace GGYGO::FXSketch
{
void SSketchViewport::Construct(const FArguments&)
{
	SEditorViewport::Construct(SEditorViewport::FArguments());
	Sketch->DiscoverActions();
	Sketch->Open(0);
}

TSharedRef<FEditorViewportClient> SSketchViewport::MakeEditorViewportClient()
{
	auto Scene = MakeShared<FPreviewScene>(FPreviewScene::ConstructionValues().AllowAudioPlayback(false)
		.ShouldSimulatePhysics(false).SetTransactional(false));
	Sketch = MakeShared<FSketchClient>(Scene, SharedThis(this));
	Sketch->Self=Sketch;
	return Sketch.ToSharedRef();
}

void SSketchViewport::PopulateViewportOverlays(TSharedRef<SOverlay> Overlay)
{
	Overlay->AddSlot()[SNew(SSketchHandles, Sketch.ToSharedRef())];
}

FSketchClient::FSketchClient(TSharedRef<FPreviewScene> InScene, const TSharedRef<SEditorViewport>& Owner)
	: FEditorViewportClient(nullptr, &InScene.Get(), Owner), Scene(InScene)
{
	bSetListenerPosition = false;
	bDrawAxes = false;
	// 本视口由 FEditorViewportClient 创建独立的资产编辑器模式管理器。
	// 使用其 FWidget，避免关卡编辑器的 Actor 选择或变换工具接管草图。
	ModeTools->SetSupportsViewportITF(false);
	bUsesDrawHelper=false;
	EngineShowFlags.SetModeWidgets(true);
	SetViewMode(VMI_Lit);
	SetFOVAngle(52);
	SetRealtime(true);
	EngineShowFlags.SetMotionBlur(false);
	EngineShowFlags.SetTemporalAA(false);
	EngineShowFlags.SetSelectionOutline(false);
	EngineShowFlags.SetCompositeEditorPrimitives(true);
	Orbit(Yaw, Pitch, Distance);
}

void FSketchClient::DiscoverActions()
{
	Sheets.SetNum(2);
	if (!Sheets[0].Configure(false) || !Sheets[1].Configure(true))
	{
		SetStatus(TEXT("预设无效，请检查 Config/FXSketch.ini"));
		return;
	}
	FConfigFile Config;
	Config.Read(FPaths::ProjectConfigDir()/TEXT("FXSketch.ini"));
	FString Prefix;
	Config.GetString(TEXT("Actions"),TEXT("StripPrefix"),Prefix);
	auto Label=[&](const FString& Path)
	{
		FString Name=FSoftObjectPath(Path).GetAssetName();
		if (!Prefix.IsEmpty()) {Name.RemoveFromStart(Prefix);}
		FString Alias;
		if (Config.GetString(TEXT("Actions"),*Name,Alias)) {Name=Alias+TEXT("   ")+Name;}
		Actions.Add(MakeShared<FString>(Name));
	};
	Label(Sheets[0].Sequence);
	Label(Sheets[1].Sequence);
	FARFilter Filter;
	Filter.PackagePaths.Add(FName(*FPackageName::GetLongPackagePath(FSoftObjectPath(Sheets[0].Sequence).GetLongPackageName())));
	Filter.bRecursivePaths=true;
	Filter.ClassPaths.Add(UAnimSequence::StaticClass()->GetClassPathName());
	TArray<FAssetData> Assets;
	if (!IAssetRegistry::Get() || !IAssetRegistry::Get()->GetAssets(Filter,Assets))
	{
		Actions.Reset();
		SetStatus(TEXT("无法读取动画目录"));
		return;
	}
	Assets.Sort([](const FAssetData& A,const FAssetData& B){return A.AssetName.LexicalLess(B.AssetName);});
	for (const auto& Asset:Assets)
	{
		const FString Path=Asset.GetSoftObjectPath().ToString();
		if (Path==Sheets[0].Sequence || Path==Sheets[1].Sequence) {continue;}
		Sheets.AddDefaulted_GetRef().Sequence=Path;
		Label(Path);
	}
}

bool FSketchClient::Open(int32 Which)
{
	if (!Actions.IsValidIndex(Which)) {return false;}
	if (Placing && Pending.Num())
	{
		SetStatus(TEXT("请先完成或取消正在绘制的区域"));
		return false;
	}
	FSheet& S=Sheets[Which];
	const bool bNew=S.Mesh.IsEmpty();
	if (bNew)
	{
		S.Mesh=Sheets[0].Mesh;
		S.TipBone=Sheets[0].TipBone;
		S.TipOffset=Sheets[0].TipOffset;
		S.PreviewOffset=Sheets[0].PreviewOffset;
		S.Initial=Sheets[0].Initial;
	}
	USkeletalMesh* Mesh = LoadObject<USkeletalMesh>(nullptr, *S.Mesh);
	UAnimSequence* Seq = LoadObject<UAnimSequence>(nullptr, *S.Sequence);
	const float Length=Seq ? Seq->GetPlayLength()*FramesPerSecond : 0;
	const float Last=FMath::IsNearlyEqual(Length,FMath::RoundToFloat(Length),.0001f) ? FMath::RoundToFloat(Length) : Length;
	if (bNew && Last>0) {S.SetSequence(S.Sequence,Last);}
	if (!Mesh || !Seq || Last<=0 || Mesh->GetSkeleton() != Seq->GetSkeleton() || Mesh->GetRefSkeleton().FindBoneIndex(S.TipBone) < 0
		|| S.Initial.Fade > Last || S.Frame < 0 || S.Frame > Last)
	{
		if (bNew) {S.Mesh.Reset();}
		SetStatus(TEXT("预览资源、骨骼或帧区间无效  ")+*Actions[Which]);
		return false;
	}
	if (!Body.IsValid())
	{
		Body = NewObject<USkeletalMeshComponent>(GetTransientPackage(), NAME_None, RF_Transient);
		Body->SetAnimationMode(EAnimationMode::AnimationSingleNode);
		Body->SetDisablePostProcessBlueprint(true);
		Body->SetForcedLOD(1);
		Scene->AddComponent(Body.Get(), FTransform::Identity);
	}
	Body->SetSkeletalMesh(Mesh);
	Body->SetAnimation(Seq);
	Body->SetWorldLocation(S.PreviewOffset);
	if (!Body->GetSingleNodeInstance())
	{
		SetStatus(TEXT("未能创建动画预览实例"));
		return false;
	}
	Current = Which;
	MaxFrame = Last;
	bPlaying = bTimed = false;
	bHandles = true;
	Select(S.Selected);
	Focus = FVector(0,S.bRing ? 92 : 30,48);
	Orbit(118,-44, S.bRing ? 790 : 722);
	Seek(S.Frame);
	SetStatus(TEXT(""));
	return true;
}

float FSketchClient::DrawingFrame(float Frame) const
{
	return FMath::Clamp(SnapFrame(Frame),0.f,FMath::FloorToFloat(MaxFrame*10.f)/10.f);
}

void FSketchClient::Scrub(float NewFrame)
{
	bPlaying=false;
	if (!EditingTrail() || Placing || bTimed || !Sheet().IsShown(Sheet().Selected))
	{
		Seek(FMath::Clamp(SnapFrame(NewFrame),0.f,MaxFrame));
		return;
	}
	CommitCoordinates();
	bHandles=true;
	Seek(DrawingFrame(NewFrame));
	bRecording=SelectedHandle==NoHandle;
	FirstKey=SecondKey=NoFrame;
	Status.Reset();
}

void FSketchClient::Seek(float NewFrame)
{
	if (!Body.IsValid())
	{
		return;
	}
	FSheet& S = Sheet();
	S.Frame = FMath::Clamp(NewFrame, 0.f, MaxFrame);
	if (EditingTrail())
	{
		const int32 Key=S.Active().KeyAt(S.Frame);
		SelectedHandle=Key>=0 && S.Frame==S.Active().Keys[Key].Frame ? Key : NoHandle;
	}
	// FSceneViewport 默认延到下一次 Tick 才失效。同一帧内切换控制点并拖轴时需要立即拾取新位置。
	if (Viewport) {Viewport->InvalidateHitProxy();}
	Body->SetPosition(S.Frame / FramesPerSecond, false);
	Body->TickAnimation(0, false);
	Body->RefreshBoneTransforms();
	Body->MarkRenderDynamicDataDirty();
	Tip = Body->GetSocketTransform(S.TipBone, RTS_World).TransformPosition(S.TipOffset);
	Invalidate();
}

void FSketchClient::Tick(float DeltaSeconds)
{
	FEditorViewportClient::Tick(DeltaSeconds);
	if (bPlaying)
	{
		float Start, End;
		Sheet().Range(Start,End,MaxFrame);
		End=FMath::Min(MaxFrame,End+2);
		Seek(FMath::Min(End, Sheet().Frame + DeltaSeconds * FramesPerSecond * .2f));
		bPlaying = Sheet().Frame < End;
	}
}

void FSketchClient::Orbit(float NewYaw, float NewPitch, float NewDistance)
{
	Yaw = NewYaw;
	Pitch = FMath::Clamp(NewPitch, -89.9f, 89.9f);
	Distance = FMath::Clamp(NewDistance, 80.f, 2200.f);
	const FRotator Rotation(Pitch,Yaw,0);
	SetViewLocation(Focus - Rotation.Vector()*Distance);
	SetViewRotation(Rotation);
	SetLookAtLocation(Focus);
	Invalidate();
}

bool FSketchClient::ShowSurface(const FArea& D) const
{
	if (D.IsTrail())
	{
		return D.Keys.Num()>=2 && (!bTimed || (Sheet().Frame>=D.Start &&
			(Sheet().Frame<D.Fade || (D.Fade==D.Finish && Sheet().Frame==D.Finish))));
	}
	return !bTimed || (Sheet().Frame > D.Start && Sheet().Frame < D.Fade);
}

void FSketchClient::CancelArea()
{
	Pending.Reset();
	Placing.Reset();
	bRecording=false;
	Status.Reset();
}

void FSketchClient::Select(int32 Index)
{
	CancelArea();
	Sheet().Selected=Index;
	SelectedHandle=NoHandle;
	if (Viewport) {Viewport->InvalidateHitProxy();}
	if (!Sheet().HasArea()) {bChild=false;}
	FirstKey=SecondKey=NoFrame;
	RefreshKeys();
	bTimed=bPlaying=false;
	bHandles=true;
	RefreshList();
	Invalidate();
}

void FSketchClient::RefreshList()
{
	auto Box=List.Pin();
	if (!Box || MaxFrame<=0) {return;}
	Box->ClearChildren();
	FSheet& S=Sheet();
	// 按树序显示，父索引只指向本表中更早的区域。按钮用弱引用，避免页签闭环。
	const TWeakPtr<FSketchClient> Weak=Self;
	TFunction<void(int32,int32)> Append=[&](int32 Parent,int32 Depth)
	{
		for (int32 I=0; I<S.Areas.Num(); ++I)
		{
			if (S.Areas[I].Parent!=Parent) {continue;}
			const FString Label=FString::Printf(TEXT("%s%s%s"),S.IsShown(I)?TEXT(""):TEXT("隐藏 · "),
				Depth?TEXT("└ "):TEXT(""),*S.Areas[I].Name);
			Box->AddSlot().AutoHeight().Padding(FMath::Min(Depth*13,100),1,1,1)
			[SNew(SButton).Text(FText::FromString(Label)).ToolTipText(FText::FromString(S.Areas[I].Purpose))
				.ButtonColorAndOpacity(I==S.Selected?FLinearColor(.03f,.4f,.68f):FLinearColor(.22f,.24f,.27f))
				.OnClicked_Lambda([Weak,I](){if(auto C=Weak.Pin()){C->Select(I);}return FReply::Handled();})];
			Append(I,Depth+1);
		}
	};
	Append(INDEX_NONE,0);
}

void FSketchClient::RemoveSelected(bool bKeepChildren)
{
	Sheet().RemoveTree(bKeepChildren);
	Select(Sheet().Selected);
	SetStatus(TEXT("已删除，可撤销"));
}

void FSketchClient::NewTrail()
{
	FSheet& S=Sheet();
	S.AddArea(EArea::Trail,bChild && S.HasArea()?S.Selected:INDEX_NONE,{},0);
	for (int32 I=S.Active().Parent;I>=0;I=S.Areas[I].Parent) {S.Areas[I].bVisible=true;}
	Select(S.Selected);
	bRecording=true;
	Seek(DrawingFrame(S.Frame));
}

void FSketchClient::PutKey(FVector Point)
{
	FSheet& S=Sheet();
	if (!EditingTrail() || !S.IsShown(S.Selected))
	{
		SetStatus(TEXT("请先显示要编辑的轨迹"));
		return;
	}
	bPlaying=bTimed=false;
	bHandles=true;
	const float Frame=DrawingFrame(S.Frame);
	S.Remember();
	S.Active().SetKey(Frame,Point,MaxFrame);
	FirstKey=SecondKey=NoFrame;
	RefreshKeys();
	Seek(DrawingFrame(Frame+Step));
	// 连续落点时播放头已移到下一帧，刚画的点仍可直接修改。
	SelectedHandle=S.Active().KeyAt(Frame);
	if (Frame==DrawingFrame(MaxFrame) && Step>0) {bRecording=false;}
	Status=TEXT("已记录 ")+FrameLabel(Frame);
}

void FSketchClient::CommitCoordinates()
{
	if (auto Row=CoordinateRow.Pin();Row && Row->HasFocusedDescendants())
	{
		FSlateApplication::Get().ClearKeyboardFocus(EFocusCause::Mouse);
	}
}

void FSketchClient::StopRecording()
{
	bRecording=false;
	if (EditingTrail() && Sheet().Active().Keys.IsValidIndex(SelectedHandle))
	{
		Seek(Sheet().Active().Keys[SelectedHandle].Frame);
	}
	Status.Reset();
	if (Viewport) {Viewport->InvalidateHitProxy();}
	Invalidate();
}

void FSketchClient::PickKey(float Frame,bool bExtend)
{
	bTimed=bPlaying=bRecording=false;
	bHandles=true;
	if (bExtend && FirstKey!=NoFrame && SecondKey==NoFrame && Frame!=FirstKey)
	{
		SecondKey=Frame;
	}
	else {FirstKey=Frame; SecondKey=NoFrame;}
	Status.Reset();
	Seek(Frame);
}

void FSketchClient::FillKeys()
{
	if (FirstKey==NoFrame || SecondKey==NoFrame)
	{
		SetStatus(TEXT("请依次点两个帧号，再补中间帧"));
		return;
	}
	FSheet& S=Sheet();
	FArea Next=S.Active();
	const int32 Count=Next.FillBetween(FirstKey,SecondKey,FillInterval);
	if (!Count) {SetStatus(TEXT("这两点之间没有缺帧")); return;}
	S.Remember();
	S.Active()=MoveTemp(Next);
	Seek(S.Frame);
	RefreshKeys();
	SetStatus(FString::Printf(TEXT("已补 %d 个点，手绘点保持原位"),Count));
}

void FSketchClient::DeleteKey()
{
	FSheet& S=Sheet();
	const int32 I=SelectedHandle>=0 ? SelectedHandle : S.Active().KeyAt(S.Frame);
	if (I==INDEX_NONE) {SetStatus(TEXT("请先点要删除的帧号"));return;}
	S.Remember();
	S.Active().DeleteKey(I,MaxFrame);
	Select(S.Selected);
}

void FSketchClient::Smooth()
{
	FSheet& S=Sheet();
	S.Remember();
	FArea& D=S.Active();
	D.bSmooth=!D.bSmooth;
	D.RefreshTrail(MaxFrame);
	SetStatus(D.bSmooth ? TEXT("已平滑整条轨迹，保留手绘点和帧号") : TEXT("已恢复直线连接"));
}

void FSketchClient::RefreshKeys()
{
	auto Box=KeyList.Pin();
	if (!Box) {return;}
	Box->ClearChildren();
	if (!EditingTrail()) {return;}
	const TWeakPtr<FSketchClient> Weak=Self;
	auto Wrap=SNew(SWrapBox).UseAllottedSize(true).InnerSlotPadding(FVector2D(3,3));
	Box->AddSlot().AutoHeight()[Wrap];
	for (const auto& Key:Sheet().Active().Keys)
	{
		const float Frame=Key.Frame;
		const bool bGenerated=Key.bGenerated;
		Wrap->AddSlot()
		[SNew(SButton).ContentPadding(FMargin(6,3)).Text(FText::FromString(FrameLabel(Frame)))
			.ToolTipText(FText::FromString(bGenerated?TEXT("补帧点，拖动转为手绘点"):TEXT("手绘点")))
			.ButtonColorAndOpacity_Lambda([Weak,Frame,bGenerated](){
				if (auto C=Weak.Pin())
				{
					if (C->FirstKey==Frame || C->SecondKey==Frame) {return FLinearColor(.9f,.34f,.06f);}
					if (C->Sheet().Frame==Frame) {return FLinearColor(.1f,.65f,.35f);}
				}
				return bGenerated?FLinearColor(.2f,.23f,.26f):FLinearColor(.04f,.38f,.62f);
			})
			.OnClicked_Lambda([Weak,Frame](){if (auto C=Weak.Pin()){C->PickKey(Frame,true);}return FReply::Handled();})];
	}
}

void FSketchClient::BeginArea(EArea Shape)
{
	CancelArea();
	Placing=Shape;
	bTimed=bPlaying=false;
	bHandles=true;
	const FArea& A=Sheet().HasArea()?Sheet().Active():Sheet().Initial;
	PlaneZ=bChild && Sheet().HasArea() && A.Shape!=EArea::Arc && !A.IsTrail() ? A.Pivot().Z : Sheet().PreviewOffset.Z;
	if (FMath::Abs(Pitch)<20) {Orbit(Yaw,-46,Distance);}
	Status= Shape==EArea::Polygon ? TEXT("依次点地面，再按完成闭合") :
		Shape==EArea::Arc ? TEXT("依次点起点、弧顶和终点") :
		Shape==EArea::Box ? TEXT("依次点矩形两个对角") : TEXT("先点圆心，再点外沿");
}

void FSketchClient::FinishArea()
{
	if (!Placing) { return; }
	const EArea Shape=Placing.GetValue();
	const int32 Need=(Shape==EArea::Polygon || Shape==EArea::Arc)?3:2;
	if (Pending.Num()<Need)
	{
		Status=FString::Printf(TEXT("还需 %d 个点"),Need-Pending.Num());
		return;
	}
	FSheet& S=Sheet();
	S.AddArea(Shape,bChild && S.HasArea()?S.Selected:INDEX_NONE,Pending,Shape==EArea::Column?240:Shape==EArea::Box?90:Shape==EArea::Polygon?40:0);
	if (!S.Active().IsValid())
	{
		S.Restore();
		Pending.Reset();
		SetStatus(TEXT("区域太小或点重合，请重新点选"));
		return;
	}
	if (bChild)
	{
		for (int32 I=S.Active().Parent;I!=INDEX_NONE;I=S.Areas[I].Parent) {S.Areas[I].bVisible=true;}
	}
	Select(S.Selected);
}

struct HSketchPoint final : public HHitProxy
{
	DECLARE_HIT_PROXY();
	explicit HSketchPoint(int32 InHandle) : HHitProxy(HPP_UI), Handle(InHandle) {}
	int32 Handle;
};
IMPLEMENT_HIT_PROXY(HSketchPoint,HHitProxy);

static void EachHandle(const FArea& D,TFunctionRef<void(int32,FVector,const TCHAR*,FLinearColor)> Visit);

void FSketchClient::Draw(const FSceneView* View, FPrimitiveDrawInterface* PDI)
{
	Rect = View->UnscaledViewRect;
	WorldToClip = View->ViewMatrices.GetWorldToClip();
	if (PDI->IsHitTesting())
	{
		const FSheet& S=Sheet();
		if (S.HasArea() && bHandles && !Placing && !bPlaying && !bTimed && S.IsShown(S.Selected))
		{
			EachHandle(S.Active(),[&](int32 Handle,FVector Point,const TCHAR*,FLinearColor){
				PDI->SetHitProxy(new HSketchPoint(Handle));
				PDI->DrawPoint(Point,FLinearColor::White,14.f,SDPG_Foreground);
				PDI->SetHitProxy(nullptr);
			});
		}
		FEditorViewportClient::Draw(View,PDI);
		return;
	}
	FEditorViewportClient::Draw(View,PDI);
	const FLinearColor Grid(.038f,.052f,.078f);
	for (int32 K=-8; K<=8; ++K)
	{
		PDI->DrawLine(FVector(K*50,-400,Sheet().PreviewOffset.Z),FVector(K*50,400,Sheet().PreviewOffset.Z),Grid,SDPG_World);
		PDI->DrawLine(FVector(-400,K*50,Sheet().PreviewOffset.Z),FVector(400,K*50,Sheet().PreviewOffset.Z),Grid,SDPG_World);
	}
	if (!Body.IsValid()) {return;}
	const auto& S=Sheet();
	for (int32 I=0; I<S.Areas.Num(); ++I)
	{
		if (S.IsShown(I) && ShowSurface(S.Areas[I])) { DrawArea(S.Areas[I],I,PDI,View); }
	}
	for (int32 I=0; I<Pending.Num(); ++I)
	{
		PDI->DrawPoint(Pending[I],FLinearColor::Yellow,11,SDPG_Foreground);
		if (I) {PDI->DrawLine(Pending[I-1],Pending[I],FLinearColor::Yellow,SDPG_Foreground,2);}
	}
}

void FSketchClient::DrawArea(const FArea& D,int32 Index,FPrimitiveDrawInterface* PDI,const FSceneView* View)
{
	const FSheet& S=Sheet();
	const bool bRing=D.Shape==EArea::Ring;
	// 预览进度只裁切弧面或扩张半径，草图控制点始终保留在完整轮廓上。
	if (D.IsTrail() && D.Keys.Num()<2) {return;}
	const float Progress = bTimed ? FMath::Clamp((S.Frame-D.Start)/(D.Finish-D.Start),0.f,1.f) : 1;
	const float Light = bTimed && D.Fade>D.Finish ? FMath::Clamp((D.Fade-S.Frame)/(D.Fade-D.Finish),0.f,1.f) : 1;
	const FLinearColor Tint=(Index==S.Selected ? FLinearColor(.1f,.78f,1.f) :
		FLinearColor::MakeFromHSV8(uint8(148+Index*60),157,224))*Light;
	if (!D.IsBand())
	{
		TArray<FVector> Base;
		const FVector A=D.Points[0], B=D.Points[1];
		if (D.Shape==EArea::Polygon) {Base=D.Outline;}
		else if (D.Shape==EArea::Box) {Base={A,FVector(A.X,B.Y,A.Z),B,FVector(B.X,A.Y,A.Z)};}
		else
		{
			for (int32 I=0; I<48; ++I)
			{
				Base.Add(A+(B-A).RotateAngleAxis(I*7.5,FVector::UpVector));
			}
		}
		const FVector H(0,0,D.Height*Progress);
		for (int32 I=0; I<Base.Num(); ++I)
		{
			const FVector P=Base[I], Q=Base[(I+1)%Base.Num()];
			PDI->DrawLine(P,Q,Tint,SDPG_World,2);
			if (D.Height>0)
			{
				PDI->DrawLine(P+H,Q+H,Tint,SDPG_World,2);
				if (D.Shape!=EArea::Column || I%6==0)
				{
					PDI->DrawLine(P,P+H,Tint,SDPG_World,1.5f);
				}
			}
		}
		return;
	}
	FBand Band;
	if (!D.IsTrail() && (!Band.Fit(D,bRing) || D.Width>=Band.Radius)) {return;}
	const float Scale = bRing ? Progress : 1;
	const int32 TextureSteps=FMath::CeilToInt(Columns * D.Repeat * 2);
	// 逐段穿过每个手绘点。即使绕回相同坐标，U 也按帧号递增，播放头停在当前帧。
	TArray<float> Samples;
	if (D.IsTrail())
	{
		const float Head=bTimed ? FMath::Min(S.Frame,D.Finish) : D.Finish;
		const float Span=D.Finish-D.Start;
		float Previous=D.Start;
		Samples.Add(0);
		for (const auto& K:D.Keys)
		{
			if (K.bGenerated || K.Frame<=Previous) {continue;}
			const float End=FMath::Min(K.Frame,Head);
			const int32 Steps=FMath::Max(6,FMath::CeilToInt(TextureSteps*(End-Previous)/Span));
			for (int32 I=1; I<=Steps; ++I)
			{
				Samples.Add(FMath::Clamp((FMath::Lerp(Previous,End,float(I)/Steps)-D.Start)/Span,0.f,1.f));
			}
			if (End>=Head) {break;}
			Previous=End;
		}
		PDI->DrawPoint(D.Evaluate(Head),Tint,8,SDPG_Foreground);
		if (Head<=D.Start) {return;}
	}
	else
	{
		for (int32 I=0; I<=TextureSteps; ++I) {Samples.Add(float(I)/TextureSteps*(bRing?1:Progress));}
	}
	// 按灰度分组并使用 UE 编辑器的无光照着色代理，遮罩的空白格不产生三角形。
	TUniquePtr<FDynamicMeshBuilder> Groups[8];
	FVector Last[2]{};
	for (int32 I=0; I<Samples.Num(); ++I)
	{
		const float U=Samples[I];
		const double Width=D.Width*(bRing?1:FMath::Sin(UE_DOUBLE_PI*U));
		FVector Outer,Inner;
		if (D.IsTrail())
		{
			Outer=D.Evaluate(FMath::Lerp(D.Start,D.Finish,U));
			// 手绘的是亮刃外沿。带宽向角色竖轴内收，时间跨度和空间弧长互不约束。
			const FVector Radial=(Outer-S.PreviewOffset).GetSafeNormal2D();
			Inner=Outer-Radial*Width;
		}
		else
		{
			Outer=Band.Position(U,(1-Scale)*Band.Radius);
			Inner=Band.Position(U,(1-Scale)*Band.Radius+Width*Scale);
		}
		if (I && bOutline)
		{
			PDI->DrawLine(Last[0],Outer,Tint,SDPG_World,2);
			PDI->DrawLine(Last[1],Inner,Tint,SDPG_World,1);
			if (!(I%8)) {PDI->DrawLine(Outer,Inner,Tint*.5f,SDPG_World);}
		}
		else if (I)
		{
			const float Mid=(U+Samples[I-1])*.5f;
			for (int32 J=0; J<Rows; ++J)
			{
				const float V=(J+.5f)/Rows;
				const float Value=bTexture?D.Sample(Mid,V):1;
				if (Value<.03f) {continue;}
				const int32 Group=FMath::Clamp(FMath::RoundToInt(7*Value*(1-V*.87f)),0,7);
				if (!Groups[Group]) {Groups[Group]=MakeUnique<FDynamicMeshBuilder>(View->GetFeatureLevel());}
				auto& Builder=*Groups[Group];
				auto Add=[&](FVector A,FVector B,int32 Row){
					return Builder.AddVertex(FVector3f(FMath::Lerp(A,B,double(Row)/Rows)),FVector2f(0,0),
						FVector3f(1,0,0),FVector3f(0,1,0),FVector3f(0,0,1),FColor::White);
				};
				const int32 A=Add(Last[0],Last[1],J), B=Add(Outer,Inner,J);
				const int32 E=Add(Outer,Inner,J+1), F=Add(Last[0],Last[1],J+1);
				Builder.AddTriangle(A,B,E);
				Builder.AddTriangle(A,E,F);
			}
		}
		Last[0]=Outer;
		Last[1]=Inner;
	}
	for (int32 I=0; I<8; ++I)
	{
		if (!Groups[I]) {continue;}
		const FLinearColor Color=FMath::Lerp(Tint*FLinearColor(.08f,.23f,.88f),Tint+FLinearColor(.55f,.24f,.12f)*Light,FMath::Pow(I/7.f,2.f));
		auto* Proxy=new FDynamicColoredMaterialRenderProxy(GEngine->LevelColorationUnlitMaterial->GetRenderProxy(),Color);
		PDI->RegisterDynamicResource(Proxy);
		Groups[I]->Draw(PDI,FMatrix::Identity,Proxy,SDPG_World,true,false);
	}
}

FVector2D FSketchClient::Project(FVector World, FVector2D Size) const
{
	FVector2D Pixel;
	if (Rect.IsEmpty() || !FSceneView::ProjectWorldToScreen(World, Rect, WorldToClip, Pixel))
	{
		return FVector2D(-10000,-10000);
	}
	return (Pixel-FVector2D(Rect.Min))*Size/FVector2D(Rect.Size());
}

FVector FSketchClient::Cursor(FVector2D Pixel, FVector2D Size, FVector Base) const
{
	// 保留 Slate 的亚像素坐标。引擎的整像素拾取在远距离和斜视时会跳格。
	const FVector2D UV = Pixel/Size;
	const FVector4 NearH = WorldToClip.Inverse().TransformFVector4(FVector4(2*UV.X-1,1-2*UV.Y,1,1));
	const FVector Eye = GetViewLocation();
	const FVector Ray = (FVector(NearH)/NearH.W-Eye).GetSafeNormal();
	// 斜视时在等高平面拖动，侧视时沿与屏幕平行的平面拖动。
	const FVector N = FMath::Abs(Pitch) < 20 ? GetViewRotation().Vector() : FVector::UpVector;
	return FMath::Abs(Ray|N) < .01 ? Base : Eye + Ray * (((Base-Eye)|N) / (Ray|N));
}

// 点位绘制与拾取使用同一组锚点。负编号 -1 移动整组，-2 拉高体积。
static void EachHandle(const FArea& D,TFunctionRef<void(int32,FVector,const TCHAR*,FLinearColor)> Visit)
{
	const FLinearColor Green(.18f,1,.52f), Blue(.22f,.8f,1), Orange(1,.39f,.24f);
	if (D.IsTrail())
	{
		for (int32 I=0; I<D.Keys.Num(); ++I)
		{
			const auto& K=D.Keys[I];
			const FString Label=K.bGenerated?FString():FrameLabel(K.Frame);
			Visit(I,K.Position,*Label,K.bGenerated?FLinearColor(.56f,.63f,.72f):Blue);
		}
		if (D.Keys.Num()<2) {return;}
	}
	else if (D.Shape==EArea::Polygon)
	{
		for (int32 I=0; I<D.Outline.Num(); ++I) {Visit(I,D.Outline[I],TEXT(""),Blue);}
	}
	else if (D.Shape==EArea::Arc)
	{
		Visit(0,D.Points[0],TEXT("起点"),Green);
		Visit(1,D.Points[1],TEXT("弧顶"),Blue);
		Visit(2,D.Points[2],TEXT("终点"),Orange);
	}
	else if (D.Shape==EArea::Box)
	{
		Visit(0,D.Points[0],TEXT("角点"),Blue);
		Visit(1,D.Points[1],TEXT("对角"),Orange);
	}
	else { Visit(1,D.Points[1],TEXT("半径"),Blue); }
	Visit(-1,D.Pivot(),TEXT("移动"),Green);
	if (!D.IsBand() && D.Height>0) { Visit(-2,D.Pivot()+FVector(0,0,D.Height),TEXT("高度"),Orange); }
}

bool FSketchClient::SelectedPosition(FVector& Out) const
{
	const FSheet& S=Sheet();
	if (SelectedHandle==NoHandle || !S.HasArea() || Placing || bTimed || bPlaying ||
		!bHandles || !S.IsShown(S.Selected)) {return false;}
	const FArea& D=S.Active();
	if (SelectedHandle<0)
	{
		Out=D.Pivot();
		if (SelectedHandle==-2) {Out.Z+=D.Height;}
	}
	else if (D.IsTrail())
	{
		if (!D.Keys.IsValidIndex(SelectedHandle)) {return false;}
		Out=D.Keys[SelectedHandle].Position;
	}
	else if (D.Shape==EArea::Polygon) {Out=D.Outline[SelectedHandle];}
	else {Out=D.Points[SelectedHandle];}
	return true;
}

void FSketchClient::MoveOnAxis(int32 Axis,double Value,bool bRemember)
{
	FVector Point;
	if (!SelectedPosition(Point) || (SelectedHandle==-2 && Axis!=2) || Point[Axis]==Value) {return;}
	if (!FMath::IsFinite(Value) || FMath::Abs(Value)>100000)
	{
		SetStatus(TEXT("坐标需在 ±100000 cm 内"));
		return;
	}
	FSheet& S=Sheet();
	if (bRemember)
	{
		S.Remember();
		if (bRecording) {StopRecording();}
	}
	Status.Reset();
	if (Axis==2 && SelectedHandle>=0 && S.Active().Shape!=EArea::Arc && !EditingTrail())
	{
		// 底面共面，拖半径点、角点或多边形顶点的 Z 时整体抬升。
		S.TranslateTree(FVector(0,0,Value-Point.Z));
	}
	else
	{
		Point[Axis]=Value;
		S.Move(SelectedHandle,Point);
	}
	if (bRemember)
	{
		if (EditingTrail()) {RefreshKeys();}
		if (Viewport) {Viewport->InvalidateHitProxy();}
	}
	Invalidate();
}

FLinearColor FSketchClient::AxisColor(int32 Axis)
{
	const FLinearColor Colors[]={FLinearColor(1,.075f,.055f),FLinearColor(.13f,.94f,.12f),FLinearColor(.095f,.36f,1)};
	return Colors[Axis];
}

UE::Widget::EWidgetMode FSketchClient::GetWidgetMode() const
{
	FVector P;
	return Body.IsValid() && SelectedPosition(P) ? UE::Widget::WM_Translate : UE::Widget::WM_None;
}

FVector FSketchClient::GetWidgetLocation() const
{
	FVector P=FVector::ZeroVector;
	if (Body.IsValid()) {SelectedPosition(P);}
	return P;
}

EAxisList::Type FSketchClient::Pick(FVector2D Pixel,FVector2D Size,int32& OutHandle)
{
	OutHandle=NoHandle;
	const auto& S=Sheet();
	if (!Viewport || !S.HasArea() || !S.IsShown(S.Selected) || !bHandles || bTimed || bPlaying || Placing) {return EAxisList::None;}
	const FVector2D Screen=Pixel*FVector2D(Viewport->GetSizeXY())/Size;
	HHitProxy* Hit=Viewport->GetHitProxy(FMath::RoundToInt(Screen.X),FMath::RoundToInt(Screen.Y));
	// Slate 标记覆盖在手柄上方，近处优先点选标记。重叠帧可用下方帧号精确选中。
	double Best=Hit && Hit->IsA(HWidgetAxis::StaticGetType()) ? 7. : 12.;
	EachHandle(S.Active(),[&](int32 I,FVector P,const TCHAR*,FLinearColor){
		const double DistanceToPoint=(Project(P,Size)-Pixel).Size();
		if (DistanceToPoint<Best || (I==SelectedHandle && DistanceToPoint<7 && FMath::IsNearlyEqual(DistanceToPoint,Best,.5)))
		{
			Best=DistanceToPoint;
			OutHandle=I;
		}
	});
	if (OutHandle!=NoHandle) {return EAxisList::None;}
	if (!Hit || (!Hit->IsA(HSketchPoint::StaticGetType()) && !Hit->IsA(HWidgetAxis::StaticGetType())))
	{
		// 视口中的文字也可直接选中，尤其适用于标记靠近、只露出帧号的情况。
		EachHandle(S.Active(),[&](int32 I,FVector P,const TCHAR* Label,FLinearColor){
			if (!*Label || (S.Active().IsTrail() && I>=0 && S.Active().Keys.Num()>36 && I!=SelectedHandle)) {return;}
			const FVector2D Offset=Pixel-Project(P,Size);
			if (Offset.X>=8 && Offset.X<12+11*FCString::Strlen(Label) && FMath::Abs(Offset.Y)<10) {OutHandle=I;}
		});
		return EAxisList::None;
	}
	if (Hit->IsA(HSketchPoint::StaticGetType()))
	{
		const int32 Index=static_cast<HSketchPoint*>(Hit)->Handle;
		EachHandle(S.Active(),[&](int32 I,FVector P,const TCHAR*,FLinearColor){
			if (I==Index && (Project(P,Size)-Pixel).Size()<18) {OutHandle=I;}
		});
	}
	else if (Hit->IsA(HWidgetAxis::StaticGetType()))
	{
		const auto* AxisHit=static_cast<HWidgetAxis*>(Hit);
		if (!AxisHit->bDisabled && AxisHit->Axis!=EAxisList::Screen && (SelectedHandle!=-2 || (AxisHit->Axis&EAxisList::Z)))
		{
			return AxisHit->Axis;
		}
	}
	return EAxisList::None;
}

void FSketchClient::DragWidget(EAxisList::Type Axis,FVector Origin,FVector2D Delta,bool& bMoved)
{
	FVector Point;
	if (!SelectedPosition(Point)) {return;}
	SetCurrentWidgetAxis(Axis);
	Widget->SetDragging(true);
	FSceneViewFamilyContext Family(FSceneViewFamily::ConstructionValues(Viewport,GetScene(),EngineShowFlags).SetRealtimeUpdate(IsRealtime()));
	FSceneView* View=CalcSceneView(&Family);
	FVector Movement(Delta.X,-Delta.Y,0),Drag,Scale;
	FRotator Rotation;
	// 使用 UE 资产编辑器的投影和网格吸附。整段拖动相对于按下位置，避免小步移动被每次取整吃掉。
	MouseDeltaTracker->ConvertMovementDeltaToDragRot(View,this,Movement,Drag,Rotation,Scale);
	const FVector Target=Origin+Drag;
	for (int32 I=0;I<3;++I)
	{
		if (!(Axis & (1<<I)) || (SelectedHandle==-2 && I!=2) || FMath::IsNearlyEqual(Point[I],Target[I])) {continue;}
		MoveOnAxis(I,Target[I],!bMoved);
		bMoved=true;
	}
}

void FSketchClient::EndDrag()
{
	Widget->SetDragging(false);
	if (Viewport) {Viewport->InvalidateHitProxy();}
	SetCurrentWidgetAxis(EAxisList::None);
	Invalidate();
}

int32 SSketchHandles::OnPaint(const FPaintArgs&, const FGeometry& G, const FSlateRect&, FSlateWindowElementList& Out,
	int32 Layer, const FWidgetStyle&, bool) const
{
	const auto C = Weak.Pin();
	if (!C || !C->bHandles || C->bPlaying || C->MaxFrame <= 0)
	{
		return Layer;
	}
	const FSheet& S = C->Sheet();
	auto Marker = [&](FVector P, const TCHAR* Text, FLinearColor Color, float Radius)
	{
		const FVector2f At(C->Project(P,G.GetLocalSize()));
		const auto Box = G.ToPaintGeometry(FVector2f(Radius*2),FSlateLayoutTransform(At-FVector2f(Radius)));
		FSlateDrawElement::MakeBox(Out,Layer,Box,FCoreStyle::Get().GetBrush("WhiteBrush"),ESlateDrawEffect::None,Color);
		const auto Shadow = G.ToPaintGeometry(FVector2f(62,20),FSlateLayoutTransform(At+FVector2f(11,-9)));
		FSlateDrawElement::MakeText(Out,Layer,Shadow,FString(Text),FCoreStyle::GetDefaultFontStyle("Bold",11),ESlateDrawEffect::None,FLinearColor::Black);
		const auto Label = G.ToPaintGeometry(FVector2f(62,20),FSlateLayoutTransform(At+FVector2f(10,-10)));
		FSlateDrawElement::MakeText(Out,Layer+1,Label,FString(Text),FCoreStyle::GetDefaultFontStyle("Bold",11),ESlateDrawEffect::None,Color);
	};
	Marker(C->Tip,TEXT("剑尖"),FLinearColor(1,.8f,.16f),4);
	if (C->bTimed) { return Layer+1; }
	if (!C->Placing && S.HasArea() && S.IsShown(S.Selected))
	{
		EachHandle(S.Active(),[&](int32 I,FVector P,const TCHAR* Text,FLinearColor Color){
			if (I>=0 && S.Active().IsTrail())
			{
				const auto& K=S.Active().Keys[I];
				if (I==C->SelectedHandle || K.Frame==C->FirstKey || K.Frame==C->SecondKey)
				{
					Marker(P,*FrameLabel(K.Frame),FLinearColor(1,.42f,.1f),7);
					return;
				}
				if (K.bGenerated || S.Active().Keys.Num()>36) {Marker(P,TEXT(""),Color,K.bGenerated?4.f:5.f); return;}
			}
			Marker(P,Text,Color,6);
		});
	}
	for (int32 I=0; I<S.Areas.Num(); ++I)
	{
		if (I!=S.Selected && S.IsShown(I) && C->ShowSurface(S.Areas[I]))
		{
			const auto& D=S.Areas[I];
			const FVector At=D.Pivot()+FVector(0,0,D.Height);
			if ((At-S.Active().Pivot()).Size()>5) {Marker(At,*D.Name,FLinearColor(.8f,.86f,.98f),3);}
		}
	}
	return Layer+1;
}

FReply SSketchHandles::OnMouseButtonDown(const FGeometry& G, const FPointerEvent& E)
{
	const auto C = Weak.Pin();
	if (!C || C->Rect.IsEmpty() || C->MaxFrame <= 0 || Button.IsValid())
	{
		return FReply::Handled();
	}
	C->CommitCoordinates();
	Press = G.AbsoluteToLocal(E.GetScreenSpacePosition());
	Handle = FSketchClient::NoHandle;
	Axis=EAxisList::None;
	bMoved=false;
	Button = E.GetEffectingButton();
	if (Button==EKeys::LeftMouseButton && C->Placing)
	{
		if (FMath::Abs(C->Pitch)<20)
		{
			C->Status=TEXT("划区请先切到顶视或斜俯");
			Button=EKeys::Invalid;
			return FReply::Handled();
		}
		C->Pending.Add(C->Cursor(Press,G.GetLocalSize(),FVector(0,0,C->PlaneZ)));
		if (*C->Placing!=EArea::Polygon && C->Pending.Num()==(*C->Placing==EArea::Arc?3:2)) {C->FinishArea();}
		Button=EKeys::Invalid;
		return FReply::Handled();
	}
	if (Button == EKeys::LeftMouseButton && C->bHandles && !C->bTimed && !C->bPlaying && C->Sheet().HasArea() && C->Sheet().IsShown(C->Sheet().Selected))
	{
		// 手动跳到空帧时，前一帧可能只差几个像素。首击按指定帧放置，避免误拾上一帧。
		const bool bForcePlace=C->bRecording && (E.IsControlDown() || C->SelectedHandle==FSketchClient::NoHandle);
		if (!bForcePlace) {Axis=C->Pick(Press,G.GetLocalSize(),Handle);}
		if (Axis!=EAxisList::None && C->SelectedPosition(Origin))
		{
			Handle=C->SelectedHandle;
			C->StopRecording();
			C->SetCurrentWidgetAxis(Axis);
			return FReply::Handled().CaptureMouse(SharedThis(this));
		}
		if (Handle!=FSketchClient::NoHandle)
		{
			C->SelectedHandle=Handle;
			if (Handle>=0 && C->EditingTrail()) {C->PickKey(C->Sheet().Active().Keys[Handle].Frame,true);}
			else {C->StopRecording();}
			if (!C->SelectedPosition(Origin)) {Button=EKeys::Invalid;return FReply::Handled();}
			C->Status.Reset();
			Anchor=C->Cursor(Press,G.GetLocalSize(),Origin);
			bVertical=Handle==-2 || E.IsShiftDown();
		}
		else if (C->bRecording && C->EditingTrail())
		{
			C->Seek(C->DrawingFrame(C->Sheet().Frame));
			C->PutKey(C->Cursor(Press,G.GetLocalSize(),C->Tip));
			Button=EKeys::Invalid;
			return FReply::Handled();
		}
	}
	return FReply::Handled().CaptureMouse(SharedThis(this));
}

FReply SSketchHandles::OnMouseMove(const FGeometry& G, const FPointerEvent& E)
{
	const auto C = Weak.Pin();
	if (C && !HasMouseCapture())
	{
		FVector Point;
		if (C->SelectedPosition(Point))
		{
			const FVector2D Local=G.AbsoluteToLocal(E.GetScreenSpacePosition());
			int32 HitHandle;
			const EAxisList::Type Hover=(C->Project(Point,G.GetLocalSize())-Local).Size()<150 ?
				C->Pick(Local,G.GetLocalSize(),HitHandle) : EAxisList::None;
			if (Hover!=C->GetCurrentWidgetAxis()) {C->SetCurrentWidgetAxis(Hover); C->Invalidate(false,false);}
		}
	}
	if (C && HasMouseCapture() && Button.IsValid())
	{
		const FVector2D Pos = G.AbsoluteToLocal(E.GetScreenSpacePosition());
		const FVector2D Delta = Pos-Press;
		if (Handle != FSketchClient::NoHandle)
		{
			if (Axis!=EAxisList::None)
			{
				C->DragWidget(Axis,Origin,Delta*FVector2D(C->Viewport->GetSizeXY())/FVector2D(G.GetLocalSize()),bMoved);
				return FReply::Handled();
			}
			if (!bMoved)
			{
				if (Delta.SizeSquared()<9.) {return FReply::Handled();}
				bMoved=true;
				C->Sheet().Remember();
			}
			const FVector Change = bVertical ? FVector(0,0,-Delta.Y*C->Distance/G.GetLocalSize().X)
				: C->Cursor(Pos,G.GetLocalSize(),Origin)-Anchor;
			C->Sheet().Move(Handle, Origin + Change);
			C->Invalidate();
		}
		else
		{
			if (Button == EKeys::MiddleMouseButton)
			{
				const FRotationMatrix Rot(C->GetViewRotation());
				C->Focus += (Rot.GetUnitAxis(EAxis::Z)*Delta.Y - Rot.GetUnitAxis(EAxis::Y)*Delta.X)*C->Distance/G.GetLocalSize().X;
				C->Orbit(C->Yaw,C->Pitch,C->Distance);
			}
			else if (Button == EKeys::LeftMouseButton || Button == EKeys::RightMouseButton)
			{
				// 与 UE 视口一样取屏幕鼠标增量。屏幕向下为正，视角抬头为正。
				const FVector2D Mouse = E.GetCursorDelta();
				const float Sensitivity = GetDefault<ULevelEditorViewportSettings>()->MouseSensitivty;
				C->Orbit(C->Yaw + Mouse.X * Sensitivity, C->Pitch - Mouse.Y * Sensitivity, C->Distance);
			}
			Press = Pos;
		}
	}
	return FReply::Handled();
}

FReply SSketchHandles::OnMouseWheel(const FGeometry&, const FPointerEvent& E)
{
	if (auto C = Weak.Pin())
	{
		C->Orbit(C->Yaw,C->Pitch,C->Distance*FMath::Pow(.88f,E.GetWheelDelta()));
	}
	return FReply::Handled();
}

void SSketchHandles::OnMouseLeave(const FPointerEvent& E)
{
	if (auto C=Weak.Pin(); C && !HasMouseCapture()) {C->SetCurrentWidgetAxis(EAxisList::None);}
	SLeafWidget::OnMouseLeave(E);
}

void SSketchHandles::OnMouseCaptureLost(const FCaptureLostEvent&)
{
	if (auto C=Weak.Pin(); C && Axis!=EAxisList::None) {C->EndDrag();}
	Button=EKeys::Invalid;
	Axis=EAxisList::None;
}

FReply SSketchHandles::OnMouseButtonUp(const FGeometry&, const FPointerEvent& E)
{
	if (E.GetEffectingButton() == Button)
	{
		if (auto C=Weak.Pin(); C && bMoved && C->EditingTrail()) {C->RefreshKeys();}
		Button = EKeys::Invalid;
		if (auto C=Weak.Pin();C && Handle!=FSketchClient::NoHandle) {C->EndDrag();}
		Axis=EAxisList::None;
		return FReply::Handled().ReleaseMouseCapture();
	}
	return FReply::Handled();
}
}
