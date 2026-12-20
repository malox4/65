from orbit.mentor6 import *
from orbit.mentor6_agent import replay
def main():
 files=sorted(P.glob('*_profiles.csv'));coins=[f.name.removesuffix('_profiles.csv') for f in files]
 if len(coins)!=20:raise RuntimeError(f'incomplete: {len(coins)}/20')
 x=pd.concat([pd.read_csv(f) for f in files],ignore_index=True);x.to_csv(P/'profiles.csv.gz',index=False)
 files=[pd.read_csv(P/(c+'_events.csv')) for c in coins if (P/(c+'_events.csv')).stat().st_size>1]
 e=pd.concat(files,ignore_index=True) if files else pd.DataFrame(columns=['coin','tf','strategy','side','mix','t','entry','stop','target','quality','end','net'])
 e['t']=pd.to_datetime(e.t,utc=True);e['end']=pd.to_datetime(e.end,utc=True)
 e.to_csv(P/'events.csv.gz',index=False)
 e2=e[e.mix=='mix']
 # Persist the complete learned evidence, including rejected profiles, as of Dec 1.
 memory=x.drop(columns=[k for k in x if k.startswith('dec_')]).copy()
 memory['eligible']=(memory.fit_n>=30)&(memory.val_n>=10)&(memory.fit_pnl>0)&(memory.val_pnl>0)&(memory.nov_n>=10)&(memory.nov_pnl>0)
 memory['reason']=np.where(memory.eligible,'positive three chronological windows','insufficient or nonpositive prior evidence')
 memory.to_csv(P/'learned_memory.csv.gz',index=False)
 ix,data,end=followup(coins);dec=pd.Timestamp('2026-12-01',tz='UTC');cut=ix.searchsorted(dec)
 summary=dict(coins=coins,profiles=len(x),by_mode={},by_rule={})
 for mode in ('solo','mix'):
  q=e[e.mix==mode]
  selected=x.query('fit_n>=30 and val_n>=10 and fit_pnl>0 and val_pnl>0 and mode==@mode')
  summary['by_mode'][mode]={'validated_profiles':len(selected),'events':len(q)}
  for month,start,stop in [('nov',0,cut),('dec',cut,len(ix))]:
   a=q[(q.t>=ix[start])&(q.t<ix[stop] if stop<len(ix) else q.t<end)]
   z,tr=portfolio(a,ix[start:stop],{c:v[start:stop] for c,v in data.items()},True)
   tr.to_csv(P/f'{mode}_{month}_trades.csv',index=False)
   summary['by_mode'][mode][month]=z
   print(mode,month,z,flush=True)
 chosen,audit,learner=replay(e2,dec);audit.to_csv(P/'agent_audit.csv',index=False)
 chosen.to_csv(P/'agent_selected.csv',index=False)
 z,tr=portfolio(chosen,ix[cut:],{c:v[cut:] for c,v in data.items()},True);tr.to_csv(P/'agent_dec_trades.csv',index=False)
 summary['agent']={'events':len(chosen),'dec':z,'shadow_profiles':len(learner.book)}
 print('agent',z,flush=True)
 for (name,mode),g in x.groupby(['rule','mode']):
  summary['by_rule'][name+'_'+mode]={t:{k:float(g[t+'_'+k].sum()) for k in ['n','w','pnl']} for t in ('fit','val','nov','dec')}
 (P/'summary.json').write_text(json.dumps(summary,indent=2,default=lambda v:v.item()))
if __name__=='__main__':main()
