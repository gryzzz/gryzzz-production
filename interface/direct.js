// Aperçu direct : l'image du montage dessinée dans la page (WebGL2), sans attendre le moteur.
// Les formules suivent moteur/rendu.py, effets.py, avance.py et studio.py : le rendu exact doit pouvoir prendre la place sans saut.
import {E,FPS,quand,dit,borne,ratio,valeur,instant,rush} from './etat.js';
import {tables} from './couleur.js';
const toile=document.createElement('canvas');let gl=null,mort=false,P={},etages=[],vide=null,noise=null;
const manque={source:false,lut:false,sprite:false,post:false};
export const possible=()=>!!gl&&!manque.source;
/* ---------- Programmes ---------- */
const TETE=`#version 300 es
precision highp float;precision highp int;precision highp sampler3D;in vec2 uv;out vec4 O;uniform vec2 R;
float al(vec2 p){return fract(sin(dot(p,vec2(12.9898,78.233)))*43758.5453);}
vec2 refl(vec2 q){q=abs(mod(q,2.));return min(q,2.-q);}
vec2 inv(vec2 r,float a,float s){float c=cos(a),d=sin(a);return vec2(c*r.x-d*r.y,d*r.x+c*r.y)/s;}
float vig(vec2 u){float d=length(vec2((u.x-.5)*1.25,(u.y-.5)*1.15));return 1.-.62*pow(clamp((d-.3)/.5,0.,1.),1.5);}
`;
const SRC={
// recadrage, bords, miroir, rotation
geo:`uniform sampler2D S;uniform vec4 C;uniform int mode;uniform vec4 D;uniform vec2 rot;uniform int mir;uniform vec2 T;
void main(){vec2 p=uv*R;if(rot.x!=0.)p=inv(p-R*.5,-rot.x,rot.y)+R*.5;vec2 q=refl(p/R);if(mir==1)q.x=1.-q.x;float e=max(0.,log2(length(T*C.zw/R)/1.6));
if(mode==0){O=vec4(textureLod(S,C.xy+q*C.zw,e).rgb,1.);return;}
if(mode==1){float g=D.x,x=(q.x*R.x-g)/(R.x-2.*g);vec2 z=vec2(refl(vec2(x,0.)).x,q.y);vec3 n=textureLod(S,C.xy+z*C.zw,e).rgb;if(x>=0.&&x<=1.){float m=smoothstep(0.,.05,x)*smoothstep(0.,.05,1.-x);n*=1.;O=vec4(mix(n*.8,n,m),1.);return;}
vec3 b=vec3(0.);for(int i=0;i<9;i++)b+=textureLod(S,C.xy+refl(z+(vec2(i%3,i/3)-1.)*.03)*C.zw,3.4).rgb/9.;O=vec4(b*.62,1.);return;}
vec2 a=(q-.5)/D.xy+.5;if(a.x>=0.&&a.x<=1.&&a.y>=0.&&a.y<=1.){O=vec4(textureLod(S,C.xy+a*C.zw,e).rgb,1.);return;}
if(mode==3){O=vec4(0.,0.,0.,1.);return;}vec2 k=(q-.5)*D.zw+.5;vec3 b=vec3(0.);for(int i=0;i<25;i++){vec2 o=(vec2(i%5,i/5)-2.)*.011;b+=textureLod(S,C.xy+clamp(k+o,0.,1.)*C.zw,4.2).rgb/25.;}O=vec4(b*.62,1.);}`,
// zoom, glissades, aspiration, tourbillon, torsion
une:`uniform sampler2D S;uniform vec4 A;uniform int mode;uniform vec4 M;uniform float tor,g;
vec2 un(vec2 p,float z,vec2 d,float r){return inv(p-R*.5-d,r,z)+R*.5;}
vec3 lit(vec2 p){p=un(p,A.x,A.yz,A.w);vec2 q=refl(p/R);if(tor!=0.){float v=q.y;q+=vec2(sin(v*6.9115+.6)*tor*.055*(1.-v*.55),-exp(-pow((q.x-.5)/.55,2.))*tor*.05);q=refl(q);}return texture(S,q).rgb;}
void main(){vec2 p=uv*R;vec3 c=vec3(0.);
if(mode==1){float w=0.;for(int i=-8;i<=8;i++){float t=float(i)/8.,k=t<0.?1.+t:1.-t;k=min(1.,k*1.5);c+=lit(refl((p-vec2(0.,M.x*R.y+t*M.y*.75*R.y))/R)*R)*k;w+=k;}c/=w;}
else if(mode==2){for(int i=0;i<12;i++)c+=lit(un(p,M.y*(1.+M.x*float(i)/11.),vec2(0.),0.))/12.;}
else if(mode==3){for(int i=0;i<16;i++){vec2 q=un(p,M.y*(1.+.015*float(i)),vec2(0.),M.x*float(i)/15.);c+=lit(un(q,1.,vec2(0.),M.z))/16.;}}
else c=lit(p);O=vec4(min(vec3(1.),c*g),1.);}`,
flou:`uniform sampler2D S;uniform vec2 d;uniform float r;uniform float g;void main(){vec3 c=vec3(0.);float w=0.,l=max(0.,log2(r/5.));for(int i=-10;i<=10;i++){float t=float(i)/10.,k=1.-abs(t);c+=textureLod(S,refl(uv+d*t*r*2./R),l).rgb*k;w+=k;}O=vec4(min(vec3(1.),c/w*g),1.);}`,
// couleur : table 3D du moteur (style, LUT), puis réglages de la main, netteté, bords, grain, flash, lumières
coul:`uniform sampler2D S,T;uniform sampler3D B;uniform int base;uniform float sat,net,vi,gr,force,k,fl,op;uniform vec3 mu,ad;uniform vec2 fu;uniform sampler2D F;
vec3 co(vec3 c){if(base==1)c=texture(B,(c*32.+.5)/33.).rgb;c=(c*255.+.5)/256.;c=vec3(texture(T,vec2(c.r,.5)).r,texture(T,vec2(c.g,.5)).g,texture(T,vec2(c.b,.5)).b);if(sat!=1.){float y=dot(c,vec3(.299,.587,.114));c=clamp(y+(c-y)*sat,0.,1.);}return c;}
vec3 fuite(float X,float y){vec3 s=vec3(0.);float h=R.y/R.x;vec3 q[3]=vec3[3](vec3(.55,.15,.2),vec3(.75,.62,.3),vec3(1.25,.3,.24)),c[3]=vec3[3](vec3(30.,95.,255.),vec3(40.,48.,150.),vec3(25.,110.,235.));for(int i=0;i<3;i++){float d=length(vec2(X-q[i].x,(y-q[i].y)*h))/q[i].z;s+=exp(-(d-.8)*(d-.8)*14.)*c[i]*.55*clamp(1.6-abs(X-q[i].x)*4.,0.,1.)+exp(-d*d*2.2)*c[i]*.3;}return min(s,255.)/255.*.9;}
void main(){vec3 o=texture(S,uv).rgb,c=co(o);if(net>0.){vec3 b=c*.2042;vec2 e=1./R;for(int i=0;i<8;i++){vec2 d=vec2[8](vec2(1,0),vec2(-1,0),vec2(0,1),vec2(0,-1),vec2(1,1),vec2(-1,1),vec2(1,-1),vec2(-1,-1))[i];b+=co(texture(S,refl(uv+d*e)).rgb)*(i<4?.1238:.0751);}c=c+(c-b)*net;}
float v=vig(uv);if(force>0.){vec3 h=vec3(0.);for(int i=0;i<16;i++){float a=float(i)*2.4,r=sqrt(float(i)+.5)*.25;h+=max(vec3(0.),co(textureLod(S,refl(uv+vec2(cos(a),sin(a))*r*R.y*.05/R),3.5).rgb)*vig(uv)-.49)/16.;}c=c*(1.-force*(1.-v))+h*force;}
c*=1.-vi*(1.-v);if(gr>0.){float a=al(floor(uv*R)+vec2(k*37.,k*23.)),b=al(floor(uv*R)*1.7+vec2(k*11.,3.));c+=(a+b-1.)*gr;}
if(fu.x>0.)c+=fuite(uv.x+(.15+.7*fu.x)*.98,uv.y);if(fu.y>0.)c+=fuite(2.-(uv.x+(.85-.7*fu.y)*.98),uv.y).bgr;
if(fl>0.){vec3 x=co(textureLod(S,uv,2.).rgb);c=mix(c,min(vec3(1.),vec3(38.,78.,205.)/255.+x*vec3(5.6,5.2,3.)),fl);}c=clamp(c*mu+ad,0.,1.);O=vec4(op<1.?mix(texture(S,uv).rgb,c,op):c,1.);}`,
effet:`uniform sampler2D S;uniform int e;uniform float k,f,g;
vec3 t(vec2 q){return texture(S,refl(q)).rgb;}vec3 z(vec2 q,float s){return t((q-.5)/s+.5);}float gris(vec3 c){return dot(c,vec3(.299,.587,.114));}
vec2 stat(bool mx){float m=0.,v=0.;for(int i=0;i<49;i++){vec3 x=textureLod(S,(vec2(i%7,i/7)+.5)/7.,3.).rgb;float y=mx?max(x.r,max(x.g,x.b)):gris(x);m+=y/49.;v+=y*y/49.;}return vec2(m,sqrt(max(0.,v-m*m)));}
float bord(vec2 q,float d){vec2 p=d/R;float a=gris(textureLod(S,refl(q+vec2(p.x,0.)),1.).rgb)-gris(textureLod(S,refl(q-vec2(p.x,0.)),1.).rgb),b=gris(textureLod(S,refl(q+vec2(0.,p.y)),1.).rgb)-gris(textureLod(S,refl(q-vec2(0.,p.y)),1.).rgb);return clamp((max(abs(a),abs(b))*4.-.045)*9.,0.,1.);}
void main(){vec2 q=uv;vec3 c=t(q);float h=R.y/R.x;
if(e==1){float B=floor(k/14.),d0=floor(al(vec2(B,g))*7.),j=mod(k,14.)-d0,F=j>=0.&&j<3.+floor(4.*f)?1.:0.,s=floor(k/2.),a=f*(F>0.?1.:.16),d=.03*a*(.6+.8*al(vec2(s,g+1.)));vec2 y=q;if(F>0.){for(int i=0;i<4+int(8.*f);i++){float u=al(vec2(s+float(i)*3.1,g+2.)),l=vec4(.006,.015,.04,.08)[int(al(vec2(float(i),s))*3.99)];if(q.y>u&&q.y<u+l)y.x+=.22*f*(al(vec2(s,float(i)+7.))*2.-1.);}}c=vec3(texture(S,fract(y+vec2(d,0.))).r,texture(S,fract(y)).g,texture(S,fract(y-vec2(d,0.))).b);}
else if(e==2){float d=.007*f,l=0.;vec3 y=texture(S,q+vec2(sin(k*1.9)*.0018*f,0.)).rgb,m=vec3(0.);for(int i=-3;i<=3;i++)m+=textureLod(S,refl(q+vec2(float(i)*.05*f/4.-d*1.5,0.)),2.).rgb/7.;float u=gris(y),w=gris(m);c=u+(m-w)*(1.-.18*f);c+=(al(floor(q*R/vec2(5.,2.))+k)-.5)*.17*f+.027*f;float pas=max(2.,floor(R.y/320.+.5));l=mod(floor(q.y*R.y/pas),2.)<1.?.804:1.;c*=1.-.8*f*(1.-l);float T=mod(k*.011,1.25);if(q.y>T&&q.y<T+.045)c=c*1.1+.1*f;}
else if(e==3){float a=f*(.55+.45*sin(k*.31+g));
#define Q(u,v) (sin(k*u+g)*.6+sin(k*v+g*2.1)*.4)
vec2 p=q*R-R*.5-vec2(Q(1.9,3.1),Q(2.3,1.3))*R.x*.024*a;c=t(inv(p,radians(Q(1.5,2.7)*1.3*a),1.+.055*f)/R+.5);}
else if(e==4){float a=.006+.026*f*(.8+.2*sin(k*.25));c=vec3(z(q+vec2(a*.35,0.),1.+a*.5).r,c.g,z(q,1.+a).b);}
else if(e==5){float d=(.03+.09*f)*(.75+.25*sin(k*.22)),p=.3+.25*f;vec3 m=(z(q-vec2(d,0.),1.03)+z(q+vec2(d,0.),1.03))*.5;c=mix(c,max(c,m*.8),p);}
else if(e==6){vec3 l=vec3(0.);vec2 st=stat(true);float se=max(.353,st.x+.84*st.y)*.85;for(int i=0;i<24;i++){float a=float(i)*2.4,r=sqrt(float(i)/24.);vec3 s=max(vec3(0.),textureLod(S,refl(q+vec2(cos(a),sin(a)/h)*r*.17),4.).rgb-se)*1.7;l+=s*(1.6-r)/24.;}c=c*(1.-.12*f)+l*1.17*f;}
else if(e==7){vec2 n=floor(q*R/1.7);c+=(al(n+k*7.)+al(n*1.3-k)-1.)*.23*(.15+.75*f);}
else if(e==8){vec3 m=t(vec2(q.x>.5?1.-q.x:q.x,q.y));c=f>.97?m:mix(c,m,.35+.65*f);}
else if(e==9||e==10){float b=bord(q,1.),l=0.;for(int i=0;i<12;i++){float a=float(i)*2.4,r=sqrt(float(i)+.5)*.012;l+=bord(q+vec2(cos(a),sin(a)/h)*r,1.2)/12.;}
if(e==9)c=c*(1.-.82*f)+vec3(124.,255.,43.)/255.*l*.9*f+b*f*vec3(.65,1.,.45);else{float a=sin(q.x*3.+q.y*5.-k*.09+g)*.5+.5;vec3 n=mix(vec3(40.,235.,255.),vec3(235.,60.,255.),a)/255.;c=c*(1.-.8*f)*vec3(1.,.8,1.25)+n*l*1.7*f+n*b*f+max(0.,b-.47)*.7*f;}}
else if(e==11){float a=.5-.5*cos(6.28318*mod(k,10.)/10.);c=c*(1.-.45*f+f*.75*a*a)+.055*f*a*a;}
else if(e==12){float T=k*.16;c=t(q+vec2(sin(q.y*11.+T)*.028*f+sin(q.y*23.-T*1.4)*.009*f,sin(q.x*8.+T*1.2)*.016*f/h));}
else if(e==13){float a=exp(-mod(k,12.)/3.);c=z(q,1.+.11*f*a);if(a>=.3)c=mix(c,z(q,1.+.17*f*a),.4);}
else if(e==14){vec2 p=(q-.5)*R;float r=.5*length(R)*(.98-.14*f),d=length(p)/r,s=tan(min(d,1.4)*(.35+.72*f))/tan(.35+.72*f)/max(d,1e-4);c=t(p*s/R+.5)*clamp((1.-d)/.1+(1.-f)*2.2,0.,1.);}
else if(e==15){float m=floor(min(R.x,R.y)/(4.+6.*f)*540./min(R.x,R.y)+.5);vec2 n=max(vec2(16.),floor(m*R/min(R.x,R.y))),i=floor(q*n);vec3 s=textureLod(S,(i+.5)/n,log2(R.x/n.x)).rgb;s=s*1.75-gris(s)*.55-.047;ivec2 b=ivec2(i)&3;float o=float(((b.x^b.y)&1)*8+(b.y&1)*4+(((b.x^b.y)>>1)&1)*2+((b.y>>1)&1))/16.*.19;c=clamp(floor((s+o)*255./48.)*.2,0.,1.);}
else if(e==16){vec2 st=stat(false);float lo=max(0.,st.x-2.*st.y),y=clamp((gris(c)-lo)/max(.2,min(1.,st.x+1.25*st.y)-lo),0.,1.)*255.;vec3 x=y<70.?mix(vec3(18.,8.,30.),vec3(58.,22.,92.),y/70.):y<140.?mix(vec3(58.,22.,92.),vec3(60.,140.,70.),(y-70.)/70.):y<195.?mix(vec3(60.,140.,70.),vec3(124.,245.,43.),(y-140.)/55.):mix(vec3(124.,245.,43.),vec3(238.,255.,225.),(y-195.)/60.);c=mix(c,x/255.,min(1.,.25+f));}
else if(e==17){vec2 C=vec2(.5+.17*sin(k*.06+g),.45+.12*sin(k*.083+g*2.)),d=(q-C)*vec2(1.,h);float r=.27+.1*f,x=length(d)/r,m=clamp(1.-x*x,0.,1.);c=t(q-(q-C)*(.3+.32*f)*pow(m,.6))+smoothstep(.02,0.,abs(x-1.))*.4;}
else if(e==18){vec2 st=stat(false);float s=max(.047,st.x+.55*st.y),y=gris(textureLod(S,refl(q),1.).rgb);c=clamp((vec3(y)-s*vec3(1.06,.95,.88))/(s*vec3(.22,.20,.22)),0.,1.);}
O=vec4(clamp(c,0.,1.),1.);}`,
mix:`uniform sampler2D S,A;uniform int n;uniform float p;void main(){float e=p*p*(3.-2.*p),m=e;vec3 a=texture(A,uv).rgb,b=texture(S,uv).rgb;if(n==1||n==2){float k=p<.5?1.-min(1.,p*2.):min(1.,p*2.-1.);O=vec4((p<.5?a:b)*k+(n==2?1.-k:0.),1.);return;}
if(n==4){float x=uv.x+e;O=vec4(x<1.?texture(A,vec2(x,uv.y)).rgb:texture(S,vec2(x-1.,uv.y)).rgb,1.);return;}if(n==3)m=clamp((1.08*e-uv.x)/.08,0.,1.);if(n==5){float d=length((uv-.5)*R)-length(R)*.5*e*1.03;m=clamp(.5-d/4.,0.,1.);}O=vec4(mix(a,b,m),1.);}`,
// un calque : position, rotation, ombre, lueur, masque, fond coloré, mélange
calque:`uniform sampler2D S,I;uniform vec4 X;uniform float a,op,coin,doux,tol,ombre,lueur;uniform vec2 Ts;uniform vec4 rog;uniform int mel,add,mas,inve,cle;uniform vec3 kc;
float sdf(vec2 q,vec2 d){vec2 c=(q-.5)*d;float m=min(d.x,d.y),r=m*(.49-.16*doux);if(mas==1)return length(c)-r;if(mas==2){vec2 e=d*(.49-.16*doux);return (length(c/e)-1.)*min(e.x,e.y);}if(mas==3){vec2 e=d*(.49-.12*doux);return (abs(c.x)/e.x+abs(c.y)/e.y-1.)*min(e.x,e.y)*.7;}
if(mas==4){vec2 p=vec2(abs(c.x),-c.y)/r*1.02;p.y+=.72;p*=.62;float s=p.x+p.y>1.?length(p-vec2(.25,.75))-.3536:min(length(p-vec2(0.,1.)),length(p-.5*max(p.x+p.y,0.)))*sign(p.x-p.y);return s*r*1.5;}
if(mas==5){vec2 p=c-vec2(0.,r*.06);float t=atan(p.x,-p.y),n=mod(t+.62832,1.25664)-.62832;vec2 z=length(p)*vec2(abs(sin(n)),cos(n)),u=vec2(0.,1.)*r*1.05,v=vec2(sin(.62832),cos(.62832))*r*1.05*.42,w=v-u;return -(w.x*(z.y-u.y)-w.y*(z.x-u.x))/length(w)*-1.;}
if(mas==6){float x=(q.x-.12*(1.-q.y))*4.6,i=fract(x+.1)/4.6;return max(-i,i-.16)*d.x;}
float x=q.x-.1*(.5-q.y),D=1e3;for(int i=0;i<4;i++){float l=vec4(.82,1.,.97,.8)[i],y=clamp((q.y-.5)/l+.5,0.,1.),e=pow(max(0.,sin(3.14159*pow(y,.75))),.8)*.085;D=min(D,abs(x-(.2+.21*float(i)))-e);}return D*d.x;}
vec4 ech(vec2 q,float l){vec2 s=rog.xy+q*rog.zw;vec4 c=l>0.?textureLod(I,s,l):texture(I,s);if(cle==1){vec3 y=c.rgb*255.;float cr=(y.r-dot(y,vec3(.299,.587,.114)))*.713,cb=(y.b-dot(y,vec3(.299,.587,.114)))*.564,u=dot(kc,vec3(.299,.587,.114)),d=length(vec2(cr-(kc.r-u)*.713,cb-(kc.b-u)*.564));float al=clamp((d-6.-tol*.62)/(10.+tol*.16),0.,1.);if(kc.g>=kc.r&&kc.g>=kc.b)c.g=min(c.g,max(c.r,c.b));else if(kc.b>=kc.r)c.b=min(c.b,max(c.r,c.g));else c.r=min(c.r,max(c.g,c.b));c=vec4(c.rgb*al,al);}
if(mas>0){float s=sdf(q,X.zw),w=1.+min(X.z,X.w)*.2*doux,m=clamp(.5-s/w,0.,1.);if(inve==1)m=1.-m;c*=m;}if(coin>.01){vec2 d=X.zw,p=abs((q-.5)*d)-d*.5+min(d.x,d.y)*.5*coin;c*=clamp(.5-(length(max(p,0.))-min(d.x,d.y)*.5*coin),0.,1.);}return c;}
vec2 loc(vec2 p){p-=X.xy;float c=cos(a),s=sin(a);return vec2(c*p.x+s*p.y,-s*p.x+c*p.y)/X.zw+.5;}
vec4 halo(vec2 q,float sg){vec2 o=max(vec2(0.),abs(q-.5)-.5)*X.zw;float w=exp(-dot(o,o)/(2.*sg*sg));vec4 c=vec4(0.);float l=clamp(log2(sg*1.1*Ts.x*rog.z/X.z),0.,7.);for(int i=0;i<9;i++){vec2 d=(vec2(i%3,i/3)-1.)*sg*1.1/X.zw;vec2 z=q+d,b=step(vec2(0.),z)*step(z,vec2(1.));c+=ech(clamp(z,0.,1.),l)*b.x*b.y/9.;}return c*w;}
void main(){vec2 p=uv*R,q=loc(p),b=(.5-abs(q-.5))*X.zw;float co=clamp(b.x+.5,0.,1.)*clamp(b.y+.5,0.,1.);vec4 c=co>0.?ech(clamp(q,0.,1.),0.)*co*op:vec4(0.);vec3 r=texture(S,uv).rgb;
if(mel==1)r=r+c.rgb-r*c.rgb;else if(mel==2)r+=c.rgb;else if(mel==3)r*=c.rgb+1.-c.a;else if(mel==4){vec3 s=c.rgb+(1.-c.a)*.5;r=mix(2.*r*s,1.-2.*(1.-r)*(1.-s),step(.5,r));}else if(mel==5)r=abs(r-c.rgb);
else if(add==1){r+=c.rgb;if(lueur>0.)r+=halo(q,R.x*.07).rgb*op*lueur;}
else{if(ombre>0.)r*=1.-ombre*halo(loc(p-vec2(0.,R.y*.012)),R.x*.025).a*op;if(lueur>0.)r+=halo(q,R.x*.07).rgb*op*lueur;r=min(r,1.)*(1.-c.a)+c.rgb;}O=vec4(clamp(r,0.,1.),1.);}`,
fin:`uniform sampler2D S;void main(){O=vec4(texture(S,vec2(uv.x,1.-uv.y)).rgb,1.);}`};
function init(){
  try{gl=toile.getContext('webgl2',{alpha:false,antialias:false,depth:false,preserveDrawingBuffer:false,powerPreference:'high-performance'});if(!gl)return;
    const V=`#version 300 es\nout vec2 uv;void main(){vec2 p=vec2(gl_VertexID==1?3.:-1.,gl_VertexID==2?3.:-1.);uv=p*.5+.5;gl_Position=vec4(p,0.,1.);}`,sh=(t,s)=>{const x=gl.createShader(t);gl.shaderSource(x,s);gl.compileShader(x);return x};
    P={};for(const n in SRC){const p=gl.createProgram(),v=sh(gl.VERTEX_SHADER,V),f=sh(gl.FRAGMENT_SHADER,TETE+SRC[n]);gl.attachShader(p,v);gl.attachShader(p,f);gl.linkProgram(p);if(!gl.getProgramParameter(p,gl.LINK_STATUS))throw new Error(n+' : '+gl.getShaderInfoLog(f));
      const u={},c=gl.getProgramParameter(p,gl.ACTIVE_UNIFORMS);for(let i=0;i<c;i++){const a=gl.getActiveUniform(p,i);u[a.name]={l:gl.getUniformLocation(p,a.name),t:a.type}}P[n]={p,u}}
    gl.pixelStorei(gl.UNPACK_COLORSPACE_CONVERSION_WEBGL,gl.NONE);gl.pixelStorei(gl.UNPACK_ALIGNMENT,1);gl.bindVertexArray(gl.createVertexArray());etages=[];vide=tex2(1,1,new Uint8Array([0,0,0,255]));mort=false;
  }catch(e){console.warn('Aperçu direct indisponible :',e.message);gl=null}}
