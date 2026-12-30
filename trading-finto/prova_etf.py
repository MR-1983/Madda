"""Prova storica di due strategie mensili su ETF (solo simulazione). Esito: BOCCIATE, non attivate.

Parametri fissati prima. Scelta sul 2008-2018 (vince "dual"), giudizio sul 2019-2026: rende meno
dell'ETF globale ACWI con un calo massimo analogo. Rendimenti in dollari, dividendi inclusi,
tasse e cambio esclusi, costo 0,1% per lato. Uso: python3 prova_etf.py
"""
import json,urllib.request,datetime as dt,statistics as st,sys
from concurrent.futures import ThreadPoolExecutor
SY="SPY EFA IEF VNQ DBC BIL AGG ACWI".split();COST=.001
def f(s):
    u=f'https://query2.finance.yahoo.com/v8/finance/chart/{s}?period1=1167609600&period2={int(dt.datetime.now().timestamp())}&interval=1d'
    r=json.load(urllib.request.urlopen(urllib.request.Request(u,headers={'User-Agent':'Mozilla/5.0'}),timeout=30))['chart']['result'][0]
    today=dt.datetime.now(dt.UTC).date();o={}
    for t,a in zip(r['timestamp'],r['indicators']['adjclose'][0]['adjclose']):
        d=dt.datetime.fromtimestamp(t,dt.UTC).date()
        if a and d<today:o[d]=a
    return s,o
with ThreadPoolExecutor(4) as ex:P=dict(ex.map(f,SY))
days=sorted(set.intersection(*(set(P[s]) for s in SY if s not in('BIL','ACWI'))))
def px(s,d):return P[s].get(d)
ME=[a for a,b in zip(days,days[1:]) if a.month!=b.month]
def trend(i):
    w={}
    for s in('SPY','EFA','IEF','VNQ','DBC'):
        h=[P[s][d] for d in ME[i-9:i+1]];k=s if h[-1]>sum(h)/10 else 'BIL';w[k]=w.get(k,0)+.2
    return w
def dual(i):
    m=lambda s:P[s][ME[i]]/P[s][ME[i-12]]-1
    b=max(('SPY','EFA'),key=m);return {b if m(b)>m('BIL') else 'AGG':1.}
def mix(i):return {'ACWI':.6,'AGG':.4}
def acwi(i):return {'ACWI':1.}
def spy(i):return {'SPY':1.}
def run(rule,a,z):
    # segnale a fine mese, esecuzione alla chiusura del giorno dopo
    ex={days[days.index(d)+1]:i for i,d in enumerate(ME)}
    i0=max(i for i,d in enumerate(ME) if d<a);v=1000.;w=rule(i0);v*=1-COST;h={s:v*x for s,x in w.items()};prev=None;C=[];turn=0
    for d in days:
        if d<a or d>z:continue
        if prev:
            for s in h:h[s]*=P[s][d]/P[s][prev]
        v=sum(h.values())
        if d in ex and ex[d]>i0 and rule is not acwi and rule is not spy:
            w=rule(ex[d]);t=sum(abs(w.get(s,0)*v-h.get(s,0)) for s in set(w)|set(h));v-=t*COST;turn+=t/v/2;h={s:v*x for s,x in w.items()}
        C.append((d,v));prev=d
    r=[b[1]/a[1]-1 for a,b in zip(C,C[1:])];y=(C[-1][0]-C[0][0]).days/365.25;pk=0;dd=0
    for _,x in C:pk=max(pk,x);dd=max(dd,1-x/pk)
    rf=(P['BIL'][C[-1][0]]/P['BIL'][C[0][0]])**(1/y)-1;c=(v/1000)**(1/y)-1
    return C,f'{v:6.0f} EUR  {c:+.1%}/anno  calo max {dd:.1%}  Sharpe {(st.mean(r)*252-rf)/(st.stdev(r)*252**.5):.2f}  ricambio {turn/y:.1f}x/anno'
R=dict(trend5=trend,dual=dual,mix6040=mix,ACWI=acwi,SPY=spy)
D=dt.date;last=days[-1]
print({s:str(min(P[s])) for s in SY},last)
per=[('SVILUPPO 2008-2018',D(2008,6,2),D(2018,12,31))]
per+=[('RISERVATO 2019-2026',D(2019,1,2),last)]+[(f'  {n}',a,b) for n,a,b in(('covid 2020',D(2020,1,2),D(2020,12,31)),('2022',D(2022,1,3),D(2022,12,30)),('2026',D(2026,1,2),last))]
for n,a,z in per:
    print(n)
    for k,g in R.items():print('  %-8s'%k,run(g,a,z)[1])
