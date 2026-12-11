# 새 로고 + 한글 법인명 두 줄. usage: make_logo_ko.py FONT WEIGHT OUT_DIR [preview]
import sys,fitz
from PIL import Image,ImageDraw,ImageFont
FONT,WGT,OUT=sys.argv[1],int(sys.argv[2]),sys.argv[3]
pg=fitz.open("D:/DDownloads/법무법인제이엘 새로고/제이엘로고.ai")[0]
def grab(r,z=12):
    pix=pg.get_pixmap(matrix=fitz.Matrix(z,z),clip=fitz.Rect(*r),alpha=True)
    a=Image.frombytes("RGBA",(pix.width,pix.height),pix.samples).split()[3]; return a.crop(a.getbbox())
H=222
mark=grab((462,18,570,98)); mark=mark.resize((round(mark.width*H/mark.height),H),Image.LANCZOS)
eng=grab((442,110,588,129)); eh=round(H*0.17); eng=eng.resize((round(eng.width*eh/eng.height),eh),Image.LANCZOS)
f=ImageFont.truetype(FONT,400)
try: f.set_variation_by_axes([WGT])
except Exception as e: print("novar",e)
# 영문처럼 글자 사이를 넓게 벌린다
chars="법무법인 제이엘"; track=0.18*400
x=0; cv=Image.new("L",(8000,700),0); d=ImageDraw.Draw(cv)
for c in chars:
    if c==" ": x+=int(f.getlength(c)+track); continue
    d.text((x,150),c,font=f,fill=255); x+=int(f.getlength(c)+track)
ko=cv.crop(cv.getbbox()); ko=ko.resize((eng.width,round(ko.height*eng.width/ko.width)),Image.LANCZOS)
gap=round(H*0.20); vg=round(H*0.14); W=mark.width+gap+eng.width; blk=eh+vg+ko.height
A=Image.new("L",(W,H),0); A.paste(mark,(0,0)); y=(H-blk)//2
A.paste(eng,(mark.width+gap,y)); A.paste(ko,(mark.width+gap,y+eh+vg))
print("W",W,"ko/H",round(ko.height/H,3))
for name,col in (("logo",(13,33,98)),("logo-white",(255,255,255))):
    im=Image.new("RGBA",(W,H),col+(0,)); im.putalpha(A); im.save(f"{OUT}/{name}.png",optimize=True)
