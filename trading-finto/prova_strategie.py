"""Ricerca storica di strategie (solo simulazione): 128 varianti, nessuna attivata.

Scelta sugli anni vecchi, esame sugli anni recenti e su 12 Paesi. Richiede numpy.
I prezzi scaricati finiscono in d2/ (non versionata).
"""
import json,urllib.request,datetime as dt,os,time,numpy as np
from concurrent.futures import ThreadPoolExecutor
D2=os.path.dirname(os.path.abspath(__file__))+'/d2/';os.makedirs(D2,exist_ok=True);today=dt.datetime.now(dt.UTC).date()
SEC='XLB XLE XLF XLI XLK XLP XLU XLV XLY'.split();CTY='EWG EWJ EWU EWA EWC EWH EWS EWP EWI EWQ EWL EWN'.split()
DOW='AA AXP BA BAC CAT CSCO CVX DD DIS GE HD HPQ IBM INTC JNJ JPM KO MCD MMM MRK MSFT PFE PG T TRV RTX VZ WMT XOM MDLZ'.split()
FAC='MTUM QUAL USMV VLUE'.split()
def get(s):
    p=D2+s.replace('^','_')+'.json'
    for k in range(4):
        if os.path.exists(p):break
        try:
            u=f'https://query2.finance.yahoo.com/v8/finance/chart/{s}?period1=315532800&period2={int(time.time())}&interval=1d'
            b=urllib.request.urlopen(urllib.request.Request(u,headers={'User-Agent':'Mozilla/5.0'}),timeout=40).read();open(p,'wb').write(b)
        except Exception as e:print(s,e);time.sleep(2+k*2)
    r=json.load(open(p))['chart']['result'][0];a=r['indicators'].get('adjclose',[{}])[0].get('adjclose') or r['indicators']['quote'][0]['close'];o={}
    for t,x in zip(r['timestamp'],a):
        d=(dt.datetime(1970,1,1)+dt.timedelta(seconds=t)).date()
        if x and x>0 and d<today:o[d]=x
    return s,o
with ThreadPoolExecutor(5) as ex:P=dict(ex.map(get,['VFINX','^IRX','SPY']+SEC+CTY+DOW+FAC))
def rfon(ds):
    v=0.;out=[]
    for d in ds:v=P['^IRX'].get(d,v);out.append(v/100/252)
    return np.array(out)
def arr(s):ds=sorted(P[s]);return ds,np.array([P[s][d] for d in ds])
def sma(p,n):c=np.cumsum(np.insert(p,0,0));o=np.full(len(p),np.nan);o[n-1:]=(c[n:]-c[:-n])/n;return o
def strat(ds,p):
    r=np.insert(p[1:]/p[:-1]-1,0,0);N=len(p);out={}
    me=np.array([i+1<N and ds[i].month!=ds[i+1].month for i in range(N)])
    def hold(sig):o=np.zeros(N);c=0;
    def monthly(sig):
        o=np.zeros(N);c=0.
        for i in range(N):
            if me[i]:c=sig[i]
            o[i]=c
        return o
    base={}
    for n in(50,100,150,200,250):
        x=np.nan_to_num((p>sma(p,n))*1.);base[f'SMA{n}']=x;base[f'SMA{n}m']=monthly(x)
    base['cross50/200']=(sma(p,50)>sma(p,200))*1.
    for k in(3,6,9,12):
        n=21*k;x=np.zeros(N);x[n:]=p[n:]>p[:-n];base[f'MOM{k}m']=monthly(x)
    c1=np.cumsum(r);c2=np.cumsum(r*r);vol=np.full(N,np.nan);vol[21:]=np.sqrt(np.maximum((c2[21:]-c2[:-21])/21-((c1[21:]-c1[:-21])/21)**2,1e-10)*252)
    for t in(.10,.15,.20):base[f'VOL{int(t*100)}']=np.nan_to_num(np.minimum(1,t/vol))
    for n in(5,10,20):   # compra i ribassi sopra la media 200, vende sopra la media 5
        o=np.zeros(N);c=0;s5=sma(p,5);s2=sma(p,200)
        for i in range(200,N):
            if not c and p[i]<=p[i-n+1:i+1].min() and p[i]>s2[i]:c=1
            elif c and p[i]>s5[i]:c=0
            o[i]=c
        base[f'DIP{n}']=o
    for k,x in base.items():
        out[k]=(x,2)
        if k[:3] in('SMA','MOM','VOL'):
            for L in(1.5,2):out[f'{k} x{L}']=((x*L),2)
    # fine/inizio mese (calendario noto in anticipo)
    idx=[];c=0
    for i in range(N):c=c+1 if i and ds[i].month==ds[i-1].month else 1;idx.append(c)
    idx=np.array(idx);rem=np.zeros(N,int);c=99
    for i in range(N-1,-1,-1):
        if i+1<N:c=1 if ds[i].month!=ds[i+1].month else c+1
        rem[i]=c
    for a,b in((1,3),(3,3),(4,4)):out[f'TOM{a}/{b}']=(((idx<=b)|(rem<=a))*1.,0)
    return r,out
def rets(r,rf,x,lag,cost=.0005):
    w=np.zeros(len(r))
    if lag:w[lag:]=x[:-lag]
    else:w=x
    tu=np.abs(np.diff(w,prepend=0))
    lev=np.maximum(w-1,0)
    return w*r+(1-w)*rf-lev*.005/252-(w>1)*.009/252-tu*cost
