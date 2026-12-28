/* Domanda di partecipazione del MODELLO NAZIONALE (bando tipo), compilata nel telefono: niente viene inviato.
   Stesse regole, una per una, di tools/modello_nazionale.py (lì i commenti lunghi): ogni punto si cerca dal suo testo, così vale per le
   varianti dei diversi enti. BLU = dato dell'impresa o scelta del titolare, GIALLO = tocca al titolare o va guardato sul disciplinare,
   barrato = alternativa non scelta. Mai scritti: prezzi, firma, conti correnti. Solo per l'impresa che partecipa da sola. */
(function(){
var W='http://schemas.openxmlformats.org/wordprocessingml/2006/main',X='http://www.w3.org/XML/1998/namespace',BLU='1F4FD8';
var ORD=['rStyle','rFonts','b','bCs','i','iCs','caps','smallCaps','strike','dstrike','outline','shadow','emboss','imprint','noProof','snapToGrid','vanish','webHidden','color','spacing','w','kern','position','sz','szCs','highlight','u','effect','bdr','shd','fitText','vertAlign','rtl','cs','em','lang','eastAsianLayout','specVanish','oMath'];
var tutti=function(e,n){return Array.prototype.slice.call(e.getElementsByTagNameNS(W,n))};
var figli=function(e,n){return Array.prototype.filter.call(e.childNodes,function(c){return c.nodeType===1&&c.localName===n&&c.namespaceURI===W})};
var T=function(e){return tutti(e,'t').map(function(t){return t.textContent}).join('')};
var N=function(s){return s.replace(/’/g,"'").replace(/\s+/g,' ').trim()};
var vuoti=function(s){var re=/(?:[._]{3,}|…)[._…]*/g,m,o=[];while((m=re.exec(s)))o.push({a:m.index,b:m.index+m[0].length,t:m[0]});return o};
var CASI=/raggruppament|consorzi|mandat|capogruppo|\bRTI\b|\bGEIE\b|\bret[ei]\b|retist|avval|ausiliari|concordato|self.?cleaning|sequestr|confisca|provvedimento|concorrere per le seguenti imprese|pi[ùu] di una forma|transfrontalier|non residenti/i;
var GARA=/\[[^\]]*indicare|eventuale|se present|se richiest|solo se previst|Criteri Ambientali|Codice di comportamento|patto d.integrit|documentazione relativa a|rischi specifici|occupazione giovanile|accordo di collaborazione/i;

function Domanda(xml){this.d=new DOMParser().parseFromString(xml,'application/xml');if(this.d.getElementsByTagName('parsererror').length)throw Error('modulo illeggibile');
 var P=this.P=tutti(this.d,'p');this.rap=[];this.lasciati=new Map();this.saltati=new Set();this.fine=P.length;this.istr=P.length;
 for(var i=0;i<P.length;i++)if(/servizi di natura intellettuale resi da professionista/.test(T(P[i]))){this.fine=i;break}
 for(i=0;i<P.length;i++)if(N(T(P[i])).indexOf("ISTRUZIONI PER L'IDENTIFICAZIONE")===0){this.istr=i;break}}
Domanda.prototype={
 trova:function(rx,o){o=o||{};var a=o.a==null?this.istr:o.a,M=this.P.slice(o.da||0,a).filter(function(p){return rx.test(N(T(p)))}),q=o.quale||0;
  if(M.length<=q){this.rap.push(['assente',o.punto||String(rx).slice(0,50),'il modulo di questo ente non ha questo punto']);return null}return M[q]},
 pr:function(r){var p=figli(r,'rPr')[0];if(!p){p=this.d.createElementNS(W,'w:rPr');r.insertBefore(p,r.firstChild)}return p},
 metti:function(r,n,v){var pr=this.pr(r),k=ORD.indexOf(n);figli(pr,n).forEach(function(x){pr.removeChild(x)});var e=this.d.createElementNS(W,'w:'+n);if(v!=null)e.setAttributeNS(W,'w:val',v);
  var dopo=Array.prototype.filter.call(pr.childNodes,function(c){return c.nodeType===1&&(ORD.indexOf(c.localName)>k||ORD.indexOf(c.localName)<0)})[0];pr.insertBefore(e,dopo||null)},
 colora:function(r,o){if(o.blu)this.metti(r,'color',BLU);if(o.giallo)this.metti(r,'highlight','yellow');if(o.barra)this.metti(r,'strike',null)},
 nuovo:function(testo,modello){var r=this.d.createElementNS(W,'w:r'),t=this.d.createElementNS(W,'w:t');t.textContent=testo;t.setAttributeNS(X,'xml:space','preserve');if(modello)r.appendChild(modello.cloneNode(true));r.appendChild(t);return r},
 scrivi:function(p,a,b,valore,giallo){var pos=0,fatto=false,me=this;
  tutti(p,'r').forEach(function(r){figli(r,'t').forEach(function(t){var s=t.textContent,i=pos,j=pos+s.length;pos=j;if(j<=a||i>=b)return;
   var prima=s.slice(0,Math.max(a-i,0)),dopo=b<j?s.slice(b-i):'';if(fatto){t.textContent=prima+dopo;return}fatto=true;
   [[prima,0],[valore,1],[dopo,0]].forEach(function(q){if(!q[0])return;var x=r.cloneNode(true);figli(x,'t').slice(1).forEach(function(z){x.removeChild(z)});
    var y=figli(x,'t')[0];y.textContent=q[0];y.setAttributeNS(X,'xml:space','preserve');if(q[1]){me.colora(x,giallo?{giallo:1}:{blu:1});me.metti(x,'u','none')}r.parentNode.insertBefore(x,r)});
   t.textContent=''})});return fatto},
 spazio:function(p,valore,punto,perche){if(!p)return;var G=vuoti(T(p)),n=(this.lasciati.get(p)||0)+1;
  if(G.length<n){if(valore!=null&&!G.length)this.coda(p,valore,punto);return}var m=G[n-1];
  this.scrivi(p,m.a,m.b,valore!=null?valore:m.t,valore==null);if(valore==null)this.lasciati.set(p,n);
  this.rap.push([valore!=null?'blu':'giallo',punto,valore||perche||'lo scrive il titolare'])},
 salta:function(){for(var i=0;i<arguments.length;i++)if(arguments[i])this.saltati.add(arguments[i])},
 coda:function(p,valore,punto){var mod=null,R=tutti(p,'r');for(var i=0;i<R.length;i++){var q=figli(R[i],'rPr')[0];if(q&&figli(R[i],'t').length&&!figli(q,'vertAlign').length&&!figli(q,'rStyle').length){mod=q;break}}
  var r=this.nuovo(' '+valore,mod);p.appendChild(r);this.colora(r,{blu:1});this.rap.push(['blu',punto,valore])},
 segna:function(p,punto){if(!p)return;var s=T(p),m=/^\s*[□☐]/.exec(s);
  if(m)this.scrivi(p,m[0].length-1,m[0].length,'☒');
  else{var r=this.nuovo('☒ '),primo=figli(p,'r')[0];if(primo)p.insertBefore(r,primo);else p.appendChild(r);this.colora(r,{blu:1});this.metti(r,'b',null)}
  this.rap.push(['scelta',punto,N(s).slice(0,70)])},
 barra:function(p){var me=this;this.salta(p);if(p)tutti(p,'r').forEach(function(r){me.colora(r,{barra:1})})},
 giallo:function(p,punto,perche){var me=this;if(!p)return;tutti(p,'r').forEach(function(r){me.colora(r,{giallo:1})});if(punto!==undefined)this.rap.push(['giallo',punto,perche||'lo decide il titolare'])},
 alternativa:function(punto,scelta,rxSi,rxNo,o){o=o||{};var a=this.trova(rxSi,{punto:punto,a:o.a}),b=this.trova(rxNo,{punto:punto+' (alternativa)',a:o.a});
  if(scelta==null){this.giallo(a,punto);this.giallo(b);return [a,b]}this.segna(scelta?a:b,punto);this.barra(scelta?b:a);return [a,b]},
 righe:function(){return tutti(this.d,'tr').map(function(tr){return figli(tr,'tc')}).filter(function(c){return c.length>=2})},
 riga:function(rx,valore,punto){var R=this.righe();for(var i=0;i<R.length;i++){var c=R[i];if(rx.test(N(T(c[0])))&&!T(c[1]).trim()){
   var p=figli(c[1],'p')[0],r=this.nuovo(valore!=null?valore:'da scrivere');p.appendChild(r);this.colora(r,valore!=null?{blu:1}:{giallo:1});this.rap.push([valore!=null?'blu':'giallo',punto,valore||'lo scrive il titolare']);return}}
  this.rap.push(['assente',punto,'riga non presente in questo modulo'])},
 segnato:function(p,tag){return tutti(p,'r').some(function(r){var q=figli(r,'rPr')[0];return q&&figli(q,tag).length>0})},
 gialli:function(){var me=this;return this.P.filter(function(p){return me.segnato(p,'highlight')}).length},
 xml:function(){return '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n'+new XMLSerializer().serializeToString(this.d.documentElement)}
};

function compila(xml,D,S){
 if(S.forma!=='singolo')throw Error('Queste regole valgono per l’impresa che partecipa da sola.');
 var a=D.azienda,p=D.persone.filter(function(x){return x.ruoli.some(function(r){return ['titolare','legale rappresentante','procuratore'].indexOf(r)>=0})})[0],m=new Domanda(xml),x,y,k,i;
 // 1. chi partecipa
 m.riga(/^denominazione/i,a.nome,'Denominazione');m.riga(/^tipologia societaria/i,a.forma,'Tipologia societaria');
 m.riga(/^partita iva/i,a.piva===a.cf?a.piva:a.piva+' / '+a.cf,'Partita IVA / codice fiscale');m.riga(/^forma di partecipazione/i,'Operatore economico singolo','Forma di partecipazione');
 if(m.righe().some(function(c){return /^lotto/i.test(N(T(c[0])))}))m.riga(/^lotto/i,S.lotto==null?null:S.lotto,'Lotto a cui si partecipa');
 m.spazio(m.trova(/^Il\/La sottoscritto\/a/i,{punto:'Chi firma'}),p.nome,'Chi firma');
 if(p.ruoli.indexOf('procuratore')>=0&&p.ruoli.indexOf('legale rappresentante')<0)m.P.forEach(function(q){if(/^[□☐]\s*Procuratore/i.test(N(T(q))))m.giallo(q,'Qualifica di chi firma','procuratore: firma disgiunta o congiunta? lo sceglie il titolare e allega la procura')});
 else m.segna(m.trova(/^[□☐]\s*Legale Rappresentante/i,{punto:'Qualifica di chi firma'}),'Qualifica di chi firma');
 m.segna(m.trova(/^operatore singolo$/i,{punto:'Partecipa come operatore singolo'}),'Partecipa come operatore singolo');
 // 2. una sola forma, nessun prestito di requisiti
 m.alternativa('Non partecipa in più forme',S.piu_forme==null?null:!S.piu_forme,/DICHIARA di non partecipare alla medesima gara contemporaneamente in forme diverse/i,/DICHIARA di partecipare in pi[ùu] di una forma/i);
 m.alternativa('Non ha prestato requisiti ad altri concorrenti',S.ausiliaria_di_altri==null?null:!S.ausiliaria_di_altri,/^(?:▪ )?di non avere prestato risorse, in qualit[àa] di impresa ausiliaria/i,/^(?:▪ )?di avere prestato risorse, in qualit[àa] di impresa ausiliaria/i);
 // 3. subappalto alle piccole e medie imprese
 var s=S.subappalto_pmi===undefined?'no':S.subappalto_pmi;
 if(s!=='no'){var ab=m.alternativa('Subappalto: quota alle piccole e medie imprese',s==null?null:s==='20',/SI IMPEGNA in caso di ricorso al subappalto, a subappaltare alle piccole e medie imprese/i,/DICHIARA, in caso di ricorso al subappalto, di subappaltare alle piccole e medie imprese/i);
  if(s!=null&&s!=='20'&&ab[1]){m.spazio(ab[1],String(s),'Quota di subappalto alle piccole e medie imprese');m.spazio(ab[1],S.subappalto_motivo||null,'Subappalto: perché meno del 20% alle piccole e medie imprese','il motivo lo scrive il titolare')}}
 // 4. white list, quando il modulo la chiede
 var wl=m.P.filter(function(q){return /^[□☐]\s*DICHIARA di (?:essere iscritto|aver presentato la domanda|non essere iscritto) /i.test(N(T(q)))});
 if(wl.length){k={iscritto:0,domanda:1,no:2}[S.white_list];
  if(k===undefined||wl.length!==3)wl.forEach(function(q){m.giallo(q,'Elenco della Prefettura (white list)')});
  else{m.segna(wl[k],'Elenco della Prefettura (white list)');wl.forEach(function(q){if(q!==wl[k])m.salta(q)});var w=D.white_list||{};if(k<2&&vuoti(T(wl[k])).length)m.spazio(wl[k],w.ente||null,'Prefettura della white list')}}
 // 5. sopralluogo, garanzia, bollo
 var sop=S.sopralluogo===undefined?false:S.sopralluogo;x=m.trova(/DICHIARA di aver preso visione dei luoghi come da certificato/i,{punto:'Sopralluogo'});
 if(sop!==false&&x){m.spazio(x,sop&&sop.da||null,'Sopralluogo: chi ha rilasciato il certificato');m.spazio(x,sop&&sop.il||null,'Sopralluogo: data')}else if(x)m.salta(x);
 var rid=S.riduzioni===undefined?null:S.riduzioni;
 if(rid&&rid.indexOf('30')>=0&&rid.indexOf('50')>=0){rid=rid.filter(function(q){return q!=='30'});m.rap.push(['scelta','Riduzione della garanzia','30% e 50% non si sommano: resta segnata solo quella del 50%'])}
 var riga10=null;
 [['30',/^30% per il possesso della certificazione del sistema di qualit/i],['50',/^50% ?in quanto qualificabile come micro/i],['10',/^10% per aver presentato una fideiussione/i]].forEach(function(q){
  var z=m.trova(q[1],{punto:'Riduzione della garanzia del '+q[0]+'%'});if(q[0]==='10')riga10=z;if(rid==null)m.giallo(z,'Riduzione della garanzia del '+q[0]+'%');else if(rid.indexOf(q[0])>=0)m.segna(z,'Riduzione della garanzia del '+q[0]+'%')});
 var gar=S.garanzia||null;x=m.trova(/DICHIARA che la (?:cauzione|garanzia) [èe] stata costituita nella forma di/i,{punto:'Forma della garanzia'});m.spazio(x,gar&&gar.forma||null,'Forma della garanzia');
 x=m.trova(/solo nel caso in cui la garanzia sia rilasciata nella forma di fideiussione\) indica il seguente/i,{punto:'Dove si verifica la fideiussione'});
 if(x&&(!gar||gar.forma==='fideiussione')){m.spazio(x,gar&&gar.verifica||null,'Sito o PEC per verificare la fideiussione');if(gar)m.salta(x)}else if(x)m.salta(x);
 x=m.trova(/solo nel caso in cui la garanzia sia rilasciata tramite bonifico/i,{punto:'Restituzione della garanzia versata con bonifico'});
 if(gar&&gar.forma==='fideiussione')m.salta(x);else m.giallo(x,'Conto per la restituzione della garanzia','il conto corrente lo scrive solo il titolare');
 if(rid!=null&&rid.indexOf('10')<0)m.salta(riga10);else if(rid!=null&&riga10&&vuoti(T(riga10)).length)m.spazio(riga10,gar&&gar.verifica||null,'Indirizzo dove si verifica la fideiussione digitale');
 x=m.trova(/^(?:▪ )?ALLEGA la ricevuta di pagamento elettronico dell'imposta di bollo/i,{punto:'Imposta di bollo'});
 if(S.bollo==null)m.giallo(x,'Imposta di bollo','ricevuta del pagamento o numero della marca: lo dice il titolare');
 else if(S.bollo!=='ricevuta')m.spazio(x,S.bollo,'Numero della marca da bollo');
 else{m.rap.push(['scelta','Imposta di bollo','si allega la ricevuta del pagamento: nessun numero da scrivere']);m.salta(x)}
 // 6. lavoro: contratto, dipendenti e fascia
 var cc=S.ccnl==null?null:S.ccnl;ab=m.alternativa('Contratto di lavoro applicato',cc==null?null:cc==='disciplinare',/^applicare al personale impiegato nell'esecuzione del contratto per tutta la sua durata il CCNL indicato nel Disciplinare/i,/^(?:▪ )?applicare al personale impiegato nell'esecuzione del contratto per tutta la sua durata il seguente CCNL/i);
 if(cc==='proprio'&&ab[1]){m.spazio(ab[1],a.ccnl||null,'Contratto di lavoro dell’impresa');m.spazio(ab[1],S.ccnl_codice||null,'Codice del contratto di lavoro','il codice alfanumerico CNEL lo scrive il titolare')}
 var n=a.dipendenti==null?null:a.dipendenti;
 m.spazio(m.trova(/DICHIARA di avere, alla data di presentazione della domanda, un numero di dipendenti/i,{punto:'Numero di dipendenti'}),n!=null?String(n):null,'Numero di dipendenti');
 var o=[1,2,3].map(function(q){return m.trova(new RegExp('Opzione '+q+':','i'),{punto:'Fascia dei dipendenti, opzione '+q})});
 if(n!=null&&o[0]&&o[1]){var i1=m.P.indexOf(o[0]),i2=m.P.indexOf(o[1]),i3;
  if(o[2])i3=m.P.indexOf(o[2]);else{i3=i2+6;for(i=i2+1;i<m.P.length;i++)if(/intelligenza artificiale|^Dichiara$/i.test(N(T(m.P[i])))){i3=i;break}}
  var mia=n<15?3:n<=50?2:1,F={1:[i1,i2],2:[i2,i3],3:[i3,i3+1]};
  [1,2,3].forEach(function(q){if(!o[2]&&q===3)return;var da=F[q][0],fino=F[q][1];
   if(q===mia){m.segna(m.P[da],'Fascia dei dipendenti');m.P.slice(da+1,fino).forEach(function(z){if(/aver assolto agli obblighi di cui alla legge n\. 68\/1999/i.test(T(z))){if(S.l68==null)m.giallo(z,'Obblighi sul lavoro delle persone con disabilità (legge 68/1999)');else m.rap.push(['scelta','Legge 68/1999','obblighi assolti: confermato dal titolare'])}})}
   else m.P.slice(da,fino).forEach(function(z){if(!/^o, in alternativa/i.test(N(T(z))))m.barra(z)})});
  if(!o[2]&&mia===3)m.rap.push(['giallo','Meno di 15 dipendenti','questo modulo non ha la casella: le due fasce da 15 in su sono barrate'])}
 // 7. intelligenza artificiale (solo la parte delle imprese)
 var q=m.fine;
 m.alternativa('Intelligenza artificiale nell’offerta',S.ia_offerta==null?null:!S.ia_offerta,/^non si [èe] avvalso di sistemi di intelligenza artificiale/i,/^si [èe] avvalso di sistemi di intelligenza artificiale/i,{a:q});
 m.alternativa('Intelligenza artificiale nei lavori',S.ia_esecuzione==null?null:!S.ia_esecuzione,/^non si avvarr[àa] di sistemi di intelligenza artificiale/i,/^si avvarr[àa] di sistemi di intelligenza artificiale/i,{a:q});
 // 8. domicilio digitale, titolare effettivo, luogo e data
 m.spazio(m.trova(/DICHIARA che il proprio domicilio digitale presente negli indici/i,{punto:'Domicilio digitale (PEC)'}),a.pec,'Domicilio digitale (PEC)');
 m.salta(m.trova(/DICHIARA di non essere presente negli indici/i,{punto:''}));
 var te=m.trova(/^per l'operatore economico/i,{punto:'Titolare effettivo: impresa'});
 if(te){m.spazio(te,a.nome,'Titolare effettivo: impresa');
  var ops=[/^di essere l'unico titolare effettivo/i,/^di essere titolare effettivo dell'impresa unitamente/i,/^di non essere il titolare effettivo/i,/^che non esiste un titolare effettivo/i].map(function(rx,j){return m.trova(rx,{punto:'Titolare effettivo, opzione '+(j+1)})});
  if(S.titolare_effettivo===1)m.segna(ops[0],'Titolare effettivo: chi firma è l’unico');else ops.forEach(function(z){m.giallo(z,'Titolare effettivo','lo indica il titolare, con i dati e i documenti delle altre persone')})}
 m.P.slice(0,m.istr).forEach(function(z){if(/^(?:[._]{3,}|…)[._… ]*,? ?l[iì],? *(?:[._]{3,}|…)?[._… ]*$/i.test(N(T(z)))){m.spazio(z,S.luogo||null,'Luogo');m.spazio(z,S.data||null,'Data','si mette il giorno della firma')}});
 // 9. tutto quello che resta vuoto va spiegato
 var prec='';
 m.P.slice(0,m.istr).forEach(function(z,j){var t=T(z),testo=N(t.replace(/(?:[._]{3,}|…)[._…]*/g,''));
  if(!m.saltati.has(z)&&!m.segnato(z,'strike')&&!m.segnato(z,'highlight')){var rif=testo.length>3?t:prec,V=vuoti(t);
   for(var u=0;u<V.length;u++){
    if(/^(?:Firma|Legale rappresentante)/.test(N(prec))&&testo.length<=3)m.rap.push(['firma','Firma','firma digitale del legale rappresentante: non si scrive']);
    else if(CASI.test(rif)||j>=q)m.rap.push(['non riguarda',N(rif).slice(0,70),'']);
    else if(GARA.test(rif)){m.giallo(z);m.rap.push(['disciplinare',N(rif).slice(0,90),'dipende da cosa chiede questa gara: lo controlla una persona sul disciplinare']);break}
    else m.rap.push(['resta',N(t.slice(Math.max(0,V[u].a-60),V[u].a)).slice(-60),N(rif).slice(0,60)])}}
  if(testo.length>3)prec=t});
 return {xml:m.xml(),rap:m.rap,gialli:m.gialli()};
}
window.compilaNazionale=compila;
window.bustaNazionale=async function(file,D,S){var ri=await fetch(file);if(!ri.ok)throw Error('modulo non scaricato');var z=await JSZip.loadAsync(await ri.arrayBuffer()),r=compila(await z.file('word/document.xml').async('string'),D,S);
 z.file('word/document.xml',r.xml);r.blob=await z.generateAsync({type:'blob',compression:'DEFLATE',mimeType:'application/vnd.openxmlformats-officedocument.wordprocessingml.document'});return r};
})();