toile.addEventListener('webglcontextlost',e=>{e.preventDefault();mort=true;gl=null;oublier()});toile.addEventListener('webglcontextrestored',()=>{oublier();init();dit('direct')});
function tex2(w,h,d){const t=gl.createTexture();gl.bindTexture(gl.TEXTURE_2D,t);gl.texImage2D(gl.TEXTURE_2D,0,gl.RGBA8,w,h,0,gl.RGBA,gl.UNSIGNED_BYTE,d||null);for(const [k,v] of [[gl.TEXTURE_MIN_FILTER,gl.LINEAR],[gl.TEXTURE_MAG_FILTER,gl.LINEAR],[gl.TEXTURE_WRAP_S,gl.CLAMP_TO_EDGE],[gl.TEXTURE_WRAP_T,gl.CLAMP_TO_EDGE]])gl.texParameteri(gl.TEXTURE_2D,k,v);return t}
function imgTex(b,mip){const t=tex2(1,1,null);gl.texImage2D(gl.TEXTURE_2D,0,gl.RGBA8,gl.RGBA,gl.UNSIGNED_BYTE,b);if(mip){gl.generateMipmap(gl.TEXTURE_2D);gl.texParameteri(gl.TEXTURE_2D,gl.TEXTURE_MIN_FILTER,gl.LINEAR_MIPMAP_LINEAR)}t.w=b.width;t.h=b.height;return t}
let W=0,H=0,libre=[];
function etage(){let e=libre.pop();if(!e){e={t:tex2(W,H),f:gl.createFramebuffer()};gl.bindFramebuffer(gl.FRAMEBUFFER,e.f);gl.framebufferTexture2D(gl.FRAMEBUFFER,gl.COLOR_ATTACHMENT0,gl.TEXTURE_2D,e.t,0);etages.push(e)}return e}
const rend=e=>{if(e&&e.f&&!libre.includes(e))libre.push(e)};
const mips=e=>{gl.bindTexture(gl.TEXTURE_2D,e.t);gl.generateMipmap(gl.TEXTURE_2D);gl.texParameteri(gl.TEXTURE_2D,gl.TEXTURE_MIN_FILTER,gl.LINEAR_MIPMAP_LINEAR)};
function passe(nom,U,vers){ // rend dans un nouvel étage, ou à l'écran
  const {p,u}=P[nom],e=vers===null?null:etage();gl.useProgram(p);let n=0;U={R:[W,H],...U};
  for(const k in U){const x=u[k];if(!x)continue;const v=U[k];if(x.t===gl.SAMPLER_2D||x.t===gl.SAMPLER_3D){gl.activeTexture(gl.TEXTURE0+n);gl.bindTexture(x.t===gl.SAMPLER_3D?gl.TEXTURE_3D:gl.TEXTURE_2D,v||vide);gl.uniform1i(x.l,n++)}else if(x.t===gl.INT)gl.uniform1i(x.l,v);else if(x.t===gl.FLOAT)gl.uniform1f(x.l,v);else if(x.t===gl.FLOAT_VEC2)gl.uniform2fv(x.l,v);else if(x.t===gl.FLOAT_VEC3)gl.uniform3fv(x.l,v);else gl.uniform4fv(x.l,v)}
  for(const k in u)if(u[k].t===gl.SAMPLER_3D&&!(k in U)){gl.activeTexture(gl.TEXTURE0+n);gl.bindTexture(gl.TEXTURE_3D,null);gl.uniform1i(u[k].l,n++)}
  gl.bindFramebuffer(gl.FRAMEBUFFER,e?e.f:null);gl.viewport(0,0,W,H);gl.drawArrays(gl.TRIANGLES,0,3);return e}
