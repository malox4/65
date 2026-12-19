from pathlib import Path
import pandas as pd
root=Path(__file__).parent
a=pd.read_csv('top/flow.csv').query("tf==15 and limit==60 and entry<'2026-12-01' and rule in ['fade','unwind']")
d=pd.read_csv(root/'flow_dec.csv')
p=pd.concat([a,d]).pivot(index=['entry','symbol'],columns='rule',values='net_bp').dropna().reset_index()
rows=[]
for start,end in [('08','10'),('10','12'),('12','13'),('08','13')]:
    g=p[(p.entry.str[5:7]>=start)&(p.entry.str[5:7]<end)]
    for s in ['ALL','BTC','ETH','SOL']:
        f=g if s=='ALL' else g[g.symbol==s]
        for rule in ['fade','unwind']:
            r=f[rule]
            rows.append([f.entry.min(),f.entry.max(),s,rule,len(r),100*(r>0).mean(),r.mean(),r.sum()/10])
out=pd.DataFrame(rows,columns='first last asset rule n win_pct mean_bp usd_per_1000_fixed'.split())
out.to_csv(root/'flow_check.csv',index=False,float_format='%.5f')
print(out.query("asset=='ALL'").round(3).to_string(index=False))
