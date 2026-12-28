// Timeline : règle, forme d'onde, plans, sons, calques, images clés
import {sonVideo,E,FPS,$,quand,dit,borne,h,planA,plan,calque,son,rush,choisir,allerA,debut,vif,fin,abandon,clone,change,decalerCles,ordre,enVideo,deplacerPlan,fait,tempsDans,dansSel,plusSel,choisirTous,choisis,duGroupe} from './etat.js';
import {ico} from './icones.js';import {pret,auRepos,etatTr,nbTr,TRANCHE,suivreGeste,stop} from './apercu.js';import {crete} from './sons.js';
const corps=$('#tl-corps'),dedans=$('#tl-dedans'),haut=$('#tl-plans'),zone=$('#tl-calques'),noms=$('#tl-noms-calques'),regle=$('#tl-regle'),g=regle.getContext('2d'),tete=$('#tete'),zoom=$('#zoom'),aimantee=$('#aimantee');
export const T={z:2,aimant:true,amp:1};let ajuste=true,sale=true,vw=100,drag=null;const ZM=24;
const zMin=()=>Math.max(.02,(vw-24)/Math.max(1,E.p?.duree||1));
export const salir=()=>{sale=true};
export const COUL=Object.fromEntries(['nuit','rouge','turquoise','violet','or','noirblanc','naturel'].map(k=>[k,`var(--p-${k})`]));
// Le canvas lit les mêmes variables que la feuille de style
const css={};export const teinte=n=>css[n]||(css[n]=getComputedStyle(document.documentElement).getPropertyValue('--'+n).trim()||'#888');
window.addEventListener('load',()=>{for(const k in css)delete css[k];salir()});
export const NOMS={couronne:'Couronne',diamant:'Diamant',billets:'Billets',pieces:'Pièces',voiture:'Voiture',flamme:'Flamme',etoile:'Étoile',coeur:'Cœur',gryzzz:'Logo Gryzzz'};
export const titre=c=>'texte' in c?(c.texte.replace(/\n/g,' ')||'Texte vide'):c.genre==='reglage'?'Calque de réglage':c.genre==='spectre'?'Spectre':c.genre==='forme'?({rect:'Rectangle',cercle:'Cercle',ligne:'Ligne',fleche:'Flèche',triangle:'Triangle',cadre:'Cadre',trait:'Trait'}[c.forme]||'Forme'):c.rush?(rush(c.rush)?.nom||'Vidéo'):(E.menu?.categories.flatMap(k=>k.articles).find(a=>a.type===c.genre&&a.valeur===c.nom)?.nom||NOMS[c.nom]||c.nom);

export function zoomer(z,cx=vw/2){const f=(corps.scrollLeft+cx)/T.z;T.z=borne(z,zMin(),Math.max(ZM,zMin()));ajuste=T.z<=zMin()*1.001;larg();corps.scrollLeft=f*T.z-cx;salir();poseTete()}
export function tout(){ajuste=true;T.z=zMin();larg();corps.scrollLeft=0;salir();poseTete()}
function larg(){dedans.style.width=Math.max(vw,(E.p?.duree||0)*T.z+24)+'px';const m=zMin();zoom.value=Math.log(T.z/m)/Math.log(Math.max(1.01,ZM/m))*100;zoom.style.setProperty('--v',zoom.value+'%')}
zoom.addEventListener('input',()=>{const m=zMin();zoomer(m*Math.pow(Math.max(1.01,ZM/m),zoom.value/100),borne(E.tete*T.z-corps.scrollLeft,0,vw))});
corps.addEventListener('wheel',e=>{if(e.ctrlKey||e.metaKey){e.preventDefault();zoomer(T.z*Math.exp(-borne(e.deltaY,-60,60)*.012),e.clientX-corps.getBoundingClientRect().left)}},{passive:false});
let gz=1;for(const n of ['gesturestart','gesturechange','gestureend'])corps.addEventListener(n,e=>{e.preventDefault();if(n==='gesturestart')gz=T.z;else if(n==='gesturechange')zoomer(gz*e.scale,e.clientX-corps.getBoundingClientRect().left)});
corps.addEventListener('scroll',()=>{noms.style.transform=`translateY(${-corps.scrollTop}px)`;salir();poseTete()});
new ResizeObserver(()=>{vw=corps.clientWidth||100;if(ajuste)T.z=zMin();else T.z=Math.max(T.z,zMin());larg();salir();poseTete()}).observe(corps);

