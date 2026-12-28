// Ouverture (le grizzly rugit et lacere l'ecran) et taniere (accueil en relief). Rien ne tourne pendant le montage.
const doux=matchMedia('(prefers-reduced-motion:reduce)').matches,B=document.body,D=document.querySelector('#depart'),S=document.querySelector('#scene');
const rugir=(v=.75)=>{const a=new Audio('img/rugissement.mp3');a.volume=v;return a.play().catch(()=>window.pywebview?.api?.rugir?.())};
/* --- ouverture --- */
const COUPES=[[27,18],[45,34],[63,50],[81,66]];          // haut et bas de chaque griffure, en % de la largeur
async function ouverture(){
  if(doux||sessionStorage.vue)return;try{sessionStorage.vue=1}catch{}
  const o=document.createElement('div');o.id='ouverture';o.title='Passer';
  const bords=[[0,0],...COUPES,[100,100]];
  for(let i=0;i<5;i++){const l=document.createElement('div'),[a,b]=bords[i],[c,d]=bords[i+1];l.className='lame';l.style.clipPath=`polygon(${a}% 0,${c+.12}% 0,${d+.12}% 100%,${b}% 100%)`;o.append(l)}
  const c=document.createElement('canvas');c.width=c.height=720;o.append(c);
  o.insertAdjacentHTML('beforeend',`<svg viewBox="0 0 100 100" preserveAspectRatio="none">${COUPES.map(([h,b])=>`<path d="M${h} -2L${(h+b)/2+1.1} 48L${b} 102L${(h+b)/2-1.1} 52Z"/>`).join('')}</svg>`);
  B.append(o);let fini=false;const g=c.getContext('2d'),N=56;
  const I=await Promise.all(Array.from({length:N},(_,i)=>new Promise(r=>{const m=new Image;m.onload=()=>r(m);m.onerror=()=>r(null);m.src=`img/ouverture/${String(i).padStart(2,'0')}.webp`})));
  const partir=()=>{if(fini)return;fini=true;o.classList.remove('tremble');o.classList.add('griffe');setTimeout(()=>{o.classList.add('part');[...o.querySelectorAll('.lame')].forEach((l,i)=>{l.style.transitionDelay=i*35+'ms';l.style.transform=`translateY(${i%2?'-':''}108%)`})},230);setTimeout(()=>o.remove(),1150)};
  o.onclick=partir;const t0=performance.now();let son=0;
  (function pas(t){if(fini)return;const k=Math.floor((t-t0)/40);if(k>=N+9)return partir();
    if(k>=18&&!son){son=1;rugir()}o.classList.toggle('tremble',k>24&&k<44);
    const m=I[Math.max(0,Math.min(N-1,k))];g.clearRect(0,0,720,720);if(m)g.drawImage(m,0,0,720,720);requestAnimationFrame(pas)})(t0);
}
ouverture();
/* --- taniere --- */
const T=document.createElement('div');T.id='taniere';T.hidden=true;T.innerHTML='<div class="c" id="t-peau"></div><div class="c" id="t-lueur"></div><div class="c" id="t-griffes"></div><div class="c" id="t-ours"><img src="img/ours.webp" alt="" draggable="false"></div>';S.prepend(T);
let cx=0,cy=0,vx=0,vy=0,tour=0;
const suit=()=>{vx+=(cx-vx)*.12;vy+=(cy-vy)*.12;for(const e of [T,D]){e.style.setProperty('--x',vx.toFixed(3));e.style.setProperty('--y',vy.toFixed(3))}tour=!T.hidden&&Math.abs(cx-vx)+Math.abs(cy-vy)>.004?requestAnimationFrame(suit):0};
addEventListener('pointermove',e=>{if(T.hidden||doux)return;cx=e.clientX/innerWidth*2-1;cy=e.clientY/innerHeight*2-1;if(!tour)tour=requestAnimationFrame(suit)});
const ours=T.querySelector('#t-ours');ours.onclick=()=>{ours.classList.remove('rage');void ours.offsetWidth;ours.classList.add('rage');rugir(.55)};ours.onanimationend=e=>{if(e.animationName==='rage')ours.classList.remove('rage')};
const regarde=()=>{const a=!D.hidden,avant=!T.hidden;if(a===avant)return;T.hidden=!a;B.classList.toggle('taniere',a);if(!a&&avant){B.classList.add('sortie');setTimeout(()=>B.classList.remove('sortie'),700)}dispatchEvent(new Event('resize'))};
new MutationObserver(regarde).observe(D,{attributes:true,attributeFilter:['hidden']});regarde();
/* --- vignettes en relief --- */
document.querySelector('#grille').addEventListener('pointermove',e=>{const v=e.target.closest('.article')?.querySelector('.vig');if(!v||doux)return;const r=v.getBoundingClientRect(),x=(e.clientX-r.left)/r.width,y=(e.clientY-r.top)/r.height;if(x<0||x>1||y<0||y>1)return;const s=v.style;s.setProperty('--ry',(x-.5)*26+'deg');s.setProperty('--rx',(.5-y)*22+'deg');s.setProperty('--mx',x*100+'%');s.setProperty('--my',y*100+'%')});
