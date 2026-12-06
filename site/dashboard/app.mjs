import {FondosClient,TransportError} from '../sdk/fondos-client.mjs';
import * as calc from './analytics.mjs';
import * as charts from './charts.mjs';

const $=id=>document.getElementById(id),esc=charts.escape;
const pct=v=>Number.isFinite(v)?v.toLocaleString('es-BO',{minimumFractionDigits:2,maximumFractionDigits:2,style:'percent'}):'—';
const num=(v,p=2)=>Number.isFinite(v)?v.toLocaleString('es-BO',{maximumFractionDigits:p}):'—';
const date=d=>d?new Date(d+'T00:00:00Z').toLocaleDateString('es-BO',{day:'2-digit',month:'short',year:'numeric',timeZone:'UTC'}):'—';
const inline=id=>JSON.parse($(id).textContent||'null');
const snapshot=inline('snapshot-data');
let documents=inline('documents-data'),embedded=Boolean(snapshot),client=null,catalog=null,universe=[],state=null,view='overview',focus=null,busy=false;
let selected=new Set(['AME-R001','CFB-R001','CRB-R001']);
const BASE=location.protocol==='file:'?'https://alejandrophd.github.io/fondos-bolivia/':new URL('../',location.href).href;
const dimensionNames=['Vehículo','Plazo de cartera declarado','Familia de activos','Sector / destino','Mecanismo de inversión','Ámbito del mandato','Mercado subyacente','Capacidad de cartera'];
const views={overview:['Fondos de inversión','Explora su evolución. Compara resultados. Examina el riesgo.'],compare:['Comparar fondos','Una selección, un periodo y criterios explícitos de comparación.'],fund:['Ficha del fondo','El mandato documental junto a su historia observada.'],risk:['Riesgo y liquidez','Pérdidas, regularidad y liquidez declarada en perspectiva.'],universe:['Universo de fondos','Explora modalidades, mandatos y cobertura histórica.']};

function newClient(useEmbedded){return new FondosClient(BASE,{timeoutMs:18000,snapshotAttempts:2,transport:useEmbedded?async path=>{
  if(!Object.hasOwn(snapshot.files,path))throw new TransportError('La copia incluida contiene AME, CFB, CRB y FOL desde 2021. Pulsa Actualizar datos para consultar otros fondos o fechas.');
  return new TextEncoder().encode(snapshot.files[path]);
}:null});}
function doc(fundId){return documents?.funds?.[fundId]??null;}
function makeUniverse(cat){return cat.series.flatMap(s=>s.currency_segments.map(g=>({key:g.segment_id,label:s.series_id+(s.currency_segments.filter(x=>x.currency===g.currency).length>1?' · '+g.segment_id.split('-').at(-1):''),series:s,fund:cat.funds.find(f=>f.fund_id===s.fund_id),segment:g})));}
function values(f,dimension){return (doc(f.fund_id)?.dimensiones??[]).filter(d=>d.dimension===dimension).map(d=>d.valor);}
function matches(f,{search=true}={}){
  if($('type').value&&f.fund_type!==$('type').value)return false;
  const currencies=universe.filter(e=>e.fund.fund_id===f.fund_id).map(e=>e.segment.currency);
  if(currencies.length?!currencies.includes($('currency').value):!(doc(f.fund_id)?.moneda??'').includes($('currency').value))return false;
  for(const n of [1,2])if($('val'+n).value&&!values(f,$('dim'+n).value).includes($('val'+n).value))return false;
  const q=$('search').value.trim().toLocaleLowerCase();return !search||!q||[f.fund_id,f.source_name,doc(f.fund_id)?.safi??''].join(' ').toLocaleLowerCase().includes(q);
}
function fillCategories(n){const d=$('dim'+n).value,all=[...new Set(Object.values(documents.funds).flatMap(f=>(f.dimensiones??[]).filter(x=>x.dimension===d).map(x=>x.valor)))].sort((a,b)=>a.localeCompare(b,'es'));
  $('val'+n).innerHTML='<option value="">Todas las categorías</option>'+all.map(v=>`<option value="${esc(v)}">${esc(v)}</option>`).join('');}
