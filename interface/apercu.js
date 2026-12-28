// Lecture, cache des images, dessin de l'aperçu, poignées des calques
import {passage,corrigeImage} from './couleur.js';
import {dessinerDirect,prevoir,possible,trajet} from './direct.js';
import {E,FPS,$,quand,dit,borne,h,planA,calque,calqueSel,choisir,allerA,valeur,tempsDans,ratio,choisis,plusSel,clone,fait,regler,debut,vif,fin,abandon,erreur} from './etat.js';
const ecran=$('#ecran'),ctx=ecran.getContext('2d'),cadre=$('#cadre'),repere=$('#repere'),fantome=$('#fantome');
export let L=360;
// Un plan long est demandé par tranches de 3 s : on voit et on lit tout de suite.
const TR=75,LONG=112;
const cache=new Map();   // clé de tranche -> {n, blobs, octets, vu, rush, t0, vit, look, de, plan}
const parRush=new Map(); // rush -> Set(clés), pour retrouver une image déjà calculée après une coupe
const enVol=new Map(),rates=new Map();let octets=0;
export const nbTr=p=>p.b-p.a>LONG?Math.ceil((p.b-p.a)/TR):1;
const cleC=(p,k)=>p.cle+'@'+L+(nbTr(p)>1?'/'+k:'');
// Un plan sans effet : son image ne dépend que du moment de la vidéo. On réutilise alors ce qui est déjà calculé.
const pose=p=>E.p.calques.some(c=>c.a<p.b&&c.b>p.a);
const look=p=>p.rush&&p.genre==='plan'&&p.entree==='sec'&&!p.sortie&&!p.effets.length&&!p.lumieres.length&&!p.pulses&&!p.pousse&&!p.playback&&vite(p)===1&&!p.rampe&&!p.inverse&&!p.fige&&!p.stable&&!pose(p)&&!Object.values(p.cles||{}).some(k=>k.length)?JSON.stringify([L,E.p.format,p.style,p.force,p.cadre,p.couleur,p.miroir,p.tourner,p.remplir,p.lut,p.lut_force]):null;
const vite=p=>p.vitesse||1;
function voir(p,f,lk){ // {id,i,c,frais}
  const r=borne(f-p.a,0,p.b-p.a-1),k=nbTr(p)>1?Math.floor(r/TR):0,cle=cleC(p,k),c=cache.get(cle);
  if(c)return{id:cle+'#'+Math.min(r-c.de,c.n-1),i:Math.min(r-c.de,c.n-1),c,frais:true};
  const S=p.rush&&parRush.get(p.rush);if(!S)return null;let m=null;const t=tempsDans(p,r);
  for(const q of S){const x=cache.get(q),i=Math.round((t-x.t0)*FPS/x.vit),bon=lk&&x.look===lk;if(i<0||i>=x.n)continue;const note=(bon?4:0)+(x.plan===p.id?2:0)+x.vu/1e12;if(!m||note>m.note)m={id:q+'#'+i,i,c:x,frais:!!bon,note}}
  return m}
const couverte=(p,k,lk)=>{const n=nbTr(p),a=n>1?k*TR:0,b=n>1?Math.min(p.b-p.a,a+TR):p.b-p.a;if(cache.has(cleC(p,k)))return true;if(!lk)return false;for(let i=a;i<b;i+=6)if(!voir(p,p.a+i,lk)?.frais)return false;return !!voir(p,p.a+b-1,lk)?.frais};
const memo=new Map();quand('pret projet vif',()=>memo.clear());
export function etatTr(p,k){const q=cleC(p,k)+p.id+p.a;let v=memo.get(q);if(v===undefined){v=couverte(p,k,look(p));memo.set(q,v)}return v?2:enVol.has(cleC(p,k))?1:0}
export const pret=p=>{for(let k=0;k<nbTr(p);k++)if(etatTr(p,k)<2)return false;return true};
export const calculeA=p=>{for(let k=0;k<nbTr(p);k++)if(enVol.has(cleC(p,k)))return true;return false};
export const TRANCHE=TR;
const bm=new Map(); // "clé#i" -> ImageBitmap ou promesse
let brouillon=null,bEnVol=false,bVoulu=null,bCle='',affichee=null,dessine='';

