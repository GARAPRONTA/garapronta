import numpy as np
rng=np.random.default_rng(1)
def soglia_A(r):
    r=np.sort(r); n=len(r)
    if n<5: return None
    k=int(np.ceil(0.1*n)); m=r[k:n-k]
    somma=round(float(m.sum()),2); media=m.mean()
    sopra=m[m>media]; scarto=(sopra-media).mean() if len(sopra) else 0.0
    if n>=15:
        dec=f"{somma:.2f}".split('.')[1]; prod=int(dec[0])*int(dec[1])
        return media+scarto-scarto*prod/100
    return media*1.2 if (scarto/media if media else 0)<=0.15 else media+scarto
def vincitore_A(r):
    s=soglia_A(r)
    if s is None: return r.max(), None
    ok=r[r<s-1e-9]
    return (ok.max() if len(ok) else None), s
def sim(mu,s,n,N=4000):
    W=[];S=[]
    for _ in range(N):
        r=np.clip(np.round(rng.normal(mu,s,n),3),0.01,60)
        w,so=vincitore_A(r); W.append(w if w is not None else np.nan); S.append(so if so is not None else np.nan)
    return np.array(W),np.array(S)
