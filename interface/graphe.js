// Éditeur graphique des images clés, aligné sur la timeline
import {E,FPS,$,quand,borne,h,calqueSel,planSel,valeur,allerA,debut,vif,fin,abandon,change,clone,choisir,fait} from './etat.js';
import {T,image} from './timeline.js';import {suivreGeste} from './apercu.js';
const G=$('#graphe'),N=$('#g-noms'),svg=$('#g-vue svg'),corps=$('#tl-corps'),bt=$('#graphe-b');
const PR={calque:[['x','Côté',100,' %',0,1],['y','Hauteur',100,' %',0,1],['taille','Taille',100,' %',.2,3],['rot','Rotation',1,'°',-180,180],['opacite','Opacité',100,' %',0,1]],reglage:[['opacite','Opacité',100,' %',0,1]],plan:[['z','Zoom',100,' %',1,2.5],['cx','Côté',100,' %',0,1],['cy','Hauteur',100,' %',0,1],['tourner','Tourner',1,'°',-180,180]]};
let ouvert=false,prop=null,cle=null,sale=true,ech=null,sigN='';
const sujet=()=>calqueSel()||planSel(),props=c=>PR[c.cadre?'plan':c.genre==='reglage'?'reglage':'calque'];
export function basculer(on=!ouvert){ouvert=on;G.hidden=!on;bt.setAttribute('aria-pressed',on);document.body.classList.toggle('avec-graphe',on);sale=true;if(on&&!sujet()){const f=Math.floor(E.tete),c=E.p?.calques.find(c=>f>=c.a&&f<c.b&&c.genre!=='reglage');if(c)choisir('calque',c.id)}}
bt.onclick=()=>basculer();
const nb=(v,p)=>(v*p[2]).toFixed(0)+p[3],K=(c,p)=>c.cles?.[p]||[];
function vue(){
  sale=false;const c=sujet(),W=svg.clientWidth,H=svg.clientHeight;if(!W)return;svg.setAttribute('viewBox',`0 0 ${W} ${H}`);
  if(!c){N.innerHTML='';sigN='';svg.innerHTML=`<text class="vide-g" x="${W/2}" y="${H/2}">Choisis un plan ou un calque pour voir ses courbes</text>`;return}
  const L=props(c);if(!L.some(p=>p[0]===prop)){prop=(L.find(p=>K(c,p[0]).length)||L[0])[0];cle=null}const f=borne(Math.floor(E.tete),c.a,c.b-1);
  const sn=c.id+prop+L.map(p=>K(c,p[0]).length+nb(valeur(c,p[0],f),p)).join();if(sn!==sigN){sigN=sn;N.innerHTML=L.map(p=>`<button data-p="${p[0]}" aria-pressed="${p[0]===prop}" class="${K(c,p[0]).length?'a':''}"><i></i>${p[1]}<small>${nb(valeur(c,p[0],f),p)}</small></button>`).join('')}
  const p=L.find(p=>p[0]===prop),k=K(c,prop),x0=corps.scrollLeft,X=r=>(c.a+r)*T.z-x0,n=c.b-c.a;
  if(!E.geste||!ech||ech.id!==c.id+prop){let a=Infinity,b=-Infinity;for(const v of k.length?k.map(q=>q[1]):[valeur(c,prop,f)]){a=Math.min(a,v);b=Math.max(b,v)}const m=Math.max((b-a)*.25,(p[5]-p[4])*.08);ech={id:c.id+prop,a:a-m,b:b+m}}
  const Y=v=>H-14-(v-ech.a)/(ech.b-ech.a)*(H-28);let s=`<rect class="hors" x="0" y="0" width="${Math.max(0,X(0))}" height="${H}"/><rect class="hors" x="${X(n)}" y="0" width="${Math.max(0,W-X(n))}" height="${H}"/>`;
  for(let i=0;i<=3;i++){const v=ech.a+(ech.b-ech.a)*i/3,y=Y(v);s+=`<path class="gr" d="M0 ${y}H${W}"/><text class="gv" x="6" y="${y-3}">${nb(v,p)}</text>`}
  const pas=Math.max(1,Math.floor(2/T.z)),a=Math.max(0,Math.floor((x0-20)/T.z-c.a)),b=Math.min(n-1,Math.ceil((x0+W+20)/T.z-c.a));let d='';for(let r=a;r<=b;r+=pas)d+=(d?'L':'M')+X(r).toFixed(1)+' '+Y(valeur(c,prop,c.a+r)).toFixed(1);if(b>=a)d+='L'+X(b).toFixed(1)+' '+Y(valeur(c,prop,c.a+b)).toFixed(1);s+=`<path class="prise-c" d="${d}"/><path class="tr" d="${d}"/>`;
  k.forEach(([r,v,q='lisse'],i)=>{const x=X(r),y=Y(v),ga=i&&(q==='lisse'||q==='entre'),dr=i<k.length-1&&(q==='lisse'||q==='sort'),li=i?Math.min(46,(x-X(k[i-1][0]))*.42):0,ld=i<k.length-1?Math.min(46,(X(k[i+1][0])-x)*.42):0,on=cle===r;
    if(on){if(i){const e=ga?li:12;s+=`<path class="po" d="M${x} ${y}H${x-e}"/><circle class="pg${ga?' on':''}" data-r="${r}" data-c="g" cx="${x-e}" cy="${y}" r="4.500"/>`}if(i<k.length-1){const e=dr?ld:12;s+=`<path class="po" d="M${x} ${y}H${x+e}"/><circle class="pg${dr?' on':''}" data-r="${r}" data-c="d" cx="${x+e}" cy="${y}" r="4.500"/>`}}
    s+=`<rect class="k${on?' on':''}" data-r="${r}" x="${x-5}" y="${y-5}" width="10" height="10" transform="rotate(45 ${x} ${y})"/>`});
  s+=`<path class="te" d="M${E.tete*T.z-x0} 0V${H}"/>`;if(!k.length)s+=`<text class="vide-g" x="${borne((X(0)+X(n))/2,150,W-150)}" y="${H-10}">Double-clique sur la ligne pour poser une image clé</text>`;svg.innerHTML=s;
}
(function tour(){if(ouvert&&sale)vue();requestAnimationFrame(tour)})();
quand('projet vif sel tete joue',()=>{sale=true});corps.addEventListener('scroll',()=>{sale=true});new ResizeObserver(()=>{sale=true}).observe(G);$('#zoom').addEventListener('input',()=>{sale=true});corps.addEventListener('wheel',()=>{sale=true},{passive:true});
N.onclick=e=>{const b=e.target.closest('button');if(b){prop=b.dataset.p;cle=null;sale=true}};
const deY=y=>{const H=svg.clientHeight;return ech.a+(H-14-y)/(H-28)*(ech.b-ech.a)};
svg.addEventListener('pointerdown',e=>{
  if(e.button||!E.p?.duree)return;e.preventDefault();G.focus({preventScroll:true});const c=sujet();if(!c||c.verrou)return;const t=e.target,q=svg.getBoundingClientRect(),p=props(c).find(p=>p[0]===prop),n=c.b-c.a,r0=t.dataset.r===undefined?null:+t.dataset.r;
  if(r0===null){if(e.detail===2){const r=borne(Math.round(image(e.clientX))-c.a,0,n-1);change(()=>{const c=sujet(),v=t.classList.contains('prise-c')||!K(c,prop).length?valeur(c,prop,c.a+r):borne(deY(e.clientY-q.top),p[4],p[5]);c.cles=c.cles||{};const L=(c.cles[prop]||[]).filter(x=>x[0]!==r);L.push([r,+v.toFixed(4)]);c.cles[prop]=L.sort((a,b)=>a[0]-b[0])});cle=r;fait('cle');return}cle=null;sale=true;const m=ev=>allerA(Math.floor(image(ev.clientX)));m(e);suivreGeste(e,m,()=>{});return}
  cle=r0;sale=true;const ref=clone(K(c,prop)),i=ref.findIndex(x=>x[0]===r0),cote=t.dataset.c;let va=false;
  suivreGeste(e,ev=>{if(!va){if(Math.hypot(ev.clientX-e.clientX,ev.clientY-e.clientY)<3)return;va=true;debut()}const c=sujet(),L=clone(ref);
    if(cote){const x=(c.a+r0)*T.z-corps.scrollLeft,d=cote==='g'?x-(ev.clientX-q.left):ev.clientX-q.left-x,m=ref[i][2]||'lisse',A=cote==='g'?d>18:m==='lisse'||m==='entre',D=cote==='d'?d>18:m==='lisse'||m==='sort';L[i][2]=A&&D?'lisse':A?'entre':D?'sort':'direct'}
    else{const g=i?ref[i-1][0]+1:0,d=i<ref.length-1?ref[i+1][0]-1:n-1;let r=borne(Math.round(image(ev.clientX)-c.a),g,d),v=borne(deY(ev.clientY-q.top),p[4],p[5]);if(ev.shiftKey){if(Math.abs(ev.clientX-e.clientX)>Math.abs(ev.clientY-e.clientY))v=ref[i][1];else r=r0}L[i][0]=r;L[i][1]=+v.toFixed(4);cle=r}
    c.cles[prop]=L;vif()},ok=>{if(va){ok?fin():(cle=r0,abandon())}else if(!cote)allerA(c.a+r0);sale=true})});
G.addEventListener('keydown',e=>{if((e.key==='Delete'||e.key==='Backspace')&&cle!==null){e.preventDefault();e.stopPropagation();change(()=>{const c=sujet(),L=K(c,prop);const v=L.find(x=>x[0]===cle);c.cles[prop]=L.filter(x=>x[0]!==cle);if(!c.cles[prop].length&&v){if(c.cadre&&prop!=='tourner')c.cadre[prop]=v[1];else c[prop]=v[1]}});cle=null}});