/* ---------- Images de la vidéo d'origine, gardées par seconde ---------- */
const sec=new Map(),bms=new Map(),texs=new Map();let poids=0,actives=0;
const MIEUX=[360,540,720];
const libre2=(m,n,jette)=>{while(m.size>n){const [k,v]=m.entries().next().value;m.delete(k);jette(v)}},touche=(m,k)=>{const v=m.get(k);if(v!==undefined){m.delete(k);m.set(k,v)}return v};
function lire25(b){const v=new DataView(b),n=v.getUint32(0,true),B=[];let o=4;for(let i=0;i<n;i++){const t=v.getUint32(o,true);o+=4;B.push(new Blob([new Uint8Array(b,o,t)],{type:'image/jpeg'}));o+=t}return B}
function seconde(id,s,l,vite){
  const k=id+'|'+s+'|'+l,x=touche(sec,k);if(x)return x;if(actives>=(vite?4:1))return null;const o={B:null,o:0};sec.set(k,o);actives++;
  fetch(`/api/source?rush=${encodeURIComponent(id)}&s=${s}&l=${l}`).then(async r=>{if(r.status===404||r.status===405){manque.source=true;throw 0}if(!r.ok)throw r.status;const b=await r.arrayBuffer();o.B=lire25(b);o.o=b.byteLength;poids+=o.o;while(poids>1.8e8&&sec.size>6){const [k0,v0]=sec.entries().next().value;if(!v0.B)break;sec.delete(k0);poids-=v0.o}dit('direct')}).catch(()=>{sec.delete(k);const n=(rates.get(k)||0)+1;rates.set(k,n)}).finally(()=>{actives--});return o}
