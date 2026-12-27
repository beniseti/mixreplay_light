"""Imagen del anuncio de letreros (1080 × 1080): ``python marketing/mixlight/src/wallapop_letras.py``.

Dibuja DAVID con los STL de ``stl_luces/letras_led_v7`` (fuera de git). Necesita Pillow, numpy y Playwright.
"""
import struct, json, base64, tempfile
from pathlib import Path
import numpy as np
from PIL import Image, ImageChops, ImageDraw, ImageFilter, ImageFont
from playwright.sync_api import sync_playwright
D=Path(tempfile.mkdtemp()); R=Path('stl_luces/letras_led_v7'); V=Path('src/rkbx_lights/web/vendor/three'); WORD='DAVID'; GAP=9
def load(f):
    b=(R/f).read_bytes(); return np.frombuffer(b[84:],dtype=np.dtype([('n','<f4',3),('v','<f4',(3,3)),('a','<u2')]))['v'].astype('<f4').copy()
b64=lambda a:base64.b64encode(a.astype('<f4').tobytes()).decode()
x=0; L=[]
KERN={'AV':-24,'VI':0,'DA':-6}
for i,ch in enumerate(WORD):
    c=load(f'cuerpos_negros/{ch}_cuerpo.stl'); w=float(c[...,0].max()); d=load(f'difusores_04_mas_luz/{ch}_difusor_04.stl')
    d[...,0]=w-d[...,0]; d[...,2]=28.9-d[...,2]
    if i: x+=GAP+KERN.get(WORD[i-1]+ch,0)
    L.append({'x':x,'w':w,'c':b64(c),'d':b64(d)}); x+=w
print('largo total',round(x),'mm')
(D/'m.json').write_text(json.dumps({'L':L,'w':x}))
HTML='''<body style="margin:0;background:#000"><script type="importmap">{"imports":{"three":"/t.js"}}</script><script type="module">
import * as T from "three";
const J=await (await fetch("/m.json")).json(), only=location.search=="?glow";
const r=new T.WebGLRenderer({antialias:true,preserveDrawingBuffer:true}); r.setPixelRatio(2); r.setSize(1080,794); document.body.append(r.domElement);
r.shadowMap.enabled=true; r.shadowMap.type=T.PCFSoftShadowMap;
const s=new T.Scene(); s.background=new T.Color(only?0:0x9b9a98);
const c=new T.PerspectiveCamera(24,1080/794,10,6000); c.position.set(-250,165,1120); c.lookAt(2,38,0);
const g=(b)=>{const u=Uint8Array.from(atob(b),x=>x.charCodeAt(0));const q=new T.BufferGeometry();q.setAttribute("position",new T.BufferAttribute(new Float32Array(u.buffer),3));q.computeVertexNormals();return q};
const stops=[[0,"#ff4a2e"],[.3,"#ff2f86"],[.62,"#a63dff"],[1,"#2f7dff"]].map(([t,h])=>[t,new T.Color(h)]);
const at=t=>{for(let i=1;i<stops.length;i++)if(t<=stops[i][0]){const a=stops[i-1],b=stops[i];return a[1].clone().lerp(b[1],(t-a[0])/(b[0]-a[0]))}return stops.at(-1)[1].clone()};
const black=new T.MeshStandardMaterial({color:only?0:0x17171a,roughness:.55}); if(only)black.color.set(0);
const add=(q,m,x)=>{const k=new T.Mesh(q,m);k.position.x=x-J.w/2;k.castShadow=k.receiveShadow=true;s.add(k);return k};
J.L.forEach((l,i)=>{ add(g(l.c),black,l.x);
 const d=g(l.d),p=d.attributes.position,col=new Float32Array(p.count*3);
 for(let k=0;k<p.count;k++){const q=at(Math.min(1,Math.max(0,(l.x+p.getX(k))/J.w)));q.lerp(new T.Color("#fff"),.04);col.set([q.r,q.g,q.b],k*3)}
 d.setAttribute("color",new T.BufferAttribute(col,3)); const dm=add(d,new T.MeshBasicMaterial({vertexColors:true}),l.x); dm.castShadow=false;
 if(!only)for(const f of [.25,.75])for(const y of [22,75]){const L=new T.PointLight(at((l.x+l.w*f)/J.w),3000,420,1.7);L.position.set(l.x+l.w*f-J.w/2,y,70);s.add(L)}
 if(i){const a=J.L[i-1],E={D:[.05,.8],A:[.45,.55],I:[.3,.7]};
  for(const y of [16,84]){const e={...E,V:y<50?[.45,.55]:[.17,.83]},x0=a.x+a.w*e["DAVID"[i-1]][1],x1=l.x+l.w*e["DAVID"[i]][0]; const b=new T.BoxGeometry(x1-x0,8,8);const m=add(b,black,(x0+x1)/2);m.position.y=y;m.position.z=6}}
});
if(!only){
 const f=new T.Mesh(new T.PlaneGeometry(9000,9000),new T.MeshStandardMaterial({color:0xa3a2a0,roughness:.8}));f.rotation.x=-Math.PI/2;f.receiveShadow=true;s.add(f);
 s.fog=new T.Fog(0x9b9a98,1500,2700);
 s.add(new T.HemisphereLight(0xffffff,0x9a9a9a,1.7));
 const k=new T.DirectionalLight(0xffffff,1.3);k.position.set(-420,800,560);k.castShadow=true;k.shadow.mapSize.set(4096,4096);Object.assign(k.shadow.camera,{left:-420,right:420,top:420,bottom:-420,far:2500});k.shadow.radius=9;k.shadow.normalBias=.8;s.add(k);
}
r.render(s,c); document.title="ok";
</script>'''
with sync_playwright() as p:
    b=p.chromium.launch(args=['--use-gl=angle','--use-angle=swiftshader','--enable-unsafe-swiftshader']); pg=b.new_page(viewport={'width':1080,'height':794},device_scale_factor=2)
    pg.on('pageerror',lambda e:print(e))
    def h(rt):
        u=rt.request.url
        if u.endswith('t.js'): rt.fulfill(body=(V/'three.module.min.js').read_text('utf8'),content_type='text/javascript')
        elif u.endswith('m.json'): rt.fulfill(body=(D/'m.json').read_text(),content_type='application/json')
        else: rt.fulfill(body=HTML,content_type='text/html')
    pg.route('**/*',h)
    for q,n in (('','base'),('?glow','glow')):
        pg.goto('http://x.test/'+q); pg.wait_for_function('document.title=="ok"',timeout=30000); pg.screenshot(path=str(D/f'{n}.png'))
    b.close()
a=Image.open(D/'base.png').convert('RGB'); g=Image.open(D/'glow.png').convert('RGB')
for rad,k in ((10,.16),(80,.3)): a=ImageChops.screen(a,g.filter(ImageFilter.GaussianBlur(rad)).point(lambda v:int(v*k)))
a=a.resize((1080,794),Image.LANCZOS)
F=lambda w,s:ImageFont.truetype(f'src/rkbx_practice/ui/fonts/Geist-{w}.ttf',s)
card=Image.new('RGB',(1080,1080),'#0D0D0F'); card.paste(a,(0,0)); d=ImageDraw.Draw(card)
d.text((56,842),'Tu nombre para tira LED, en 3D',font=F('SemiBold',50),fill='#F5F5F2')
for i,t in enumerate(('Letras de 10 cm de alto. La tira LED no está incluida.','Simulación 3D.')): d.text((56,926+46*i),t,font=F('Regular',32),fill='#B9B9BE')
card.save('marketing/mixlight/wallapop/8_letrero.jpg',quality=90)
