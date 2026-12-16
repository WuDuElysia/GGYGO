/** @file SketchModel.h @brief 草绘几何、时间标尺与可涂写的灰度遮罩。仅供独立编辑器视口使用。 */
#pragma once

#include "CoreMinimal.h"

namespace GGYGO::FXSketch
{
constexpr int32 Columns = 64;
constexpr int32 Rows = 24;
constexpr float FramesPerSecond = 60.f;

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

enum class EArea : uint8 { Arc, Ring, Column, Box, Polygon };

struct FArea : FDraft
{
	EArea Shape = EArea::Arc;
	FString Name, Purpose;
	int32 Parent = INDEX_NONE;
	bool bVisible = true;
	float Height = 0;
	TArray<FVector> Outline;
	FVector Pivot() const;
	bool IsBand() const { return Shape==EArea::Arc || Shape==EArea::Ring; }
	bool IsValid() const;
	void Translate(FVector Delta);
};

struct FLayout
{
	TArray<FArea> Areas;
	int32 Selected = 0;
};

struct FSheet : FLayout
{
	bool bRing = false;
	FString Mesh, Sequence;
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
	void RemoveTree();
	void Restore();
	void Range(float& Start, float& End) const;

	/** @brief 预设只提供样例数据，草绘不写回配置和内容资产。 */
	bool Configure(bool bInRing);
	void Remember();
	void Move(int32 Index, FVector Point);
	/** @brief 每次另存一份模型空间草图，含位置、时间、笔画以及动画来源。 */
	bool Save(const FString& Directory, FString& OutPath) const;
	/** @brief 只读匹配当前动画的草稿。校验失败时保留当前画面。 */
	bool Load(const FString& Path, float MaxFrame);
};
}