function pending(){if(state&&!busy)$('status').textContent='Hay cambios pendientes. Pulsa Aplicar selección para recalcular.';renderFinder();}
function renderFinder(){
  if(!catalog)return;
  const scroll=$('fund-list').scrollTop;
  const entries=universe.filter(e=>e.segment.currency===$('currency').value&&matches(e.fund));
  $('fund-list').innerHTML=entries.map(e=>`<label class="fund-choice"><input type="checkbox" value="${esc(e.key)}" ${selected.has(e.key)?'checked':''} aria-label="Seleccionar ${esc(e.key)}"><b>${esc(e.label)}</b><span>${esc(e.fund.source_name)}<small>${esc(doc(e.fund.fund_id)?.safi??'SAFI sin caracterización documental')} · ${esc(e.segment.currency)} · ${date(e.segment.first_observation_date)} a ${date(e.segment.last_observation_date)}</small></span></label>`).join('')||'<div class="chart-empty">No hay clases con estos filtros.</div>';
  $('fund-list').scrollTop=scroll;
  $('finder-count').textContent=entries.length+' clases/tramos en los filtros · selecciona hasta 6. Las selecciones conservadas se muestran debajo.';
  $('selected-count').textContent=selected.size+' seleccionados';
  $('chips').innerHTML=[...selected].map(key=>{const e=universe.find(e=>e.key===key);return `<button data-remove="${esc(key)}" aria-label="Quitar ${esc(key)}">${esc(e?.label??key)}<span>×</span></button>`;}).join('');
  $('apply').disabled=busy||selected.size===0;
  renderUniverse();
}
function renderUniverse(){if(!catalog)return;const funds=catalog.funds.filter(f=>matches(f));
  $('universe-stats').innerHTML=`<span><b>${funds.length}</b> fondos en el alcance</span><span><b>${funds.filter(f=>f.observations).length}</b> con historia</span><span><b>${funds.filter(f=>doc(f.fund_id)).length}</b> con reglamento revisado</span>`;
  $('universe').tBodies[0].innerHTML=funds.map(f=>{const d=doc(f.fund_id);return `<tr><td><b>${esc(f.fund_id)}</b>${esc(f.source_name)}</td><td>${esc(d?.safi??'Sin información documental')}</td><td>${f.fund_type==='open_end'?'Abierto':'Cerrado'}</td><td>${esc(d?.activos??'Sin caracterización')}</td><td>${esc(d?.plazo??'Sin caracterización')}</td><td>${date(f.last_observation_date)}</td><td>${f.observations?num(f.observations,0)+' observaciones':'Sin historia publicada'}</td></tr>`;}).join('');
}
function error(e){$('error').textContent=e.message??String(e);$('error').hidden=false;$('status').textContent=state?'La consulta no se completó. Se conserva el análisis anterior.':'No se pudo cargar la base. Puedes reintentar con Actualizar datos.';}
function setBusy(value){busy=value;document.body.classList.toggle('busy',value);for(const el of document.querySelectorAll('.control-panel input,.control-panel select,.control-panel button,#refresh'))el.disabled=value;$('apply').disabled=value||selected.size===0;$('refresh').textContent=value?'Consultando…':'↻ Actualizar datos';}
function selectionOptions(){const start=$('start').value,end=$('end').value;if(!start||!end||start>end)throw new Error('Revisa las fechas de inicio y fin.');
  if(selected.size<1||selected.size>6)throw new Error('Selecciona entre una y seis clases o tramos.');
  const entries=[...selected].map(k=>universe.find(e=>e.key===k));
  if(entries.some(e=>!e||e.segment.currency!==$('currency').value))throw new Error('La selección debe pertenecer a la moneda elegida.');
  if(entries.some(e=>!matches(e.fund,{search:false})))throw new Error('Hay fondos seleccionados fuera de la modalidad o dimensiones elegidas. Quita esas selecciones o cambia los filtros.');
  const criteria=[['Moneda',$('currency').value]];
  if($('type').value)criteria.push(['Modalidad',$('type').selectedOptions[0].textContent]);
  for(const n of [1,2])if($('val'+n).value)criteria.push([$('dim'+n).value,$('val'+n).value]);
  return {entries,start,end,currency:$('currency').value,alignment:$('alignment').value,criteria};
}
async function run({online=false}={}){
  if(busy)return;const options=selectionOptions();$('error').hidden=true;setBusy(true);$('status').textContent='Descargando y verificando la selección. El análisis anterior se conserva durante la consulta.';
  try{
    let candidateClient=online?newClient(false):client,candidate;
    for(let attempt=0;attempt<2;attempt++){
      const history=await candidateClient.history({seriesIds:[...new Set(options.entries.map(e=>e.series.series_id))],segmentIds:[...selected],currency:options.currency,start:options.start,end:options.end,allowEmpty:false});
      const latest=await candidateClient.latest();
      if(history.metadata.dataset_version===latest.metadata.dataset_version){candidate={history,latest,catalog:candidateClient.activeCatalog};break;}
      candidateClient=newClient(online?false:embedded);
    }
    if(!candidate)throw new Error('La edición cambió durante la lectura. Vuelve a consultar.');
    const nextUniverse=makeUniverse(candidate.catalog);
    const groups=options.entries.map((old,i)=>{const e=nextUniverse.find(x=>x.key===old.key);if(!e)throw new Error('Un tramo de la selección ya no figura en el catálogo.');return {...e,color:charts.PALETTE[i],rows:candidate.history.rows.filter(r=>r.segment_id===e.key)};});
    const entries=calc.align(groups,options.start,options.end,options.alignment);
    const next={...options,entries,history:candidate.history,latest:candidate.latest,catalog:candidate.catalog,edition:candidate.history.metadata.dataset_version,embedded:online?false:embedded};
    client=candidateClient;embedded=next.embedded;catalog=candidate.catalog;universe=nextUniverse;state=next;
    if(!entries.some(e=>e.key===focus))focus=entries[0].key;
    render();renderFinder();$('status').textContent='Análisis completo · '+num(entries.reduce((n,e)=>n+e.analysis.rows.length,0),0)+' observaciones utilizadas · '+(embedded?'copia incluida verificada':'edición pública verificada');
    document.body.dataset.state='ready';document.body.dataset.edition=state.edition;
  }catch(e){error(e);}finally{setBusy(false);}
}
function showView(next){view=next;const [title,subtitle]=views[view];$('page-title').textContent=title;$('page-subtitle').textContent=subtitle;
  document.querySelectorAll('[data-view]').forEach(b=>{b.classList.toggle('on',b.dataset.view===view);b.setAttribute('aria-current',b.dataset.view===view?'page':'false');});
  document.querySelectorAll('[data-views]').forEach(el=>el.hidden=!el.dataset.views.split(' ').includes(view));
  if(view==='universe')$('picker').open=true;
}
function render(){
  const e=state.entries.find(e=>e.key===focus),a=e.analysis,d=doc(e.fund.fund_id);
  $('analysis-content').hidden=false;$('focus').innerHTML=state.entries.map(e=>`<option value="${esc(e.key)}">${esc(e.label)}</option>`).join('');$('focus').value=focus;
  $('focus-name').textContent=e.fund.source_name;$('focus-coverage').textContent=a.monthlyCount+' meses válidos · '+state.currency;
  $('coverage-funds').textContent=catalog.funds.filter(f=>f.observations).length;$('coverage-series').textContent=catalog.series.length;$('cutoff').textContent=date(state.history.metadata.max_observation_date);
  $('source-state').textContent=state.embedded?'Copia incluida · ASFI':'Edición pública · ASFI';
  $('kpi-return').textContent=pct(a.cumulative);$('kpi-annual').textContent=pct(a.annual);$('kpi-vol').textContent=pct(a.volatility);$('kpi-dd').textContent=pct(a.maxDrawdown);
  $('kpi-return-note').textContent=a.valid?'Acumulada · '+a.elapsed+' días efectivos':'Cuota ausente o no positiva';
  $('kpi-vol-note').textContent=a.monthlyCount>=12?a.monthlyCount+' meses · anualizada':a.monthlyCount+' meses · mínimo 12';
  $('kpi-dd-note').textContent=a.maxDrawdown===0?'Sin caídas observadas en la muestra':a.recoveryDate?'Recuperación observada':'Recuperación no observada al corte';
  $('period-label').textContent=(state.alignment==='common'?'Fechas comunes':'Historias individuales')+' · '+date(a.first.observation_date)+' → '+date(a.last.observation_date);
  $('legend').innerHTML=state.entries.map(e=>`<button data-focus="${esc(e.key)}" title="Poner en foco"><i style="background:${e.color}"></i>${esc(e.label)}</button>`).join('');
  charts.line($('wealth'),state.entries.map(e=>({label:e.label,color:e.color,points:e.analysis.wealth})),{label:'Índice comparado de cuota',baseline:100});
  const annual=state.entries.every(e=>e.analysis.annual!==null);
  charts.scatter($('scatter'),state.entries,{annual});$('scatter-note').textContent=annual?'Variación anualizada de cuota · eje vertical':'Variación acumulada de cuota · eje vertical';
  $('wealth-note').textContent=state.alignment==='common'?'Todas las curvas usan las mismas fechas observadas. Los intervalos de más de 7 días interrumpen la línea. No se incluyen distribuciones no documentadas.':'Cada curva utiliza su propia cobertura efectiva. No se asignan posiciones o percentiles entre historias diferentes.';
  charts.line($('drawdown'),state.entries.map(e=>({label:e.label,color:e.color,points:e.analysis.drawdowns})),{percent:true,area:true,baseline:0,label:'Drawdown de cuota'});
  $('dd-note').textContent=a.troughDate?e.label+' · máximo previo '+date(a.peakDate)+' · mínimo '+date(a.troughDate)+' · '+(a.recoveryDate?'recuperó el '+date(a.recoveryDate):'sin recuperación observada')+' · '+a.drawdownDays+' días desde el máximo.':'La cuota del fondo en foco no muestra una caída respecto de sus máximos dentro de esta muestra.';
  const warnings=[];if(a.qualityFlags.length)warnings.push(a.qualityFlags.length+' tipos de alerta de fuente');if(a.gaps)warnings.push(a.gaps+' intervalos de más de 7 días');if(!a.valid)warnings.push('cuotas ausentes o no positivas; indicadores de trayectoria no disponibles');
  $('reading-title').textContent=e.label+' · '+state.currency;
  $('reading').innerHTML='<ol><li>La cuota cambió <b>'+pct(a.cumulative)+'</b> entre '+date(a.first.observation_date)+' y '+date(a.last.observation_date)+'. '+(a.annual!==null?'La tasa geométrica anualizada fue <b>'+pct(a.annual)+'</b>.':'El periodo no permite mostrar una anualización de al menos un año.')+'</li><li>'+a.monthlyCount+' intervalos mensuales completos: <b>'+pct(a.positiveMonths)+'</b> con variación positiva. El peor mes fue <b>'+pct(a.worstMonth)+'</b>.</li><li>'+ (a.flatFraction===null?'Sin intervalos suficientes.':'En <b>'+pct(a.flatFraction)+'</b> de los intervalos observados la cuota permaneció igual. Esto describe la valoración publicada; no demuestra ausencia de riesgo.')+(warnings.length?'<br><b>Revisar:</b> '+esc(warnings.join('; '))+'.':'')+'</li></ol>';
  charts.heatmap($('heatmap'),a.monthly);
  charts.line($('rolling'),state.entries.map(e=>({label:e.label,color:e.color,points:e.analysis.rolling})),{percent:true,label:'Volatilidad móvil de 12 meses',gapDays:45});
  charts.histogram($('histogram'),a.monthly,e.color);
  charts.line($('liquidity'),[{label:'Liquidez',color:e.color,points:a.rows.filter(r=>Number.isFinite(r.liquidity_total)).map(r=>({date:r.observation_date,value:r.liquidity_total}))},{label:'Cartera neta',color:'#172b4d',points:a.rows.filter(r=>Number.isFinite(r.portfolio_net)).map(r=>({date:r.observation_date,value:r.portfolio_net}))}],{label:'Liquidez y cartera neta declaradas'});
  $('liquidity-unit').textContent='Liquidez y cartera neta · '+state.currency+' · '+e.label;
  $('liquidity-facts').innerHTML=[['Liquidez al último dato',num(a.last.liquidity_total)],['Liquidez / cartera neta',pct(a.liquidityRatio)],['Cuotas vigentes',num(a.last.units_outstanding)],['Participantes declarados',num(a.last.participant_count,0)]].map(([l,v])=>`<span>${esc(l)}<b>${esc(v)}</b></span>`).join('');
  $('correlations').innerHTML='<table><thead><tr><th>Serie</th>'+state.entries.map(e=>`<th>${esc(e.label)}</th>`).join('')+'</tr></thead><tbody>'+state.entries.map(x=>'<tr><th>'+esc(x.label)+'</th>'+state.entries.map(y=>{const r=calc.correlation(x.analysis.monthly,y.analysis.monthly);return `<td title="${r.n} pares mensuales con fechas idénticas">${num(r.value)}<small>n = ${r.n}</small></td>`;}).join('')+'</tr>').join('')+'</tbody></table>';
  $('comparison').tBodies[0].innerHTML=state.entries.map(e=>{const a=e.analysis;return `<tr><td><button data-focus="${esc(e.key)}">${esc(e.label)}</button><small>${esc(e.key)} · ${esc(e.segment.currency)}<br>${date(a.first.observation_date)} → ${date(a.last.observation_date)}</small></td>`+[a.cumulative,a.annual,a.volatility,a.maxDrawdown,a.worstMonth,a.positiveMonths].map(v=>'<td>'+pct(v)+'</td>').join('')+`<td>${a.monthlyCount}</td></tr>`;}).join('');
  $('table-note').textContent='Variación de cuota, sin ajuste supuesto por distribuciones. '+(state.alignment==='common'?'Mismas fechas y moneda.':'Coberturas diferentes: comparar con cautela.')+' Criterios: '+state.criteria.map(([d,v])=>d+' = '+v).join(' · ')+'.';
  renderDocument(e,d);showView(view);
  $('offline-notice').hidden=!state.embedded;$('offline-notice').textContent='Copia incluida y verificada: AME, CFB, CRB y FOL · datos desde 2021 · corte '+date(state.history.metadata.max_observation_date)+'. Para consultar otros fondos o la última edición publicada, pulsa Actualizar datos. Esa acción consulta GitHub.';
  $('edition').textContent='Fuente: ASFI · edición '+state.edition+' · consulta '+new Date().toLocaleString('es-BO')+' · metodología de cuota 1.0.0 · reglamentos revisados el 04/12/2026. La última fecha de la base puede diferir de la de cada fondo.';
}
function renderDocument(e,d){
  $('doc-title').textContent=e.label+' · estrategia y condiciones';$('doc-link').hidden=!d?.url_origen;
  if(d?.url_origen){const url=new URL(d.url_origen);$('doc-link').href=url.protocol==='https:'?url.href:'#';}
  if(!d){$('document-content').innerHTML='<p class="doc-description">No contamos con un reglamento caracterizado para este fondo.</p><p class="small">Su historia financiera permanece disponible. No se infiere una estrategia a partir del nombre.</p>';return;}
  const facts=[['SAFI',d.safi],['Activos permitidos',d.activos],['Plazo de cartera',d.plazo],['Duración declarada',d.duracion],['Horizonte del inversionista',d.horizonte_inversionista],['Vida contractual',d.vida],['Sector / destino',d.sector],['Ámbito',d.geografia],['Salida y liquidez',d.liquidez]];
  $('document-content').innerHTML=`<p class="doc-description">${esc(d.estrategia)}</p><dl class="doc-grid">`+facts.map(([l,v])=>`<div><dt>${esc(l)}</dt><dd>${esc(v??'Sin dato extraído')}</dd></div>`).join('')+`</dl><div class="doc-benchmark"><b>Benchmark declarado · información documental</b>${esc(d.benchmark)}<p class="small">No disponemos de su serie histórica calculada. No se realiza una evaluación de desempeño contra este benchmark.</p></div><p class="chart-note">Documento: ${esc(d.version??'versión disponible')} · páginas de estrategia ${esc(d.paginas_estrategia)} · benchmark ${esc(d.paginas_benchmark)}. ${esc(d.observaciones)} El mandato disponible no acredita composición efectiva ni vigencia durante toda la serie.</p>`;
}
function exportCSV(name,rows){if(!rows.length)return;const keys=Object.keys(rows[0]),cell=v=>'"'+String(v===null||v===undefined?'':typeof v==='object'?JSON.stringify(v):v).replaceAll('"','""')+'"';const csv='\ufeff'+[keys.map(cell).join(','),...rows.map(r=>keys.map(k=>cell(r[k])).join(','))].join('\n');
  const url=URL.createObjectURL(new Blob([csv],{type:'text/csv;charset=utf-8'})),a=document.createElement('a');a.href=url;a.download=name+'.csv';a.click();setTimeout(()=>URL.revokeObjectURL(url),1000);}
