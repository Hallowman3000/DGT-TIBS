#property strict
#property version "1.00"
#include <Trade\Trade.mqh>
#include "Tib.mqh"

enum FlowPolicy { LogOnly, BlockNewGrids };
enum UpperKind { SellLimitAbove, BuyStopAbove };
enum LowerKind { BuyLimitBelow, SellStopBelow };
input string GoldSymbol="XAUUSD";
input bool SubmitDemo=false;
input long Magic=826201;
input int Minimum=50;
input int Maximum=500;
input int ShortPeriod=14;
input int LongPeriod=100;
input FlowPolicy Flow=BlockNewGrids;
input double VolatilityCap=2.0;
input int Levels=8;
input double Lots=0.01;
input bool BuyCenter=false;
input UpperKind Upper=SellLimitAbove;
input LowerKind Lower=BuyLimitBelow;
input double Spacing=0.25;
input double TrailStart=0.50;
input double TrailGap=0.25;
input double TrailStep=0.05;
input double SpreadCap=0.50;
input double GrossLotCap=0.34;
input double MaxDrawdownPct=20;

enum Phase { Idle, Placing, Active, Retiring, Aborting };
CTrade broker;
Tib tib;
Phase phase=Idle;
string key,tag;
long grid=0,cursor=0,boundary=0,firstSeen=0,lastSeen=0,covered=0;
int consumed=0,historyFailures=0;
double quantum,peak,upperEdge,lowerEdge;
bool initialized=false,locked=false,reported=false,wasSignal=false;
MqlTick quote;

double Info(ENUM_SYMBOL_INFO_DOUBLE field) { return SymbolInfoDouble(_Symbol,field); }
long Prop(ENUM_SYMBOL_INFO_INTEGER field) { return SymbolInfoInteger(_Symbol,field); }
double Snap(double p) { return NormalizeDouble(MathFloor(p/quantum+0.5+1e-10)*quantum,_Digits); }
double Guard() { return MathMax(Prop(SYMBOL_TRADE_STOPS_LEVEL),Prop(SYMBOL_TRADE_FREEZE_LEVEL))*_Point; }
bool OwnOrder() { return OrderGetInteger(ORDER_MAGIC)==Magic && OrderGetString(ORDER_SYMBOL)==_Symbol; }
bool OwnPosition() { return PositionGetInteger(POSITION_MAGIC)==Magic && PositionGetString(POSITION_SYMBOL)==_Symbol; }
bool Current(string comment) { return grid>0 && StringFind(comment,tag)==0; }
bool CanSend()
{
   return SubmitDemo && (MQLInfoInteger(MQL_TESTER) ||
      AccountInfoInteger(ACCOUNT_TRADE_MODE)==ACCOUNT_TRADE_MODE_DEMO);
}

