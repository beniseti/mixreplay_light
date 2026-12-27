"""pt.js = el trazador de los vídeos de clubs con lo que este necesita: capas de tres en tres, público aparte y carátulas."""
from pathlib import Path
H = Path(__file__).resolve().parent; s = (H.parents[3] / "cloud/tools/clubs/pt.js").read_text(encoding="utf-8")
def r(a, b, n=1):
    global s; assert s.count(a) == n, (s.count(a), a); s = s.replace(a, b)
r("uniform float uClamp;", "uniform float uClamp;uniform int uMode;")
r("vec3 L=vec3(0),W=vec3(1);bool spec=true;", "vec3 L=vec3(0),W=vec3(1);bool spec=true;int who=0;")
# modo 2: qué trozo de tira se ve en cada punto (posición, número, cuánto tapa); 1: color de cada material; 3: público y distancia
r("if(li>=0){", "if(uMode==2){if(li>=0&&dot(ng,rd)<0.){vec4 q0=texelFetch(uLight,ivec2(0,li),0),q1=texelFetch(uLight,ivec2(1,li),0),q2=texelFetch(uLight,ivec2(2,li),0);if(q0.w>0.){float f=dot(ro+rd*t-q0.xyz,q1.xyz)/dot(q1.xyz,q1.xyz);L=vec3(mix(q1.w,q2.w,f),q0.w,1.);}}break;}\n  if(uMode==3){L=vec3(li<0&&texelFetch(uMat,ivec2(1,int(a0.w)),0).w>.5?1.:0.,min(t,30.),1./max(t,.1));break;}\n  if(li>=0){")
r("int ty=int(m1.z);", "int ty=int(m1.z);if(b==0)who=m1.w>.5?1:0;if(uMode==4&&who==0)break;")
r("vec3 P=ro+rd*t;", "vec3 P=ro+rd*t;\n  if(ty==6){vec2 q=T(id*6+3).xy*(1.-uv.x-uv.y)+T(id*6+4).xy*uv.x+T(id*6+5).xy*uv.y;al=pow(texture(uScr,q).xyz,vec3(2.2));n=ng;}\n  if(uMode==1){L=al;break;}\n  if(uMode!=5)al=vec3(dot(al,vec3(.3,.5,.2)));")
r("M.set([...m.c,m.r,m.f,m.m,m.t,0],i*8)", "M.set([...m.c,m.r,m.f,m.m,m.t,m.p||0],i*8)")
r("Lx.set([...l[0],0,...l[1],0,...l[2],0,...l[3],0],i*16)", "Lx.set([...l[0],l.meta?l.meta[0]:0,...l[1],l.meta?l.meta[1]:0,...l[2],l.meta?l.meta[2]:0,...l[3],0],i*16)")
r("gl.uniform1i(U('uMaxB'),sc.maxb||6);", "gl.uniform1i(U('uMaxB'),sc.maxb||6);gl.uniform1i(U('uMode'),sc.mode||0);")
# solo una zona de la imagen: rect = [x, y, ancho, alto] desde arriba
r("spp(n){for(let i=0;i<n;i++){gl.uniform1i(U(\"uFrame\"),++fr+(this.seed||0));for(let y=0;y<H;y+=TS)for(let x=0;x<W;x+=TS){gl.scissor(x,y,TS,TS);",
  "spp(n,R=[0,0,W,H]){const X0=R[0],Y0=H-R[1]-R[3],X1=X0+R[2],Y1=Y0+R[3];for(let i=0;i<n;i++){gl.uniform1i(U(\"uFrame\"),++fr+(this.seed||0));for(let y=Y0;y<Y1;y+=TS)for(let x=X0;x<X1;x+=TS){gl.scissor(x,y,Math.min(TS,X1-x),Math.min(TS,Y1-y));")
r("read(){const d=new Float32Array(W*H*4);gl.readPixels(0,0,W,H,gl.RGBA,gl.FLOAT,d);const o=new Float32Array(W*H*3);for(let y=0;y<H;y++)for(let x=0;x<W;x++){const a=((H-1-y)*W+x)*4,e=(y*W+x)*3,w=d[a+3];",
  "read(R=[0,0,W,H]){const w0=R[2],h0=R[3],d=new Float32Array(w0*h0*4);gl.readPixels(R[0],H-R[1]-h0,w0,h0,gl.RGBA,gl.FLOAT,d);const o=new Float32Array(w0*h0*3);for(let y=0;y<h0;y++)for(let x=0;x<w0;x++){const a=((h0-1-y)*w0+x)*4,e=(y*w0+x)*3,w=d[a+3];")
