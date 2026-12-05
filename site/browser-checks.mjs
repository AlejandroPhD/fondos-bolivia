import {FondosClient,pivot,AmbiguousSeriesError,SelectionError,CurrencyRegimeError} from './sdk/fondos-client.mjs';
const canonical=v=>Array.isArray(v)?'['+v.map(canonical).join(',')+']':v!==null&&typeof v==='object'?'{'+Object.keys(v).sort().map(k=>JSON.stringify(k)+':'+canonical(v[k])).join(',')+'}':JSON.stringify(v);
const $=id=>document.getElementById(id),check=(ok,message)=>{if(!ok)throw new Error(message);};
$('run').addEventListener('click',async()=>{
  $('run').disabled=true;$('checks').replaceChildren();$('report').textContent='';$('state').textContent='Ejecutando lecturas y comprobaciones…';const results=[];
  const run=async(name,fn)=>{await fn();results.push({name,result:'passed'});const li=document.createElement('li');li.textContent='✓ '+name;$('checks').append(li);};
  try{
    const expected=await (await fetch('./expected.json',{cache:'no-store'})).json();const api=new URLSearchParams(location.search).get('api')??new URL('./',location.href).href;const client=new FondosClient(api);
    await run('Lectura CORS y catálogo',async()=>{const c=await client.catalog();check(c.data.funds.length===104&&c.data.series.length===108,'Catálogo inesperado');check(c.metadata.dataset_version===expected.dataset_version,'Versión distinta');});
    for(const v of expected.cases)await run(v.name,async()=>{const r=await client.history(v.javascript_options);check(canonical(r.rows)===canonical(v.rows),'Valores no coinciden con SQLite: '+v.name);});
    await run('Matriz multivariada sin relleno',async()=>{const r=await client.history({fundIds:['AME','FOL'],start:'2026-11-16',end:'2026-11-20',fields:['quota_value']});const m=pivot(r,'quota_value',{join:'intersection'});check(m.dates.length===5&&m.columns.length===2,'Matriz incorrecta');});
    await run('Caché sin descargar de nuevo las particiones',async()=>{const r=await client.refresh();check(r.result.metadata.files_downloaded===0&&!r.changed,'Caché no reutilizada');});
    await run('Clases ambiguas requieren selección',async()=>{try{await client.history({fundIds:['CGF'],start:'2026-11-16',end:'2026-11-17'});}catch(e){check(e instanceof AmbiguousSeriesError,'Error de clase no específico');return;}throw new Error('Se eligió una clase sin instrucción');});
    await run('Fechas inválidas rechazadas',async()=>{try{await client.history({fundIds:['AME'],start:'2026-02-31',end:'2026-11-20'});}catch(e){check(e instanceof SelectionError,'Error de fecha no específico');return;}throw new Error('Fecha inválida aceptada');});
    await run('No se unen monedas al formar una matriz',async()=>{const r=await client.history({fundIds:['GFC'],start:'2025-06-29',end:'2025-07-02',fields:['quota_value']});try{pivot(r,'quota_value',{join:'intersection'});}catch(e){check(e instanceof CurrencyRegimeError,'Error de moneda no específico');return;}throw new Error('Se mezclaron tramos de moneda');});
    const report={result:'passed',checks:results.length,results,api_origin:new URL(api).origin,pilot_origin:location.origin,cross_origin:new URL(api).origin!==location.origin,secure_context:globalThis.isSecureContext,web_crypto:Boolean(crypto.subtle),dataset_version:expected.dataset_version};$('state').textContent='Todas las pruebas de navegador pasaron.';$('report').textContent=JSON.stringify(report,null,2);
  }catch(e){$('state').textContent='Prueba fallida: '+e.message;$('report').textContent=JSON.stringify({result:'failed',error:e.message,results},null,2);}finally{$('run').disabled=false;}
});
