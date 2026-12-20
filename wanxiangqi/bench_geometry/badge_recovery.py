"""Optional offline bench correction from visible badges and physical card rails."""
from functools import lru_cache
from pathlib import Path

import numpy as np
from numpy.lib.stride_tricks import sliding_window_view as sw

from .physical_edges import RowEdges, nonoverlapping


@lru_cache(maxsize=1)
def templates():
    return np.load(Path(__file__).with_name('badge_templates.npy'), allow_pickle=False)
def norm(v):
    v=v-v.mean(-1,keepdims=True)
    return v/np.maximum(.001,np.linalg.norm(v,axis=-1,keepdims=True))
def _badge_row(a, prior, old_y, old_secret, secret_template):
    gray=a[515:640].mean(2)
    ys = np.arange(565, 572) if 564 <= old_y <= 571 else np.arange(563, 583)
    # Derive tentative x from persistent vertical edges, not from a guessed grid.
    rows=[]
    d=np.abs(np.diff(a[581:630],axis=1)).mean(2)
    e=np.r_[0,np.minimum(d,65).mean(0)]*(.35+.65*np.r_[0,(d>=11).mean(0)])
    peaks=np.flatnonzero((e[2:-2]>=np.maximum.reduce([e[:-4],e[1:-3],e[3:-1],e[4:]]))&(e[2:-2]>=5))+2
    near=np.unique((peaks[:,None]+np.arange(-4,5)).ravel())
    xs=near[(near>=146)&(near<=875)]
    yy=ys
    p=sw(gray,(12,19))[yy[:,None]-514,xs[None,:]].reshape(-1,228)
    sim=(norm(p)@templates().T).max(1).reshape(len(yy),len(xs))
    for y,s in zip(yy,sim):
        alltop=np.abs(a[y:y+3].mean(0)-a[y-3:y].mean(0)).mean(1)
        t=np.r_[0.,np.cumsum(np.minimum(alltop,60))]
        # A badge alone also matches background highlights. Require a seam and a horizontal card edge.
        peak=e[np.clip(xs[:,None]+np.arange(-3,4),0,1023)].max(1)
        t0=(t[xs+31]-t[xs+5])/26
        z=s+.0018*np.minimum(t0,40)+.0025*np.minimum(peak,28)
        k=np.flatnonzero((s>=.78)&(t0>=6)&(peak>=5.5))
        ls=[]
        for j in sorted(k,key=lambda j:z[j],reverse=True):
            if all(abs(xs[j]-x)>30 for x,_,_ in ls):
                # Badge may center ±2 px differently among stars/disabled cards.
                x=xs[j]; kk=np.arange(x-3,x+4); xt=int(kk[np.argmax(e[kk]-.9*np.abs(kk-x))])
                ls.append((xt,float(s[j]),float(z[j])))
        if ls:
            quality=sum(max(.0,m-.86) for _,_,m in ls)+.035*sum(s>.88 for _,s,_ in ls)
            rows.append((quality-.018*abs(y-567),int(y),sorted(ls),e,t,peaks))
    if not rows:return
    _,y,ls,e,t,peaks=max(rows,key=lambda a:a[0])
    scale=1.
    full=round(79*scale)
    # Look for a stand-alone card to the left whose badge is on the right (secret)
    # or missing (passive). Classify it by art similarity, never by hue alone.
    first=ls[0][0]; detached=[]
    def iso_info(l,r,yy):
        k=(r-l-14)
        top=(t[r-7]-t[l+7])/k
        def pix(x):return (t[x+5]-t[x-5])/10
        return top,max(pix(l-9),pix(r+9))
    # Repair an internal missing badge only when a recurring spacing and a
    # physical separator agree. The starter either side must be real.
    widths=[v[0]-u[0] for u,v in zip(ls,ls[1:]) if round(37*scale)<=v[0]-u[0]<=round(76*scale)]
    if len(widths)>=3:
        pitch=float(np.median(widths))
        if sum(abs(v-pitch)<=4 for v in widths)>=3:
            for (l,_,_),(r,_,_) in zip(ls,ls[1:]):
                if abs((r-l)-2*pitch)>6:continue
                x=round((l+r)/2)
                scan=np.arange(x-5,x+6)
                m=int(scan[np.argmax(e[scan]-.5*abs(scan-x))])
                levels=[(t[v-6]-t[u+6])/max(1,v-u-12) for u,v in [(l,m),(m,r)]]
                foot=np.abs(np.diff(a[622:636,m+8:r-5],axis=1)).mean()
                if e[m]>=10 and min(levels)>=11 and foot>=9:
                    ls.append((m,.85,.85))
    ls.sort()
    if len(ls)==3 and ls[1][1]<.83 and ls[2][0]-ls[0][0]>123 and ls[1][0]-ls[0][0]<58:
        ls.pop(1)
    if len(ls)>1 and ls[-1][1]<.83 and ls[-1][0]+round(74*scale)>910:
        ls.pop()
    first=ls[0][0]
    for l in peaks[(peaks>=max(145,first-full-35))&(peaks<=first-full-5)]:
        for r in peaks[(peaks>=l+full-8)&(peaks<=min(l+full+6,first-7))]:
            top,out=iso_info(l,r,y)
            gap=(t[first-2]-t[r+2])/max(1,first-r-4)
            if min(e[l],e[r])<8.5 or top<12 or gap>max(14,.65*top):continue
            m=secret_template(a,l,r,y,scale)
            roi=a[y+15:y+47,l+9:r-7]
            green=((roi[:,:,1]>roi[:,:,0]+11)&(roi[:,:,1]>roi[:,:,2]+13)).mean()
            if m>=.76 or green>=.28:
                detached.append((.30*min(e[l],e[r])+max(m,green)*10+.1*top,int(l),int(r),m>=.76))
    boxes=[]; secret=False
    if detached:
        _,l,r,secret=max(detached)
        boxes.append((l,r))
    elif old_secret and prior and prior[0][1]<first-3:
        return
    for j,(l,s,z) in enumerate(ls):
        nxt=ls[j+1][0] if j+1<len(ls) else 1000
        if nxt-l<round(27*scale):return
        if nxt-l<=full-5:
            r=nxt
        else:
            opts=[]
            for x in peaks[(peaks>=l+full-9)&(peaks<=min(l+full+8,nxt))]:
                a0=(t[x-3]-t[x-13])/10;b0=(t[x+13]-t[x+3])/10
                if e[x]<5.5:continue
                opts.append((.42*min(e[x],45)+.32*np.clip(a0-b0,-20,40)-.65*abs(x-l-full),int(x)))
            if not opts:
                if nxt-l<=full+5:r=nxt
                else:r=l+full
            else:r=max(opts)[1]
        boxes.append((l,r))
    return y,boxes,secret,scale,ls


