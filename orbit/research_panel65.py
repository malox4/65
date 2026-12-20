"""TradingAgents-inspired evidence board, attached to the existing Desk65 council.
Independent implementation. Reports are evidence, not extra correlated votes."""

def panel(snapshot, mixed, extra):
    ev=snapshot['evidence']
    direction=1 if ev['plan']['initial_target']>ev['plan']['entry'] else -1
    frames=ev['frames']
    bullish=[k for k,v in frames.items() if v and v['trend']==1]
    bearish=[k for k,v in frames.items() if v and v['trend']==-1]
    def source(name):
        x=mixed['families'][name]
        return dict(state=x['state'],direction=x['vote'],evidence=x['evidence'])
    # Explicitly separate source categories; no sentiment or fundamentals inferred from price.
    news=source('news'); flows=source('whale')
    tech=dict(state='AVAILABLE' if any(frames.values()) else 'MISSING',
              frames=frames,last_closed_price=ev['last_closed_price'],session_stoch=source('session_stoch'))
    cases={}
    for name,d,aligned,opposed in [('bull',1,bullish,bearish),('bear',-1,bearish,bullish)]:
        cases[name]=dict(supporting_frames=aligned,opposing_frames=opposed,
             supporting_sources=[k for k,v in mixed['families'].items() if v['vote']==d],
             opposing_sources=[k for k,v in mixed['families'].items() if v['vote']==-d])
    return dict(mode='PAPER_EVIDENCE_ONLY',asof=snapshot['asof'],
         analysts=dict(technical=tech,news=news,sentiment=source('sentiment'),
                       fundamentals=extra['fundamentals'],whales=flows,derivatives=extra['derivatives'],
                       token_unlock=extra['token_unlock'],microstructure=extra['microstructure']),
         competing_cases=cases,
         scenarios=dict(candidate_direction=direction,entry=ev['plan']['entry'],
                        invalidation=ev['plan']['initial_stop'],target=ev['plan']['initial_target'],
                        basis='fixed candidate levels, not a probability forecast'),
         risk=ev['risk'],missing=[k for k,v in ev['availability'].items() if not v],
         note='Council debates these reports; independent risk veto and governance remain mandatory.')
