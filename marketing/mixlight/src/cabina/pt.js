// Trazador de rayos en WebGL2 con BVH, el mismo de los vídeos de la guía de montaje. Unidades: metros, z hacia arriba.
export const V={add:(a,b)=>[a[0]+b[0],a[1]+b[1],a[2]+b[2]],sub:(a,b)=>[a[0]-b[0],a[1]-b[1],a[2]-b[2]],mul:(a,s)=>[a[0]*s,a[1]*s,a[2]*s],dot:(a,b)=>a[0]*b[0]+a[1]*b[1]+a[2]*b[2],
 cross:(a,b)=>[a[1]*b[2]-a[2]*b[1],a[2]*b[0]-a[0]*b[2],a[0]*b[1]-a[1]*b[0]],len:a=>Math.hypot(...a),norm:a=>{const l=Math.hypot(...a)||1;return[a[0]/l,a[1]/l,a[2]/l]},
 lerp:(a,b,t)=>[a[0]+(b[0]-a[0])*t,a[1]+(b[1]-a[1])*t,a[2]+(b[2]-a[2])*t]};
const FS=`#version 300 es
precision highp float;precision highp int;precision highp sampler2D;
uniform sampler2D uTri,uNode,uMat,uLight,uScr;uniform float uGain;uniform vec3 uCam,uR,uU,uF;uniform vec2 uRes;uniform float uTan,uAp,uFocus;uniform int uFrame,uNL,uMaxB;uniform vec3 uEnv;uniform int uNK,uM;uniform float uVis;uniform float uClamp;uniform int uMode;uniform int uAct[200];
out vec4 o;uvec4 s;
void pcg(){s=s*1664525u+1013904223u;s.x+=s.y*s.w;s.y+=s.z*s.x;s.z+=s.x*s.y;s.w+=s.y*s.z;s^=s>>16u;s.x+=s.y*s.w;s.y+=s.z*s.x;s.z+=s.x*s.y;s.w+=s.y*s.z;}
vec4 rnd(){pcg();return vec4(s)/4294967296.0;}
vec4 T(int i){return texelFetch(uTri,ivec2(i&2047,i>>11),0);}
vec4 N(int i){return texelFetch(uNode,ivec2(i&2047,i>>11),0);}
float box(vec3 ro,vec3 inv,vec3 a,vec3 b,float t){vec3 p=(a-ro)*inv,q=(b-ro)*inv;vec3 l=min(p,q),h=max(p,q);float n=max(max(l.x,l.y),max(l.z,0.)),f=min(min(h.x,h.y),min(h.z,t));return n<=f?n:1e30;}
bool hit(vec3 ro,vec3 rd,float tm,bool any,out float t,out int id,out vec2 uv){
 t=tm;id=-1;vec3 inv=1./(rd+vec3(equal(rd,vec3(0)))*1e-9);int st[40];int sp=0;int n=0;
 for(int k=0;k<4000;k++){vec4 a=N(n*2),b=N(n*2+1);int c=int(b.w);
  if(c>0){int f=int(a.w);for(int i=f;i<f+c;i++){vec3 v=T(i*6).xyz,e1=T(i*6+1).xyz,e2=T(i*6+2).xyz;vec3 p=cross(rd,e2);float d=dot(e1,p);if(abs(d)<1e-16)continue;d=1./d;vec3 q=ro-v;float u=dot(q,p)*d;if(u<0.||u>1.)continue;q=cross(q,e1);float w=dot(rd,q)*d;if(w<0.||u+w>1.)continue;float x=dot(e2,q)*d;if(x>1e-6&&x<t){t=x;id=i;uv=vec2(u,w);if(any)return true;}}
   if(sp==0)break;n=st[--sp];}
  else{int l=n+1,r=int(a.w);float dl=box(ro,inv,N(l*2).xyz,N(l*2+1).xyz,t),dr=box(ro,inv,N(r*2).xyz,N(r*2+1).xyz,t);
   if(dl>dr){int z=l;l=r;r=z;float y=dl;dl=dr;dr=y;}
   if(dl>1e29){if(sp==0)break;n=st[--sp];}else{n=l;if(dr<1e29)st[sp++]=r;}}
 }return id>=0;}
void basis(vec3 n,out vec3 a,out vec3 b){float g=n.z>=0.?1.:-1.;float c=-1./(g+n.z),d=n.x*n.y*c;a=vec3(1.+g*n.x*n.x*c,g*d,-g*n.x);b=vec3(d,g+n.y*n.y*c,-n.y);}
float h1(vec3 p){p=fract(p*.3183099+.1);p*=17.;return fract(p.x*p.y*p.z*(p.x+p.y+p.z));}
float noi(vec3 x){vec3 i=floor(x),f=fract(x);f=f*f*(3.-2.*f);return mix(mix(mix(h1(i),h1(i+vec3(1,0,0)),f.x),mix(h1(i+vec3(0,1,0)),h1(i+vec3(1,1,0)),f.x),f.y),mix(mix(h1(i+vec3(0,0,1)),h1(i+vec3(1,0,1)),f.x),mix(h1(i+vec3(0,1,1)),h1(i+vec3(1,1,1)),f.x),f.y),f.z);}
void main(){ivec2 px=ivec2(gl_FragCoord.xy);s=uvec4(px,uFrame,px.x*7+px.y*131);pcg();pcg();vec4 r=rnd();
 vec2 j=vec2(r.x+r.y-1.,r.z+r.w-1.);vec2 q=((gl_FragCoord.xy+j*.75)/uRes*2.-1.)*vec2(uRes.x/uRes.y,1.)*uTan;
 vec3 rd=normalize(uF+uR*q.x+uU*q.y),ro=uCam;
 if(uAp>0.){r=rnd();float a=6.2831853*r.x,m=uAp*sqrt(r.y);vec3 fp=ro+rd*(uFocus/dot(rd,uF));ro+=(uR*cos(a)+uU*sin(a))*m;rd=normalize(fp-ro);}
 vec3 L=vec3(0),W=vec3(1);bool spec=true;int who=0;
 for(int b=0;b<uMaxB;b++){float t;int id;vec2 uv;
  if(!hit(ro,rd,1e9,false,t,id,uv)){L+=W*uEnv;break;}
  vec4 a0=T(id*6),a1=T(id*6+1),a2=T(id*6+2);vec3 ng=normalize(cross(a1.xyz,a2.xyz));int li=int(a1.w);
  if(uMode==2){if(li>=0&&dot(ng,rd)<0.){vec4 q0=texelFetch(uLight,ivec2(0,li),0),q1=texelFetch(uLight,ivec2(1,li),0),q2=texelFetch(uLight,ivec2(2,li),0);if(q0.w>0.){float f=dot(ro+rd*t-q0.xyz,q1.xyz)/dot(q1.xyz,q1.xyz);L=vec3(mix(q1.w,q2.w,f),q0.w,1.);}}break;}
  if(uMode==3){L=vec3(li<0&&texelFetch(uMat,ivec2(1,int(a0.w)),0).w>.5?1.:0.,min(t,30.),1./max(t,.1));break;}
  if(li>=0){if(spec&&dot(ng,rd)<0.)L+=min(W*texelFetch(uLight,ivec2(3,li),0).xyz,vec3(b==0?1e9:uClamp))*(b==0?uVis:1.);break;}
  {int e=int(a0.w);int k=int(texelFetch(uMat,ivec2(1,e),0).z);   // 4 = pantalla (las normales guardan la uv), 5 = piloto encendido
   if(k==5){L+=W*texelFetch(uMat,ivec2(0,e),0).xyz*uGain;break;}
   if(k==4){vec2 q=T(id*6+3).xy*(1.-uv.x-uv.y)+T(id*6+4).xy*uv.x+T(id*6+5).xy*uv.y;L+=W*pow(texture(uScr,q).xyz,vec3(2.2))*texelFetch(uMat,ivec2(0,e),0).xyz*uGain;break;}}
  vec3 n=normalize(T(id*6+3).xyz*(1.-uv.x-uv.y)+T(id*6+4).xyz*uv.x+T(id*6+5).xyz*uv.y);
  if(dot(ng,rd)>0.)ng=-ng;if(dot(n,ng)<0.)n=-n;if(dot(n,rd)>-.02)n=normalize(n+ng*.3);if(dot(n,rd)>0.)n=ng;
  int m=int(a0.w);vec4 m0=texelFetch(uMat,ivec2(0,m),0),m1=texelFetch(uMat,ivec2(1,m),0);vec3 al=m0.xyz;float ro_=m0.w,F0=m1.x,met=m1.y;int ty=int(m1.z);if(b==0)who=m1.w>.5?1:0;if(uMode==4&&who==0)break;
  vec3 P=ro+rd*t;
  if(ty==6){vec2 q=T(id*6+3).xy*(1.-uv.x-uv.y)+T(id*6+4).xy*uv.x+T(id*6+5).xy*uv.y;al=pow(texture(uScr,q).xyz,vec3(2.2));n=ng;}
  if(uMode==1){L=al;break;}
  if(uMode!=5)al=vec3(dot(al,vec3(.3,.5,.2)));
  if(ty==1){float z=noi(P*1.3)*.6+noi(P*5.)*.3+noi(P*23.)*.1;al*=.75+.5*z;ro_=clamp(ro_+(z-.5)*.22,.08,1.);}
  if(ty==2){float z=noi(P*vec3(2.,2.,2.))*.6+noi(P*9.)*.4;al*=.85+.3*z;}
  if(ty==3){float z=noi(vec3(P.x*3.,P.y*60.,P.z*60.));al*=.7+.6*z;}
  vec3 org=P+ng*2e-6*max(1.,t*4.);bool rough=ro_>=.17;
  float cv=max(dot(n,-rd),1e-3);float F=F0+(1.-F0)*pow(1.-cv,5.)*(1.-ro_*.7);float ps=met>.5?1.:clamp(F*1.5,.08,.9);if(ro_>.6&&met<.5){F=0.;ps=0.;}
  r=rnd();
  if(r.x<ps){float a=ro_*ro_;
   if(rough&&uNL>0){float sw=0.,sl=0.,sr=0.;vec3 sd=vec3(0),sc=vec3(0);
    for(int c=0;c<uM;c++){vec4 q2=rnd();int l=uAct[min(int(q2.x*float(uNL)),uNL-1)];vec3 lp=texelFetch(uLight,ivec2(0,l),0).xyz,lu=texelFetch(uLight,ivec2(1,l),0).xyz,lv=texelFetch(uLight,ivec2(2,l),0).xyz,le=texelFetch(uLight,ivec2(3,l),0).xyz;vec3 lc=cross(lu,lv);vec3 d=lp+lu*q2.y+lv*q2.z-org;float d2=dot(d,d),ds=sqrt(d2);d/=ds;float cl=dot(n,d),c2=-dot(lc,d);
     if(cl>0.&&c2>0.&&dot(ng,d)>0.){vec3 h=normalize(d-rd);float nh=dot(n,h),vh=max(dot(-rd,h),1e-4),a2=a*a,q=nh*nh*(a2-1.)+1.,D=a2/(3.14159265*q*q),k=a*.5,Vs=.25/((cl*(1.-k)+k)*(cv*(1.-k)+k)),fz=pow(1.-vh,5.);vec3 fr=met>.5?al+(1.-al)*fz:vec3(F0+(1.-F0)*fz);
      vec3 co=le*fr*(D*Vs*cl*c2/max(d2,1e-6));float lu_=dot(co,vec3(.3,.5,.2)),w=lu_*float(uNL);sw+=w;if(rnd().x*sw<w){sl=lu_;sc=co;sd=d;sr=ds;}}}
    if(sl>0.){float tt;int ii;vec2 uu;if(!hit(org,sd,sr-1e-4,true,tt,ii,uu))L+=min(W/ps*sc/sl*sw/float(uM),vec3(b==0?uClamp*8.:uClamp));}}float ct=sqrt((1.-r.y)/(1.+(a*a-1.)*r.y)),sn=sqrt(max(0.,1.-ct*ct)),ph=6.2831853*r.z;vec3 X,Y;basis(n,X,Y);vec3 h=normalize(X*cos(ph)*sn+Y*sin(ph)*sn+n*ct);vec3 wi=reflect(rd,h);float cl=dot(n,wi);if(cl<=0.||dot(ng,wi)<=0.)break;
   float vh=max(dot(-rd,h),1e-4),k=a*.5;float G=cl/(cl*(1.-k)+k)*cv/(cv*(1.-k)+k);float fr=F0+(1.-F0)*pow(1.-vh,5.);W*=(met>.5?al+(1.-al)*pow(1.-vh,5.):vec3(fr))*min(G*vh/(cv*max(ct,1e-4)),4.)/ps;rd=wi;spec=!rough;}
  else{W*=al*(1.-F)/(1.-ps);
   if(uNL>0){float sw=0.,sl=0.;vec3 sd=vec3(0),sc=vec3(0);float sr=0.;int nA=uNL-uNK;
    for(int c=0;c<uM;c++){vec4 q2=rnd();int l;float ip;bool k=uNK>0&&(nA==0||q2.w<.5);if(k){l=nA+min(int(q2.x*float(uNK)),uNK-1);ip=float(uNK)*(nA==0?1.:2.);}else{l=uAct[min(int(q2.x*float(nA)),nA-1)];ip=float(nA)*(uNK==0?1.:2.);}
     vec3 lp=texelFetch(uLight,ivec2(0,l),0).xyz,lu=texelFetch(uLight,ivec2(1,l),0).xyz,lv=texelFetch(uLight,ivec2(2,l),0).xyz;vec3 le=texelFetch(uLight,ivec2(3,l),0).xyz;vec3 lc=cross(lu,lv);vec3 d=lp+lu*q2.y+lv*q2.z-org;float d2=dot(d,d),ds=sqrt(d2);d/=ds;float cl=dot(n,d),c2=-dot(lc,d);
     if(cl>0.&&c2>0.&&dot(ng,d)>0.){vec3 co=le*cl*c2/(max(d2,1e-6)*3.14159265);float lu_=dot(co,vec3(.3,.5,.2)),w=lu_*ip;sw+=w;if(rnd().x*sw<w){sl=lu_;sc=co;sd=d;sr=ds;}}}
    if(sl>0.){float tt;int ii;vec2 uu;if(!hit(org,sd,sr-1e-4,true,tt,ii,uu))L+=min(W*sc/sl*sw/float(uM),vec3(b==0?uClamp*8.:uClamp));}}
   vec4 q3=rnd();float ph=6.2831853*q3.x,z=sqrt(q3.y);vec3 X,Y;basis(n,X,Y);rd=normalize(X*cos(ph)*z+Y*sin(ph)*z+n*sqrt(1.-q3.y));if(dot(rd,ng)<=0.)break;spec=false;}
  ro=org;if(b>1){float p=clamp(max(W.x,max(W.y,W.z)),.05,1.);if(rnd().x>p)break;W/=p;}
 }
 if(any(isnan(L))||any(isinf(L)))L=vec3(0);o=vec4(L,1);}`;
