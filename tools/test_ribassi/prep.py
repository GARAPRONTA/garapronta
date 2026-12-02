import pandas as pd, numpy as np, re
df=pd.read_csv('indici/esiti_lavori.csv.gz',sep=';',low_memory=False)
df['dp']=pd.to_datetime(df['data_pub'],errors='coerce')
df['da']=pd.to_datetime(df['data_agg'],errors='coerce')
df.loc[(df.da<'2023-01-01')|(df.da>'2026-12-31'),'da']=pd.NaT
df['da']=df['da'].fillna(df['dp']+pd.Timedelta(days=90))
c=df['criterio'].fillna('').str.upper()
df['crit']=np.where(c.str.contains('MINOR PREZZO|PREZZO PI'),'prezzo',np.where(c.str.contains('QUALIT'),'oepv',np.where(c.str.contains('QUALITATIVI'),'qual','altro')))
p=df['procedura'].fillna('').str.upper()
df['proc']=np.where(p.str.contains('APERTA'),'aperta',np.where(p.str.contains('NEGOZIATA'),'negoziata',np.where(p.str.contains('RISTRETTA'),'ristretta','altro')))
df['nuovo']=df.dp>='2023-07-01'
df['cpv5']=df['cod_cpv'].astype(str).str[:5]; df['cpv3']=df['cod_cpv'].astype(str).str[:3]
df['n']=df['offerte'].where(df.offerte>0,df.offerenti)
df=df[(df.rib>=0.01)&(df.rib<60)&(df.importo>1000)&df.dp.notna()].copy()
df['limp']=np.log10(df.importo)
# parole del tipo di lavoro dall'oggetto
TIPI={'asfalti':r'asfalt|bitum|pavimentaz.*strad|manto stradal|tappetin|fresatur|rifaciment.*strad|manutenzione.*strad|viabilit','frane':r'frana|dissesto|idrogeolog|versante|consolidament|muro di sostegno|scarpat|paramass','scuola':r'scuol|istitut|scolastic|asilo|palestra|liceo','edificio':r'edifici|fabbricat|immobil|palazz|ristruttur|riqualificaz.*energ|efficientament','idraulica':r'fogn|idric|acquedott|depurat|condott|rete idrica|fossi|canal|alveo|fiume|torrent','ponte':r'ponte|viadott|cavalcavia','sport':r'stadio|campo sport|impianto sport|piscina','verde':r'verde|parco|giardin|alberat','illuminaz':r'illuminaz|pubblica illuminazione','cimitero':r'cimiter'}
o=df['oggetto'].fillna('').str.lower()
df['tipo']='altro'
for k,rx in reversed(list(TIPI.items())): df.loc[o.str.contains(rx),'tipo']=k
df.to_pickle('tools/test_ribassi/esiti.pkl')
print(len(df)); print(df[['crit','proc']].value_counts().head(10)); print(df.tipo.value_counts()); print(df.dp.min(),df.dp.max(), df.nuovo.mean())
print(df.groupby(['crit','proc']).rib.median().round(2))