// Persist before the first send. Unknown outcomes inhibit all subsequent grid starts.
void Store(string field,double value)
{
   if(!GlobalVariableSet(key+field,value))
   {
      locked=true;
      Print("Cannot persist ",field,"; inspect broker inventory.");
   }
}
void Transition(Phase state)
{
   Print("DGT ",tag," phase=",EnumToString(state)," quote_ms=",quote.time_msc,
         " lower=",lowerEdge," upper=",upperEdge);
   phase=state;
   Store("phase",(double)phase);
   GlobalVariablesFlush();
}
void Lock(string why)
{
   if(!locked) Print("Grid starts disabled: ",why,". Audit inventory and terminal globals ",key);
   locked=true;
   Store("lock",1);
   GlobalVariablesFlush();
}
bool Result(bool sent,ulong started,bool pending=false)
{
   uint code=broker.ResultRetcode();
   PrintFormat("DGT %s retcode=%u %s elapsed_us=%I64u",tag,code,
      broker.ResultRetcodeDescription(),GetMicrosecondCount()-started);
   if(code==TRADE_RETCODE_TIMEOUT || code==TRADE_RETCODE_CONNECTION ||
      code==TRADE_RETCODE_ERROR || (!pending && code==TRADE_RETCODE_PLACED) || code==0)
      Lock("ambiguous transaction");
   return sent && (code==TRADE_RETCODE_DONE || (pending && code==TRADE_RETCODE_PLACED));
}
bool ValidLots()
{
   double step=Info(SYMBOL_VOLUME_STEP);
   return step>0 && Lots>=Info(SYMBOL_VOLUME_MIN) && Lots<=Info(SYMBOL_VOLUME_MAX)
      && MathAbs(Lots/step-MathRound(Lots/step))<1e-7;
}
int OnInit()
{
   initialized=locked=reported=wasSignal=false;
   phase=Idle;
   cursor=boundary=grid=firstSeen=lastSeen=covered=0;
   consumed=historyFailures=0;
   upperEdge=lowerEdge=0;
   tag="";
   if(_Symbol!=GoldSymbol || StringFind(_Symbol,"XAUUSD")!=0 ||
      SymbolInfoString(_Symbol,SYMBOL_CURRENCY_BASE)!="XAU" ||
      SymbolInfoString(_Symbol,SYMBOL_CURRENCY_PROFIT)!="USD" ||
      AccountInfoInteger(ACCOUNT_MARGIN_MODE)!=ACCOUNT_MARGIN_MODE_RETAIL_HEDGING ||
      (SubmitDemo && !CanSend()))
   {
      Print("Require exact configured XAUUSD variant, XAU/USD currencies and hedging. Submission only in demo or tester.");
      return INIT_FAILED;
   }
   quantum=Info(SYMBOL_TRADE_TICK_SIZE);
   if(Minimum<50 || Minimum>=Maximum || Maximum>500 || ShortPeriod<1 || LongPeriod<1 ||
      Levels<1 || Levels>100 || Magic<=0 || !ValidLots() || quantum<=0 ||
      Info(SYMBOL_TRADE_CONTRACT_SIZE)<=0 || Spacing<=0 || TrailGap<=0 || TrailStart<=0 ||
      TrailStep<=0 || VolatilityCap<0 || SpreadCap<=0 || GrossLotCap<=0 ||
      MaxDrawdownPct<=0 || MaxDrawdownPct>100)
      return INIT_PARAMETERS_INCORRECT;
   tib.Init(Minimum,Maximum,ShortPeriod,LongPeriod);
   broker.SetExpertMagicNumber((ulong)Magic);
   broker.SetAsyncMode(false);
   broker.SetMarginMode();
   // Magic must be unique per account, including across symbol variants.
   key="DGT."+IntegerToString(AccountInfoInteger(ACCOUNT_LOGIN))+"."+IntegerToString(Magic)+".";
   peak=AccountInfoDouble(ACCOUNT_EQUITY);
   if(SubmitDemo)
   {
      // Temporary variable disappears at terminal shutdown. CAS excludes
      // simultaneous owners of a magic number within this terminal.
      GlobalVariableTemp(key+"owner");
      if(!GlobalVariableSetOnCondition(key+"owner",1,0))
      {
         Print("Magic already in use or owner lock unavailable ",key);
         return INIT_FAILED;
      }
      locked=GlobalVariableCheck(key+"lock") && GlobalVariableGet(key+"lock")>0;
   }
   if(SubmitDemo && GlobalVariableCheck(key+"phase"))
   {
      phase=(Phase)(int)GlobalVariableGet(key+"phase");
      grid=(long)GlobalVariableGet(key+"id");
      tag="D"+IntegerToString(grid)+":";
      upperEdge=GlobalVariableGet(key+"up");
      lowerEdge=GlobalVariableGet(key+"dn");
      peak=MathMax(peak,GlobalVariableGet(key+"peak"));

      if(phase==Placing) Transition(Aborting);
      if(phase!=Idle && (grid<=0 || upperEdge<=lowerEdge || lowerEdge<=0))
         Lock("incomplete persistent state");
   }
   if(SubmitDemo)
   {
      for(int i=OrdersTotal()-1;i>=0;i--)
         if(OrderGetTicket(i)>0 && OwnOrder() && (phase==Idle || !Current(OrderGetString(ORDER_COMMENT))))
            Lock("pending without matching grid");
      for(int i=PositionsTotal()-1;i>=0;i--)
         if(PositionGetTicket(i)>0 && OwnPosition() && grid==0)
            Lock("position without persisted state");
   }
   Print("DGT ",_Symbol," contract=",Info(SYMBOL_TRADE_CONTRACT_SIZE)," tick=",quantum,
      " submit=",SubmitDemo," state=",EnumToString(phase)," key=",key,
      " Tester requires fixed 218 ms configured externally.");
   // Resolve the boundary from initialization-time data. The final
   // millisecond belongs to the live side, even if it contains ties.
   boundary=(long)TimeCurrent()*1000;
   MqlTick initial;
   if(SymbolInfoTick(_Symbol,initial)) boundary=MathMax(boundary,initial.time_msc);
   if(boundary>259200000)
   {
      cursor=boundary-259200000;
      quote.time_msc=boundary-1;
      Ingest(); // indicators only; first OnTick resumes the inclusive cursor
      Print("Startup ticks=",covered," coverage=",firstSeen,"..",lastSeen,
            " bars=",tib.bars," partial=",tib.n," ready=",Ready());
   }
   else boundary=0;
   initialized=true;
   return INIT_SUCCEEDED;
}

