"""Independent physical card edges used to repair sparse and staggered card rows."""
import numpy as np

class RowEdges:
    def __init__(self, frame, y, height):
        self.y=y
        stripe=frame[y+10:min(frame.shape[0]-7,y+height-6)]
        delta=np.abs(np.diff(stripe,axis=1)).mean(axis=2)
        self.persistence=np.r_[0.,(delta>=12).mean(axis=0)]
        self.edge=np.r_[0.,np.minimum(delta,75).mean(axis=0)]*(.25+.75*self.persistence)
        self.top=np.abs(frame[y:y+3].mean(axis=0)-frame[y-3:y].mean(axis=0)).mean(axis=1)
        self.pref=np.r_[0.,np.cumsum(self.top,dtype=float)]
        peak=(self.edge[2:-2]>=self.edge[:-4])&(self.edge[2:-2]>=self.edge[1:-3])&(self.edge[2:-2]>=self.edge[3:-1])&(self.edge[2:-2]>=self.edge[4:])
        self.x=np.flatnonzero(peak)+2
        self.x=self.x[(self.x>=146)&(self.x<=907)&(self.edge[self.x]>=10)&(self.persistence[self.x]>=.56)]

    def support(self,l,r):
        a,b=l+6,r-6
        return float((self.pref[b]-self.pref[a])/(b-a))

    def gap(self,l,r):
        return float((self.pref[r]-self.pref[l])/(r-l)) if r>l else 0.

    def rectangles(self):
        l,r=np.meshgrid(self.x,self.x,indexing="ij")
        valid=(r-l>=69)&(r-l<=84)
        l,r=l[valid],r[valid]
        means=(self.pref[r-6]-self.pref[l+6])/(r-l-12)
        weaker=np.minimum(self.edge[l],self.edge[r])
        both=np.minimum(self.persistence[l],self.persistence[r])
        keep=(means>=12)&(both>=.63)
        l,r,means,weaker,both=l[keep],r[keep],means[keep],weaker[keep],both[keep]
        score=.48*np.minimum(weaker,42)+.19*np.minimum(means,55)+5*both-10
        return [(float(w),int(left),int(right)) for w,left,right in zip(score,l,r) if w>3]

def nonoverlapping(options):
    # Maximize total positive evidence with disjoint boxes. Ignore <=2 px of
    # border disagreement in the selection, then emit each pixel only once.
    rects=sorted(options,key=lambda c:(c[2],c[1]))
    ends=np.array([r for _,_,r in rects],dtype=int)
    best=[(0.,[])]
    for i,(s,l,r) in enumerate(rects):
        k=min(i,int(np.searchsorted(ends,l+2,side="right")))
        val,prior=best[k]
        best.append(max(best[-1],(val+s,prior+[(l,r)]),key=lambda q:q[0]))
    arr=best[-1][1]
    return [(l,min(r,arr[i+1][0])) if i+1<len(arr) else (l,r) for i,(l,r) in enumerate(arr)]

def split_visible_row(a,y_candidates,anchor):
    results=[]
    for y in y_candidates:
        edges=RowEdges(a,y,a.shape[0]-y)
        opts=edges.rectangles()
        chosen=nonoverlapping(opts)
        if not 2<=len(chosen)<=10:continue
        if anchor and max((min(r,anchor[1])-max(l,anchor[0]) for l,r in chosen),default=0)<45:continue
        if max((l-r for (_,r),(l,_) in zip(chosen,chosen[1:])),default=0)<25:continue
        # Internal hole must look alike above/below the row top, unlike card faces.
        gaps=[edges.gap(r+3,l-3) for (_,r),(l,_) in zip(chosen,chosen[1:]) if l-r>=25]
        if not gaps or max(gaps)>11:continue
        # Do not surface a partial hand as a complete count. Evidence for a
        # long card top in any discarded region makes the fallback ambiguous.
        previous=146
        unexplained=False
        top_prefixes=[]
        for yy in range(y-4,y+5):
            d=np.abs(a[yy:yy+3].mean(axis=0)-a[yy-3:yy].mean(axis=0)).mean(axis=1)
            top_prefixes.append(np.r_[0.,np.cumsum(d,dtype=float)])
        tops=np.stack(top_prefixes)
        for l,r in chosen+[(902,902)]:
            end=l-5
            if end-previous>=30:
                x=np.arange(previous,end-29)
                if np.max(tops[:,x+30]-tops[:,x])>570:
                    unexplained=True
                    break
            previous=r+5
        if unexplained:continue
        score=sum(max((v for v,ll,rr in opts if l==ll and abs(r-rr)<=3),default=0) for l,r in chosen)
        results.append((score-.25*abs(y-568),y,chosen))
    return max(results,default=(0,None,[]),key=lambda v:v[0])[1:]

def detached_left(edges,first,second):
    # A detached card has its own two vertical borders, and a real gap before
    # the next card. Never extend a width-matched slot across the gap.
    out=[]
    for s,l,r in edges.rectangles():
        if abs(l-first[0])>38 or r-l<74:continue
        if not (6<=second[0]-r<=22):continue
        if edges.persistence[l]<.8 or edges.persistence[r]<.78:continue
        if edges.gap(r+2,second[0]-2)>max(10,.43*edges.support(l,r)):continue
        if abs(l-first[0])<=4 and abs(r-first[1])<=4:continue
        out.append((s+.05*(r-l),l,r))
    if not out:return None
    _,l,r=max(out)
    return l,r
