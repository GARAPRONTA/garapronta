/* Nell'Allegato H data, firma e consenso privacy sono del professionista: non li scrive mai il titolare.
   Scrive le risposte nei moduli Word originali, direttamente nel telefono: niente viene inviato.
   Stesse regole di tools/busta.py: ogni punto si cerca per il suo testo; se non c'è, o c'è due volte, ci si ferma. Blu = scritto da noi, giallo = tocca al titolare. */
(function(){
var W='http://schemas.openxmlformats.org/wordprocessingml/2006/main',W14='http://schemas.microsoft.com/office/word/2010/wordml',X='http://www.w3.org/XML/1998/namespace';
var tutti=function(e,n,ns){return Array.prototype.slice.call(e.getElementsByTagNameNS(ns||W,n))};
var testo=function(e){return tutti(e,'t').map(function(t){return t.textContent}).join('')};
function Modulo(xml){this.d=new DOMParser().parseFromString(xml,'application/xml');if(this.d.getElementsByTagName('parsererror').length)throw Error('modulo illeggibile');}
Modulo.prototype={
 par:function(s){var P=tutti(this.d,'p').filter(function(p){return testo(p).indexOf(s)>=0});if(P.length!==1)throw Error('«'+s+'» trovato '+P.length+' volte');return P[0]},
 stile:function(r,colore,giallo){var d=this.d,pr=tutti(r,'rPr')[0];if(!pr){pr=d.createElementNS(W,'w:rPr');r.insertBefore(pr,r.firstChild)}
  ['color','highlight'].forEach(function(n){tutti(pr,n).forEach(function(x){pr.removeChild(x)})});
  /* l'ordine degli elementi dentro rPr è fissato dal formato Word: color, poi (spacing, w, kern, position, sz, szCs), poi highlight */
  var metti=function(n,v,dopo){var e=d.createElementNS(W,'w:'+n);e.setAttributeNS(W,'w:val',v);var k=Array.prototype.filter.call(pr.childNodes,function(c){return dopo.indexOf(c.localName)>=0})[0];pr.insertBefore(e,k||null)};
  var coda=['u','effect','bdr','shd','fitText','vertAlign','rtl','cs','em','lang','eastAsianLayout','specVanish','oMath'];
  if(giallo)metti('highlight','yellow',coda);
  if(colore)metti('color',colore,['spacing','w','kern','position','sz','szCs','highlight'].concat(coda));},
 spazio:function(s,n,v){var p=typeof s==='string'?this.par(s):s,k=0,R=tutti(p,'r');
  for(var i=0;i<R.length;i++){var t=tutti(R[i],'t')[0];if(!t)continue;var re=/_{4,}/g,m;
   while((m=re.exec(t.textContent))){if(++k!==n)continue;var a=t.textContent,pz=[[a.slice(0,m.index),0],[v,1],[a.slice(m.index+m[0].length),0]],r=R[i],me=this;
    pz.forEach(function(q){if(!q[0])return;var x=r.cloneNode(true),y=tutti(x,'t')[0];y.textContent=q[0];y.setAttributeNS(X,'xml:space','preserve');if(q[1])me.stile(x,'1F4FD8');r.parentNode.insertBefore(x,r)});
    r.parentNode.removeChild(r);return}}
  throw Error('spazio '+n+' non trovato')},
 casella:function(s,dopo,si){var p=typeof s==='string'?this.par(s):s,B=tutti(p,'sdt').filter(function(x){return tutti(x,'checkbox',W14).length}),me=this;
  for(var i=0;i<B.length;i++){var g='',x=B[i].nextSibling;while(x&&B.indexOf(x)<0){if(x.nodeType===1)g+=x.localName==='t'?x.textContent:testo(x);x=x.nextSibling}
   if(g.trim().indexOf(dopo)===0){tutti(B[i],'checked',W14)[0].setAttributeNS(W14,'w14:val',si?'1':'0');var r=tutti(B[i],'r')[0];tutti(r,'t')[0].textContent=si?'☒':'☐';me.stile(r,si?'1F4FD8':null);return}}
  throw Error('casella «'+dopo+'» non trovata')},
 riga:function(inizio){var R=tutti(this.d,'tr').filter(function(r){return testo(r).indexOf(inizio)===0});if(R.length!==1)throw Error('riga «'+inizio+'» trovata '+R.length+' volte');return R[0]},
 celle:function(r){return Array.prototype.filter.call(r.childNodes,function(c){return c.localName==='tc'})},
 inCella:function(c,dopo,si){var P=tutti(c,'p');for(var i=0;i<P.length;i++){try{this.casella(P[i],dopo,si);return}catch(e){}}throw Error('casella «'+dopo+'» non trovata nella riga')},
 spegni:function(p){tutti(p,'highlight').forEach(function(h){h.parentNode.removeChild(h)})},
 scelta:function(s,si,no){var p=this.par(s);this.casella(p,si,true);this.casella(p,no,false)},
 firma:function(v){var me=this;tutti(this.d,'t').filter(function(t){return t.textContent==='da mettere alla firma'}).forEach(function(t){t.textContent=v;me.stile(t.parentNode,'1F4FD8')})},
 privacy:function(){this.casella('dichiara di aver preso visione dell’informativa','dichiara di aver preso',true);this.casella('autorizza ed esprime il consenso, per quanto occorra','autorizza ed esprime',true)},
 gialli:function(){return tutti(this.d,'p').filter(function(p){return tutti(p,'highlight').length}).length},
 xml:function(){return '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n'+new XMLSerializer().serializeToString(this.d.documentElement)}
};
var it=function(s){return s.split('-').reverse().join('/')};
var IMP={fv:['Impianto fotovoltaico (OG9','OG1Impianto fotovoltaico'],clima:['Impianto di climatizzazione (OS28','OG1Impianto di climatizzazione'],idro:['Impianto idrico e di scarico (OS3','OG1Impianto idrico e di scarico'],bagni:['Apparecchi sanitari e allacci (compresi','OG1Apparecchi sanitari e allacci']};
var REGOLE={
 A:function(m,r){
  Object.keys(IMP).forEach(function(k){if(r.impianti[k]!=='io')return;var c=m.celle(m.riga(IMP[k][0]));m.inCella(c[3],'SI',true);m.inCella(c[3],'NO',false);m.inCella(c[4],'subappaltatore abilitato',false);var x=m.riga(IMP[k][1]);x.parentNode.removeChild(x)});
  if(r.garanzia==='si'){var p=m.par('di aver costituito la garanzia provvisoria');m.spazio(p,1,r.gNumero);m.spazio(p,1,r.gCompagnia);
   if(r.gVerifica==='piattaforma'){m.casella(p,'su piattaforma a registri',true);m.casella(p,'telematicamente presso',false);m.spegni(p)}
   if(r.gVerifica==='sito'){m.casella(p,'telematicamente presso',true);m.casella(p,'su piattaforma a registri',false);m.spazio(p,1,r.gIndirizzo)}}
  var a='in merito alle misure di autodisciplina';if(r.self==='no')m.scelta(a,'di non trovarsi in situazioni','di aver adottato');if(r.self==='si')m.scelta(a,'di aver adottato','di non trovarsi in situazioni');
  if(r.conc==='no')m.scelta('in merito al concordato preventivo','di non trovarsi in tale','di essere stato ammesso');
  var l='in merito alla L. n. 68/1999';if(r.l68==='regola')m.scelta(l,'di essere in regola','di non essere assoggettato');if(r.l68==='esente'){m.scelta(l,'di non essere assoggettato','di essere in regola');m.spazio(l,1,r.l68Motivo)}
  var t='in merito all’accesso agli atti';if(r.atti==='tutto')m.scelta(t,'di autorizzare','di non autorizzare');if(r.atti==='segreto')m.scelta(t,'di non autorizzare','di autorizzare');
  if(r.professionista!=='si'){var h=m.par('Allegato H – dichiarazione del');m.casella(h,'Allegato H',false);m.stile(tutti(tutti(h,'sdt')[0],'r')[0],null,true)}
  if(r.iuv)m.spazio('di aver effettuato il pagamento del contributo a favore dell’ANAC',1,r.iuv);},
 D:function(m,r){if(r.sopralluogo!=='si')return;var p=m.par('di aver effettuato in data');m.spazio(p,1,it(r.sData));
  if(r.sChi==='io'){m.casella(p,'sé medesimo',true);m.casella(p,'direttore tecnico',false);m.casella(p,'dipendente/incaricato',false);m.spegni(p)}
  else{m.casella(p,'dipendente/incaricato',true);m.casella(p,'sé medesimo',false);m.casella(p,'direttore tecnico',false);m.spazio(p,2,r.sNome);m.spazio(p,2,r.sNatoA);m.spazio(p,2,it(r.sNatoIl));m.spegni(p)}
  var f=m.par('Allegati facoltativi');m.casella(f,'delega del soggetto',r.sChi==='altro');if(r.sFoto)m.casella(f,'documentazione fotografica',r.sFoto==='si');if(r.sFoto)m.spegni(f)},
 B:function(m,r){if(r.conflitto==='no'){m.casella('l’insussistenza di situazioni di conflitto','l’insussistenza',true);m.casella('la sussistenza della seguente situazione','la sussistenza',false)}
  if(r.parentele==='no')m.spazio('di non essere a conoscenza di rapporti di parentela',1,'nessuno');
  if(r.preparazione==='no')m.spazio('di non aver partecipato, direttamente',1,'non ricorre')},
 H:function(m,r){if(r.hParti!=='tutte')return;tutti(m.d,'tr').filter(function(x){return /^[A-G]\.\d/.test(testo(x))}).forEach(function(x){tutti(x,'sdt').forEach(function(b){if(!tutti(b,'checkbox',W14).length)return;tutti(b,'checked',W14)[0].setAttributeNS(W14,'w14:val','1');var q=tutti(b,'r')[0];tutti(q,'t')[0].textContent='☒';m.stile(q,'1F4FD8')})})},
 F:function(m,r){if(r.bollo==='marca'){var a='contrassegno telematico (marca da bollo) n. seriale';m.spazio(a,1,r.bNumero);m.spazio(a,1,it(r.bData));m.casella(a,'contrassegno telematico',true);m.casella('servizio @e.bollo','servizio @e.bollo',false);m.casella('modello F24 (versamento','modello F24',false)}
  if(r.bollo==='online'){var b='servizio @e.bollo';m.spazio(b,1,r.bNumero);m.spazio(b,1,it(r.bData));m.casella(b,b,true);m.casella('contrassegno telematico (marca da bollo) n. seriale','contrassegno telematico',false);m.casella('modello F24 (versamento','modello F24',false);m.spegni(m.par('contrassegno telematico (marca da bollo) n. seriale'))}}
};
window.compilaBusta=async function(r){
 var L=[['A','Domanda di partecipazione'],['B','Conflitto di interessi'],['C','Patente a crediti'],['D','Sopralluogo'],['F','Imposta di bollo'],['H','Professionista'],['I','Offerta economica']].filter(function(x){return x[0]!=='H'||r.professionista==='si'}),out=[];
 for(var i=0;i<L.length;i++){var k=L[i][0],ri=await fetch('moduli/'+k+'.docx');if(!ri.ok)throw Error('modulo '+k+' non scaricato');
  var z=await JSZip.loadAsync(await ri.arrayBuffer()),m=new Modulo(await z.file('word/document.xml').async('string'));
  try{if(REGOLE[k])REGOLE[k](m,r);if(k!=='H'&&r.privacy==='si')m.privacy();if(k!=='H'&&r.firma==='si')m.firma(r.fLuogo+', '+it(r.fData))}catch(e){throw Error('Allegato '+k+': '+e.message)}
  z.file('word/document.xml',m.xml());
  out.push({k:k,nome:'Allegato '+k+' - '+L[i][1]+'.docx',titolo:L[i][1],gialli:m.gialli(),blob:await z.generateAsync({type:'blob',compression:'DEFLATE',mimeType:'application/vnd.openxmlformats-officedocument.wordprocessingml.document'})})}
 return out;};
})();