bool Session(datetime now)
{
   MqlDateTime d;
   TimeToStruct(now,d);
   int sec=d.hour*3600+d.min*60+d.sec;
   for(int back=0;back<=1;back++)
   {
      datetime a,b;
      ENUM_DAY_OF_WEEK day=(ENUM_DAY_OF_WEEK)((d.day_of_week+7-back)%7);
      for(uint j=0;SymbolInfoSessionTrade(_Symbol,day,j,a,b);j++)
      {
         int end=(int)b;
         if(end<=(int)a) end+=86400;
         int at=sec+86400*back;
         if(at>=(int)a && at<end) return true;
      }
   }
   return false;
}

bool Breach(MqlTick &q) { return q.ask>=upperEdge || q.bid<=lowerEdge; }
bool Ready() { return tib.bars>=ShortPeriod && tib.bars>=LongPeriod && tib.atr_short>0 && tib.atr_long>0; }

// Inclusive cursor with a source ordinal. No quote-value deduplication.
// Query only through the visible quote. History failures never imply a clean handoff.
bool Ingest()
{
   if(boundary==0)
   {
      boundary=quote.time_msc;
      cursor=boundary-259200000;
   }
   if(quote.time_msc<cursor) return false;
   MqlTick buf[];
   while(cursor<=quote.time_msc)
   {
      long until=MathMin(cursor+3599999,quote.time_msc);
      if(cursor<boundary) until=MathMin(until,boundary-1);
      ResetLastError();
      int size=CopyTicksRange(_Symbol,buf,COPY_TICKS_ALL,(ulong)cursor,(ulong)until);
      int err=GetLastError();
      if(size<0 || err!=0 || size<consumed || (consumed>0 && buf[consumed-1].time_msc!=cursor))
      {
         Print("Tick history unavailable or reordered at ",cursor," error=",err," bars=",tib.bars," ticks=",covered);
         // A timed-out history request may be partial. Retry it intact.
         // After three failed passes skip unavailable pre-start history
         // only. Never advance a live cursor on a failed read.
         if(cursor<boundary && ++historyFailures>=3)
         {
            Print("Skipping missing history ",cursor,"..",until);
            cursor=until+1;
            consumed=historyFailures=0;
            continue;
         }
         return false;
      }
      historyFailures=0;
      for(int i=consumed;i<size;i++)
      {
         if(buf[i].time_msc!=cursor) { cursor=buf[i].time_msc; consumed=0; }
         consumed++;
         if(buf[i].bid<=0 || buf[i].ask<buf[i].bid) continue;
         bool history=cursor<boundary;
         if(history)
         {
            if(firstSeen==0) firstSeen=cursor;
            lastSeen=cursor;
            covered++;
         }
         else if(phase==Active && Breach(buf[i]))
         {
            Print("Boundary ",tag," tick_ms=",cursor," bid=",buf[i].bid," ask=",buf[i].ask);
            Transition(Retiring);
         }
         if(tib.Push(buf[i].bid,buf[i].ask) && !history)
            Print("TIB ",tib.bars," ticks=",tib.count," threshold=",tib.threshold,
                  " flow=",tib.flow," ATR=",tib.atr_short,"/",tib.atr_long," ready=",Ready());
      }
      if(until==quote.time_msc)
         return size>0 && cursor==until && buf[size-1].bid==quote.bid && buf[size-1].ask==quote.ask;
      cursor=until+1;
      consumed=0;
   }
   return false;
}

