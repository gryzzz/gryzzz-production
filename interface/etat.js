// État du projet, appels au moteur, historique, sauvegarde automatique
export const FPS=25;
export const E={p:null,sel:null,multi:[],tete:0,sens:1,joue:false,menu:null,tache:null,vMenu:1,sale:false,geste:false,passe:[],futur:[],sauve:'ok'};
const ecoute={};
export const quand=(e,f)=>e.split(' ').forEach(x=>(ecoute[x]=ecoute[x]||[]).push(f));
export const dit=(e,d)=>(ecoute[e]||[]).forEach(f=>f(d));
export const $=s=>document.querySelector(s);
export const borne=(v,a,b)=>Math.min(b,Math.max(a,v));
export const h=t=>String(t??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
export const FORMATS=['9:16','16:9','1:1','4:5'],ratio=f=>{const [a,b]=(f||'9:16').split(':');return a/b};
export const clone=o=>JSON.parse(JSON.stringify(o));
export const neuf=p=>p+Date.now().toString(36)+Math.floor(Math.random()*1e6).toString(36);

export async function api(chemin,corps){
  let r;
  try{r=await fetch('/api/'+chemin,corps===undefined?{}:{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(corps)})}
  catch(e){throw new Error("Le moteur ne répond pas. Ferme puis rouvre Gryzzz Production.")}
  let j=null;try{j=await r.json()}catch(e){}
  if(!r.ok)throw new Error(j&&j.erreur||"Le moteur a renvoyé une erreur ("+r.status+").");
  return j;
}
export function toast(t,err){const d=document.createElement('div');d.className='toast'+(err?' err':'');d.textContent=t;const T=$('#toasts');while(T.children.length>2)T.firstChild.remove();T.append(d);setTimeout(()=>d.remove(),err?7000:2600)}
export const erreur=e=>{journal('message : '+(e.message||e)+(e.stack?' '+e.stack:''));toast(e.message||String(e),true)};
// Ce qui casse dans la page va dans le journal du Mac : sans ça, un bug reste invisible
let nJ=0;function journal(t){if(nJ++<60)fetch('/api/journal',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({texte:t})}).catch(()=>{})}
addEventListener('error',e=>{if(e.message&&!/ResizeObserver/.test(e.message))journal('erreur : '+e.message+' '+(e.filename||'').split('/').pop()+':'+e.lineno+':'+e.colno)});
addEventListener('unhandledrejection',e=>{const r=e.reason;if(r?.name!=='AbortError')journal('promesse : '+(r?.stack||r?.message||r))});

export const planA=f=>{const P=E.p?E.p.plans:[];let a=0,b=P.length-1;while(a<=b){const m=a+b>>1,p=P[m];if(f<p.a)b=m-1;else if(f>=p.b)a=m+1;else return p}return null};
export const plan=id=>E.p.plans.find(p=>p.id===id);
export const calque=id=>E.p.calques.find(c=>c.id===id);
export const son=id=>E.p.sons.find(c=>c.id===id);
export const rush=id=>E.p.rushs.find(r=>r.id===id);
const trouve={plan,calque,son};
const selDe=t=>E.p&&E.sel&&E.sel.type===t?trouve[t](E.sel.id):null;
export const enVideo=()=>E.p?.mode!=='musique';
export const fait=(quoi,d)=>dit('fait',{quoi,d}); // un vrai geste vient d'aboutir (le guide écoute)
export const planSel=()=>selDe('plan'),calqueSel=()=>selDe('calque'),sonSel=()=>selDe('son');
export function choisir(type,id){const s=type?{type,id}:null,m=E.multi.length;E.multi=[];if(!m&&JSON.stringify(s)===JSON.stringify(E.sel))return;E.sel=s;dit('sel')}
// Sélection multiple : E.sel reste celui qu'on règle à droite, E.multi contient tout le monde
export const dansSel=id=>E.sel?.id===id||E.multi.includes(id);
export function plusSel(type,id){if(!E.sel)return choisir(type,id);const M=new Set(E.multi.length?E.multi:[E.sel.id]);if(M.has(id)&&M.size>1){M.delete(id);if(E.sel.id===id){const x=[...M][0];E.sel={type:typeDe(x),id:x}}}else M.add(id);E.multi=M.size>1?[...M]:[];dit('sel')}
export function choisirTous(ids){ids=ids.filter(typeDe);if(!ids.length)return choisir(null);E.sel={type:typeDe(ids[0]),id:ids[0]};E.multi=ids.length>1?ids:[];dit('sel')}
export const typeDe=id=>calque(id)?'calque':son(id)?'son':plan(id)?'plan':null;
export const choisis=()=>{const I=E.multi.length?E.multi:E.sel?[E.sel.id]:[];return{calques:E.p.calques.filter(c=>I.includes(c.id)),sons:E.p.sons.filter(c=>I.includes(c.id)),plans:E.p.plans.filter(c=>I.includes(c.id))}};
export const duGroupe=c=>c?.groupe?E.p.calques.filter(x=>x.groupe===c.groupe).map(x=>x.id):c?[c.id]:[];
export function grouper(oui=true){const L=choisis().calques;if(oui&&L.length<2){toast('Choisis plusieurs calques avec ⇧ clic, puis groupe-les.');return}const g=oui?neuf('g'):null;change(()=>L.forEach(c=>c.groupe=g));toast(oui?`${L.length} calques groupés.`:'Groupe défait.')}
export function allerA(f,suite){E.tete=borne(f,0,Math.max(0,(E.p?.duree||1)-1));dit('tete',!!suite)}

