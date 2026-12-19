// Linux C++17 fixture for selected EA functions. Stub only platform interfaces.
#include <algorithm>
#include <cassert>
#include <cmath>
#include <iostream>
#include <map>
#include <string>
#include <vector>
using std::string;
#define MathAbs std::abs
#define MathFloor std::floor
#define MathCeil std::ceil
#define MathRound std::round
#define MathIsValidNumber std::isfinite
#define MathMax std::max
#define MathMin std::min
#include "Tib.mqh"

#define input
#define Print(...)
#define PrintFormat(...)
#define GlobalVariablesFlush()
#define ResetLastError()
#define GetLastError() 0
#define IntegerToString std::to_string
#define StringFind(s, x) s.find(x)
#define MQLInfoInteger(x) false
#define AccountInfoDouble(x) 10000.0
#define NormalizeDouble(x, d) (std::round((x)*100)/100)
enum {
   INIT_SUCCEEDED, INIT_FAILED, INIT_PARAMETERS_INCORRECT, SYMBOL_VOLUME_STEP,
   SYMBOL_VOLUME_MIN, SYMBOL_VOLUME_MAX, SYMBOL_TRADE_TICK_SIZE, SYMBOL_TRADE_CONTRACT_SIZE,
   SYMBOL_CURRENCY_BASE, SYMBOL_CURRENCY_PROFIT, ACCOUNT_MARGIN_MODE,
   ACCOUNT_MARGIN_MODE_RETAIL_HEDGING, ACCOUNT_LOGIN, ACCOUNT_TRADE_MODE,
   ACCOUNT_TRADE_MODE_DEMO, TRADE_RETCODE_DONE, TRADE_RETCODE_PLACED, TRADE_RETCODE_TIMEOUT,
   TRADE_RETCODE_CONNECTION, TRADE_RETCODE_ERROR, TRADE_RETCODE_DONE_PARTIAL, COPY_TICKS_ALL
};
using ENUM_SYMBOL_INFO_DOUBLE = int;
string _Symbol="XAUUSD", base="XAU";
std::map<int,double> spec={{SYMBOL_VOLUME_MIN,0.01},{SYMBOL_VOLUME_MAX,10},
    {SYMBOL_VOLUME_STEP,0.01},{SYMBOL_TRADE_TICK_SIZE,0.01},{SYMBOL_TRADE_CONTRACT_SIZE,100}};
double SymbolInfoDouble(string, int k) { return spec.at(k); }
string SymbolInfoString(string, int k) { return k==SYMBOL_CURRENCY_BASE ? base : "USD"; }
std::map<int,int> account={{ACCOUNT_MARGIN_MODE,ACCOUNT_MARGIN_MODE_RETAIL_HEDGING},
                           {ACCOUNT_LOGIN,101},{ACCOUNT_TRADE_MODE,ACCOUNT_TRADE_MODE_DEMO}};
int AccountInfoInteger(int k) { return account.at(k); }
std::map<string,double> globals;
bool GlobalVariableCheck(string k) { return globals.count(k); }
double GlobalVariableGet(string k) { return globals.count(k) ? globals.at(k) : 0; }
bool GlobalVariableSet(string k, double v) { globals[k]=v; return true; }

void GlobalVariableTemp(string k) { globals.emplace(k,0); }
bool GlobalVariableSetOnCondition(string k, double v, double test) {
   return globals.at(k)==test && GlobalVariableSet(k,v);
}
#define OrdersTotal() 0
#define PositionsTotal() 0
#define OrderGetTicket(i) 0
#define PositionGetTicket(i) 0
#define OwnOrder() true
#define OrderGetString(i) string()
#define TimeCurrent() 1700000000L
using ENUM_ORDER_TYPE = int;
enum { ORDER_TYPE_BUY, ORDER_TYPE_SELL, ORDER_TYPE_BUY_STOP, ORDER_TYPE_SELL_STOP,
       ORDER_TYPE_BUY_LIMIT, ORDER_TYPE_SELL_LIMIT, ORDER_TYPE_BUY_STOP_LIMIT,
       POSITION_SL, POSITION_TP, POSITION_PRICE_OPEN, POSITION_VOLUME };