export class Scene{
 constructor(){this.P=[];this.N=[];this.M=[];this.L=[];this.n=0;this.mats=[];this.lights=[];this.count={};}
 tally(n){this.count[n]=(this.count[n]||0)+1}
 mat(o){this.mats.push({c:[.5,.5,.5],r:.5,f:.04,m:0,t:0,...o});return this.mats.length-1}
 add(g,m,mat,light=-1){ // g:{pos,nor} Float32Array; m: [x,y,z,o] columnas
  const c=g.pos.length/3,p=new Float32Array(g.pos.length),q=new Float32Array(g.pos.length);
  if(m){const[X,Y,Z,O]=m,s=V.len(X);const f=V.dot(V.cross(X,Y),Z)<0;for(let i=0;i<c;i++){const a=g.pos[i*3],b=g.pos[i*3+1],d=g.pos[i*3+2],e=g.nor[i*3],h=g.nor[i*3+1],k=g.nor[i*3+2];for(let j=0;j<3;j++){p[i*3+j]=X[j]*a+Y[j]*b+Z[j]*d+O[j];q[i*3+j]=(X[j]*e+Y[j]*h+Z[j]*k)/s}}if(f)console.log('matriz reflejada')}
  else{p.set(g.pos);q.set(g.nor)}
  this.P.push(p);this.N.push(q);this.M.push([mat,light,c/3]);this.n+=c/3}
 light(p,u,v,e){if(!e)return; // paralelogramo que emite hacia u×v
  const id=this.lights.length;this.lights.push([p,u,v,e]);const n=V.norm(V.cross(u,v)),a=p,b=V.add(p,u),c=V.add(b,v),d=V.add(p,v);
  this.add({pos:new Float32Array([...a,...b,...c,...a,...c,...d]),nor:new Float32Array([...n,...n,...n,...n,...n,...n])},null,0,id)}
}
function tex(gl,w,h,d){const t=gl.createTexture();gl.bindTexture(gl.TEXTURE_2D,t);gl.texImage2D(gl.TEXTURE_2D,0,gl.RGBA32F,w,h,0,gl.RGBA,gl.FLOAT,d);for(const k of[gl.TEXTURE_MIN_FILTER,gl.TEXTURE_MAG_FILTER])gl.texParameteri(gl.TEXTURE_2D,k,gl.NEAREST);return t}
export function build(sc){
 const n=sc.n,P=new Float32Array(n*9),Q=new Float32Array(n*9),mt=new Int32Array(n),lt=new Int32Array(n);let k=0;
 for(let i=0;i<sc.P.length;i++){P.set(sc.P[i],k*9);Q.set(sc.N[i],k*9);const[m,l,c]=sc.M[i];mt.fill(m,k,k+c);lt.fill(l,k,k+c);k+=c}
 const lo=new Float32Array(n*3),hi=new Float32Array(n*3),ce=new Float32Array(n*3);for(let i=0;i<n;i++)for(let j=0;j<3;j++){const a=P[i*9+j],b=P[i*9+3+j],c=P[i*9+6+j];lo[i*3+j]=Math.min(a,b,c);hi[i*3+j]=Math.max(a,b,c);ce[i*3+j]=(lo[i*3+j]+hi[i*3+j])/2}
 const ix=new Uint32Array(n);for(let i=0;i<n;i++)ix[i]=i;const nodes=[];const B=16;
 const rec=(s,e)=>{const id=nodes.length;const a=[1e30,1e30,1e30],b=[-1e30,-1e30,-1e30],ca=[1e30,1e30,1e30],cb=[-1e30,-1e30,-1e30];
  for(let i=s;i<e;i++){const t=ix[i]*3;for(let j=0;j<3;j++){if(lo[t+j]<a[j])a[j]=lo[t+j];if(hi[t+j]>b[j])b[j]=hi[t+j];if(ce[t+j]<ca[j])ca[j]=ce[t+j];if(ce[t+j]>cb[j])cb[j]=ce[t+j]}}
  const nd={a,b,l:s,c:e-s};nodes.push(nd);if(e-s<=3)return id;
  let best=1e30,bx=-1,bs=0;for(let x=0;x<3;x++){const w=cb[x]-ca[x];if(w<1e-9)continue;const cnt=new Int32Array(B),bl=new Float64Array(B*3).fill(1e30),bh=new Float64Array(B*3).fill(-1e30);
   for(let i=s;i<e;i++){const t=ix[i]*3;const q=Math.min(B-1,((ce[t+x]-ca[x])/w*B)|0);cnt[q]++;for(let j=0;j<3;j++){if(lo[t+j]<bl[q*3+j])bl[q*3+j]=lo[t+j];if(hi[t+j]>bh[q*3+j])bh[q*3+j]=hi[t+j]}}
   const ar=(l,h)=>{const u=h[0]-l[0],v=h[1]-l[1],z=h[2]-l[2];return u<0?0:u*v+v*z+z*u};const R=new Float64Array(B);let l=[1e30,1e30,1e30],h=[-1e30,-1e30,-1e30],c=0;
   for(let q=B-1;q>0;q--){for(let j=0;j<3;j++){l[j]=Math.min(l[j],bl[q*3+j]);h[j]=Math.max(h[j],bh[q*3+j])}c+=cnt[q];R[q]=c*ar(l,h)}
   l=[1e30,1e30,1e30];h=[-1e30,-1e30,-1e30];c=0;for(let q=0;q<B-1;q++){for(let j=0;j<3;j++){l[j]=Math.min(l[j],bl[q*3+j]);h[j]=Math.max(h[j],bh[q*3+j])}c+=cnt[q];if(!c||c==e-s)continue;const v=c*ar(l,h)+R[q+1];if(v<best){best=v;bx=x;bs=ca[x]+w*(q+1)/B}}}
  let m;if(bx<0)m=(s+e)>>1;else{let i=s,j=e-1;const x=bx,w=cb[x]-ca[x],cut=Math.round((bs-ca[x])/w*B);while(i<=j){const q=Math.min(B-1,((ce[ix[i]*3+x]-ca[x])/w*B)|0);if(q<cut)i++;else{const t=ix[i];ix[i]=ix[j];ix[j]=t;j--}}m=i;if(m==s||m==e)m=(s+e)>>1}
  nd.c=0;rec(s,m);nd.l=rec(m,e);return id};
 rec(0,n);
 const H=Math.ceil(n*6/2048),D=new Float32Array(2048*H*4);for(let i=0;i<n;i++){const t=ix[i]*9,o=i*24;for(let j=0;j<3;j++){D[o+j]=P[t+j];D[o+4+j]=P[t+3+j]-P[t+j];D[o+8+j]=P[t+6+j]-P[t+j];D[o+12+j]=Q[t+j];D[o+16+j]=Q[t+3+j];D[o+20+j]=Q[t+6+j]}D[o+3]=mt[ix[i]];D[o+7]=lt[ix[i]]}
 const h2=Math.ceil(nodes.length*2/2048),E=new Float32Array(2048*h2*4);nodes.forEach((q,i)=>{E.set([...q.a,q.l,...q.b,q.c],i*8)});
 return{D,H,E,h2,n}}
