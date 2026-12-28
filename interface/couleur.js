// Calculs de couleur partagés : courbes monotones, roues, correction immédiate de l'aperçu
const b01=v=>v<0?0:v>1?1:v;
export const DROITE=[[0,0],[1,1]];
export const plate=c=>!c||c.length<2||c.every(([x,y])=>Math.abs(x-y)<.004);
export function courbe(P){ // cubique monotone (Fritsch-Carlson) : jamais de rebond entre deux points
  const n=P.length,d=[],m=[];for(let i=0;i<n-1;i++)d.push((P[i+1][1]-P[i][1])/Math.max(1e-4,P[i+1][0]-P[i][0]));
  m[0]=d[0];m[n-1]=d[n-2];for(let i=1;i<n-1;i++)m[i]=d[i-1]*d[i]<=0?0:2*d[i-1]*d[i]/(d[i-1]+d[i]); // comme moteur/avance.py
  return x=>{if(x<=P[0][0])return P[0][1];if(x>=P[n-1][0])return P[n-1][1];let i=0;while(x>P[i+1][0])i++;const h=Math.max(1e-4,P[i+1][0]-P[i][0]),t=(x-P[i][0])/h,t2=t*t,t3=t2*t;return b01((2*t3-3*t2+1)*P[i][1]+(t3-2*t2+t)*h*m[i]+(3*t2-2*t3)*P[i+1][1]+(t3-t2)*h*m[i+1])};
}
// Mêmes formules que moteur/effets.py (_main) et moteur/avance.py (_pro) : trois tables de 256 valeurs
export function tables(c){
  c=c||{};const v=k=>Math.trunc(c[k]||0),lu=2**(v('lumiere')/100*1.4),om=v('ombres')/100*.28,ha=v('hautes')/100*.3,co=v('contraste'),C1=1+co/100*(co>0?1.1:.75),t=v('temperature')/100*.22,g=v('teinte')/100*.14,main=['lumiere','contraste','temperature','teinte','ombres','hautes'].some(v),R=c.roues||{},K=c.courbes||{},pro=Object.keys(R).length||Object.keys(K).length;
  return [1+t,1-g,1-t].map((q,k)=>{const T=new Uint8Array(256),n='rgb'[k],f=K[n]?.length>1?courbe(K[n]):null,m=K.m?.length>1?courbe(K.m):null,r=z=>(R[z]?.[k]||0)/400,o=r('ombres'),y0=r('moyens'),h=r('hautes');
    for(let i=0;i<256;i++){let y=i/255;if(main){y*=lu;y+=om*Math.exp(-((y/.28)**2))*y**.35;y+=ha*borne2((y-.45)/.55,1.2)**1.4;y=borne2(y,1.4);y=.42+(y-.42)*C1;if(y>.86)y=.86+(1-Math.exp(-(y-.86)/.14))*.14;y=Math.trunc(b01(y*q)*255)/255}
      if(pro){y=b01(y+o*(1-y)*(1-y)+y0*4*y*(1-y)+h*y*y);if(f)y=f(y);if(m)y=m(y)}T[i]=Math.min(255,Math.floor(y*255+.5))}
    return T})}
const borne2=(v,m)=>v<0?0:v>m?m:v;
// Passe de la couleur déjà rendue (av) à la nouvelle (ap), sans attendre le moteur
export function passage(av,ap){
  const TA=tables(av),TB=tables(ap),T=[0,1,2].map(k=>{const A=TA[k],B=TB[k],M=new Uint8ClampedArray(256);let j=0;for(let i=0;i<256;i++){while(j<255&&A[j]<i)j++;M[i]=B[j]}return M});
  return {T,sat:Math.max(0,(1+(ap?.saturation||0)/100)/Math.max(.05,1+(av?.saturation||0)/100))}}
export function corrigeImage(ctx,w,h,c){
  const I=ctx.getImageData(0,0,w,h),d=I.data,[R,G,B]=c.T,s=c.sat;
  if(Math.abs(s-1)<.01)for(let i=0;i<d.length;i+=4){d[i]=R[d[i]];d[i+1]=G[d[i+1]];d[i+2]=B[d[i+2]]}
  else for(let i=0;i<d.length;i+=4){const r=R[d[i]],g=G[d[i+1]],b=B[d[i+2]],l=.3*r+.59*g+.11*b;d[i]=l+(r-l)*s;d[i+1]=l+(g-l)*s;d[i+2]=l+(b-l)*s}
  ctx.putImageData(I,0,0)}