// Ce que montre un plan, pour savoir si un rendu exact correspond encore à ce qu'on règle
const vusExacts=new Map();const aspect=p=>JSON.stringify([p,E.p.format,E.p.calques.filter(c=>c.a<p.b&&c.b>p.a)],(k,v)=>k==='cle'||k==='boite'||k==='volume'||k==='trajet'||k==='verrou'||k==='groupe'?undefined:v);
quand('projet ouvert',()=>{if(E.p&&!E.sale&&!E.geste){vusExacts.clear();for(const p of E.p.plans)vusExacts.set(p.cle,aspect(p))}});
const aJour=p=>!(E.geste||E.sale)||vusExacts.get(p.cle)===aspect(p);
let approx=true;
setInterval(()=>{if(E.p?.plans.length&&possible()&&!E.joue&&!E.geste&&!document.hidden)prevoir(Math.floor(E.tete),false)},400); // au calme, la suite de la vidéo se charge
function planifie(){
  if(possible()&&E.joue&&!approx)return; // pendant la lecture, le moteur sert d'abord les images de la vidéo
  if(!E.p||E.sale||E.geste||(E.tache&&E.tache.genre==='montage'))return;const P=E.p.plans;if(!P.length)return;
  const vivantes=new Set();for(const p of P)for(let k=0;k<nbTr(p);k++)vivantes.add(cleC(p,k));
  for(const [k,c] of enVol)if(!vivantes.has(k)){c.abort();enVol.delete(k)}
  if(octets>2.4e8)for(const [k,c] of cache){if(octets<=2.4e8)break;if(!vivantes.has(k)){cache.delete(k);parRush.get(c.rush)?.delete(k);octets-=c.octets;memo.clear()}} // les anciens réglages d'abord
  repos=false;const f=Math.floor(E.tete);let i=P.indexOf(planA(f));if(i<0)i=0;let vus=0;
  const max=possible()&&E.joue?1:2;for(let j=0;j<=P.length&&enVol.size<max;j++){
    const p=P[(i+j)%P.length],n=nbTr(p),lk=look(p),ici=n>1?Math.floor((f-p.a)/TR):0;
    for(let k=j?0:ici;k<(j===P.length?ici:n)&&enVol.size<max;k++){const q=cleC(p,k);if(octets>3e8&&++vus>12){repos=!enVol.size;return}if(cache.has(q)||enVol.has(q)||(rates.get(q)||0)>2||couverte(p,k,lk))continue;charge(p,k,q)}
  }
  repos=!enVol.size;
}
let repos=false;export const auRepos=()=>repos&&!E.sale;
setInterval(()=>{if(rates.size&&E.p){rates.clear();planifie()}},12000); // un calcul raté est retenté plus tard, il ne reste jamais bloqué
async function charge(p,k,q){
  const c=new AbortController(),n0=nbTr(p),de=n0>1?k*TR:0,meta={plan:p.id,rush:p.rush,look:look(p),vit:vite(p),t0:0};enVol.set(q,c);const src=clone(p),l=L;dit('cache');
  try{
    const r=await fetch(`/api/plan?id=${encodeURIComponent(p.id)}&cle=${encodeURIComponent(p.cle)}&l=${l}${n0>1?`&de=${de}&n=${TR}`:''}`,{signal:c.signal});
    if(!r.ok)throw r.status;
    const b=await r.arrayBuffer(),v=new DataView(b),n=v.getUint32(0,true),blobs=[];let o=4;
    for(let i=0;i<n;i++){const t=v.getUint32(o,true);o+=4;blobs.push(new Blob([new Uint8Array(b,o,t)],{type:'image/jpeg'}));o+=t}
    if(!n)throw 0;
    const met=(cle,a,B)=>{if(cache.has(cle)||!B.length)return;const oc=B.reduce((s,x)=>s+x.size,0);cache.set(cle,{...meta,de:a,t0:tempsDans(src,a),n:B.length,blobs:B,octets:oc,vu:performance.now()});octets+=oc;if(src.rush&&!src.inverse&&!src.fige){if(!parRush.has(p.rush))parRush.set(p.rush,new Set());parRush.get(p.rush).add(cle)}dit('pret',{id:p.id,blob:B[B.length>>1],k:Math.floor(a/TR),plan:src})};
    if(n0>1&&n>TR)for(let j=0;j<n0;j++)met(src.cle+'@'+l+'/'+j,j*TR,blobs.slice(j*TR,j*TR+TR));else met(q,de,blobs); // le moteur a tout envoyé d'un coup
    menage();
  }catch(e){if(!c.signal.aborted){if(e!==409)rates.set(q,(rates.get(q)||0)+1);await new Promise(r=>setTimeout(r,e===409?250:900))}}
  if(enVol.get(q)===c)enVol.delete(q);dit('cache');salir();planifie();
}
function menage(){
  if(octets<3.5e8||cache.size<4)return;const pres=new Set(),vifs=new Set();
  for(const p of E.p.plans)for(let k=0;k<nbTr(p);k++){const q=cleC(p,k),a=p.a+(nbTr(p)>1?k*TR:0);vifs.add(q);if(a+TR>E.tete-50&&a<E.tete+400)pres.add(q)}
  const T=[...cache].sort((a,b)=>a[1].vu-b[1].vu);
  for(const garde of [vifs,pres])for(const [k,c] of T){if(octets<3.5e8)return;if(!cache.has(k)||garde.has(k))continue;cache.delete(k);parRush.get(c.rush)?.delete(k);octets-=c.octets}
  memo.clear();
}
function source(p,f){const s=voir(p,f,look(p));if(s)s.c.vu=performance.now();return s}
function bitmap(s){
  const x=bm.get(s.id);if(x)return x.close?x:null;
  const pr=createImageBitmap(s.c.blobs[s.i]).then(b=>{if(bm.get(s.id)===pr){bm.set(s.id,b);salir()}else b.close()}).catch(()=>{if(bm.get(s.id)===pr)bm.delete(s.id)});bm.set(s.id,pr);return null;
}
function fenetre(f){ // décoder un peu en avance, libérer ce qui est loin de la tête
  const garde=new Set(),av=E.joue?16:3;let n=0;
  const tour=g=>{if(g<0||g>=E.p.duree)return;const p=planA(g),s=p&&source(p,g);if(!s)return;garde.add(s.id);if(n<6&&!bm.has(s.id)){n++;bitmap(s)}};
  for(let g=f;g<=f+av;g++)tour(g);tour(f-1);tour(f-2);
  if(bm.size>garde.size+10)for(const [k,b] of bm)if(!garde.has(k)&&b!==affichee){if(b.close)b.close();bm.delete(k)}
}
async function demandeBrouillon(){
  if(bEnVol||!bVoulu)return;const {f,sig}=bVoulu;bVoulu=null;bEnVol=true;
  try{const r=await fetch(`/api/image?f=${f}&l=${E.joue?240:360}`);if(r.ok){const b=await createImageBitmap(await r.blob());if(brouillon)brouillon.close();brouillon=b;bCle=sig;salir()}else throw 0}catch(e){await new Promise(r=>setTimeout(r,500));salir()}
  bEnVol=false;demandeBrouillon();
}
let corr=null,surv=null,direct=false,tSig='',tS=0;const tVoulu=k=>{if(k!==tSig){tSig=k;tS=performance.now();setTimeout(()=>salir(),370)}return tS};quand('direct',()=>salir());let sale=true;export const salir=()=>{sale=true};
const await0=c=>{const z=document.createElement('canvas');z.width=c.width;z.height=c.height;z.getContext('2d').drawImage(c,0,0);return z}; // garde l'image quand la taille change
function dessiner(){
  const p=E.p;if(!p||!p.plans.length)return;const f=Math.floor(E.tete),pl=planA(f);if(!pl)return;
  const R0=ratio(p.format),[w,ht]=R0<=1?[L,Math.round(L/R0)]:[Math.round(L*R0),L];
  if(ecran.width!==w||ecran.height!==ht){let z=null;try{if(ecran.width>10&&dessine)z=await0(ecran)}catch(e){}ecran.width=w;ecran.height=ht;if(z){const e=Math.max(w/z.width,ht/z.height);ctx.drawImage(z,(w-z.width*e)/2,(ht-z.height*e)/2,z.width*e,z.height*e)}}
  const s=source(pl,f),sur=E.apercuCouleur&&!E.joue,frais=!!(s&&s.frais)&&aJour(pl)&&!sur,sig=pl.cle+'#'+f;let img=s?bitmap(s):null,D=null;
  if(!frais||!img){D=dessinerDirect(pl,f,w,ht);if(possible())prevoir(f,E.joue)}
  approx=D?D.approx:!frais;
  if(D){ // aperçu direct : tout de suite, sans attendre le moteur
    ctx.drawImage(D.toile,0,0,w,ht);affichee=null;corr=null;direct=true;$('#calcul').hidden=E.geste||E.sale||!D.approx||frais;dit('dessine',ecran);
    if(!D.manque)repere.classList.remove('geste');fenetre(f);return}
  if(!frais&&!E.sale&&!E.geste&&bCle!==sig&&!bEnVol&&(!possible()||performance.now()-tVoulu(sig)>350)){bVoulu={f,sig};demandeBrouillon()}
  if(!frais&&brouillon&&(bCle===sig||!s))img=brouillon;
  $('#calcul').hidden=frais||E.geste||possible()&&E.joue;
  if((frais||bCle===sig)&&!E.geste&&!E.sale)corr=null;
  if(img&&(frais||!direct||!possible()||bCle===sig)){direct=false;if(img!==brouillon)affichee=img;ctx.imageSmoothingQuality='high';const r=img.width/img.height,R=w/ht;if(Math.abs(r-R)>.05){ctx.fillStyle='#000';ctx.fillRect(0,0,w,ht);const e=Math.min(w/img.width,ht/img.height);ctx.drawImage(img,(w-img.width*e)/2,(ht-img.height*e)/2,img.width*e,img.height*e)}else ctx.drawImage(img,0,0,w,ht);if(frais||bCle===sig)dessine=pl.cle;if(!E.joue){if(corr)corrigeImage(ctx,w,ht,corr);if(surv)corrigeImage(ctx,w,ht,surv)}dit('dessine',ecran)}
  if(!E.geste&&!E.sale&&dessine===pl.cle)repere.classList.remove('geste');
  fenetre(f);
}