// Historique : instantané pris au début du geste, validé à la fin
const CH=['nom','format','plans','calques','sons','reglages','reperes'];
export const photo=()=>{const o={};CH.forEach(k=>o[k]=E.p[k]);return JSON.stringify(o)};
const sansCle=s=>s.replace(/"(cle|boite)":("[^"]*"|\[[^\]]*\])/g,'');
let avant=null;
export function debut(){if(avant===null)avant=photo();E.geste=true}
export const vif=()=>dit('vif');
export function fin(){
  E.geste=false;if(avant===null)return;const a=avant;avant=null;queue();
  if(sansCle(a)===sansCle(photo())){dit('projet');return}
  E.passe.push(a);if(E.passe.length>200)E.passe.shift();E.futur=[];envoyer();
}
export function abandon(){E.geste=false;if(avant!==null){Object.assign(E.p,JSON.parse(avant));avant=null;mesurer();dit('projet')}}
export function change(f){debut();f(E.p);fin()}
export function noter(a){E.passe.push(a);E.futur=[];dit('sauve')}
function saute(de,vers){if(!de.length||E.geste||E.tache&&E.tache.genre!=='export')return;vers.push(photo());Object.assign(E.p,JSON.parse(de.pop()));mesurer();verifieSel();envoyer()}
export const annuler=()=>saute(E.passe,E.futur);
export const retablir=()=>saute(E.futur,E.passe);
export function verifieSel(){if(E.multi.length){E.multi=E.multi.filter(typeDe);if(E.multi.length<2)E.multi=[]}if(E.sel&&!selDe(E.sel.type)){E.sel=null;dit('sel')}}

// Le moteur range à part les mouvements de type « dedans » ; ici tout est dans la même liste d'effets
function aEnvoyer(){const o=JSON.parse(photo()),A=(E.menu?.categories||[]).flatMap(c=>c.articles),ef=new Set(A.filter(a=>a.type==='effet').map(a=>a.valeur)),de=new Set(A.filter(a=>a.type==='dedans'&&!ef.has(a.valeur)).map(a=>a.valeur));
  for(const p of o.plans){const d=p.effets.find(e=>de.has(e.nom));if(d){p.dedans=d.nom;p.effets=p.effets.filter(e=>!de.has(e.nom))}}return o}
let enCours=false,encore=false,cleSon='';
function etatS(s){E.sauve=s;dit('sauve')}
function verifSon(){const p=E.p,k=p.duree?(p.cle_son??JSON.stringify([p.musique,p.duree,p.sons])):'';if(k!==cleSon){cleSon=k;dit('son')}}
const norme=p=>{
  p.mode=p.mode||(p.musique?'musique':'video');p.reperes=p.reperes||[];for(const k of ['sons','calques','plans','rushs','onde','battements','phrases'])p[k]=p[k]||[];p.calques.forEach(c=>{c.cles=c.cles||{};if(c.genre==='reglage'){c.couleur=c.couleur||{};c.effets=c.effets||[]}});p.sons.forEach(x=>{if(x.rush)x.t=x.t||0});
  for(const q of p.plans){q.volume=q.volume??(p.mode==='video'?1:0);q.vitesse=q.vitesse||1;q.rampe=q.rampe??null;q.couleur=q.couleur||{};q.lumieres=q.lumieres||[];q.effets=q.effets||[];q.cles=q.cles||{};if(q.dedans){if(!q.effets.some(e=>e.nom===q.dedans))q.effets.push({nom:q.dedans,force:1});q.dedans=null}}
  return p};
// Le son séparé d'une vidéo : il ne bouge pas quand on touche à l'image. S'il dure plus longtemps qu'elle, la fin reste noire
export const sonVideo=x=>!!x?.rush&&rush(x.rush)?.type==='video';
export function queue(P=E.p){if(!P||!enVideo())return;const L=P.plans.filter(p=>!p.queue),v=P.plans.find(p=>p.queue),a=L.at(-1)?.b||0,b=L.length?Math.max(0,...P.sons.filter(sonVideo).map(s=>s.a+s.duree)):0;
  if(b-a>=3)L.push(v?Object.assign(v,{a,b}):{...clone(L.at(-1)),id:'queue',queue:true,genre:'fin',rush:null,t:0,volume:0,entree:'sec',sortie:null,effets:[],lumieres:[],cles:{},cle:'queue'+(b-a),a,b});P.plans=L;P.duree=L.at(-1)?.b||0}
// La durée d'un montage sans morceau est la fin de son dernier plan
function mesurer(){queue();if(enVideo())E.p.duree=E.p.plans.at(-1)?.b||0;if(E.tete>=E.p.duree){E.tete=Math.max(0,E.p.duree-1);dit('tete')}}
// Action du serveur qui renvoie le projet entier
export async function action(chemin,corps,o={}){
  await attendreSauve();const a=photo(),p=E.p,r=norme(await api(chemin,corps));if(p.id!==r.id&&p!==E.p)return false;
  avant=null;E.geste=false;E.p=r;const bouge=sansCle(a)!==sansCle(photo());
  if(o.oublie){E.passe=[];E.futur=[]}else if(bouge){E.passe.push(a);E.futur=[]}
  E.sale=false;mesurer();verifieSel();etatS('ok');dit('projet');dit('tete');verifSon();return bouge;
}
export function envoyer(){E.sale=true;etatS('cours');dit('projet');if(enCours){encore=true;return}pousse()}
async function pousse(){
  enCours=true;encore=false;const p=E.p;
  try{
    const r=norme(await api('projet',aEnvoyer()));
    if(p!==E.p||encore);
    else if(!E.geste){E.p=r;E.sale=false;etatS('ok');mesurer();verifieSel();dit('projet');verifSon()}
    else{ // geste en cours : on récupère les empreintes sans y toucher
      for(const n of r.plans){const x=plan(n.id);if(x)x.cle=n.cle}for(const n of r.calques){const x=calque(n.id);if(x&&!x.boite)x.boite=n.boite}
      p.cle_son=r.cle_son;E.sale=false;etatS('ok');verifSon()}
  }catch(e){if(p===E.p){etatS('err');erreur(e)}}
  enCours=false;if(encore)pousse();
}
export const attendreSauve=async()=>{while(enCours)await new Promise(r=>setTimeout(r,40))};
export async function recharger(vide){
  const p=norme(await api('etat'));avant=null;E.geste=false;encore=false;if(vide){E.passe=[];E.futur=[];E.sel=null;E.tete=0;cleSon='?';dit('sel')}
  E.p=p;E.sale=false;E.tete=borne(E.tete,0,Math.max(0,p.duree-1));verifieSel();etatS('ok');dit('projet');dit('tete');if(vide)dit('ouvert');verifSon();
}

// Travaux longs
export async function suivre(){
  for(;;){
    let t;try{t=await api('tache')}catch(e){E.tache=null;dit('tache');erreur(e);return false}
    if(!t.genre){E.tache=null;dit('tache');if(t.erreur){erreur(new Error(t.erreur));return false}return t}
    E.tache=t;dit('tache');await new Promise(r=>setTimeout(r,250));
  }
}

// Images clés
const doux=t=>t*t*(3-2*t),pente=(t,dep,arr)=>dep&&arr?doux(t):dep?t*t:arr?1-(1-t)*(1-t):t; // chaque clé adoucit son arrivée, son départ, les deux ou rien
const auCadre=(c,p)=>c.cadre&&(p==='z'||p==='cx'||p==='cy');
export const base=(c,p)=>auCadre(c,p)?c.cadre[p]:c[p]??(p==='opacite'||p==='taille'?1:0);
export const poserBase=(c,p,v)=>{if(auCadre(c,p))c.cadre[p]=v;else c[p]=v};
export function valeur(c,prop,f){
  const k=c.cles&&c.cles[prop];if(!k||!k.length)return base(c,prop);const r=f-c.a;
  if(r<=k[0][0])return k[0][1];
  for(let i=1;i<k.length;i++)if(r<=k[i][0]){const [a,u,p='lisse']=k[i-1],[b,v,q='lisse']=k[i];return u+(v-u)*pente((r-a)/Math.max(1,b-a),p==='lisse'||p==='sort',q==='lisse'||q==='entre')}
  return k[k.length-1][1];
}
export const aCles=(c,p)=>!!(c.cles&&c.cles[p]&&c.cles[p].length);
export function poserCle(c,prop,r,v){const k=c.cles[prop]=c.cles[prop]||[];const i=k.findIndex(x=>x[0]===r);if(i>=0)k[i][1]=v;else{k.push([r,v]);k.sort((a,b)=>a[0]-b[0])}}
export function regler(c,prop,v){if(aCles(c,prop))poserCle(c,prop,borne(Math.floor(E.tete)-c.a,0,c.b-c.a-1),v);else poserBase(c,prop,v)}
export function decalerCles(c,ref,da){ // un bord a bougé : les images clés restent à leur place dans le temps
  const L=c.b-c.a;for(const p in ref.cles||{}){const k=ref.cles[p];if(!k.length)continue;const d=r=>valeur(ref,p,ref.a+r);
    let n=k.map(([f,...v])=>[f-da,...v]).filter(x=>x[0]>=0&&x[0]<L);
    if(!n.length)n=[[0,d(da)]];else{if(k[0][0]-da<0&&n[0][0]>0)n.unshift([0,d(da)]);if(k[k.length-1][0]-da>=L&&n[n.length-1][0]<L-1)n.push([L-1,d(da+L-1)])}
    c.cles[p]=n}
}

// Gestes sur les plans, calques et sons
export function couperA(f){
  f=Math.floor(f);const c=calqueSel();
  if(c&&f>c.a+1&&f<c.b-1){fait('couper');change(P=>{const n=clone(c),ref=clone(c);n.id=neuf('c');n.a=f;c.b=f;if(c.genre==='video')n.t=c.t+(f-c.a)/FPS*(c.vitesse||1);decalerCles(c,ref,0);decalerCles(n,ref,f-ref.a);P.calques.splice(P.calques.indexOf(c)+1,0,n)});return}
  const so=sonSel();if(so&&so.rush&&f>so.a+1&&f<so.a+so.duree-1){fait('couper');change(P=>{const n=clone(so);n.id=neuf('s');n.a=f;n.t=so.t+(f-so.a)/FPS*(so.vitesse||1);n.duree=so.a+so.duree-f;n.fondu_e=0;so.duree=f-so.a;so.fondu_s=0;P.sons.push(n)});return}
  const p=planA(f);if(!p||p.queue)return;
  if(f-p.a<2||p.b-f<2){toast("Clique au milieu d'un plan dans la timeline, puis coupe.");return}
  fait('couper');
  change(P=>{const n=clone(p),m=tempsDans(p,f-p.a),z=tempsDans(p,p.b-p.a);n.id=neuf('p');n.a=f;if(p.inverse){n.t=p.t;p.t=m}else n.t=m;if(p.rampe&&!p.inverse){p.vitesse=borne((m-p.t)*FPS/(f-p.a),.1,4);n.vitesse=borne((z-m)*FPS/(p.b-f),.1,4);p.rampe=n.rampe=null}n.entree='sec';const rf=clone(p);p.b=f;p.sortie=null;decalerCles(p,rf,0);decalerCles(n,rf,f-p.a);P.plans.splice(P.plans.indexOf(p)+1,0,n);E.sel={type:'plan',id:n.id}});dit('sel');
}
export function fusionner(p){
  if(enVideo())return retirerPlan(p);
  const P=E.p.plans,i=P.indexOf(p);if(P.length<2){toast('Il faut garder au moins un plan.');return}
  const v=i?P[i-1]:P[1];change(()=>{if(i)v.b=p.b;else{v.t=Math.max(0,v.t-(p.b-p.a)/FPS*vit(v));v.a=p.a}P.splice(i,1);E.sel={type:'plan',id:v.id}});dit('sel');
}
// Position dans la vidéo d'origine (s) pour l'image r du plan
const vit=p=>p.vitesse||1;
export const tempsDans=(p,r)=>p.fige?p.t:p.t+(p.inverse?1-avance(p.rampe,r/Math.max(1,p.b-p.a)):avance(p.rampe,r/Math.max(1,p.b-p.a)))*(p.b-p.a)*vit(p)/FPS;
// Rampes : part de la vidéo déjà vue à la part u du plan (0..1), et vitesse relative
const tr01=v=>{v=v<0?0:v>1?1:v;return v*v*(3-2*v)},FORTES={coup:u=>u<.3?2.6-2.25*tr01(u/.3):u>.72?.35+2.25*tr01((u-.72)/.28):.35,arrivee:u=>2.8-2.45*tr01(u/.55),depart:u=>.35+2.45*tr01((u-.45)/.55)};
export const ALLURE=FORTES; // comme moteur/studio.py (profil)
const pas=new Map();function avanceN(rampe,n){const k=rampe+n;let c=pas.get(k);if(!c){c=new Float32Array(n+1);for(let i=0;i<n;i++)c[i+1]=c[i]+FORTES[rampe]((i+.5)/n);const m=c[n]/n;for(let i=0;i<=n;i++)c[i]/=m;pas.set(k,c);if(pas.size>200)pas.clear()}return c}
// Instant exact de la vidéo montré par l'image k du plan (s)
export function instant(p,k){if(p.fige)return p.t;const n=p.b-p.a;if(p.inverse)k=n-1-k;return p.t+(FORTES[p.rampe]&&!p.inverse?avanceN(p.rampe,n)[borne(k,0,n)]:k)*(p.vitesse||1)/FPS}
const CUMUL={};
export function avance(rampe,u){
  if(!ALLURE[rampe])return u;let c=CUMUL[rampe];if(!c){c=[0];for(let i=0;i<100;i++)c.push(c[i]+ALLURE[rampe]((i+.5)/100));const f=c[100];CUMUL[rampe]=c=c.map(x=>x/f)}
  const x=borne(u,0,1)*100,i=Math.min(99,Math.floor(x));return c[i]+(c[i+1]-c[i])*(x-i)}
// Recolle les plans dans cet ordre. Ce qui est posé dessus suit son plan ; retourne combien de choses sont parties avec un plan retiré
export function recoller(ordre,anciens=E.p.plans.map(p=>({id:p.id,a:p.a,b:p.b}))){
  const P=E.p;ordre=ordre.filter(p=>!p.queue);let a=0,perdus=0;for(const p of ordre){const n=p.b-p.a;p.a=a;p.b=a+=n}P.plans=ordre;P.duree=a;const N=new Map(ordre.map(p=>[p.id,p]));
  const suit=x=>{const o=anciens.find(p=>x.a>=p.a&&x.a<p.b)||anciens.at(-1),n=o&&N.get(o.id);if(n){const d=n.a+Math.min(x.a-o.a,n.b-n.a-1)-x.a;x.a+=d;if('b' in x)x.b=Math.max(x.a+3,Math.min(x.b+d,a));return true}
    if(!('b' in x)||x.b<=o.b){perdus++;return false} // posé seulement sur le plan retiré
    const s=anciens.slice(anciens.indexOf(o)+1).map(p=>N.get(p.id)).find(Boolean);if(!s){perdus++;return false}const l=x.b-o.b,na=s.a;decalerCles(x,clone(x),o.b-x.a);x.a=na;x.b=Math.min(a,na+Math.max(3,l));return true};
  P.calques=P.calques.filter(suit);P.sons=P.sons.filter(x=>x.rush||suit(x));queue(P);return perdus}
// Retire l'image et le son du même moment, la suite des deux se recolle
export function retirerTout(p){const {a,b}=p,n=b-a;change(P=>{const S=[];for(const s of P.sons){if(!s.rush){S.push(s);continue}const f=s.a+s.duree,v=(s.vitesse||1)/FPS;if(f<=a){S.push(s);continue}if(s.a>=b){s.a-=n;S.push(s);continue}
    if(s.a<a)S.push({...clone(s),duree:a-s.a,fondu_s:0});if(f>b)S.push({...clone(s),id:s.a<a?neuf('s'):s.id,a,t:s.t+(b-s.a)*v,duree:f-b,fondu_e:0})}
  recoller(P.plans.filter(q=>q!==p));P.sons=[...S.filter(s=>s.rush),...P.sons.filter(s=>!s.rush)];queue(P);E.sel=null});dit('sel');allerA(Math.min(a,E.p.duree-1))}
export function retirerPlan(p){
  if(p.queue){toast('Ici, seul le son continue. Raccourcis-le sur la piste Sons, ou pose une vidéo à la suite.');return}
  let n=0;const i=E.p.plans.indexOf(p),d=p.a,sonne=!(p.volume>0)&&E.p.sons.some(s=>sonVideo(s)&&s.a<p.b&&s.a+s.duree>p.a);change(P=>{n=recoller(P.plans.filter(q=>q!==p));const s=P.plans[Math.min(i,P.plans.length-1)];E.sel=s?{type:'plan',id:s.id}:null});dit('sel');
  allerA(Math.min(d,E.p.duree-1));fait('supprimer');if(n)toast(`Plan retiré, avec ${n>1?n+' éléments posés':"l'élément posé"} dessus. ⌘Z pour revenir.`);else if(sonne)toast("Image retirée, le son n'a pas bougé. Clic droit pour retirer les deux.")}
// Glisser un plan ailleurs : sans morceau tout se décale, avec un morceau les coupes restent sur les temps
export function deplacerPlan(id,rang){
  const P=E.p.plans,i=P.findIndex(p=>p.id===id);if(i<0||rang===i||P[i].queue)return;const L=[...P],[p]=L.splice(i,1);L.splice(rang,0,p);
  change(()=>{if(enVideo())recoller(L);else{const S=P.map(q=>[q.a,q.b]);L.forEach((q,k)=>[q.a,q.b]=S[k]);E.p.plans=L}});allerA(plan(id).a);fait('reordonner')}
export function supprimer(){
  const {calques:C,sons:S,plans:Q}=choisis(),n=C.length+S.length+Q.length;if(!n){toast("Clique d'abord sur un plan, un calque ou un son.");return}
  if(C.some(c=>c.verrou)){toast('Ce calque est verrouillé. Ouvre le cadenas à gauche de la timeline.');return}
  if(n===1&&Q.length)return fusionner(Q[0]);
  change(P=>{P.calques=P.calques.filter(c=>!C.includes(c));P.sons=P.sons.filter(c=>!S.includes(c));if(Q.length&&enVideo())recoller(P.plans.filter(p=>!Q.includes(p)));E.sel=null;E.multi=[]});dit('sel');if(E.tete>=E.p.duree)allerA(E.p.duree-1)}
let caisse=null;
const regroupe=L=>{const G={};L.forEach(c=>{if(c.groupe)c.groupe=G[c.groupe]=G[c.groupe]||neuf('g')});return L};
export function copier(){const c=choisis();if(!c.calques.length&&!c.sons.length&&!c.plans.length)return;caisse=clone(c);toast('Copié. ⌘V le colle à la tête de lecture.')}
export function coller(){
  if(!caisse){toast("Copie d'abord quelque chose avec ⌘C.");return}const c=clone(caisse),f=Math.floor(E.tete),t0=Math.min(...[...c.calques,...c.sons].map(x=>x.a)),ids=[];
  if(c.plans.length&&!enVideo()&&!c.calques.length&&!c.sons.length){toast('Avec un morceau, les plans gardent leur place. Retire le morceau pour en coller.');return}
  change(P=>{for(const x of c.calques){const l=x.b-x.a;x.id=neuf('c');x.a=Math.min(f+x.a-t0,Math.max(0,P.duree-4));x.b=Math.min(P.duree,x.a+l);ids.push(x.id)}P.calques.push(...regroupe(c.calques));for(const x of c.sons){x.id=neuf('s');x.a=Math.min(f+x.a-t0,Math.max(0,P.duree-2));ids.push(x.id);P.sons.push(x)}
    if(c.plans.length&&enVideo()){const p=planA(f),i=p?P.plans.indexOf(p)+(f-p.a<p.b-f?0:1):0,A=P.plans.map(q=>({id:q.id,a:q.a,b:q.b}));c.plans.forEach(q=>{q.id=neuf('p');ids.push(q.id)});const L=P.plans.filter(q=>!q.queue);L.splice(i,0,...c.plans.filter(q=>!q.queue));recoller(L,A)}});choisirTous(ids)}
export function dupliquer(){
  const {calques:C,sons:S,plans:Q}=choisis();if(Q.length&&!C.length&&!S.length){const g=caisse;caisse=clone({calques:[],sons:[],plans:Q});allerA(Q.at(-1).b-1);coller();caisse=g;return}if(!C.length&&!S.length){toast('Sélectionne un plan, un calque ou un son à dupliquer.');return}
  const ids=[],seul=C.length+S.length===1;change(P=>{const N=regroupe(C.map(c=>{const n=clone(c);n.id=neuf('c');if(!aCles(n,'x'))n.x=borne(n.x+.05,0,1);if(!aCles(n,'y'))n.y=borne(n.y+.04,0,1);ids.push(n.id);return n}));if(seul&&N[0])P.calques.splice(P.calques.indexOf(C[0])+1,0,N[0]);else P.calques.push(...N);
    for(const s of S){const n=clone(s);n.id=neuf('s');n.a=Math.min(n.a+Math.max(4,n.duree),Math.max(0,P.duree-2));ids.push(n.id);P.sons.push(n)}});choisirTous(ids)}
export function ordre(c,vers){change(P=>{const L=P.calques;L.splice(L.indexOf(c),1);L.splice(borne(vers,0,L.length),0,c)})}

// Menu du kit
// Changer la vitesse garde le même bout de vidéo : la durée change et la suite se décale
let refV=null;quand('projet',()=>{refV=null});
export function reglerVitesse(x,v){
  const C='genre' in x&&x.genre==='video'&&!('entree' in x),P=E.p;
  if(!refV||refV.id!==x.id)refV={id:x.id,n:(x.b-x.a)*(x.vitesse||1),v:x.vitesse||1,ref:clone(x),plans:P.plans.map(p=>({id:p.id,a:p.a,b:p.b})),calques:clone(P.calques),sons:clone(P.sons)};
  x.vitesse=v;const n=Math.max(4,Math.round(refV.n/v));if(!C&&enVideo()&&x.cles){const n0=refV.ref.b-refV.ref.a;for(const p in x.cles)x.cles[p]=refV.ref.cles[p].map(([k,...y])=>[Math.min(n-1,Math.round(k*n/n0)),...y]).filter((k,i,L)=>!i||k[0]!==L[i-1][0])}
  if(C){x.b=Math.min(P.duree,x.a+n);decalerCles(x,refV.ref,0);return}
  if(!enVideo())return;x.b=x.a+n;P.calques=clone(refV.calques);P.sons=clone(refV.sons);recoller(P.plans,refV.plans)}
export async function ajouterCalque(q,ou={}){
  const c=await api('calque',q);c.cles=c.cles||{};if(ou.x!==undefined){c.x=+ou.x.toFixed(4);c.y=+ou.y.toFixed(4)}if(E.p.calques.some(x=>x.id===c.id))c.id=neuf('c');
  change(P=>{P.calques.push(c);E.sel={type:'calque',id:c.id}});dit('sel');const f=Math.floor(E.tete);if(!E.joue&&(f<c.a||f>=c.b))allerA(c.a);return c}
export function poserSon(r,a){const s={id:neuf('s'),rush:r.id,titre:r.nom,a:borne(Math.round(a),0,Math.max(0,E.p.duree-2)),t:0,duree:Math.max(2,Math.round((r.duree||1)*FPS)),volume:1,fondu_e:0,fondu_s:0};s.duree=Math.min(s.duree,E.p.duree-s.a);change(P=>{P.sons.push(s);E.sel={type:'son',id:s.id}});dit('sel')}
export function repere(){if(!E.p?.duree)return;const f=Math.floor(E.tete),v=E.p.reperes.find(x=>Math.abs(x-f)<3);change(P=>P.reperes=v!==undefined?P.reperes.filter(x=>x!==v):[...P.reperes,f].sort((a,b)=>a-b));toast(v!==undefined?'Repère enlevé.':'Repère posé. Les bords viennent se coller dessus.')}
// Copier l'habillage d'un plan (couleurs, effets, transitions, image), jamais la vidéo ni la coupe
const HAB=['style','force','couleur','lumieres','effets','entree','sortie','duree_entree','pousse','pulses','miroir','tourner','remplir','stable','lut','lut_force','cles'];let presse=null;
export const aColler=()=>!!presse;
export function copierReglages(p=planSel()||planA(Math.floor(E.tete))){if(!p)return;presse={};for(const k of HAB)presse[k]=clone(p[k]??null);toast('Réglages copiés. Choisis un autre plan, puis ⌥⌘V.')}
export function collerReglages(p=planSel()||planA(Math.floor(E.tete))){if(!presse){toast("Copie d'abord les réglages d'un plan avec ⌥⌘C.");return}if(!p)return;change(()=>{for(const k of HAB)p[k]=clone(presse[k])});toast('Réglages collés.')}
export const surPlan=a=>['entree','sortie','dedans','effet','style','look','lumiere','genre'].includes(a.type);
const memeLook=(a,x)=>!!x&&x.style===(a.look.style||'naturel')&&Object.entries(a.look.couleur||{}).every(([k,v])=>!v||JSON.stringify(x.couleur?.[k])===JSON.stringify(v))&&Object.values(a.look.couleur||{}).some(Boolean);
export const poserLook=(x,l)=>{x.couleur=clone(l.couleur||{});x.style=l.style||'naturel';x.force=l.force??0};
export function actif(a,p){if(a.type==='look')return memeLook(a,calqueSel()?.genre==='reglage'?calqueSel():p);const c=calqueSel();if(c?.genre==='reglage'&&(a.type==='style'||a.type==='effet'))return a.type==='style'?c.style===a.valeur:c.effets.some(e=>e.nom===a.valeur);return !!p&&surPlan(a)&&(a.type==='effet'||a.type==='dedans'?p.effets.some(e=>e.nom===a.valeur):a.type==='lumiere'?p.lumieres.includes(a.valeur):p[a.type]===a.valeur)}
export async function appliquer(a,ou={}){
  if(!E.p||!E.p.plans.length){toast("Ajoute d'abord une vidéo.");return}
  const f0=Math.floor(E.tete),rg=calqueSel();
  if(rg?.genre==='reglage'&&!ou.plan&&(a.type==='style'||a.type==='effet'||a.type==='look')){change(()=>{if(a.type==='look')poserLook(rg,a.look);else if(a.type==='style'){rg.style=rg.style===a.valeur?'naturel':a.valeur;rg.force=rg.force||.8}else rg.effets=rg.effets.some(x=>x.nom===a.valeur)?rg.effets.filter(x=>x.nom!==a.valeur):[...rg.effets,{nom:a.valeur,force:.7}]});if(!E.joue&&(f0<rg.a||f0>=rg.b))allerA(rg.a);return}
  if(surPlan(a)){
    const p=ou.plan||planSel()||planA(f0);if(!p)return;const on=actif(a,p)&&!ou.force;
    change(()=>{
      if(a.type==='look'){if(on){p.couleur={};p.style='naturel'}else poserLook(p,a.look)}
      else if(a.type==='effet'||a.type==='dedans')p.effets=on?p.effets.filter(x=>x.nom!==a.valeur):[...p.effets,{nom:a.valeur,force:.7}];
      else if(a.type==='lumiere')p.lumieres=on?p.lumieres.filter(x=>x!==a.valeur):[...new Set([...p.lumieres,a.valeur])];
      else if(a.type==='entree')p.entree=on?'sec':a.valeur;else if(a.type==='genre')p.genre=on?'plan':a.valeur;
      else if(a.type==='style'){p.style=a.valeur;if(!p.force)p.force=.8}else p[a.type]=on?null:a.valeur;
    });
    choisir('plan',p.id);if(!on)fait(a.type,a);
    if(!E.joue){const f=a.type==='sortie'?Math.max(p.a,p.b-4):a.type==='entree'?Math.min(p.a+2,p.b-1):borne(f0,p.a,p.b-1);if(f!==f0)allerA(f)} // se placer là où l'effet se voit
    return;
  }
  const t0=Math.round(ou.a??f0);
  if(a.type==='son'){
    const s={id:neuf('s'),nom:a.valeur,titre:a.nom,a:borne(Math.round(t0-(a.appui||0)*FPS),0,E.p.duree-2),duree:Math.max(2,Math.round((a.duree||1)*FPS)),volume:1};
    change(P=>{P.sons.push(s);E.sel={type:'son',id:s.id}});dit('sel');fait('son');return;
  }
  if(a.type==='composition'){const lent=setTimeout(()=>toast('Ajout en cours…'),500);try{const L=await api('composition',{id:a.valeur,a:t0}),g=neuf('g');for(const c of L){c.cles=c.cles||{};c.groupe=c.groupe||g;if(!c.id||calque(c.id))c.id=neuf('c')}change(P=>P.calques.push(...L));choisirTous(L.map(c=>c.id));fait('composition');toast('Titre posé. Clique un de ses textes pour le changer.')}catch(e){erreur(e)}finally{clearTimeout(lent)}return}
  const texte=['chrome','titre','neon','texte'].includes(a.type),teinte=a.type==='chrome'&&['chrome','or','turquoise'].includes(a.valeur)?a.valeur:null,q={genre:a.type,a:t0};
  if(a.type==='forme'||a.type==='spectre')q.forme=a.valeur;else if(!texte)q.nom=a.valeur;else if(a.type==='texte')q.preset=a.valeur;else{q.texte=teinte||!a.valeur||a.valeur===a.type?({titre:'Mon titre',neon:'NÉON'}[a.type]||'TON MOT'):a.valeur;if(a.type==='titre')q.sous=''}
  const lent=setTimeout(()=>toast('Ajout en cours…'),500);
  try{
    const c=await ajouterCalque(q,ou);if(teinte&&c.teinte!==teinte)change(()=>calque(c.id).teinte=teinte);
    fait(a.type,a);if(texte)dit('ecrire');
  }catch(e){erreur(e)}finally{clearTimeout(lent)}
}