ENUM_ORDER_TYPE Kind(int i)
{
   if(i==0) return BuyCenter ? ORDER_TYPE_BUY : ORDER_TYPE_SELL;
   if(i>0) return Upper==BuyStopAbove ? ORDER_TYPE_BUY_STOP : ORDER_TYPE_SELL_LIMIT;
   return Lower==SellStopBelow ? ORDER_TYPE_SELL_STOP : ORDER_TYPE_BUY_LIMIT;
}
bool IsBuy(ENUM_ORDER_TYPE type)
{
   return type==ORDER_TYPE_BUY || type==ORDER_TYPE_BUY_LIMIT ||
          type==ORDER_TYPE_BUY_STOP || type==ORDER_TYPE_BUY_STOP_LIMIT;
}
bool Legal(int i,double price,double sl,MqlTick &q)
{
   double side=IsBuy(Kind(i)) ? q.ask : q.bid;
   double dist=i==0 ? (IsBuy(Kind(i)) ? q.bid-sl : sl-q.ask)
                    : (i>0 ? price-side : side-price);
   return price>0 && sl>0 && dist>Guard() &&
      (IsBuy(Kind(i)) ? price-sl : sl-price)>Guard();
}

// Gross directional reservation, ignoring hedging discounts.
bool Eligible(double center,double step)
{
   if(locked || !Ready() || !ValidLots() || step<quantum ||
      (Flow==BlockNewGrids && tib.flow) ||
      (VolatilityCap>0 && tib.atr_short>VolatilityCap*tib.atr_long) ||
      !Session(TimeCurrent()) || quote.ask-quote.bid>SpreadCap+1e-10 ||
      Prop(SYMBOL_TRADE_MODE)!=SYMBOL_TRADE_MODE_FULL ||
      peak<=0 || AccountInfoDouble(ACCOUNT_EQUITY)<=peak*(1-MaxDrawdownPct/100.0))
      return false;
   long cap=AccountInfoInteger(ACCOUNT_LIMIT_ORDERS);
   if(cap>0 && OrdersTotal()+2*Levels>cap) return false;
   double buys=0,sells=0,margin=0;
   for(int i=PositionsTotal()-1;i>=0;i--)
   {
      if(!PositionGetTicket(i)) return false;
      if(PositionGetString(POSITION_SYMBOL)!=_Symbol) continue;
      if(PositionGetInteger(POSITION_TYPE)==POSITION_TYPE_BUY) buys+=PositionGetDouble(POSITION_VOLUME);
      else sells+=PositionGetDouble(POSITION_VOLUME);
   }
   for(int i=OrdersTotal()-1;i>=0;i--)
   {
      if(!OrderGetTicket(i)) return false;
      if(OrderGetString(ORDER_SYMBOL)!=_Symbol) continue;
      if(OwnOrder()) return false;
      if(IsBuy((ENUM_ORDER_TYPE)OrderGetInteger(ORDER_TYPE))) buys+=OrderGetDouble(ORDER_VOLUME_CURRENT);
      else sells+=OrderGetDouble(ORDER_VOLUME_CURRENT);
   }
   for(int i=-Levels;i<=Levels;i++)
   {
      double price=Snap(center+i*step),required=0;
      bool buy=IsBuy(Kind(i));
      if(!Legal(i,price,Snap(center+(buy ? -1 : 1)*(Levels+1)*step),quote) ||
         !OrderCalcMargin(buy ? ORDER_TYPE_BUY : ORDER_TYPE_SELL,_Symbol,Lots,price,required))
         return false;
      margin+=required;
      if(buy) buys+=Lots; else sells+=Lots;
   }
   double limit=Info(SYMBOL_VOLUME_LIMIT);
   return buys+sells<=GrossLotCap+1e-9 && (limit<=0 || MathMax(buys,sells)<=limit+1e-9)
      && margin>0 && margin<AccountInfoDouble(ACCOUNT_MARGIN_FREE);
}