const rates=new Map();
function decode(cle,blob,opt){const x=touche(bms,cle);if(x)return x.bm||null;const o={bm:null};bms.set(cle,o);createImageBitmap(blob,opt).catch(()=>createImageBitmap(blob)).then(b=>{o.bm=b;if(!bms.has(cle))b.close();else dit('direct')}).catch(()=>bms.delete(cle));if(bms.size>90)libre2(bms,80,v=>v.bm&&v.bm.close());return null}
function image(id,t,l,vite=true){ // texture de l'instant t, ou null si elle arrive
  const r=rush(id);if(!r)return null;const j=borne(Math.floor(t*FPS+.02),0,Math.max(0,Math.ceil(r.duree*FPS)-1)),s=Math.floor(j/FPS),k=id+'|'+s+'|'+l;if((rates.get(k)||0)>3)return null;const x=seconde(id,s,l,vite);if(!x||!x.B||!x.B.length)return null;
  const i=Math.min(j-s*FPS,x.B.length-1),c=k+'#'+i,T=touche(texs,c);if(T)return T;const b=decode(c,x.B[i],{colorSpaceConversion:'none'});if(!b)return null;return garde(c,imgTex(b,true))}
function garde(c,t){texs.set(c,t);if(texs.size>70)libre2(texs,60,v=>gl.deleteTexture(v));return t}
/* ---------- Couleur ---------- */
const cubes=new Map(),tabs=new Map();
function cube(o){ // table 3D du moteur pour le style et la LUT ; null = rien à faire, undefined = en route
  const nu=(!(o.force>.01)||!o.style||o.style==='naturel')&&!o.lut;if(nu)return null;const q={style:o.style||'naturel',force:o.force||0,lut:o.lut||null,lut_force:o.lut_force??1,rush:o.rush||null},k=JSON.stringify(q),x=touche(cubes,k);if(x)return x.t||undefined;if(manque.lut)return undefined;
  const e={t:null};cubes.set(k,e);fetch('/api/lut3d',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(o.genre==='reglage'?{calque:{...q,genre:'reglage'}}:{plan:q})}).then(async r=>{if(r.status===404||r.status===405){manque.lut=true;throw 0}if(!r.ok)throw 0;const d=new Uint8Array(await r.arrayBuffer());if(d.length!==107811||!gl)throw 0;const t=gl.createTexture();gl.bindTexture(gl.TEXTURE_3D,t);gl.texImage3D(gl.TEXTURE_3D,0,gl.RGB8,33,33,33,0,gl.RGB,gl.UNSIGNED_BYTE,d);for(const [a,b] of [[gl.TEXTURE_MIN_FILTER,gl.LINEAR],[gl.TEXTURE_MAG_FILTER,gl.LINEAR],[gl.TEXTURE_WRAP_S,gl.CLAMP_TO_EDGE],[gl.TEXTURE_WRAP_T,gl.CLAMP_TO_EDGE],[gl.TEXTURE_WRAP_R,gl.CLAMP_TO_EDGE]])gl.texParameteri(gl.TEXTURE_3D,a,b);e.t=t;if(cubes.size>24)libre2(cubes,20,v=>v.t&&gl.deleteTexture(v.t));dit('direct')}).catch(()=>{setTimeout(()=>cubes.delete(k),1500)});return undefined}