def counter_present(a,l,r,y):
    roi=a[y+3:y+19,r-23:r-2]
    red,green,blue=roi.transpose(2,0,1)
    return (np.mean((blue>=65)&(blue-red>=22)&(blue-green>=13))>=.36
            and np.mean(roi.mean(2)>=110)>=.055)

def shifted_pair(a, prior, template):
    """Re-lock a misaligned left secret and its two detached neighbors."""
    if len(prior)!=3:return
    for y in (567,569):
        edge=RowEdges(a,y,640-y)
        options=edge.rectangles()
        for _,l,r in options:
            if abs(l-prior[0][0])<=12 or abs(l-prior[0][0])>55 or template(a,l,r,y,1)<.88:continue
            tail=[(s,L,R) for s,L,R in options if L>=r+26 and min(edge.persistence[L],edge.persistence[R])>=.71]
            boxes=nonoverlapping(tail)
            if len(boxes)!=2 or abs(boxes[1][0]-boxes[0][1])>4:continue
            if min(edge.support(L,R) for L,R in boxes)<17:continue
            return y,[(l,r)]+boxes,True,1.

def left_passive(a, prior, was_secret, proposal, template):
    """An independently detached green passive card is not a left secret."""
    if len(prior)>2 or not proposal:return
    y,new,k,scale,starts=proposal
    if k or y<560 or len(starts)>3:return
    edge=RowEdges(a,y,640-y)
    first=starts[0][0]
    for _,l,r in sorted(edge.rectangles(),reverse=True):
        if not 7<=first-r<=100:continue
        roi=a[y+13:y+53,l+8:r-8]
        red,green,blue=roi.transpose(2,0,1)
        green_fraction=np.mean((green>red+11)&(green>blue+13))
        if green_fraction<.29 or template(a,l,r,y,1)>.55:continue
        if not 5<=edge.edge[l] or edge.support(l,r)<10:continue
        own=(l,r)
        if len(prior)==2 and not was_secret and len(starts)==1:
            a0,b0=prior[-1]
            count_l=starts[0][0]
            if not(35<=a0-count_l<=63 and 74<=b0-a0<=83):continue
            if min(edge.edge[a0],edge.edge[b0])<11 or edge.support(a0,b0)<12:continue
            return y,[own,(count_l,a0),(a0,b0)],False,1.
        if len(prior)==1 and was_secret and len(starts)==2:
            card=prior[0]
            if not 7<=card[0]-r<=21 or abs(card[1]-first)>5 or template(a,*card,y,1)>.55:continue
            if not any(abs(L-card[0])<=3 and abs(R-first)<=3 and s>=15 for s,L,R in edge.rectangles()):continue
            verified=[(L,R) for L,R in new if L>=first-2]
            if len(verified)==2 and abs(verified[0][0]-first)<=2:
                return y,[own,(card[0],verified[0][0])]+verified,False,1.


