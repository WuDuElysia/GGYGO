/** @file SketchViewport.h @brief 隔离的动画预览、三维编辑与时间轴。 */
#pragma once

#include "SketchModel.h"
#include "SEditorViewport.h"
#include "PreviewScene.h"
#include "Widgets/SLeafWidget.h"

namespace GGYGO::FXSketch
{
class FSketchClient final : public FEditorViewportClient
{
public:
	FSketchClient(TSharedRef<FPreviewScene> InScene, const TSharedRef<SEditorViewport>& Owner);
	virtual void Draw(const FSceneView* View, FPrimitiveDrawInterface* PDI) override;
	using FEditorViewportClient::Draw;
	virtual FLinearColor GetBackgroundColor() const override { return FLinearColor(.018f,.026f,.046f); }
	virtual void Tick(float DeltaSeconds) override;
	void DiscoverActions();
	bool Open(int32 Which);
	/** @brief 在选中轨迹的当前十分之一帧刻度落点，独立于动画播放状态。 */
	void PutKey(FVector Point);
	void PickKey(float Frame,bool bExtend);
	void FillKeys();
	void DeleteKey();
	void Smooth();
	void NewTrail();
	void RefreshKeys();
	void RemoveSelected(bool bKeepChildren);
	bool EditingTrail() const { return Sheet().HasArea() && Sheet().Active().IsTrail(); }
	float Step=4.f;
	float FillInterval=.2f;
	static constexpr float NoFrame=-1.f;
	float FirstKey=NoFrame, SecondKey=NoFrame;
	bool bRecording=false;
	TWeakPtr<SVerticalBox> KeyList;
	// 只在当前选区内有效。按帧点随时间轴选取，换区和撤销时清空。
	static constexpr int32 NoHandle=-3;
	int32 SelectedHandle=NoHandle;
	bool SelectedPosition(FVector& Out) const;
	/** @brief 拖动和数值框共享的轴约束。平面图形的 Z 控制整个底面。 */
	void MoveOnAxis(int32 Axis,double Value,bool bRemember);
	static FLinearColor AxisColor(int32 Axis);
	virtual UE::Widget::EWidgetMode GetWidgetMode() const override;
	virtual FVector GetWidgetLocation() const override;
	virtual FMatrix GetWidgetCoordSystem() const override {return FMatrix::Identity;}
	virtual ECoordSystem GetWidgetCoordSystemSpace() const override {return COORD_World;}
	/** @brief 仅取编辑器拾取的当前点和原生移动手柄，不选预览场景中的 Actor。 */
	EAxisList::Type Pick(FVector2D Pixel,FVector2D Size,int32& OutHandle);
	void DragWidget(EAxisList::Type Axis,FVector Origin,FVector2D Delta,bool& bMoved);
	void EndDrag();
	void StopRecording();
	void CommitCoordinates();
	TWeakPtr<SHorizontalBox> CoordinateRow;
	/** @brief 时间轴手动切到空帧可直接落点，已有帧进入选点。播放和自动步进不改变工具模式。 */
	void Scrub(float NewFrame);
	float DrawingFrame(float Frame) const;
	void Seek(float NewFrame);
	void Orbit(float NewYaw, float NewPitch, float NewDistance);
	bool ShowSurface(const FArea& D) const;
	void BeginArea(EArea Shape);
	void FinishArea();
	void CancelArea();
	void Select(int32 Index);
	void RefreshList();
	void DrawArea(const FArea& D, int32 Index, FPrimitiveDrawInterface* PDI, const FSceneView* View);
	TOptional<EArea> Placing;
	TArray<FVector> Pending;
	bool bChild = true;
	float PlaneZ = 0;
	TWeakPtr<SVerticalBox> List;
	TWeakPtr<FSketchClient> Self;
	FVector2D Project(FVector World, FVector2D Size) const;
	FVector Cursor(FVector2D Pixel, FVector2D Size, FVector Base) const;
	void SetStatus(FString Text) { Status = MoveTemp(Text); Invalidate(); }

	// 页签持有每个动作的独立草图和撤销栈，按需加载选中动画。
	TArray<FSheet> Sheets;
	TArray<TSharedPtr<FString>> Actions;
	int32 Current = 0;
	FSheet& Sheet() { return Sheets[Current]; }
	const FSheet& Sheet() const { return Sheets[Current]; }
	float MaxFrame = 0;
	float Distance = 675, Yaw = 120, Pitch = -42;
	bool bPlaying = false, bTimed = false, bOutline = false, bTexture = true, bHandles = true;
	FString Status;
	FVector Focus = FVector(0,30,70);
	FVector Tip = FVector::ZeroVector;
	FIntRect Rect{0,0,0,0};
	FMatrix WorldToClip = FMatrix::Identity;

private:
	TSharedRef<FPreviewScene> Scene;
	// 场景强持有组件，切换样例时沿用该组件并更换只读预览资源。
	TWeakObjectPtr<USkeletalMeshComponent> Body;
};

class SSketchViewport final : public SEditorViewport
{
public:
	SLATE_BEGIN_ARGS(SSketchViewport) {}
	SLATE_END_ARGS()
	void Construct(const FArguments&);
	virtual TSharedRef<FEditorViewportClient> MakeEditorViewportClient() override;
	virtual void PopulateViewportOverlays(TSharedRef<SOverlay> Overlay) override;
	TSharedPtr<FSketchClient> Sketch;
};

class SSketchHandles final : public SLeafWidget
{
public:
	SLATE_BEGIN_ARGS(SSketchHandles) {}
	SLATE_END_ARGS()
	void Construct(const FArguments&, TSharedRef<FSketchClient> InClient) { Weak = InClient; SetClipping(EWidgetClipping::ClipToBounds); }
	virtual FVector2D ComputeDesiredSize(float) const override { return FVector2D(100,100); }
	virtual int32 OnPaint(const FPaintArgs&, const FGeometry&, const FSlateRect&, FSlateWindowElementList&, int32, const FWidgetStyle&, bool) const override;
	virtual FReply OnMouseButtonDown(const FGeometry&, const FPointerEvent&) override;
	virtual FReply OnMouseMove(const FGeometry&, const FPointerEvent&) override;
	virtual FReply OnMouseWheel(const FGeometry&, const FPointerEvent&) override;
	virtual FReply OnMouseButtonUp(const FGeometry&, const FPointerEvent&) override;
	virtual void OnMouseCaptureLost(const FCaptureLostEvent&) override;
	virtual void OnMouseLeave(const FPointerEvent& E) override;
private:
	TWeakPtr<FSketchClient> Weak;
	FKey Button;
	int32 Handle = FSketchClient::NoHandle;
	EAxisList::Type Axis=EAxisList::None;
	FVector Origin, Anchor;
	FVector2D Press;
	bool bVertical = false, bMoved = false;
};
}