function table(c){const k=JSON.stringify([c?.lumiere,c?.contraste,c?.temperature,c?.teinte,c?.ombres,c?.hautes,c?.roues,c?.courbes]),x=touche(tabs,k);if(x)return x;const [r,g,b]=tables(c),d=new Uint8Array(1024);for(let i=0;i<256;i++){d[i*4]=r[i];d[i*4+1]=g[i];d[i*4+2]=b[i];d[i*4+3]=255}const t=tex2(256,1,d);gl.texParameteri(gl.TEXTURE_2D,gl.TEXTURE_MIN_FILTER,gl.NEAREST);gl.texParameteri(gl.TEXTURE_2D,gl.TEXTURE_MAG_FILTER,gl.NEAREST);tabs.set(k,t);if(tabs.size>40)libre2(tabs,30,v=>gl.deleteTexture(v));return t}
const satur=c=>{const s=c?.saturation||0;return 1+s/100*(s<0?1:.9)};
/* ---------- Calques ---------- */
const sprites=new Map();
const LIBRES=new Set(['id','a','b','x','y','taille','rot','opacite','cles','boite','derriere','suivi','anim_e','anim_s','anim_b','trajet','attache','groupe','cache','verrou','melange','coins','masque','masque_doux','masque_inverse','auto','volume']);
function sprite(c){
  const o={};for(const k of Object.keys(c).sort())if(!LIBRES.has(k))o[k]=c[k];if(c.genre==='spectre'){o.a=c.a;o.son=E.p.cle_son}if(['texte','titre','chrome','neon'].includes(c.genre))o.n=c.b-c.a;const k=JSON.stringify([o,E.p.format]),x=touche(sprites,k);if(x){dernierSp.set(c.id,x.B?x:dernierSp.get(c.id));if(x.B)return x;const z=dernierSp.get(c.id);return z?{...z,vieux:true}:null}if(manque.sprite)return null;
  const e={B:null,k};sprites.set(k,e);const l=360,get=()=>fetch(`/api/sprite?id=${encodeURIComponent(c.id)}&l=${l}&cle=${hash(k)}`);
  (manque.post?get():fetch('/api/sprite',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({calque:c,l,cle:hash(k)})}).then(r=>{if(r.status===404||r.status===405){manque.post=true;return get()}return r})).then(async r=>{if(r.status===404||r.status===405){if(E.p.calques.some(x=>x.id===c.id)&&!E.sale)manque.sprite=true;throw 0}if(!r.ok)throw 0;const b=await r.arrayBuffer(),v=new DataView(b),n=v.getUint32(0,true);e.l=v.getFloat32(4,true);e.h=v.getFloat32(8,true);e.boucle=v.getUint32(12,true);const B=[];let p=16;for(let i=0;i<n;i++){const t=v.getUint32(p,true);p+=4;B.push(new Blob([new Uint8Array(b,p,t)],{type:'image/webp'}));p+=t}e.B=B;if(sprites.size>80)libre2(sprites,70,()=>{});dit('direct')}).catch(()=>{setTimeout(()=>sprites.delete(k),1200)});const z=dernierSp.get(c.id);return z?{...z,vieux:true}:null}