def enlarged(a, template):
    """Enlarged bench: geometry anchored by an isolated, identified left card."""
    ys=np.arange(522,546)
    top=np.array([np.abs(a[y:y+3].mean(0)-a[y-3:y].mean(0)).mean(1) for y in ys])
    d=np.abs(np.diff(a[560:628],axis=1)).mean(2)
    edge=np.r_[0.,np.minimum(d,65).mean(0)]*(.35+.65*np.r_[0.,(d>=11).mean(0)])
    peaks=np.flatnonzero((edge[2:-2]>=np.maximum.reduce((edge[:-4],edge[1:-3],edge[3:-1],edge[4:])))&(edge[2:-2]>=10))+2
    lefts=peaks[(peaks>=145)&(peaks<=525)]
    if not len(lefts):return None
    pref=np.c_[np.zeros(len(ys)),np.cumsum(np.minimum(top,65),axis=1)]
    def band(t,l,r):return (t[r]-t[l])/(r-l)
    results=[]
    for l in lefts:
        for r in peaks[(peaks>=l+91)&(peaks<=l+111)]:
            for k in np.flatnonzero((pref[:,r-6]-pref[:,l+8])/(r-l-14)>19):
                t=pref[k]; y=int(ys[k]); scale=(r-l)/76.
                if band(t,l+8,r-6)<max(band(t,l-12,l-4),band(t,r+3,r+11))*1.35:continue
                m=template(a,l,r,y,scale)
                if m<.80:continue
                for first in peaks[(peaks>=r+12)&(peaks<=r+25)]:
                    for end in peaks[(peaks>=first+180)&(peaks<=906)]:
                        if band(t,end+3,end+12)>max(10,band(t,end-13,end-4)*.58):continue
                        for n in range(3,9):
                            step=(end-(r-l)-first)/(n-1)
                            if not 51<=step<=105:continue
                            x=np.rint(first+np.arange(n)*step).astype(int)
                            xx=x[1:,None]+np.arange(-4,5)[None,:]
                            j=(edge[xx]-.8*np.abs(xx-x[1:,None])).argmax(1)
                            x[1:]=xx[np.arange(len(j)),j]
                            if np.min(edge[x])<8.5 or np.mean(edge[x])<15:continue
                            stops=np.r_[x[1:],end]
                            tt=(t[stops-5]-t[x+6])/(stops-x-11)
                            if min(tt)<12 or tt.mean()<18:continue
                            score=12*m+.25*min(edge[first],32)+.12*tt.sum()+.22*np.minimum(edge[x],30).sum()
                            results.append((score,y,[(int(l),int(r))]+list(zip(map(int,x),map(int,stops))),True,scale))
    if results:return max(results,key=lambda it:it[0])[1:]


def _visible_footer_row(a, y, first, end_hint, pitch, previous_count, detached):
    """Recover an occluded tail only from observed lower rails, not predicted boxes."""
    def lower_edges(low, high):
        stripe=np.abs(np.diff(a[low:high],axis=1)).mean(2)
        return np.r_[0.,np.minimum(stripe,70).mean(0)],np.r_[0.,(stripe>=10).mean(0)]
    lower, persist=lower_edges(y+44,y+66)
    upper, upper_persist=lower_edges(y+8,y+28)
    ends=np.arange(end_hint-4,end_hint+5)
    end=int(ends[np.argmax(lower[ends]*persist[ends]-.9*np.abs(ends-end_hint))])
    if lower[end]<21 or persist[end]<.79:
        return None
    count=round((end-78-first)/pitch)+1
    if not previous_count+1<=count<=16:
        return None
    if abs((end-78-first)/(count-1)-pitch)>1.:
        return None
    step=(end-78-first)/(count-1)
    starts=[]
    occluded_edges=[]
    for index in range(count):
        nominal=first+index*step
        window=np.arange(round(nominal)-4,round(nominal)+5)
        score=np.minimum(lower[window],46)*persist[window]-1.5*np.abs(window-nominal)
        x=int(window[np.argmax(score)])
        if lower[x]<14 or persist[x]<.60:
            return None
        starts.append(x)
        local=np.arange(x-2,x+3)
        if np.max(upper[local]*upper_persist[local])<10:
            occluded_edges.append(index)
    # This path is for a right-side pop-up: the bottom has multiple strong
    # rails under it while those same rails disappear across upper artwork.
    if len(occluded_edges)<2 or occluded_edges[0]<count-4:
        return None
    gaps=np.diff(starts)
    if np.max(np.abs(gaps-step))>5 or not 73<=end-starts[-1]<=83:
        return None
    first_occluded=starts[occluded_edges[0]-1]
    return y,[detached]+list(zip(starts,starts[1:]+[end])),False,1.,first_occluded


