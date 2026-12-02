import numpy as np, json
import backtest as B
from backtest import *
NORD={'PIEMONTE',"VALLE D'AOSTA",'LOMBARDIA','LIGURIA','VENETO','FRIULI VENEZIA GIULIA','EMILIA ROMAGNA','PROVINCIA AUTONOMA DI TRENTO','PROVINCIA AUTONOMA DI BOLZANO'}
CENTRO={'TOSCANA','UMBRIA','MARCHE','LAZIO','ABRUZZO','MOLISE','SARDEGNA'}
mac=np.array(['N' if r in NORD else 'C' if r in CENTRO else 'S' for r in df.regione.fillna('')])
P=json.load(open('best.json'))
def nuovo2(i,H,P,mpen):
    m=H&(A['crit']==A['crit'][i])&(A['proc']==A['proc'][i])
    idx=np.nonzero(m)[0]
    if len(idx)<6: return None
    same_cf=A['cf'][idx]==A['cf'][i]; same_pr=A['provincia'][idx]==A['provincia'][i]; same_rg=A['regione'][idx]==A['regione'][i]
    pen=np.where(same_cf,0,np.where(same_pr,P['prov'],np.where(same_rg,P['reg'],np.where(mac[idx]==mac[i],P['ita'],P['ita']+mpen))))
    pen=pen+np.where(A['cat'][idx]==A['cat'][i],0,P['cat'])+np.where(A['tipo'][idx]==A['tipo'][i],0,P['tipo'])
    pen+=np.where(A['cpv5'][idx]==A['cpv5'][i],0,np.where(A['cpv3'][idx]==A['cpv3'][i],P['cpv']/2,P['cpv']))
    pen+=P['imp']*np.abs(limp[idx]-limp[i]); pen+=P['eta']*np.clip((da[i]-da[idx]).astype(float)/365,0,None)
    k=min(P['k'],len(idx)); sel=np.argpartition(pen,k-1)[:k]; w=np.exp(-pen[sel]); r=rib[idx][sel]
    return wq(r,w,.5),wq(r,w,.25),wq(r,w,.75),k
rng=np.random.default_rng(11)
t=df.index[(df.dp>='2025-07-01')&df.crit.isin(['prezzo','oepv'])].values
test=rng.choice(t,2000,replace=False)
ta=np.array([i for i in t if df.crit[i]=='prezzo' and df.proc[i]=='aperta'])
for mp in [0,1.5,3,6]:
    print('macro penalita',mp,'tutte',valuta(test,nuovo2,P=P,mpen=mp)[0],'| aperte prezzo',valuta(ta,nuovo2,P=P,mpen=mp)[0],flush=True)