const dernierSp=new Map();
const hash=s=>{let a=5381,b=52711;for(let i=0;i<s.length;i++){const c=s.charCodeAt(i);a=a*33^c;b=b*31^c}return(a>>>0).toString(36)+(b>>>0).toString(36)};
function imSprite(s,i){i=borne(i,0,s.B.length-1);const c='s'+hash(s.k)+'#'+i,T=touche(texs,c);if(T)return T;const b=decode(c,s.B[i]);if(!b)return null;return garde(c,imgTex(b,true))}
const OBJ=new Set(['objet','chrome','vfx','intro','video','image']),pi2=Math.PI*2;
function apparait(n,p){const q=1-p,s=q**3,dos=1-3.2*q**3+2.2*q*q,o=Math.min(1,p*2.5);switch(n){case'fondu':return[0,0,1,0,p*p*(3-2*p)];case'zoom':return[0,0,Math.max(.01,1-.85*s),0,o];case'dezoom':return[0,0,1+1.6*s,0,o];case'gauche':return[-W*1.1*s,0,1,0,1];case'droite':return[W*1.1*s,0,1,0,1];case'haut':return[0,-H*1.1*s,1,0,1];case'bas':return[0,H*1.1*s,1,0,1];case'rebond':return[0,0,Math.max(.01,dos),0,o];
  case'tombe':{const t=p/.55;return t<1?[0,-H*.9*(1-t*t),1,0,1]:[0,-H*.035*Math.abs(Math.sin((p-.55)/.45*pi2))*(1-p)*2.2,1,0,1]}case'tourne':return[0,0,Math.max(.01,1-s),-400*s,o];case'bascule':return[0,0,1,38*q**1.5*Math.cos(p*11),o];case'impact':return[0,0,1+3.2*q**5,0,Math.min(1,p*5)];case'tremble':return[W*.03*q*Math.sin(p*61),H*.014*q*Math.cos(p*47),1,5*q*Math.sin(p*53),o];case'elastique':return[0,0,Math.max(.01,1-2**(-9*p)*Math.cos(p*19)*(p<1)),0,o]}return[0,0,1,0,1]}
function animer(c,k,n){const R=[0,0,1,0,1],plus=r=>{R[0]+=r[0];R[1]+=r[1];R[2]*=r[2];R[3]+=r[3];R[4]*=r[4]},e=c.anim_e,s=c.anim_s,b=c.anim_b;if(e&&k<e.duree)plus(apparait(e.nom,Math.min(1,(k+1)/e.duree)));if(s&&n-k<=s.duree)plus(apparait(s.nom,Math.max(0,(n-k)/(s.duree+1))));
  if(b){const f=b.force??.5,t=k/25,w=pi2,S=Math.sin;switch(b.nom){case'pulse':plus([0,0,1+.22*f*Math.exp(-(t*2%1)*5),0,1]);break;case'flotte':plus([0,H*.025*f*S(w*t/2.4),1,1.5*f*S(w*t/3.1),1]);break;case'tremble':plus([W*.012*f*S(t*71),H*.008*f*Math.cos(t*59),1,2.4*f*S(t*47),1]);break;case'balance':plus([0,0,1,16*f*S(w*t/1.8),1]);break;case'respire':plus([0,0,1+.1*f*S(w*t/2.6),0,1]);break;case'tourne':plus([0,0,1,t*180*f,1]);break;case'derive':plus([W*.05*f*S(w*t/6),H*.02*f*Math.cos(w*t/4.4),1+.04*f*S(w*t/5),0,1]);break;case'sursaut':{const q=t%1;plus([0,-H*.05*f*Math.abs(S(q*Math.PI))*(q<.5?2:0),1,0,1])}}}return R}
export function trajet(c,k){const T=c.attache&&c.trajet;if(!T?.length)return[0,0,1,0];let a=0,b=T.length-1;while(a<b){const m=a+b+1>>1;T[m][0]<=k?a=m:b=m-1}const u=T[a],v=T[a+1];if(v&&k>u[0]){const q=(k-u[0])/Math.max(1e-6,v[0]-u[0]);return[1,2,3,4].map(i=>u[i]+(v[i]-u[i])*q)}return u.slice(1,5)}
const ressort=k=>{const t=k/9;return t>2.6?1:1-Math.exp(-3.4*t)*Math.cos(4.6*t)};
const MEL={ecran:1,ajouter:2,multiplier:3,incrustation:4,difference:5},MAS={cercle:1,rond:2,losange:3,coeur:4,etoile:5,bandes:6,griffure:7};
function poser(e,c,f,fond,A){ // e : étage ; rend le nouvel étage
  const k=f-c.a,n=c.b-c.a,g=c.genre,vid=g==='video'||g==='image';if(g==='neon'&&(k===2||k===3))return e;let T=null,w,h,rog=[0,0,1,1];
  if(g==='video'){const r=rush(c.rush);if(!r)return e;const G=c.rogner||[0,0,0,0],lw=Math.max(.05,1-G[0]-G[2]),lh=Math.max(.05,1-G[1]-G[3]),kk=Math.min(W/(r.w*lw),H/(r.h*lh));w=r.w*lw*kk;h=r.h*lh*kk;rog=[G[0],G[1],lw,lh];T=image(c.rush,c.t+k*(c.vitesse||1)/FPS,360);if(!T){A.manque=true;T=secours.get(c.id)}if(T)secours.set(c.id,T);if(c.fond==='personne')A.approx=true}
  else{const s=sprite(c);if(!s){A.approx=A.approx||manque.sprite;A.manque=true;return e}w=s.l*W;h=s.h*H;const N=s.B.length;let i=0;if(N>1)i=g==='objet'?Math.floor(k*.9+16*(1-Math.exp(-k/6)))%32:s.boucle?k%N:Math.min(N-1,g==='vfx'||g==='intro'?(n>N*1.2?k>>1:k):k>>1);T=imSprite(s,i);if(!T||s!==sprites.get(s.k)||s.vieux)A.manque=true;T=T||secours.get(c.id);if(T)secours.set(c.id,T)}
  if(!T||texs.size&&!gl.isTexture(T)){A.manque=true;return e}
  const an=animer(c,k,n),tr=trajet(c,k),obj=OBJ.has(g);let z=1,op=valeur(c,'opacite',f)*an[4];
  if(obj){if(!vid&&!c.anim_e&&g!=='vfx'&&g!=='intro')z=Math.max(.02,ressort(k));if(g==='chrome')z=.55+.45*z;const reste=n-1-k;if(g==='vfx')op*=Math.min(1,(reste+1)/5);else if(reste<3&&g!=='intro'&&!vid&&!c.anim_s)z*=[.35,.75,.95][reste]}
  else if(!c.anim_s&&g!=='forme'&&g!=='spectre')op*=Math.min(1,(n-k)/3);
  z*=Math.max(.02,valeur(c,'taille',f))*an[2]*tr[2];if(op<.004)return e;if(c.derriere)A.approx=true;
  const y=(valeur(c,'y',f)+tr[1])*H+an[1]+(g==='objet'&&!tr[1]?Math.sin(k/8)*H*.006:0),mel=MEL[c.melange]||0,nette=!mel&&obj&&!(vid&&!c.fond);
  const o=passe('calque',{S:e.t,I:T,X:[(valeur(c,'x',f)+tr[0])*W+an[0],y,Math.max(1,w*z),Math.max(1,h*z)],a:(valeur(c,'rot',f)+an[3]+tr[3])*Math.PI/180,op,coin:vid?c.coins||0:0,doux:c.masque_doux||0,mas:vid?MAS[c.masque]||0:0,inve:c.masque_inverse?1:0,tol:c.tolerance??40,cle:g==='video'&&c.fond==='couleur'?1:0,kc:c.cle_couleur||[0,0,255],ombre:nette&&g!=='vfx'?.55:0,lueur:nette?(g==='vfx'?.35:vid?.1:.55):0,Ts:[T.w,T.h],rog,mel,add:g==='vfx'?1:0});rend(e);return o}
