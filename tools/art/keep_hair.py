# 髪は元の絵（基準ポーズ）のまま、服だけ服の絵から取る合成（12/8・A＝しょーくん「とりあえずAで」）
# 12/8 しょーくん「毛先が寸断されている」：Codex に「髪はそのまま服だけ変えて」と頼んでも毛先を描きなおされた（毛先の重なり 0.14・0.08）
# → 元の絵の髪（頭とつながった茶色）を服の絵にのせ、服の絵の別の所の毛は消す（緑か、まわりの服でうめる）
# 12/8 2回目（ふちがけばだつ・あごの下の影のかけら）：
#  ・フードの中のかげ（オリーブ色の広い所）は髪に入れない。髪のつや（明るい所）は髪に入れる（すじの中に穴があいて、服の絵の毛が見えた）
#  ・ふち（内 1 点・外 2 点）：うしろが緑なら緑の抜き（原画の人の層と同じ）・うしろがフードや肌なら髪の色とうしろの色の2色に分けた透明度をなめらかに（フードの色のぎざぎざが出た）
#  ・服の絵の髪は、緑とまざったふちまで消し、からだから遠い所は緑でうめる（服の絵の毛のふちが原画の毛のよこに二重に出た）
# 12/8 3回目「原画の髪は KV」：基準ポーズ（Codex の人の絵）の毛先は KV（原画）とちがう所がある → 元の絵は KV の色の <人の絵>-kv.png（make_layers が作る）・kv=1
#  ・KV の髪とフードは Lab の色あいで分ける（髪は黄より・フードは赤より）・あごの下の裏地（明るい）と顔の肌は髪でない
#  ・毛のあいだの KV の部屋の色は、部屋の絵との差で毛のすけ具合に（make_layers の strand_day と同じ考え）・色は部屋の色を取りのぞく
#  ・髪のすけ具合を <出す PNG>.hair.png にも出す → make_layers の unmix の plain が、ここを合成の色（KV の色）のままにする
# 使い方（ふつう）: python3 tools/art/make_layers.py chars/<キャラ>/art.json（-kv.png を作る）→
#   python3 tools/art/keep_hair.py <キャラ> <人の絵>-kv <服の絵> art/source/<服の絵>-k.png kv=1 [hue=45.5] [lmax=62] [full=40] → art.json の服の src を <服の絵>-k に・unmix の plain → make_layers をもう一度
# 前のやり方（元の絵が Codex の基準ポーズ）: kv なし [gr=0.56] [sig=0.6] [close=1] [olivepx=30] [dbg=<見分けの絵>]
import sys, json
sys.path[:0]=['/home/claude/otomo-game/tools/art','/home/claude/otomo-game/tools/check']
import numpy as np, cv2
from PIL import Image
from scipy import ndimage
from lib import matte
from check_look import to_lab
R='/home/claude/otomo-game/'
def load(n): return np.asarray(Image.open(R+f'art/source/{n}.png').convert('RGB')).astype(np.float32)
char,base,wear,outname=sys.argv[1:5]
P=dict(a.split('=') for a in sys.argv[5:])
RG_HI=float(P.get('rghi',76)); GR=float(P.get('gr',0.56)); SIG=float(P.get('sig',0.6))
J=json.load(open(R+f'chars/{char}/look.json')); kx0,ky0,kx1,ky1=J['keep']
B,W=load(base),load(wear)
def green(a): return (a[...,1]>140)&(a[...,1]>a[...,0]+50)&(a[...,1]>a[...,2]+50)
gB,gW=green(B),green(W)
Gc=np.array([0,255,0],np.float32)
def hairlike(a, g, qrg):
    lum=0.3*a[...,0]+0.59*a[...,1]+0.11*a[...,2]
    rg=a[...,0]-a[...,1]; gb=a[...,1]-a[...,2]
    return (~g)&(lum<145)&(rg>qrg)&(rg<RG_HI)&(gb>-6)&(gb<40)
def head_connected(m):
    lab,_=ndimage.label(m)
    top=np.unique(lab[ky0:ky1,kx0:kx1]); top=top[top>0]
    return np.isin(lab,top)