def stats(x,b):
    y=len(x)/252;c=np.prod(1+x)**(1/y)-1;cb=np.prod(1+b)**(1/y)-1;v=np.cumprod(1+x);dd=(1-v/np.maximum.accumulate(v)).max()
    n=len(x)//21;e=np.log1p(x[:n*21]).reshape(n,21).sum(1)-np.log1p(b[:n*21]).reshape(n,21).sum(1)
    return c,cb,dd,e.mean()/(e.std(ddof=1)/n**.5) if e.std() else 0
f=lambda s:f'{s[0]:+.1%}/anno contro {s[1]:+.1%}, calo {s[2]:.0%}, t={s[3]:+.1f}'
def main():
    ds,p=arr('VFINX');rf=rfon(ds);r,ST=strat(ds,p);cut=next(i for i,d in enumerate(ds) if d.year>=2010);s0=260
    print('== TEMPISMO su S&P500: scelta',ds[s0],'-2009, esame 2010-',ds[-1],'varianti',len(ST))
    T={k:rets(r,rf,*v) for k,v in ST.items()};A={k:stats(x[s0:cut],r[s0:cut]) for k,x in T.items()};B={k:stats(x[cut:],r[cut:]) for k,x in T.items()}
    print('mercato calo max:',f'{stats(r[s0:cut],r[s0:cut])[2]:.0%} / {stats(r[cut:],r[cut:])[2]:.0%}')
    for lab,ks in(('senza leva',[k for k in T if ' x' not in k]),('con leva',[k for k in T if ' x' in k])):
        w=[k for k in ks if A[k][0]>A[k][1]];z=[k for k in w if B[k][0]>B[k][1]]
        print(f'{lab}: {len(ks)} varianti, {len(w)} battono il mercato prima, {len(z)} anche dopo; qualunque nel dopo: {sum(B[k][0]>B[k][1] for k in ks)}')
        for k in sorted(ks,key=lambda k:-A[k][0])[:3]:
            print('  ',k,'| scelta',f(A[k]),'| ESAME',f(B[k]))
            win=0;o=[]
            for c in CTY:
                d,q=arr(c);rr,SS=strat(d,q);y=rets(rr,rfon(d),*SS[k]);z1=stats(y[260:],rr[260:]);win+=z1[0]>z1[1];o.append(z1[0]-z1[1])
            print(f'      altri Paesi: batte in {win}/{len(CTY)}, media {np.mean(o):+.1%}/anno')
    def panel(names,start):
        d=sorted(set.intersection(*(set(P[n]) for n in names+['SPY'])));d=[x for x in d if x>=start]
        return d,np.array([[P[n][x] for n in names] for x in d]),np.array([P['SPY'][x] for x in d])
    def rot(d,M,rf,k,top,filt):
        N,m=M.shape;R=np.vstack([np.zeros(m),M[1:]/M[:-1]-1]);h=np.zeros(m);cash=1.;v=1.;out=np.zeros(N);pend=None
        for i in range(N):
            g=h*(1+R[i]);cc=cash*(1+rf[i]);nv=g.sum()+cc
            h,cash=g,cc
            if pend is not None:
                w=pend*nv;t=np.abs(w-h).sum()*.0005;h=w*(1-t/nv);cash=nv-t-h.sum();nv-=t;pend=None
            out[i]=nv/v-1;v=nv
            if i>=21*k and i+1<N and d[i].month!=d[i+1].month:
                mo=M[i]/M[i-21*k]-1;b=np.argsort(-mo)[:top];pend=np.zeros(m)
                for j in b:
                    if not filt or mo[j]>0:pend[j]=1/top
        return out
    for lab,names,cy,start,tops in(('SETTORI USA',SEC,2010,dt.date(1998,12,22),(1,2,3,4)),('AZIONI (Dow del 2010)',DOW,2018,dt.date(2009,1,2),(3,5,10))):
        d,M,sp=panel(names,start);rf=rfon(d);b=np.insert(sp[1:]/sp[:-1]-1,0,0);s0=274;cut=next(i for i,x in enumerate(d) if x.year>=cy);G={}
        for k in(1,3,6,9,12):
            for t in tops:
                for fl in(0,1):G[f'mom{k}m top{t}'+(' filtro' if fl else '')]=rot(d,M,rf,k,t,fl)
        A={k:stats(x[s0:cut],b[s0:cut]) for k,x in G.items()};B={k:stats(x[cut:],b[cut:]) for k,x in G.items()};w=[k for k in G if A[k][0]>A[k][1]]
        print(f'== {lab}: scelta {d[s0]}-{cy-1}, esame {cy}-2026; {len(G)} varianti, {len(w)} battono SPY prima, {sum(B[k][0]>B[k][1] for k in w)} anche dopo')
        for k in sorted(G,key=lambda k:-A[k][0])[:3]:print('  ',k,'| scelta',f(A[k]),'| ESAME',f(B[k]))
        eq=np.insert((M[1:]/M[:-1]-1).mean(1),0,0);print('   tutte in parti uguali, ESAME',f(stats(eq[cut:],b[cut:])))
    print('== FONDI FATTORIALI tenuti fermi contro SPY')
    for s in FAC:
        d,M,sp=panel([s],dt.date(2000,1,1));x=M[1:,0]/M[:-1,0]-1;y=sp[1:]/sp[:-1]-1;print('  ',s,d[0],f(stats(x,y)))
main()
