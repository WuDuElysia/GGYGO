/** @file SketchModel.h @brief 草绘几何、时间标尺与可涂写的灰度遮罩。仅供独立编辑器视口使用。 */
#pragma once

#include "CoreMinimal.h"

namespace GGYGO::FXSketch
{
constexpr int32 Columns = 64;
constexpr int32 Rows = 24;
constexpr float FramesPerSecond = 60.f;

// 草绘键和插值区间按十分之一帧对齐。播放取样仍按实际时间连续进行。
inline int32 FrameTicks(float Frame) {return FMath::RoundToInt(Frame*10.f);}
inline float SnapFrame(float Frame) {return FrameTicks(Frame)/10.f;}
inline FString FrameLabel(float Frame)
{
	const int32 Ticks=FrameTicks(Frame);
	return Ticks%10 ? FString::Printf(TEXT("F%d.%d"),Ticks/10,Ticks%10) : FString::Printf(TEXT("F%d"),Ticks/10);
}

struct FDraft
{
	FVector Points[3]{};
	float Width = 40;
	float Repeat = 1;
	float Start = 0;
	float Finish = 0;
	float Fade = 0;
	TArray<uint8> Mask;

	/** @brief 恢复白色遮罩或带有齿尖的示例，横向沿弧、纵向从外至内。 */
	void Fill(bool bPattern);
	/** @brief 比例坐标下的明度，U 依照平铺数循环。 */
	float Sample(float U, float V) const;
};

struct FBand
{
	FVector Center, X, Y;
	double Radius = 0;
	double Angle = 0;

	/** @brief 用三个有序外沿点定圆，或用圆心和半径点确定水平圆环。退化时不生成网格。 */
	bool Fit(const FDraft& Draft, bool bRing);
	FVector Position(double U, double Inset) const;
};

enum class EArea : uint8 { Arc, Ring, Column, Box, Polygon, Trail };

struct FTrailKey
{
	float Frame;
	FVector Position;
	// 插帧点随两侧手绘点重新计算，手动移动后成为新的手绘点。
	bool bGenerated = false;
};

struct FArea : FDraft
{
	EArea Shape = EArea::Arc;
	FString Name, Purpose;
	int32 Parent = INDEX_NONE;
	bool bVisible = true;
	float Height = 0;
	TArray<FVector> Outline;
	TArray<FTrailKey> Keys;
	bool bSmooth = false;
	bool IsTrail() const { return Shape==EArea::Trail; }
	int32 KeyAt(float Frame) const;
	/** @brief 按 60 Hz 帧号在手绘点之间求值，平滑曲线始终穿过原点位。 */
	FVector Evaluate(float Frame) const;
	void RefreshTrail(float Last);
	void SetKey(float Frame, FVector Point, float Last);
	int32 FillBetween(float From, float To, float Interval);
	void DeleteKey(int32 Index, float Last);
	FVector Pivot() const;
	bool IsBand() const { return Shape==EArea::Arc || Shape==EArea::Ring || IsTrail(); }
	bool IsValid() const;
	void Translate(FVector Delta);
};

struct FLayout
{
	TArray<FArea> Areas;
	int32 Selected = INDEX_NONE;
	bool HasArea() const { return Areas.IsValidIndex(Selected); }
};

struct FSheet : FLayout
{
	bool bRing = false;
	FString Mesh, Sequence, FilePrefix;
	FName TipBone;
	FVector TipOffset;
	float Frame = 0;
	FVector PreviewOffset = FVector::ZeroVector;
	FArea Initial;
	TArray<FLayout> Undo;
	FArea& Active() { return Areas[Selected]; }
	const FArea& Active() const { return Areas[Selected]; }
	bool Under(int32 Child, int32 Ancestor) const;
	bool IsShown(int32 Index) const;
	void TranslateTree(FVector Delta);
	void AddArea(EArea Shape, int32 Parent, const TArray<FVector>& Points, float Height);
	void RemoveTree(bool bKeepChildren=false);
	void Restore();
	void Range(float& Start, float& End, float Last) const;

	/** @brief 预设只提供样例数据，草绘不写回配置和内容资产。 */
	bool Configure(bool bInRing);
	void SetSequence(const FString& Path, float Last);
	void Remember();
	void Move(int32 Index, FVector Point);
	/** @brief 每次另存一份模型空间草图，含位置、时间、笔画以及动画来源。 */
	bool Save(const FString& Directory, FString& OutPath) const;
	/** @brief 只读匹配当前动画的草稿。校验失败时保留当前画面。 */
	bool Load(const FString& Path, float MaxFrame);
};
}
