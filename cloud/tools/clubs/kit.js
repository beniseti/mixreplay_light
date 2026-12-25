// Piezas: STL reales + formas auxiliares. mm en las piezas, m en la escena.
import{V}from'./pt.js';
const F=Math.PI/180;
export function crease(pos,deg=28){const n=pos.length/9,fn=new Float32Array(n*3),nor=new Float32Array(pos.length),map=new Map(),cs=Math.cos(deg*F);
 for(let i=0;i<n;i++){const p=j=>[pos[i*9+j*3],pos[i*9+j*3+1],pos[i*9+j*3+2]];const c=V.cross(V.sub(p(1),p(0)),V.sub(p(2),p(0)));fn.set(c,i*3);for(let j=0;j<3;j++){const k=p(j).map(v=>Math.round(v*200)).join();(map.get(k)||map.set(k,[]).get(k)).push(i)}}
 for(let i=0;i<n;i++){const f=[fn[i*3],fn[i*3+1],fn[i*3+2]],fu=V.norm(f);for(let j=0;j<3;j++){const k=[0,1,2].map(q=>Math.round(pos[i*9+j*3+q]*200)).join();let s=[0,0,0];for(const t of map.get(k)){const g=[fn[t*3],fn[t*3+1],fn[t*3+2]];if(V.dot(V.norm(g),fu)>cs)s=V.add(s,g)}s=V.len(s)>0?V.norm(s):fu;nor.set(s,i*9+j*3)}}
 return{pos,nor}}
const cache={};
export async function stl(p){if(cache[p])return cache[p];const b=await(await fetch('/stl/'+p+'.stl')).arrayBuffer(),d=new DataView(b),n=d.getUint32(80,true),a=new Float32Array(n*9);for(let i=0;i<n;i++)for(let j=0;j<9;j++)a[i*9+j]=d.getFloat32(84+i*50+12+j*4,true);const g=crease(a);let hy=-1e9;for(let i=1;i<a.length;i+=3)hy=Math.max(hy,a[i]);g.hy=hy;return cache[p]=g}
const E='2_estructura/',D='3_difusores/';
export const NAMES=['vertical','vertical_final','vertical_base_v2','tapon_vertical','tapon_vertical_cable','gancho','gancho_bridas','gancho_inclinable_15','gancho_inclinable_30','manguito_union','curva22_derecha','curva22_izquierda','curva45_derecha','curva45_izquierda','curva90_derecha','curva90_izquierda','esquina90_derecha','esquina90_izquierda'];
export const S={};
export async function loadAll(){for(const n of NAMES)S[n]=await stl(E+n);for(const n of['recto','medio','medio_final'])S['dif_'+n]=await stl(D+'difusor_solape_'+n)}
// marco: {o,x,y,z} en m, ejes unitarios; pt(marco,[mm]) → mundo
export const frame=(o,x,z)=>{x=V.norm(x);z=V.norm(z);return{o,x,y:V.cross(z,x),z}};
export const pt=(f,p)=>[0,1,2].map(i=>f.o[i]+(f.x[i]*p[0]+f.y[i]*p[1]+f.z[i]*p[2])/1000);
export const dir=(f,p)=>[0,1,2].map(i=>f.x[i]*p[0]+f.y[i]*p[1]+f.z[i]*p[2]);
export const move=(f,p)=>({...f,o:pt(f,p)});
export const rotX=(f,a)=>{const c=Math.cos(a),s=Math.sin(a);return{o:f.o,x:f.x,y:V.add(V.mul(f.y,c),V.mul(f.z,s)),z:V.add(V.mul(f.z,c),V.mul(f.y,-s))}};
// matriz de un STL: M(marco, ejes del STL en el marco, origen del STL en el marco [mm])
const mat=(f,ax,o)=>[...ax.map(a=>V.mul(dir(f,a),.001)),pt(f,o)];
export function piece(sc,f,name,m){sc.tally(name);const g=S[name];const iz=name.endsWith('izquierda');sc.add(g,mat(f,[[1,0,0],[0,1,0],[0,0,1]],[0,iz?-(g.hy-9.85):-9.85,0]),m)}
// camino del eje de cada módulo: punto y tangente a distancia s
const TURN={curva22:22.5,curva45:45,curva90:90};
export function path(name,s){const k=name.split('_'),sg=k[1]=='izquierda'?-1:1;if(k[0]=='esquina90')return s<=75?[[s,0],[1,0]]:[[75,sg*(s-75)],[0,sg]];if(!TURN[k[0]])return[[s,0],[1,0]];const R=150/(TURN[k[0]]*F),a=s/R;return[[R*Math.sin(a),sg*R*(1-Math.cos(a))],[Math.cos(a),sg*Math.sin(a)]]}
export function next(f,name){const[p,t]=path(name,150);return{o:pt(f,[p[0],p[1],0]),x:dir(f,[t[0],t[1],0]),z:f.z,y:V.cross(f.z,dir(f,[t[0],t[1],0]))}}
// luz del difusor de un módulo; col(i) = color del píxel i (3 por módulo, 5 cm cada uno)
export function glow(sc,f,name,col,from=0){const cv=!!TURN[name.split('_')[0]],sub=cv?2:1,co=name.startsWith('esquina');for(let p=0;p<3;p++)for(let q=0;q<sub;q++){let a=p*50+q*50/sub,b=a+50/sub;const seg=(a,b,e0=0,e1=0)=>{let[A,ta]=path(name,a),[B,tb]=path(name,b);if(co){if(Math.abs(a-75)<.01)ta=[0,Math.sign(path(name,150)[0][1])];if(Math.abs(b-75)<.01)tb=[1,0];A=[A[0]-ta[0]*e0,A[1]-ta[1]*e0];B=[B[0]+tb[0]*e1,B[1]+tb[1]*e1]}
   const h=6.7,z=17.4,c=pt(f,[A[0]+ta[1]*h,A[1]-ta[0]*h,z]),d=pt(f,[B[0]+tb[1]*h,B[1]-tb[0]*h,z]),e=pt(f,[A[0]-ta[1]*h,A[1]+ta[0]*h,z]);sc.light(c,V.sub(d,c),V.sub(e,c),col(p))};
  if(co&&a<75&&b>75){seg(a,75,0,6.7);seg(75,b,-6.7,0)}else seg(a,b)}}
