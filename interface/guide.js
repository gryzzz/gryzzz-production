// Guide pas à pas : une bulle pointe le vrai bouton, l'étape avance quand le geste est vraiment fait
import {E,$,quand,borne,planA,calqueSel} from './etat.js';
import {ico} from './icones.js';
const B=$('#guide'),R=$('#guide-rond'),CLE='impact.guide';
const lit=()=>{try{return JSON.parse(localStorage.getItem(CLE)||'null')}catch(e){return null}},ecrit=o=>{try{localStorage.setItem(CLE,JSON.stringify(o))}catch(e){}};
const vu=s=>[...document.querySelectorAll(s)].find(e=>e.offsetParent!==null&&e.getBoundingClientRect().width>0);
const ferme=c=>document.querySelector(`#rail [data-c="${c}"]`)?.getAttribute('aria-selected')!=='true';
const rayon=(c,art='#grille .article:not([aria-pressed=true])')=>ferme(c)?vu(`#rail [data-c="${c}"]`):vu(art)||vu(`#rail [data-c="${c}"]`);
const dansPlan=()=>{const f=Math.floor(E.tete),p=planA(f);return p&&f-p.a>4&&p.b-f>4};
const S=[
 {t:'Dépose une vidéo',d:'Glisse un fichier depuis le Finder, ou clique ici pour en choisir un. Une seule suffit.',ou:()=>vu('#depart [data-q=videos]')||vu('#plus-video'),deja:()=>E.p?.plans.length},
 {t:'Regarde ta vidéo',d:'Clique ici ou appuie sur la barre espace. Même chose pour mettre en pause.',ou:()=>vu('#jouer'),sur:['lire']},
 {t:'Coupe en deux',d:()=>dansPlan()?'La ligne claire montre où ça coupe. Clique sur Couper, ou touche S.':"Clique au milieu de ta vidéo dans la timeline : la ligne claire s'y place.",ou:()=>dansPlan()?vu('#couper'):vu('#tl-plans .plan'),sur:['couper']},
 {t:'Mets une transition',d:()=>ferme('transitions')?'Ouvre le rayon Transitions.':'Clique sur celle qui te plaît : elle se pose sur le plan entouré de vert.',ou:()=>rayon('transitions','#grille .artb:nth-child(n+2) .article:not([aria-pressed=true])'),sur:['entree','sortie']},
 {t:'Ajoute un objet 3D',d:()=>ferme('objets')?'Ouvre le rayon Objets 3D.':"Clique sur un objet : il apparaît dans l'image, là où est la ligne claire.",ou:()=>rayon('objets'),sur:['objet']},
 {t:"Déplace-le dans l'image",d:()=>vu('#repere')?'Attrape-le et glisse-le où tu veux. Les coins changent sa taille.':"Clique d'abord sur ton objet dans la timeline.",ou:()=>vu('#repere')||vu('.calque')||rayon('objets'),sur:['deplacer']},
 {t:'Fais-le bouger tout seul',d:()=>calqueSel()?"Clique sur le losange : il retient la position ici. Avance un peu, déplace l'objet, et il fera le trajet.":"Clique d'abord sur ton objet dans la timeline.",ou:()=>vu('.cles .los')||vu('.calque')||rayon('objets'),sur:['cle']},
 {t:'Règle la couleur',d:()=>ferme('couleurs')?'Ouvre le rayon Couleurs.':'Choisis une ambiance pour le plan où tu es.',ou:()=>rayon('couleurs'),sur:['style']},
 {t:'Exporte ta vidéo',d:()=>vu('.dial .fort')?"Garde ces réglages et lance l'export.":'Quand ça te plaît, clique ici pour créer le fichier à publier.',ou:()=>vu('.dial .fort')||vu('#exporter'),sur:['exporter']}];
let i=-1,bravo=0,sig='';
function va(n){clearTimeout(bravo);bravo=0;i=n;sig='';if(i>=S.length)return quitter();ecrit({etape:i});placer()}
export function quitter(){clearTimeout(bravo);bravo=0;i=-1;ecrit({fini:true});B.hidden=R.hidden=true}
export const lancer=()=>va(0);
function reussi(){if(bravo||i<0)return;const n=i;bravo=setTimeout(()=>va(n+1),n===S.length-1?2600:900);placer()}
quand('fait',({quoi})=>{if(i>=0&&S[i].sur?.includes(quoi))reussi()});
function placer(){
  if(i<0)return;const s=S[i];if(!bravo&&s.deja&&s.deja())return reussi();
  const c=s.ou(),d=typeof s.d==='function'?s.d():s.d,g=i+d+!!bravo;
  if(g!==sig){sig=g;B.className=bravo?'ok':'';
    B.innerHTML=bravo?`<b>${ico('coche')}${i===S.length-1?"C'est parti, tu sais monter une vidéo":'Bien joué'}</b>`:`<small>Étape ${i+1} sur ${S.length}</small><b>${s.t}</b><p>${d}</p><div class="pas"><i style="width:${i/S.length*100}%"></i></div><div class="pied"><button data-g="quitter">Quitter le guide</button><button data-g="passer">Passer</button></div>`}
  if(document.body.classList.contains('pleinecran')||E.geste||!c){B.hidden=R.hidden=true;return}
  B.hidden=R.hidden=false;R.className=B.className;
  const r=c.getBoundingClientRect(),w=B.offsetWidth,h=B.offsetHeight,W=innerWidth,H=innerHeight,e=16,cx=r.left+r.width/2,cy=r.top+r.height/2;
  Object.assign(R.style,{left:r.left-5+'px',top:r.top-5+'px',width:r.width+10+'px',height:r.height+10+'px'});
  const cote=c.closest('#kit,#reglages,.depot')?.getBoundingClientRect(),bd=cote?cote.right:r.right,bg=cote?cote.left:r.left; // la bulle ne cache jamais le menu
  const P={droite:[bd+e,cy-h/2,bd+e+w<W],gauche:[bg-e-w,cy-h/2,bg-e-w>0],bas:[cx-w/2,r.bottom+e,r.bottom+e+h<H],haut:[cx-w/2,r.top-e-h,r.top-e-h>0]};
  const o=c.closest('#timeline,#lecteur')?['haut']:c.closest('#barre')?['bas']:c.closest('#reglages')?['gauche']:['droite','gauche','bas'],k=o.find(x=>P[x][2])||'haut',[x,y]=P[k],X=borne(x,8,W-w-8),Y=borne(y,8,H-h-8);
  B.style.left=X+'px';B.style.top=Y+'px';B.dataset.cote=k;B.style.setProperty('--f',(k==='haut'||k==='bas'?borne(cx-X,18,w-18):borne(cy-Y,18,h-18))+'px');
}
B.addEventListener('click',e=>{const g=e.target.closest('[data-g]')?.dataset.g;if(g==='quitter')quitter();else if(g==='passer')va(i+1)});
setInterval(placer,120);window.addEventListener('resize',placer);
let une=false;quand('ouvert',()=>{if(une)return;une=true;const l=lit();if(!l)setTimeout(lancer,500);else if(!l.fini&&l.etape>=0)va(l.etape)});
