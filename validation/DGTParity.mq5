// Save as MQL5/Scripts/DGTParity.mq5. No trade actions.
#property strict
#include "..\Experts\DGT\Tib.mqh"
void OnStart()
{
   int src=FileOpen("dgt-ticks.csv",FILE_READ|FILE_CSV|FILE_ANSI,',');
   if(src==INVALID_HANDLE) { Print("Fixture open failed ",GetLastError()); return; }
   int dst=FileOpen("dgt-bars.csv",FILE_WRITE|FILE_CSV|FILE_ANSI,',');
   if(dst==INVALID_HANDLE) { Print("Output open failed ",GetLastError()); FileClose(src); return; }
   for(int i=0;i<4;i++) FileReadString(src);
   Tib b;
   b.Init(50,500,14,100);
   int n=0;
   while(!FileIsEnding(src))
   {
      string ms=FileReadString(src);
      string seq=FileReadString(src);
      double bid=FileReadNumber(src);
      double ask=FileReadNumber(src);
      n++;
      if(b.Push(bid,ask))
         FileWrite(dst,ms,seq,b.open,b.high,b.low,b.close,b.count,b.imbalance,
                   b.threshold,b.atr_short,b.atr_long,(int)b.flow);
   }
   FileClose(dst);
   FileClose(src);
   PrintFormat("Synthetic parity fixture: %d ticks, %d bars",n,b.bars);
}