export const hook=(sc,f,s,m,off=0)=>{sc.tally('gancho');const g=move(f,[s,off,0]);sc.add(S.gancho,mat(g,[[0,1,0],[0,0,1],[1,0,0]],[-6,-11.8,-18.95]),m)};// cable (Ø4) a 14,55 mm sobre la espalda
export const HOOK_H=18.95-4.4;
export const tilt=(sc,f,s,m,k)=>{sc.tally('gancho_inclinable_'+k);const n=k==30?'gancho_inclinable_30':'gancho_inclinable_15',c=k==30?20.25:13.2;sc.add(S[n],mat(move(f,[s,0,0]),[[0,-1,0],[0,0,-1],[1,0,0]],[-6,c,21.3]),m)};
export const TILT={30:{y:14,h:38.09-21.3,a:Math.atan2(14,38.09-11.5)},15:{y:5.72,h:35.19-21.3,a:Math.atan2(5.72,35.19-11.5)}};
export const strap=(sc,f,s,m)=>sc.tally('gancho_bridas')||sc.add(S.gancho_bridas,mat(move(f,[s,0,0]),[[0,-1,0],[0,0,-1],[1,0,0]],[-10,11.8,21.3]),m);
export const sleeve=(sc,f,s,m)=>sc.tally('manguito_union')||sc.add(S.manguito_union,mat(move(f,[s,0,0]),[[0,1,0],[0,0,1],[1,0,0]],[-30,-12.3,-2.42]),m);
export const cap=(sc,f,end,m,cable,gap=0)=>{sc.tally(cable?'tapon_vertical_cable':'tapon_vertical');const g=S[cable?'tapon_vertical_cable':'tapon_vertical'];end?sc.add(g,mat(f,[[0,-1,0],[0,0,1],[-1,0,0]],[end+1.6+gap,9.85,0]),m):sc.add(g,mat(f,[[0,1,0],[0,0,1],[1,0,0]],[-1.6-gap,-9.85,0]),m)};
export const base=(sc,f,m,gap=0)=>sc.tally('vertical_base_v2')||sc.add(S.vertical_base_v2,mat(f,[[0,-1,0],[0,0,-1],[1,0,0]],[-28-gap,80,9.8+79.77]),m);
export const diffuser=(sc,f,s,kind,m,lift=0)=>sc.add(S['dif_'+kind],mat(move(f,[s,0,lift]),[[1,0,0],[0,1,0],[0,0,1]],[0,-8.2,15.2]),m);
// marco de una columna de pie en (x,y) del suelo a la altura z, LEDs hacia `face`
export const standing=(p,face)=>{const x=[0,0,1],z=V.norm(face);const f={o:[...p],x,y:V.cross(z,x),z};return move(f,[28,0,-9.8])};
export const hanging=(cable,x,h=HOOK_H)=>{const f=frame(cable,x,[0,0,-1]);return move(f,[0,0,h])};
// ---------- formas auxiliares (coordenadas de mundo en m)
export function quad(sc,a,b,c,d,m){const n=V.norm(V.cross(V.sub(b,a),V.sub(d,a)));sc.add({pos:new Float32Array([...a,...b,...c,...a,...c,...d]),nor:new Float32Array([...n,...n,...n,...n,...n,...n])},null,m)}
export function box(sc,c,s,m,rot=0){const cs=Math.cos(rot),sn=Math.sin(rot),P=(x,y,z)=>{x*=s[0]/2;y*=s[1]/2;z*=s[2]/2;return[c[0]+x*cs-y*sn,c[1]+x*sn+y*cs,c[2]+z]};const q=(a,b,d,e)=>quad(sc,P(...a),P(...b),P(...d),P(...e),m);
 q([-1,-1,1],[1,-1,1],[1,1,1],[-1,1,1]);q([-1,1,-1],[1,1,-1],[1,-1,-1],[-1,-1,-1]);q([-1,-1,-1],[1,-1,-1],[1,-1,1],[-1,-1,1]);q([1,1,-1],[-1,1,-1],[-1,1,1],[1,1,1]);q([1,-1,-1],[1,1,-1],[1,1,1],[1,-1,1]);q([-1,1,-1],[-1,-1,-1],[-1,-1,1],[-1,1,1])}