function poseTete(){const x=E.tete*T.z-corps.scrollLeft;tete.style.transform=`translateX(${x}px)`;tete.style.visibility=E.p?.duree&&x>=-6&&x<=vw+2?'':'hidden'}
quand('tete',suite=>{if(E.joue&&!drag){const x=E.tete*T.z-corps.scrollLeft;if(x>vw*.94||x<0)corps.scrollLeft=E.tete*T.z-vw*.08}else if(!suite&&!drag){const x=E.tete*T.z-corps.scrollLeft;if(x>vw-10||x<0)corps.scrollLeft=E.tete*T.z-vw/2}poseTete()});
export const image=x=>(x-corps.getBoundingClientRect().left+corps.scrollLeft)/T.z;

// Aimant
function aimante(f,opt={}){
  if(!T.aimant||!E.p)return Math.round(f);let m=null,d=9/T.z;const t=v=>{const e=Math.abs(v-f);if(e<d){d=e;m=v}};
  const B=E.p.battements;let a=0,b=B.length;while(a<b){const k=a+b>>1;B[k]<f?a=k+1:b=k}for(const k of [a-1,a])if(B[k]!==undefined)t(B[k]);
  t(0);t(E.p.duree);for(const x of E.p.reperes)t(x);if(opt.tete!==false)t(E.tete);if(opt.plans)for(const p of E.p.plans)t(p.a);if(opt.sauf)for(const c of E.p.calques)if(c.id!==opt.sauf){t(c.a);t(c.b)}
  if(m!==null){aimantee.style.transform=`translateX(${Math.round(m)*T.z-corps.scrollLeft}px)`;aimantee.style.opacity=.8;return Math.round(m)}
  aimantee.style.opacity=0;return Math.round(f);
}
const lache=()=>{aimantee.style.opacity=0;drag=null;salir()};

// Dessin
const vues=new Map(),blocs={plan:new Map(),calque:new Map(),son:new Map(),nom:new Map()};
// Vignettes par vidéo et par moment : elles restent justes quand on coupe, rogne ou déplace
quand('pret',({blob,k,plan:p})=>{const de=nbTr(p)>1?k*TRANCHE:0,t=tempsDans(p,de+Math.min(TRANCHE,p.b-p.a-de)/2),K=p.rush||p.id;if(!vues.has(K))vues.set(K,[]);const V=vues.get(K),i=V.findIndex(v=>Math.abs(v.t-t)<.4);
  const u=URL.createObjectURL(blob);if(i>=0){const x=V[i].u;setTimeout(()=>URL.revokeObjectURL(x),400);V.splice(i,1)}V.push({t,u,id:p.id});if(V.length>150)URL.revokeObjectURL(V.shift().u);for(const b of blocs.plan.values())b.vue='';salir()});
function vueA(p,t){const V=vues.get(p.rush||p.id);let m=null,d=1e9;if(V)for(const v of V){const e=Math.abs(v.t-t)-(v.id===p.id?.3:0);if(e<d){d=e;m=v}}return m?m.u:p.rush?rush(p.rush)?.vignette||'':''}
function bandeVues(p,w,el){ // une image tous les ~90 px, au bon moment de la vidéo
  const n=p.genre==='fin'?0:Math.min(60,Math.max(1,Math.round(w/96)));let H='';for(let i=0;i<n;i++){const u=vueA(p,tempsDans(p,(i+.5)/n*(p.b-p.a)));H+=u?`<s style="background-image:url('${h(u)}')"></s>`:'<s></s>'}el.innerHTML=H}
