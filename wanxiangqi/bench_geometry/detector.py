"""Offline visible-card bounds for Wangxiangqi; no game input or OCR."""
from dataclasses import dataclass, asdict
import numpy as np
from PIL import Image
from functools import lru_cache
from pathlib import Path
from .physical_edges import RowEdges, detached_left, split_visible_row
from .row_recovery import BenchEvidence
from .badge_recovery import recover_badge_layout

W,H=1024,640
ROI_FIRST_ROW = 500  # above enlarged layouts, badges, and raised-card checks
NORMAL_FULL_WIDTH=77.5
SECRET_FULL_WIDTH=75.5
@dataclass(frozen=True)
class Card:
    kind: str
    bbox: tuple
    title_bbox: tuple
    visible_only: bool
    confidence: float
    visible_width_px: int
    full_width_px: int
    display_ratio: float
    width_reference: str

def blur(a,k=5):
    return np.convolve(a,np.ones(k)/k,'same')

def _viewport_bounds(im, viewport):
    if viewport is None:
        w,h=im.size
        if not 1.53 <= w/h <= 1.65:
            raise ValueError("不是约 1.60:1 的游戏截图；桌面截图请显式指定 --viewport x,y,w,h")
        viewport=(0,0,w,h)
    x,y,w,h=map(int,viewport)
    if min(x,y)<0 or x+w>im.width or y+h>im.height or min(w,h)<64:
        raise ValueError("viewport 超出原图")
    return x, y, w, h


def canon(im, viewport):
    x, y, w, h = _viewport_bounds(im, viewport)
    rgb = im.convert("RGB").crop((x, y, x+w, y+h))
    return np.asarray(rgb.resize((W, H), Image.Resampling.BILINEAR), np.float32), (x, y, w, h)


def _canon_bench_roi(im, viewport):
    x, y, width, height = _viewport_bounds(im, viewport)
    if im.mode != "RGB":
        im = im.convert("RGB")
    top = ROI_FIRST_ROW
    y0 = top * height / H
    # Bilinear needs source rows outside the nominal output interval.
    source_top = max(0, int(y0 - max(1., height / H) - 3))
    src = im.crop((x, y + source_top, x + width, y + height))
    filt = Image.Resampling.BILINEAR
    if width != W:
        src = src.resize((W, height - source_top), filt)
    sub = src.resize((W, H - top), filt,
                     box=(0, y0 - source_top, W, height - source_top))
    # Keep canonical row numbers for every downstream geometry check.
    out = np.zeros((H, W, 3), dtype=np.float32)
    out[top:] = np.asarray(sub, np.float32)
    return out, (x, y, width, height)


def layout(n,skill):
    """Geometric prior only. All boxes must still pass visual evidence."""
    z=n+int(skill)
    if not z:return []
    full=NORMAL_FULL_WIDTH; secret=SECRET_FULL_WIDTH; gap=16.5
    if skill and not n:return [(512.25-secret/2,512.25+secret/2)]
    pad=secret+gap if skill else 0
    if z>=10:
        width=745 if skill else 716.5
        x=153.5 if skill else 183.5
        step=(width-pad-full)/max(1,n-1)
    else:
        step=74
        width=pad+full+(n-1)*step
        x=(512.25 if skill else 526.5)-width/2
    a=x+pad
    return ([(x,x+secret)] if skill else [])+[(a+i*step,a+i*step+(full if i==n-1 else step)) for i in range(n)]

def _features(a,y,h,clipped_dx=None):
    t=np.abs(a[y+1:y+6].mean(0)-a[y-5:y].mean(0)).mean(1)
    top=blur(t,7)
    if clipped_dx is None:
        d=np.abs(np.diff(a[y+7:min(H,y+h-4)],axis=1)).mean(2)
        d=np.minimum(d,65)
    else:
        d=clipped_dx[y+7-568:min(H,y+h-4)-568]
    # A real edge persists over the card, not just at one pixel or one icon.
    v=np.r_[0,np.mean(d,axis=0)]
    return top,v

def _nearest_peak(v,x,radius):
    x=int(round(x)); l=max(1,x-radius); r=min(len(v)-1,x+radius+1)
    if l>=r:return x
    return max(range(l,r),key=lambda p: float(v[p])-.45*abs(p-x))

def _icon(a,x0,x1,y):
    g=a[y+5:y+42,x0+7:x1-8].mean(2)
    g=np.asarray(Image.fromarray(g).resize((24,18)),np.float32).ravel().copy()
    g-=g.mean()
    return g/(np.linalg.norm(g)+1e-6)