// Horloge : l'élément audio donne l'heure
let audio=$('#audio'),base=0,tBase=0,sonOk=false,muet=false,jeton=0;
const repart=()=>{base=E.tete;tBase=performance.now()};
quand('ouvert',()=>{stop();audio.pause();sonOk=false});
quand('son',()=>charger(0));
async function charger(essai){ // nouveau mixage : on change de piste au même instant, sans couper l'image
  const j=++jeton,p=E.p;if(!p.duree){audio.pause();sonOk=false;repart();return}
  try{
    const r=await fetch('/api/son?cle='+encodeURIComponent(p.cle_son??''));if(!r.ok)throw 0;const b=await r.blob();if(j!==jeton)return;
    const url=essai<2?URL.createObjectURL(b):'/api/son?cle='+encodeURIComponent(p.cle_son??'')+'&e='+essai,n=new Audio();n.preload='auto';n.muted=muet;n.src=url;
    await new Promise((ok,ko)=>{n.oncanplay=ok;n.onerror=ko;n.load()});if(j!==jeton){URL.revokeObjectURL(url);return}
    const vieux=audio,pose=t=>new Promise(ok=>{n.onseeked=ok;n.currentTime=t;setTimeout(ok,300)});
    await pose(E.tete/FPS+(E.joue?.06:.001));if(j!==jeton)return;
    if(E.joue){try{await n.play()}catch(e){ // lecture refusée sur un nouvel élément : on garde l'ancien avec la nouvelle piste
      vieux.src=url;vieux.onloadedmetadata=()=>{vieux.currentTime=E.tete/FPS;if(E.joue)vieux.play().catch(()=>{});sonOk=true};return}}
    vieux.pause();if(vieux.src.startsWith('blob:'))URL.revokeObjectURL(vieux.src);vieux.removeAttribute('src');audio=n;sonOk=true;
    if(!E.joue){n.pause();n.currentTime=E.tete/FPS+.001}
  }catch(e){if(j===jeton&&essai<3){sonOk=false;repart();setTimeout(()=>{if(j===jeton)charger(essai+1)},400*(essai+1));return}if(j===jeton){sonOk=false;repart();erreur(new Error("Le son n'a pas pu être chargé. L'image reste lisible."))}}
}
export function couperSon(){muet=!muet;audio.muted=muet;return muet}
export function lire(){if(!E.p||!E.p.plans.length)return;if(E.tete>=E.p.duree-2)allerA(0);E.joue=true;E.sens=1;repart();if(sonOk){audio.currentTime=E.tete/FPS;audio.play().catch(()=>{sonOk=false;repart()})}dit('joue');fait('lire')}
// J K L : reculer, arrêter, avancer, et plus vite si on insiste
export function navette(d){if(!E.p?.plans.length)return;if(!d)return stop();const v=E.joue&&E.sens*d>0?Math.min(4,Math.abs(E.sens)*2):1;if(d>0&&v===1){stop();return lire()}if(d<0&&E.tete<1)return;audio.pause();E.joue=true;E.sens=d*v;repart();dit('joue')}
export function stop(){if(!E.joue)return;E.joue=false;E.sens=1;audio.pause();E.tete=Math.floor(E.tete);dit('joue');dit('tete');clearTimeout(tPlan);tPlan=setTimeout(planifie,120)}
export const bascule=()=>E.joue?stop():lire();
let tPlan=0,dernF=-1;
quand('tete',suite=>{if(suite)return;if(E.joue)repart();if(sonOk&&Math.abs(audio.currentTime*FPS-E.tete)>.6)audio.currentTime=E.tete/FPS+.001;salir();clearTimeout(tPlan);tPlan=setTimeout(planifie,120)});
function boucle(){
  if(E.joue&&E.p){
    const reel=base+(performance.now()-tBase)/1000*FPS;let f=E.sens===1?reel:base+(performance.now()-tBase)/1000*FPS*E.sens;
    if(f<=0&&E.sens<0){E.tete=0;stop()}
    else if(E.sens===1&&sonOk&&!audio.ended){f=audio.currentTime*FPS;if(audio.paused||audio.readyState<2)f=E.tete}
    if(!E.joue);else if(f>=E.p.duree-1||E.sens===1&&sonOk&&audio.ended){E.tete=E.p.duree-1;stop()}
    else{E.tete=f;if(Math.floor(f)!==dernF){dernF=Math.floor(f);sale=true}dit('tete',true)}
  }
  if(sale){sale=false;dessiner()}
  requestAnimationFrame(boucle);
}
let tProj=0;quand('projet',()=>{salir();taille();clearTimeout(tProj);tProj=setTimeout(planifie,90)});quand('vif',()=>{salir();placer()});quand('tete sel joue',()=>placer());quand('tache',planifie);
export function finesse(){L=L===360?540:360;salir();planifie();dit('cache')}

