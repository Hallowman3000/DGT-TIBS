// Fixed-size native state, no indicator handles. Output fields persist until next close.
struct Tib
{
   double open, high, low, close, atr_short, atr_long;
   int count, imbalance, threshold, bars;
   bool flow;
   double first, top, bottom, previous, sum_short, sum_long;
   int lo, hi, fast, slow, n, theta, sign, target;
   int lengths[20], signedCounts[20];

   void Init(int minimum,int maximum,int shortPeriod,int longPeriod)
   {
      lo=minimum; hi=maximum; fast=shortPeriod; slow=longPeriod;
      n=theta=sign=bars=count=imbalance=0;
      target=threshold=lo;
      previous=sum_short=sum_long=atr_short=atr_long=0;
      open=high=low=close=0;
      flow=false;
   }

   double Wilder(double tr,int period,double &sum,double prior)
   {
      if(bars>period) return (prior*(period-1)+tr)/period;
      sum+=tr;
      return bars==period ? sum/period : 0;
   }

   bool Push(double bid,double ask)
   {
      if(bid<=0 || ask<bid || !MathIsValidNumber(bid) || !MathIsValidNumber(ask))
         return false;
      double price=MathFloor((bid+ask)*0.5*1e8+0.5)/1e8;
      if(previous>0 && price!=previous) sign=(price>previous ? 1 : -1);
      previous=price;
      if(n==0) first=top=bottom=price;
      top=MathMax(top,price);
      bottom=MathMin(bottom,price);
      n++;
      theta+=sign;
      if(MathAbs(theta)<target) return false;

      double tr=top-bottom;
      if(bars>0) tr=MathMax(tr,MathMax(MathAbs(top-close),MathAbs(bottom-close)));
      open=first; high=top; low=bottom; close=price;
      count=n; imbalance=theta; threshold=target;
      flow=(4.0*n<target*target);
      lengths[bars%20]=n;
      signedCounts[bars%20]=theta;
      bars++;
      atr_short=Wilder(tr,fast,sum_short,atr_short);
      atr_long=Wilder(tr,slow,sum_long,atr_long);
      n=theta=0;
      if(bars>=20)
      {
         double total=0, bias=0;
         for(int i=0;i<20;i++)
         {
            int j=(bars+i)%20;
            total+=lengths[j];
            bias+=(double)signedCounts[j]/lengths[j];
         }
         int estimate=(int)MathCeil(total*MathAbs(bias)/400.0-1e-9);
         target=(estimate<lo ? lo : (estimate>hi ? hi : estimate));
      }
      return true;
   }
};
