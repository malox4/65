#include <cmath>
extern "C" void paths(int n,const double* o,const double* h,const double* l,const double* a,int d,double sl,double tp,double cost,int* end,double* rr,double* net,double* stop,double* target){
 for(int i=1;i<n;i++){
  end[i]=-1;rr[i]=net[i]=NAN;stop[i]=target[i]=NAN;
  double e=o[i],r=std::fmax(.004*e,sl*a[i-1]);
  if(!std::isfinite(a[i-1])||!std::isfinite(e)||e<=0||r<=0)continue;
  stop[i]=e-d*r;target[i]=e+d*tp*r;
  if(stop[i]<=0||target[i]<=0)continue;
  // Same $300, $400 minimum nominal feasibility and net reward/risk as paper desk.
  if(r/e+cost>.015+1e-12||(tp*r/e-cost)/(r/e+cost)<1.5)continue;
  for(int j=i;j<n;j++){
   bool s=d==1?l[j]<=stop[i]:h[j]>=stop[i];
   bool t=d==1?h[j]>=target[i]:l[j]<=target[i];
   if(!s&&!t)continue;
   double fill=s?(d==1?std::fmin(o[j],stop[i]):std::fmax(o[j],stop[i])):target[i];
   net[i]=d*(fill/e-1)-cost;rr[i]=net[i]/(r/e+cost);end[i]=j+1;break;
  }
 }
}
