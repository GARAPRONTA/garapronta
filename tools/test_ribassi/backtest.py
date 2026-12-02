import pandas as pd, numpy as np, sys, json
df=pd.read_pickle('tools/test_ribassi/esiti.pkl').reset_index(drop=True)
F=np.select([df.importo<150e3,df.importo<1e6,df.importo<5.382e6],[1,2,3],4)
df['fascia']=F
A={k:df[k].values for k in ['cf','provincia','regione','cat','crit','proc','tipo','cpv5','cpv3']}
da=df.da.values.astype('datetime64[D]'); rib=df.rib.values; limp=df.limp.values; fas=df.fascia.values
noff=df.n.fillna(0).values
def wq(v,w,q):
    o=np.argsort(v); v=v[o]; w=w[o]; c=np.cumsum(w)/w.sum(); return float(np.interp(q,c,v))
def attuale(i,H):
    c=A['cat'][i]; f=fas[i]; cr=A['crit'][i]
    if not isinstance(c,str): return None
    base=H&(A['cat']==c)
    levels=[]
    for key in ['cf','provincia','regione',None]:
        z=base if key is None else base&(A[key]==A[key][i])
        if key=='cf':
            levels += [z&(fas==f)&(A['crit']==cr), z&(fas==f), z]
        else:
            levels += [z&(fas==f)&(A['crit']==cr), z&(fas==f)]
    for m in levels:
        if m.sum()>=6:
            r=rib[m]; return np.median(r),np.percentile(r,25),np.percentile(r,75),int(m.sum())
    return None
def nuovo(i,H,P):
    m=H&(A['crit']==A['crit'][i])
    if P.get('stessa_proc',1): m&=(A['proc']==A['proc'][i])
    idx=np.nonzero(m)[0]
    if len(idx)<6: return None
    pen=np.zeros(len(idx))
    same_cf=A['cf'][idx]==A['cf'][i]; same_pr=A['provincia'][idx]==A['provincia'][i]; same_rg=A['regione'][idx]==A['regione'][i]
    pen+=np.where(same_cf,0,np.where(same_pr,P['prov'],np.where(same_rg,P['reg'],P['ita'])))
    pen+=np.where(A['cat'][idx]==A['cat'][i],0,P['cat'])
    pen+=np.where(A['tipo'][idx]==A['tipo'][i],0,P['tipo'])
    pen+=np.where(A['cpv5'][idx]==A['cpv5'][i],0,np.where(A['cpv3'][idx]==A['cpv3'][i],P['cpv']/2,P['cpv']))
    pen+=P['imp']*np.abs(limp[idx]-limp[i])
    age=(da[i]-da[idx]).astype(float)/365.0
    pen+=P['eta']*np.clip(age,0,None)
    k=min(P['k'],len(idx)); sel=np.argpartition(pen,k-1)[:k]
    w=np.exp(-pen[sel]); r=rib[idx][sel]
    return wq(r,w,.5),wq(r,w,.25),wq(r,w,.75),k
def valuta(test,fun,**kw):
    err=[];cov=[];out=[]
    for i in test:
        H=da<df.dp.values[i].astype('datetime64[D]')
        p=fun(i,H,**kw) if kw else fun(i,H)
        if p is None: continue
        e=abs(p[0]-rib[i]); err.append(e); cov.append(p[1]<=rib[i]<=p[2]); out.append((i,p[0],rib[i]))
    err=np.array(err); return dict(n=len(err),mae=round(err.mean(),2),med_err=round(np.median(err),2),entro3=round((err<=3).mean()*100,1),cop=round(np.mean(cov)*100,1)),out
if __name__=='__main__':
    rng=np.random.default_rng(1)
    t25=df.index[(df.dp>='2025-01-01')&df.crit.isin(['prezzo','oepv'])].values
    tune=rng.choice(t25[df.dp.values[t25]<np.datetime64('2025-07-01')],1500,replace=False)
    P0=dict(prov=0.7,reg=1.4,ita=2.5,cat=1.5,tipo=0.6,cpv=0.6,imp=1.0,eta=0.5,k=25,stessa_proc=1)
    print('attuale', valuta(tune,attuale)[0])
    print('nuovo  ', valuta(tune,nuovo,P=P0)[0])