def big_only(m,n):
    lab,k=ndimage.label(m)
    if not k: return m
    sz=np.bincount(lab.ravel()); sz[0]=0
    return np.isin(lab,np.nonzero(sz>=n)[0])
aB=matte(B)
unB=np.clip((B-(1-aB[...,None])*Gc)/np.maximum(aB,0.08)[...,None],0,255)
lumB=0.3*B[...,0]+0.59*B[...,1]+0.11*B[...,2]
grB=B[...,1]/np.maximum(B[...,0],1); gbB=B[...,1]-B[...,2]
# フードの中のかげ（オリーブ色の広い所）は髪でない
olive=(((grB>0.84)&(gbB>25))|((grB>0.69)&(gbB>=27)&(lumB<125)))&(lumB>55)&~gB&(aB>0.99)
olive=big_only(ndimage.binary_dilation(ndimage.binary_opening(olive,iterations=1),iterations=1)&olive,int(P.get('olivepx',30)))
lit=(lumB>=140)&(lumB<200)&(grB>0.66)&(grB<0.86)&(gbB>10)&(gbB<52)&(B[...,0]-B[...,1]>25)&~gB  # 髪のつや
if 'kv' in P:
    # 元の絵が人の層の色（KV＝原画・<人の絵>-kv.png）のとき：KV の髪は色あいが黄より（Lab の色あい 47〜53）、フードは赤より（40〜47）・裏地や肌は明るい → Lab で分ける
    # （こはる：髪 L 44・C 25・色あい 50／フード 明るい所 58・37・42、かげ 39・27・43／あごの下の裏地 71）
    LB_=to_lab(B); CB_=np.hypot(LB_[...,1],LB_[...,2]); hB_=np.degrees(np.arctan2(LB_[...,2],LB_[...,1]))
    H0=float(P.get('hue',45.5)); LMAX=float(P.get('lmax',62))
    s_=np.clip((hB_-H0)/3,0,1)*np.clip((LMAX-LB_[...,0])/6,0,1)*np.clip((CB_-8)/4,0,1)
    s_*=np.clip((float(P.get('hmax',90))-hB_)/3,0,1)*np.clip((float(P.get('cmax',99))-CB_)/3,0,1)  # しおり：カーディガンのかげ（色あい 60〜68・C 21）は髪でない
    coreB=(s_>0.5)&(aB>0.5)&~gB
    lineB=(LB_[...,0]<32)&ndimage.binary_dilation(coreB,iterations=1)&(aB>0.5)&~gB  # 毛のりんかく（暗くて色あいが出ない）
    hairB=head_connected(coreB|lineB)
    # 毛のあいだの KV の部屋の色（人の層もそのまま持っていて、make_layers の strand_day が部屋との差で毛だけにする）は穴にしない（ふちがぎざぎざになった）
    # 髪でない所＝フード（赤より・広い所）・明るくて部屋の色でない所（あごの下の裏地）・顔と首の肌
    A_=json.load(open(R+f'chars/{char}/art.json'))
    room=load(A_['room']['src'])
    dR=np.abs(B-room).mean(2)
    hoodK=(hB_<H0)&(CB_>18)&(LB_[...,0]>28)&(aB>0.99)
    hoodK=ndimage.binary_dilation(big_only(ndimage.binary_opening(hoodK,iterations=1),int(P.get('hoodpx',400))),iterations=1)
    def skin_K(A):
        Rr,Gg,Bb=A[...,0],A[...,1],A[...,2]
        return (Rr>190)&(Rr-Bb>25)&(Gg>130)&(Rr-Gg>8)&(Rr-Gg<75)&(Gg-Bb>5)
    faceK=big_only(ndimage.binary_opening(skin_K(B)&(aB>0.99),iterations=2),2000)
    useroom=P.get('room','1')=='1'  # KV が部屋の絵から作られたキャラだけ（こはる・あおい）。しおりの KV は描いた原画で、部屋の絵とくらべられない（room=0）
    lightK=(LB_[...,0]>LMAX)&((dR>25) if useroom else True)  # 明るい所（あごの下の裏地・しおりのカーディガン）
    DK=hoodK|lightK|faceK
    hz=ndimage.binary_closing(hairB,iterations=int(P.get('gap',2)))|(ndimage.binary_dilation(hairB,iterations=2)&(aB<0.98))
    hairB=hz&~DK&(aB>0.02)&~gB
    # フードのふちの暗い線（色あい 43〜47）が毛のよこに小枝のように残った → フードのそば（2 点）の、色あいが髪より赤い所・暗い線は髪にしない
    nearH=ndimage.binary_dilation(hoodK|(big_only(lightK&~faceK,400)&(aB>0.99)),iterations=2)  # 服のふちの線も（しおりのカーディガンのえり）
    hairB&=~(nearH&((hB_<H0+2)|(LB_[...,0]<32)))
    hairB=head_connected(hairB)
    olive=np.zeros_like(hairB)