bool Place(double center,double step)
{
   grid=MathMax(grid+1,quote.time_msc);
   tag="D"+IntegerToString(grid)+":";
   string label=tag+IntegerToString((long)MathRound(tib.atr_short*1e8));
   if(StringLen(label)>31 || !broker.SetTypeFillingBySymbol(_Symbol)) return false;
   Store("id",(double)grid);
   Store("peak",peak);
   upperEdge=Snap(center+(Levels+1)*step);
   lowerEdge=Snap(center-(Levels+1)*step);
   Store("up",upperEdge);
   Store("dn",lowerEdge);
   Transition(Placing);
   if(locked) return false;
   ulong start=GetMicrosecondCount();
   if(!Result(broker.PositionOpen(_Symbol,Kind(0),Lots,center,BuyCenter ? lowerEdge : upperEdge,0,label),start))
      return false;
   ulong ticket=broker.ResultOrder();
   if(!PositionSelectByTicket(ticket) || !OwnPosition() ||
      PositionGetString(POSITION_COMMENT)!=label || MathAbs(PositionGetDouble(POSITION_VOLUME)-Lots)>1e-8)
   {
      Lock("center acknowledgement inconsistent with inventory");
      return false;
   }
   center=PositionGetDouble(POSITION_PRICE_OPEN);
   upperEdge=Snap(center+(Levels+1)*step);
   lowerEdge=Snap(center-(Levels+1)*step);
   Store("up",upperEdge);
   Store("dn",lowerEdge);
   double finalSL=BuyCenter ? lowerEdge : upperEdge;
   if(locked) return false;
   double provisional=PositionGetDouble(POSITION_SL);
   if(provisional<=0 || (BuyCenter ? finalSL>provisional : finalSL<provisional))
   {
      start=GetMicrosecondCount();
      if(!Result(broker.PositionModify(ticket,finalSL,0),start)) return false;
   }
   broker.SetTypeFilling(ORDER_FILLING_RETURN);
   for(int j=0;j<2*Levels;j++)
   {
      int i=(j/2+1)*(j%2==0 ? 1 : -1);
      MqlTick q;
      double price=Snap(center+i*step),sl=IsBuy(Kind(i)) ? lowerEdge : upperEdge;
      if(!SymbolInfoTick(_Symbol,q) || Breach(q) || !Legal(i,price,sl,q) ||
         !Session(TimeCurrent()) || q.ask-q.bid>SpreadCap+1e-10) return false;
      start=GetMicrosecondCount();
      if(!Result(broker.OrderOpen(_Symbol,Kind(i),Lots,0,price,sl,0,ORDER_TIME_GTC,0,label),start,true))
         return false;
   }
   return true;
}

void Trail(ulong ticket,string label,bool buy)
{
   int split=StringFind(label,":");
   if(split<2 || StringSubstr(label,0,1)!="D") { Lock("unknown fill"); return; }
   double atr=StringToInteger(StringSubstr(label,split+1))/1e8;
   if(atr<=0) { Lock("missing ATR"); return; }
   double side=buy ? quote.bid : quote.ask;
   int dir=buy ? 1 : -1;
   if(dir*(side-PositionGetDouble(POSITION_PRICE_OPEN))+1e-10<TrailStart*atr) return;
   double old=PositionGetDouble(POSITION_SL);
   double next=Snap(side-dir*TrailGap*atr);
   if(dir*(side-next)<=Guard() || (old>0 &&
      (dir*(side-old)<=Guard() || dir*(next-old)+1e-10<TrailStep*atr || next==old))) return;
   ulong start=GetMicrosecondCount();
   Result(broker.PositionModify(ticket,next,PositionGetDouble(POSITION_TP)),start);
}

