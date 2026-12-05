export const CLIENT_VERSION = '0.1.0';
const SCHEMA = '1.0.0';
export const FIELDS = Object.freeze(['fund_id','series_id','observation_date','currency','segment_id','quota_value',
  'units_outstanding','participant_count','reported_rate_1d_pct','reported_rate_30d_pct','reported_rate_90d_pct',
  'reported_rate_180d_pct','reported_rate_360d_pct','reported_effective_annual_rate_pct','liquidity_total',
  'portfolio_net','portfolio_gross','source_file_id','source_sheet','source_row','source_series_label','source_currency_code','quality_flags']);
const IDENTITY = ['fund_id','series_id','observation_date','currency','segment_id','quality_flags'];
const MEASURES = FIELDS.slice(5,17);
const clone = value => structuredClone(value);
export class ClientError extends Error { constructor(message, code='client_error'){super(message);this.name=new.target.name;this.code=code;} }
export class SelectionError extends ClientError { constructor(m,c='invalid_selection'){super(m,c);} }
export class AmbiguousSeriesError extends SelectionError { constructor(m){super(m,'ambiguous_series');} }
export class NoDataError extends SelectionError { constructor(m){super(m,'no_data');} }
export class IntegrityError extends ClientError { constructor(m){super(m,'integrity_error');} }
export class TransportError extends ClientError { constructor(m){super(m,'transport_error');} }
export class CurrencyRegimeError extends SelectionError { constructor(m){super(m,'currency_regime');} }
const need = (condition,message,E=IntegrityError)=>{if(!condition)throw new E(message);};
const object = v => v !== null && typeof v==='object' && !Array.isArray(v);
const sameSet = (a,b) => a.length===b.length && new Set(a).size===a.length && new Set(b).size===b.length && a.every(x=>b.includes(x));
const canonical = v => Array.isArray(v)?'['+v.map(canonical).join(',')+']':object(v)?'{'+Object.keys(v).sort().map(k=>JSON.stringify(k)+':'+canonical(v[k])).join(',')+'}':JSON.stringify(v);
const parseJSON = bytes => {try{return JSON.parse(new TextDecoder('utf-8',{fatal:true}).decode(bytes));}catch(e){throw new IntegrityError('Respuesta JSON/UTF-8 inválida');}};
const safePath = p => {need(typeof p==='string'&&/^[A-Za-z0-9_./-]+\.(json|csv)$/.test(p)&&!p.startsWith('/')&&!p.includes('..'),'Ruta no permitida en manifiesto');return p;};
const date = value => {
  need(typeof value==='string'&&/^\d{4}-\d{2}-\d{2}$/.test(value),'Fecha requerida en formato YYYY-MM-DD',SelectionError);
  const d=new Date(value+'T00:00:00Z');
  need(Number.isFinite(d.getTime())&&d.toISOString().slice(0,10)===value,'Fecha inexistente: '+value,SelectionError);
  return value;
};
const ids = values => {
  if(values===null||values===undefined)return null;
  if(typeof values==='string')values=[values];
  need(Array.isArray(values)&&values.length>0&&values.every(x=>typeof x==='string'),'La selección requiere identificadores de texto',SelectionError);
  return [...new Set(values.map(x=>x.trim().toUpperCase()))].sort();
};
const dataDate=v=>{try{return date(v);}catch{throw new IntegrityError('Fecha inválida en los datos recibidos');}};
async function digest(bytes){
  need(globalThis.crypto?.subtle,'SHA256 requiere Web Crypto en un contexto seguro o localhost');
  return [...new Uint8Array(await crypto.subtle.digest('SHA-256',bytes))].map(x=>x.toString(16).padStart(2,'0')).join('');
}
function manifest(value){
  need(object(value)&&value.schema_version===SCHEMA,'Versión de esquema no soportada');
  need(typeof value.dataset_version==='string'&&/^\d{8}T\d{6}Z-[a-f0-9]{8}$/.test(value.dataset_version),'Versión de datos inválida');
  need(Array.isArray(value.files),'Inventario ausente');
  const paths=new Set();
  for(const f of value.files){
    need(object(f),'Descriptor inválido');safePath(f.path);need(!paths.has(f.path),'Ruta duplicada');paths.add(f.path);
    need(typeof f.sha256==='string'&&/^[a-f0-9]{64}$/.test(f.sha256)&&Number.isSafeInteger(f.bytes)&&f.bytes>0,'Hash/tamaño inválido');
  }
  need(paths.has('catalog.json')&&paths.has('latest.json'),'Manifiesto incompleto');dataDate(value.max_observation_date);
  const parts=value.files.filter(f=>f.role==='series_partition'&&f.media_type==='application/json');
  need(parts.length>0&&parts.every(f=>Number.isSafeInteger(f.rows)&&f.rows>0&&Number.isSafeInteger(f.year))&&parts.reduce((a,f)=>a+f.rows,0)===value.observation_count,'Recuento de particiones incompleto');
  return value;
}
function catalog(value){
  need(object(value)&&value.schema_version===SCHEMA&&Array.isArray(value.funds)&&Array.isArray(value.series),'Catálogo inválido');
  const funds=new Map(),series=new Map();
  for(const f of value.funds){need(object(f)&&typeof f.fund_id==='string'&&/^[A-Z0-9]{2,20}$/.test(f.fund_id)&&!funds.has(f.fund_id)&&typeof f.source_name==='string'&&Number.isSafeInteger(f.observations)&&f.observations>=0&&Array.isArray(f.series_ids)&&f.series_ids.every(s=>typeof s==='string')&&new Set(f.series_ids).size===f.series_ids.length,'Fondo inválido/duplicado');funds.set(f.fund_id,f);}
  for(const s of value.series){
    need(object(s)&&typeof s.series_id==='string'&&/^[A-Z0-9]+(?:-[A-Z0-9]+)*$/.test(s.series_id)&&!series.has(s.series_id)&&Number.isSafeInteger(s.observations)&&s.observations>0&&funds.has(s.fund_id),'Serie inválida/duplicada');
    dataDate(s.first_observation_date);dataDate(s.last_observation_date);
    need(s.first_observation_date<=s.last_observation_date&&Array.isArray(s.currency_segments),'Cobertura de serie inválida');
    for(const g of s.currency_segments){need(object(g)&&typeof g.segment_id==='string'&&g.segment_id.startsWith(s.series_id+'-R')&&/^[0-9]{3,}$/.test(g.segment_id.slice((s.series_id+'-R').length))&&['BOB','USD','UFV'].includes(g.currency)&&Number.isSafeInteger(g.observations)&&g.observations>0,'Tramo inválido');dataDate(g.first_observation_date);dataDate(g.last_observation_date);need(s.first_observation_date<=g.first_observation_date&&g.first_observation_date<=g.last_observation_date&&g.last_observation_date<=s.last_observation_date,'Límites de tramo inválidos');}
    need(s.currency_segments.reduce((n,g)=>n+g.observations,0)===s.observations&&new Set(s.currency_segments.map(g=>g.segment_id)).size===s.currency_segments.length,'Recuentos de tramos incompatibles');series.set(s.series_id,s);
  }
  for(const f of funds.values()){const own=[...series.values()].filter(s=>s.fund_id===f.fund_id);need(sameSet(f.series_ids,own.map(s=>s.series_id))&&f.observations===own.reduce((n,s)=>n+s.observations,0),'Clases/recuentos incompatibles con fondo');}
  return value;
}
function validateRows(rows,cat,descriptor=null){
  const series=new Map(cat.series.map(s=>[s.series_id,s])),seen=new Set();
  for(const r of rows){
    need(object(r)&&sameSet(Object.keys(r),FIELDS),'Campos de observación incompatibles');
    const s=series.get(r.series_id);need(s&&r.fund_id===s.fund_id,'Fondo/serie no coinciden');dataDate(r.observation_date);
    const key=r.series_id+'|'+r.observation_date;need(!seen.has(key),'Observación duplicada');seen.add(key);
    const seg=s.currency_segments.filter(g=>g.segment_id===r.segment_id);
    need(seg.length===1&&r.currency===seg[0].currency&&seg[0].first_observation_date<=r.observation_date&&r.observation_date<=seg[0].last_observation_date,'Moneda/tramo incompatible');
    if(descriptor)need(r.series_id===descriptor.series_id&&r.fund_id===descriptor.fund_id&&Number(r.observation_date.slice(0,4))===descriptor.year,'Fila fuera de partición');
    for(const field of MEASURES)need(r[field]===null||typeof r[field]==='number'&&Number.isFinite(r[field]),'Medida no finita/no numérica');
    need(r.participant_count===null||Number.isSafeInteger(r.participant_count),'Participantes no enteros');
    need(Array.isArray(r.quality_flags)&&r.quality_flags.every(x=>typeof x==='string'),'Alertas inválidas');
    need(typeof r.source_file_id==='string'&&/^[a-f0-9]{64}$/.test(r.source_file_id)&&Number.isSafeInteger(r.source_row)&&r.source_row>0,'Referencia de origen inválida');
  }
}
async function mapLimit(items,limit,fn){
  const output=new Array(items.length);let next=0;
  async function worker(){while(next<items.length){const i=next++;output[i]=await fn(items[i]);}}
  // Se espera a todos los workers, incluso si uno falla; no quedan descargas de otro candidato en curso.
  const settled=await Promise.allSettled(Array.from({length:Math.min(limit,items.length)},()=>worker()));
  const failed=settled.find(x=>x.status==='rejected');if(failed)throw failed.reason;return output;
}
class Session {
  constructor(client,m){this.client=client;this.manifest=m;this.files=new Map(m.files.map(f=>[f.path,f]));this.pending=new Map();this.used=new Map();this.metrics={files_downloaded:0,downloaded_bytes:0,cache_hits:0};}
  async get(path){
    const f=this.files.get(path);need(f,'Archivo ausente del manifiesto: '+path);need(f.media_type==='application/json','Archivo requerido no es JSON');
    let raw=this.pending.get(f.sha256)??this.client._cache.get(f.sha256);
    if(raw===undefined){
      raw=await this.client._read(path);need(raw.byteLength===f.bytes&&await digest(raw)===f.sha256,'Hash/tamaño no coincide: '+path);
      this.pending.set(f.sha256,raw);this.metrics.files_downloaded++;this.metrics.downloaded_bytes+=raw.byteLength;
    }else{need(raw.byteLength===f.bytes,'Caché incompatible');this.metrics.cache_hits++;}
    this.used.set(path,clone(f));return parseJSON(raw);
  }
}
export class FondosClient {
  constructor(baseUrl,{timeoutMs=20000,snapshotAttempts=3,maxFileBytes=32000000,concurrency=4,fetchImpl=globalThis.fetch,transport=null}={}){
    let url;try{url=new URL(baseUrl);}catch{throw new SelectionError('baseUrl debe ser URL absoluta HTTP(S)');}
    need(['http:','https:'].includes(url.protocol)&&!url.username&&!url.password&&!url.search&&!url.hash,'baseUrl no debe contener credenciales ni query',SelectionError);
    const root=url.href.replace(/\/+$/,'');this.apiURL=root+(root.endsWith('/api/v1')?'/':'/api/v1/');
    need(Number.isInteger(snapshotAttempts)&&snapshotAttempts>=1&&snapshotAttempts<=5,'Intentos entre 1 y 5',SelectionError);
    need(Number.isInteger(concurrency)&&concurrency>=1&&concurrency<=8,'Concurrencia entre 1 y 8',SelectionError);
    this.timeoutMs=timeoutMs;this.snapshotAttempts=snapshotAttempts;this.maxFileBytes=maxFileBytes;this.concurrency=concurrency;
    this._fetch=(...args)=>Reflect.apply(fetchImpl,globalThis,args);this._transport=transport;this._cache=new Map();this._activeManifest=null;this._activeCatalog=null;this._lastResult=null;this._lastQuery=null;this._queue=Promise.resolve();
  }
  get lastResult(){return this._lastResult?clone(this._lastResult):null;}
  get cacheEntries(){return this._cache.size;}
  get activeCatalog(){return this._activeCatalog?clone(this._activeCatalog):null;}
  async _read(path){
    safePath(path);
    if(this._transport){const raw=await this._transport(path);need(raw instanceof Uint8Array,'Transporte debe entregar Uint8Array');need(raw.byteLength<=this.maxFileBytes,'Respuesta demasiado grande',TransportError);return raw;}
    const controller=new AbortController(),timer=setTimeout(()=>controller.abort(),this.timeoutMs);
    try{
      const response=await this._fetch(this.apiURL+path,{headers:{Accept:'application/json'},cache:'no-store',signal:controller.signal,credentials:'omit'});
      if(response.status!==200||(response.headers.get('content-type')??'').split(';')[0].trim().toLowerCase()!=='application/json')throw new TransportError('HTTP/MIME no válido para '+path);
      const size=Number(response.headers.get('content-length'));if(size>this.maxFileBytes)throw new TransportError('Respuesta demasiado grande');
      const raw=new Uint8Array(await response.arrayBuffer());if(raw.byteLength>this.maxFileBytes)throw new TransportError('Respuesta demasiado grande');return raw;
    }catch(e){if(e instanceof ClientError)throw e;throw new TransportError('No se pudo descargar '+path+': '+e.message);}finally{clearTimeout(timer);}
  }
  _enqueue(fn){const next=this._queue.then(fn,fn);this._queue=next.catch(()=>{});return next;}
  async _execute(method,params){
    let lastError;
    for(let attempt=1;attempt<=this.snapshotAttempts;attempt++){
      try{
        const m=manifest(parseJSON(await this._read('manifest.json'))),session=new Session(this,m),cat=catalog(await session.get('catalog.json'));
        need(cat.series.length===m.series_count&&cat.funds.length===m.catalog_funds&&cat.series.reduce((n,s)=>n+s.observations,0)===m.observation_count,'Catálogo/manifiesto no coinciden');
        let result;
        if(method==='catalog')result={data:cat,metadata:{}};
        else if(method==='history')result=await this._history(session,cat,params);
        else result=await this._latest(session,cat,params);
        const final=manifest(parseJSON(await this._read('manifest.json')));need(canonical(m)===canonical(final),'La publicación cambió durante la consulta');
        Object.assign(result.metadata,{dataset_version:m.dataset_version,schema_version:SCHEMA,source:'ASFI',max_observation_date:m.max_observation_date,
          files_used:[...session.used.values()].sort((a,b)=>a.path.localeCompare(b.path)),attempts:attempt,...session.metrics});
        for(const [hash,raw] of session.pending)this._cache.set(hash,raw);
        this._activeManifest=clone(m);this._activeCatalog=clone(cat);
        if(method!=='catalog'){this._lastResult=clone(result);this._lastQuery={method,params:clone(params)};}
        return result;
      }catch(e){if(!(e instanceof IntegrityError||e instanceof TransportError))throw e;lastError=e;}
    }
    throw new lastError.constructor(lastError.message+'; no se sustituyó el resultado completo anterior');
  }
  catalog(){return this._enqueue(()=>this._execute('catalog',{}));}
  history(options={}){return this._enqueue(()=>{const keys=['fundIds','seriesIds','start','end','fields','allSeries','allFunds','currency','segmentIds','allowEmpty'];need(object(options)&&Object.keys(options).every(k=>keys.includes(k)),'Opción de consulta desconocida',SelectionError);return this._execute('history',clone(options));});}
  latest(fundIds=null){return this._enqueue(()=>this._execute('latest',{fundIds}));}
  async _history(session,cat,{fundIds=null,seriesIds=null,start=null,end=null,fields=null,allSeries=false,allFunds=false,currency=null,segmentIds=null,allowEmpty=false}={}){
    need([allSeries,allFunds,allowEmpty].every(v=>typeof v==='boolean'),'Las opciones booleanas requieren true o false',SelectionError);
    const funds=new Map(cat.funds.map(f=>[f.fund_id,f])),series=new Map(cat.series.map(s=>[s.series_id,s]));
    let fids=ids(fundIds),sids=ids(seriesIds),unavailable=[];
    if(allFunds){need(!fids&&!sids,'allFunds no se combina con otra selección',SelectionError);fids=cat.funds.filter(f=>f.series_ids.length).map(f=>f.fund_id);unavailable=cat.funds.filter(f=>!f.series_ids.length).map(f=>f.fund_id);}
    need(fids!==null||sids!==null,'Selecciona fondos o series; allFunds debe ser explícito',SelectionError);
    if(fids)need(fids.every(f=>funds.has(f)),'Fondo desconocido: '+fids.filter(f=>!funds.has(f)).join(', '),SelectionError);
    if(sids)need(sids.every(s=>series.has(s)),'Serie desconocida: '+sids.filter(s=>!series.has(s)).join(', '),SelectionError);
    const selectedSet=new Set(sids??[]);
    if(fids){
      if(sids){
        need(sids.every(s=>fids.includes(series.get(s).fund_id)),'Serie ajena a fondos seleccionados',SelectionError);
        need(fids.every(f=>!funds.get(f).series_ids.length||sids.some(s=>series.get(s).fund_id===f)),'Fondo sin clase seleccionada',SelectionError);
      }else for(const f of fids){const owned=funds.get(f).series_ids;if(owned.length>1&&!allSeries)throw new AmbiguousSeriesError(f+' tiene varias clases: '+owned.join(', ')+'; selecciona series o allSeries=true');owned.forEach(s=>selectedSet.add(s));}
      unavailable.push(...fids.filter(f=>!funds.get(f).series_ids.length));
    }
    unavailable=[...new Set(unavailable)].sort();if(unavailable.length&&!allowEmpty&&!allFunds)throw new NoDataError('Fondos sin historia publicada: '+unavailable.join(', '));
    const selected=[...selectedSet].sort();
    if(start!==null)start=date(start);if(end!==null)end=date(end);
    if(start===null)start=selected.map(s=>series.get(s).first_observation_date).sort()[0]??null;
    if(end===null)end=selected.map(s=>series.get(s).last_observation_date).sort().at(-1)??null;
    need(start===null||end===null||start<=end,'La fecha inicial supera a la final',SelectionError);
    let outputFields=[...FIELDS];
    if(fields!==null){need(Array.isArray(fields)&&fields.length&&fields.every(f=>FIELDS.includes(f)),'Campos no disponibles o selección vacía',SelectionError);outputFields=[...new Set([...IDENTITY,...fields])];}
    const currencies=ids(currency),segments=ids(segmentIds);
    if(currencies)need(currencies.every(c=>['BOB','USD','UFV'].includes(c)),'Moneda no soportada',SelectionError);
    if(segments){const known=new Set(selected.flatMap(s=>series.get(s).currency_segments.map(g=>g.segment_id)));need(segments.every(g=>known.has(g)),'Tramo ajeno a series seleccionadas',SelectionError);}
    const descriptors=session.manifest.files.filter(f=>f.role==='series_partition'&&f.media_type==='application/json'&&selected.includes(f.series_id)&&start!==null&&end!==null&&
      Number(start.slice(0,4))<=f.year&&f.year<=Number(end.slice(0,4))&&series.get(f.series_id).last_observation_date>=start&&series.get(f.series_id).first_observation_date<=end);
    const pieces=await mapLimit(descriptors,this.concurrency,async f=>{
      const p=await session.get(f.path);
      need(object(p)&&p.schema_version===SCHEMA&&p.series_id===f.series_id&&p.fund_id===f.fund_id&&p.year===f.year&&Array.isArray(p.rows)&&p.row_count===p.rows.length&&p.row_count===f.rows,'Partición no coincide con manifiesto');
      validateRows(p.rows,cat,f);
      return p.rows.filter(r=>start<=r.observation_date&&r.observation_date<=end&&(!currencies||currencies.includes(r.currency))&&(!segments||segments.includes(r.segment_id)));
    });
    const rows=pieces.flat().sort((a,b)=>a.series_id.localeCompare(b.series_id)||a.observation_date.localeCompare(b.observation_date));
    need(new Set(rows.map(r=>r.series_id+'|'+r.observation_date)).size===rows.length,'Claves repetidas entre particiones');
    const empty=selected.filter(s=>!rows.some(r=>r.series_id===s));if((!rows.length||empty.length)&&!allowEmpty)throw new NoDataError('Sin observaciones en el rango/moneda para: '+(empty.length?empty:selected).join(', '));
    const metadata=rowMetadata(rows,selected,outputFields);
    Object.assign(metadata,{requested:{start,end,fund_ids:fids,series_ids:sids,currency:currencies,segment_ids:segments},unavailable_funds:unavailable,empty_series:empty});
    return {rows:rows.map(r=>Object.fromEntries(outputFields.map(f=>[f,r[f]]))),metadata};
  }
  async _latest(session,cat,{fundIds}){
    const fids=ids(fundIds),known=new Map(cat.funds.map(f=>[f.fund_id,f]));if(fids)need(fids.every(f=>known.has(f)),'Fondo desconocido',SelectionError);
    const p=await session.get('latest.json');need(p.schema_version===SCHEMA&&Array.isArray(p.rows)&&p.row_count===p.rows.length&&p.row_count===cat.series.length,'Últimas observaciones incompletas');
    validateRows(p.rows,cat);need(new Set(p.rows.map(r=>r.series_id)).size===p.rows.length,'Últimas observaciones duplicadas');
    const bySeries=new Map(cat.series.map(s=>[s.series_id,s]));for(const r of p.rows)need(r.observation_date===bySeries.get(r.series_id).last_observation_date,'Última fecha no coincide');
    const rows=p.rows.filter(r=>!fids||fids.includes(r.fund_id)).sort((a,b)=>a.series_id.localeCompare(b.series_id));
    const metadata=rowMetadata(rows,rows.map(r=>r.series_id),[...FIELDS]);metadata.unavailable_funds=cat.funds.filter(f=>!f.series_ids.length&&(!fids||fids.includes(f.fund_id))).map(f=>f.fund_id).sort();return {rows,metadata};
  }
  refresh(){return this._enqueue(async()=>{
    const previous=this._lastResult?.metadata.dataset_version??this._activeManifest?.dataset_version??null;
    const r=await this._execute(this._lastQuery?.method??'catalog',this._lastQuery?.params??{});
    return {changed:r.metadata.dataset_version!==previous,previous_version:previous,dataset_version:r.metadata.dataset_version,result:r};
  });}
}
function rowMetadata(rows,selected,fields){
  const coverage={},warnings=[];
  for(const sid of selected){const own=rows.filter(r=>r.series_id===sid),dates=own.map(r=>r.observation_date).sort(),currencies=[...new Set(own.map(r=>r.currency))].sort(),segments=[...new Set(own.map(r=>r.segment_id))].sort();
    coverage[sid]={rows:own.length,first_date:dates[0]??null,last_date:dates.at(-1)??null,currencies,segment_ids:segments};if(currencies.length>1||segments.length>1)warnings.push({code:'multiple_currency_regimes',series_id:sid});}
  return {fields,selected_series:selected,coverage,warnings,quality_flag_count:rows.reduce((n,r)=>n+r.quality_flags.length,0)};
}
export function pivot(data,field='quota_value',{join}={}){
  need(['intersection','union'].includes(join),'join debe ser intersection o union',SelectionError);
  need(data.metadata.fields.includes(field)&&MEASURES.includes(field),'Medida no descargada o no numérica',SelectionError);
  const columns=[...data.metadata.selected_series],indexed=new Map(columns.map(s=>[s,new Map()]));
  for(const sid of columns){const c=data.metadata.coverage[sid];if(c.currencies.length>1||c.segment_ids.length>1)throw new CurrencyRegimeError('Selecciona moneda/tramo antes de pivotar '+sid);}
  for(const r of data.rows){need(!indexed.get(r.series_id).has(r.observation_date),'Duplicado al pivotar');indexed.get(r.series_id).set(r.observation_date,r[field]);}
  let dates=[...new Set(data.rows.map(r=>r.observation_date))].sort();if(join==='intersection')dates=dates.filter(d=>columns.every(s=>indexed.get(s).has(d)));
  const values=dates.map(d=>columns.map(s=>indexed.get(s).has(d)?indexed.get(s).get(d):null));
  return {dates,columns,values,metadata:{...clone(data.metadata),field,join,missing_value_fill:'none',intersection_definition:'Fechas observadas comunes; no elimina valores null reportados'}};
}
