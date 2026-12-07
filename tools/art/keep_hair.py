# 髪は元の絵（基準ポーズ）のまま、服だけ服の絵から取る合成（12/8 ためし中・まだゲームに出していない）
# 12/8 しょーくん「毛先が寸断されている」：Codex に「髪はそのまま服だけ変えて」と頼んでも毛先を描きなおされた（毛先の重なり 0.14・0.08）
# → 元の絵の髪（頭とつながった茶色・G/R でフードと分ける）を服の絵にのせ、服の絵の別の所の毛は消す（緑か、まわりの服でうめる）。ふちは髪の色とうしろの色の2色に分けて透明度を出す
# 使い方: python3 -I tools/art/keep_hair.py <キャラ> <元の絵> <服の絵> <出す PNG> [R−G の上限 76] [G/R の下限 0.56] [見分けの絵]
# こはるの数（R−G 76・G/R 0.56）。しおりはまだ測っていない
# のこり：ゲームの中でふちがけばだつ・あごの下に影のかけら（make_layers の unmix の plain とあわせて直す・docs/art-pipeline.md の 12/8）
import sys, json
sys.path[:0]=['/home/claude/otomo-game/tools/art','/home/claude/otomo-game/tools/check']
import numpy as np, cv2
from PIL import Image
from scipy import ndimage
from check_look import to_lab
R='/home/claude/otomo-game/'
def load(n): return np.asarray(Image.open(R+f'art/source/{n}.png').convert('RGB')).astype(np.float32)
char,base,wear,outname=sys.argv[1:5]
J=json.load(open(R+f'chars/{char}/look.json')); kx0,ky0,kx1,ky1=J['keep']; pal=np.array(J['palette']['hair'])
B,W=load(base),load(wear)
def green(a): return (a[...,1]>140)&(a[...,1]>a[...,0]+50)&(a[...,1]>a[...,2]+50)
LB,LW=to_lab(B),to_lab(W)
CB=np.hypot(LB[...,1],LB[...,2])
region=np.ones(B.shape[:2],bool)
gB,gW=green(B),green(W)
RG_HI=float(sys.argv[5]) if len(sys.argv)>5 else 76
def hairlike(a, g, qrg):
    lum=0.3*a[...,0]+0.59*a[...,1]+0.11*a[...,2]
    rg=a[...,0]-a[...,1]; gb=a[...,1]-a[...,2]
    return (~g)&(lum<145)&(rg>qrg)&(rg<RG_HI)&(gb>-6)&(gb<40)
def head_connected(m):
    lab,_=ndimage.label(m)
    top=np.unique(lab[ky0:ky1,kx0:kx1]); top=top[top>0]
    return np.isin(lab,top)
GR=float(sys.argv[6]) if len(sys.argv)>6 else 0.56
lumB=0.3*B[...,0]+0.59*B[...,1]+0.11*B[...,2]
coreB=hairlike(B,gB,15)&(B[...,1]>GR*B[...,0])
lineB=(~gB)&(lumB<75)&(B[...,0]-B[...,1]<76)&(B[...,0]-B[...,1]>8)&ndimage.binary_dilation(coreB,iterations=1)
hairB=head_connected(coreB|lineB)&region
from lib import matte
# ふち（まわり 2 点）：髪の色 h（いちばん近い髪の点）とうしろの色 c（いちばん近い、髪でもふちでもない点）の2色に分けて透明度を出す
band=ndimage.binary_dilation(hairB,iterations=2)&~hairB&region
_,ii=ndimage.distance_transform_edt(~hairB,return_indices=True)
h=B[ii[0],ii[1]]
far=~ndimage.binary_dilation(hairB,iterations=2)
_,jj=ndimage.distance_transform_edt(~far,return_indices=True)
c=B[jj[0],jj[1]]
d=h-c
a_band=np.clip(((B-c)*d).sum(2)/np.maximum((d*d).sum(2),1.0),0,1)
alpha=np.where(hairB,1.0,np.where(band,a_band,0.0)).astype(np.float32)
F=np.where(hairB[...,None],B,h)
hairW=head_connected(hairlike(W,gW,15))&region
rem=hairW&~hairB
rem=ndimage.binary_dilation(rem,iterations=1)&~gW&~hairB&region
# 埋める：いちばん近い残る点が緑なら緑・ちがえば inpaint
idx=ndimage.distance_transform_edt(rem,return_distances=False,return_indices=True)
nn=W[idx[0],idx[1]]
inp=cv2.inpaint(np.clip(W,0,255).astype(np.uint8),rem.astype(np.uint8),3,cv2.INPAINT_TELEA).astype(np.float32)
fill=np.where(green(nn)[...,None],nn,inp)
W2=np.where(rem[...,None],fill,W)
out=W2*(1-alpha[...,None])+F*alpha[...,None]
Image.fromarray(np.clip(out,0,255).astype(np.uint8)).save(outname)
if len(sys.argv)>7:
    v=np.zeros(B.shape,np.uint8); v[...,0]=hairlike(W,gW,15)*255; v[...,1]=hairW*255; v[...,2]=hairB*255
    Image.fromarray(v).resize((768,512)).save(sys.argv[7])
print('hairB',int(hairB.sum()),'rem',int(rem.sum()),'coreB',int((coreB&region).sum()),'hlB',int((hairlike(B,gB,15)&region).sum()),'hairW',int(hairW.sum()),'hlW',int((hairlike(W,gW,15)&region).sum()))