@lru_cache(maxsize=1)
def _templates():
    return np.load(Path(__file__).with_name('secret_templates.npy'),allow_pickle=False)

def _secret(a,x0,x1,y,h):
    region=a[y+9:y+h-8,x0+6:x1-7]
    if not region.size:return 0.,0.
    r,g,b=region.transpose(2,0,1)
    purple=np.mean((b>68)&(b-g>13)&(r-g>6))
    match=float((_templates()@_icon(a,x0,x1,y)).max())
    return float(purple),match

def refine_bounds(a, yy, height, bounds, features, skill, normal_n):
    # Score persistent vertical edges within the artwork, excluding badges and footer.
    start=min(yy+13,H-25); end=min(H-6,yy+height-9)
    diff=np.abs(np.diff(a[start:end],axis=1)).mean(axis=2)
    strength=np.r_[0.,np.mean(np.minimum(diff,70),axis=0)]
    persistence=np.r_[0.,np.mean(diff>=13,axis=0)]
    edge=strength*(.25+.75*persistence)
    top_rows={}
    for y in range(max(554,yy-15),min(586,yy+12)+1):
        raw=np.abs(a[y:y+3].mean(0)-a[y-3:y].mean(0)).mean(1)
        top_rows[y]=np.median([float(np.mean(np.minimum(raw[l+6:r-6],50)+.02*raw[l+6:r-6])) for l,r in bounds])
    top=max(top_rows,key=lambda y:top_rows[y]-.11*abs(y-yy))
    # For a sparse hand, cards may occupy isolated positions with gutters. Pair
    # both observed vertical edges instead of setting right = next card's left.
    options=[]
    for i,((l,r),f) in enumerate(zip(bounds,features)):
        is_secret=skill and i==0
        prior_l=int(f[3]); prior_r=int(f[4]) if i==len(bounds)-1 or is_secret else int(features[i+1][3])
        if normal_n<=5:
            width=79
            pairs=[]
            for u in range(max(136,l-32),l+23):
                if edge[u]<8 or edge[u]<max(edge[u-1:u+2]): continue
                for w0 in range(72,86):
                    v=u+w0
                    if v>=918 or edge[v]<8 or edge[v]<max(edge[v-1:v+2]):continue
                    # Avoid snapping into adjacent art or an isolated bright icon.
                    e=min(edge[u],edge[v])+0.28*(edge[u]+edge[v])
                    fit=e-.23*abs((u+v)-(l+r))-.60*abs(w0-width)
                    pairs.append((float(fit),u,v))
            pairs.sort(reverse=True)
            options.append(pairs[:18]+[(-10.,prior_l,prior_r)])
        else:
            options.append([(0.,prior_l,prior_r)])
    paths=[(0.,[])]
    for i,choices in enumerate(options):
        states=[]
        for prev,selected in paths:
            for score,l,r in choices:
                if r<=l+8 or (selected and l<selected[-1][1]-1):continue
                if selected and l<selected[-1][1]:l=selected[-1][1]
                states.append((prev+score,selected+[(l,r)]))
        paths=sorted(states,key=lambda x:x[0],reverse=True)[:32]
        if not paths:
            return top,H,[(int(f[3]),int(features[i+1][3]) if i+1<len(features) and not(skill and i==0) else int(f[4])) for i,f in enumerate(features)]
    # Window-flush bottom is the last visible pixel row, not a guessed hidden edge.
    return top,H,paths[0][1]

@lru_cache(maxsize=1)
def _badge_masks():
    yy,xx=np.mgrid[-7:8,-7:8]
    rr=xx**2+yy**2
    inner=rr<=18
    outer=(rr>=30)&(rr<=47)
    dy,dx=np.mgrid[-1:2,-1:2]
    return (yy[inner],xx[inner],yy[outer],xx[outer],dy.ravel(),dx.ravel())


def _badge_signal(gray,y,bounds,skill):
    xs=np.array([l+11 for l,r in bounds[int(skill):]],dtype=np.intp)
    if not len(xs):return 0.
    yi,xi,yo,xo,dy,dx=_badge_masks()
    x=xs[:,None,None]+dx[None,:,None]
    row=y+11+dy[None,:,None]
    inner=gray[row+yi,x+xi]
    outer=gray[row+yo,x+xo]
    rank=.81*(inner.shape[-1]-1)
    lo=int(rank)
    hi=min(lo+1,inner.shape[-1]-1)
    p=np.partition(inner,(lo,hi),axis=-1)
    light=p[...,lo].astype(np.float64)+(rank-lo)*(p[...,hi].astype(np.float64)-p[...,lo])
    darkness=np.median(outer,axis=-1)
    score=np.max(light-darkness-4*(np.abs(dy)+np.abs(dx))[None,:],axis=1)
    return float(np.clip(score,0,130).mean())