def _dense_detached_passive(a, prior, py, proposal):
    """Recount a compressed row only with a detached passive and observed rails."""
    if not proposal or not (564 <= py <= 573) or (prior and len(prior)<9):
        return None
    y, _, _, _, starts = proposal
    if len(starts)<3:
        return None
    edge=RowEdges(a,y,640-y)
    first=starts[0][0]
    if starts[0][1]<.93:
        return None
    left=[(s,l,r) for s,l,r in edge.rectangles()
          if 8<=first-r<=20 and min(edge.edge[l],edge.edge[r])>=23
          and edge.gap(r+2,first-2)<=14]
    if not left:
        return None
    # Recognize the left detached emblem independently. A shop icon or a
    # normally adjacent first card must not trigger the dense recount.
    from PIL import Image
    from wanxiangqi import bench_skill_atlas
    _,l,r=max(left)
    hit=bench_skill_atlas.identify(Image.fromarray(a[y:640,l:r].astype(np.uint8)))
    if not hit:
        return None
    last=[(s,u,v) for s,u,v in edge.rectangles()
          if u>=first+420 and min(edge.edge[u],edge.edge[v])>=13]
    out=[]
    for _,tail,end in last:
        for n in range(max(10,len(prior)),17):
            pitch=(tail-first)/(n-1)
            if not 35<=pitch<=67:
                continue
            nominal=first+np.arange(n)*pitch
            badge=[max((s for x,s,z in starts if abs(x-v)<=5),default=0.) for v in nominal]
            if sum(s>=.78 for s in badge)<4:
                continue
            if any(s>=.94 and min(abs(v-x) for v in nominal)>6 for x,s,z in starts):
                continue
            xs=[first]; missing=0
            for k,x in enumerate(nominal[1:-1],1):
                possible=np.arange(round(x)-4,round(x)+5)
                u=int(possible[np.argmax(np.minimum(42,edge.edge[possible])-2.1*np.abs(possible-x))])
                if edge.edge[u]<8 and badge[k]<.78:
                    missing+=1
                xs.append(u)
            xs.append(tail)
            stops=xs[1:]+[end]
            if missing>1 or min(edge.support(u,v) for u,v in zip(xs,stops))<10:
                continue
            if min(edge.edge[xs[0]],edge.edge[xs[-1]])<13:
                continue
            score=3*sum(s>=.78 for s in badge)+sum(min(edge.edge[x],30) for x in xs)/11-3*missing
            out.append((score,[(l,r)]+list(zip(xs,stops))))
    if not out:
        # A long, well-supported visible prefix contradicts a too-wide
        # prior fit. When the overlay hides the far end, refuse to guess it.
        if (len(prior)>=9 and abs(prior[0][1]-prior[1][0])<=3
                and max(v-u for (_,u),(v,_) in zip(prior,prior[1:]))<=8):
            step=starts[1][0]-first
            if 40<=step<=65 and starts[1][1]>=.93:
                prefix=first+step*np.arange(7)
                peaks=[max(edge.edge[x-4:x+5]) for x in prefix]
                estimate=round((prior[-1][1]-78-first)/step)+2
                if min(peaks)>=12 and estimate>=len(prior)+2:
                    visible=_visible_footer_row(a,y,first,prior[-1][1],step,len(prior),(l,r))
                    return visible if visible else (y,[],False,1.)
        return None
    out.sort(reverse=True)
    if len(out)>1 and len(out[0][1])!=len(out[1][1]) and out[0][0]-out[1][0]<3:
        return None
    return y,out[0][1],False,1.

