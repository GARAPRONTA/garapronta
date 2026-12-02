import numpy as np, json
from backtest import *
rng=np.random.default_rng(7)
t25=df.index[(df.dp>='2025-01-01')&df.crit.isin(['prezzo','oepv'])].values
tune=rng.choice(t25[df.dp.values[t25]<np.datetime64('2025-07-01')],700,replace=False)
best=None
P0=dict(prov=0.7,reg=1.4,ita=2.5,cat=1.5,tipo=0.6,cpv=0.6,imp=1.0,eta=0.5,k=25,stessa_proc=1)
cand=[P0]
for _ in range(22):
    cand.append(dict(prov=rng.uniform(0,2),reg=rng.uniform(0.5,3),ita=rng.uniform(1,5),cat=rng.uniform(0,3),tipo=rng.uniform(0,2),cpv=rng.uniform(0,2),imp=rng.uniform(0,3),eta=rng.uniform(0,2),k=int(rng.choice([10,15,25,40,60,100])),stessa_proc=1))
res=[]
for P in cand:
    r,_=valuta(tune,nuovo,P=P); res.append((r['mae'],P,r)); print(r['mae'],r['entro3'],r['cop'],{k:(round(v,2) if isinstance(v,float) else v) for k,v in P.items()},flush=True)
res.sort(key=lambda x:x[0]); json.dump(res[0][1],open('best.json','w')); print('BEST',res[0])