export function engine(cv,W,H){
 cv.width=W;cv.height=H;const gl=cv.getContext('webgl2',{antialias:false});gl.getExtension('EXT_color_buffer_float');gl.getExtension('EXT_float_blend');
 const sh=(t,s)=>{const x=gl.createShader(t);gl.shaderSource(x,s);gl.compileShader(x);if(!gl.getShaderParameter(x,gl.COMPILE_STATUS))throw gl.getShaderInfoLog(x);return x};
 const p=gl.createProgram();gl.attachShader(p,sh(gl.VERTEX_SHADER,`#version 300 es
 void main(){vec2 v=vec2(gl_VertexID==1?3.:-1.,gl_VertexID==2?3.:-1.);gl_Position=vec4(v,0,1);}`));gl.attachShader(p,sh(gl.FRAGMENT_SHADER,FS));gl.linkProgram(p);if(!gl.getProgramParameter(p,gl.LINK_STATUS))throw gl.getProgramInfoLog(p);
 const acc=tex(gl,W,H,null),fb=gl.createFramebuffer();gl.bindFramebuffer(gl.FRAMEBUFFER,fb);gl.framebufferTexture2D(gl.FRAMEBUFFER,gl.COLOR_ATTACHMENT0,gl.TEXTURE_2D,acc,0);
 const U=n=>gl.getUniformLocation(p,n);let T=[],fr=0,cx;const one=new Float32Array(4),TS=360;
 const load=sc=>{T.forEach(t=>gl.deleteTexture(t));const b=build(sc);
 const M=new Float32Array(sc.mats.length*8);sc.mats.forEach((m,i)=>M.set([...m.c,m.r,m.f,m.m,m.t,m.p||0],i*8));
 const nl=sc.lights.length,Lx=new Float32Array(Math.max(nl,1)*16);sc.lights.forEach((l,i)=>Lx.set([...l[0],l.meta?l.meta[0]:0,...l[1],l.meta?l.meta[1]:0,...l[2],l.meta?l.meta[2]:0,...l[3],0],i*16));
 gl.activeTexture(gl.TEXTURE0);T=[tex(gl,2048,b.H,b.D),tex(gl,2048,b.h2,b.E),tex(gl,2,sc.mats.length,M),tex(gl,4,Math.max(nl,1),Lx)];
 gl.useProgram(p);['uTri','uNode','uMat','uLight'].forEach((u,i)=>{gl.activeTexture(gl.TEXTURE0+i);gl.bindTexture(gl.TEXTURE_2D,T[i]);gl.uniform1i(gl.getUniformLocation(p,u),i)});
 const c=sc.cam;const f=V.norm(V.sub(c.to,c.from)),r=V.norm(V.cross(f,c.up||[0,0,1])),u=V.cross(r,f),tan=Math.tan(c.fov*Math.PI/360);
 gl.uniform3fv(U('uCam'),c.from);gl.uniform3fv(U('uR'),r);gl.uniform3fv(U('uU'),u);gl.uniform3fv(U('uF'),f);gl.uniform2f(U('uRes'),W,H);gl.uniform1f(U('uTan'),tan);gl.uniform1f(U('uAp'),c.ap||0);gl.uniform1f(U('uFocus'),c.focus||V.len(V.sub(c.to,c.from)));gl.uniform1i(U('uNL'),nl);gl.uniform1i(U('uNK'),sc.keys||0);gl.uniform1i(U('uM'),sc.ris||8);gl.uniform1f(U('uVis'),sc.vis??1);gl.uniform1i(U('uMaxB'),sc.maxb||6);gl.uniform1i(U('uMode'),sc.mode||0);gl.uniform3fv(U('uEnv'),sc.env||[0,0,0]);gl.uniform1f(U('uClamp'),sc.clamp||6);gl.uniform1f(U('uGain'),sc.gain??1);gl.uniform1i(U('uScr'),4);gl.activeTexture(gl.TEXTURE4);gl.bindTexture(gl.TEXTURE_2D,scr);
 gl.disable(gl.SCISSOR_TEST);gl.viewport(0,0,W,H);gl.clearColor(0,0,0,0);gl.clear(gl.COLOR_BUFFER_BIT);gl.enable(gl.BLEND);gl.blendFunc(gl.ONE,gl.ONE);gl.enable(gl.SCISSOR_TEST);
 fr=0;cx={c,f,r,u,tan};return{tris:b.n,lights:nl}};
 const scr=gl.createTexture();gl.activeTexture(gl.TEXTURE4);gl.bindTexture(gl.TEXTURE_2D,scr);gl.texImage2D(gl.TEXTURE_2D,0,gl.RGBA,1,1,0,gl.RGBA,gl.UNSIGNED_BYTE,new Uint8Array([0,0,0,255]));gl.texParameteri(gl.TEXTURE_2D,gl.TEXTURE_MIN_FILTER,gl.LINEAR);
 const emit=(sc,es)=>{const act=[],Lx=new Float32Array(sc.lights.length*16);sc.lights.forEach((l,i)=>{const e=es[i];if(e[0]+e[1]+e[2]>0)act.push(i);Lx.set([...l[0],l.meta?l.meta[0]:0,...l[1],l.meta?l.meta[1]:0,...l[2],l.meta?l.meta[2]:0,...e,0],i*16)});
 gl.useProgram(p);gl.activeTexture(gl.TEXTURE3);gl.bindTexture(gl.TEXTURE_2D,T[3]);gl.texImage2D(gl.TEXTURE_2D,0,gl.RGBA32F,4,sc.lights.length,0,gl.RGBA,gl.FLOAT,Lx);gl.uniform1i(U('uNL'),act.length);if(act.length)gl.uniform1iv(U('uAct'),act);
 gl.uniform1i(U('uMode'),sc.mode||0);gl.uniform1i(U('uMaxB'),sc.maxb||6);gl.disable(gl.SCISSOR_TEST);gl.clear(gl.COLOR_BUFFER_BIT);gl.enable(gl.SCISSOR_TEST);fr=0};
 return{load,emit,
  screen(img){gl.activeTexture(gl.TEXTURE4);gl.bindTexture(gl.TEXTURE_2D,scr);gl.pixelStorei(gl.UNPACK_FLIP_Y_WEBGL,true);gl.texImage2D(gl.TEXTURE_2D,0,gl.RGBA,gl.RGBA,gl.UNSIGNED_BYTE,img);gl.pixelStorei(gl.UNPACK_FLIP_Y_WEBGL,false)},
  spp(n,R=[0,0,W,H]){const X0=R[0],Y0=H-R[1]-R[3],X1=X0+R[2],Y1=Y0+R[3];for(let i=0;i<n;i++){gl.uniform1i(U("uFrame"),++fr+(this.seed||0));for(let y=Y0;y<Y1;y+=TS)for(let x=X0;x<X1;x+=TS){gl.scissor(x,y,Math.min(TS,X1-x),Math.min(TS,Y1-y));gl.drawArrays(gl.TRIANGLES,0,3);gl.readPixels(x,y,1,1,gl.RGBA,gl.FLOAT,one)}}return fr},
  step(ms){const t0=performance.now();do{gl.uniform1i(U('uFrame'),++fr);for(let y=0;y<H;y+=TS)for(let x=0;x<W;x+=TS){gl.scissor(x,y,TS,TS);gl.drawArrays(gl.TRIANGLES,0,3);gl.readPixels(x,y,1,1,gl.RGBA,gl.FLOAT,one)}}while(performance.now()-t0<ms);return fr},
  read(R=[0,0,W,H]){const w0=R[2],h0=R[3],d=new Float32Array(w0*h0*4);gl.readPixels(R[0],H-R[1]-h0,w0,h0,gl.RGBA,gl.FLOAT,d);const o=new Float32Array(w0*h0*3);for(let y=0;y<h0;y++)for(let x=0;x<w0;x++){const a=((h0-1-y)*w0+x)*4,e=(y*w0+x)*3,w=d[a+3];o[e]=d[a]/w;o[e+1]=d[a+1]/w;o[e+2]=d[a+2]/w}return o},
  project(q){const{c,f,r,u,tan}=cx;const d=V.sub(q,c.from),z=V.dot(d,f);return[(V.dot(d,r)/z/tan*H/W*.5+.5),(.5-V.dot(d,u)/z/tan*.5)]}}}
