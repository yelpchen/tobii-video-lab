import numpy as np
from scipy import stats


def similarity(a,b,points_b):
    x,y=np.asarray(a,float),np.asarray(b,float)
    if not x.sum() or not y.sum():
        return dict(CC=None,NSS=None,SIM=None,KL=None)
    p,q=x/x.sum(),y/y.sum()
    cc=float(np.corrcoef(x.ravel(),y.ravel())[0,1]) if x.std() and y.std() else None
    nss=None
    if len(points_b) and x.std():
        u,v=np.asarray(points_b,int).T
        nss=float(((x-x.mean())/x.std())[v,u].mean())
    return dict(CC=cc,NSS=nss,SIM=float(np.minimum(p,q).sum()),
                KL=float((p*np.log((p+1e-12)/(q+1e-12))).sum()))


def compare(a,b,method):
    x,y=np.array(a,float),np.array(b,float)
    result=dict(method=method,n1=len(x),n2=len(y),p=None,effect=None)
    if min(len(x),len(y))<2:
        return result
    if method=="Wilcoxon":
        d=x-y
        d=d[d!=0]
        if not len(d):
            return dict(result,p=1.,effect=0.)
        ranks=stats.rankdata(abs(d))
        effect=np.sign(d)@ranks/ranks.sum()
        p=stats.wilcoxon(d).pvalue
    elif method=="Mann-Whitney U":
        u,p=stats.mannwhitneyu(x,y)
        effect=2*u/(len(x)*len(y))-1
    else:
        paired=method=="paired t"
        sd=(np.std(x-y,ddof=1) if paired else
            np.sqrt(((len(x)-1)*x.var(ddof=1)+(len(y)-1)*y.var(ddof=1))/(len(x)+len(y)-2)))
        if sd==0:
            return result
        effect=(x.mean()-y.mean())/sd
        p=stats.ttest_rel(x,y).pvalue if paired else stats.ttest_ind(x,y,equal_var=False).pvalue
    return dict(result,p=float(p) if np.isfinite(p) else None,effect=float(effect))


def fdr(rows):
    valid=[r for r in rows if r["p"] is not None]
    if valid:
        for row,q in zip(valid,stats.false_discovery_control([r["p"] for r in valid])):
            row["q_bh"]=float(q)