// Taille de l'aperçu
let W=0,H=0;
export function taille(){const s=$('#scene'),m=document.body.classList.contains('pleinecran')?0:18,r=ratio(E.p?.format);let w=Math.max(40,s.clientWidth-m*2),ht=Math.max(40,s.clientHeight-m*2);if(w/ht>r)w=ht*r;else ht=w/r;W=Math.floor(w);H=Math.floor(ht);cadre.style.width=W+'px';cadre.style.height=H+'px';placer()}
new ResizeObserver(taille).observe($('#scene'));
export const dansApercu=(x,y)=>{const r=cadre.getBoundingClientRect();return E.p?.plans.length&&x>r.left&&x<r.right&&y>r.top&&y<r.bottom?{x:(x-r.left)/r.width,y:(y-r.top)/r.height}:null};

// Cadre de sélection
const pasTrajet=(c,f)=>[0,...trajet(c,f-c.a)];
function geo(c){const f=Math.floor(E.tete),[,dx,dy,ds,dr]=pasTrajet(c,f),t=valeur(c,'taille',f)*ds,b=c.boite||[.4,.2];return{dx,dy,ds,dr,x:(valeur(c,'x',f)+dx)*W,y:(valeur(c,'y',f)+dy)*H,w:b[0]*t*W,h:b[1]*t*H,r:valeur(c,'rot',f)+dr,t}}
function traceTrajet(c){const z=$('#trajet'),T=c&&!E.joue&&c.attache&&c.trajet;z.toggleAttribute('hidden',!T?.length);if(!T?.length)return;const f=Math.floor(E.tete),P=T.map(([k,dx,dy])=>[(valeur(c,'x',c.a+k)+dx)*W,(valeur(c,'y',c.a+k)+dy)*H]),g=geo(c);z.setAttribute('viewBox',`0 0 ${W} ${H}`);z.innerHTML=`<polyline points="${P.map(p=>p.map(v=>v.toFixed(1)).join()).join(' ')}"/>${P.filter((_,i)=>i%5===0).map(([x,y])=>`<circle cx="${x.toFixed(1)}" cy="${y.toFixed(1)}" r="2"/>`).join('')}<circle class="ici" cx="${g.x}" cy="${g.y}" r="6"/>`}
let fant='';
function placer(){
  const c=calqueSel(),f=Math.floor(E.tete),ok=c&&c.genre!=='reglage'&&!E.joue&&f>=c.a&&f<c.b;repere.hidden=!ok;traceTrajet(c);if(!ok)return;repere.classList.toggle('fixe',!!c.verrou);
  const g=geo(c),w=Math.max(16,g.w),ht=Math.max(16,g.h);repere.style.width=w+'px';repere.style.height=ht+'px';repere.style.transform=`translate(${g.x-w/2}px,${g.y-ht/2}px) rotate(${g.r}deg)`;
  const s=[c.id,c.nom,c.rush,c.texte,c.teinte,c.police,c.couleur,E.vMenu].join();if(s===fant)return;fant=s;fantome.style.backgroundImage='';fantome.innerHTML='';
  if(c.rush)fantome.style.backgroundImage=`url("${E.p.rushs.find(r=>r.id===c.rush)?.vignette||''}")`;
  else if(c.genre==='texte'){const T=c.texte.split('\n'),p=`100px "P-${c.police}",Anton`;ctx.save();ctx.font=p;const w=Math.max(60,...T.map(t=>ctx.measureText(t).width));ctx.restore();fantome.innerHTML=`<svg viewBox="0 0 ${w} ${T.length*115}" preserveAspectRatio="none">${T.map((t,i)=>`<text x="${w/2}" y="${i*115+95}" text-anchor="middle" style="font:${h(p.replace(/"/g,"'"))}" fill="rgb(${c.couleur})">${h(t)}</text>`).join('')}</svg>`}
  else if(!('texte' in c)){const a=E.menu?.categories.flatMap(k=>k.articles).find(a=>a.type===c.genre&&a.valeur===c.nom);if(c.genre!=='forme'&&c.genre!=='spectre'&&a&&a.vignette)fantome.style.backgroundImage=`url("${a.vignette}&v=${E.vMenu}")`}
  else{const n=(c.texte||' ').length*50;fantome.innerHTML=`<svg viewBox="0 0 ${n} 100" preserveAspectRatio="none"><text x="0" y="90" textLength="${n}" lengthAdjust="spacingAndGlyphs" font-family="${c.genre==='titre'?'Rocker':'Anton'}" font-size="100" fill="${{or:'#ffcc55',turquoise:'#4fe6da'}[c.teinte]||(c.genre==='neon'?'#ff6fc0':'#e8eff6')}">${h(c.texte)}</text></svg>`}
}
export function touche(px,py){const f=Math.floor(E.tete);for(let i=E.p.calques.length-1;i>=0;i--){const c=E.p.calques[i];if(f<c.a||f>=c.b||c.genre==='reglage'||c.cache||c.verrou)continue;const g=geo(c),a=-g.r*Math.PI/180,dx=px-g.x,dy=py-g.y;if(Math.abs(dx*Math.cos(a)-dy*Math.sin(a))<=Math.max(12,g.w/2)&&Math.abs(dx*Math.sin(a)+dy*Math.cos(a))<=Math.max(12,g.h/2))return c}return null}
cadre.addEventListener('pointerdown',e=>{
  if(e.button||!E.p?.plans.length||e.target.id==='direct'||E.visee)return;const r=cadre.getBoundingClientRect(),px=e.clientX-r.left,py=e.clientY-r.top,p=e.target.dataset.p;let c=calqueSel();
  if(!p&&(!repere.contains(e.target)||c?.genre==='reglage')){c=touche(px,py);if(!c){const q=planA(Math.floor(E.tete));if(q)choisir('plan',q.id);return}if(e.shiftKey)return plusSel('calque',c.id);if(!E.multi.includes(c.id))choisir('calque',c.id);else{E.sel={type:'calque',id:c.id};dit('sel')}}
  if(!c||c.genre==='reglage'||c.verrou)return;stop();e.preventDefault();document.activeElement?.blur?.();
  const g=geo(c),x0=g.x/W,y0=g.y/H,d0=Math.hypot(px-g.x,py-g.y)||1,a0=Math.atan2(py-g.y,px-g.x);let bouge=false,autres=[];
  suivreGeste(e,ev=>{
    const x=ev.clientX-r.left,y=ev.clientY-r.top;if(!bouge){if(Math.hypot(x-px,y-py)<3)return;c=calque(c.id);if(!c)return;bouge=true;autres=E.multi.includes(c.id)?choisis().calques.filter(x=>x!==c&&!x.verrou).map(x=>({x,X:valeur(x,'x',E.tete|0),Y:valeur(x,'y',E.tete|0)})):[];debut();if(!possible())repere.classList.add('geste')}
    if(p==='rot'){let q=g.r+(Math.atan2(y-g.y,x-g.x)-a0)*180/Math.PI;q=((q+180)%360+360)%360-180;const z=Math.round(q/45)*45;if(ev.shiftKey)q=Math.round(q/15)*15;else if(Math.abs(q-z)<3)q=z;regler(c,'rot',+(q-g.dr).toFixed(1))}
    else if(p)regler(c,'taille',+borne(g.t/g.ds*Math.hypot(x-g.x,y-g.y)/d0,.2,3).toFixed(3));
    else{let nx=x0+(x-px)/W,ny=y0+(y-py)/H;if(Math.abs(nx-.5)*W<6)nx=.5;if(Math.abs(ny-.5)*H<6)ny=.5;regler(c,'x',+borne(nx-g.dx,0,1).toFixed(4));regler(c,'y',+borne(ny-g.dy,0,1).toFixed(4));for(const o of autres){regler(o.x,'x',+borne(o.X+nx-x0,0,1).toFixed(4));regler(o.x,'y',+borne(o.Y+ny-y0,0,1).toFixed(4))}}
    vif();
  },ok=>{if(bouge){if(ok){fin();fait(p==='rot'?'tourner':p?'agrandir':'deplacer')}else abandon()}});
});
// Écrire directement dans l'image
cadre.addEventListener('dblclick',e=>{
  const c=calqueSel();if(!c||!('texte' in c)||e.target.id==='direct')return;const z=document.createElement('textarea'),id=c.id;z.id='direct';z.value=c.texte;z.spellcheck=false;z.maxLength=c.genre==='texte'?400:60;z.setAttribute('aria-label','Texte');
  const n=Math.max(1,c.texte.split('\n').length);z.style.fontSize=borne(repere.offsetHeight/n*.62,13,90)+'px';repere.append(z);repere.classList.add('ecrit');z.focus();z.select();
  z.oninput=()=>{const c=calque(id);if(!c)return;debut();c.texte=c.genre==='texte'?z.value:z.value.replace(/\n/g,' ');vif()};
  z.onkeydown=ev=>{ev.stopPropagation();if(ev.key==='Escape'||ev.key==='Enter'&&(!ev.shiftKey&&c.genre!=='texte'||ev.metaKey||ev.ctrlKey)){ev.preventDefault();z.blur()}};
  z.onblur=()=>{z.remove();repere.classList.remove('ecrit');if(E.geste)fin()}});