@lru_cache(maxsize=1)
def _grid():
    # Geometry is immutable across frames. A region used by several candidate
    # layouts gets measured once per scanline.
    variants=[]
    for skill in (False,True):
        for n in range(19):
            raw=layout(n,skill)
            if not raw:continue
            offsets=(-4,0,4,24,29,34,-29) if skill and n in (1,2) else (-4,0,4)
            for dx in offsets:
                variants.append((n,skill,dx,[(round(l+dx),round(r+dx)) for l,r in raw]))
    pairs=sorted({x for _,_,_,row in variants for x in row})
    index={x:j for j,x in enumerate(pairs)}
    shape=(len(variants),max(len(row) for _,_,_,row in variants))
    valid=np.zeros(shape,dtype=bool)
    ids=np.zeros(shape,dtype=np.intp)
    for i,(_,_,_,row) in enumerate(variants):
        valid[i,:len(row)]=True
        ids[i,:len(row)]=[index[x] for x in row]
    l,r=np.array(pairs).T
    length=r-l-8
    t=l[:,None]+4+np.arange(int(length.max()))[None,:]
    gather=np.where(t<r[:,None]-4,t,W)
    return variants,l,r,gather,length,ids,valid


def _prefix(x):
    return np.r_[0.,np.cumsum(x,dtype=np.float64)]


@lru_cache(maxsize=6)
def _cubic_weights(src,dst):
    # Build Pillow's actual one-axis float resampling coefficients once.
    eye=np.eye(src,dtype=np.float32)
    return np.stack([np.asarray(Image.fromarray(e[None,:]).resize(
        (dst,1),Image.Resampling.BICUBIC),dtype=np.float32)[0] for e in eye],axis=1)


def _row_secrets(image,y,height,boxes):
    by_width={}
    for l,r in boxes:by_width.setdefault(r-l,[]).append(l)
    result={}
    wy=_cubic_weights(37,18)
    gray=image[y+5:y+42].mean(axis=2)
    for width,starts in by_width.items():
        xs=np.array(sorted(starts),dtype=np.intp)
        span=width-15
        tiles=np.take(gray,xs[:,None]+np.arange(7,width-8)[None,:],axis=1).transpose(1,0,2)
        wx=_cubic_weights(span,24)
        g=(wy@tiles@wx.T).reshape(len(xs),-1)
        g-=g.mean(axis=1)[:,None]
        g/=np.linalg.norm(g,axis=1)[:,None]+1e-6
        icons=(g@_templates().T).max(axis=1)
        region=np.take(image[y+9:y+height-8],xs[:,None]+np.arange(6,width-7)[None,:],axis=1)
        r,q,b=region.transpose(3,0,1,2)
        purple=((b>68)&(b-q>13)&(r-q>6)).mean(axis=(0,2))
        result.update({(int(x),int(x)+width):(float(c),float(t)) for x,c,t in zip(xs,purple,icons)})
    return result