const secours=new Map();
/* ---------- Un plan ---------- */
const DOUBLES={fondu:0,fondu_noir:1,fondu_blanc:2,volet:3,poussee:4,cercle:5},ENT=new Set(['sec','flash','double','flou','glisse',...Object.keys(DOUBLES)]),SOR=new Set(['glisse','aspire','tourbillon']);
const EFF={glitch:1,vhs:2,secousse:3,aberration:4,dedoublement:5,halo:6,grain:7,miroir:8,contours:9,neon:10,strobe:11,ondulation:12,pulsation:13,poisson:14,pixel_art:15,duotone:16,loupe:17};
const graines=new Map();const graine=id=>{let g=graines.get(id);if(g!==undefined)return g;graines.set(id,0);try{crypto.subtle.digest('SHA-1',new TextEncoder().encode(JSON.stringify([id]))).then(b=>{const u=new Uint8Array(b);graines.set(id,(u[0]*256+u[1])%999);dit('direct')})}catch(e){}return 0};
function lDe(p){const r=rush(p.rush),z=Math.max(valeur(p,'z',p.a),...(p.cles?.z||[]).map(k=>k[1]));if(!r?.w)return 360;const plein=(p.remplir||'couper')==='couper',b=plein?Math.max(W/r.w,H/r.h):Math.min(W/r.w,H/r.h),v=b*z*Math.min(r.w,r.h);return MIEUX.find(l=>l>=v*.92)||720}
function base(p,f,A){
  const k=f-p.a,r=rush(p.rush);if(!r)return null;const t=instant(p,k),l=lDe(p);let S=image(p.rush,t,l);if(!S){A.manque=true;S=secours.get('p'+p.id)}if(!S||!gl.isTexture(S)){A.manque=true;return null}secours.set('p'+p.id,S);if(p.stable>.01)A.approx=true;
  const z=valeur(p,'z',f),cx=valeur(p,'cx',f),cy=valeur(p,'cy',f),w=r.w,h=r.h,mode0=p.remplir||'couper',R0=W/H;let mode=0,C,D=[0,0,0,0];
  if(mode0==='couper'){const anime=['z','cx','cy'].some(q=>p.cles?.[q]?.length);if(!anime&&R0>1.2&&w/h<R0*.62){mode=1;const ow=Math.round(H*1.05/2)*2;D[0]=(W-ow)/2;const ch=(w/h>1.05?h:w/1.05)/z,cw=ch*1.05;C=[borne(cx-cw/w/2,0,1-cw/w),borne(cy-ch/h*(z>1.01?.4:.5),0,1-ch/h),cw/w,ch/h]}
    else{const b=Math.max(W/w,H/h)*z,sx=W/(b*w),sy=H/(b*h);C=[borne(cx-sx/2,0,1-sx),anime?borne(cy-sy/2,0,1-sy):borne(cy-sy*(z>1.01?.4:.5),0,1-sy),sx,sy]}}
  else{const q=Math.min(W/w,H/h)*z,fw=Math.min(W,w*q),fh=Math.min(H,h*q),sx=Math.min(1,fw/(w*q)),sy=Math.min(1,fh/(h*q));mode=mode0==='noir'?3:2;C=[borne(cx-sx/2,0,1-sx),borne(cy-sy/2,0,1-sy),sx,sy];const m=Math.max(W/fw,H/fh);D=[fw/W,fh/H,W/m/fw,H/m/fh]}
  const d=(valeur(p,'tourner',f)||0)*Math.PI/180,c=Math.abs(Math.cos(d)),s=Math.abs(Math.sin(d));return passe('geo',{S,C,mode,D,mir:p.miroir?1:0,rot:Math.abs(d)<.0009?[0,1]:[d,Math.max(c+s*H/W,c+s*W/H)],T:[S.w,S.h]})}
function plan(p,f,A,seul){
  let e;const n=p.b-p.a,k=f-p.a;if(p.genre==='fin'||!p.rush){e=etage();gl.bindFramebuffer(gl.FRAMEBUFFER,e.f);gl.clearColor(0,0,0,1);gl.clear(gl.COLOR_BUFFER_BIT);return e}
  e=base(p,f,A);if(!e)return null;
  if(!seul)for(const c of E.p.calques)if(OBJ.has(c.genre)&&!libreC(c)&&!c.cache&&f>=c.a&&f<c.b)e=poser(e,c,f,true,A);
  if(p.genre==='rx'){let o=passe('une',{S:e.t,A:[1.04+.03*Math.min(k,6),0,0,0],mode:0,M:[0,1,0,0],tor:0,g:1});rend(e);mips(o);e=passe('effet',{S:o.t,e:18,k,f:1,g:0});rend(o);return e}
  const q1=k/Math.max(1,n-1),reste=n-1-k,ent=p.entree,so=p.sortie,G=graine(p.id);let z=p.pousse?1.02+.05*(p.pousse>0?q1:1-q1)*Math.min(1,n/25):1,dx=0,dy=0,fl=0,g=1;
  if((ent==='flash'||ent==='double')&&k<7){const q=1-k/7;z*=1+.24*q**2.2;fl=Math.max(fl,H/26*q**1.6);g=1+.35*q;dx=W*.01*q*Math.sin(k*2.6+G);dy=H*.012*q*Math.cos(k*3.1)}else if(ent==='flou'&&k<5){const q=1-k/5;z*=1+.12*q*q;fl=H/40*q**1.4;g=1+.2*q}
  for(const t of battre(p)){if(f>=t&&f-t<6){const q=1-(f-t)/6;z*=1+.07*q*q;fl=Math.max(fl,H/95*q)}else if(f>t)z*=1.015}
  let tor=0;const tt=p.effets.some(x=>x.nom==='torsion')||p.dedans==='torsion';if(tt&&k>=1){const u=Math.max(0,k-2);tor=Math.round(Math.exp(-u/4.5)*Math.cos(u*.75)*15)/10}
  let mode=0,M=[0,1,0,0];if(ent==='glisse'&&k<4){const q=[.42,.16,.05,.015][k];mode=1;M=[-q,q*.75,0,0]}if(so==='glisse'&&reste<3){const q=[.75,.28,.06][reste];mode=1;M=[q,q,0,0]}else if(so==='aspire'&&reste<3){mode=2;M=[[.55,.22,.06][reste],[.86,.95,.99][reste],0,0]}else if(so==='tourbillon'&&reste<5){const q=(5-reste)/5;mode=3;M=[34*q*Math.PI/180,1+.15*q,70*q*q*Math.PI/180,0]}
  z=Math.min(z,1.6);if(Math.abs(z-1)>1e-4||dx||dy||tor||mode||g!==1&&fl<.6){const o=passe('une',{S:e.t,A:[z,dx,dy,0],mode,M,tor,g:fl<.6?g:1});rend(e);e=o}
  if(fl>=.6){for(const d of [[1,0],[0,1]]){mips(e);const o=passe('flou',{S:e.t,d,r:fl,g:d[1]?g:1});rend(e);e=o}}
  e=couleurs(e,p,A,{k:f,fl:ent==='flash'||ent==='double'?k===0?(E.p.reglages?.flashs_doux?.45:1):0:0,mu:ent==='double'&&(k===2||k===4)?k===2?2.6:1.7:1,ad:ent==='double'&&k===2?[14/255,22/255,46/255]:ent==='double'&&k===4?[5/255,9/255,20/255]:[0,0,0],fu:[p.lumieres.includes('bleue')?Math.max(.001,q1):0,p.lumieres.includes('orange')?Math.max(.001,q1):0]});
  if(p.lumieres.includes('fumee')||p.lumieres.includes('traits')||p.style==='rouge'&&p.force>.01)A.approx=true;
  e=effets(e,p.effets,k,G,A);if(!ENT.has(ent)&&k<16||so&&!SOR.has(so)&&reste<16)A.approx=true;return e}