def recover_badge_layout(a, old, py, secret, secret_template):
    """Propose a replacement only if distinct visual evidence contradicts the prior."""
    if len(old)==1 and not secret:
        l,r=old[0]
        m=max(secret_template(a,l,r,y,1) for y in range(565,572)) if 72<=r-l<=83 else 0
        # A lone secret uses the upper-right counter; ordinary rank badges are left.
        if not secret and len(old)==1 and m>=.70 and counter_present(a,l,r,568):
            return py,old,True,1
    if len(old)==2 and not secret:
        large=enlarged(a,secret_template)
        if large and len(large[1])>=5:return large
    if secret and len(old)==3:
        shifted=shifted_pair(a,old,secret_template)
        if shifted:return shifted
    p=_badge_row(a,old,py,secret,secret_template)
    dense=_dense_detached_passive(a,old,py,p)
    if dense:return dense
    fixed=left_passive(a,old,secret,p,secret_template)
    if fixed:return fixed
    if not p:return
    y,new,k,scale,ls=p
    ds=np.abs(np.diff(a[y+13:630],axis=1)).mean(2)
    e=np.r_[0,np.minimum(ds,65).mean(0)]*(.35+.65*np.r_[0,(ds>=11).mean(0)])
    top=np.abs(a[y:y+3].mean(0)-a[y-3:y].mean(0)).mean(1)
    def stats(l,r):
        return np.minimum(top[l+6:r-5],60).mean(),e[l],e[r]
    def same(l,r,L,R):return min(r,R)-max(l,L)>=.67*(r-l)
    def adequate(l,r):
        t,u,v=stats(l,r)
        return t>=9 and min(u,v)>=7 and 32<=r-l<=86
    def badge(l):
        return max((s for x,s,_ in ls if abs(l-x)<=7),default=0)
    # Preserve a prior card with its own observed rails if the badge is occluded.
    n=list(new)
    for l,r in old:
        if any(same(l,r,L,R) for L,R in n):continue
        if any(min(r,R)-max(l,L)>9 for L,R in n):
            hits=[(L,R) for L,R in n if min(r,R)-max(l,L)>9]
            if len(hits)==1:
                L,R=hits[0]
                if l>L+30 and r-R>=24 and adequate(l,r) and e[l]>13:n[n.index((L,R))]=(L,l);n.append((l,r))
            continue
        if adequate(l,r) and (abs(l-n[-1][1])<=9 or abs(r-n[0][0])<=9 or (e[l]>=14 and e[r]>=14)):
            n.append((l,r))
    n.sort()
    # Verify the panel has plausible independent starts. Only switch when
    # the old result and the new branches materially disagree.
    if len(n)>18 or any(r>l+2 for (_,r),(l,_) in zip(n,n[1:])):return
    n=[(l,min(r,n[j+1][0]) if j+1<len(n) else r) for j,(l,r) in enumerate(n)]
    if not old:
        if len(ls)>=9 and np.mean([s for _,s,_ in ls])>=.89 and min(e[n[0][0]],e[n[-1][1]])>=8.5:return y,n,k,scale
        return
    if k != secret:
        if k and len(n)==len(old) and sum(s>=.87 for _,s,_ in ls)>=len(n)-2:return y,n,k,scale
        return
    if len(n)>=7 and abs(len(n)-len(old))==1 and support_strong(ls,n,k,e) and sum(min(abs(L-l) for l,r in old)>9 for L,R in n)>=3:
        return y,n,k,scale
    if abs(y-py)>=15 and len(n)>=6 and len(n)==len(old) and len(ls)>=6:return y,n,k,scale
    old_covered=sum(any(same(l,r,L,R) for L,R in n) for l,r in old)
    support=len(ls)/max(1,len(n)-int(k))
    if len(n)>len(old) and support>=.74:
        added=[(l,r) for l,r in n if not any(same(l,r,L,R) for L,R in old)]
        if added and old_covered>=len(old)-1 and all(adequate(l,r) and (badge(l)>=.90 or (badge(l)>=.80 and abs(l-old[-1][1])<=5)) for l,r in added):
            return y,n,k,scale
    if len(n)<len(old) and support>=.88:
        removed=[(l,r) for l,r in old if not any(same(l,r,L,R) for L,R in n)]
        # Visually blank slot: no title texture and no repeated upper badge.
        def blank(l,r):
            left=min(l+int((r-l)*.18),r-2);right=max(left+1,r-8)
            foot=np.abs(np.diff(a[624:636,left:right],axis=1)).mean() if right-left>=2 else 99
            return foot<5.8 or (foot<9.5 and stats(l,r)[0]<9.5)
        if removed and any(blank(l,r) for l,r in removed) and all((badge(l)>=.80 or (stats(l,r)[0]>=15 and min(stats(l,r)[1:])>=14)) for l,r in n if not(k and l==n[0][0])):
            return y,n,k,scale

def support_strong(ls,n,k,e):
    return len(ls)>=len(n)-int(k) and np.median([s for _,s,_ in ls])>=.93 and min(e[n[0][0]],e[n[-1][1]])>=13