const help={cumulative:['Variación acumulada de cuota','Cuota final / cuota inicial − 1','Mide cuánto cambió el valor de la cuota entre las fechas efectivamente observadas. El índice base 100 utiliza la misma relación.','No equivale a retorno total cuando existen distribuciones, amortizaciones o cambios de unidad no incorporados.'],annual:['Variación geométrica anualizada','(Cuota final / cuota inicial)^(365,25 / días) − 1','Se presenta únicamente con al menos 365 días efectivos. El periodo y el número de días se muestran junto al análisis.','Una tasa anualizada resume la trayectoria histórica; no es una proyección.'],volatility:['Volatilidad observada de cuota','s mensual × √12 · s usa divisor n − 1','Usa al menos 12 retornos mensuales simples válidos. Cada cierre debe estar a no más de 3 días del fin de mes; solo se unen meses consecutivos completos.','La anualización por raíz de 12 es descriptiva y no corrige autocorrelación. Valoración estable no equivale a riesgo económico bajo.'],drawdown:['Caída desde el máximo previo','Cuota del día / máximo de cuota hasta ese día − 1','La caída máxima es el menor valor de esa trayectoria. Se indica el máximo previo, el mínimo y la primera recuperación observada.','Depende del periodo elegido y de la cuota publicada; no incorpora pagos no documentados.']};
function showHelp(key){$('help-title').textContent=key==='method'?'Convenciones del análisis':help[key][0];
  if(key==='method')$('help-content').innerHTML='<h3>Datos y selección</h3><p>101 fondos con historia y 104 identificados en el catálogo inicial. Las clases y los tramos de moneda se eligen explícitamente. Los filtros documentales provienen de 91 reglamentos; no son una reconstrucción histórica de carteras.</p><h3>Periodos comparables</h3><p>Fechas comunes utiliza la intersección exacta de observaciones de las selecciones. Historia individual conserva la cobertura de cada una. No hay interpolación ni relleno de valores faltantes.</p><h3>Cuota y frecuencia</h3><p>La variación de cuota no incluye distribuciones no documentadas. Las tasas reportadas por ASFI se conservan como datos de fuente, sin tratarlas como retornos de sus ventanas. El riesgo se resume con intervalos mensuales calendario completos. Cierres hasta 3 días antes del fin de mes; mínimo 12 retornos para volatilidad y correlación.</p><h3>Liquidez y agregación</h3><p>Se muestran cifras declaradas por serie. No sumamos patrimonios de clases, monedas o fechas diferentes. La suma de participantes de fondos no representaría personas únicas.</p><h3>Actualización y exportación</h3><p>Actualizar datos consulta la última publicación de GitHub, no descarga ASFI. Una consulta fallida conserva el análisis anterior. Los CSV de indicadores incluyen edición, fechas, frecuencia y unidades; los datos conservan procedencia y alertas.</p><p class="caution">Sin benchmarks históricos no calculamos alfa, tracking error o information ratio contractual. Tampoco se estiman Sharpe, Sortino o retornos totales sin sus insumos. Los resultados no certifican liquidez ni posibilidad de ejecutar una operación.</p>';
  else{const h=help[key];$('help-content').innerHTML=`<div class="formula">${esc(h[1])}</div><h3>Qué mide</h3><p>${esc(h[2])}</p><h3>Cómo interpretarlo</h3><p class="caution">${esc(h[3])}</p><h3>Origen</h3><p>Valor cuota publicado por ASFI. ${state?'Edición '+esc(state.edition)+'.':''}</p>`;}
  $('interpretation').showModal();}