function effets(e,L,k,G,A){for(const x of L||[]){if(x.nom==='torsion'||!(x.force>=.01))continue;const n=EFF[x.nom];if(!n){A.approx=true;continue}mips(e);const o=passe('effet',{S:e.t,e:n,k,f:x.force,g:G});rend(e);e=o}return e}
function couleurs(e,p,A,x={}){
  const c=E.apercuCouleur&&x.op===undefined&&!E.joue?E.apercuCouleur:p.couleur||{},B=cube(p);if(B===undefined)A.approx=A.lut=true;const fo=p.style&&p.style!=='naturel'&&p.force>.01?p.force:0,rien=B===null&&!fo&&!Object.values(c).some(v=>v&&(typeof v!=='object'||Object.keys(v).length))&&!x.fl&&!(x.mu>1)&&!(x.fu&&(x.fu[0]||x.fu[1]));if(rien)return e;
  const net=(c.nettete||0)/100*1.3+.45*fo;if(fo||x.fl)mips(e);const o=passe('coul',{S:e.t,T:table(c),...(B?{B}:{}),base:B?1:0,sat:satur(c),net,vi:(c.vignette||0)/100,gr:(c.grain||0)/100*2.6*.03+.028*fo,force:fo,k:(x.k||0)%64,fl:x.fl||0,mu:Array(3).fill(x.mu||1),ad:x.ad||[0,0,0],fu:x.fu||[0,0],op:x.op??1});rend(e);return o}
const libreC=c=>(c.genre==='video'||c.genre==='image')&&!c.derriere&&!c.suivi;
const bat=new Map();function battre(p){const m=E.p.musique;if(!p.pulses||!m)return[];const k=[p.a,p.b,m.temps,m.debut].join();let L=bat.get(k);if(!L){const T=m.temps*FPS,d=m.debut*FPS;L=[];for(let i=Math.trunc((p.a-d)/T);i<=Math.trunc((p.b-d)/T);i++){const x=Math.round(d+i*T);if(x>p.a+8&&x<p.b-8)L.push(x)}while(L.length>4)L=L.filter((_,i)=>i%2);bat.set(k,L);if(bat.size>300)bat.clear()}return L}
/* ---------- L'image du montage ---------- */
export function dessinerDirect(p,f,w,h){ // null si l'image n'est pas encore là ; sinon {toile, approx}
  if(!gl||mort||manque.source)return null;if(W!==w||H!==h){for(const e of etages){gl.deleteTexture(e.t);gl.deleteFramebuffer(e.f)}etages=[];libre=[];W=toile.width=w;H=toile.height=h}
  const A={approx:false,manque:false};libre=[...etages];let e=plan(p,f,A);if(!e)return null;const P0=E.p.plans,i=P0.indexOf(p),n=p.b-p.a,k=f-p.a;
  if(p.entree in DOUBLES&&i>0){const m=Math.min(Math.floor((p.duree_entree??.5)*FPS),n),v=P0[i-1];if(k<m&&v.rush){const r=rush(v.rush),nv=v.b-v.a,t=v.fige||v.inverse?v.t:instant(v,nv-1)+1/FPS,fin=v.fige||v.inverse||t>(r?.duree||0)-.1,z={...v,id:v.id+'+',a:p.a,b:p.a+Math.max(2,m+1),t:Math.min(t,Math.max(0,(r?.duree||0)-.1)),entree:'sec',sortie:null,dedans:null,pulses:false,pousse:0,rampe:null,inverse:false,fige:!!fin,stable:0};const a=plan(z,f,A,true);if(a){const o=passe('mix',{S:e.t,A:a.t,n:DOUBLES[p.entree],p:(k+1)/(m+1)});rend(e);rend(a);e=o}else A.approx=true}}
  for(const passeL of [true,false])for(const c of E.p.calques){if(c.cache||f<c.a||f>=c.b||(passeL?!libreC(c):OBJ.has(c.genre)))continue;
    if(c.genre==='reglage'){const o=valeur(c,'opacite',f);if(o<.005)continue;let x=e;if(o<.995||c.effets?.length){x=passe('coul',{S:e.t,T:table({}),base:0,sat:1,mu:[1,1,1],op:1})}else e=null;x=couleurs(x,c,A,{k:f-c.a,op:1});x=effets(x,c.effets,f-c.a,7,A);if(e){if(o<.995){const m=passe('mix',{S:x.t,A:e.t,n:0,p:lisseInv(o)});rend(x);x=m}rend(e)}e=x}
    else e=poser(e,c,f,false,A)}
  passe('fin',{S:e.t},null);return{toile,approx:A.approx,manque:A.manque}}
const lisseInv=o=>.5-Math.sin(Math.asin(1-2*o)/3);
// Charge d'avance ce qui va être lu
export function prevoir(f,joue){
  if(!gl||manque.source||!E.p)return;const av=joue?125:500;let der='';for(let g=f;g<=f+av;g+=joue?5:8){const p=E.p.plans.find(p=>g>=p.a&&g<p.b);if(!p||!p.rush)continue;const l=lDe(p),s=Math.floor(instant(p,g-p.a)*FPS+.02)/FPS|0,c=p.rush+s+l;if(c!==der){der=c;const k=p.rush+'|'+s+'|'+l;if((rates.get(k)||0)<=3)seconde(p.rush,s,l,joue||g<f+75)}}
  const q=joue?9:2;for(let g=f+1;g<=f+q;g++){const p=E.p.plans.find(p=>g>=p.a&&g<p.b);if(!p?.rush)continue;const l=lDe(p),j=Math.floor(instant(p,g-p.a)*FPS+.02),s=Math.floor(j/FPS),k=p.rush+'|'+s+'|'+l,x=sec.get(k);if(x?.B?.length){const i=Math.min(j-s*FPS,x.B.length-1),c=k+'#'+i;if(!texs.has(c))decode(c,x.B[i],{colorSpaceConversion:'none'})}}
  for(const c of E.p.calques)if(c.b>f&&c.a<f+av&&c.genre!=='reglage'&&c.genre!=='video')sprite(c)}
function oublier(){texs.clear();for(const b of bms.values())b.bm&&b.bm.close();bms.clear();cubes.clear();tabs.clear();secours.clear();etages=[];libre=[];W=H=0}
quand('ouvert',()=>{sec.clear();poids=0;sprites.clear();dernierSp.clear();rates.clear();secours.clear()});
export const etatDirect=()=>({gl:!!gl,manque,sec:sec.size,poids});
init();
