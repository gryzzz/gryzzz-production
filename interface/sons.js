// Écoute et vraies formes d'onde des bruitages
import {E,dit,quand} from './etat.js';
const M=new Map();let lecteur=null,joue=null;
const article=nom=>E.menu?.categories.flatMap(c=>c.articles).find(a=>a.type==='son'&&a.valeur===nom);
export const urlSon=nom=>article(nom)?.ecoute||'/api/effet_son?nom='+encodeURIComponent(nom);
const file=[];let actifs=0;
export function crete(nom){const v=M.get(nom);if(v)return v.length?v:null;if(!M.has(nom)){M.set(nom,0);file.push(nom);suivant()}return null}
async function suivant(){
  if(actifs>=1||!file.length)return;const nom=file.shift();actifs++;
  try{const r=await fetch(urlSon(nom));if(!r.ok)throw 0;const C=window.OfflineAudioContext||window.webkitOfflineAudioContext,b=await new C(1,1,44100).decodeAudioData(await r.arrayBuffer()),d=b.getChannelData(0),n=160,o=new Float32Array(n),p=Math.max(1,Math.floor(d.length/n));let mx=.01;
    for(let i=0;i<n;i++){let v=0;for(let j=i*p;j<(i+1)*p;j+=3)v=Math.max(v,Math.abs(d[j]||0));o[i]=v;mx=Math.max(mx,v)}for(let i=0;i<n;i++)o[i]/=mx;M.set(nom,o);dit('crete',nom)}catch(e){M.set(nom,[])}
  actifs--;suivant();
}
export const ecouterUrl=(url,fini)=>ecouter(url,fini,1,url);
export function ecouter(nom,fini,volume=1,url){
  if(lecteur){lecteur.pause();lecteur=null;const f=joue;joue=null;f&&f.fini();if(f&&f.nom===nom)return false}
  const a=new Audio(url||urlSon(nom));a.volume=Math.min(1,volume);const o={nom,fini};lecteur=a;joue=o;const s=()=>{if(joue===o){lecteur=null;joue=null}fini()};a.onended=s;a.onerror=s;a.play().catch(s);return true;
}
quand('ouvert',()=>{if(lecteur){lecteur.pause();const f=joue;lecteur=joue=null;f&&f.fini()}});
