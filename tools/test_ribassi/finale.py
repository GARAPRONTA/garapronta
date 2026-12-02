import numpy as np, json, pandas as pd
from backtest import *
P=json.load(open('best.json'))
rng=np.random.default_rng(11)
t=df.index[(df.dp>='2025-07-01')&df.crit.isin(['prezzo','oepv'])].values
test=rng.choice(t,2000,replace=False)
ra,oa=valuta(test,attuale); rn,on=valuta(test,nuovo,P=P)
print('ATTUALE',ra); print('NUOVO  ',rn)
seg=lambda i:(df.crit[i],df.proc[i])
for name,o in [('attuale',oa),('nuovo',on)]:
    d=pd.DataFrame(o,columns=['i','pred','vero']); d['err']=(d.pred-d.vero).abs(); d['seg']=[seg(i) for i in d.i]
    print(name); print(d.groupby('seg').err.agg(['count','mean','median']).round(2).to_string())
