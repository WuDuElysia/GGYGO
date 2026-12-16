/** @file SketchTrail.cpp @brief 逐帧外沿轨迹。帧号决定先后，同一空间位置可多次经过。 */
#include "SketchModel.h"

#include "Algo/BinarySearch.h"

namespace GGYGO::FXSketch
{
int32 FArea::KeyAt(float Frame) const
{
	Frame=SnapFrame(Frame);
	const int32 I=Algo::LowerBoundBy(Keys,Frame,&FTrailKey::Frame);
	return Keys.IsValidIndex(I) && Keys[I].Frame==Frame ? I : INDEX_NONE;
}

FVector FArea::Evaluate(float Frame) const
{
	check(!Keys.IsEmpty());
	if (Frame<=Keys[0].Frame) {return Keys[0].Position;}
	if (Frame>=Keys.Last().Frame) {return Keys.Last().Position;}

	// 补点只记录采样结果。再次插帧或改为平滑时，切线仍由相邻手绘帧决定。
	int32 Right=Algo::LowerBoundBy(Keys,Frame,&FTrailKey::Frame);
	int32 Left=Right-1;
	while (Keys[Left].bGenerated) {--Left;}
	while (Keys[Right].bGenerated) {++Right;}
	const FTrailKey& A=Keys[Left];
	const FTrailKey& B=Keys[Right];
	const double Span=B.Frame-A.Frame;
	const double U=(Frame-A.Frame)/Span;
	if (!bSmooth) {return FMath::Lerp(A.Position,B.Position,U);}

	int32 Before=Left-1, After=Right+1;
	while (Before>=0 && Keys[Before].bGenerated) {--Before;}
	while (After<Keys.Num() && Keys[After].bGenerated) {++After;}
	// 按非均匀的帧间距计算共用切线，抑制密集点接长间隔时的过冲。
	auto Tangent=[](const FTrailKey& P,const FTrailKey& Q,const FTrailKey& R)
	{
		const FVector In=(Q.Position-P.Position)/(Q.Frame-P.Frame);
		const FVector Out=(R.Position-Q.Position)/(R.Frame-Q.Frame);
		const double Limit=2.*FMath::Min(In.Size(),Out.Size());
		if (Limit<UE_SMALL_NUMBER) {return FVector::ZeroVector;}
		return ((R.Position-P.Position)/(R.Frame-P.Frame)).GetClampedToMaxSize(Limit);
	};
	const FVector StartTangent=Before>=0 ? Tangent(Keys[Before],A,B)*Span : B.Position-A.Position;
	const FVector EndTangent=After<Keys.Num() ? Tangent(A,B,Keys[After])*Span : B.Position-A.Position;
	return FMath::CubicInterp(A.Position,StartTangent,B.Position,EndTangent,U);
}

void FArea::RefreshTrail(float Last)
{
	if (Keys.IsEmpty()) {Start=Finish=Fade=0; return;}
	const float Tail=Fade>Finish ? Fade-Finish : 3.f;
	Start=Keys[0].Frame;
	Finish=Keys.Last().Frame;
	Fade=FMath::Min(Last,Finish+Tail);
	for (auto& Key : Keys)
	{
		if (Key.bGenerated) {Key.Position=Evaluate(Key.Frame);}
	}
}

void FArea::SetKey(float Frame,FVector Point,float Last)
{
	Frame=SnapFrame(Frame);
	const int32 I=Algo::LowerBoundBy(Keys,Frame,&FTrailKey::Frame);
	if (Keys.IsValidIndex(I) && Keys[I].Frame==Frame) {Keys[I]={Frame,Point};}
	else {Keys.Insert(FTrailKey{Frame,Point},I);}
	RefreshTrail(Last);
}

int32 FArea::FillBetween(float From,float To,float Interval)
{
	const int32 Step=FrameTicks(Interval);
	if (Step<=0 || KeyAt(From)==INDEX_NONE || KeyAt(To)==INDEX_NONE) {return 0;}
	const int32 First=FrameTicks(FMath::Min(From,To));
	const int32 Last=FrameTicks(FMath::Max(From,To));
	TArray<FTrailKey> Added;
	// 从较早端点起算，末段不足一个间隔时保留原终点，避免浮点步进累积偏差。
	for (int32 Tick=First+Step;Tick<Last;Tick+=Step)
	{
		const float Frame=Tick/10.f;
		if (KeyAt(Frame)==INDEX_NONE) {Added.Add({Frame,Evaluate(Frame),true});}
	}
	if (!Added.IsEmpty())
	{
		Keys.Append(Added);
		Keys.Sort([](const FTrailKey& A,const FTrailKey& B){return A.Frame<B.Frame;});
	}
	return Added.Num();
}

void FArea::DeleteKey(int32 Index,float Last)
{
	Keys.RemoveAt(Index);
	while (!Keys.IsEmpty() && Keys.Last().bGenerated) {Keys.Pop();}
	int32 Leading=0;
	while (Leading<Keys.Num() && Keys[Leading].bGenerated) {++Leading;}
	if (Leading) {Keys.RemoveAt(0,Leading);}
	RefreshTrail(Last);
}
}