export function tube(sc,pts,r,m,seg=16,caps=true){const P=[],N=[];const n=pts.length;let t=V.norm(V.sub(pts[1],pts[0])),u=V.norm(V.cross(t,Math.abs(t[2])>.9?[1,0,0]:[0,0,1]));const ring=[];const R=Array.isArray(r)?r:pts.map(()=>r);
 for(let i=0;i<n;i++){const a=pts[Math.max(0,i-1)],b=pts[Math.min(n-1,i+1)];t=V.norm(V.sub(b,a));u=V.norm(V.sub(u,V.mul(t,V.dot(u,t))));const w=V.cross(t,u);const c=[];for(let k=0;k<=seg;k++){const h=k/seg*2*Math.PI,d=V.add(V.mul(u,Math.cos(h)),V.mul(w,Math.sin(h)));c.push([V.add(pts[i],V.mul(d,R[i])),d])}c.t=t;ring.push(c)}
 for(let i=0;i<n-1;i++)for(let k=0;k<seg;k++){const a=ring[i][k],b=ring[i][k+1],c=ring[i+1][k+1],d=ring[i+1][k];for(const v of[a,b,c,a,c,d]){P.push(...v[0]);N.push(...v[1])}}
 if(caps)for(const[i,s]of[[0,-1],[n-1,1]]){const nn=V.mul(ring[i].t,s);for(let k=0;k<seg;k++){for(const v of[pts[i],ring[i][k][0],ring[i][k+1][0]]){P.push(...v);N.push(...nn)}}}
 sc.add({pos:new Float32Array(P),nor:new Float32Array(N)},null,m)}