quand('ouvert',()=>{for(const V of vues.values())for(const v of V)URL.revokeObjectURL(v.u);vues.clear();ajuste=true;tout()});
function tenir(m,liste,hote,creer,maj){const vus=new Set();for(const o of liste){vus.add(o.id);let b=m.get(o.id);if(!b){b={el:creer(o),sig:''};b.el.dataset.id=o.id;hote.append(b.el);m.set(o.id,b)}maj(b,o)}for(const [k,b] of m)if(!vus.has(k)){b.el.remove();m.delete(k)}}
const div=(c,t='')=>{const d=document.createElement('div');d.className=c;d.innerHTML=t;return d};
const lent=q=>q.fige?'Figée':q.inverse?'Envers':q.rampe?'Rampe':q.vitesse!==1?String(+q.vitesse.toFixed(2)).replace('.',',')+'x':'';
let voies=1;
export function lignes(){const V=[];for(const c of E.p.calques){const v=V.at(-1),d=v?.L.at(-1);if(c.genre==='texte'&&d?.genre==='texte'&&c.a>=d.b)v.L.push(c);else V.push({id:c.id,L:[c]})}return V}
// Pendant un geste : le plan porté suit la main ; en rognant un début, la suite reste en place jusqu'au lâcher
const ecart=q=>T.porte?.id===q.id?T.porte.dx:T.trou&&q.a>=T.trou.a?T.trou.d*T.z:0;
function rangSons(){const fins=[],r=new Map();for(const s of [...E.p.sons].sort((a,b)=>a.a-b.a)){let i=fins.findIndex(x=>x<=s.a);if(i<0)i=fins.length<3?fins.length:fins.indexOf(Math.min(...fins));fins[i]=s.a+s.duree;r.set(s.id,i)}voies=Math.max(1,fins.length);return r}
const decoupe=(ru,q)=>{const O=ru.onde;if(!O||!O.length||!ru.duree)return null;const a=q.t/ru.duree*O.length,b=(q.t+q.duree/FPS*(q.vitesse||1))/ru.duree*O.length;return O.slice(Math.floor(a),Math.max(Math.floor(a)+1,Math.ceil(b)))};
export function rendre(){
  sale=false;const p=E.p;if(!p)return;const x0=corps.scrollLeft,z=T.z,a=x0/z-2,b=(x0+vw)/z+2;dessineRegle(x0);
  tenir(blocs.plan,p.plans.filter(q=>q.b>a&&q.a<b),haut,()=>div('plan','<div class="vues"></div><div class="bande"></div><div class="marques"></div><span class="bord g"></span><span class="bord d"></span>'),(bl,q)=>{
    const s=bl.el.style,w=Math.max(2,(q.b-q.a)*z-1);s.transform=`translateX(${q.a*z+ecart(q)}px)`;s.width=w+'px';
    const vs=[q.rush,q.genre,q.t.toFixed(1),q.b-q.a,Math.round(w/96),q.vitesse,q.inverse,q.fige].join();if(bl.vue!==vs&&!(drag==='bord'&&bl.vue)){bl.vue=vs;bandeVues(q,w,bl.el.firstChild)}
    const sig=[q.genre,q.style,q.entree,q.sortie,q.effets.map(e=>e.nom),q.lumieres,dansSel(q.id),w<26,T.porte?.id===q.id,q.vitesse,q.rampe,q.inverse,q.fige].join();if(bl.sig===sig)return;bl.sig=sig;
    const c=bl.el.children;bl.el.className='plan '+q.genre+(dansSel(q.id)?' sel':'')+(T.porte?.id===q.id?' porte':'');
    c[1].style.background=q.genre==='fin'?'var(--eteint)':COUL[q.style]||'#888';
    const m=[];if(q.entree!=='sec')m.push(q.entree);for(const e of q.effets)m.push(e.nom);if(q.sortie)m.push(q.sortie);if(q.lumieres.length)m.push('lumieres');c[2].innerHTML=w<26?'':m.map(ico).join('')+(lent(q)?`<em>${lent(q)}</em>`:'');c[2].style.display=(m.length||lent(q))&&w>=26?'':'none'});
  // sons
  const rg=rangSons(),hs=voies*27+3;
  tenir(blocs.son,p.sons.filter(q=>q.a+q.duree>a&&q.a<b),zone,o=>div('sonb'+(o.rush?' mien':''),'<canvas></canvas>'+(o.rush?'<b class="bord g"></b><b class="bord d"></b>':'')+'<span></span>'),(bl,q)=>{
    const s=bl.el.style,w=Math.max(8,q.duree*z-1);s.transform=`translate(${q.a*z+(T.trou&&!q.rush?ecart(q):0)}px,${rg.get(q.id)*27+3}px)`;s.width=w+'px';bl.el.classList.toggle('sel',dansSel(q.id));
    const ru=q.rush&&rush(q.rush),pk=ru?decoupe(ru,q):crete(q.nom),sig=[q.t,q.duree,q.fondu_e,q.fondu_s,Math.round(w),!!pk,q.titre,q.volume,teinte('onde-son')].join();if(sig===bl.sig)return;bl.sig=sig;bl.el.lastChild.textContent=q.titre||q.nom;bl.el.title=q.titre||q.nom;
    const cv=bl.el.firstChild,W=Math.min(1200,Math.round(w));cv.width=W;cv.height=24;const k=cv.getContext('2d');k.fillStyle=teinte('onde-son');if(pk)for(let i=0;i<W;i+=2){const v=pk[Math.floor(i/W*pk.length)]*Math.min(1,q.volume)*22*Math.min(1,q.fondu_e?i/W*q.duree/FPS/q.fondu_e:1,q.fondu_s?(1-i/W)*q.duree/FPS/q.fondu_s:1);k.fillRect(i,12-v/2,1.4,Math.max(1,v))}});
  // calques : le premier rang est devant ; les textes qui se suivent partagent une ligne
  const VO=lignes(),n=VO.length,rangDe=new Map();VO.forEach((v,i)=>v.L.forEach(c=>rangDe.set(c.id,n-1-i)));const y=c=>hs+rangDe.get(c.id)*30;
  tenir(blocs.calque,p.calques.filter(q=>q.b>a&&q.a<b),zone,()=>div('calque','<span></span><i class="cl"></i><b class="bord g"></b><b class="bord d"></b>'),(bl,q)=>{
    const s=bl.el.style,w=Math.max(6,(q.b-q.a)*z-1);s.transform=`translate(${q.a*z+(T.trou?ecart(q):0)}px,${y(q)+3}px)`;s.width=w+'px';
    const L=[...new Set(Object.values(q.cles).flat().map(k=>k[0]))].sort((a,b)=>a-b);bl.el.className='calque '+q.genre+(q.verrou?' verrou':'')+(q.cache?' cache':'')+(q.groupe?' groupe':'')+(dansSel(q.id)?' sel':'')+(L.length?' aclef':'');
    const sig=titre(q)+L.join()+z.toFixed(4);if(sig===bl.sig)return;bl.sig=sig;bl.el.firstChild.textContent=titre(q);bl.el.children[1].innerHTML=L.map(f=>`<em class="los-tl" data-f="${f}" style="left:${borne(f*z,6,w-6)}px" title="Image clé (clic droit : adoucir)"></em>`).join('')});
  tenir(blocs.nom,[{id:'#sons',sons:1},...VO],noms,o=>o.sons?div('nomc','<i>'+ico('sons')+'</i><span>Sons</span>'):div('nomc','<i></i><span></span><button class="oeil"></button><button class="cad"></button><i class="prise" title="Glisser pour passer devant ou derrière">'+ico('prise')+'</i>'),(bl,q)=>{
    if(q.sons){bl.el.style.height=hs+'px';return}const c0=q.L[0],nom=q.L.length>1?`Textes (${q.L.length})`:titre(c0);bl.el.classList.toggle('sel',q.L.some(c=>dansSel(c.id)));if(!bl.el.classList.contains('bouge'))bl.el.style.transform=`translateY(${y(c0)}px)`;
    const sig=c0.genre+nom+!!c0.cache+!!c0.verrou;if(sig!==bl.sig){bl.sig=sig;bl.el.children[0].innerHTML=ico(c0.genre);bl.el.children[1].textContent=nom;bl.el.title=nom;const [,,o,k]=bl.el.children;o.innerHTML=ico(c0.cache?'oeil0':'oeil');o.title=c0.cache?'Montrer':'Cacher';o.setAttribute('aria-label',o.title+' '+nom);o.classList.toggle('on',!!c0.cache);k.innerHTML=ico(c0.verrou?'cadenas':'cadenas0');k.title=c0.verrou?'Déverrouiller':'Verrouiller';k.setAttribute('aria-label',k.title+' '+nom);k.classList.toggle('on',!!c0.verrou)}});
  zone.style.height=hs+n*30+'px';zone.style.setProperty('--hs',hs+'px');
  let as=zone.querySelector('.astuce');if(!n&&p.plans.length){if(!as){as=div('astuce','Un objet ou un texte choisi à gauche se pose ici, au-dessus de ta vidéo.');zone.append(as)}as.style.top=hs+9+'px'}else as?.remove();
  const faits=p.plans.filter(pret).length;$('#etat-cache').textContent=!p.plans.length?'':faits===p.plans.length||auRepos()?'Aperçu prêt':'Aperçu en préparation';
}
function dessineRegle(x0){
  const d=window.devicePixelRatio||1,W=vw,Ht=70,p=E.p,z=T.z;if(regle.width!==Math.round(W*d)){regle.width=Math.round(W*d);regle.height=Ht*d;regle.style.width=W+'px'}
  g.setTransform(d,0,0,d,0,0);g.fillStyle=teinte('panneau');g.fillRect(0,0,W,24);g.fillStyle=teinte('fond-tl');g.fillRect(0,24,W,46);if(!p.duree)return;
  const fs=z*FPS,pas=[.2,.5,1,2,5,10,15,30,60,120].find(s=>s*fs>=64)||300,X=f=>f*z-x0;
  g.font='11px -apple-system,"Helvetica Neue",Arial,sans-serif';g.textBaseline='middle';
  for(let s=Math.floor(x0/fs/pas)*pas;s*fs-x0<W;s+=pas){if(s<0||s*FPS>p.duree)continue;const x=s*fs-x0;if(x>W-34)continue;const q=Math.round(s*10)/10;g.fillStyle=teinte('eteint');g.fillRect(x,14,1,6);g.fillStyle=teinte('doux');g.fillText(Math.floor(q/60)+':'+String(Math.floor(q%60)).padStart(2,'0')+(pas<1?'.'+Math.round(q*10%10):''),x+4,10)}
  // temps et phrases
  const B=p.battements,pb=B.length>1?(B[1]-B[0])*z:99,ph=new Set(p.phrases.map(Math.round));
  B.forEach((f,i)=>{const x=X(f);if(x<-1||x>W+1)return;const fort=i%4===0;if(!fort&&pb<7||fort&&pb<2)return;g.fillStyle=fort?'rgba(150,185,215,.30)':'rgba(150,185,215,.13)';g.fillRect(x,24,1,46)});
  // onde
  const O=p.onde,n=O.length,fin=Math.min(W,X(p.duree));if(n){g.fillStyle=teinte('onde');for(let x=Math.max(0,X(0));x<fin;x+=3){const i=(x+x0)/z/p.duree*n,j=Math.max(i+1,(x+3+x0)/z/p.duree*n);let v=0;for(let k=Math.floor(i);k<j&&k<n;k++)v=Math.max(v,O[k]);const t=Math.max(1,Math.min(44,v*38*T.amp));g.fillRect(x,47-t/2,2,t)}}
  for(const f of ph){const x=X(f);if(x<-12||x>W)continue;g.fillStyle=teinte('phrase');g.fillRect(x,24,1.5,46);g.beginPath();g.moveTo(x,24);g.lineTo(x+9,24);g.lineTo(x,33);g.fill()}
  for(const f of p.reperes){const x=X(f);if(x<-8||x>W+8)continue;g.fillStyle=teinte('cle');g.beginPath();g.moveTo(x-5,2);g.lineTo(x+5,2);g.lineTo(x+5,10);g.lineTo(x,16);g.lineTo(x-5,10);g.fill();g.globalAlpha=.45;g.fillRect(x,16,1,54);g.globalAlpha=1}
  // ce qui est déjà calculé
  for(const q of p.plans){if(X(q.b)<0||X(q.a)>W)continue;const n=nbTr(q);for(let k=0;k<n;k++){const a=X(n>1?q.a+k*TRANCHE:q.a),b=X(n>1?Math.min(q.b,q.a+(k+1)*TRANCHE):q.b),e=etatTr(q,k);g.fillStyle=e===2?teinte('turq'):e?teinte('attente'):teinte('filet');g.fillRect(a,21,Math.max(1,b-a),3)}}
}
(function tour(){if(sale)rendre();requestAnimationFrame(tour)})();
quand('projet vif sel cache menu crete',salir);quand('projet',()=>{if(ajuste)T.z=zMin();else T.z=Math.max(T.z,zMin());larg();poseTete()});