else:
    coreB=((hairlike(B,gB,15)&(B[...,1]>GR*B[...,0]))|lit)&~olive
    lineB=(~gB)&(lumB<75)&(B[...,0]-B[...,1]<76)&(B[...,0]-B[...,1]>8)&ndimage.binary_dilation(coreB,iterations=1)&~olive
    hairB=head_connected(coreB|lineB)
    hairB=ndimage.binary_closing(hairB,iterations=int(P.get('close',1)))&~olive&~gB
interior=ndimage.binary_erosion(hairB,iterations=1)
ring=ndimage.binary_dilation(hairB,iterations=2)&~interior
_,ii=ndimage.distance_transform_edt(~interior,return_indices=True)
h=B[ii[0],ii[1]]
far=~ndimage.binary_dilation(hairB,iterations=2)
_,jj=ndimage.distance_transform_edt(~far,return_indices=True)
c=B[jj[0],jj[1]]
d=h-c
proj=np.clip(((B-c)*d).sum(2)/np.maximum((d*d).sum(2),1.0),0,1)
cg=green(c)|(aB<0.98)  # うしろが緑（原画で緑が見える）
a=np.where(interior,1.0,np.where(ring,np.where(cg,aB,proj),0.0)).astype(np.float32)
# うしろがフード・かげ・肌の所のふちはなめらかに
sm=ndimage.gaussian_filter(a,SIG)
a=np.where(ring&~cg,sm,a)
F=np.where((ring&cg)[...,None],unB,np.where(interior[...,None],B,h))
if 'kv' in P and useroom:
    # KV が部屋の色の所（毛のあいだ）は、人の層と同じく部屋との差で毛のすけ具合に（strand_day と同じ考え。full 40）・色は部屋の色を取りのぞく
    a_room=np.clip(dR/float(P.get('full',40)),0,1)
    a=a*a_room
    F=np.where((a_room<0.99)[...,None],np.clip(room+(B-room)/np.maximum(a_room,0.3)[...,None],0,255),F)
# 服の絵の髪で、原画の髪にない所は消す（ふちの緑がまざった所も）
aW=matte(W)
unW=np.clip((W-(1-aW[...,None])*Gc)/np.maximum(aW,0.08)[...,None],0,255)
lumW=0.3*unW[...,0]+0.59*unW[...,1]+0.11*unW[...,2]
hairW0=hairlike(W,gW,15)
if 'kv' in P:  # 服の赤い影（しおりのタートルネックのひだ・色あい 30 くらい）を髪として消さない（緑の穴になった）
    LW_=to_lab(W); hairW0&=np.degrees(np.arctan2(LW_[...,2],LW_[...,1]))>float(P.get('whue',H0-5))
    if 'wc' in P: hairW0&=np.hypot(LW_[...,1],LW_[...,2])<float(P['wc'])  # 服の絵の髪は色のうすい所だけ（しおり：髪 C 11〜18・秋のベストはこい）
    if 'wl' in P: hairW0&=LW_[...,0]<float(P['wl'])  # 服の絵の髪は暗い所だけ（しおりの秋のベストの茶色を髪として消さない）
