"""Conservative second pass for shifted or discontinuous bench rows."""
from dataclasses import dataclass
import numpy as np

@dataclass(frozen=True)
class Recovery:
    boxes: tuple
    coverage: float
    unresolved: bool = False

class BenchEvidence:
    def __init__(self, frame, y):
        self.y=y
        a=frame[y-5:]
        diff=np.abs(np.diff(a,axis=1)).mean(2)
        body=diff[16:-8]
        self.seams=np.r_[0.,np.minimum(body,70).mean(0)]*(.35+.65*np.r_[0.,(body>=11).mean(0)])
        self.footer=np.r_[0.,np.minimum(diff[-16:-4],65).mean(0)]
        self.lines=[]
        for dy in range(-3,4):
            top=y+dy
            d=np.abs(frame[top:top+3].mean(0)-frame[top-3:top].mean(0)).mean(1)
            self.lines.append(np.r_[0.,np.cumsum(np.minimum(d,75),dtype=float)])
        self.lines=np.array(self.lines)
        self.texture=np.r_[0.,np.cumsum(np.std(frame[y+13:-8],axis=0).mean(1),dtype=float)]
        gray=frame[-16:-4].mean(2)
        contrast=np.maximum(gray[1:-1]-np.maximum(gray[:-2],gray[2:]),0)
        self.letters=np.r_[0.,np.cumsum((contrast>13).sum(0),dtype=float)]
        strength=self.seams+.22*self.footer
        self.strength=strength
        self.active=np.flatnonzero((strength[2:-2]>=np.maximum.reduce((strength[:-4],strength[1:-3],strength[3:-1],strength[4:]))) & (strength[2:-2]>=7))+2
        self.active=self.active[(self.active>=145)&(self.active<=910)]

    def top(self,l,r):
        return float(np.max(self.lines[:,r]-self.lines[:,l])/(r-l))

    def tile(self,l,r):
        a,b=l+7,r-7
        return (self.top(a,b),
                (self.texture[b]-self.texture[a])/(b-a),
                self.letters[b]-self.letters[a])

    def suspicious(self,boxes):
        # Run the full recovery only when other independent rectangles outside
        # the prior boxes or an empty-looking interior tile contradict it.
        left=boxes[0][0]; right=boxes[-1][1]
        for l,r in boxes[1:-1]:
            if self.top(l+7,r-7)<10 and self.letters[r-7]-self.letters[l+7]<=5:
                return True
        for p in self.active:
            if (p>left-50 and p<right+3) or self.strength[p]<12:
                continue
            targets=self.active[(self.active>=p+58)&(self.active<=p+84)]
            for q in targets:
                if q>left+11 and p<right-11:
                    continue
                t,art,letters=self.tile(p,q)
                if t>=15 and art>=14 and letters>=4 and (self.top(p-12,p-3)<12 or self.top(q+3,q+12)<12):
                    return True
        return False

    def extends_left(self,boxes):
        l0=boxes[0][0]
        for p in self.active[(self.active>=l0-90)&(self.active<=l0-45)]:
            if self.strength[p]<18 or self.top(p+3,p+14)<13 or self.top(p-12,p-3)>10:
                continue
            if any(self.strength[q]>=14 and self.tile(p,q)[2]>=18 and
                   self.tile(p,q)[0]>=16
                   for q in self.active[(self.active>=p+73)&(self.active<=p+83)]):
                return True
        return False

    def recover(self):
        # Full right-hand card establishes each segment's end. Extend its
        # regular pitch leftwards, with small corrections at measured seams.
        runs={}
        for r in self.active:
            if self.strength[r]<10:
                continue
            lefts=self.active[(self.active>=r-84)&(self.active<=r-73)]
            for l in lefts:
                top,art,letters=self.tile(l,r)
                if top<11 or art<12 or letters<3:
                    continue
                outside=self.top(r+3,r+14)
                inside=self.top(r-14,r-3)
                narrow_gap=any(
                    x>=r+9 and x<=r+20 and self.strength[x]>=10 and
                    self.top(r+3,x-2)<16 and self.top(x+2,x+15)>=17
                    for x in self.active[(self.active>=r+9)&(self.active<=r+20)])
                if (outside>max(11,min(23,inside*.55)) and not narrow_gap) or inside<12:
                    continue
                end_score=3+.22*min(self.strength[r],35)+.08*min(top,45)+.25*min(inside-outside,33)-.45*abs(r-l-79)
                for pitch in (63.3,70.9,74.1):
                    # Short hands use full-width cards, except for the tail of
                    # a wide, split row. Its pitch is checked after assembly.
                    if pitch<73 and r<865 and not 690<=r<=720:
                        continue
                    states=[(float(end_score),((int(l),int(r)),))]
                    for k in range(18):
                        if not states:
                            break
                        for score,boxes in states:
                            first=boxes[0][0]
                            tin=self.top(first+3,first+14)
                            tout=self.top(first-14,first-3)
                            if self.strength[first]>=10 and tin>=13 and tout<=max(10,min(23,.54*tin)):
                                if pitch>=73 or r>=865 or (len(boxes)>=7 and first<200):
                                    key=(round(pitch),)+boxes
                                    strength=score+.30*min(tin-tout,35)
                                    runs[key]=max(strength,runs.get(key,0))
                        x=int(round(l-(k+1)*pitch))
                        if x<144:
                            break
                        advanced=[]
                        for score,boxes in states:
                            q=boxes[0][0]
                            for p in range(x-5,x+6):
                                if not 56<=q-p<=82:
                                    continue
                                t,v,w=self.tile(p,q)
                                if t<11 or v<12 or w<3 or self.strength[p]<5.6:
                                    continue
                                m=.24*min(self.strength[p],33)+.11*min(t,43)+.14*min(w,15)-.52*abs(p-x)
                                advanced.append((score+m,((p,q),)+boxes))
                        states=[]
                        used=set()
                        for entry in sorted(advanced,reverse=True):
                            p=entry[1][0][0]
                            if p not in used:
                                states.append(entry)
                                used.add(p)
                            if len(states)>=3:break
        # Choose up to three nonoverlapping sections with evidence for a gap.
        candidates=sorted(((v,k[0],k[1:]) for k,v in runs.items()),reverse=True)[:60]
        chosen=[]
        for _,_,boxes in candidates:
            if any(not (boxes[-1][1]+8<=b[0][0] or b[-1][1]+8<=boxes[0][0]) for b in chosen):
                continue
            chosen.append(boxes)
            if len(chosen)==3:
                break
        boxes=tuple(sorted(b for group in chosen for b in group))
        if not 1<=len(boxes)<=18:
            return None
        suspicious=self.suspicious(boxes)
        return Recovery(boxes,sum((r-l)*self.tile(l,r)[0]/74 for l,r in boxes),suspicious)