# las luces cambian de una capa a otra sin rehacer la escena: solo se eligen las que están encendidas
r("uniform int uMode;", "uniform int uMode;uniform int uAct[200];")
r("l=min(int(q2.x*float(nA)),nA-1);", "l=uAct[min(int(q2.x*float(nA)),nA-1)];")
r("return{load,", """const emit=(sc,es)=>{const act=[],Lx=new Float32Array(sc.lights.length*16);sc.lights.forEach((l,i)=>{const e=es[i];if(e[0]+e[1]+e[2]>0)act.push(i);Lx.set([...l[0],l.meta?l.meta[0]:0,...l[1],l.meta?l.meta[1]:0,...l[2],l.meta?l.meta[2]:0,...e,0],i*16)});
 gl.useProgram(p);gl.activeTexture(gl.TEXTURE3);gl.bindTexture(gl.TEXTURE_2D,T[3]);gl.texImage2D(gl.TEXTURE_2D,0,gl.RGBA32F,4,sc.lights.length,0,gl.RGBA,gl.FLOAT,Lx);gl.uniform1i(U('uNL'),act.length);if(act.length)gl.uniform1iv(U('uAct'),act);
 gl.uniform1i(U('uMode'),sc.mode||0);gl.uniform1i(U('uMaxB'),sc.maxb||6);gl.disable(gl.SCISSOR_TEST);gl.clear(gl.COLOR_BUFFER_BIT);gl.enable(gl.SCISSOR_TEST);fr=0};
 return{load,emit,""")
# los brillos mates también buscan las luces directamente: una tira fina casi nunca se acierta al azar
r("  vec3 org=P+ng*2e-6*max(1.,t*4.);", """  vec3 org=P+ng*2e-6*max(1.,t*4.);bool rough=ro_>=.17;""")
r("  if(r.x<ps){float a=ro_*ro_;", """  if(r.x<ps){float a=ro_*ro_;
   if(rough&&uNL>0){float sw=0.,sl=0.,sr=0.;vec3 sd=vec3(0),sc=vec3(0);
    for(int c=0;c<uM;c++){vec4 q2=rnd();int l=uAct[min(int(q2.x*float(uNL)),uNL-1)];vec3 lp=texelFetch(uLight,ivec2(0,l),0).xyz,lu=texelFetch(uLight,ivec2(1,l),0).xyz,lv=texelFetch(uLight,ivec2(2,l),0).xyz,le=texelFetch(uLight,ivec2(3,l),0).xyz;vec3 lc=cross(lu,lv);vec3 d=lp+lu*q2.y+lv*q2.z-org;float d2=dot(d,d),ds=sqrt(d2);d/=ds;float cl=dot(n,d),c2=-dot(lc,d);
     if(cl>0.&&c2>0.&&dot(ng,d)>0.){vec3 h=normalize(d-rd);float nh=dot(n,h),vh=max(dot(-rd,h),1e-4),a2=a*a,q=nh*nh*(a2-1.)+1.,D=a2/(3.14159265*q*q),k=a*.5,Vs=.25/((cl*(1.-k)+k)*(cv*(1.-k)+k)),fz=pow(1.-vh,5.);vec3 fr=met>.5?al+(1.-al)*fz:vec3(F0+(1.-F0)*fz);
      vec3 co=le*fr*(D*Vs*cl*c2/max(d2,1e-6));float lu_=dot(co,vec3(.3,.5,.2)),w=lu_*float(uNL);sw+=w;if(rnd().x*sw<w){sl=lu_;sc=co;sd=d;sr=ds;}}}
    if(sl>0.){float tt;int ii;vec2 uu;if(!hit(org,sd,sr-1e-4,true,tt,ii,uu))L+=min(W/ps*sc/sl*sw/float(uM),vec3(b==0?uClamp*8.:uClamp));}}""")
r("/ps;rd=wi;spec=true;}", "/ps;rd=wi;spec=!rough;}")
(H / "pt.js").write_text(s, encoding="utf-8")