export const cyl=(sc,a,b,r,m,seg=40)=>tube(sc,[a,b],r,m,seg);
export function torus(sc,c,ax,R,r,m){const n=V.norm(ax),u=V.norm(V.cross(n,Math.abs(n[2])>.9?[1,0,0]:[0,0,1])),w=V.cross(n,u);const p=[];for(let i=0;i<=40;i++){const h=i/40*2*Math.PI;p.push(V.add(c,V.add(V.mul(u,R*Math.cos(h)),V.mul(w,R*Math.sin(h)))))}tube(sc,p,r,m,12,false)}
export function curve(pts,k=14){const o=[];for(let i=0;i<pts.length-1;i++){const a=pts[Math.max(0,i-1)],b=pts[i],c=pts[i+1],d=pts[Math.min(pts.length-1,i+2)];for(let j=0;j<k;j++){const t=j/k;o.push([0,1,2].map(q=>.5*(2*b[q]+(c[q]-a[q])*t+(2*a[q]-5*b[q]+4*c[q]-d[q])*t*t+(3*b[q]-a[q]-3*c[q]+d[q])*t*t*t)))}}o.push(pts[pts.length-1]);return o}
// tira LED WS2811 (12 mm de ancho) dentro de la columna: de s0 a s1
export function ledstrip(sc,f,s0,s1,M,lift=0,on=null){const z=6.9+lift;const g=(x,y,zz,sx,sy,sz,m)=>{const c=pt(f,[x,y,zz]);const A=V.mul(f.x,sx/2000),B=V.mul(f.y,sy/2000),C=V.mul(f.z,sz/2000);const P=(i,j,k)=>V.add(c,V.add(V.mul(A,i),V.add(V.mul(B,j),V.mul(C,k))));const q=(a,b,d,e)=>quad(sc,P(...a),P(...b),P(...d),P(...e),m);q([-1,-1,1],[1,-1,1],[1,1,1],[-1,1,1]);q([-1,1,-1],[1,1,-1],[1,-1,-1],[-1,-1,-1]);q([-1,-1,-1],[1,-1,-1],[1,-1,1],[-1,-1,1]);q([1,1,-1],[-1,1,-1],[-1,1,1],[1,1,1]);q([1,-1,-1],[1,1,-1],[1,1,1],[1,-1,1]);q([-1,1,-1],[-1,-1,-1],[-1,-1,1],[-1,1,1])};
 g((s0+s1)/2,0,z,s1-s0,12,.35,M.fr4);let i=0;for(let x=s0+8.33;x<s1;x+=16.667,i++){g(x,0,z+.9,5,5,1.6,M.led);if(on){const c=pt(f,[x-2,-2,z+1.75]);sc.light(c,V.mul(f.x,.004),V.mul(f.y,.004),on(Math.floor(i/3)))}else g(x,0,z+1.72,3.6,3.6,.06,M.phos);if(i%3==1)g(x+8.3,0,z+.6,4.9,3.9,1,M.chip);else g(x+8.3,2.5,z+.35,2,1.2,.5,M.chip);if(i%3==2){for(const y of[-3.6,0,3.6])g(x+8.33,y,z+.2,3.4,2,.08,M.cu)}}}

// luz de estudio: rectángulo en p que mira a t
export function key(sc,p,t,w,h,e){const n=V.norm(V.sub(t,p)),u=V.norm(V.cross(n,Math.abs(n[2])>.98?[0,1,0]:[0,0,1])),v=V.cross(n,u);sc.light(V.sub(p,V.add(V.mul(u,w/2),V.mul(v,h/2))),V.mul(u,w),V.mul(v,h),e);sc.keys=(sc.keys||0)+1}