// Geste au pointeur, une mise à jour par image affichée ; Échap annule
export function suivreGeste(e,bouge,fini){
  let der=null,raf=0;const id=e.pointerId,w=window;
  const m=ev=>{if(ev.pointerId!==id)return;der=ev;if(!raf)raf=requestAnimationFrame(()=>{raf=0;const d=der;der=null;if(d)bouge(d)})};
  const f=(ev,ok)=>{w.removeEventListener('pointermove',m);w.removeEventListener('pointerup',u);w.removeEventListener('pointercancel',x);w.removeEventListener('keydown',k,true);cancelAnimationFrame(raf);if(ok&&der)bouge(der);der=null;fini&&fini(ok,ev)};
  const u=ev=>{if(ev.pointerId===id)f(ev,true)},x=ev=>f(ev,false),k=ev=>{if(ev.key==='Escape'){ev.preventDefault();ev.stopPropagation();f(ev,false)}};
  w.addEventListener('pointermove',m);w.addEventListener('pointerup',u);w.addEventListener('pointercancel',x);w.addEventListener('keydown',k,true);
}
quand('ouvert',()=>{for(const c of enVol.values())c.abort();enVol.clear();cache.clear();parRush.clear();memo.clear();rates.clear();octets=0;for(const b of bm.values())b.close&&b.close();bm.clear();affichee=null;if(brouillon)brouillon.close();brouillon=null;bCle=dessine='';ctx.clearRect(0,0,ecran.width,ecran.height);dit('cache');salir();planifie()});
boucle();

// Pendant un réglage de couleur, ou au survol d'un look : aperçu immédiat, le vrai rendu suit
export function filtre(av,ap){if(!possible())corr=passage(av,ap);salir()}
export function survoler(av,ap){E.apercuCouleur=ap&&possible()?ap:null;surv=ap&&!possible()?passage(av,ap):null;salir()}