#define Prop(x) 0L
#define _Point 0.01
#define StringLen(s) s.size()
#define StringSubstr(s, ...) s.substr(__VA_ARGS__)
#define StringToInteger(s) std::stol(s)
#define GetMicrosecondCount() 0
#define Session(x) true
#define SymbolInfoTick(x,q) ((q=quote),true)
bool visible=true;
#define PositionSelectByTicket(t) visible
#define OwnPosition() true
#define PositionGetString(k) broker.label
#define PositionGetDouble(k) broker.position.at(k)
#define ORDER_TIME_GTC 0
#define ORDER_FILLING_RETURN 0
struct CTrade {
   std::map<int,double> position;
   string label;
   int placed=0;
   bool SetTypeFillingBySymbol(string) { return true; }
   void SetTypeFilling(int) {}
   ulong ResultOrder() { return 1; }
   bool PositionOpen(string,int type,double lots,double price,double sl,double tp,string id) {
      assert(type==ORDER_TYPE_SELL && price==2300 && lots==0.01 && sl==2309);
      position={{POSITION_SL,sl},{POSITION_TP,tp},{POSITION_PRICE_OPEN,price},{POSITION_VOLUME,lots}};
      label=id;
      code=TRADE_RETCODE_DONE;
      return true;
   }
   bool PositionModify(ulong,double sl,double) {
      position[POSITION_SL]=sl;
      code=TRADE_RETCODE_DONE;
      return true;
   }
   bool OrderOpen(string,int type,double lots,double,double price,double sl,double,int,int,string id) {
      bool top=placed%2==0;
      assert(type==(top ? ORDER_TYPE_SELL_LIMIT : ORDER_TYPE_BUY_LIMIT));
      assert(lots==0.01 && price==2300+(top ? 1 : -1)*(placed/2+1));
      assert(sl==(top ? 2309 : 2291) && id==label);
      ++placed;
      code=TRADE_RETCODE_PLACED;
      return true;
   }
   uint code;
   uint ResultRetcode() { return code; }
   void SetExpertMagicNumber(ulong) {}
   void SetAsyncMode(bool) {}
   void SetMarginMode() {}
};
struct MqlTick { long time_msc; double bid,ask; };
std::vector<MqlTick> feed;
int CopyTicksRange(string, std::vector<MqlTick> &buf, int, long from, long to) {
   buf.clear();
   for(auto q:feed) if(from<=q.time_msc && q.time_msc<=to) buf.push_back(q);
   return buf.size();
}
bool Ingest();
#include "selected.hpp"

int main() {
   assert(!SubmitDemo && !CanSend());
   SubmitDemo=true;
   account[ACCOUNT_TRADE_MODE]=-1; assert(OnInit()==INIT_FAILED);
   account[ACCOUNT_TRADE_MODE]=ACCOUNT_TRADE_MODE_DEMO;
   account[ACCOUNT_MARGIN_MODE]=-1; assert(OnInit()==INIT_FAILED);
   account[ACCOUNT_MARGIN_MODE]=ACCOUNT_MARGIN_MODE_RETAIL_HEDGING;
   GoldSymbol=_Symbol="EURUSD"; assert(OnInit()==INIT_FAILED);
   GoldSymbol=_Symbol="XAUUSD.c"; base="XAG"; assert(OnInit()==INIT_FAILED);
   base="XAU"; spec[SYMBOL_VOLUME_STEP]=0.1; assert(OnInit()==INIT_PARAMETERS_INCORRECT);
   spec[SYMBOL_VOLUME_STEP]=0.01; assert(OnInit()==INIT_SUCCEEDED);
   assert(Snap(2300.125)==2300.13);
   assert(OnInit()==INIT_FAILED); // already owned
   globals[key+"owner"]=0;
   globals[key+"phase"]=Active; globals[key+"id"]=12;
   globals[key+"up"]=2309; globals[key+"dn"]=2291; globals[key+"peak"]=11000;
   long t=1700000000000;
   quote={t,2300,2300.1};
   feed={{t-259200001,2301,2302},{t-259200000,2320,2321},{t-1,2299,2300},quote};
   assert(OnInit()==INIT_SUCCEEDED && phase==Active && grid==12 && peak==11000);
   assert(tib.n==2 && covered==2 && phase==Active);
   quote=feed.back();
   assert(Ingest() && phase==Active && covered==2 && tib.n==3);
   assert(Ingest() && tib.n==3);
   feed.push_back(quote);
   assert(Ingest() && tib.n==4 && consumed==2);
   feed.push_back({t+1,2308.9,2309}); quote.time_msc=t+2; feed.push_back(quote);
   assert(Ingest() && phase==Retiring && tib.n==6);
   consumed=0; feed.clear();
   globals[key+"owner"]=0; globals[key+"phase"]=Placing;
   assert(OnInit()==INIT_SUCCEEDED && phase==Aborting);
   phase=Idle; tib.atr_short=4;
   assert(Place(2300,Spacing*tib.atr_short) && broker.placed==16);
   quote.ask=2298; tib.atr_short=9; // trail uses original ATR
   Trail(1,broker.label,false); assert(broker.position.at(POSITION_SL)==2299);
   quote.ask=2298.5;
   Trail(1,broker.label,false); assert(broker.position.at(POSITION_SL)==2299);
   broker.code=TRADE_RETCODE_PLACED; assert(Result(true,0,true));
   broker.code=TRADE_RETCODE_DONE_PARTIAL; assert(!Result(true,0));
   broker.code=TRADE_RETCODE_TIMEOUT; assert(!Result(false,0) && locked);
   locked=false; globals[key+"owner"]=0; assert(OnInit()==INIT_SUCCEEDED && locked);
   // Isolate an acknowledged center whose ticket is absent from inventory.
   locked=false; globals[key+"lock"]=0; visible=false; tib.atr_short=4;
   assert(!Place(2300,Spacing*tib.atr_short) && locked && broker.placed==16);
   std::cout << "Mock EA assertions passed: identity, account, sizing, restart, history, breach, grid, trail, retcodes\n";
}