// Gestes
corps.addEventListener('pointerdown',e=>{
  if(!E.p?.duree||e.button)return;const y=e.clientY-corps.getBoundingClientRect().top;if(e.offsetX>corps.clientWidth&&e.target===corps||y>corps.clientHeight)return;
  document.activeElement?.blur?.();const t=e.target,f0=image(e.clientX),bord=t.classList.contains('bord')?(t.classList.contains('g')?'g':'d'):null;
  const b=t.closest('.plan,.calque,.sonb');e.preventDefault();
  if(!b)return e.shiftKey?cadreSel(e):frotte(e);
  const id=b.dataset.id,ty=b.classList.contains('plan')?'plan':b.classList.contains('sonb')?'son':'calque';if(e.shiftKey){plusSel(ty,id);return}
  if(!bord&&ty==='calque'&&e.detail===2&&calque(id)?.groupe){choisirTous(duGroupe(calque(id)));return}
  if(b.classList.contains('plan')){
    const p=plan(id),P=E.p.plans,i=P.indexOf(p);choisir('plan',id);
    if(p.queue){allerA(borne(Math.floor(f0),p.a,p.b-1));return}
    if(!bord)return porterPlan(e,p,f0);
    if(enVideo())return rogner(e,p,bord,f0);
    if(bord==='g'&&!i||bord==='d'&&i===P.length-1){allerA(borne(Math.floor(f0),p.a,p.b-1));return}
    const ig=bord==='g'?i-1:i;let G,D,ref;drag='bord';
    return suivreGeste(e,ev=>{if(!G){if(Math.abs(ev.clientX-e.clientX)<3)return;debut();G=E.p.plans[ig];D=E.p.plans[ig+1];ref={c:D.a,t:D.t}}
      const c=borne(aimante(ref.c+image(ev.clientX)-f0),G.a+3,D.b-3);G.b=D.a=c;if(D.playback)D.t=ref.t+(c-ref.c)/FPS;vif()},ok=>{lache();if(G)ok?fin():abandon()});
  }
  const estSon=b.classList.contains('sonb'),type=estSon?'son':'calque',k=t.classList.contains('los-tl')?+t.dataset.f:null,tous=E.multi.length>1&&E.multi.includes(id)&&!bord&&k===null;if(!tous)choisir(type,id);if(!estSon&&calque(id)?.verrou)return;let c=null,ref,autres=[];drag=type;
  suivreGeste(e,ev=>{
    if(!c){if(Math.abs(ev.clientX-e.clientX)<3)return;c=estSon?son(id):calque(id);if(!c)return;debut();ref=clone(c);if(tous){const M=choisis();autres=[...M.calques,...M.sons].filter(x=>x!==c&&!x.verrou).map(x=>({x,a:x.a,l:'b' in x?x.b-x.a:null}))}}
    const d=image(ev.clientX)-f0,D=E.p.duree;
    if(estSon&&bord){const mx=Math.floor(((rush(ref.rush)?.duree||1e6)-ref.t)*FPS/(ref.vitesse||1));if(bord==='g'){c.a=borne(aimante(ref.a+d,{plans:1}),Math.max(0,Math.ceil(ref.a-ref.t*FPS)),ref.a+ref.duree-3);c.t=Math.max(0,ref.t+(c.a-ref.a)/FPS);c.duree=ref.a+ref.duree-c.a}else c.duree=borne(aimante(ref.a+ref.duree+d,{plans:1}),ref.a+3,Math.min(sonVideo(ref)?1e9:D,ref.a+mx))-ref.a}
    else if(estSon){c.a=borne(aimante(ref.a+d,{plans:1}),0,Math.max(0,D-2))}
    else if(k!==null){const n=borne(aimante(ref.a+k+d)-ref.a,0,ref.b-ref.a-1);for(const p in ref.cles){const L=ref.cles[p];if(!L.some(x=>x[0]===k))continue;const o=L.filter(x=>x[0]!==k&&x[0]!==n);o.push([n,...L.find(x=>x[0]===k).slice(1)]);c.cles[p]=o.sort((a,b)=>a[0]-b[0])}}
    else if(bord==='g'){const V=ref.genre==='video';c.a=borne(aimante(ref.a+d,{plans:1,sauf:id}),V?Math.max(0,Math.ceil(ref.a-ref.t*FPS/ref.vitesse)):0,ref.b-4);if(V)c.t=Math.max(0,ref.t+(c.a-ref.a)/FPS*ref.vitesse);decalerCles(c,ref,c.a-ref.a)}
    else if(bord==='d'){c.b=borne(aimante(ref.b+d,{plans:1,sauf:id}),ref.a+4,ref.genre==='video'?Math.min(D,ref.a+Math.floor(((rush(ref.rush)?.duree||1e6)-ref.t)*FPS/ref.vitesse)):D);decalerCles(c,ref,0)}
    else{const l=ref.b-ref.a;let a=aimante(ref.a+d,{plans:1,sauf:id});if(a===Math.round(ref.a+d))a=aimante(ref.b+d,{plans:1,sauf:id})-l;c.a=borne(a,0,Math.max(0,D-l));c.b=c.a+l}
    if(autres.length){const v=c.a-ref.a;for(const o of autres){o.x.a=borne(o.a+v,0,Math.max(0,D-(o.l||2)));if(o.l)o.x.b=o.x.a+o.l}}
    vif()},ok=>{lache();if(c)ok?fin():abandon();else if(tous)choisir(type,id);else if(k!==null){const q=calque(id);if(q)allerA(q.a+k)}});
});
// Sans morceau : rogner un bord décale toute la suite, sans jamais laisser de trou
function rogner(e,p,bord,f0){
  const i=E.p.plans.indexOf(p),R={plans:clone(E.p.plans),calques:clone(E.p.calques),sons:clone(E.p.sons)},o=R.plans[i],v=o.vitesse||1,n=o.b-o.a,bulle=$('#duree-geste');let va=false;drag='bord';
  const libre=!o.rush||o.fige,av=Math.floor((o.fin_rush-o.t)*FPS/v),ar=Math.floor(o.t*FPS/v+1e-6),queue=bord==='d'!==!!o.inverse; // le bord touche la fin ou le début de la vidéo source
  const max=libre?1e6:queue?(o.fin_rush?Math.max(n,av):1e6):n+ar;
  suivreGeste(e,ev=>{
    if(!va){if(Math.abs(ev.clientX-e.clientX)<3)return;va=true;stop();debut()}
    const d=image(ev.clientX)-f0,P=E.p,s=bord==='d'?borne(aimante(o.b+d)-o.b,3-n,max-n):-borne(aimante(o.a+d)-o.a,n-max,n-3);
    P.plans.forEach((q,k)=>{const r=R.plans[k];if(k<i)return;if(k===i){q.b=r.b+s;if(!queue&&!libre)q.t=Math.max(0,r.t-s*v/FPS);q.cles=clone(r.cles||{});decalerCles(q,r,bord==='g'?-s:0)}else{q.a=r.a+s;q.b=r.b+s}});P.duree=P.plans.at(-1).b;
    for(const L of ['calques','sons'])P[L].forEach((c,k)=>{if(L==='sons'&&c.rush)return;const r=R[L][k],suit=bord==='d'?r.a>=o.b:r.a>o.a||r.a===o.a&&s>0,m=suit?Math.max(bord==='d'?0:o.a,r.a+s)-r.a:0;c.a=r.a+m;if('b' in c)c.b=Math.max(c.a+3,Math.min(r.b+m,P.duree))});
    T.trou=bord==='g'?{a:o.a,d:-s}:null;
    bulle.textContent=((n+s)/FPS).toFixed(n+s<FPS?2:1).replace('.',',')+' s';bulle.style.opacity=1;bulle.style.transform=`translateX(${borne(ev.clientX-corps.getBoundingClientRect().left,30,vw-30)}px)`;
    vif()},ok=>{T.trou=null;bulle.style.opacity=0;lache();if(!va)return;if(!ok){abandon();return}fin();const q=plan(p.id);allerA(bord==='g'?q.a:q.b-1);fait('rogner')});
}
// ⇧ glisser dans le vide : tout ce que le cadre touche est choisi
function cadreSel(e){const z=document.createElement('div');z.id='lasso';document.body.append(z);let R=null;suivreGeste(e,ev=>{R={l:Math.min(e.clientX,ev.clientX),t:Math.min(e.clientY,ev.clientY),r:Math.max(e.clientX,ev.clientX),b:Math.max(e.clientY,ev.clientY)};Object.assign(z.style,{left:R.l+'px',top:R.t+'px',width:R.r-R.l+'px',height:R.b-R.t+'px'})},ok=>{z.remove();if(!ok||!R)return;choisirTous([...corps.querySelectorAll('.calque,.sonb,.plan')].filter(b=>{const q=b.getBoundingClientRect();return q.left<R.r&&q.right>R.l&&q.top<R.b&&q.bottom>R.t}).map(b=>b.dataset.id))})}
function porterPlan(e,p,f0){
  const x0=e.clientX,s0=corps.scrollLeft;let rang=null,va=false;
  suivreGeste(e,ev=>{
    if(!va){if(E.p.plans.length<2||Math.abs(ev.clientX-x0)<6)return;va=true;stop();drag='porte'}
    const r=corps.getBoundingClientRect();if(ev.clientX>r.right-26)corps.scrollLeft+=16;else if(ev.clientX<r.left+26)corps.scrollLeft-=16;
    T.porte={id:p.id,dx:ev.clientX-x0+corps.scrollLeft-s0};const f=image(ev.clientX),A=E.p.plans.filter(q=>q.id!==p.id);rang=A.filter(q=>(q.a+q.b)/2<f).length;
    montrePose(rang===E.p.plans.findIndex(q=>q.id===p.id)?plan(p.id).a:rang<A.length?A[rang].a:E.p.duree);salir();
  },ok=>{T.porte=null;montrePose(null);lache();if(!ok)return;if(va)deplacerPlan(p.id,rang);else{stop();allerA(borne(Math.floor(f0),p.a,p.b-1))}});
}
function frotte(e){const etait=E.joue;stop();if(e.target===zone||e.target===dedans)choisir(null);drag='tete';const m=ev=>allerA(Math.floor(image(ev.clientX)+.001));m(e);suivreGeste(e,ev=>{const r=corps.getBoundingClientRect();if(ev.clientX>r.right-20)corps.scrollLeft+=14;else if(ev.clientX<r.left+20)corps.scrollLeft-=14;m(ev)},()=>{lache();if(etait)dit('relire')})}
noms.addEventListener('pointerdown',e=>{
  const n=e.target.closest('.nomc');if(!n||n.dataset.id==='#sons'||e.button)return;const V0=lignes(),i0=V0.findIndex(v=>v.id===n.dataset.id),c=V0[i0]?.L.find(c=>c.id===E.sel?.id)||V0[i0]?.L[0];if(!c)return;if(e.target.closest('.oeil,.cad')){const k=e.target.closest('.oeil')?'cache':'verrou',v=!c[k];change(()=>V0[i0].L.forEach(x=>x[k]=v));return}if(e.shiftKey)return plusSel('calque',c.id);choisir('calque',c.id);if(E.tete<c.a||E.tete>=c.b)allerA(c.a);if(!e.target.closest('.prise'))return;e.preventDefault();
  const N=V0.length,r0=N-1-i0,hs=parseInt(zone.style.getPropertyValue('--hs'));let r=r0;n.classList.add('bouge');
  suivreGeste(e,ev=>{const y=borne(hs+r0*30+ev.clientY-e.clientY,hs,hs+(N-1)*30);n.style.transform=`translateY(${y}px)`;r=Math.round((y-hs)/30)},ok=>{n.classList.remove('bouge');if(ok&&r!==r0){const [v]=V0.splice(i0,1);V0.splice(N-1-r,0,v);const I=V0.flatMap(v=>v.L.map(c=>c.id));change(P=>P.calques.sort((a,b)=>I.indexOf(a.id)-I.indexOf(b.id)))}salir()});
});
$('#poignee').addEventListener('pointerdown',e=>{const h0=$('#timeline').offsetHeight;suivreGeste(e,ev=>document.documentElement.style.setProperty('--bas',borne(h0+e.clientY-ev.clientY,190,window.innerHeight-330)+'px'))});
export function supprCle(id,f){change(()=>{const c=calque(id);for(const p in c.cles)if(c.cles[p].length===1&&c.cles[p][0][0]===f){c[p]=c.cles[p][0][1];c.cles[p]=[]}else c.cles[p]=c.cles[p].filter(x=>x[0]!==f)})}
export function montrePose(f){aimantee.className=f===null?'':'pose';aimantee.style.opacity=f===null?0:1;if(f!==null)aimantee.style.transform=`translateX(${f*T.z-corps.scrollLeft}px)`}
export function cibleA(x,y){const r=$('#tl-vue').getBoundingClientRect();if(x<r.left||x>r.right||y<r.top||y>r.bottom||!E.p?.plans.length)return null;const f=borne(Math.floor(image(x)),0,E.p.duree-1),dy=y-r.top;const pl=planA(f);return {f,plan:pl,surPiste:dy>24&&dy<132,dessus:dy>=132,bord:f-pl.a<pl.b-f?pl.a:pl.b}}
