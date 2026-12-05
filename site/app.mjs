import {FondosClient,pivot,SelectionError} from './sdk/fondos-client.mjs';
const $=id=>document.getElementById(id);
const params=new URLSearchParams(location.search);
$('api-base').value=params.get('api')??new URL('./',location.href).href;
let client=null,catalog=null,data=null,selected=new Set(['AME','FOL']);
const error=e=>{$('error').textContent=e.message??String(e);$('error').hidden=false;};
const clearError=()=>{$('error').hidden=true;$('error').textContent='';};
function busy(value){for(const id of ['query','refresh','connect'])$(id).disabled=value||id!=='connect'&&!client;for(const el of document.querySelectorAll('.query-card input,.query-card select'))el.disabled=value;}
function renderSeries(){
  const query=$('search').value.trim().toLowerCase(),funds=new Map(catalog.funds.map(f=>[f.fund_id,f]));
  $('series-list').replaceChildren();
  for(const s of catalog.series){const f=funds.get(s.fund_id);if(query&&!(s.series_id+' '+f.source_name).toLowerCase().includes(query))continue;
    const label=document.createElement('label');label.className='series-item';const box=document.createElement('input');box.type='checkbox';box.checked=selected.has(s.series_id);box.setAttribute('aria-label',s.series_id);
    box.addEventListener('change',()=>{box.checked?selected.add(s.series_id):selected.delete(s.series_id);$('selection-count').textContent=selected.size+' series seleccionadas';});
    const strong=document.createElement('strong');strong.textContent=s.series_id;const desc=document.createElement('div');desc.className='series-text';desc.title=f.source_name;desc.append(document.createTextNode(f.source_name));
    const coverage=document.createElement('span');coverage.textContent=s.first_observation_date+' a '+s.last_observation_date+' · '+[...new Set(s.currency_segments.map(g=>g.currency))].join(' / ');desc.append(coverage);label.append(box,strong,desc);$('series-list').append(label);
  }
  $('selection-count').textContent=selected.size+' series seleccionadas · las clases se eligen explícitamente';
}
function drawTable(headers,rows){const head=document.createElement('tr');for(const h of headers){const c=document.createElement('th');c.textContent=h;head.append(c);}$('data-table').tHead.replaceChildren(head);const body=document.createDocumentFragment();for(const r of rows.slice(0,100)){const line=document.createElement('tr');for(const value of r){const c=document.createElement('td');c.textContent=value===null?'—':typeof value==='number'?value.toLocaleString('es-BO',{maximumFractionDigits:8}):String(value);line.append(c);}body.append(line);}$('data-table').tBodies[0].replaceChildren(body);}
function renderResult(){
  const field=$('field').value,layout=$('layout').value;
  if(!data.metadata.fields.includes(field))throw new SelectionError('Esta variable no está descargada. Pulsa Consultar para cambiarla.');
  if(layout==='long')drawTable(['Serie','Fecha','Moneda',field],data.rows.map(r=>[r.series_id,r.observation_date,r.currency,r[field]]));
  else{const m=pivot(data,field,{join:layout});drawTable(['Fecha',...m.columns.map(s=>s+' · '+data.metadata.coverage[s].currencies.join('/'))],m.dates.map((d,i)=>[d,...m.values[i]]));}
  $('result-info').textContent=data.rows.length+' observaciones · '+data.metadata.selected_series.length+' series · vista de hasta 100 filas';
  $('version').textContent='Edición de datos: '+data.metadata.dataset_version+' · alertas de fuente: '+data.metadata.quality_flag_count;
  $('transfer').textContent='Archivos descargados en esta consulta: '+data.metadata.files_downloaded+' · reutilizados de caché: '+data.metadata.cache_hits+' · '+(data.metadata.downloaded_bytes/1024).toLocaleString('es-BO',{maximumFractionDigits:1})+' KB de datos';
  $('download').disabled=false;
}
async function connect(){clearError();busy(true);try{
  const candidate=new FondosClient($('api-base').value.trim()),result=await candidate.catalog();client=candidate;catalog=result.data;data=null;
  selected=new Set([...selected].filter(s=>catalog.series.some(v=>v.series_id===s)));renderSeries();$('fund-count').textContent=catalog.funds.filter(f=>f.observations>0).length;$('series-count').textContent=catalog.series.length;$('cutoff').textContent=result.metadata.max_observation_date;
  $('status').textContent='Conexión lista. '+catalog.funds.filter(f=>!f.observations).length+' fondos identificados aún no tienen historia publicada.';
  $('data-table').tHead.replaceChildren();$('data-table').tBodies[0].replaceChildren();$('result-info').textContent='Elige las series y pulsa Consultar.';$('version').textContent='';$('transfer').textContent='';$('download').disabled=true;
}catch(e){error(e);$('status').textContent='No se pudo cambiar la conexión.';}finally{busy(false);}}
$('connect').addEventListener('click',connect);$('search').addEventListener('input',()=>catalog&&renderSeries());
$('query').addEventListener('click',async()=>{clearError();busy(true);$('status').textContent='Descargando y verificando la selección…';try{const result=await client.history({seriesIds:[...selected],start:$('start').value,end:$('end').value,fields:[$('field').value]});
  // La presentación también se comprueba antes de sustituir la vista vigente.
  if($('layout').value!=='long')pivot(result,$('field').value,{join:$('layout').value});data=result;renderResult();$('status').textContent='Consulta completa y verificada.';
}catch(e){error(e);$('status').textContent='Consulta no completada. La vista anterior se conserva.';}finally{busy(false);}});
$('refresh').addEventListener('click',async()=>{clearError();busy(true);$('status').textContent='Comprobando la edición disponible…';try{const fresh=await client.refresh();catalog=client.activeCatalog;renderSeries();$('fund-count').textContent=catalog.funds.filter(f=>f.observations>0).length;$('series-count').textContent=catalog.series.length;$('cutoff').textContent=fresh.result.metadata.max_observation_date;if(fresh.result.rows){data=fresh.result;renderResult();}$('status').textContent=fresh.changed?'Nueva edición descargada y verificada.':'La selección ya utiliza la edición disponible.';}catch(e){error(e);$('status').textContent='Actualización fallida. Se conserva el resultado completo anterior.';}finally{busy(false);}});
$('layout').addEventListener('change',()=>{if(data){clearError();try{renderResult();}catch(e){error(e);}}});
$('download').addEventListener('click',()=>{const keys=data.metadata.fields,cell=v=>'"'+String(Array.isArray(v)?JSON.stringify(v):v??'').replaceAll('"','""')+'"';const text=[keys.map(cell).join(','),...data.rows.map(r=>keys.map(k=>cell(r[k])).join(','))].join('\n')+'\n';const u=URL.createObjectURL(new Blob([text],{type:'text/csv;charset=utf-8'}));const a=document.createElement('a');a.href=u;a.download='fondos_seleccion.csv';a.click();setTimeout(()=>URL.revokeObjectURL(u),1000);});
await connect();