hairW0=head_connected(hairW0)
edgeW=(aW>0.03)&(aW<0.98)&(unW[...,0]-unW[...,1]>10)&(unW[...,0]-unW[...,1]<80)&(unW[...,1]-unW[...,2]>-10)&(unW[...,1]-unW[...,2]<55)&(lumW<190)&ndimage.binary_dilation(hairW0,iterations=2)
def skin_of(A):
    Rr,Gg,Bb=A[...,0],A[...,1],A[...,2]
    return (Rr>190)&(Rr-Bb>25)&(Gg>130)&(Rr-Gg>8)&(Rr-Gg<75)&(Gg-Bb>5)
face_big=big_only(ndimage.binary_opening(skin_of(B)&(aB>0.99),iterations=2),2000)
hairW=(hairW0|edgeW)&~ndimage.binary_dilation(face_big,iterations=1)
rem=ndimage.binary_dilation(hairW&~(a>0.98),iterations=1)&~gW&~(a>0.98)
shadeW=np.zeros_like(rem)
if 'olive' in P:  # 服の絵のあごの下のオリーブ色のかげ（こはるの夏：フードがあった所に Codex が描いたかげ）も消して緑に。服の色が緑のキャラ（しおりの夏）は使わない
    lumW_=0.3*W[...,0]+0.59*W[...,1]+0.11*W[...,2]
    shadeW=(aW>0.3)&(W[...,1]>=W[...,0]-5)&(W[...,1]>W[...,2]+20)&(lumW_<170)&~gW
    skinW=big_only(ndimage.binary_opening(skin_K(W)&(aW>0.9),iterations=2),2000)  # 顔の肌から 3 点は残す（あごの線が欠けた）
    shadeW=ndimage.binary_dilation(big_only(shadeW,int(P['olive'])),iterations=2)&(aW>0.03)&~gW&~(a>0.98)&~ndimage.binary_dilation(skinW,iterations=3)
    rem|=shadeW
inp=cv2.inpaint(np.clip(W,0,255).astype(np.uint8),rem.astype(np.uint8),3,cv2.INPAINT_TELEA).astype(np.float32)
bodyW=(aW>0.5)&~hairW&~gW&~shadeW  # 服の絵の髪でない所（セーター・顔）
# 消した所のうめかた：いちばん近い残る点が服やからだなら、緑を入れずにまわりの色で（緑がまざって緑のしみになった＝しおりの秋のベスト）・緑なら緑
inp2=cv2.inpaint(np.clip(W,0,255).astype(np.uint8),(rem|(gW&ndimage.binary_dilation(rem,iterations=6))).astype(np.uint8),3,cv2.INPAINT_TELEA).astype(np.float32)
nidx=ndimage.distance_transform_edt(rem|hairW,return_distances=False,return_indices=True)
near_body=bodyW[nidx[0],nidx[1]]&ndimage.binary_dilation(bodyW,iterations=3)
fill=np.where(near_body[...,None],inp2,Gc)
W2=np.where(rem[...,None],fill,W)
if 'top' in P:  # この行より上はさわらない（服の絵のまま・make_layers で人の層になる所）。しおり：前髪が顔にかかる所で、顔の肌との見分けがくずれた
    t0=int(P['top']); ramp=np.clip((np.arange(B.shape[0],dtype=np.float32)-t0)/10,0,1)[:,None]
    a=a*ramp; rem&=ramp>0; W2=np.where(rem[...,None],fill,W)
out=W2*(1-a[...,None])+F*a[...,None]
Image.fromarray(np.clip(out,0,255).astype(np.uint8)).save(outname)
# 髪のすけ具合も残す（<出す PNG の名前>.hair.png）：make_layers の unmix の plain が、ここを人の層（原画）の色にする
Image.fromarray(np.clip(a*255+0.5,0,255).astype(np.uint8)).save(outname[:-4]+'.hair.png')
if 'dbg' in P: Image.fromarray((np.stack([a*255,hairB*255,olive*255],2)).astype(np.uint8)).save(P['dbg'])
print('hairB',int(hairB.sum()),'rem',int(rem.sum()),'olive',int(olive.sum()))
