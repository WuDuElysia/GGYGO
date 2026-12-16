/** @file SketchModel.cpp @brief 三点定弧、环带和灰度笔画的模型空间存档。 */
#include "SketchModel.h"

#include "Algo/AllOf.h"
#include "Dom/JsonObject.h"
#include "HAL/FileManager.h"
#include "Misc/ConfigCacheIni.h"
#include "Misc/FileHelper.h"
#include "Serialization/JsonSerializer.h"

namespace GGYGO::FXSketch
{
void FDraft::Fill(bool bPattern)
{
	Mask.Init(255, Columns * Rows);
	if (!bPattern)
	{
		return;
	}
	for (int32 I = 0; I < Columns; ++I)
	{
		const float A = 2 * UE_PI * I / Columns;
		const float Reach = .58f + .16f * FMath::Sin(5*A) + .22f * FMath::Cos(9*A);
		for (int32 J = 0; J < Rows; ++J)
		{
			const float V = float(J) / (Rows-1);
			Mask[J * Columns + I] = FMath::RoundToInt(255 * FMath::Clamp((Reach - V) * 5, 0.f, 1.f));
		}
	}
}

float FDraft::Sample(float U, float V) const
{
	const float Column = U * Repeat * Columns;
	const int32 I = FMath::FloorToInt(Column);
	const int32 J = FMath::Clamp(FMath::RoundToInt(V * (Rows-1)), 0, Rows-1);
	const uint8* Row = Mask.GetData() + J * Columns;
	return FMath::Lerp(float(Row[I % Columns]), float(Row[(I+1) % Columns]), Column-I) / 255.f;
}

bool FBand::Fit(const FDraft& D, bool bRing)
{
	const FVector A = D.Points[0];
	const FVector B = D.Points[1] - A;
	if (bRing)
	{
		Center = A;
		Radius = B.Size2D();
		X = B.GetSafeNormal2D();
		Y = FVector::UpVector ^ X;
		Angle = UE_TWO_PI;
		return Radius >= 2;
	}
	const FVector C = D.Points[2] - A;
	const FVector Cross = B ^ C;
	if (FMath::Min3(B.Size(), C.Size(), (B-C).Size()) < 2 || Cross.Size() < 0.01 * B.Size() * C.Size())
	{
		return false;
	}
	// 按三点顺序确定法线。弧顶可以在大弧上，不能强行取最短弧。
	Center = A + (B.SizeSquared() * (C ^ Cross) + C.SizeSquared() * (Cross ^ B)) / (2 * Cross.SizeSquared());
	Radius = FVector::Distance(A, Center);
	X = (A-Center).GetSafeNormal();
	Y = Cross.GetSafeNormal() ^ X;
	Angle = FMath::Atan2(C | Y, (D.Points[2] - Center) | X);
	if (Angle < 0)
	{
		Angle += 2 * UE_DOUBLE_PI;
	}
	return Radius > 1;
}

FVector FBand::Position(double U, double Inset) const
{
	return Center + (Radius-Inset) * (X*FMath::Cos(U*Angle) + Y*FMath::Sin(U*Angle));
}

static bool Valid(const FDraft& D, float Last)
{
	return D.Start >= 0 && D.Start < D.Finish && D.Finish < D.Fade && D.Fade <= Last
		&& D.Width >= 1 && D.Width <= 200 && D.Repeat >= 1 && D.Repeat <= 8;
}

bool FSheet::Configure(bool bInRing)
{
	bRing = bInRing;
	const TCHAR* Section = bRing ? TEXT("Ring") : TEXT("Arc");
	FConfigFile Config;
	Config.Read(FPaths::ProjectConfigDir() / TEXT("FXSketch.ini"));
	FString Bone;
	auto ReadPoint = [&](const TCHAR* Name, FVector& Out)
	{
		FString Text;
		return Config.GetString(Section, Name, Text) && Out.InitFromString(Text) && !Out.ContainsNaN();
	};
	if (!ReadPoint(TEXT("PreviewOffset"), PreviewOffset) || !Config.GetString(Section, TEXT("Mesh"), Mesh) || !Config.GetString(Section, TEXT("Sequence"), Sequence)
		|| !Config.GetString(Section, TEXT("TipBone"), Bone) || !ReadPoint(TEXT("TipOffset"), TipOffset)
		|| !ReadPoint(TEXT("Point0"), Initial.Points[0]) || !ReadPoint(TEXT("Point1"), Initial.Points[1])
		|| (!bRing && !ReadPoint(TEXT("Point2"), Initial.Points[2]))
		|| !Config.GetFloat(Section, TEXT("Width"), Initial.Width) || !Config.GetFloat(Section, TEXT("Frame"), Frame)
		|| !Config.GetFloat(Section, TEXT("Start"), Initial.Start) || !Config.GetFloat(Section, TEXT("Finish"), Initial.Finish)
		|| !Config.GetFloat(Section, TEXT("Fade"), Initial.Fade) || !Valid(Initial, MAX_flt))
	{
		return false;
	}
	TipBone = FName(*Bone);
	Initial.Fill(bRing);
	Initial.Name = bRing ? TEXT("落地冲击") : TEXT("挥剑月牙");
	Initial.Shape = bRing ? EArea::Ring : EArea::Arc;
	FilePrefix = bRing ? TEXT("Ring") : TEXT("Arc");
	Areas = {Initial};
	Selected = 0;
	return true;
}

void FSheet::SetSequence(const FString& Path, float Last)
{
	Sequence = Path;
	FilePrefix = FSoftObjectPath(Path).GetAssetName();
	Frame = Initial.Start = 0;
	Initial.Finish = Last * .8f;
	Initial.Fade = Last;
	Areas.Reset();
	Selected = INDEX_NONE;
	Undo.Reset();
}

void FSheet::Remember()
{
	if (Undo.Num() >= 64)
	{
		Undo.RemoveAt(0);
	}
	Undo.Add(static_cast<const FLayout&>(*this));
}


void FSheet::Restore()
{
	if (!Undo.IsEmpty())
	{
		static_cast<FLayout&>(*this) = Undo.Pop();
	}
}

FVector FArea::Pivot() const
{
	if (Shape == EArea::Arc)
	{
		return (Points[0]+Points[1]+Points[2])/3.;
	}
	if (Shape == EArea::Box)
	{
		return (Points[0]+Points[1])/2.;
	}
	if (IsTrail())
	{
		FVector Total(0);
		for (const auto& Key : Keys) { Total += Key.Position; }
		return Total / FMath::Max(1,Keys.Num());
	}
	if (Shape == EArea::Polygon)
	{
		FVector Total(0);
		for (const auto& P : Outline) { Total+=P; }
		return Total/FMath::Max(1,Outline.Num());
	}
	return Points[0];
}

void FArea::Translate(FVector Delta)
{
	for (auto& P : Points) { P+=Delta; }
	for (auto& P : Outline) { P+=Delta; }
	for (auto& Key : Keys) { Key.Position+=Delta; }
}

bool FArea::IsValid() const
{
	if (Name.TrimStartAndEnd().IsEmpty() || Height < 0 || Height > 3000) {return false;}
	if (IsTrail())
	{
		return Width >= 1 && Width <= 200 && Repeat >= 1 && Repeat <= 8 && (Keys.IsEmpty() ||
			(!Keys[0].bGenerated && !Keys.Last().bGenerated && Start == Keys[0].Frame && Finish == Keys.Last().Frame && Fade >= Finish));
	}
	if (!Valid(*this,MAX_flt)) {return false;}
	if (IsBand())
	{
		FBand Band;
		return Band.Fit(*this,Shape==EArea::Ring) && Width < Band.Radius;
	}
	if (Shape==EArea::Column) { return (Points[0]-Points[1]).Size2D() >= 2; }
	if (Shape==EArea::Box)
	{
		return FMath::Min(FMath::Abs(Points[0].X-Points[1].X),FMath::Abs(Points[0].Y-Points[1].Y)) >= 2;
	}
	double TwiceArea=0;
	for (int32 I=0; I<Outline.Num(); ++I)
	{
		TwiceArea += (Outline[I]^Outline[(I+1)%Outline.Num()]).Z;
	}
	return FMath::Abs(TwiceArea)>8;
}

bool FSheet::Under(int32 Child,int32 Ancestor) const
{
	for (int32 I=Child; I!=INDEX_NONE; I=Areas[I].Parent)
	{
		if (I==Ancestor) { return true; }
	}
	return false;
}

bool FSheet::IsShown(int32 Index) const
{
	for (int32 I=Index; I!=INDEX_NONE; I=Areas[I].Parent)
	{
		if (!Areas[I].bVisible) { return false; }
	}
	return true;
}

void FSheet::TranslateTree(FVector Delta)
{
	for (int32 I=Selected; I<Areas.Num(); ++I)
	{
		if (Under(I,Selected)) { Areas[I].Translate(Delta); }
	}
}

void FSheet::Move(int32 Index,FVector Point)
{
	FArea& D=Active();
	if (Index==-1 || (Index==0 && (D.Shape==EArea::Ring || D.Shape==EArea::Column)))
	{
		TranslateTree(Point-D.Pivot());
		return;
	}
	if (Index==-2)
	{
		D.Height=FMath::Clamp(float(Point.Z-D.Pivot().Z),0.f,3000.f);
		return;
	}
	if (D.IsTrail())
	{
		D.Keys[Index].Position=Point;
		D.Keys[Index].bGenerated=false;
		D.RefreshTrail(D.Fade);
		return;
	}
	if (D.Shape!=EArea::Arc) { Point.Z=D.Pivot().Z; }
	if (D.Shape==EArea::Polygon) { D.Outline[Index]=Point; }
	else { D.Points[Index]=Point; }
}

void FSheet::AddArea(EArea Shape, int32 Parent, const TArray<FVector>& Points, float Height)
{
	FArea Next;
	Next.Shape=Shape;
	Next.Parent=Parent;
	Next.Height=Height;
	const FArea& Timing=HasArea() && Active().Start<Active().Finish && Active().Finish<Active().Fade ? Active() : Initial;
	Next.Start=Timing.Start;
	Next.Finish=Timing.Finish;
	Next.Fade=Timing.Fade;
	const TCHAR* Names[] = { TEXT("月牙"),TEXT("环带"),TEXT("圆柱"),TEXT("方框"),TEXT("自绘区域"),TEXT("逐帧轨迹") };
	Next.Name=FString::Printf(TEXT("%s %d"),Names[int32(Shape)],Areas.Num()+1);
	if (Shape==EArea::Trail) { Next.Start=Next.Finish=Next.Fade=0; }
	else if (Shape==EArea::Polygon) { Next.Outline=Points; }
	else
	{
		for (int32 I=0; I<Points.Num(); ++I) { Next.Points[I]=Points[I]; }
		Next.Width=FMath::Clamp(float((Points[0]-Points[1]).Size2D()*.22),1.f,60.f);
	}
	Next.Fill(false);
	Remember();
	Selected=Areas.Add(MoveTemp(Next));
}

void FSheet::RemoveTree(bool bKeepChildren)
{
	if (!HasArea()) {return;}
	Remember();
	const int32 Parent=Active().Parent;
	TArray<int32> Map;
	TArray<FArea> Kept;
	for (int32 I=0; I<Areas.Num(); ++I)
	{
		if (I==Selected || (!bKeepChildren && Under(I,Selected))) { Map.Add(INDEX_NONE); continue; }
		FArea Copy = Areas[I];
		if (Copy.Parent==Selected) { Copy.Parent=Parent; }
		if (Copy.Parent!=INDEX_NONE) {Copy.Parent=Map[Copy.Parent];}
		Map.Add(Kept.Add(MoveTemp(Copy)));
	}
	Areas=MoveTemp(Kept);
	Selected=Parent!=INDEX_NONE ? Map[Parent] : (Areas.IsEmpty() ? INDEX_NONE : 0);
}

void FSheet::Range(float& Start,float& End,float Last) const
{
	Start=Last;
	End=0;
	for (int32 I=0; I<Areas.Num(); ++I)
	{
		if (IsShown(I) && (!Areas[I].IsTrail() || Areas[I].Keys.Num()>=2))
		{
			Start=FMath::Min(Start,Areas[I].Start);
			End=FMath::Max(End,Areas[I].Fade);
		}
	}
	if (Start>=End) { Start=0; End=Last; }
}

static TSharedRef<FJsonValue> VectorValue(const FVector& P)
{
	TArray<TSharedPtr<FJsonValue>> V={MakeShared<FJsonValueNumber>(P.X),MakeShared<FJsonValueNumber>(P.Y),MakeShared<FJsonValueNumber>(P.Z)};
	return MakeShared<FJsonValueArray>(V);
}

static const TCHAR* Shapes[]={TEXT("Arc"),TEXT("Ring"),TEXT("Cylinder"),TEXT("Box"),TEXT("Polygon"),TEXT("Trail")};

bool FSheet::Save(const FString& Directory, FString& OutPath) const
{
	TSharedRef<FJsonObject> Data = MakeShared<FJsonObject>();
	Data->SetStringField(TEXT("mesh"), Mesh);
	Data->SetStringField(TEXT("sequence"), Sequence);
	Data->SetStringField(TEXT("space"), TEXT("MeshLocal_cm"));
	Data->SetField(TEXT("previewOffset"),VectorValue(PreviewOffset));
	Data->SetNumberField(TEXT("fps"),FramesPerSecond);
	Data->SetNumberField(TEXT("frame"),Frame);
	Data->SetNumberField(TEXT("selected"),Selected);
	TArray<TSharedPtr<FJsonValue>> Items;
	for (const auto& D : Areas)
	{
		if (!D.IsValid()) { return false; }
		auto A=MakeShared<FJsonObject>();
		A->SetStringField(TEXT("name"),D.Name);
		A->SetStringField(TEXT("purpose"),D.Purpose);
		A->SetStringField(TEXT("shape"),Shapes[int32(D.Shape)]);
		A->SetNumberField(TEXT("parent"),D.Parent);
		A->SetBoolField(TEXT("visible"),D.bVisible);
		A->SetNumberField(TEXT("height"),D.Height);
		A->SetNumberField(TEXT("start"),D.IsTrail() ? FrameTicks(D.Start)/10. : D.Start);
		A->SetNumberField(TEXT("finish"),D.IsTrail() ? FrameTicks(D.Finish)/10. : D.Finish);
		A->SetNumberField(TEXT("fade"),D.Fade);
		TArray<TSharedPtr<FJsonValue>> Points;
		if (D.IsTrail())
		{
			A->SetBoolField(TEXT("smooth"),D.bSmooth);
			for (const auto& Key : D.Keys)
			{
				auto Entry=MakeShared<FJsonObject>();
				Entry->SetNumberField(TEXT("frame"),FrameTicks(Key.Frame)/10.);
				Entry->SetField(TEXT("position"),VectorValue(Key.Position));
				Entry->SetBoolField(TEXT("generated"),Key.bGenerated);
				Points.Add(MakeShared<FJsonValueObject>(Entry));
			}
		}
		else if (D.Shape==EArea::Polygon)
		{
			for (const FVector& P:D.Outline) { Points.Add(VectorValue(P)); }
		}
		else
		{
			for (int32 I=0; I<(D.Shape==EArea::Arc ? 3:2); ++I) { Points.Add(VectorValue(D.Points[I])); }
		}
		A->SetArrayField(TEXT("points"),Points);
		if (D.IsBand())
		{
			A->SetNumberField(TEXT("width"),D.Width);
			A->SetNumberField(TEXT("repeat"),D.Repeat);
			TArray<TSharedPtr<FJsonValue>> Lines;
			for (int32 J = 0; J < Rows; ++J)
			{
				Lines.Add(MakeShared<FJsonValueString>(BytesToHex(D.Mask.GetData()+J*Columns, Columns)));
			}
			A->SetArrayField(TEXT("maskRowsOuterToInner"), Lines);
		}
		Items.Add(MakeShared<FJsonValueObject>(A));
	}
	Data->SetArrayField(TEXT("areas"),Items);
	FString Json;
	if (!FJsonSerializer::Serialize(Data, TJsonWriterFactory<>::Create(&Json))
		|| !IFileManager::Get().MakeDirectory(*Directory, true))
	{
		return false;
	}
	OutPath = Directory / FString::Printf(TEXT("%s_%lld.json"), *FilePrefix, FDateTime::Now().GetTicks());
	return FFileHelper::SaveStringToFile(Json, *OutPath, FFileHelper::EEncodingOptions::ForceUTF8WithoutBOM);
}

static bool ReadArea(const FJsonObject& A, FArea& D, int32 Index, float Last)
{
	const TArray<TSharedPtr<FJsonValue>>* Points=nullptr;
	FString Shape;
	if (!A.TryGetStringField(TEXT("name"),D.Name) || !A.TryGetStringField(TEXT("purpose"),D.Purpose)
		|| !A.TryGetStringField(TEXT("shape"),Shape) || !A.TryGetNumberField(TEXT("parent"),D.Parent)
		|| D.Parent<INDEX_NONE || D.Parent>=Index || !A.TryGetBoolField(TEXT("visible"),D.bVisible)
		|| !A.TryGetNumberField(TEXT("height"),D.Height) || !A.TryGetNumberField(TEXT("start"),D.Start)
		|| !A.TryGetNumberField(TEXT("finish"),D.Finish) || !A.TryGetNumberField(TEXT("fade"),D.Fade)
		|| !A.TryGetArrayField(TEXT("points"),Points)) {return false;}
	int32 Type=0;
	while (Type<UE_ARRAY_COUNT(Shapes) && Shape!=Shapes[Type]) { ++Type; }
	if (Type==UE_ARRAY_COUNT(Shapes)) { return false; }
	D.Shape=EArea(Type);
	if (D.IsTrail())
	{
		if (!A.TryGetBoolField(TEXT("smooth"),D.bSmooth) || D.Start<0 || D.Fade>Last) {return false;}
	}
	else if (D.Shape==EArea::Polygon ? Points->Num()<3 : Points->Num()!=(D.Shape==EArea::Arc ? 3:2)) {return false;}
	for (int32 I=0; I<Points->Num(); ++I)
	{
		const TArray<TSharedPtr<FJsonValue>>* V=nullptr;
		auto Value=(*Points)[I];
		if (D.IsTrail())
		{
			const TSharedPtr<FJsonObject>* Entry=nullptr;
			double Frame;
			bool bGenerated;
			if (!Value->TryGetObject(Entry) || !Entry || !(*Entry)->TryGetNumberField(TEXT("frame"),Frame)
				|| !FMath::IsFinite(Frame) || Frame<0 || Frame>Last+.0001
				|| !(*Entry)->TryGetBoolField(TEXT("generated"),bGenerated)
				|| !(*Entry)->TryGetArrayField(TEXT("position"),V)) {return false;}
			const float Time=SnapFrame(Frame);
			if (Time>Last || !FMath::IsNearlyEqual(Frame,double(Time),.0001) || (I && Time<=D.Keys.Last().Frame)) {return false;}
			D.Keys.Add({Time,FVector::ZeroVector,bGenerated});
		}
		else if (!Value->TryGetArray(V)) {return false;}
		if (V->Num()!=3) {return false;}
		FVector P;
		for (int32 Axis=0; Axis<3; ++Axis)
		{
			if (!(*V)[Axis]->TryGetNumber(P[Axis]) || FMath::Abs(P[Axis])>100000) {return false;}
		}
		if (D.IsTrail()) { D.Keys.Last().Position=P; }
		else if (D.Shape==EArea::Polygon) { D.Outline.Add(P); }
		else { D.Points[I]=P; }
	}
	D.Fill(false);
	if (D.IsBand())
	{
		const TArray<TSharedPtr<FJsonValue>>* Lines=nullptr;
		if (!A.TryGetNumberField(TEXT("width"),D.Width) || !A.TryGetNumberField(TEXT("repeat"),D.Repeat)
			|| !A.TryGetArrayField(TEXT("maskRowsOuterToInner"), Lines) || Lines->Num()!=Rows) {return false;}
		for (int32 J = 0; J < Rows; ++J)
		{
			FString Line;
			if (!(*Lines)[J]->TryGetString(Line) || Line.Len()!=2*Columns || !Algo::AllOf(Line, [](TCHAR C){return FChar::IsHexDigit(C);}))
			{
				return false;
			}
			HexToBytes(Line,D.Mask.GetData()+J*Columns);
		}
	}
	if (!D.IsValid()) {return false;}
	if (D.IsTrail()) {D.RefreshTrail(Last); return true;}
	return Valid(D,Last);
}

bool FSheet::Load(const FString& Path, float MaxFrame)
{
	FString Json;
	TSharedPtr<FJsonObject> Data;
	if (!FFileHelper::LoadFileToString(Json, *Path)
		|| !FJsonSerializer::Deserialize(TJsonReaderFactory<>::Create(Json), Data) || !Data) {return false;}
	float Time = 0, FPS = 0;
	FLayout Next;
	FString Model, Animation, Space;
	const TArray<TSharedPtr<FJsonValue>>* Items=nullptr;
	if (!Data->TryGetStringField(TEXT("mesh"), Model) || Model != Mesh
		|| !Data->TryGetStringField(TEXT("sequence"), Animation) || Animation != Sequence
		|| !Data->TryGetStringField(TEXT("space"), Space) || Space != TEXT("MeshLocal_cm")
		|| !Data->TryGetNumberField(TEXT("fps"), FPS) || FPS != FramesPerSecond
		|| !Data->TryGetNumberField(TEXT("frame"), Time) || Time < 0 || Time > MaxFrame
		|| !Data->TryGetNumberField(TEXT("selected"),Next.Selected)
		|| !Data->TryGetArrayField(TEXT("areas"),Items) || (Items->IsEmpty() ? Next.Selected!=INDEX_NONE : !Items->IsValidIndex(Next.Selected))) {return false;}
	for (const auto& Item:*Items)
	{
		const TSharedPtr<FJsonObject>* Obj=nullptr;
		FArea Area;
		if (!Item->TryGetObject(Obj) || !Obj || !ReadArea(**Obj,Area,Next.Areas.Num(),MaxFrame)) {return false;}
		Next.Areas.Add(MoveTemp(Area));
	}
	Remember();
	static_cast<FLayout&>(*this)=MoveTemp(Next);
	Frame = Time;
	return true;
}
}