def _score_row(image, y, height, top, v, texture):
    variants,l,r,ix,width,ids,valid=_grid()
    px=np.arange(W)[:,None]+np.arange(-4,5)[None,:]
    in_range=(px>=1)&(px<W-1)
    indices=px.clip(0,W-1)
    candidates=np.where(in_range,v[indices]-.45*np.abs(px-np.arange(W)[:,None]),-np.inf)
    snap=np.take_along_axis(indices,np.argmax(candidates,axis=1)[:,None],axis=1).ravel()
    p,q=snap[l],snap[r]
    top_sum=_prefix(top)
    top_value=(top_sum[r-3]-top_sum[l+4])/(r-l-7)
    side=np.maximum(v[p],v[q])
    # Compute the same median over the same range as the original path.
    values=np.sort(np.r_[texture,np.inf][ix],axis=1)
    ii=np.arange(len(l))
    tex=(values[ii,(width-1)//2]+values[ii,width//2])*.5
    tf, vf, af=top_value[ids],side[ids],tex[ids]
    hit=(tf>=6)&(vf>=5.7)&(af>=12)
    full=np.all(hit|~valid,axis=1)
    strong=(tf>=9)&(vf>=8)&(af>=15)&valid
    n0=np.array([elt[0] for elt in variants]); s0=np.array([elt[1] for elt in variants])
    accepted=full|((~s0)&(n0<=3)&(strong.sum(axis=1)==1))
    near=_prefix(v)
    xv=np.arange(W)
    l0=(xv-12).clip(0,W); l1=(xv-6).clip(0,W)
    r0=(xv+6).clip(0,W); r1=(xv+12).clip(0,W)
    bg=(near[l1]-near[l0]+near[r1]-near[r0])/np.maximum(1,l1-l0+r1-r0)
    prom=np.clip(v-bg,-10,30)
    todo=np.flatnonzero(accepted)
    secret_boxes={variants[j][3][0] for j in todo if variants[j][1]}
    cached_secret=_row_secrets(image,y,height,secret_boxes) if secret_boxes else {}
    out=[]
    for j in todo:
        n,skill,dx,bounds=variants[j]
        mask=valid[j] if full[j] else strong[j]
        card_ids=ids[j][mask]
        if not full[j]:bounds=[b for b,keep in zip(bounds,mask) if keep]
        num=len(card_ids)-int(skill)
        first,last=card_ids[0],card_ids[-1]
        left,right=int(l[first]),int(r[last])
        outer=float((v[p[first]]+v[q[last]])/2)
        a,b=max(135,left-40),left-6
        c,d=right+6,min(920,right+40)
        outside=(top_sum[b]-top_sum[a]+top_sum[d]-top_sum[c])/(b-a+d-c)
        topinside=float(np.minimum(top_value[card_ids],34).mean())
        sides=float(np.minimum(side[card_ids],27).mean())
        score=.57*topinside+.79*sides+.37*min(outer,30)-.33*outside-6*(n-num)
        if skill:
            k=(left,int(r[first]))
            purple,icon=cached_secret[k]
            gap=0. if n==0 else float((top_sum[bounds[1][0]-2]-top_sum[k[1]+3])/(bounds[1][0]-2-k[1]-3))
            first_top=top_value[first]
            if icon<.40 and purple<.21:continue
            if abs(dx)>4 and (icon<.70 or gap>max(8.,.65*first_top)):continue
            if n and gap>max(9.,.88*first_top) and icon<.67:continue
            score+=min(purple,.5)*5+max(0,icon-.35)*16-(0 if not n else .09*gap)
        if n+int(skill)>=10:
            core=card_ids[(2 if skill else 1):]
            if len(core):score+=.20*float(prom[p[core]].mean())
        features=list(zip(top_value[card_ids],side[card_ids],tex[card_ids],p[card_ids],q[card_ids]))
        out.append((score,num,skill,y,height,features,bounds))
    return out


def _width_reference(observed,canonical,viewport_width,source):
    # Floors and partial edge detections must not be used as the full-width reference.
    expected=max(1,round(canonical*viewport_width/W))
    if .88*expected<=observed<=1.12*expected:
        return observed,source
    return expected,"calibrated_"+source


def _card_widths(boxes,skill,viewport_width,layout_scale=1.):
    widths=[x1-x0 for x0,_,x1,_ in boxes]
    ordinary=widths[int(skill):]
    normal_ref=_width_reference(ordinary[-1],NORMAL_FULL_WIDTH*layout_scale,viewport_width,"rightmost_normal") if ordinary else None
    secret_ref=_width_reference(widths[0],SECRET_FULL_WIDTH*layout_scale,viewport_width,"secret_card") if skill else None
    result=[]
    for i,w in enumerate(widths):
        full,source=secret_ref if skill and i==0 else normal_ref
        result.append((w,full,round(w/full,6),source))
    return result


def _publish(refined, yy, bottom, skill, n, vp, features=None, *, layout_scale=1., **meta):
    x,y,w,h=vp
    def px(box):
        x0,y0,x1,y1=box
        return (x+round(x0*w/W),y+round(y0*h/H),x+round(x1*w/W),y+round(y1*h/H))
    boxes=[px((p,yy,r,bottom)) for p,r in refined]
    widths=_card_widths(boxes,skill,w,layout_scale)
    cards=[]
    for i,(p,r) in enumerate(refined):
        secret=skill and i==0
        title=bottom-round(3*layout_scale)
        visible_only=not secret and i<len(refined)-1 and r-p<74
        if features:
            t,vv,tt,_,_=features[i]
            confidence=round(float(min(1,(t+vv+tt/3)/51)),3)
        else:
            confidence=.78
        cards.append(asdict(Card("secret" if secret else "normal",boxes[i],
                     px((p+2,title-round(14*layout_scale),max(p+3,r-2),title)),visible_only,confidence,*widths[i])))
    return dict(state="confirmed",normal_count=n,has_secret=skill,cards=cards,**meta)


def _split_fallback(a,anchor,vp):
    y,boxes=split_visible_row(a,(565,567,568,569,571,574),anchor)
    if not boxes:return None
    p,r=boxes[0]
    gap=boxes[1][0]-r
    secret=False
    if gap>=5:
        purple,icon=_secret(a,p,r,y,H-y)
        secret=icon>=.77
    return _publish(boxes,y,H,secret,len(boxes)-int(secret),vp,evidence="independent_card_edges")


def _confirm_isolated(edge,box):
    p,r=box
    left=edge.edge[max(146,p-4):p+5].max()
    right=edge.edge[r-4:min(907,r+4)+1].max()
    return min(left,right)>=7 and edge.support(p,r)>=11


def _missing_secret(a,edge,first):
    candidates=[]
    for strength,l,r in edge.rectangles():
        gap=first[0]-r
        if not 5<=gap<=22 or not 73<=r-l<=84:continue
        if min(edge.persistence[l],edge.persistence[r])<.78:continue
        chroma,icon=_secret(a,l,r,edge.y,H-edge.y)
        if icon>=.76 and edge.gap(r+2,first[0]-2)<=max(10.,.50*edge.support(l,r)):
            candidates.append((icon+.003*strength,l,r))
    if not candidates:return None
    _,l,r=max(candidates)
    return l,r


def _detached_tail(a,edge,boxes):
    # The actual first card is detached. Refit pitch using only the rest of
    # the row instead of the old total width (which included the detached gap).
    n=len(boxes)
    if n<10:return boxes
    left,right=boxes[1][0],boxes[-1][0]
    gray=a.mean(axis=2)
    picks=[]
    for k in range(max(8,n-2),min(18,n+2)+1):
        pitch=(right-left)/(k-2)
        if not 34<=pitch<=77:continue
        xs=np.rint(np.linspace(left,right,k-1)).astype(int)
        bb=list(zip(xs,np.r_[xs[1:],boxes[-1][1]]))
        stripe=np.stack([edge.edge[xs[1:-1]+dx] for dx in range(-3,4)])
        ss=float(stripe.max(axis=0).mean())
        glyph=_badge_signal(gray,edge.y,bb,False)
        picks.append((glyph+.4*ss,k,glyph,ss,xs,stripe))
    if not any(k==n for _,k,*_ in picks):return boxes
    score,k,glyph,ss,xs,stripe=max(picks,key=lambda z:z[0])
    baseline=next(z for z in picks if z[1]==n)
    if k==n or glyph<70 or glyph-baseline[2]<20 or ss<max(12,1.4*baseline[3]):return boxes
    xs[1:-1]+=np.argmax(stripe,axis=0)-3
    return [boxes[0]]+list(zip(map(int,xs),[*map(int,xs[1:]),boxes[-1][1]]))


def _legacy_detect(a,vp,board_confirmed):
    possible=[]
    row_signals=[]
    clipped_dx=np.minimum(np.abs(np.diff(a[568:],axis=1)).mean(2),65)
    for yy in (561,565,568,571,574,577,581):
        height=min(72,H-yy)
        top,v=_features(a,yy,height,clipped_dx)
        row_signals.append((np.quantile(top[180:875],.95),np.quantile(v[180:875],.95)))
        texture_by_x=np.std(a[yy+10:yy+height-7],axis=0).mean(axis=1)
        possible.extend(_score_row(a, yy, height, top, v, texture_by_x))
    if not possible:
        recovery=_split_fallback(a,None,vp)
        if recovery:return recovery
        if board_confirmed and max(v for t,v in row_signals)<=6.0 and max(t for t,v in row_signals)<=24.:
            return dict(state="empty",normal_count=0,has_secret=False,cards=[],reason="已确认是己方棋盘，卡行无可见卡缝")
        return dict(state="unconfirmed",normal_count=None,has_secret=None,cards=[],reason="未找到可靠卡框；不把未确认帧算成零张")
    best=max(possible,key=lambda z:z[0])
    score,n,skill,yy,height,ff,bounds=best
    alternate=max((z[0] for z in possible if z[1:3]!=best[1:3]),default=-100.)
    margin=score-alternate
    evidence="edges"
    # Only arbitrate otherwise ambiguous dense layouts, never introduce a layout
    # rejected by the per-card occupancy evidence. Round, bright rating pips
    # should recur at the upper left of actual cards, not inside random artwork.
    if margin<.75 and n>=8:
        configs={}
        gray=a.mean(axis=2)
        for candidate in possible:
            q,m,k,cy,_,_,bb=candidate
            if m<8 or q<score-2.5:continue
            badge=_badge_signal(gray,cy,bb,k)
            rank=q+.14*badge
            if (m,k) not in configs or rank>configs[m,k][0]:
                configs[m,k]=(rank,badge,candidate)
        sorted_configs=sorted(configs.values(),key=lambda z:z[0],reverse=True)
        if len(sorted_configs)>=2:
            rank,badge,candidate=sorted_configs[0]
            rank2,badge2,_=sorted_configs[1]
            if badge>=64 and badge-badge2>=9 and rank-rank2>=1.25:
                score,n,skill,yy,height,ff,bounds=candidate
                margin=rank-rank2
                evidence="edges+card_badges"
    if score<14 or margin<.75:
        if n<=8:
            recovery=_split_fallback(a,None,vp)
            if recovery:return recovery
        return dict(state="unconfirmed",normal_count=None,has_secret=None,cards=[],reason="卡行或布局证据不足",score=round(float(score),2),margin=round(float(margin),2))
    yy,bottom, refined=refine_bounds(a,yy,height,bounds,ff,skill,n)
    edge=RowEdges(a,yy,H-yy)
    if len(refined)==1:
        recovery=_split_fallback(a,refined[0],vp)
        if recovery:return recovery
        if not _confirm_isolated(edge,refined[0]):
            return dict(state="unconfirmed",normal_count=None,has_secret=None,cards=[],reason="单张候选没有两侧连续卡边")
    if not skill and len(refined)>=1:
        secret=_missing_secret(a,edge,refined[0])
        if secret:
            refined=[secret]+refined
            ff=[ff[0]]+ff
            skill=True
            evidence+="+left_secret"
        elif 2<=len(refined)<=12:
            revised=detached_left(edge,refined[0],refined[1])
            if revised:
                refined=[revised]+refined[1:]
                retuned=_detached_tail(a,edge,refined)
                if len(retuned)!=n:
                    n=len(retuned)
                    refined=retuned
                    ff=None
                evidence+="+detached_left"
    return _publish(refined,yy,bottom,skill,n,vp,ff,evidence=evidence,score=round(float(score),2),margin=round(float(margin),2))


def _left_icon(a,l,r,y):
    if not 69<=r-l<=85:
        return 0.
    return max(_secret(a,l,r,yy,H-yy)[1] for yy in range(y-2,y+3))


def _raised_card_possible(a,y,boxes):
    # A tall card preview or card being moved can leave a convincing partial
    # bench. Check paired vertical edges above the row, only outside the row.
    band=np.abs(np.diff(a[y-54:y-4],axis=1)).mean(2)
    e=np.r_[0.,np.minimum(band,65).mean(0)]
    p=np.r_[0.,(band>=14).mean(0)]
    ends=np.flatnonzero((p>.55)&(e>19))
    occupied=np.zeros(W,dtype=bool)
    for l,r in boxes:occupied[l+6:r-6]=True
    for l in ends:
        if l<145 or l>830 or occupied[l]:
            continue
        for r in ends[(ends>=l+69)&(ends<=l+108)]:
            if occupied[r] or occupied[l:r].mean()>.10:
                continue
            below=np.abs(a[y+12:y+42,l]-a[y+12:y+42,l-1]).mean(axis=1)
            if (below>=13).mean()>=.64:
                return True
    return False


def _recovered_row(a):
    best=None
    for y in (565,568,571):
        edge=BenchEvidence(a,y)
        row=edge.recover()
        if row is None:
            continue
        boxes=list(row.boxes)
        # The leftmost secret may have been absorbed into the first regular
        # slot. Only replace that slot when the isolated template and physical
        # gap both agree.
        if len(boxes)>1:
            next_left=boxes[1][0]
            candidates=[]
            for _,l,r in RowEdges(a,y,H-y).rectangles():
                if 8<=next_left-r<=23 and 69<=r-l<=85 and l<=boxes[0][0]+5:
                    icon=_left_icon(a,l,r,y)
                    # A detached passive card stays an ordinary card in the
                    # legacy schema. Its own strong edges can also fix the box.
                    physical=min(edge.strength[l],edge.strength[r])
                    if icon>=.84 or (physical>=16 and edge.tile(l,r)[2]>=16 and
                                     edge.top(r+2,next_left-2)<min(22,.6*edge.tile(l,r)[0])):
                        candidates.append((icon+.009*physical,l,r))
            if candidates:
                _,l,r=max(candidates)
                boxes[0]=(l,r)
        l,r=boxes[0]
        icon=_left_icon(a,l,r,y)
        secret=(icon>=.86 if len(boxes)==1 else icon>=.82 and boxes[1][0]-r>=6)
        if len(boxes)==1 and not secret and edge.tile(l,r)[0]<23:
            continue
        # Select the actual top line after measuring candidates independently
        # at three nearby heights.
        top=max(range(y-3,y+4),key=lambda yy:
            float(np.mean([np.minimum(75,np.abs(a[yy:yy+3,l+7:r-7].mean(0)-
                a[yy-3:yy,l+7:r-7].mean(0)).mean(1)).mean() for l,r in boxes]))-.13*abs(yy-568))
        candidate=(row.coverage+20*secret-1.6*abs(y-568),top,boxes,secret,row.unresolved)
        if best is None or candidate[0]>best[0]:
            best=candidate
    if best is None:
        return None
    _,y,boxes,secret,unresolved=best
    return y,boxes,secret,unresolved or _raised_card_possible(a,y,boxes)


def _canon_boxes(result,vp):
    x,_,w,_=vp
    return [(round((c["bbox"][0]-x)*W/w),round((c["bbox"][2]-x)*W/w)) for c in result["cards"]]


def _enlarged_secret_row(a,prior,vp):
    # The enlarged layout has a common top much higher than the default
    # bench and larger full-width cards. Require both ordinary cards already
    # visible and a positively identified separate secret before replacing.
    if len(prior)!=2 or prior[0][1]-prior[0][0]<81:
        return None
    p,q=prior[0][0],prior[1][0]
    top_candidates=np.arange(518,545)
    sketch=a[515:548,p+12:p+63].mean(axis=(1,2))
    steps=np.abs(np.convolve(sketch,[-1,-1,-1,1,1,1],mode="valid"))
    yy=int(top_candidates[np.argmax(steps[:len(top_candidates)])])
    if steps.max()<45:
        return None
    d=np.abs(np.diff(a[yy+14:yy+83],axis=1)).mean(2)
    v=np.r_[0.,np.minimum(d,65).mean(0)]*(.32+.68*np.r_[0.,(d>=11).mean(0)])
    starts=np.flatnonzero((v[2:-2]>=v[1:-3])&(v[2:-2]>=v[3:-1])&(v[2:-2]>=v[:-4])&(v[2:-2]>=v[4:]))+2
    def close(x,tol,floor):
        return [int(k) for k in starts if abs(k-x)<=tol and v[k]>=floor]
    for l in sorted(close(p,8,14),key=lambda x:v[x],reverse=True):
        for mid in sorted(close(q,10,14),key=lambda x:v[x],reverse=True):
            if not 96<=mid-l<=117:
                continue
            for r in sorted(close(mid+110,7,8),key=lambda x:v[x],reverse=True):
                for rs in sorted(close(l-17,10,15),key=lambda x:v[x],reverse=True):
                    for ls in sorted(close(rs-110,9,15),key=lambda x:v[x],reverse=True):
                        boxes=[(ls,rs),(l,mid),(mid,r)]
                        def top(y,u,w):
                            return float(np.minimum(75,np.abs(a[y:y+3,u+9:w-9].mean(0)-
                                         a[y-3:y,u+9:w-9].mean(0)).mean(1)).mean())
                        if min(top(yy,u,w) for u,w in boxes)<19:
                            continue
                        scale=(r-mid)/NORMAL_FULL_WIDTH
                        art=a[yy+round(5*scale):yy+round(42*scale),
                              ls+round(7*scale):rs-round(8*scale)].mean(2)
                        g=np.asarray(Image.fromarray(art).resize((24,18)),np.float32).ravel().copy()
                        g-=g.mean()
                        similarity=float((_templates()@(g/(np.linalg.norm(g)+1e-6))).max())
                        if similarity>=.80:
                            return _publish(boxes,yy,H,True,2,vp,layout_scale=scale,
                                            evidence="enlarged_secret_layout")
    return None


def _primary_detect(a,vp,board_confirmed):
    original=_legacy_detect(a,vp,board_confirmed)
    if original["state"]=="empty":
        return original
    prior=_canon_boxes(original,vp)
    enlarged=_enlarged_secret_row(a,prior,vp) if original["has_secret"] is False else None
    if enlarged:
        return enlarged
    if len(prior)==1 and original["has_secret"] is False:
        l,r=prior[0]
        if _left_icon(a,l,r,568)>=.86 and not BenchEvidence(a,568).suspicious(prior):
            box=original["cards"][0]["bbox"]
            width,full,ratio,reference=_card_widths([box],True,vp[2])[0]
            original["cards"][0].update(kind="secret",visible_only=False,
                visible_width_px=width,full_width_px=full,display_ratio=ratio,width_reference=reference)
            original.update(normal_count=0,has_secret=True,evidence="isolated_secret_template")
            return original
    # Large compressed rows use the calibrated fast path. Only attempt a new
    # layout when the prior count has no confirmation or raw edges disagree.
    if len(prior)>10:
        return original
    evidence=BenchEvidence(a,568)
    alternate_evidence=None
    if prior and not evidence.suspicious(prior):
        alternate_evidence=BenchEvidence(a,571)
    if alternate_evidence is not None and not alternate_evidence.suspicious(prior):
        # A broad left mismatch, plus a genuine rightmost full card, is
        # another way a narrow fit can silently discard row ends.
        ext=evidence.extends_left(prior)
        if not ext:
            return original
    rec=_recovered_row(a)
    if not rec:
        return original
    y,boxes,secret,unresolved=rec
    overlap=lambda a,b:min(a[1],b[1])-max(a[0],b[0])
    extends=any(max((overlap(b,p) for p in prior),default=0)<.45*(b[1]-b[0]) for b in boxes)
    if prior:
        if len(boxes)==len(prior)-1:
            alternate_evidence=alternate_evidence or BenchEvidence(a,571)
            void=any(max(overlap(p,b) for b in boxes)<.35*(p[1]-p[0]) and
                     (evidence.top(p[0]+7,p[1]-7)<12 or alternate_evidence.top(p[0]+7,p[1]-7)<10)
                     for p in prior)
            corroborated=void and all(max(overlap(b,p) for p in prior)>=.78*(b[1]-b[0]) for b in boxes)
        else:
            corroborated=len(boxes)>len(prior) and extends
        if not corroborated:
            return original
    if unresolved:
        # Do not expose incomplete candidates through the normal cards field.
        return dict(state="partial",normal_count=None,has_secret=None,cards=[],
                    candidate_count=len(boxes),reason="已找到部分卡边，但未覆盖整排")
    return _publish(boxes,y,H,secret,len(boxes)-int(secret),vp,evidence="right_anchor+row_coverage")

def _scaled_secret_similarity(a, l, r, y, scale):
    g = a[y+round(5*scale):y+round(42*scale),
          l+round(7*scale):r-round(8*scale)].mean(2)
    g = np.asarray(Image.fromarray(g).resize((24,18)), np.float32).ravel().copy()
    g -= g.mean()
    return float((_templates() @ (g/max(.001, np.linalg.norm(g)))).max())


def detect(im, viewport=None, *, board_confirmed=False, use_roi_resize=False):
    a, vp = (_canon_bench_roi if use_roi_resize else canon)(im, viewport)
    primary = _primary_detect(a, vp, board_confirmed)
    if primary["state"] == "empty":
        return primary
    prior = _canon_boxes(primary, vp)
    _, top, _, height = vp
    y = round((primary["cards"][0]["bbox"][1]-top)*H/height) if prior else 568
    if y < 551:
        # The original enlarged path already verifies an isolated secret and
        # each complete card; do not try to fit default-size cards over it.
        return primary
    recovered = recover_badge_layout(a, prior, y, primary["has_secret"],
                                     _scaled_secret_similarity)
    if recovered is None:
        return primary
    y, boxes, secret, scale = recovered[:4]
    occluded_from = recovered[4] if len(recovered)==5 else None
    if not boxes:
        return dict(state="partial", normal_count=None, has_secret=None, cards=[],
                    reason="密集牌排的可见间距与原卡框冲突，末端边界未确认")
    secret = bool(secret)
    result=_publish(boxes, y, H, secret, len(boxes)-int(secret), vp,
                    layout_scale=scale,
                    evidence="visible_footer_rails" if occluded_from is not None else "badge_and_physical_edges")
    if occluded_from is not None:
        for card,(l,_) in zip(result["cards"],boxes):
            if l>=occluded_from:
                card["occluded"]=True
    return result