document.addEventListener('click',event=>{const b=event.target.closest('button');if(!b)return;
  if(b.dataset.view)showView(b.dataset.view);
  if(b.dataset.focus){focus=b.dataset.focus;render();}
  if(b.dataset.help)showHelp(b.dataset.help);
  if(b.dataset.svg)charts.downloadSVG($(b.dataset.svg),'fondos-'+b.dataset.svg);
  if(b.dataset.remove){selected.delete(b.dataset.remove);pending();}
  if(b.dataset.years){const end=$('end').value;if(end)$('start').value=calc.shiftYears(end,-Number(b.dataset.years));document.querySelectorAll('[data-years]').forEach(x=>x.classList.toggle('on',x===b));pending();}
});
$('fund-list').addEventListener('change',event=>{const box=event.target;if(box.type!=='checkbox')return;if(box.checked&&selected.size>=6){box.checked=false;return error(new Error('Puedes comparar hasta seis clases o tramos a la vez.'));}box.checked?selected.add(box.value):selected.delete(box.value);pending();});
for(const id of ['search','type','val1','val2'])$(id).addEventListener(id==='search'?'input':'change',pending);
for(const n of [1,2])$('dim'+n).addEventListener('change',()=>{fillCategories(n);pending();});
$('currency').addEventListener('change',()=>{selected=new Set([...selected].filter(k=>universe.find(e=>e.key===k)?.segment.currency===$('currency').value));pending();});
for(const id of ['start','end','alignment'])$(id).addEventListener('change',pending);
$('apply').addEventListener('click',()=>{try{run().catch(error);}catch(e){error(e);}});
$('refresh').addEventListener('click',async()=>{try{if(!catalog){client=newClient(false);const c=await client.catalog();catalog=c.data;universe=makeUniverse(catalog);setInitialDates(c.metadata.max_observation_date);renderFinder();}await run({online:true});}catch(e){error(e);setBusy(false);}});
$('focus').addEventListener('change',()=>{focus=$('focus').value;render();});
$('method').addEventListener('click',()=>showHelp('method'));$('close-dialog').addEventListener('click',()=>$('interpretation').close());
$('print').addEventListener('click',()=>window.print());
$('export-metrics').addEventListener('click',()=>{if(!state)return;exportCSV('fondos-indicadores',state.entries.map(e=>{const a=e.analysis;return {series_id:e.series.series_id,segment_id:e.key,fund_id:e.fund.fund_id,currency:state.currency,requested_start:state.start,requested_end:state.end,actual_start:a.first.observation_date,actual_end:a.last.observation_date,alignment:state.alignment,peer_criteria:state.criteria,measure:'quota_variation_not_verified_total_return',cumulative_decimal:a.cumulative,annualized_decimal:a.annual,monthly_vol_annualized_decimal:a.volatility,max_drawdown_decimal:a.maxDrawdown,worst_month_decimal:a.worstMonth,positive_month_fraction:a.positiveMonths,monthly_observations:a.monthlyCount,liquidity_to_net_portfolio:a.liquidityRatio,dataset_version:state.edition,methodology:'quota-1.0.0'};}));});
$('export-rows').addEventListener('click',()=>{if(state)exportCSV('fondos-observaciones',state.entries.flatMap(e=>e.analysis.rows.map(r=>({...r,dataset_version:state.edition}))));});
function setInitialDates(end){$('end').value=end;$('start').value=calc.shiftYears(end,-3);}
async function boot(){try{
  documents=documents??await (await fetch('./documents.json')).json();
  for(const n of [1,2]){$('dim'+n).innerHTML=dimensionNames.map(d=>`<option>${esc(d)}</option>`).join('');$('dim'+n).value=n===1?'Plazo de cartera declarado':'Sector / destino';fillCategories(n);}
  client=newClient(embedded);const c=await client.catalog();catalog=c.data;universe=makeUniverse(catalog);setInitialDates(c.metadata.max_observation_date);renderFinder();await run();
}catch(e){error(e);document.body.dataset.state='error';}}
await boot();