// Re-scan tickets on every pass. A cancellation acknowledgement alone never
// unlocks a replacement. Late fills are recognized by the old grid ID.
bool Manage(bool remove=false)
{
   bool busy=false,found=false;
   for(int i=OrdersTotal()-1;i>=0;i--)
   {
      ulong t=OrderGetTicket(i);
      if(!t) { busy=true; continue; }
      if(!OwnOrder()) continue;
      bool active=Current(OrderGetString(ORDER_COMMENT));
      if(!active && phase==Active) Lock("unknown pending order");
      if(!remove && active && phase==Active) { found=true; continue; }
      busy=true;
      if(MathAbs(OrderGetDouble(ORDER_PRICE_OPEN)-OrderGetDouble(ORDER_PRICE_CURRENT))
         <=Prop(SYMBOL_TRADE_FREEZE_LEVEL)*_Point) continue;
      ulong start=GetMicrosecondCount();
      Result(broker.OrderDelete(t),start);
   }
   broker.SetTypeFillingBySymbol(_Symbol);
   for(int i=PositionsTotal()-1;i>=0;i--)
   {
      ulong t=PositionGetTicket(i);
      if(!t) { busy=true; continue; }
      if(!OwnPosition()) continue;
      string label=PositionGetString(POSITION_COMMENT);
      bool current=Current(label);
      if(current) found=true;
      bool buy=(PositionGetInteger(POSITION_TYPE)==POSITION_TYPE_BUY);
      double pnl=PositionGetDouble(POSITION_PROFIT)+PositionGetDouble(POSITION_SWAP);
      if(remove || PositionGetDouble(POSITION_SL)<=0 ||
         (current && (phase==Aborting || (phase==Retiring && pnl<0))))
      {
         busy=true;
         ulong start=GetMicrosecondCount();
         Result(broker.PositionClose(t),start);
      }
      else Trail(t,label,buy);
   }
   // An acknowledgement and a fill can arrive in either order. Require
   // a separate quiet inventory pass before permitting a replacement.
   if(!busy && !remove && (phase==Retiring || phase==Aborting || (phase==Active && !found)))
   {
      Transition(Idle);
      return false;
   }
   return !busy && phase==Idle;
}

void OnTick()
{
   if(!SymbolInfoTick(_Symbol,quote) || quote.time_msc<=0 || quote.bid<=0 || quote.ask<quote.bid) return;
   double equity=AccountInfoDouble(ACCOUNT_EQUITY);
   if(equity>peak)
   {
      peak=equity;
      if(SubmitDemo) Store("peak",peak);
   }
   bool fresh=Ingest();
   if(!reported && fresh)
   {
      Print("3d replay ",firstSeen,"..",lastSeen," ticks=",covered," bars=",tib.bars,
            " partial=",tib.n," ready=",Ready());
      reported=true;
   }
   if(CanSend())
   {
      if(phase==Active && Breach(quote)) Transition(Retiring);
      if(!Manage()) return;
   }
   MqlTick latest;
   if(!fresh || quote.time_msc<boundary || quote.time<TimeCurrent() || !SymbolInfoTick(_Symbol,latest) || latest.time_msc!=quote.time_msc ||
      latest.bid!=quote.bid || latest.ask!=quote.ask) return;
   double center=BuyCenter ? quote.ask : quote.bid;
   double step=Spacing*tib.atr_short;
   bool signal=Eligible(center,step);
   if(signal && !wasSignal) Print("Eligible center=",center," spacing=",step);
   wasSignal=signal;
   if(signal && CanSend())
   {
      if(Place(center,step)) Transition(Active);
      else if(phase==Placing)
      {
         Transition(Aborting);
         Manage();
      }
   }
}
void OnDeinit(const int reason)
{
   if(initialized && reason==REASON_REMOVE && CanSend())
   {
      Transition(Aborting);
      if(!Manage(true)) Print("EA removed: verify all closes/cancellations at broker.");
   }
   if(initialized && SubmitDemo) GlobalVariableSet(key+"owner",0);
}
