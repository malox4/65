#include <cmath>
#include <algorithm>
extern "C" void metrics(int n,const int* ids,const int* end,const double* rr,const double* stop,int from,int to,double* out){
    int free=from,num=0,w=0,open=0;double sum=0,sq=0,pos=0,neg=0;
    for(int k=0;k<n;k++){
        int i=ids[k];if(i<from||i<free||!std::isfinite(stop[i]))continue;if(i>=to)break;
        if(end[i]<0||end[i]>to){open++;break;}
        free=end[i];double r=rr[i];num++;w+=r>0;sum+=r;sq+=r*r;if(r>0)pos+=r;else neg-=r;
    }
    double mean=num?sum/num:0,sd=num>1?std::sqrt(std::max(0.,(sq-sum*sum/num)/(num-1))):0;
    out[0]=num;out[1]=w;out[2]=mean;out[3]=mean*num/(num+15)-.85*sd/std::sqrt(std::max(1,num));out[4]=sum;out[5]=open;out[6]=neg?pos/neg:NAN;
}
